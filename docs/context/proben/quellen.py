"""Probe zur Erkundung (#1): Postfächer und Kalender nur lesend messen. Ausgabe sind nur Zahlen, nie Inhalte.

Aufruf im Ordner des Repos:
    python docs/context/proben/quellen.py <einstellungen.env> [--monate 1] [--name kurzname]

Je Postfach: Anmeldung, Ordner „Gesendet“, Zahl und Größe der Mails über 24 Monate (nur Größenangaben, kein Inhalt),
dazu ein echter Abruf der letzten `--monate` Monate in eine Wegwerf-Datenbank (Dauer, Platz, Einstufung). Je Kalender:
Zahl der Termine, davon mit Teilnehmern und Kennung. Die Quellen laufen gleichzeitig.

Am Postfach nur EXAMINE und PEEK (über inbox/abruf_mail.py), am Kalender nur GET, PROPFIND und REPORT.
Die Angaben INBOX_KALENDER_… sind vorläufig; Paket 6 legt sie endgültig fest.
"""
from __future__ import annotations

import argparse
import asyncio
import base64
import collections
import re
import sys
import tempfile
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urljoin, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from inbox import abruf_mail, einstellungen  # noqa: E402
from inbox.abruf_mail import EINGANG, MAIL_HOECHSTENS, Gestoert, ImapPostfach, seit_datum  # noqa: E402
from inbox.speicher import Speicher  # noqa: E402

RUECKBLICK = 24
TAGESGRENZE = 2_000_000_000  # Google sperrt ab 2.500 MB je Tag; darunter bleibt Luft für die übrigen Geräte
_GROESSE = re.compile(rb"RFC822\.SIZE (\d+)")
_D, _C = "{DAV:}", "{urn:ietf:params:xml:ns:caldav}"


@dataclass(frozen=True)
class Kalender:
    kurzname: str
    art: str  # „caldav“ oder „abo“
    adresse: str = field(repr=False)  # bei „abo“ selbst ein Geheimnis
    benutzer: str = ""
    passwort: str = field(default="", repr=False)
    titel: str = ""  # Name des Kalenders beim Anbieter (nur caldav)


def datei_lesen(pfad: Path) -> dict[str, str]:
    """Zeilen NAME=wert, der Wert wörtlich (wie betrieb/einstellungen.beispiel es verlangt)."""
    if not pfad.exists():
        return {}
    zeilen = (z for z in pfad.read_text("utf-8").split("\n") if z.strip() and not z.startswith("#"))
    return dict(z.split("=", 1) for z in zeilen if "=" in z)


def kalender_laden(werte: dict[str, str]) -> list[Kalender]:
    ergebnis = []
    for name in filter(None, werte.get("INBOX_KALENDER", "").split(",")):
        vorsatz = "INBOX_KALENDER_" + name.upper().replace("-", "_") + "_"
        a = {k: werte.get(vorsatz + k, "") for k in ("ART", "ADRESSE", "BENUTZER", "PASSWORT", "TITEL")}
        ergebnis.append(Kalender(name, a["ART"], a["ADRESSE"], a["BENUTZER"], a["PASSWORT"], a["TITEL"]))
    return ergebnis


# ---- Postfach ----------------------------------------------------------------------------------------------------

def _groessen(postfach: ImapPostfach, nummern: list[int]) -> list[int]:
    groessen = []
    for i in range(0, len(nummern), 500):
        menge = ",".join(map(str, nummern[i:i + 500]))
        for stueck in postfach._befehl("antwort", postfach.imap.uid, "FETCH", menge, "(RFC822.SIZE)"):
            treffer = _GROESSE.search(stueck if isinstance(stueck, bytes) else b"")
            if treffer:
                groessen.append(int(treffer.group(1)))
    return groessen


def anmeldung_pruefen(zugang: einstellungen.Postfach, verbinden=None) -> str:
    """Leerer Text, wenn die Anmeldung klappt, sonst der Grund (`anmeldung`, `verbindung`, `antwort`)."""
    postfach = ImapPostfach(zugang, verbinden)
    try:
        postfach.anmelden()
        postfach.abmelden()
        return ""
    except Gestoert as f:
        return f.grund
    finally:
        postfach.trennen()


def postfach_messen(zugang, monate: int = 1, verbinden=None, jetzt: datetime | None = None) -> dict:
    jetzt = jetzt or datetime.now(timezone.utc)
    werte, stichprobe = {}, 0
    postfach = ImapPostfach(zugang, verbinden)
    beginn = time.monotonic()
    try:
        postfach.anmelden()
        werte["anmeldung_s"] = round(time.monotonic() - beginn, 2)
        gesendet = postfach.ordner_gesendet()
        werte["gesendet_gefunden"] = gesendet is not None
        for rolle, ordner in (("eingang", EINGANG), ("gesendet", gesendet)):
            if ordner is None:
                continue
            postfach.oeffnen(ordner)
            groessen = _groessen(postfach, postfach.nummern(0, seit_datum(jetzt, RUECKBLICK)))
            werte[rolle] = {"mails": len(groessen), "mb": round(sum(groessen) / 1e6, 1),
                            "ueber_10_mb": sum(g > MAIL_HOECHSTENS for g in groessen)}
            auswahl = _groessen(postfach, postfach.nummern(0, seit_datum(jetzt, monate)))
            stichprobe += sum(min(g, MAIL_HOECHSTENS) for g in auswahl)
        postfach.abmelden()
    except Gestoert as f:
        return {**werte, "gestoert": f.grund}
    finally:
        postfach.trennen()
    if stichprobe > TAGESGRENZE:
        return {**werte, "abruf": "ausgelassen, Datenmenge über der Tagesgrenze"}
    werte["abruf"] = _abruf_messen(zugang, monate, verbinden, jetzt, stichprobe)
    return werte


def _abruf_messen(zugang, monate, verbinden, jetzt, menge) -> dict:
    """Echter Abruf in eine Datenbank, die danach samt Inhalt verschwindet."""
    with tempfile.TemporaryDirectory(prefix="inbox-probe-") as ordner:
        speicher = Speicher(str(Path(ordner) / "probe.sqlite"))
        try:
            konto = abruf_mail.konto_einrichten(speicher, zugang)
            beginn = time.monotonic()
            ergebnis = asyncio.run(abruf_mail.abrufen(speicher, konto, zugang, monate, verbinden, jetzt))
            dauer = time.monotonic() - beginn
            arten = speicher.db.execute(
                "SELECT u.art, count(*) FROM nachrichten n JOIN unterhaltungen u ON u.id = n.unterhaltung_id GROUP BY u.art")
            arten = {art: zahl for art, zahl in arten}
            speicher.db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
            platz = (Path(ordner) / "probe.sqlite").stat().st_size
        except Gestoert as f:
            return {"gestoert": f.grund}
        finally:
            speicher.schliessen()
    return {"monate": monate, "mails": ergebnis["aufgenommen"], "doppelt": ergebnis["doppelt"], "mb_geholt": round(menge / 1e6, 1),
            "dauer_s": round(dauer, 1), "datenbank_mb": round(platz / 1e6, 2), "einstufung_der_faeden": arten}


# ---- Kalender ----------------------------------------------------------------------------------------------------

class KalenderFehler(Exception):
    """`grund`: `anmeldung`, `verbindung`, `antwort` oder `kalender` (diesen Namen gibt es dort nicht)."""

    def __init__(self, grund: str):
        super().__init__(grund)
        self.grund = grund


def _erlaubt(adresse: str, heimat: str) -> bool:
    """Zugangsdaten gehen nur verschlüsselt und nur an denselben Anbieter (iCloud verweist auf p…-caldav.icloud.com)."""
    ziel, start = urlsplit(adresse), urlsplit(heimat)
    stamm = ".".join((start.hostname or "").split(".")[-2:])
    host = ziel.hostname or ""
    if start.hostname == "127.0.0.1":  # nur in den Tests
        return host == "127.0.0.1"
    return ziel.scheme == "https" and (host == stamm or host.endswith("." + stamm))


class _NurHeimat(urllib.request.HTTPRedirectHandler):
    def __init__(self, heimat):
        self.heimat = heimat

    def redirect_request(self, req, fp, code, msg, headers, neu):
        if not _erlaubt(neu, self.heimat):
            return None
        return urllib.request.Request(neu, data=req.data, headers=dict(req.header_items()), method=req.get_method())


def _anfrage(kalender: Kalender, methode: str, adresse: str, koerper: str = "", tiefe: str = "0") -> tuple[str, bytes]:
    if methode not in ("GET", "PROPFIND", "REPORT") or not _erlaubt(adresse, kalender.adresse):
        raise KalenderFehler("verbindung")
    kopf = {"User-Agent": "kalender-probe"}
    if kalender.benutzer:
        kopf["Authorization"] = "Basic " + base64.b64encode(f"{kalender.benutzer}:{kalender.passwort}".encode()).decode()
    if methode != "GET":
        kopf |= {"Depth": tiefe, "Content-Type": "application/xml; charset=utf-8"}
    anfrage = urllib.request.Request(adresse, data=koerper.encode() or None, headers=kopf, method=methode)
    try:
        with urllib.request.build_opener(_NurHeimat(kalender.adresse)).open(anfrage, timeout=30) as antwort:
            return antwort.url, antwort.read(50_000_000)
    except urllib.error.HTTPError as f:
        raise KalenderFehler("anmeldung" if f.code in (401, 403, 404) else "antwort") from None
    except (OSError, ValueError):
        raise KalenderFehler("verbindung") from None


def _baum(daten: bytes) -> ET.Element:
    try:
        return ET.fromstring(daten)
    except ET.ParseError:
        raise KalenderFehler("antwort") from None


def _verweis(kalender, adresse, eigenschaft, raum) -> str:
    marke = "d" if raum == _D else "c"
    url, daten = _anfrage(kalender, "PROPFIND", adresse, '<d:propfind xmlns:d="DAV:" xmlns:c="urn:ietf:params:xml:ns:caldav">'
                          f"<d:prop><{marke}:{eigenschaft}/></d:prop></d:propfind>")
    fund = _baum(daten).find(f".//{raum}{eigenschaft}/{_D}href")
    if fund is None or not fund.text:
        raise KalenderFehler("antwort")
    return urljoin(url, fund.text.strip())


def caldav_kalender(kalender: Kalender) -> dict[str, str]:
    """Name → Adresse aller Terminkalender dieses Kontos."""
    ich = _verweis(kalender, kalender.adresse, "current-user-principal", _D)
    heim = _verweis(kalender, ich, "calendar-home-set", _C)
    url, daten = _anfrage(kalender, "PROPFIND", heim, '<d:propfind xmlns:d="DAV:"><d:prop><d:displayname/>'
                          "<d:resourcetype/></d:prop></d:propfind>", "1")
    ergebnis = {}
    for antwort in _baum(daten).iter(_D + "response"):
        if antwort.find(f".//{_D}resourcetype/{_C}calendar") is not None:
            ergebnis[(antwort.findtext(f".//{_D}displayname") or "").strip()] = urljoin(url, antwort.findtext(_D + "href").strip())
    return ergebnis


def ical_texte(kalender: Kalender, jetzt: datetime | None = None) -> list[str]:
    if kalender.art == "abo":
        text = _anfrage(kalender, "GET", kalender.adresse)[1].decode("utf-8", "replace")
        if "BEGIN:VCALENDAR" not in text[:200]:
            raise KalenderFehler("antwort")
        return [text]
    alle = caldav_kalender(kalender)
    ziel = next((a for n, a in alle.items() if n.casefold() == kalender.titel.strip().casefold()), None)
    if ziel is None:
        raise KalenderFehler("kalender")
    seit = ((jetzt or datetime.now(timezone.utc)) - timedelta(days=731)).strftime("%Y%m%dT000000Z")
    _, daten = _anfrage(kalender, "REPORT", ziel, '<c:calendar-query xmlns:d="DAV:" xmlns:c="urn:ietf:params:xml:ns:caldav">'
                        "<d:prop><c:calendar-data/></d:prop><c:filter><c:comp-filter name=\"VCALENDAR\">"
                        f'<c:comp-filter name="VEVENT"><c:time-range start="{seit}"/></c:comp-filter>'
                        "</c:comp-filter></c:filter></c:calendar-query>", "1")
    return [e.text or "" for e in _baum(daten).iter(_C + "calendar-data")]


def termine_zaehlen(texte: list[str], eigene: set[str] | None = None) -> dict:
    """Nur Zahlen. „Besitzer“ ist `eigene`, sonst die Adresse in X-WR-CALNAME (so benennt Google das Abo)."""
    zahlen, kennungen = collections.Counter(), set()
    for text in texte:
        text = re.sub(r"\r?\n[ \t]", "", text).replace("\r", "")
        besitzer = {a.casefold() for a in (eigene or set(re.findall(r"^X-WR-CALNAME:(\S+@\S+)$", text, re.M)))}
        for termin in re.findall(r"^BEGIN:VEVENT$(.*?)^END:VEVENT$", text, re.M | re.S):
            namen = [re.split("[;:]", zeile, maxsplit=1)[0].upper() for zeile in termin.strip().split("\n")]
            kennungen |= set(re.findall(r"^UID[^:]*:(.+)$", termin, re.M))
            gaeste = {a.casefold() for a in re.findall(r"^ATTENDEE[^\n]*?:mailto:([^\s;]+)$", termin, re.M | re.I)}
            zahlen.update(termine=1, mit_kennung="UID" in namen, mit_teilnehmern="ATTENDEE" in namen,
                          teilnehmer=namen.count("ATTENDEE"), mit_organisator="ORGANIZER" in namen,
                          nur_besitzer_als_teilnehmer=bool(gaeste) and gaeste <= besitzer,
                          mit_anderen_teilnehmern=bool(gaeste - besitzer),
                          wiederkehrend="RRULE" in namen, einzelne_ausnahmen="RECURRENCE-ID" in namen)
    return {**{k: int(v) for k, v in zahlen.items()}, "verschiedene_kennungen": len(kennungen)}


def kalender_messen(kalender: Kalender, jetzt: datetime | None = None) -> dict:
    beginn = time.monotonic()
    try:
        texte = ical_texte(kalender, jetzt)
    except KalenderFehler as f:
        return {"gestoert": f.grund}
    return {"dauer_s": round(time.monotonic() - beginn, 1), "mb": round(sum(map(len, texte)) / 1e6, 2), **termine_zaehlen(texte, {kalender.benutzer} if "@" in kalender.benutzer else None)}


async def messen(werte: dict[str, str], monate: int, name: str = "") -> dict:
    aufgaben = {}
    for p in einstellungen.laden(werte).postfaecher:
        aufgaben["Postfach " + p.kurzname] = (p.kurzname, postfach_messen, p, monate)
    for k in kalender_laden(werte):
        aufgaben["Kalender " + k.kurzname] = (k.kurzname, kalender_messen, k)
    aufgaben = {t: a[1:] for t, a in aufgaben.items() if name in ("", a[0])}
    ergebnisse = await asyncio.gather(*(asyncio.to_thread(*a) for a in aufgaben.values()), return_exceptions=True)
    # Von einem unerwarteten Fehler kommt nur die Art heraus; sein Text könnte Inhalte enthalten.
    return {t: {"fehler": type(e).__name__} if isinstance(e, BaseException) else e for t, e in zip(aufgaben, ergebnisse)}


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("datei", type=Path)
    p.add_argument("--monate", type=int, default=1)
    p.add_argument("--name", default="")
    a = p.parse_args()
    for titel, zahlen in asyncio.run(messen(datei_lesen(a.datei), a.monate, a.name)).items():
        print(titel, zahlen, sep="\n  ")
