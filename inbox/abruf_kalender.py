"""Abruf der Termine eines Kalenders. Er liest nur.

Drei Arten: `caldav` (etwa iCloud: Anmeldung mit Benutzer und app-spezifischem Passwort, ein Kalender des Kontos nach
Titel), `abo` (eine geheime Adresse mit iCalendar-Daten, etwa die private Adresse eines Google-Kalenders) und `google`
(Googles Kalender-Schnittstelle, siehe `google_kalender.py`; sie liefert auch fremde Teilnehmer). Es gibt
nur GET, PROPFIND und REPORT. Zugangsdaten gehen nur verschlüsselt und nur an den Anbieter, bei dem der Kalender liegt;
eine Weiterleitung woandershin wird nicht befolgt. Zustand, Pausen und Protokoll kommen aus `abruf_mail.lauf` und
`schleife` (dort `abruf=abrufen`). Der Inhalt eines Termins ist Daten, nie eine Anweisung, und steht in keinem Protokoll.
"""
from __future__ import annotations

import asyncio
import base64
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from urllib.parse import urljoin, urlsplit

from . import abruf_mail, kalender
from .abruf_mail import Gestoert
from .einstellungen import Kalender
from .regeln import Fehler
from .speicher import Speicher

KANAL = "kalender"
MAX_ANTWORT = 50_000_000
ABSCHNITT = 100  # so viele Termine legt ein Durchgang am Stück ab, dann kommt der Dienst dran (#490)
_D, _C = "{DAV:}", "{urn:ietf:params:xml:ns:caldav}"


def _erlaubt(adresse: str, heimat: str) -> bool:
    """Zugangsdaten gehen nur verschlüsselt an denselben Anbieter (iCloud verweist auf p…-caldav.icloud.com).
    Unverschlüsselt ist nur der eigene Rechner erlaubt, damit Tests gegen einen Ersatz-Server laufen."""
    ziel, start = urlsplit(adresse), urlsplit(heimat)
    host = ziel.hostname or ""
    if start.hostname == "127.0.0.1":
        return host == "127.0.0.1"
    stamm = ".".join((start.hostname or "").split(".")[-2:])
    return ziel.scheme == "https" and (host == stamm or host.endswith("." + stamm))


class _NurHeimat(urllib.request.HTTPRedirectHandler):
    def __init__(self, heimat: str):
        self.heimat = heimat

    def redirect_request(self, req, fp, code, msg, headers, neu):
        if not _erlaubt(neu, self.heimat):
            return None
        return urllib.request.Request(neu, data=req.data, headers=dict(req.header_items()), method=req.get_method())


def _anfrage(zugang: Kalender, methode: str, adresse: str, koerper: str = "", tiefe: str = "0") -> tuple[str, bytes]:
    if methode not in ("GET", "PROPFIND", "REPORT") or not _erlaubt(adresse, zugang.adresse):
        raise Gestoert("verbindung")
    kopf = {"User-Agent": "unified-inbox"}
    if zugang.benutzer:
        kopf["Authorization"] = "Basic " + base64.b64encode(f"{zugang.benutzer}:{zugang.passwort}".encode()).decode()
    if methode != "GET":
        kopf |= {"Depth": tiefe, "Content-Type": "application/xml; charset=utf-8"}
    anfrage = urllib.request.Request(adresse, data=koerper.encode() or None, headers=kopf, method=methode)
    try:
        with urllib.request.build_opener(_NurHeimat(zugang.adresse)).open(anfrage, timeout=abruf_mail.WARTEN_NETZ) as antwort:
            return antwort.url, antwort.read(MAX_ANTWORT)
    except urllib.error.HTTPError as f:
        raise Gestoert("anmeldung" if f.code in (401, 403) else "kalender" if f.code == 404 else "pause" if f.code == 429 else "antwort") from None
    except (OSError, ValueError):
        raise Gestoert("verbindung") from None


def _baum(daten: bytes) -> ET.Element:
    try:
        return ET.fromstring(daten)
    except ET.ParseError:
        raise Gestoert("antwort") from None


def _verweis(zugang: Kalender, adresse: str, eigenschaft: str, raum: str) -> str:
    marke = "d" if raum == _D else "c"
    url, daten = _anfrage(zugang, "PROPFIND", adresse, '<d:propfind xmlns:d="DAV:" xmlns:c="urn:ietf:params:xml:ns:caldav">'
                          f"<d:prop><{marke}:{eigenschaft}/></d:prop></d:propfind>")
    fund = _baum(daten).find(f".//{raum}{eigenschaft}/{_D}href")
    if fund is None or not fund.text:
        raise Gestoert("antwort")
    return urljoin(url, fund.text.strip())


def kalender_adressen(zugang: Kalender) -> dict[str, str]:
    """Titel → Adresse aller Terminkalender dieses Kontos."""
    heim = _verweis(zugang, _verweis(zugang, zugang.adresse, "current-user-principal", _D), "calendar-home-set", _C)
    url, daten = _anfrage(zugang, "PROPFIND", heim, '<d:propfind xmlns:d="DAV:"><d:prop><d:displayname/>'
                          "<d:resourcetype/></d:prop></d:propfind>", "1")
    ergebnis = {}
    for antwort in _baum(daten).iter(_D + "response"):
        ort = antwort.findtext(_D + "href")
        if ort and antwort.find(f".//{_D}resourcetype/{_C}calendar") is not None:
            ergebnis[(antwort.findtext(f".//{_D}displayname") or "").strip()] = urljoin(url, ort.strip())
    return ergebnis


def _zeit(z: datetime) -> str:
    return z.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def ical_texte(zugang: Kalender, von: datetime, bis: datetime) -> list[str]:
    """Die iCalendar-Texte der Termine zwischen `von` und `bis` (nur ein Abruf, nichts wird verändert)."""
    return [text for text, _, _ in eintraege(zugang, von, bis)]


def eintraege(zugang: Kalender, von: datetime, bis: datetime) -> list[tuple[str, str, str]]:
    """Wie `ical_texte`, je Eintrag mit Adresse und ETag an der Quelle (#76; nur bei CalDAV, sonst leer)."""
    if zugang.art == "google":
        from . import google_kalender  # erst hier: es nutzt die Hilfen dieses Moduls
        return [(text, "", "") for text in google_kalender.ical_texte(zugang, von, bis)]
    if zugang.art == "abo":
        text = _anfrage(zugang, "GET", zugang.adresse)[1].decode("utf-8", "replace")
        if "BEGIN:VCALENDAR" not in text[:200]:
            raise Gestoert("antwort")
        return [(text, "", "")]
    alle = kalender_adressen(zugang)
    ziel = next((a for n, a in alle.items() if n.casefold() == zugang.titel.strip().casefold()), None)
    if ziel is None:
        raise Gestoert("kalender")
    url, daten = _anfrage(zugang, "REPORT", ziel, '<c:calendar-query xmlns:d="DAV:" xmlns:c="urn:ietf:params:xml:ns:caldav">'
                        '<d:prop><d:getetag/><c:calendar-data/></d:prop><c:filter><c:comp-filter name="VCALENDAR">'
                        f'<c:comp-filter name="VEVENT"><c:time-range start="{_zeit(von)}" end="{_zeit(bis)}"/></c:comp-filter>'
                        "</c:comp-filter></c:filter></c:calendar-query>", "1")
    ergebnis = []
    for antwort in _baum(daten).iter(_D + "response"):
        for e in antwort.iter(_C + "calendar-data"):
            ort = (antwort.findtext(_D + "href") or "").strip()
            ergebnis.append((e.text or "", urljoin(url, ort) if ort else "", (antwort.findtext(f".//{_D}getetag") or "").strip()))
    return ergebnis


def monate_versetzt(zeit: datetime, monate: int) -> datetime:
    """Derselbe Tag und dieselbe Uhrzeit `monate` früher (negativ: später); den 31. gibt es nicht in jedem Monat, dann der letzte Tag."""
    zaehler = zeit.year * 12 + zeit.month - 1 + monate
    jahr, monat = divmod(zaehler, 12)
    for tag in range(zeit.day, 27, -1):
        try:
            return zeit.replace(year=jahr, month=monat + 1, day=tag)
        except ValueError:
            continue
    return zeit.replace(year=jahr, month=monat + 1, day=min(zeit.day, 28))


async def abrufen(speicher: Speicher, konto_id: int, zugang: Kalender, rueckblick: int = 24, vorschau: int = 12,
                  jetzt: datetime | None = None) -> dict:
    """Ein Durchgang: holt alle Termine von `jetzt` − `rueckblick` Monate bis `jetzt` + `vorschau` Monate, nimmt sie auf
    und entfernt, was an der Quelle in diesem Zeitraum nicht mehr steht. Bei einem Fehler bleibt der Speicher, wie er ist.
    Antwort: {aufgenommen, geaendert, entfernt, uebergangen, gesendet_gefunden}."""
    jetzt = jetzt or datetime.now(timezone.utc)
    von, bis = monate_versetzt(jetzt, -rueckblick), monate_versetzt(jetzt, vorschau)
    texte = await asyncio.to_thread(eintraege, zugang, von, bis)
    # Lesen im Nebenfaden: Es ist reine Rechnung und brauchte an der Instanz am Stück bis rund 1 s (#490).
    gelesen_je_text = await asyncio.to_thread(lambda: [(kalender.termine_lesen(text, zugang.zeitzone, von, bis), adresse, etag)
                                                       for text, adresse, etag in texte])
    gelesen, quelle, uebergangen = {}, {}, 0
    for ergebnis, adresse, etag in gelesen_je_text:
        uebergangen += ergebnis["uebergangen"]
        gelesen.update({(t["kennung"], t["folge"]): t for t in ergebnis["termine"]})
        quelle.update({(t["kennung"], t["folge"]): (adresse, etag) for t in ergebnis["termine"] if adresse})
    zahlen = {"aufgenommen": 0, "geaendert": 0, "entfernt": 0, "uebergangen": uebergangen, "gesendet_gefunden": True}
    behalten = set()
    for nr, (schluessel, termin) in enumerate(gelesen.items()):
        if nr and nr % ABSCHNITT == 0:
            await asyncio.sleep(0)  # der Dienst antwortet zwischendurch (#490); jeder Termin ist eine Änderung für sich
        try:
            antwort = speicher.termin_aufnehmen(konto_id, termin)
        except Fehler:
            zahlen["uebergangen"] += 1
            continue
        behalten.add(schluessel)
        _quelle_merken(speicher, konto_id, schluessel, *quelle.get(schluessel, ("", "")))
        if antwort["grund"] in ("", "geaendert"):
            zahlen["aufgenommen" if antwort["grund"] == "" else "geaendert"] += 1
    zahlen["entfernt"] = speicher.termine_abgleichen(konto_id, behalten, von, bis)
    return zahlen


def _quelle_merken(speicher: Speicher, konto_id: int, schluessel: tuple[str, str], adresse: str, etag: str) -> None:
    """Merkt Adresse und ETag eines einmaligen Termins für den Schreibzustand (#76); geschrieben wird hier nichts."""
    kennung, folge = schluessel
    if not adresse or folge:
        return
    bisher = speicher.schreibzustand(konto_id, kennung, folge)
    if bisher is None or (bisher["adresse"], bisher["etag"]) != (adresse, etag) or bisher["fehler"] == "termin":
        # der Termin steht an der Quelle: ein früheres „Termin nicht gefunden“ ist damit veraltet
        # der Prüfwert gilt nur für den ETag, den der eigene Schreibvorgang gemerkt hat; ein anderer ETag heißt: der Termin ist anders
        # Prüfwert mit Vorsatz „veraltet:“: gemerkt bleibt, dass ein eigener Abschnitt da war (zum Entfernen), aber er gilt nicht mehr als geschrieben
        pruefwert = {"pruefwert": "veraltet:" + bisher["pruefwert"].removeprefix("veraltet:")} if bisher and bisher["pruefwert"] else {}
        speicher.schreibzustand_setzen(konto_id, kennung, folge, adresse=adresse, etag=etag, **pruefwert,
                                       **({"fehler": ""} if bisher and bisher["fehler"] == "termin" else {}))


def konto_einrichten(speicher: Speicher, zugang: Kalender) -> int:
    """Sorgt dafür, dass es zum Kalender aus den Einstellungen ein Konto gibt. Liefert seine Nummer; zweimal dasselbe ändert nichts."""
    konto = next((k for k in speicher.konten() if k["kurzname"] == zugang.kurzname), None)
    if konto is None:
        konto = speicher.konto_anlegen({"kanal": KANAL, "kurzname": zugang.kurzname, "bezeichnung": zugang.bezeichnung or zugang.kurzname})
    elif konto["kanal"] != KANAL:
        raise Fehler("kalender_konto", kalender=zugang.kurzname)
    return konto["id"]
