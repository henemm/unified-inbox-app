"""Abruf von WhatsApp und Signal aus dem Beeper Server auf demselben Rechner. Er liest nur.

Der Zugang dürfte mehr als lesen; deshalb gibt es genau zwei Anfragen, beide GET an `ADRESSE`: die Chatliste und die
Nachrichten eines Chats (`gelistet`). Alles andere wird abgewiesen, bevor etwas hinausgeht. Weiterleitungen werden nicht
befolgt. Welche Konto-Kennung zu einem Netz gehört, ist egal: Beeper führt je Netz zwei, und die mit den Daten kann
„abgeschaltet“ heißen. Gelesen wird nach Netz und Chat, nie nach Status.
Zustand, Pausen und Protokoll kommen aus `abruf_mail.lauf` und `schleife` (dort `abruf=abrufen`).
"""
from __future__ import annotations

import asyncio
import http.client
import json
import re
import urllib.request
from dataclasses import dataclass, field
from datetime import datetime, timezone
from datetime import timedelta
from urllib.parse import quote, unquote, urlencode

from . import abruf_mail, regeln
from .mail import html_zu_text
from .speicher import Speicher

ADRESSE = "http://127.0.0.1:23373"  # absichtlich keine Einstellung: Der Schlüssel geht nur an den Beeper Server dieses Rechners
NETZE = ("whatsapp", "signal")
UEBERLAPP = timedelta(days=3)  # so weit zurück wird nach dem letzten Durchgang noch einmal gelesen (verspätet zugestellte Nachrichten)
SEITEN_HOECHSTENS = 1000  # Seiten je Liste; was dahinter liegt, ist älter und bleibt ungelesen
_STUECK = r"(?:[\w.~!$&'()*+,;=:@-]|%[0-9A-Fa-f]{2})+"
_LESELISTE = re.compile(rf"/v1/chats(?:/({_STUECK})/messages)?", re.ASCII)


@dataclass(frozen=True)
class Zugang:
    token: str = field(repr=False)
    netz: str = "signal"

    @property
    def kurzname(self) -> str:
        return self.netz


class _JedeAntwort(urllib.request.HTTPErrorProcessor):
    """Liefert jede Antwort, wie sie kommt: keine Weiterleitung, kein Fehler je nach Status."""
    http_response = https_response = lambda self, anfrage, antwort: antwort


_OEFFNER = urllib.request.build_opener(urllib.request.ProxyHandler({}), _JedeAntwort)  # nie über einen Proxy aus der Umgebung


def gelistet(methode: str, pfad: str) -> bool:
    treffer = _LESELISTE.fullmatch(pfad)
    kennung = unquote(treffer[1] or "") if treffer else ""
    return methode == "GET" and treffer is not None and kennung not in (".", "..") and "/" not in kennung and "\\" not in kennung


def _lesen(token: str, pfad: str, angaben: dict) -> dict:
    """Die einzige Stelle, die etwas an Beeper schickt."""
    if not gelistet("GET", pfad):
        raise PermissionError("Anfrage steht nicht auf der Leseliste")
    anfrage = urllib.request.Request(ADRESSE + pfad + "?" + urlencode(angaben), method="GET",
                                     headers={"Authorization": "Bearer " + token, "Accept": "application/json"})
    try:
        with _OEFFNER.open(anfrage, timeout=abruf_mail.WARTEN_NETZ) as antwort:
            code, inhalt = antwort.status, antwort.read(50_000_000)
        if code == 200:
            ergebnis = json.loads(inhalt)
            if isinstance(ergebnis, dict) and isinstance(ergebnis.get("items"), list):
                return ergebnis
            raise ValueError
    except (OSError, http.client.HTTPException):
        raise abruf_mail.Gestoert("verbindung") from None
    except (ValueError, TypeError):
        raise abruf_mail.Gestoert("antwort") from None
    raise abruf_mail.Gestoert({401: "schluessel", 403: "schluessel", 429: "pause"}.get(code, "antwort"))


def _zeit(text) -> datetime | None:
    try:
        zeit = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except (AttributeError, ValueError):
        return None
    return zeit if zeit.tzinfo else None


def _seiten(token: str, pfad: str, angaben: dict, vor: datetime | None, zeitfeld: str):
    """Die Einträge einer Liste, neueste zuerst, bis der Rand `vor` erreicht ist."""
    cursor = None
    for _ in range(SEITEN_HOECHSTENS):
        seite = _lesen(token, pfad, {**angaben, **({"cursor": cursor, "direction": "before"} if cursor else {})})
        for eintrag in seite["items"]:
            if isinstance(eintrag, dict):
                yield eintrag
        zeiten = [z for e in seite["items"] if isinstance(e, dict) and (z := _zeit(e.get(zeitfeld)))]
        cursor = seite.get("oldestCursor")
        if not (seite.get("hasMore") and isinstance(cursor, str) and cursor and zeiten and (vor is None or min(zeiten) >= vor)):
            return


def chats(token: str, netz: str, vor: datetime) -> list[dict]:
    """Die Chats dieses Netzes (egal unter welcher Konto-Kennung), die seit `vor` etwas Neues hatten."""
    alle = _seiten(token, "/v1/chats", {"limit": 200}, vor, "lastActivity")
    return [c for c in alle if str(c.get("network", "")).lower() == netz and isinstance(c.get("id"), str)
            and (z := _zeit(c.get("lastActivity"))) and z >= vor]


def nachrichten(token: str, chat: str, vor: datetime) -> list[dict]:
    return list(_seiten(token, f"/v1/chats/{quote(chat, safe='')}/messages", {}, vor, "timestamp"))


def _gegenueber(chat: dict, netz: str) -> list[dict]:
    """Wer außer mir im direkten Chat ist, als Kennung: die Telefonnummer, sonst die Kennung des Netzes."""
    teilnehmer = ((chat.get("participants") or {}).get("items")) or []
    return [_kennung(p, netz) for p in teilnehmer if isinstance(p, dict) and not p.get("isSelf")]


def _gruppe(chat: dict) -> bool:
    """Ob der Chat als Gruppe gilt: was Beeper nicht `single` nennt, außer alle anderen tragen denselben Namen (dieselbe
    Person mit zwei Nummern, etwa „Mia & Mia“): Das ist ein privater Chat und wird eingelesen (#404)."""
    if chat.get("type") == "single":
        return False
    teilnehmer = chat.get("participants") or {}
    andere = [p for p in teilnehmer.get("items") or [] if isinstance(p, dict) and not p.get("isSelf")]
    namen = {p["fullName"].strip().casefold() if isinstance(p.get("fullName"), str) else "" for p in andere}
    return teilnehmer.get("hasMore") is True or not andere or len(namen) != 1 or namen == {""}


def _titel(chat: dict) -> str:
    """Der Titel des Chats; ein privater Chat, den Beeper wie eine Gruppe benennt („Mia & Mia“), heißt wie die Person (#774)."""
    titel = chat.get("title") if isinstance(chat.get("title"), str) else ""
    if chat.get("type") == "single" or _gruppe(chat):
        return titel
    return next(p["fullName"].strip() for p in chat["participants"]["items"] if isinstance(p, dict) and not p.get("isSelf"))


def _kennung(person: dict, netz: str) -> dict:
    nummer, kennung = person.get("phoneNumber"), person.get("id")
    name = person.get("fullName") if isinstance(person.get("fullName"), str) else ""
    if isinstance(nummer, str) and nummer.startswith("+"):
        return {"art": "telefon", "wert": nummer, "name": name}
    return {"art": netz, "wert": kennung if isinstance(kennung, str) else "", "name": name}


# Tags, die Beeper in formatierten Nachrichten liefert. Nur diese Namen zählen, damit „Ich <3 dich“ oder „a < b“ Text bleiben.
_HTML = re.compile(r"</?(?:strong|b|em|i|u|s|del|strike|br|p|div|span|a|ol|ul|li|code|pre|blockquote|h[1-6]|font|sub|sup|hr|img|mx-reply)\b[^>]*>",
                   re.IGNORECASE)


def lesbar(text: str) -> str:
    """Beeper liefert formatierte Nachrichten als HTML. Der Speicher hält reinen Text: Umbrüche und Listen bleiben,
    Tags, Skripte und Nachladbares fallen weg (Nachrichten sind Daten, nie etwas, das ausgeführt wird)."""
    return html_zu_text(text) if _HTML.search(text) else text


def nacharbeiten(speicher: Speicher, konto_id: int) -> int:
    """Macht schon gespeicherte formatierte Nachrichten dieses Kontos lesbar; Zahl der geänderten. Ein zweiter Lauf ändert nichts."""
    return speicher.texte_ersetzen(konto_id, lesbar)


def _roh(nachricht: dict, chat: dict, netz: str, namen: dict[str, dict]) -> dict | None:
    """Eine Nachricht in der Form des Speichers; Reaktionen, Systemhinweise, Gelöschtes und Leeres fallen weg."""
    zeit, kennung = _zeit(nachricht.get("timestamp")), nachricht.get("id")
    if nachricht.get("type") in ("REACTION", "NOTICE") or nachricht.get("isDeleted") or nachricht.get("isHidden") \
            or zeit is None or not isinstance(kennung, str):
        return None
    text = lesbar(nachricht["text"]) if isinstance(nachricht.get("text"), str) else ""
    anhaenge = [{"name": a.get("fileName") if isinstance(a.get("fileName"), str) else "", "art": str(a.get("type", ""))[:100],
                 "groesse": a["fileSize"] if isinstance(a.get("fileSize"), int) and a["fileSize"] >= 0 else None}
                for a in nachricht.get("attachments") or [] if isinstance(a, dict)]
    if not (text.strip() or anhaenge):
        return None
    von_mir = nachricht.get("isSender") is True
    absender = nachricht.get("senderID")
    von = None if von_mir or not isinstance(absender, str) else (namen.get(absender) or _kennung({"id": absender}, netz))
    if von and not von["name"] and isinstance(nachricht.get("senderName"), str):
        von = {**von, "name": nachricht["senderName"]}
    gruppe = _gruppe(chat)
    unterhaltung = {"kennung": chat["id"], "titel": _titel(chat),
                    "art": "gruppe" if gruppe else "direkt", "beteiligte": [] if gruppe else _gegenueber(chat, netz)}
    roh = {"kennung": kennung, "original": kennung, "unterhaltung": unterhaltung, "zeit": zeit, "text": text,
           "richtung": "ausgehend" if von_mir else "eingehend", "von": von}
    return roh | {"anhaenge": anhaenge} if anhaenge else roh


async def abrufen(speicher: Speicher, konto_id: int, zugang: Zugang, rueckblick: int = 24, jetzt: datetime | None = None) -> dict:
    """Ein Durchgang. Neu gelesen werden Chats mit Aktivität seit dem letzten Durchgang (drei Tage davor, weil Beeper
    Nachrichten verspätet zustellen kann; noch später Zugestelltes fehlt). Eine Gruppe wird ab ihrer jüngsten gespeicherten
    Nachricht gelesen, eine noch leere ganz: So fehlt nach Abwahl und neuer Wahl nichts."""
    jetzt = jetzt or datetime.now(timezone.utc)
    seit = datetime.strptime(abruf_mail.seit_datum(jetzt, rueckblick), "%d-%b-%Y").replace(tzinfo=timezone.utc)
    nacharbeiten(speicher, konto_id)  # Bestand aus der Zeit vor #402, billig und danach ohne Wirkung
    bis = _zeit(speicher.konto_marke(konto_id).get("bis"))
    neu_ab = max(seit, bis - UEBERLAPP) if bis else seit
    for chat in await asyncio.to_thread(chats, zugang.token, zugang.netz, seit):
        if _gruppe(chat):
            gesamt = (chat.get("participants") or {}).get("total")
            try:
                speicher.gruppe_melden(konto_id, {"kennung": chat["id"], "titel": chat.get("title") or "", "mitglieder": _gegenueber(chat, zugang.netz),
                                                  "zuletzt": chat.get("lastActivity"),
                                                  **({"personen": gesamt} if isinstance(gesamt, int) and not isinstance(gesamt, bool) and gesamt > 0 else {})})
            except regeln.Fehler:  # war bisher eine direkte Unterhaltung: Das Alte bleibt
                continue
            ausgewaehlt, zuletzt = speicher.gruppe_stand(konto_id, chat["id"])
            if not ausgewaehlt or (zuletzt and (_zeit(chat.get("lastActivity")) or jetzt) <= zuletzt):
                continue
            ab = seit if zuletzt is None else min(neu_ab, max(seit, zuletzt - UEBERLAPP))
        else:
            # Bestand aus der Zeit vor #404: steht noch als Gruppe da und wird ohne neue Nachricht direkt (#774)
            if speicher.gruppe_stand(konto_id, chat["id"])[0]:
                speicher.chat_direkt_melden(konto_id, {"kennung": chat["id"], "titel": _titel(chat), "beteiligte": _gegenueber(chat, zugang.netz)})
            ab = neu_ab
        if (_zeit(chat.get("lastActivity")) or jetzt) < ab:
            continue
        namen = {p["id"]: _kennung(p, zugang.netz) for p in (chat.get("participants") or {}).get("items") or []
                 if isinstance(p, dict) and isinstance(p.get("id"), str)}
        roh = [r for n in await asyncio.to_thread(nachrichten, zugang.token, chat["id"], ab)
               if (_zeit(n.get("timestamp")) or jetzt) >= ab and (r := _roh(n, chat, zugang.netz, namen))]
        roh.reverse()  # bei gleicher Zeit zählt die umgekehrte Lieferfolge
        roh.sort(key=lambda r: r["zeit"])  # älteste zuerst (Beeper liefert die neueste zuerst): die eigene Frage vor der Antwort (#704)
        for anfang in range(0, len(roh), abruf_mail.ABSCHNITT):
            abruf_mail._speichern(speicher, konto_id, roh[anfang:anfang + abruf_mail.ABSCHNITT], None)
            await asyncio.sleep(0)  # der Dienst antwortet zwischendurch
    speicher.abschnitt_aufnehmen(konto_id, [], {"bis": jetzt.strftime("%Y-%m-%dT%H:%M:%SZ")})
    return {"gesendet_gefunden": True}  # so erwartet es `abruf_mail.lauf`; einen Ordner dafür gibt es hier nicht


def konto_einrichten(speicher: Speicher, netz: str) -> int:
    konto = next((k for k in speicher.konten() if (k["kanal"], k["kurzname"]) == (netz, netz)), None)
    return (konto or speicher.konto_anlegen({"kanal": netz, "kurzname": netz, "bezeichnung": netz.capitalize().replace("Whatsapp", "WhatsApp")}))["id"]
