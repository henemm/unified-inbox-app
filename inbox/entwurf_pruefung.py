"""Prüfung eines Entwurfs nach festen Regeln, ohne Modell (Issue #119).

Aus dem Text eines Entwurfs werden Werte gezogen, über die sich Schaden anrichten lässt: E-Mail-Adressen, Links,
Telefonnummern (ab 7 Ziffern), IBAN (nur mit gültiger Prüfsumme) und Geldbeträge (nur mit Währung). Ein Wert ist
„bekannt“, wenn er in einem der bekannten Texte steht (Beteiligte, Nachrichten der Unterhaltung, eigene Mails), nach
Normalisierung (Groß/Klein, Leerzeichen, Landesvorwahl/0, Dezimalkomma). Jeder andere Wert wird ein Fund {art, wert}.
"""
from __future__ import annotations

import re

_LINK = re.compile(r"(?:https?://|www\.)[^\s<>\"']+", re.IGNORECASE)
_ADRESSE = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
# Form einer IBAN: Ländercode, zwei Prüfziffern, Vierergruppen (mit oder ohne Leerzeichen), ein kurzer Rest.
_IBAN = re.compile(r"\b[A-Z]{2}\d{2}(?: ?[A-Z0-9]{4}){2,7}(?: ?[A-Z0-9]{1,3})?\b")
_ZAHL = r"\d+(?:[.,']\d{3})*(?:[.,]\d{1,2})?"
_WAEHRUNG = r"EUR|Euro|€|USD|\$|CHF|GBP|£"
_BETRAG = re.compile(rf"(?<![\w.,])(?:(?P<w1>{_WAEHRUNG})\s?(?P<z1>{_ZAHL})|(?P<z2>{_ZAHL})\s?(?P<w2>{_WAEHRUNG}))(?![\w])",
                     re.IGNORECASE)
_TELEFON = re.compile(r"(?<![\w+])(?:\+|00)?\d[\d \-/()]{5,}\d(?!\w)")
_WAEHRUNGEN = {"€": "EUR", "EURO": "EUR", "$": "USD", "£": "GBP"}
_ARTEN = ("link", "adresse", "iban", "betrag", "telefon")  # Reihenfolge des Ausschneidens: Links vor Adressen usw.


def _iban_gueltig(wert: str) -> bool:
    """Prüfsumme nach ISO 13616 (mod 97)."""
    umgestellt = wert[4:] + wert[:4]
    return 15 <= len(wert) <= 34 and int("".join(str(int(z, 36)) for z in umgestellt)) % 97 == 1


def _betrag_normal(waehrung: str, zahl: str) -> str:
    """„120,50 EUR“, „EUR 120.50“ und „120,50 €“ werden gleich: Währung und Betrag in Cent."""
    waehrung = _WAEHRUNGEN.get(waehrung.upper(), waehrung.upper())
    nachkomma = re.search(r"[.,](\d{1,2})$", zahl)
    ganz = zahl[:nachkomma.start()] if nachkomma else zahl
    cent = int(re.sub(r"\D", "", ganz) or "0") * 100 + (int(nachkomma.group(1).ljust(2, "0")) if nachkomma else 0)
    return f"{waehrung}:{cent}"


def _telefon_normal(wert: str, landesvorwahl: str) -> str:
    ziffern = re.sub(r"\D", "", wert)
    if wert.strip().startswith("+") or ziffern.startswith("00"):
        ziffern = ziffern.lstrip("0")
        return "0" + ziffern[len(landesvorwahl):] if ziffern.startswith(landesvorwahl) else "00" + ziffern
    return ziffern


def _werte(text: str, landesvorwahl: str) -> list[tuple[str, str, str]]:
    """Alle Werte im Text als (art, wert wie geschrieben, normalisiert); Gefundenes wird ausgeschnitten, damit etwa die
    Ziffern einer IBAN oder eines Links nicht noch einmal als Telefonnummer zählen."""
    ergebnis = []
    for art in _ARTEN:
        muster = {"link": _LINK, "adresse": _ADRESSE, "iban": _IBAN, "betrag": _BETRAG, "telefon": _TELEFON}[art]
        for m in muster.finditer(text):
            wert = m.group(0).rstrip(".,;:!?)") if art == "link" else m.group(0).strip()
            eintrag = _eintrag(art, wert, m, landesvorwahl)
            if eintrag:
                ergebnis.append((m.start(), *eintrag))
        text = muster.sub(lambda m: " " * len(m.group(0)), text)
    return [e[1:] for e in sorted(ergebnis)]


def _eintrag(art: str, wert: str, m: re.Match, landesvorwahl: str) -> tuple[str, str, str] | None:
    if art == "link":
        return art, wert, re.sub(r"^(?:https?://)?(?:www\.)?", "", wert.lower()).rstrip("/")
    if art == "adresse":
        return art, wert, wert.lower()
    if art == "iban":
        kompakt = wert.replace(" ", "")
        return (art, kompakt, kompakt) if _iban_gueltig(kompakt) else None
    if art == "betrag":
        return art, wert, _betrag_normal(m.group("w1") or m.group("w2"), m.group("z1") or m.group("z2"))
    if len(re.sub(r"\D", "", wert)) < 7:
        return None
    return art, wert, _telefon_normal(wert, landesvorwahl)


def funde(text: str, bekannt: list[str], landesvorwahl: str = "49") -> list[dict]:
    """Werte im Text, die in keinem der bekannten Texte stehen, je Wert einmal, in der Reihenfolge des Textes."""
    schon = {(art, normal) for b in bekannt for art, _, normal in _werte(b or "", landesvorwahl)}
    ergebnis = []
    for art, wert, normal in _werte(text, landesvorwahl):
        if (art, normal) not in schon:
            schon.add((art, normal))
            ergebnis.append({"art": art, "wert": wert})
    return ergebnis
