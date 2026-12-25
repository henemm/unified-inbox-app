"""Prüfung eines Entwurfs nach festen Regeln, ohne Modell (Issue #119).

Aus dem Text eines Entwurfs werden Werte gezogen, über die sich Schaden anrichten lässt: E-Mail-Adressen, Links,
Telefonnummern (ab 7 Ziffern), IBAN (nur mit gültiger Prüfsumme) und Geldbeträge (nur mit Währung). Ein Wert ist
„bekannt“, wenn er in einem der bekannten Texte steht (Beteiligte, Nachrichten der Unterhaltung, eigene Mails), nach
Normalisierung (Groß/Klein, Leerzeichen, Landesvorwahl/0, Dezimalkomma). Jeder andere Wert wird ein Fund {art, wert}.
"""
from __future__ import annotations

import re
import unicodedata

_ENDUNGEN = ("com|net|org|de|at|ch|eu|info|biz|io|co|uk|fr|nl|it|es|pl|ru|cn|app|dev|shop|xyz|top|online|site|store|"
             "example")
# Links mit Schema oder „www.“, dazu nackte Domains (auch mit Umlauten, Punycode-Endung) und IP-Adressen, je mit
# Port und Pfad; ob eine nackte Domain zählt, entscheidet _eintrag (Pfad oder bekannte Endung).
_LINK = re.compile(r"(?:https?://|www\.)[^\s<>\"']+"
                   r"|(?<![\w@.-])(?:(?P<ip>\d{1,3}(?:\.\d{1,3}){3})|(?:[\w-]+\.)+(?P<endung>xn--[\w-]+|[^\W\d_]{2,}))"
                   r"(?P<port>:\d{1,5})?(?![\w@-])(?P<pfad>/[^\s<>\"']*)?", re.IGNORECASE)
_ADRESSE = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
# Form einer IBAN: Ländercode, zwei Prüfziffern, Vierergruppen (getrennt durch Leerzeichen, Bindestrich, Punkt,
# Schrägstrich, Zeilenumbruch oder ohne), ein kurzer Rest; Groß und Klein gleich.
_IBAN_TRENNER = r"(?:[ ./-]|\r?\n)"
_IBAN = re.compile(rf"\b[A-Z]{{2}}\d{{2}}(?:{_IBAN_TRENNER}?[A-Z0-9]{{4}}){{2,7}}(?:{_IBAN_TRENNER}?[A-Z0-9]{{1,3}})?\b",
                   re.IGNORECASE)
_ZAHL = r"\d+(?:[.,']\d{3})*(?:[.,]\d{1,2})?"
_VIELFACH = r"Millionen|Million|Milliarden|Milliarde|Tausend|k|Tsd\.?|Mio\.?|Mrd\.?"
_VIELFACH_VOR = _VIELFACH + r"|T"  # „5 T€“: einzelnes T nur direkt vor der Währung
_WAEHRUNG = r"EUR|Euros?|€|USD|Dollars?|\$|CHF|Franken|GBP|Pfund|£"
_BETRAG = re.compile(rf"(?<![\w.,])(?:(?P<w1>{_WAEHRUNG})\s?(?P<z1>{_ZAHL})(?:\s?(?P<v1>{_VIELFACH}))?"
                     rf"|(?P<z2>{_ZAHL})(?:\s?(?P<v2>{_VIELFACH_VOR}))?\s?(?P<w2>{_WAEHRUNG}))(?![\w])", re.IGNORECASE)
# Zuerst Nummern mit Punkten (nur ab 0 oder +), dann die übliche Schreibweise mit Leerzeichen, Bindestrich, Schrägstrich.
_TELEFON = re.compile(r"(?<![\w+.])(?:[+0]\d+(?:\.\d+)+|(?:\+|00)?\d[\d \-/()]{5,}\d)(?!\w|\.\d)")
_DATUM = re.compile(r"\d{1,2}\.\d{1,2}\.(?:\d{2}|\d{4})")
_WAEHRUNGEN = {"€": "EUR", "EURO": "EUR", "EUROS": "EUR", "$": "USD", "DOLLAR": "USD", "DOLLARS": "USD",
               "FRANKEN": "CHF", "PFUND": "GBP", "£": "GBP"}
_FAKTOR = {"K": 10**3, "T": 10**3, "TSD": 10**3, "TAUSEND": 10**3, "MIO": 10**6, "MILLION": 10**6,
           "MILLIONEN": 10**6, "MRD": 10**9, "MILLIARDE": 10**9, "MILLIARDEN": 10**9}
_ARTEN = ("link", "adresse", "iban", "betrag", "telefon")  # Reihenfolge des Ausschneidens: Links vor Adressen usw.
# Kyrillische und griechische Doppelgänger lateinischer Buchstaben; nur für den Vergleich zurückgesetzt.
_DOPPELGAENGER = str.maketrans(
    "аеорсухіјѕԁвкмнтАВЕКМНОРСТУХІЈЅ" "αβεικνορτυχγΑΒΕΖΗΙΚΜΝΟΡΤΥΧ",
    "aeopcyxijsdbkmhtABEKMHOPCTYXIJS" "abeiknoptuxyABEZHIKMNOPTYX")
_DOPPELGAENGER[0x3002] = "."  # ideographischer Punkt (auch halbbreit, nach NFKC)
_LEERRAUM = "\t\n\r\f\v"
_AT = re.compile(r"(?<=\w)\s*[\[(]\s*at\s*[\])]\s*(?=\w)", re.IGNORECASE)
_DOT = re.compile(r"(?<=\w)\s*[\[(]\s*dot\s*[\])]\s*(?=\w)", re.IGNORECASE)


def _vorbereiten(text: str) -> str:
    """Gleiche Vorbereitung für Entwurf und bekannte Texte, damit getarnte Schreibweisen nicht durchrutschen:
    NFKC (Vollbreit-@ wird @), unsichtbare Zeichen entfernen, alle Leerzeichen-Arten zu einem Leerzeichen,
    „[at]“/„(at)“ zu @, „[dot]“/„(dot)“ zu Punkt, Doppelgänger zu lateinischen Buchstaben."""
    text = unicodedata.normalize("NFKC", text)
    text = "".join("" if _unsichtbar(z) else " " if unicodedata.category(z) == "Zs" else z for z in text)
    text = _DOT.sub(".", _AT.sub("@", text))
    return text.translate(_DOPPELGAENGER)


def _unsichtbar(zeichen: str) -> bool:
    """Formatzeichen (Cf), Steuerzeichen außer normalem Leerraum, Variationsselektoren und U+034F."""
    kategorie, nummer = unicodedata.category(zeichen), ord(zeichen)
    return (kategorie == "Cf" or (kategorie == "Cc" and zeichen not in _LEERRAUM) or nummer == 0x034F
            or 0xFE00 <= nummer <= 0xFE0F or 0xE0100 <= nummer <= 0xE01EF)


def _iban_gueltig(wert: str) -> bool:
    """Prüfsumme nach ISO 13616 (mod 97)."""
    umgestellt = wert[4:] + wert[:4]
    return 15 <= len(wert) <= 34 and int("".join(str(int(z, 36)) for z in umgestellt)) % 97 == 1


def _betrag_normal(waehrung: str, zahl: str, vielfach: str | None = None) -> str:
    """„120,50 EUR“, „EUR 120.50“, „120,50 Euros“ und „120,50 €“ werden gleich: Währung und Betrag in Cent
    (Vielfache wie „1,5 Mio“ ausgerechnet)."""
    waehrung = _WAEHRUNGEN.get(waehrung.upper(), waehrung.upper())
    nachkomma = re.search(r"[.,](\d{1,2})$", zahl)
    ganz = zahl[:nachkomma.start()] if nachkomma else zahl
    cent = int(re.sub(r"\D", "", ganz) or "0") * 100 + (int(nachkomma.group(1).ljust(2, "0")) if nachkomma else 0)
    faktor = _FAKTOR[vielfach.rstrip(".").upper()] if vielfach else 1
    return f"{waehrung}:{cent * faktor}"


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
    text = _vorbereiten(text)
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
        nackt = not re.match(r"(?:https?://|www\.)", wert, re.IGNORECASE)
        if nackt and not m.group("pfad") and (m.group("ip") or not re.fullmatch(_ENDUNGEN, m.group("endung"), re.IGNORECASE)):
            return None  # Dateiname, Abkürzung oder zusammengeschriebener Satz, kein Link
        return art, wert, re.sub(r"^(?:https?://)?(?:www\.)?", "", wert.lower()).rstrip("/")
    if art == "adresse":
        return art, wert, wert.lower()
    if art == "iban":
        kompakt = re.sub(r"[\s./-]", "", wert).upper()
        return (art, kompakt, kompakt) if _iban_gueltig(kompakt) else None
    if art == "betrag":
        return art, wert, _betrag_normal(m.group("w1") or m.group("w2"), m.group("z1") or m.group("z2"),
                                         m.group("v1") or m.group("v2"))
    if len(re.sub(r"\D", "", wert)) < 7 or _DATUM.fullmatch(wert):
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
