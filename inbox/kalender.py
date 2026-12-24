"""Kalenderdaten lesen: aus Text im iCalendar-Format (RFC 5545) werden Termine nach dem Vertrag des Speichers.

Hier gibt es weder Netz noch Datenbank. Was in einem Kalender steht, ist Daten fremder Herkunft: Es wird gelesen,
gesäubert und gekürzt, nie als Anweisung verstanden. Ein kaputter Eintrag wird übergangen und gezählt, die anderen
werden gelesen. Wiederholungsregeln löst `serien.py` im Zeitraum auf (#17).
"""
from __future__ import annotations

import re
import unicodedata
import zoneinfo
from datetime import date, datetime, timedelta, timezone
from functools import cached_property, lru_cache

from . import regeln, serien
from .regeln import Fehler

TEILNEHMER_HOECHSTENS = 500
TITEL_HOECHSTENS = 500  # auch für den Ort; dieselbe Grenze wie im Speicher
NAME_HOECHSTENS = 200
# Name, Zusätze, Wert; der Wert beginnt am ersten Doppelpunkt außerhalb von Anführungszeichen. Zusätze beginnen mit „;“:
# So überschneiden sich die Gruppen nicht, und auch eine riesige kaputte Zeile kostet nur Zeit nach ihrer Länge.
_ZEILE = re.compile(r'([A-Za-z0-9-]+)\s*((?:;(?:[^":]|"[^"]*")*)?):(.*)$')
_ZUSATZ = re.compile(r';\s*([A-Za-z0-9-]+)\s*=((?:[^";]|"[^"]*")*)')
_ZEIT = re.compile(r"(\d{8})(?:T(\d{6})(Z?))?", re.ASCII)
_DAUER = re.compile(r"\+?P(?=[\dT])(?:(\d{1,6})W)?(?:(\d{1,6})D)?"
                    r"(?:T(?=\d)(?:(\d{1,6})H)?(?:(\d{1,6})M)?(?:(\d{1,6})S)?)?", re.ASCII)


class _Teil:
    """Ein Abschnitt (BEGIN … END) mit seinen eigenen Zeilen: Name in Großbuchstaben, Zusätze, Wert."""

    def __init__(self, art: str, kalender: "_Teil | None"):
        self.art, self.kalender = art, kalender
        self.zeilen: list[tuple[str, dict, str]] = []

    def alle(self, name: str) -> list[tuple[dict, str]]:
        return [(zusaetze, wert) for n, zusaetze, wert in self.zeilen if n == name]

    def erste(self, name: str) -> tuple[dict, str] | None:
        return next(iter(self.alle(name)), None)

    def wert(self, name: str) -> str:
        return (self.erste(name) or ({}, ""))[1]

    @cached_property
    def zone(self) -> str:
        return self.wert("X-WR-TIMEZONE").strip()


def _zerlegen(text: str) -> list[_Teil]:
    """Die Termine des Textes. Zeilen eines inneren Abschnitts (etwa einer Erinnerung) zählen nicht zum Termin."""
    termine, offen, kalender = [], [], None
    for zeile in re.split(r"\r\n|\n|\r", re.sub(r"\r?\n[ \t]", "", text.removeprefix("\ufeff"))):
        zeile = zeile.strip()
        oben = zeile[:50].upper()
        if oben.startswith("UID"):  # hier zählt die Schreibweise der Mail, und die trennt auch an seltenen Zeilenzeichen
            zeile = zeile.splitlines()[0]
        if oben.startswith("BEGIN:"):
            teil = _Teil(oben[6:].strip(), kalender)
            offen.append(teil)
            if teil.art == "VCALENDAR":
                kalender = teil
            elif teil.art == "VEVENT":
                termine.append(teil)
        elif oben.startswith("END:"):
            if offen:
                offen.pop()
        elif offen and offen[-1].art in ("VCALENDAR", "VEVENT") and (treffer := _ZEILE.match(zeile)):
            zusaetze = {n.upper(): w.replace('"', "").strip() for n, w in _ZUSATZ.findall(treffer[2])}
            offen[-1].zeilen.append((treffer[1].upper(), zusaetze, treffer[3]))
    return termine


# ---- Texte und Personen ----------------------------------------------------------------------------------------------

def _einzeilig(wert: str, laenge: int) -> str:
    """Text ohne Steuerzeichen und Umbrüche, gekürzt."""
    wert = "".join(" " if unicodedata.category(z) == "Cc" else z for z in wert[:20_000])
    return " ".join(regeln.lesbar(wert).split())[:laenge].rstrip()


def _freitext(wert: str) -> str:
    offen = re.sub(r"\\([\\;,nN])", lambda t: "\n" if t[1] in "nN" else t[1], wert[:20_000])
    return _einzeilig(offen, TITEL_HOECHSTENS)


def _kennung(teil: _Teil) -> str:
    """Termin-Kennung in derselben Schreibweise wie `mail.termin_kennung_lesen`: Maskierungen bleiben stehen."""
    kennung = " ".join(regeln.lesbar(teil.wert("UID")).split())[:1000]
    if not kennung:
        raise ValueError("ohne Kennung")
    return kennung


def _person(zusaetze: dict, wert: str) -> dict | None:
    """Person zu ORGANIZER oder ATTENDEE; nichts bei Räumen, Geräten, Kalender-Adressen und ohne gültige Adresse."""
    if zusaetze.get("CUTYPE", "").upper() in ("ROOM", "RESOURCE"):
        return None
    adressen = []
    wert = wert.strip()
    for angabe in (wert[7:] if wert[:7].lower() == "mailto:" else "", zusaetze.get("EMAIL", "")):
        try:
            adressen.append(regeln.mailadresse_lesen(angabe))
        except Fehler:
            continue
    if not adressen or any(re.search(r"[@.]calendar\.google\.com$", a) for a in adressen):
        return None
    return {"art": "mail", "wert": adressen[0], "name": _einzeilig(zusaetze.get("CN", ""), NAME_HOECHSTENS)}


# PARTSTAT am ATTENDEE; fehlt die Angabe oder steht etwas anderes da (etwa DELEGATED), ist die Zusage unbekannt (None).
_ZUSAGEN = {"ACCEPTED": "zugesagt", "DECLINED": "abgesagt", "TENTATIVE": "vielleicht", "NEEDS-ACTION": "offen"}


def _teilnehmer(teil: _Teil) -> list[dict]:
    personen: dict[str, dict] = {}
    for zusaetze, wert in teil.alle("ATTENDEE"):
        person = _person(zusaetze, wert)
        if person:
            person["zusage"] = _ZUSAGEN.get(zusaetze.get("PARTSTAT", "").strip().upper())
            personen.setdefault(person["wert"], person)
        if len(personen) >= TEILNEHMER_HOECHSTENS:
            break
    return list(personen.values())


# ---- Zeiten ----------------------------------------------------------------------------------------------------------

@lru_cache(maxsize=1)
def _zonen() -> frozenset[str]:
    # „localtime“ wäre die Zone des Servers, „Factory“ ein Platzhalter: beides hieße raten.
    return frozenset(zoneinfo.available_timezones() - {"localtime", "Factory"})


def _zone(name: str) -> zoneinfo.ZoneInfo:
    if name not in _zonen():
        raise ValueError("unbekannte Zeitzone")
    return zoneinfo.ZoneInfo(name)


def _zeit(angabe: tuple[dict, str] | None, ortszone: str) -> date | datetime:
    """Tag oder Zeitpunkt mit Zone; ValueError, wenn die Angabe fehlt, kaputt ist oder ihre Zone unbekannt."""
    zusaetze, wert = angabe or ({}, "")
    treffer = _ZEIT.fullmatch(wert.strip())
    if not treffer:
        raise ValueError("kein Datum")
    if treffer[2] is None:
        return datetime.strptime(treffer[1], "%Y%m%d").date()
    zeit = datetime.strptime(treffer[1] + treffer[2], "%Y%m%d%H%M%S")
    return zeit.replace(tzinfo=timezone.utc if treffer[3] else _zone(zusaetze.get("TZID") or ortszone))


def _nach_dauer(beginn: date | datetime, wert: str) -> date | datetime:
    """Beginn plus Dauer: Wochen und Tage zählen nach Ortszeit (auch über die Zeitumstellung), Stunden genau."""
    treffer = _DAUER.fullmatch(wert.strip().upper())
    if not treffer:
        raise ValueError("keine Dauer")
    wochen, tage, stunden, minuten, sekunden = (int(z or 0) for z in treffer.groups())
    rest = timedelta(hours=stunden, minutes=minuten, seconds=sekunden)
    ende = beginn + timedelta(weeks=wochen, days=tage)
    if isinstance(ende, datetime):
        return ende.astimezone(timezone.utc) + rest
    if rest:
        raise ValueError("Uhrzeit bei ganztägigem Termin")
    return ende


def _ende(teil: _Teil, beginn: date | datetime, ortszone: str) -> date | datetime:
    if teil.erste("DTEND"):
        ende = _zeit(teil.erste("DTEND"), ortszone)
    elif teil.erste("DURATION"):
        ende = _nach_dauer(beginn, teil.wert("DURATION"))
    else:
        return beginn
    if isinstance(ende, datetime) and isinstance(beginn, datetime):
        # Erst umrechnen, dann vergleichen: In derselben Zone zählte sonst die Uhrzeit, auch in der Zeitumstellung.
        ende, beginn = ende.astimezone(timezone.utc), beginn.astimezone(timezone.utc)
    if isinstance(ende, datetime) != isinstance(beginn, datetime) or ende < beginn:
        raise ValueError("Ende passt nicht zum Beginn")
    # Bei Tagen ist das Ende im Kalender ausschließlich; gespeichert wird der letzte Tag selbst.
    return ende if isinstance(ende, datetime) or ende == beginn else ende - timedelta(days=1)


def _als_text(zeit: date | datetime) -> str:
    return regeln.zeitpunkt_lesen(zeit) if isinstance(zeit, datetime) else zeit.isoformat()


# ---- Der Termin ------------------------------------------------------------------------------------------------------

def _termin(teil: _Teil, zeitzone: str) -> dict:
    ortszone = (teil.kalender.zone if teil.kalender else "") or zeitzone
    beginn = _zeit(teil.erste("DTSTART"), ortszone)
    folge = teil.erste("RECURRENCE-ID")
    veranstalter = teil.erste("ORGANIZER")
    return {
        "kennung": _kennung(teil),
        "folge": _als_text(_zeit(folge, ortszone)) if folge else "",
        "titel": _freitext(teil.wert("SUMMARY")),
        "beginn": _als_text(beginn),
        "ende": _als_text(_ende(teil, beginn, ortszone)),
        "ganztags": not isinstance(beginn, datetime),
        "ort": _freitext(teil.wert("LOCATION")),
        "veranstalter": _person(*veranstalter) if veranstalter else None,
        "teilnehmer": _teilnehmer(teil),
        "abgesagt": teil.wert("STATUS").strip().upper() == "CANCELLED",
    }


def _zeiten(angaben: list[tuple[dict, str]], ortszone: str) -> list[date | datetime]:
    """EXDATE und RDATE: mehrere Zeilen, je Zeile eine Liste; eine Zeitspanne (PERIOD) wird nicht gelesen."""
    return [_zeit((zusaetze, stueck.strip()), ortszone) for zusaetze, wert in angaben for stueck in wert.split(",")]


def _serie(teil: _Teil, zeitzone: str, von: datetime, bis: datetime) -> list[dict]:
    """Die Einzeltermine eines Serien-Stamms im Zeitraum; ValueError, wenn die Serie nicht gelesen werden kann."""
    ortszone = (teil.kalender.zone if teil.kalender else "") or zeitzone
    basis, beginn = _termin(teil, zeitzone), _zeit(teil.erste("DTSTART"), ortszone)
    ende, ganz = _ende(teil, beginn, ortszone), not isinstance(beginn, datetime)
    laenge = ende - beginn if ganz else ende.astimezone(timezone.utc) - beginn.astimezone(timezone.utc)
    starts = serien.einzeltermine(beginn, teil.wert("RRULE").strip(), _zeiten(teil.alle("RDATE"), ortszone),
                                  _zeiten(teil.alle("EXDATE"), ortszone), laenge + timedelta(days=1) if ganz else laenge, von, bis)
    return [{**basis, "folge": _als_text(s), "beginn": _als_text(s),
             "ende": _als_text(s + laenge if ganz else s.astimezone(timezone.utc) + laenge)} for s in starts]


def _im_zeitraum(termin: dict, von: datetime, bis: datetime) -> bool:
    """Überschneidet sich der Termin (Zeiten wie gespeichert) mit [von, bis)?"""
    if termin["ganztags"]:
        anfang = datetime.fromisoformat(termin["beginn"]).replace(tzinfo=timezone.utc)
        schluss = datetime.fromisoformat(termin["ende"]).replace(tzinfo=timezone.utc) + timedelta(days=1)
    else:
        anfang, schluss = (datetime.fromisoformat(termin[f]) for f in ("beginn", "ende"))
    return anfang < bis and (schluss > von or anfang >= von)


def termine_lesen(text: str, zeitzone: str, von: datetime | None = None, bis: datetime | None = None) -> dict:
    """Liest Kalenderdaten: {termine, uebergangen}. Jeder Termin passt unverändert in `Speicher.termin_aufnehmen`.

    `zeitzone`: gilt für Zeiten ohne Zone, wenn der Kalender selbst keine nennt; `uebergangen`: Zahl der Einträge ohne
    Kennung, mit kaputter Zeit, unbekannter Zone oder einer Serie, die nicht aufgelöst werden kann (siehe `serien.py`).
    `von`/`bis` (Zeitpunkte mit Zone): Ist der Zeitraum gegeben, ersetzt jede Serie ihre Einzeltermine, die sich mit
    [von, bis) überschneiden; ein geänderter Einzeltermin (RECURRENCE-ID) gewinnt gegen den regulären. Ohne Zeitraum fehlen
    die Serien-Stämme und zählen nicht dazu. Steht ein Termin doppelt im Text, gilt die höhere SEQUENCE, bei Gleichstand
    der spätere Eintrag.
    """
    gelesen: dict[tuple[str, str], tuple[int, dict]] = {}
    uebergangen = 0
    for teil in _zerlegen(text):
        stamm = not teil.erste("RECURRENCE-ID") and (teil.erste("RRULE") or teil.erste("RDATE"))
        if stamm and (von is None or bis is None):
            continue
        try:
            # Einzeltermine einer Serie stehen unter jeder SEQUENCE zurück: Ein geänderter Einzeltermin gewinnt immer.
            eintraege = [(-1, t) for t in _serie(teil, zeitzone, von, bis)] if stamm else [(None, _termin(teil, zeitzone))]
        except (ValueError, OverflowError, Fehler):
            uebergangen += 1
            continue
        stand = re.fullmatch(r"\s*(\d{1,10})\s*", teil.wert("SEQUENCE"), re.ASCII)
        for rang, termin in eintraege:
            nummer = (int(stand[1]) if stand else 0) if rang is None else rang
            schluessel = (termin["kennung"], termin["folge"])
            if schluessel not in gelesen or nummer >= gelesen[schluessel][0]:
                gelesen[schluessel] = (nummer, termin)
    termine = [termin for _, termin in gelesen.values()]
    if von is not None and bis is not None:  # auch geänderte Einzeltermine: nur, was den Zeitraum berührt
        termine = [t for t in termine if _im_zeitraum(t, von, bis)]
    return {"termine": termine, "uebergangen": uebergangen}
