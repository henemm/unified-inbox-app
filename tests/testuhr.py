"""Feste Testuhr: Alle Tests laufen mit derselben Uhr, nicht mit der echten (#519).

Die Beispieldaten und die Monats-Fixtures der Tests hängen am Datum (neu, offen, wartet, bald). Mit der echten Uhr
altern sie von selbst und die Tests brechen mit dem Tag (Wochentag, Monatswechsel, Jahreswechsel). Deshalb zeigen
`datetime.now()` und `date.today()` in allen Modulen von `inbox` und in den Tests auf `TESTUHR`, im Browser steht
`Date` auf demselben Zeitpunkt (`seite()` in test_oberflaeche.py).

Die Zeit läuft in Python nicht weiter: Jeder Aufruf liefert denselben Zeitpunkt. Tests, die Abstände messen, geben dem
Dienst ihre eigene Uhr (`uhr=`, `jetzt=`). `TEST_UHR=2027-02-20T12:00:00+00:00` stellt die Uhr für einen Lauf anders
(Nachweis, dass nichts am Datum hängt).
"""
from __future__ import annotations

import importlib
import os
import pkgutil
import sys
from datetime import date, datetime, timezone

import inbox

TESTUHR = datetime.fromisoformat(os.environ.get("TEST_UHR") or "2026-12-23T12:00:00+00:00")  # ein Mittwoch

_ECHT_DATETIME, _ECHT_DATE = datetime, date


class _EchtPruefung(type):
    """`isinstance(x, datetime)` bleibt für echte Zeitpunkte wahr, auch wenn ein Modul die feste Klasse trägt."""

    def __instancecheck__(cls, objekt):
        return isinstance(objekt, cls._echt)

    def __subclasscheck__(cls, unterklasse):
        return issubclass(unterklasse, cls._echt)


class FestDatetime(_ECHT_DATETIME, metaclass=_EchtPruefung):
    _echt = _ECHT_DATETIME

    @classmethod
    def now(cls, tz=None):
        return TESTUHR.astimezone(tz) if tz is not None else TESTUHR.astimezone().replace(tzinfo=None)

    @classmethod
    def utcnow(cls):
        return TESTUHR.astimezone(timezone.utc).replace(tzinfo=None)


class FestDate(_ECHT_DATE, metaclass=_EchtPruefung):
    _echt = _ECHT_DATE

    @classmethod
    def today(cls):
        return FestDatetime.now().date()


def _module() -> list:
    """Alle Module von `inbox` (alle geladen, damit auch spät importierte die feste Uhr bekommen) und alle Testmodule."""
    for info in pkgutil.walk_packages(inbox.__path__, "inbox."):
        if not info.name.rsplit(".", 1)[-1].startswith("__"):
            importlib.import_module(info.name)
    tests = os.path.dirname(os.path.abspath(__file__))
    return [m for n, m in list(sys.modules.items())
            if m is not None and n != __name__ and (n == "inbox" or n.startswith("inbox.")
                                                    or os.path.dirname(os.path.abspath(getattr(m, "__file__", "") or "")) == tests)]


def einschalten(monkeypatch) -> None:
    for modul in _module():
        if getattr(modul, "datetime", None) is _ECHT_DATETIME:
            monkeypatch.setattr(modul, "datetime", FestDatetime)
        if getattr(modul, "date", None) is _ECHT_DATE:
            monkeypatch.setattr(modul, "date", FestDate)


def browser_zeit_skript() -> str:
    """Setzt `Date` im Browser auf die Testuhr (die Zeit läuft dort weiter, nur der Anfang ist fest)."""
    ms = int(TESTUHR.timestamp() * 1000)
    return ("(() => { const R = Date, d = %d - R.now(); "
            "class F extends R { constructor(...a) { a.length ? super(...a) : super(R.now() + d); } static now() { return R.now() + d; } } "
            "window.Date = F; })();" % ms)
