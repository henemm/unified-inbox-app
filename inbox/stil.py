"""Stilprofil nach Regeln (Issue #118): Du oder Sie, Sprache, Anrede, Gruß, Unterschrift und Länge aus gesendeten Mails.

Ohne Modell und ohne Datenbank: nur Wortlisten und Zählregeln (docs/specs/fast/stilprofil.md). `merkmale` liest eine
Mail, `profil` fasst die Mails zusammen (alt nach neu): je Merkmal die Mehrheit, bei Gleichstand die jüngere Mail.
"""
from __future__ import annotations

import re
import statistics

MERKMALE = ("du_sie", "sprache", "anrede", "gruss", "unterschrift", "laenge")
WERTE = {"du_sie": ("du", "sie"), "sprache": ("de", "en"), "laenge": ("kurz", "mittel", "lang")}
TEXT_HOECHSTENS = 80  # Anrede, Gruß und Unterschrift als Text

# Kopf eines Zitats: „Am <Datum …> schrieb <Name …>:“ oder „On <date …> wrote:“, mit Ziffer (Datum) und Doppelpunkt am
# Ende; „Am Montag schrieb ich dir …“ im Fließtext ist keiner.
_ZITAT_KOPF = re.compile(r"^\s*(am\s.*\d.*\sschrieb\s.*|on\s.*\d.*\swrote\s*):\s*$", re.IGNORECASE)
_TRENNER = re.compile(r"^[-–_—=*~]+$")  # „-- “ vor der Signatur und ähnliche Linien
_ANREDE = re.compile(r"^(sehr geehrte[rn]?|guten morgen|guten tag|guten abend|liebe[rs]?|hallo|hello|hey|hi|dear)\b",
                     re.IGNORECASE)
_GRUESSE = ("mit freundlichen grüßen", "mit besten grüßen", "mit herzlichen grüßen", "viele liebe grüße", "viele grüße",
            "beste grüße", "liebe grüße", "herzliche grüße", "freundliche grüße", "schöne grüße", "grüße", "gruß",
            "best regards", "kind regards", "warm regards", "regards", "best wishes", "cheers")
_DU = re.compile(r"\b(du|dir|dich|dein|deine|deinen|deinem|deiner|deines)\b", re.IGNORECASE)
_SIE = re.compile(r"\b(Sie|Ihnen|Ihr|Ihre|Ihren|Ihrem|Ihrer|Ihres)\b")
_SATZ = re.compile(r"[0-9A-Za-zÄÖÜäöüß][^.!?]*[.!?]+")
_WORT = re.compile(r"[a-zäöüß]+")
_DEUTSCH = frozenset("der die das und ist nicht ich du wir mit für auf ein eine einen zu den dem von bei auch noch aber "
                     "schon wie dass es sich mir mich habe hast hat wird bin bis morgen danke".split())
_ENGLISCH = frozenset("the and is are not you we with for on a to of at also but this that have has will be thanks "
                      "i my me your from tomorrow".split())


def ohne_zitat(text: str) -> list[str]:
    """Die eigenen Zeilen einer Mail: bis zur ersten zitierten Zeile (`>`) oder zum Kopf „Am … schrieb“/„On … wrote“."""
    zeilen = []
    for zeile in (text or "").splitlines():
        if zeile.lstrip().startswith(">") or _ZITAT_KOPF.match(zeile):
            break
        zeilen.append(zeile)
    return zeilen


def _satzanfang(text: str, stelle: int) -> bool:
    davor = text[:stelle].rstrip(" \t„\"'(")
    return not davor or davor.endswith("\n") or davor[-1] in ".!?:"


def _du_sie(text: str, anredewort: str | None) -> str | None:
    du = len(_DU.findall(text))
    sie = sum(not _satzanfang(text, m.start()) for m in _SIE.finditer(text))
    if anredewort and anredewort.lower().startswith("sehr geehrte"):
        sie += 1
    if du == sie:
        return None
    return "du" if du > sie else "sie"


def _sprache(text: str) -> str | None:
    woerter = _WORT.findall(text.lower())
    de, en = sum(w in _DEUTSCH for w in woerter), sum(w in _ENGLISCH for w in woerter)
    if de == en:
        return None
    return "de" if de > en else "en"


def _ohne_zeichen(zeile: str) -> str | None:
    """Zeile ohne Satzzeichen am Ende; bleibt nichts übrig (etwa nur „--“), ist es kein Wert."""
    return zeile.strip().rstrip(" ,.;:!-–").strip() or None


def _unterschrift(zeilen: list[str], gruss: int | None) -> str | None:
    """Die Zeile nach dem Gruß; ein Trenner wie „-- “ dazwischen zählt nicht."""
    if gruss is None:
        return None
    rest = [z for z in zeilen[gruss + 1:] if not _TRENNER.match(z)]
    return _ohne_zeichen(rest[0]) if rest else None


def _gruss(zeilen: list[str]) -> int | None:
    """Stelle der Grußzeile in den letzten sechs Zeilen (oder None)."""
    for stelle in range(max(0, len(zeilen) - 6), len(zeilen)):
        klein = zeilen[stelle].lower()
        for formel in _GRUESSE:
            if klein.startswith(formel) and not klein[len(formel):len(formel) + 1].isalpha():
                return stelle
    return None


def merkmale(text: str) -> dict:
    """Was eine Mail über den Stil sagt; ohne Beleg None. `leer`: kein eigener Text (zählt nicht)."""
    zeilen = [z.strip() for z in ohne_zitat(text) if z.strip()]
    if not zeilen:
        return {"leer": True, "du_sie": None, "sprache": None, "anrede": None, "anredewort": None, "gruss": None,
                "unterschrift": None, "saetze": 0}
    treffer = _ANREDE.match(zeilen[0])
    anredewort = treffer.group(1) if treffer and _gruss(zeilen[:1]) is None else None
    anrede = _ohne_zeichen(zeilen[0].split(",")[0]) if anredewort else None
    gruss = _gruss(zeilen)
    rumpf = zeilen[1 if anredewort else 0:gruss]
    eigen = "\n".join(zeilen)
    return {"leer": False, "du_sie": _du_sie(eigen, anredewort), "sprache": _sprache(eigen),
            "anrede": anrede, "anredewort": anredewort,
            "gruss": _ohne_zeichen(zeilen[gruss]) if gruss is not None else None,
            "unterschrift": _unterschrift(zeilen, gruss),
            "saetze": len(_SATZ.findall("\n".join(rumpf)))}


def stufe(saetze: float) -> str:
    return "kurz" if saetze <= 4 else "mittel" if saetze <= 8 else "lang"


def _mehrheit(werte: list) -> str | None:
    """Häufigster Wert; bei Gleichstand der aus der jüngeren Mail (die Liste läuft von alt nach neu)."""
    zahl: dict = {}
    for stelle, wert in enumerate(werte):
        if wert is not None:
            alt = zahl.get(wert, (0, 0))
            zahl[wert] = (alt[0] + 1, stelle)
    return max(zahl, key=lambda w: zahl[w]) if zahl else None


def profil_aus(liste: list[dict], person: bool) -> dict:
    """Profil aus den Merkmalen der Mails (alt nach neu). Je Person die Anrede samt Namen, allgemein nur das Wort."""
    liste = [m for m in liste if not m["leer"]]
    ergebnis = {merkmal: _mehrheit([m[merkmal] for m in liste]) for merkmal in ("du_sie", "sprache", "gruss", "unterschrift")}
    ergebnis["anrede"] = _mehrheit([m["anrede" if person else "anredewort"] for m in liste])
    ergebnis["laenge"] = stufe(statistics.median(m["saetze"] for m in liste)) if liste else None
    return {merkmal: ergebnis[merkmal] for merkmal in MERKMALE}


def profil(texte: list[str], person: bool) -> dict:
    return profil_aus([merkmale(t) for t in texte], person)
