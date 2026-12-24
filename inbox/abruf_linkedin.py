"""Abruf der eigenen LinkedIn-Daten über die amtliche Schnittstelle. Er liest nur.

Es gibt nur GET, immer an `ADRESSE`; Weiterleitungen werden nicht befolgt, damit der Schlüssel nirgendwo anders hingeht.
Jeder Durchgang liest den ganzen Bestand; „nicht doppelt“ macht allein die Kennung der Nachricht. Zustand, Pausen und
Protokoll kommen aus `abruf_mail.lauf` und `schleife` (dort `abruf=abrufen`).
"""
from __future__ import annotations

import asyncio
import hashlib
import http.client
import json
import re
import urllib.request
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timezone
from urllib.parse import urlencode

from . import abruf_mail, regeln
from .speicher import Speicher

ADRESSE = "https://api.linkedin.com/rest/"  # absichtlich keine Einstellung: Der Schlüssel geht nur an LinkedIn
KANAL = "linkedin"


@dataclass(frozen=True)
class Zugang:
    token: str = field(repr=False)
    kurzname: str = KANAL


class _JedeAntwort(urllib.request.HTTPErrorProcessor):
    """Liefert jede Antwort, wie sie kommt: keine Weiterleitung, kein Fehler je nach Status."""
    http_response = https_response = lambda self, anfrage, antwort: antwort


_OEFFNER = urllib.request.build_opener(_JedeAntwort)


def _seite(token: str, bereich: str, seite: int) -> list | None:
    """Die Zeilen einer Seite; None, wenn der Bestand zu Ende ist (LinkedIn meldet dann „No data found“)."""
    adresse = ADRESSE + "memberSnapshotData?" + urlencode({"q": "criteria", "domain": bereich, "start": seite})
    anfrage = urllib.request.Request(adresse, method="GET", headers={
        "Authorization": "Bearer " + token, "Linkedin-Version": "202312", "Content-Type": "application/json"})
    try:
        with _OEFFNER.open(anfrage, timeout=abruf_mail.WARTEN_NETZ) as antwort:
            code, inhalt = antwort.status, antwort.read(50_000_000)
        if code == 200:
            teile = json.loads(inhalt)["elements"]
            return [zeile for teil in teile for zeile in teil["snapshotData"]] if teile else None
    except (OSError, http.client.HTTPException):
        raise abruf_mail.Gestoert("verbindung") from None
    except (ValueError, TypeError, KeyError):
        raise abruf_mail.Gestoert("antwort") from None
    grund = {401: "schluessel", 403: "schluessel", 429: "pause"}.get(code, "antwort")
    if grund == "antwort" and 400 <= code < 500 and b"no data found" in inhalt.lower():  # der Status ist nicht dokumentiert
        return None
    raise abruf_mail.Gestoert(grund)


def bestand(token: str, bereich: str) -> list[dict]:
    """Alle Zeilen eines Bereichs, Feldnamen klein geschrieben; was keine Zeile ist, fällt weg."""
    zeilen = []
    for seite in range(2000):
        teil = _seite(token, bereich, seite)
        if teil is None:
            return [{k.lower(): v for k, v in z.items()} for z in zeilen if isinstance(z, dict)]
        zeilen += teil
    raise abruf_mail.Gestoert("antwort")


def _wert(zeile: dict, name: str) -> str:
    return " ".join(regeln.lesbar(zeile[name]).split()) if isinstance(zeile.get(name), str) else ""


def _name(zeile: dict) -> str:
    return f"{_wert(zeile, 'first name')} {_wert(zeile, 'last name')}".strip()[:300]


def _profil(adresse: str) -> str:
    try:
        return regeln.kennung_lesen(KANAL, adresse)[1] if regeln._LINKEDIN.fullmatch(adresse) else ""
    except regeln.Fehler:
        return ""


def _zeit(text: str, form: str) -> datetime | None:
    try:
        return datetime.strptime(text, form).replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def _kontakte(zeilen: list[dict]) -> dict[str, tuple[str, str]]:
    """Profil -> (Name, Tag der Verbindung). Ohne Name oder ohne Profil: übergangen."""
    ergebnis = {}
    for z in zeilen:
        name, profil, tag = _name(z), _profil(_wert(z, "url")), _zeit(_wert(z, "connected on"), "%d %b %Y")
        if name and profil:
            ergebnis[profil] = (name, tag.date().isoformat() if tag else "")
    return ergebnis


def _eigenes_profil(zeilen: list[dict], ich: str) -> str:
    """Die Absender-Adresse mit meinem Namen, die in den meisten Unterhaltungen vorkommt; bei Gleichstand keine."""
    vorkommen = {(z["profil"], z["faden"]) for z in zeilen if ich and z["profil"] and z["name"].casefold() == ich.casefold()}
    rang = Counter(profil for profil, _ in vorkommen).most_common(2)
    if not rang or len(rang) == 2 and rang[0][1] == rang[1][1]:
        raise abruf_mail.Gestoert("antwort")
    return rang[0][0]


def _gegenueber(zeilen: list[dict], ich: str, ich_name: str, namen: dict[str, str], bekannt: set[str]) -> tuple[dict, int, dict]:
    """Wer außer mir vorkommt: Profil -> Name; wie viele dazu ohne Profil (ein Name steht in einer Zeile öfter, als die ganze
    Unterhaltung Profile dazu kennt); Name -> Profil, wo das eindeutig ist. `namen` (nach Profil) und `bekannt` gelten für alle
    Unterhaltungen. Im Zweifel sind es mehr: Eine Gruppe wird nur gemeldet."""
    andere, traeger, hoechstens = {}, defaultdict(set, {ich_name.casefold(): {ich}}), Counter()
    for z in zeilen:
        an, profile = _wert(z, "to"), [_profil(a) for a in re.findall(r"[^,;\s]+", _wert(z, "recipient profile urls"))]
        an = [an] if an in bekannt else [n.strip() for n in re.split("[,;]", an) if n.strip()]  # auch „Ida Sommer, MBA“
        profile = profile if any(profile) else [""] * len(an)
        paare = [*zip(profile, an)] if len(profile) == len(an) else [(p, "" if p else "?") for p in profile] + [("", n) for n in an]
        einmal = {}  # je Zeile zählt ein Profil einmal
        for nr, (profil, name) in enumerate([(z["profil"], z["name"]), *paare]):
            einmal.setdefault(profil or nr, name.casefold())
            if profil:
                name = name or namen.get(profil, "")
                traeger[name.casefold()].add(profil)
                andere[profil] = andere.get(profil) or name
        hoechstens |= Counter(filter(None, einmal.values()))
    andere.pop(ich, None)
    ohne = hoechstens - Counter({name: len(profile) for name, profile in traeger.items()})
    return andere, ohne.total(), {name: min(p) for name, p in traeger.items() if name and len(p) == 1 and name not in ohne}


def _rohnachrichten(speicher: Speicher, konto_id: int, zeilen: list[dict], ich_name: str, namen: dict, seit: datetime) -> list[dict]:
    """Die Nachrichten ab dem Stichtag. Gruppen werden dabei gemeldet; der Speicher nimmt nur aus ausgewählten etwas auf."""
    faeden, ergebnis, ohne_profil = defaultdict(list), [], 0
    for z in zeilen:
        z |= {"faden": _wert(z, "conversation id"), "profil": _profil(_wert(z, "sender profile url")), "name": _wert(z, "from")}
        faeden[z["faden"]].append(z)
    ich = _eigenes_profil(zeilen, ich_name)
    namen = {z["profil"]: z["name"] for z in zeilen if z["profil"] and z["name"]} | namen
    bekannt = set(namen.values())
    for faden, zeilen in faeden.items():
        neu = [(z, zeit) for z in zeilen if (zeit := _zeit(_wert(z, "date"), "%Y-%m-%d %H:%M:%S UTC")) and zeit >= seit
               and isinstance(z.get("content") or "", str)]
        if not (faden and neu):
            continue
        andere, ohne, nach_namen = _gegenueber(zeilen, ich, ich_name, namen, bekannt)
        titel, gruppe = _wert(neu[0][0], "conversation title"), len(andere) + ohne > 1
        if gruppe:
            try:
                speicher.gruppe_melden(konto_id, {"kennung": faden, "titel": titel})
            except regeln.Fehler:  # war bisher eine direkte Unterhaltung: Das Alte bleibt, Neues kommt nicht dazu
                continue
        elif not andere:
            ohne_profil += 1
            continue
        chat = {"kennung": faden, "titel": titel, "art": "gruppe" if gruppe else "direkt",
                "beteiligte": [{"art": KANAL, "wert": p, "name": n} for p, n in andere.items()]}
        for z, zeit in neu:
            von, text = z["profil"] or nach_namen.get(z["name"].casefold(), ""), z.get("content") or ""
            wer = "ich" if von == ich else von or z["name"] if gruppe else "gegenueber"  # hält, auch wenn sich ein Profil ändert
            kennung = hashlib.sha256(json.dumps([faden, wer, zeit.isoformat(), text]).encode()).hexdigest()
            ergebnis.append({"kennung": kennung, "original": kennung, "unterhaltung": chat, "zeit": zeit, "text": text,
                             "richtung": "ausgehend" if von == ich else "eingehend",
                             "von": {"art": KANAL, "wert": von, "name": z["name"]} if von else None})
    if ohne_profil:
        abruf_mail._LOG.warning("Abruf %s: %d Unterhaltungen ohne Profil des Gegenübers übergangen", KANAL, ohne_profil)
    return ergebnis


async def abrufen(speicher: Speicher, konto_id: int, zugang: Zugang, rueckblick: int = 24, jetzt: datetime | None = None) -> dict:
    """Ein Durchgang. Gespeichert wird erst, wenn ein Bereich ganz gelesen ist: Ob es eine Gruppe ist, zeigt erst das Ganze."""
    seit = _zeit(abruf_mail.seit_datum(jetzt or datetime.now(timezone.utc), rueckblick), "%d-%b-%Y")
    kontakte = _kontakte(await asyncio.to_thread(bestand, zugang.token, "CONNECTIONS"))
    speicher.linkedin_kontakte_aufnehmen(konto_id, kontakte)
    ich = next(filter(None, map(_name, await asyncio.to_thread(bestand, zugang.token, "PROFILE"))), "")
    zeilen = await asyncio.to_thread(bestand, zugang.token, "INBOX")
    roh = _rohnachrichten(speicher, konto_id, zeilen, ich, {p: name for p, (name, _) in kontakte.items()}, seit)
    for anfang in range(0, len(roh), abruf_mail.ABSCHNITT):
        abruf_mail._speichern(speicher, konto_id, roh[anfang:anfang + abruf_mail.ABSCHNITT], None)
        await asyncio.sleep(0)  # der Dienst antwortet zwischendurch
    return {"gesendet_gefunden": True}  # so erwartet es `abruf_mail.lauf`; einen Ordner dafür gibt es hier nicht


def konto_einrichten(speicher: Speicher) -> int:
    konto = next((k for k in speicher.konten() if (k["kanal"], k["kurzname"]) == (KANAL, KANAL)), None)
    return (konto or speicher.konto_anlegen({"kanal": KANAL, "kurzname": KANAL, "bezeichnung": "LinkedIn"}))["id"]
