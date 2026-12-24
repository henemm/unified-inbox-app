"""Probe zur Erkundung (#25): die eigenen LinkedIn-Daten über die amtliche Schnittstelle nur lesend messen.

    python docs/context/proben/linkedin.py <Einstellungsdatei>

Bestand (Snapshot: Nachrichten, Kontakte, Notizen …) und Änderungen der letzten 28 Tage (Changelog). Ausgegeben werden nur
Zahlen, Tage und die Namen der Felder, nie Inhalte. Es gibt nur GET, immer an LinkedIn selbst, Weiterleitungen werden nicht befolgt.
Doku: https://learn.microsoft.com/en-us/linkedin/dma/member-data-portability/member-data-portability-member
"""
from __future__ import annotations

import argparse
import collections
import json
import re
import statistics
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlencode

sys.path.insert(0, str(Path(__file__).resolve().parent))
import quellen  # noqa: E402

ADRESSE = "https://api.linkedin.com/rest/"
FASSUNG = "202312"  # die einzige, die der Bestand kennt
BEREICHE = ("PROFILE", "CONNECTIONS", "INBOX", "CONTACTS", "PREMIUM_NOTES")
SCHLUESSEL = "INBOX_LINKEDIN_EIGENES_TOKEN"
SEITEN_HOECHSTENS = 2000
_FORMEN = ("%Y-%m-%d %H:%M:%S UTC", "%m/%d/%y, %I:%M %p", "%d %b %Y", "%m/%d/%y")


class LinkedInFehler(Exception):
    """`grund`: `anmeldung`, `verbindung`, `antwort`, `pause` (zu viele Anfragen) oder `leer` (keine Daten)."""

    def __init__(self, grund: str, code: int = 0):
        super().__init__(grund)
        self.grund, self.code = grund, code


class _KeineWeiterleitung(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a):
        return None


def abfragen(token: str, pfad: str, **angaben) -> dict:
    anfrage = urllib.request.Request(ADRESSE + pfad + "?" + urlencode(angaben), method="GET", headers={
        "Authorization": "Bearer " + token, "Linkedin-Version": FASSUNG, "Content-Type": "application/json"})
    try:
        with urllib.request.build_opener(_KeineWeiterleitung).open(anfrage, timeout=60) as antwort:
            daten = json.loads(antwort.read(50_000_000))
    except urllib.error.HTTPError as f:
        if "no data found" in f.read(10_000).decode("utf-8", "replace").lower():
            raise LinkedInFehler("leer", f.code) from None
        raise LinkedInFehler({401: "anmeldung", 403: "anmeldung", 429: "pause"}.get(f.code, "antwort"), f.code) from None
    except json.JSONDecodeError:
        raise LinkedInFehler("antwort") from None
    except (OSError, ValueError):
        raise LinkedInFehler("verbindung") from None
    if not isinstance(daten, dict) or not isinstance(daten.get("elements"), list):
        raise LinkedInFehler("antwort")
    return daten


def anmeldung_pruefen(token: str) -> str:
    """Leerer Text, wenn der Zugang gilt; auch dann, wenn LinkedIn den Bestand noch zusammenstellt."""
    try:
        abfragen(token, "memberSnapshotData", q="criteria", domain="PROFILE")
    except LinkedInFehler as f:
        return "" if f.grund == "leer" else f.grund
    return ""


def bestand(token: str, bereich: str) -> tuple[list[dict], int]:
    """Alle Einträge eines Bereichs und die Zahl der Seiten. Das Ende meldet LinkedIn als „No data found“."""
    eintraege: list[dict] = []
    for seite in range(SEITEN_HOECHSTENS):
        try:
            teile = abfragen(token, "memberSnapshotData", q="criteria", domain=bereich, start=seite)["elements"]
        except LinkedInFehler as f:
            if f.grund == "leer":
                return eintraege, seite
            raise
        if not teile:
            return eintraege, seite
        eintraege += [e for t in teile for e in t.get("snapshotData") or []]
    raise LinkedInFehler("antwort")


def aenderungen(token: str, jetzt: datetime) -> list[dict]:
    """Ereignisse der letzten 28 Tage. Die Grenze zählt mit, deshalb kommt das letzte Ereignis doppelt."""
    ab, gesehen = int((jetzt - timedelta(days=28)).timestamp() * 1000), {}
    for _ in range(SEITEN_HOECHSTENS):
        teile = abfragen(token, "memberChangeLogs", q="memberAndApplication", startTime=ab, count=50)["elements"]
        neu = {e["id"]: e for e in teile if e["id"] not in gesehen}
        if not neu:
            return list(gesehen.values())
        gesehen |= neu
        ab = max([ab, *(e.get("processedAt") or 0 for e in teile)])
    raise LinkedInFehler("antwort")


def _wert(eintrag: dict, *namen: str) -> str:
    klein = {k.lower(): v for k, v in eintrag.items()}
    return next((str(klein[n]).strip() for n in namen if klein.get(n)), "")


def _namen(woerter) -> list[str]:
    """Nur was wie ein Feldname aussieht; alles andere könnte Inhalt sein."""
    return sorted({w if re.fullmatch(r"[A-Za-z][A-Za-z_/ ]{0,40}", w) else "(anderes)" for w in map(str, woerter)})


def _zeit(text: str) -> datetime | None:
    for form in _FORMEN:
        try:
            return datetime.strptime(text, form).replace(tzinfo=timezone.utc)
        except ValueError:
            pass
    return None


def nachrichten_zaehlen(eintraege: list[dict], ich: str, jetzt: datetime) -> dict:
    zeiten = [z for z in (_zeit(_wert(e, "date")) for e in eintraege) if z]
    absender = [_wert(e, "from").casefold() for e in eintraege]
    werte = {"eigener_name_bekannt": bool(ich), "ohne_absender": absender.count(""),
             "mit_profil_des_absenders": sum(bool(_wert(e, "sender profile url")) for e in eintraege),
             "mit_text": sum(bool(_wert(e, "content")) for e in eintraege), "mit_lesbarem_datum": len(zeiten),
             "unterhaltungen": len({_wert(e, "conversation id") for e in eintraege} - {""})}
    if ich:
        werte |= {"gesendet": absender.count(ich), "empfangen": sum(a not in ("", ich) for a in absender)}
    if zeiten:
        werte |= {"aelteste": min(zeiten).date().isoformat(), "in_24_monaten": sum(z > jetzt - timedelta(days=731) for z in zeiten),
                  "neueste_vor_stunden": round((jetzt - max(zeiten)).total_seconds() / 3600, 1)}
    return werte


def _voller_name(eintrag: dict) -> str:
    return " ".join(f"{_wert(eintrag, 'first name')} {_wert(eintrag, 'last name')}".split()).casefold()


def kontakte_zaehlen(eintraege: list[dict]) -> dict:
    namen = collections.Counter(filter(None, map(_voller_name, eintraege)))
    felder = {"mit_profil": ("url", "profile url"), "mit_datum": ("connected on",), "mit_mailadresse": ("email address",),
              "mit_firma": ("company",), "mit_position": ("position",)}
    return {"mit_name": sum(namen.values()), "name_nur_einmal": sum(z == 1 for z in namen.values()),
            **{k: sum(bool(_wert(e, *f)) for e in eintraege) for k, f in felder.items()}}


def aenderungen_zaehlen(ereignisse: list[dict]) -> dict:
    nachrichten = [e for e in ereignisse if e.get("resourceName") == "messages"]
    verzug = [(e["processedAt"] - e["capturedAt"]) / 1000 for e in nachrichten if e.get("processedAt") and e.get("capturedAt")]
    # Gesendet heißt: Handelnder ist der Besitzer. Das ist aus der Feldbeschreibung abgeleitet, nicht von LinkedIn bestätigt.
    neu = [e for e in nachrichten if e.get("method") == "CREATE" and e.get("actor") and e.get("owner")]
    werte = {"ereignisse": len(ereignisse), "arten": _namen(e.get("resourceName") for e in ereignisse), "nachrichten": len(nachrichten),
             "neu_gesendet": sum(e["actor"] == e["owner"] for e in neu), "neu_empfangen": sum(e["actor"] != e["owner"] for e in neu)}
    if verzug:
        werte |= {"verzug_mitte_s": round(statistics.median(verzug), 1), "verzug_hoechstens_s": round(max(verzug), 1)}
    return werte


def _versuch(messung) -> dict:
    beginn = time.monotonic()
    try:
        werte = messung()
    except LinkedInFehler as f:
        werte = {"gestoert": f.grund, "code": f.code}
    except Exception as f:  # nur die Art; der Text könnte Inhalte enthalten
        werte = {"fehler": type(f).__name__}
    return {"dauer_s": round(time.monotonic() - beginn, 1), **werte}


def messen(token: str, jetzt: datetime | None = None) -> dict:
    jetzt, ich = jetzt or datetime.now(timezone.utc), ""

    def bereich_messen(bereich: str) -> dict:
        nonlocal ich
        eintraege, seiten = bestand(token, bereich)
        werte = {"eintraege": len(eintraege), "seiten": seiten, "felder": _namen(k for e in eintraege for k in e)}
        if bereich == "PROFILE" and eintraege:
            ich = _voller_name(eintraege[0])
        if bereich == "INBOX":
            werte |= nachrichten_zaehlen(eintraege, ich, jetzt)
        if bereich == "CONNECTIONS":
            werte |= kontakte_zaehlen(eintraege)
        return werte

    ergebnis = {b: _versuch(lambda b=b: bereich_messen(b)) for b in BEREICHE}
    ergebnis["Zustimmung"] = _versuch(lambda: {"eintraege": len(abfragen(token, "memberAuthorizations", q="memberAndApplication")["elements"])})
    ergebnis["Änderungen"] = _versuch(lambda: aenderungen_zaehlen(aenderungen(token, jetzt)))
    return ergebnis


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("datei", type=Path)
    zugang = quellen.datei_lesen(p.parse_args().datei).get(SCHLUESSEL, "")
    if not zugang:
        raise SystemExit("Kein LinkedIn-Zugang eingetragen.")
    for titel, zahlen in messen(zugang).items():
        print(titel, zahlen, sep="\n  ")
