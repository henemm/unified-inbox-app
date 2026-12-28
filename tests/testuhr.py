"""Feste Testuhr: Alle Tests laufen mit derselben Uhr, nicht mit der echten (#519).

Die Beispieldaten und die Monats-Fixtures der Tests hängen am Datum (neu, offen, wartet, bald). Mit der echten Uhr
altern sie von selbst und die Tests brechen mit dem Tag (Wochentag, Monatswechsel, Jahreswechsel). Deshalb zeigen
`datetime.now()` und `date.today()` in allen Modulen von `inbox` und in den Tests (auch beim Einsammeln) auf `TESTUHR`, im Browser steht
`Date` auf demselben Zeitpunkt (`seite()` in test_oberflaeche.py).

Die Zeit läuft in Python kaum weiter: Jeder Aufruf von `now()` liefert den Zeitpunkt eine Millisekunde nach dem vorigen. Tests, die Abstände messen, geben dem
Dienst ihre eigene Uhr (`uhr=`, `jetzt=`). `TEST_UHR=2027-02-20T12:00:00+00:00` stellt die Uhr für einen Lauf anders
(Nachweis, dass nichts am Datum hängt).
"""
from __future__ import annotations

import itertools
import os
import sys
from datetime import date, datetime, timedelta, timezone


TESTUHR = datetime.fromisoformat(os.environ.get("TEST_UHR") or "2026-12-27T12:00:00+00:00")  # ein Sonntag

_ECHT_DATETIME, _ECHT_DATE = datetime, date


def vor(tage: float) -> str:
    """Zeitstempel `tage` vor der Testuhr im Format der Datenbank (`2026-12-24T12:00:00Z`). Tests, die Zeiten in SQLite
    setzen, nehmen diesen Wert statt SQLites `'now'`: Das lief mit der echten Uhr und kippte, sobald sie weiterlief (#557)."""
    return (TESTUHR - timedelta(days=tage)).astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class _EchtPruefung(type):
    """`isinstance(x, datetime)` bleibt für echte Zeitpunkte wahr, auch wenn ein Modul die feste Klasse trägt."""

    def __instancecheck__(cls, objekt):
        return isinstance(objekt, cls._echt)

    def __subclasscheck__(cls, unterklasse):
        return issubclass(unterklasse, cls._echt)


def _jetzt() -> datetime:
    """Die Testuhr, mit jedem Aufruf eine Millisekunde weiter: Zeitpunkte bleiben verschieden (Dateinamen mit Zeitstempel)."""
    return TESTUHR + timedelta(milliseconds=next(_SCHRITTE))


_SCHRITTE = itertools.count()


class FestDatetime(_ECHT_DATETIME, metaclass=_EchtPruefung):
    _echt = _ECHT_DATETIME

    @classmethod
    def now(cls, tz=None):
        return _jetzt().astimezone(tz) if tz is not None else _jetzt().astimezone().replace(tzinfo=None)

    @classmethod
    def utcnow(cls):
        return _jetzt().astimezone(timezone.utc).replace(tzinfo=None)


class FestDate(_ECHT_DATE, metaclass=_EchtPruefung):
    _echt = _ECHT_DATE

    @classmethod
    def today(cls):
        return FestDatetime.now().date()


def _einschalten() -> None:
    """Tauscht `datetime.datetime` und `datetime.date` gegen die festen Klassen: Wer danach `from datetime import ...`
    schreibt (Dienst, Tests, auch beim Einsammeln der Tests), bekommt die feste Uhr."""
    modul = sys.modules["datetime"]
    modul.datetime, modul.date = FestDatetime, FestDate


_einschalten()


def browser_zeit_skript() -> str:
    """Setzt `Date` im Browser auf die Testuhr (die Zeit läuft dort weiter, nur der Anfang ist fest)."""
    ms = int(TESTUHR.timestamp() * 1000)
    return ("(() => { const R = Date, d = %d - R.now(); "
            "class F extends R { constructor(...a) { a.length ? super(...a) : super(R.now() + d); } static now() { return R.now() + d; } } "
            "window.Date = F; })();" % ms)
