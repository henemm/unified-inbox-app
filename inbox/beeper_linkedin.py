"""LinkedIn über Beeper: bringt neue Nachrichten früher in das vorhandene LinkedIn-Konto (#8). Er liest nur.

Führend bleibt die amtliche Schnittstelle (`abruf_linkedin`). Beeper ist kein zweites Konto und legt nie eine Unterhaltung,
Gruppe oder Person an. Ein Beeper-Chat gehört zu einer gespeicherten direkten Unterhaltung nur, wenn gemeinsame, amtlich
bestätigte Nachrichten (gleiche Sekunde, Richtung und Text) genau eine belegen und das Gegenüber gleich heißt. Neues bekommt
dann die Kennung, die es auch im amtlichen Bestand trägt, und gilt als vorläufig; kommt es dort später an, auch leicht anders,
wird es zur amtlichen Nachricht (`Speicher.vorlaeufige_uebernehmen`). Liefern beide Wege etwas verschieden, wartet die
Unterhaltung auf den amtlichen Weg: lieber später als doppelt. Der Zustand des Kontos bleibt Sache des amtlichen Abrufs.
"""
from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timedelta, timezone

from . import abruf_beeper, abruf_linkedin, abruf_mail, regeln
from .speicher import VORLAEUFIG, Speicher

NETZ = abruf_linkedin.KANAL
NAEHE = abruf_linkedin.NAEHE
_LOG = logging.getLogger(__name__)


def _lesbare(roh: list[dict], chat: dict) -> list[dict]:
    """Die reinen Textnachrichten des Chats, älteste zuerst. Anhänge, Formatiertes und Bearbeitetes kann im amtlichen Bestand
    anders aussehen und bleibt ihm überlassen."""
    ergebnis = []
    for n in roh:
        r = abruf_beeper._roh(n, chat, NETZ, {})
        if r and not r.get("anhaenge") and not n.get("editedTimestamp") and r["text"] == n["text"]:
            ergebnis.append({"zeit": r["zeit"].astimezone(timezone.utc).replace(microsecond=0), "text": r["text"], "richtung": r["richtung"]})
    return sorted(ergebnis, key=lambda r: r["zeit"])


def _kennung(faden: str, n: dict) -> str:
    return abruf_linkedin._kennung(faden, "ich" if n["richtung"] == "ausgehend" else "gegenueber", n["zeit"], n["text"])


def _selbe_person(chat: dict, gegenueber: list[dict]) -> bool:
    """Ob beide Wege genau ein Gegenüber mit demselben vollen Namen nennen: Derselbe Gruß kann in einer Sekunde an mehrere gehen."""
    namen = [[regeln.namensschluessel(p["name"]) for p in leute] for leute in (abruf_beeper._gegenueber(chat, NETZ), gegenueber)]
    return len(namen[0]) == 1 and namen[0] == namen[1] and namen[0] != [""]


def _neue(nachrichten: list[dict], gespeichert: list[dict]) -> tuple[dict, list[dict]] | None:
    """(Unterhaltung, neue Nachrichten) oder None, wenn die Zuordnung nicht eindeutig ist oder beide Wege sich widersprechen."""
    faeden = {g["faden"]: g for g in gespeichert}
    kennungen = {(g["faden"], g["kennung"]): g for g in gespeichert}
    treffer = {faden: [i for i, n in enumerate(nachrichten) if (faden, _kennung(faden, n)) in kennungen] for faden in faeden}
    belegt = [faden for faden, stellen in treffer.items() if stellen]
    if len(belegt) != 1:
        return None
    faden, stellen = belegt[0], treffer[belegt[0]]
    getroffen = {_kennung(faden, nachrichten[i]) for i in stellen}
    if all(kennungen[faden, k]["original"].startswith(VORLAEUFIG) for k in getroffen):  # was nur Beeper lieferte, belegt nichts
        return None
    if len(stellen) != stellen[-1] - stellen[0] + 1:  # dazwischen fehlt eine: Die Texte oder Zeiten stimmen nicht verlässlich überein
        return None
    neue = nachrichten[stellen[-1] + 1:]
    zeiten = [(datetime.fromisoformat(g["zeit"]), g["richtung"]) for g in gespeichert
              if g["faden"] == faden and g["kennung"] not in getroffen]
    if any(richtung == n["richtung"] and abs(zeit - n["zeit"]) <= NAEHE for n in neue for zeit, richtung in zeiten):
        return None
    return faeden[faden], neue


def _umgebung(nachrichten: list[dict]) -> list[datetime]:
    """Alle Sekunden, in denen eine dieser Nachrichten gespeichert sein könnte."""
    nah = range(-int(NAEHE.total_seconds()), int(NAEHE.total_seconds()) + 1)
    return [n["zeit"] + timedelta(seconds=s) for n in nachrichten for s in nah]


def _aufnehmen(speicher: Speicher, konto_id: int, chat: dict, nachrichten: list[dict], zahlen: dict) -> None:
    """Ordnet einen Chat zu, nimmt sein Neues auf und zählt mit. Vergleichen und Speichern ohne Pause dazwischen."""
    ergebnis = _neue(nachrichten, speicher.direkte_nachrichten_um(konto_id, _umgebung(nachrichten)))
    if ergebnis is None or not _selbe_person(chat, ergebnis[0]["gegenueber"]):
        zahlen["offen"] += 1
        return
    faden, neue = ergebnis
    zahlen["zugeordnet"] += 1
    unterhaltung = {"kennung": faden["faden"], "titel": "", "art": "direkt", "beteiligte": []}
    roh = [{**n, "kennung": _kennung(faden["faden"], n), "original": VORLAEUFIG + _kennung(faden["faden"], n), "unterhaltung": unterhaltung,
            "von": faden["gegenueber"][0] if n["richtung"] == "eingehend" else None} for n in neue]
    try:
        zahlen["neu"] += speicher.abschnitt_aufnehmen(konto_id, roh)["aufgenommen"]
    except regeln.Fehler:  # der amtliche Weg holt sie nach
        zahlen["offen"] += 1


async def abrufen(speicher: Speicher, konto_id: int, token: str, jetzt: datetime | None = None) -> dict:
    """Ein Durchgang über die Chats mit Aktivität in den letzten drei Tagen. Liefert nur Zahlen. Ein einzelner Chat, der sich
    nicht lesen lässt, wartet auf den amtlichen Weg und hält die anderen nicht auf."""
    seit = (jetzt or datetime.now(timezone.utc)) - abruf_beeper.UEBERLAPP
    zahlen = {"neu": 0, "zugeordnet": 0, "offen": 0}
    gelesen, stoerung = 0, None
    for chat in await asyncio.to_thread(abruf_beeper.chats, token, NETZ, seit):
        if abruf_beeper._gruppe(chat):
            continue
        try:
            roh = await asyncio.to_thread(abruf_beeper.nachrichten, token, chat["id"], seit)
        except abruf_mail.Gestoert as f:
            if f.grund in ("schluessel", "pause"):  # betrifft jeden Chat
                raise
            stoerung = f
            zahlen["offen"] += 1
            continue
        gelesen += 1
        nachrichten = _lesbare(roh, chat)
        async with speicher.linkedin_sperre:
            _aufnehmen(speicher, konto_id, chat, nachrichten, zahlen)
    if stoerung and not gelesen:
        raise stoerung
    return zahlen


async def schleife(speicher: Speicher, konto_id: int, token: str, takt: int) -> None:
    """Läuft, bis der Dienst endet. Eine Störung steht einmal im Protokoll, nie am Konto: Dessen Zustand sagt, ob der amtliche
    Abruf läuft. Ins Protokoll kommen nur Zahlen und die Art des Fehlers."""
    fehlversuche, zuletzt = 0, None
    while True:
        try:
            if speicher.konto(konto_id)["zustand"] != "angehalten":
                zahlen = await abrufen(speicher, konto_id, token)
                if (stand := (zahlen["zugeordnet"], zahlen["offen"])) != zuletzt:  # zum Beobachten der ersten Wochen
                    _LOG.warning("Beeper %s: %d Chats zugeordnet, %d warten auf den amtlichen Weg", NETZ, *stand)
                    zuletzt = stand
            if fehlversuche:
                _LOG.warning("Beeper %s: läuft wieder", NETZ)
            grund, fehlversuche = "", 0
        except Exception as f:  # noqa: BLE001 – die Schleife endet nie von selbst
            grund = f.grund if isinstance(f, abruf_mail.Gestoert) else type(f).__name__
            if not fehlversuche:
                _LOG.warning("Beeper %s: gestört (%s)", NETZ, grund)
            fehlversuche += 1
        await asyncio.sleep(abruf_mail.pause_nach(grund, fehlversuche, takt))
