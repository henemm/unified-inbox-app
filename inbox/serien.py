"""Wiederholungsregeln (RRULE nach RFC 5545) in Einzeltermine auflösen. Reine Rechnung: kein Netz, keine Datenbank.

Die Uhrzeit bleibt in der Zone des Stamms gleich (Wandzeit); über die Zeitumstellung wandert die UTC-Zeit. Eine Zeit in der
Lücke der Umstellung bekommt den Versatz vor der Lücke, eine doppelte Stunde gilt die erste (`zoneinfo`, fold=0).
Unterstützt ist die Teilmenge, die gängige Kalender schreiben (docs/specs/fast/terminserien.md); alles andere wirft
ValueError, nie wird geraten. Der Beginn eines Stamms zählt nur mit, wenn er zur Regel passt (wie bei Google und dateutil).
"""
from __future__ import annotations

import calendar
import re
from datetime import date, datetime, timedelta, timezone
from itertools import chain
from typing import Iterator

EINZELTERMINE_HOECHSTENS = 1000
PERIODEN_HOECHSTENS = 100_000
_TAGE = ["MO", "TU", "WE", "TH", "FR", "SA", "SU"]
_BYDAY = re.compile(r"([+-]?\d{1,2})?(MO|TU|WE|TH|FR|SA|SU)", re.ASCII)
_UNTIL = re.compile(r"(\d{4})(\d{2})(\d{2})(?:T(\d{2})(\d{2})(\d{2})(Z?))?", re.ASCII)
_ZAHL = re.compile(r"[+-]?\d{1,6}", re.ASCII)


def _zahlen(wert: str, klein: int, gross: int) -> list[int]:
    zahlen = [int(z) for z in wert.split(",") if _ZAHL.fullmatch(z)]
    if len(zahlen) != len(wert.split(",")) or any(z == 0 or not klein <= abs(z) <= gross for z in zahlen):
        raise ValueError("Zahl außerhalb des Bereichs")
    return zahlen


def regel_lesen(text: str) -> dict:
    """Die Regel als Wörterbuch; ValueError bei allem, was fehlt, kaputt ist oder hier nicht unterstützt wird."""
    teile = {}
    for stueck in text.strip().split(";"):
        name, gleich, wert = stueck.partition("=")
        if not gleich or name.upper() in teile:
            raise ValueError("kaputte Regel")
        teile[name.upper()] = wert.strip().upper()
    if teile.keys() - {"FREQ", "INTERVAL", "COUNT", "UNTIL", "BYDAY", "BYMONTHDAY", "BYMONTH", "BYSETPOS", "WKST"}:
        raise ValueError("nicht unterstützter Teil der Regel")
    frequenz = teile.get("FREQ")
    if frequenz not in ("DAILY", "WEEKLY", "MONTHLY", "YEARLY"):
        raise ValueError("nicht unterstützte Wiederholung")
    regel = {"frequenz": frequenz, "abstand": int(_zahlen(teile.get("INTERVAL", "1"), 1, 1000)[0]),
             "anzahl": _zahlen(teile["COUNT"], 1, 100_000)[0] if "COUNT" in teile else None, "bis": teile.get("UNTIL"),
             "monate": _zahlen(teile["BYMONTH"], 1, 12) if "BYMONTH" in teile else [],
             "monatstage": _zahlen(teile["BYMONTHDAY"], 1, 31) if "BYMONTHDAY" in teile else [],
             "stellen": _zahlen(teile["BYSETPOS"], 1, 366) if "BYSETPOS" in teile else [], "tage": [],
             "wochenbeginn": _TAGE.index(teile.get("WKST", "MO")) if teile.get("WKST", "MO") in _TAGE else -1}
    if regel["wochenbeginn"] < 0 or (regel["bis"] is not None and not _UNTIL.fullmatch(regel["bis"])):
        raise ValueError("kaputte Regel")
    for angabe in teile.get("BYDAY", "").split(",") if "BYDAY" in teile else []:
        treffer = _BYDAY.fullmatch(angabe)
        if not treffer or (treffer[1] and not 1 <= abs(int(treffer[1])) <= 53):
            raise ValueError("kaputter Wochentag")
        regel["tage"].append((int(treffer[1] or 0), _TAGE.index(treffer[2])))
    ordnungszahl = any(zahl for zahl, _ in regel["tage"])
    if (ordnungszahl and not (frequenz == "MONTHLY" or (frequenz == "YEARLY" and regel["monate"]))) \
            or (regel["stellen"] and frequenz not in ("MONTHLY", "YEARLY")) \
            or (regel["monatstage"] and frequenz in ("WEEKLY",)) or (frequenz == "YEARLY" and regel["tage"] and not regel["monate"]):
        raise ValueError("nicht unterstützte Kombination")
    return regel


def _monatstage(jahr: int, monat: int, regel: dict, beginn: date) -> list[date]:
    laenge = calendar.monthrange(jahr, monat)[1]
    alle = [date(jahr, monat, t) for t in range(1, laenge + 1)]
    if regel["monatstage"]:
        tage = [t if t > 0 else laenge + 1 + t for t in regel["monatstage"]]
        gewaehlt = [a for a in alle if a.day in tage]
        return [a for a in gewaehlt if not regel["tage"] or any(a.weekday() == w for _, w in regel["tage"])]
    if not regel["tage"]:
        return [date(jahr, monat, beginn.day)] if beginn.day <= laenge else []
    gewaehlt = set()
    for zahl, wochentag in regel["tage"]:
        diese = [a for a in alle if a.weekday() == wochentag]
        if not zahl:
            gewaehlt.update(diese)
        elif abs(zahl) <= len(diese):
            gewaehlt.add(diese[zahl - 1 if zahl > 0 else zahl])
    return sorted(gewaehlt)


def _kandidaten(beginn: date, regel: dict) -> Iterator[date]:
    """Alle Tage, die die Regel trifft, aufsteigend (der Rechenschritt je Periode ist begrenzt)."""
    abstand, frequenz = regel["abstand"], regel["frequenz"]
    for schritt in range(PERIODEN_HOECHSTENS):
        if frequenz == "DAILY":
            tage = [beginn + timedelta(days=schritt * abstand)]
            tage = [t for t in tage if not regel["tage"] or any(t.weekday() == w for _, w in regel["tage"])]
            tage = [t for t in tage if not regel["monatstage"] or t.day in regel["monatstage"]]
        elif frequenz == "WEEKLY":
            anfang = beginn - timedelta(days=(beginn.weekday() - regel["wochenbeginn"]) % 7) + timedelta(weeks=schritt * abstand)
            wochentage = sorted({w for _, w in regel["tage"]} or {beginn.weekday()}, key=lambda w: (w - regel["wochenbeginn"]) % 7)
            tage = [anfang + timedelta(days=(w - regel["wochenbeginn"]) % 7) for w in wochentage]
        else:
            if frequenz == "MONTHLY":
                monat = beginn.month - 1 + schritt * abstand
                jahr, monate = beginn.year + monat // 12, [monat % 12 + 1]
            else:
                jahr, monate = beginn.year + schritt * abstand, regel["monate"] or [beginn.month]
            if jahr > 9999:
                return
            tage = sorted(chain.from_iterable(_monatstage(jahr, m, regel, beginn) for m in monate))
            if regel["stellen"]:
                tage = sorted({tage[p - 1 if p > 0 else p] for p in regel["stellen"] if abs(p) <= len(tage)})
        yield from (t for t in tage if not regel["monate"] or frequenz == "YEARLY" or t.month in regel["monate"])
    raise ValueError("zu viele Rechenschritte")


def _utc(zeit: date | datetime) -> datetime:
    return zeit.astimezone(timezone.utc) if isinstance(zeit, datetime) else datetime(zeit.year, zeit.month, zeit.day, tzinfo=timezone.utc)


def _schluss(regel: dict, beginn: date | datetime):
    """Funktion: liegt dieser Einzeltermin hinter UNTIL?"""
    if regel["bis"] is None:
        return lambda zeit: False
    j, mo, t, h, mi, s, z = _UNTIL.fullmatch(regel["bis"]).groups()
    tag = date(int(j), int(mo), int(t))
    if h is None:  # ein Tag: der ganze Tag zählt noch (bei Zeitpunkten nach Ortszeit des Stamms)
        return lambda zeit: (zeit.date() if isinstance(zeit, datetime) else zeit) > tag
    grenze = datetime(int(j), int(mo), int(t), int(h), int(mi), int(s))
    if z:
        grenze = grenze.replace(tzinfo=timezone.utc)
    elif isinstance(beginn, datetime):
        grenze = grenze.replace(tzinfo=beginn.tzinfo)
    return lambda zeit: _utc(zeit) > grenze if isinstance(zeit, datetime) else zeit > grenze.date()


def einzeltermine(beginn: date | datetime, regel: str, dazu: list, ohne: list, laenge: timedelta, von: datetime, bis: datetime,
                  hoechstens: int = EINZELTERMINE_HOECHSTENS) -> list[date | datetime]:
    """Beginne der Einzeltermine, die sich mit [von, bis) überschneiden, aufsteigend.

    `beginn`: Tag oder Zeitpunkt mit Zone (Stamm); `regel`: Text der RRULE oder leer; `dazu`/`ohne`: RDATE und EXDATE
    (Tage oder Zeitpunkte); `laenge`: Dauer eines Einzeltermins (ganztägig: Zahl der Tage), nur zum Überschneiden."""
    gefunden: dict = {}

    def aufnehmen(zeit):
        start = _utc(zeit)
        if (start < bis and (start + laenge > von or start >= von)) and start not in ausgenommen and not (
                isinstance(zeit, datetime) and zeit.date() in ausgenommen):  # EXDATE mit Tag nimmt auch Zeitpunkte dieses Tages
            gefunden[start] = zeit
            if len(gefunden) > hoechstens:
                raise ValueError("zu viele Einzeltermine")

    ausgenommen = {_utc(z) for z in ohne} | {z for z in ohne if not isinstance(z, datetime)}
    for zeit in dazu:
        if isinstance(zeit, datetime) != isinstance(beginn, datetime):
            raise ValueError("RDATE passt nicht zum Beginn")
        aufnehmen(zeit)
    if not regel:
        aufnehmen(beginn)
        return [gefunden[k] for k in sorted(gefunden)]
    r = regel_lesen(regel)
    tag, danach, gezaehlt = beginn.date() if isinstance(beginn, datetime) else beginn, _schluss(r, beginn), 0
    for kandidat in _kandidaten(tag, r):
        if kandidat < tag:
            continue
        zeit = beginn.replace(year=kandidat.year, month=kandidat.month, day=kandidat.day, fold=0) if isinstance(beginn, datetime) else kandidat
        if danach(zeit) or (r["anzahl"] and gezaehlt >= r["anzahl"]) or _utc(zeit) >= bis:
            break
        gezaehlt += 1
        aufnehmen(zeit)
    return [gefunden[k] for k in sorted(gefunden)]
