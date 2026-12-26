"""Der Abschnitt der Unified Inbox in der Notiz eines Termins (#76): bauen, erkennen, ersetzen, entfernen.

Reine Funktionen ohne Netz und ohne Speicher. Der Abschnitt steht zwischen zwei Marken aus dem Textkatalog am Ende der
Notiz, durch eine Leerzeile vom übrigen Text getrennt; vorhandener Text bleibt unverändert. Er enthält je externer Person
eine Zeile aus Tatsachen des Speichers, nie rohen Nachrichtentext: Umbrüche, Marken, Links, Adressen und Nummern werden
entfernt, höchstens PERSONEN_HOECHSTENS Personen und ZEICHEN_HOECHSTENS Zeichen.
"""
from __future__ import annotations

import hashlib
import re
import unicodedata

from . import texte

PERSONEN_HOECHSTENS = 5
ZEICHEN_HOECHSTENS = 400

_LINK = re.compile(r"(?i)\b(?:[a-z][a-z0-9+.-]*://|www\.)\S*")
_ADRESSE = re.compile(r"\S*@\S*")
_NUMMER = re.compile(r"\+?\d[\d\s/().-]{3,}\d|\+\d+")
_STRICHE = re.compile(r"-{2,}|[—–]{2,}")
_LEER = re.compile(r"\s+")


def bereinigen(wert) -> str:
    """Eine Angabe als einzeilige Tatsache: ohne Umbrüche, Tabulatoren, Marken, Links, Adressen und Nummern."""
    text = _LEER.sub(" ", str(wert or ""))
    text = "".join(z for z in text if unicodedata.category(z) not in ("Cc", "Cf"))
    for muster in (_LINK, _ADRESSE, _NUMMER, _STRICHE):
        text = muster.sub(" ", text)
    return _LEER.sub(" ", text).strip()


def _kuerzen(zeile: str, laenge: int) -> str:
    return zeile if len(zeile) <= laenge else zeile[:max(laenge - 1, 0)].rstrip() + "…"


def _zeile(person: dict, sprache: str) -> str:
    """Eine Zeile je Person; ohne Herkunft fehlt der Herkunftsteil (eigenes Muster im Katalog)."""
    name, woher, zuletzt = (bereinigen(person.get(s)) for s in ("name", "woher", "zuletzt"))
    if not woher:
        return texte.text(sprache, "termin_notiz.zeile_ohne_herkunft", name=name, zuletzt=zuletzt)
    return texte.text(sprache, "termin_notiz.zeile", name=name, woher=woher, zuletzt=zuletzt)


def zeilen(personen: list[dict], sprache: str = "de") -> list[str]:
    """Die Zeilen je Person (gekürzt) und, wenn es mehr als PERSONEN_HOECHSTENS sind, „+ n weitere“; ohne Person keine."""
    if not personen:
        return []
    je_person = [_zeile(p, sprache) for p in personen[:PERSONEN_HOECHSTENS]]
    rest = len(personen) - PERSONEN_HOECHSTENS
    weitere = [texte.text(sprache, "termin_notiz.weitere", n=rest)] if rest > 0 else []
    laenge = (ZEICHEN_HOECHSTENS - sum(len(w) for w in weitere)) // len(je_person)
    return [*(_kuerzen(z, laenge) for z in je_person), *weitere]


def abschnitt(personen: list[dict], sprache: str = "de") -> str:
    """Der ganze Abschnitt mit Marken; ohne Person leer. `personen`: [{name, woher, zuletzt}]."""
    if not personen:
        return ""
    return "\n".join([texte.text(sprache, "termin_notiz.anfang"), *zeilen(personen, sprache), texte.text(sprache, "termin_notiz.ende")])


def _marken(schluessel: str) -> str:
    return "|".join(re.escape(k[schluessel]) for k in texte.KATALOGE.values())


def _bereich(notiz: str) -> tuple[int, int] | None:
    """Anfang und Ende des ersten vollständigen Abschnitts (Marken in jeder Sprache des Katalogs, jede auf eigener Zeile;
    das Zeilenende nach der Ende-Marke gehört nicht dazu). Zwischen den Marken steht keine weitere Anfangs-Marke: Eine
    verwaiste Anfangs-Marke ohne Ende-Marke dahinter ist Text der Notiz und wird nie mit erfasst."""
    marken = re.compile(rf"(?m)^(?:(?P<a>{_marken('termin_notiz.anfang')})|{_marken('termin_notiz.ende')})[ \t]*(?=\r?$)")
    start = None
    for fund in marken.finditer(notiz):
        if fund.group("a") is not None:
            start = fund.start()
        elif start is not None:
            return start, fund.end()
    return None


def vorhanden(notiz: str) -> bool:
    return _bereich(notiz or "") is not None


def entfernen(notiz: str) -> str:
    """Die Notiz ohne eigenen Abschnitt und ohne die Leerzeile davor; übriger Text bleibt."""
    notiz = notiz or ""
    while (fund := _bereich(notiz)) is not None:
        davor, danach = notiz[:fund[0]].rstrip("\r\n"), notiz[fund[1]:].lstrip("\r\n")
        notiz = davor + ("\n\n" if davor and danach else "") + danach
    return notiz


def einsetzen(notiz: str, neu: str) -> str:
    """Setzt `neu` an die Stelle des vorhandenen Abschnitts oder ans Ende; ein leerer Abschnitt entfernt ihn."""
    notiz = notiz or ""
    if not neu:
        return entfernen(notiz)
    fund = _bereich(notiz)
    if fund is not None:
        return notiz[:fund[0]] + neu + notiz[fund[1]:]
    davor = notiz.rstrip("\r\n")
    return davor + "\n\n" + neu if davor else neu


def pruefwert(text: str) -> str:
    """Prüfwert eines Abschnitts (SHA-256); verrät keinen Namen und verhindert Schreiben ohne Änderung."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()
