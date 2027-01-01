"""Fachregeln ohne Datenhaltung: Prüfen und einheitliche Schreibweise.

Web-Schnittstelle, Konnektor und Abrufer nutzen dieselben Regeln; nichts hiervon kennt HTTP oder SQLite.
"""
from __future__ import annotations

import functools
import re
import unicodedata
from difflib import SequenceMatcher
import urllib.parse
from datetime import date, datetime, timedelta, timezone

SPRACHEN = ("de", "en")
# Kanäle, über die etwas hereinkommt. Ein Konto hat genau einen Kanal.
KANAELE = ("mail", "whatsapp", "signal", "imessage", "linkedin", "kalender")
# Arten einer Unterhaltung (docs/datenmodell.md); eine persönliche Mail ist „direkt“.
UNTERHALTUNG_ARTEN = ("direkt", "gruppe", "rundschreiben", "automatisch", "an_mich")
RICHTUNGEN = ("eingehend", "ausgehend")
# Arten einer Kennung: Mailadresse, Telefonnummer, sonst das Profil in einem Netzwerk (Wert, wie die Quelle ihn nennt).
KENNUNG_ARTEN = ("mail", "telefon", "whatsapp", "signal", "imessage", "linkedin")
EMPFAENGER_ROLLEN = ("an", "kopie", "blindkopie")
KONTO_ZUSTAENDE = ("neu", "laeuft", "gestoert", "angehalten")
# Warum ein Konto gestört ist (Text im Katalog unter `stoerung.<code>`): Anmeldung abgelehnt, Server nicht erreichbar,
# unerwartete Antwort des Servers, Ordner „Gesendet“ nicht gefunden, Fehler im Dienst selbst.
ZUSTAND_GRUENDE = ("anmeldung", "verbindung", "antwort", "ordner_gesendet", "schluessel", "pause", "intern", "still", "kalender")
# In solchen Unterhaltungen werden Absender und Empfänger zu Personen; Rundschreiben und automatische Absender nicht.
KONTAKT_ARTEN = ("direkt", "gruppe")
# Stand der Zuordnung einer Kennung zu einer Person. Nach außen gilt die Person nur bei `sicher` und `bestaetigt`;
# `vergessen`: Die Person wurde vergessen, die Kennung bekommt von selbst keine neue.
ZUORDNUNG_STAENDE = ("", "sicher", "bestaetigt", "vorgeschlagen", "vergessen")
WIRKSAM = ("sicher", "bestaetigt")
# Warum zwei Personen dieselbe sein könnten. `getrennt` hält fest, dass der Betreiber ein Paar getrennt hat.
VORSCHLAG_GRUENDE = ("gleicher_name", "signatur", "adresse_aehnlich", "claude", "getrennt", "linkedin")
VORSCHLAG_STAENDE = ("offen", "angenommen", "verworfen", "verschieden")  # verschieden: Claude hat das Paar zur Seite gelegt (#387)
VORSCHLAG_URTEILE = ("dieselbe", "verschieden", "zweifel")
# Was im Verlauf einer Person stehen kann.
VERLAUF_PERSON = ("angelegt", "entstanden", "aufgenommen", "umbenannt", "notiz", "merkmale", "nicht_fuer_claude", "kennung_zugeordnet",
                  "kennung_geloest", "zusammengefuehrt", "getrennt", "vorschlag_verworfen", "als_verschieden", "vergessen",
                  "nachgeschlagen", "nachschlagen_bestaetigt", "nachschlagen_verworfen", "sofort_melden")
NOTIZ_HOECHSTENS = 10_000
MERKMAL_LAENGE = 40
MERKMALE_HOECHSTENS = 30
SIGNATUR_ZEILEN = 12  # so viele Zeilen am Ende einer Nachricht gelten als Signatur

_MAIL = re.compile(r"^[^@\s<>()\[\],;:\"\\]+@[^@\s<>()\[\],;:\"\\]+\.[^@\s<>()\[\],;:\"\\.]+$")
_TELEFON = re.compile(r"^\+[1-9]\d{6,14}$")  # internationales Format (E.164)
_KURZNAME = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
SUCHE_WOERTER = 10  # mehr Wörter einer Suche werden abgelehnt
SUCHE_WORTLAENGE = 60
_KAPUTT = re.compile(r"[\ud800-\udfff\x00]")  # halbe Zeichenpaare (aus nicht lesbaren Bytes) und Nullzeichen
# Zeichen, die in einer Adresse nichts verloren haben: Steuerzeichen, unsichtbare Zeichen, Leerraum aller Art.
_UNSICHTBAR = ("Cc", "Cf", "Cs", "Co", "Cn", "Zs", "Zl", "Zp")
_WHATSAPP = re.compile(r"^(\d{7,15})@s\.whatsapp\.net$")
_LINKEDIN = re.compile(r"^(?:https?://)?(?:[a-z]{1,3}\.)?linkedin\.com/in/([^/?#\s]+)/?(?:[?#]\S*)?$", re.IGNORECASE)
# Absender, denen man nicht antworten kann: Sie werden nie von selbst zu einer Person.
_OHNE_ANTWORT = re.compile(r"^(no[-_.]?reply|do[-_.]?not[-_.]?reply|nicht[-_.]?antworten|mailer-daemon|postmaster|bounces?)([-+.].*)?$")
# Fehlerwörter im Betreff einer Meldung (#191), je als ganzes Wort, Groß-/Kleinschreibung egal.
_FEHLERWORT = re.compile(r"(?<!\w)(fehlgeschlagen|fehler|nicht\s+erreichbar|failed|failure|error|down)(?!\w)", re.IGNORECASE)
# Was im Text wie eine Telefonnummer aussieht: beginnt mit +, 00 oder 0, danach Ziffern mit den üblichen Trennern.
_NUMMER_IM_TEXT = re.compile(r"(?<![\w+])(?:\+|00|0)\d(?:[ \t./()\-–]{0,3}\d){6,16}(?!\w)")
_TITEL = {"dr", "prof", "ing", "dipl", "med", "herr", "frau", "mr", "mrs", "ms"}
SIGNATUR_ZEILE = 300  # längere Zeilen sind keine Signatur


class Fehler(Exception):
    """Fachlicher Fehler; `code` ist zugleich der Schlüssel des Textes im Textkatalog (`fehler.<code>`)."""

    def __init__(self, code: str, **angaben):
        super().__init__(code)
        self.code = code
        self.angaben = angaben


# Antwort- und Weiterleitungs-Vorsatz am Anfang eines Betreffs (Re:, AW:, Fwd:, WG: …), auch mehrfach und mit Zähler.
_BETREFF_VORSATZ = re.compile(r"^\s*((re|aw|antw|fwd?|wg|wtr)\s*(\[\d+\])?\s*:\s*)+", re.IGNORECASE)
BETREFF_MUSTER_LAENGE = 60


def betreff_muster(betreff: str | None) -> str:
    """Die Form eines Betreffs ohne seinen Inhalt (#192): ohne Antwort-Vorsatz, kleingeschrieben, jede Ziffernfolge als #
    (Trenner zwischen zwei # als Leerzeichen), Leerraum zusammengefasst, höchstens BETREFF_MUSTER_LAENGE Zeichen."""
    muster = re.sub(r"\d+", "#", _BETREFF_VORSATZ.sub("", betreff or "").lower())
    muster = " ".join(re.sub(r"(?<=#)[-–/.:,](?=#)", " ", muster).split())
    return muster[:BETREFF_MUSTER_LAENGE].rstrip()


def lesbar(wert: str) -> str:
    """Ersetzt, was sich nicht speichern lässt (halbe Zeichenpaare aus nicht lesbaren Bytes, Nullzeichen) durch „�“."""
    return _KAPUTT.sub("\ufffd", wert)


def text_lesen(wert, laenge: int, code: str, pflicht: bool = False, kuerzen: bool = False) -> str:
    """Freitext säubern (Ränder weg) und auf eine Höchstlänge prüfen.

    Mit `kuerzen` wird ein zu langer Text abgeschnitten statt abgelehnt: für Inhalte fremder Herkunft (Betreff, Name),
    an denen keine ganze Nachricht scheitern soll."""
    if wert is None:
        wert = ""
    if not isinstance(wert, str):
        raise Fehler(code)
    wert = lesbar(wert).strip()
    if kuerzen:
        wert = wert[:laenge].rstrip()
    if len(wert) > laenge or (pflicht and not wert):
        raise Fehler(code)
    return wert


def kurzname_lesen(wert) -> str:
    """Kurzname eines Kontos: Kleinbuchstaben, Ziffern, Bindestriche. Unter ihm stehen die Zugangsdaten in den Einstellungen."""
    if not isinstance(wert, str) or len(wert) > 40 or not _KURZNAME.fullmatch(wert):
        raise Fehler("kurzname")
    return wert


def mailadresse_lesen(wert) -> str:
    """Mailadresse in einheitlicher Schreibweise: ohne Ränder und spitze Klammern, klein geschrieben.

    Bewusst keine weiteren Kunststücke (Punkte oder „+zusatz“ bleiben stehen): Zwei Schreibweisen, die ein Anbieter
    gleich behandelt, führt erst die Personen-Logik zusammen, nicht die Schreibweise.
    """
    if not isinstance(wert, str):
        raise Fehler("mailadresse")
    wert = wert.strip()
    if wert.startswith("<") and wert.endswith(">"):
        wert = wert[1:-1].strip()
    wert = unicodedata.normalize("NFC", wert).lower()  # dieselbe Adresse, gleich wie die Umlaute zusammengesetzt sind
    if len(wert) > 254 or not _MAIL.fullmatch(wert) or ".." in wert.split("@")[1]:
        raise Fehler("mailadresse")
    if any(unicodedata.category(zeichen) in _UNSICHTBAR for zeichen in wert):
        raise Fehler("mailadresse")
    return wert


def telefonnummer_lesen(wert, landesvorwahl: str = "49") -> str:
    """Telefonnummer im internationalen Format (`+4917139200…`).

    Erlaubt sind die üblichen Schreibweisen: Leerzeichen, Striche aller Art, Punkte, Schrägstriche und Klammern als
    Trenner (auch unsichtbare Zeichen, wie sie beim Kopieren aus Kontakten mitkommen), „(0)“ hinter der Landesvorwahl,
    `00` statt `+` und die nationale Schreibweise mit führender Null; sie bekommt die Landesvorwahl der Instanz.
    Steht hinter der eigenen Landesvorwahl noch die Null der Ortsvorwahl (`+49 0171 …`), fällt sie weg; nur in Italien
    (39) gehört sie zur Nummer. Eine Nummer ohne `+`, `00` oder führende Null ist nicht eindeutig und wird abgelehnt.
    """
    if not isinstance(wert, str):
        raise Fehler("telefonnummer")
    wert = "".join(z for z in wert if unicodedata.category(z) not in ("Cf", "Zs")).strip()
    plus = wert.startswith("+")
    wert = wert.replace("(0)", "") if plus or wert.startswith("00") else wert
    ziffern = "".join(z for z in (wert[1:] if plus else wert) if z not in " \t./()" and unicodedata.category(z) != "Pd")
    if not (ziffern.isascii() and ziffern.isdigit()):
        raise Fehler("telefonnummer")
    if plus:
        nummer = "+" + ziffern
    elif ziffern.startswith("00"):
        nummer = "+" + ziffern[2:]
    elif ziffern.startswith("0"):
        nummer = "+" + landesvorwahl + ziffern[1:]
    else:
        raise Fehler("telefonnummer")
    if landesvorwahl != "39" and nummer.startswith("+" + landesvorwahl + "0"):
        nummer = "+" + landesvorwahl + nummer[len(landesvorwahl) + 1:].lstrip("0")
    if not _TELEFON.fullmatch(nummer):
        raise Fehler("telefonnummer")
    return nummer


# Regelarten neben der Absender-Regel (#269): alle Absender einer Domain und Betreff-Muster. Ziel bleibt „Rundschreiben“.
MUSTER_ARTEN = ("domain", "betreff")
_DOMAIN = re.compile(r"[a-z0-9](?:[a-z0-9-]*[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]*[a-z0-9])?)+")
MUSTER_BETREFF_LAENGE = (4, 120)  # kürzere Muster träfen zu viel („Re:“), längere sind kein Anfang eines Betreffs mehr


def muster_lesen(art, wert) -> tuple[str, str]:
    """Art und Wert einer Muster-Regel in einheitlicher Schreibweise: eine Domain klein geschrieben (mindestens ein Punkt,
    nur Buchstaben, Ziffern und Bindestrich), ein Betreff-Muster mit einfachen Leerzeichen (4 bis 120 Zeichen, nur druckbare)."""
    if art not in MUSTER_ARTEN or not isinstance(wert, str):
        raise Fehler("regel_muster")
    wert = " ".join(unicodedata.normalize("NFC", wert).split())
    if art == "domain":
        wert = wert.lower()
        if len(wert) > 253 or not _DOMAIN.fullmatch(wert):
            raise Fehler("regel_muster")
    elif not MUSTER_BETREFF_LAENGE[0] <= len(wert) <= MUSTER_BETREFF_LAENGE[1] or not wert.isprintable():
        raise Fehler("regel_muster")
    return art, wert


def muster_passt_domain(art: str | None, wert: str | None, domain: str) -> bool:
    """Eine Mailadresse gehört genau zu dieser Domain (keine Unterdomain, kein Nachahmer mit längerem Namen)."""
    return art == "mail" and bool(wert) and wert.lower().endswith("@" + domain)


def muster_passt_betreff(betreff: str | None, muster: str) -> bool:
    """Der Betreff beginnt mit dem Muster; Groß- und Kleinschreibung und Leerraum zählen nicht."""
    return " ".join(unicodedata.normalize("NFC", betreff or "").split()).casefold().startswith(muster.casefold())


# Vorschläge für Regeln (#270): Domains, hinter denen einzelne Menschen stehen, bekommen nie eine Domain-Regel.
FREEMAIL = frozenset({
    "gmail.com", "googlemail.com", "outlook.com", "outlook.de", "hotmail.com", "hotmail.de", "live.com", "live.de", "msn.com",
    "yahoo.com", "yahoo.de", "icloud.com", "me.com", "mac.com", "aol.com", "gmx.de", "gmx.net", "gmx.at", "gmx.ch", "web.de",
    "t-online.de", "freenet.de", "posteo.de", "mailbox.org", "proton.me", "protonmail.com", "mail.de", "arcor.de", "online.de"})
VORSCHLAG_NACHRICHTEN_MINDEST = 3  # so viele eingehende Nachrichten ohne Antwort braucht ein Vorschlag mindestens
VORSCHLAG_ABSENDER_MINDEST = 2  # von so vielen verschiedenen Absendern
BETREFF_ANFANG_MINDEST = 4  # kürzer als vier Zeichen ist kein Betreff-Anfang


def betreff_anfang(betreffs: list[str], hoechstens: int = 120) -> str:
    """Der längste gemeinsame Wortanfang der Betreffs (Groß- und Kleinschreibung egal, geschrieben wie im ersten), nach ganzen
    Wörtern auf höchstens `hoechstens` Zeichen gekürzt; leer, wenn schon das erste Wort abweicht."""
    listen = [" ".join(unicodedata.normalize("NFC", b or "").split()).split(" ") for b in betreffs]
    anfang = []
    for woerter in zip(*listen):
        if len({w.casefold() for w in woerter}) != 1 or len(" ".join(anfang + [woerter[0]])) > hoechstens:
            break
        anfang.append(woerter[0])
    return " ".join(anfang)


def kennung_lesen(art, wert, landesvorwahl: str = "49") -> tuple[str, str]:
    """Art und Wert einer Kennung in einheitlicher Schreibweise.

    Profile eines Netzwerks bleiben, wie die Quelle sie nennt (nur die Ränder fallen weg): Ihre Kennungen sind
    undurchsichtig, und Groß- und Kleinschreibung kann dort etwas bedeuten. Zwei Ausnahmen: Ein Chat-Profil, das
    selbst eine Nummer oder Adresse ist, und ein LinkedIn-Profil, das als Adresse der Profilseite kommt.
    """
    if art == "mail":
        return art, mailadresse_lesen(wert)
    if art == "telefon":
        return art, telefonnummer_lesen(wert, landesvorwahl)
    if art not in KENNUNG_ARTEN:
        raise Fehler("kennung_art")
    wert = unicodedata.normalize("NFC", text_lesen(wert, 200, "kennung", pflicht=True))
    # Gleiche Nummer, gleiche Adresse: Ein Chat-Profil, das eine vollständige Nummer (oder bei iMessage eine
    # Mailadresse) ist, wird zu dieser Nummer oder Adresse. So ist es über alle Kanäle dieselbe Kennung.
    if art in ("whatsapp", "signal", "imessage"):
        jid = _WHATSAPP.fullmatch(wert) if art == "whatsapp" else None
        nummer = "+" + jid.group(1) if jid else wert
        if nummer.startswith("+"):
            try:
                return "telefon", telefonnummer_lesen(nummer, landesvorwahl)
            except Fehler:
                pass
        if art == "imessage" and "@" in wert:
            try:
                return "mail", mailadresse_lesen(wert)
            except Fehler:
                pass
    if art == "linkedin":
        profil = _LINKEDIN.fullmatch(wert)
        if profil:
            return art, profil.group(1).lower()
    return art, wert


def original_adresse(kanal, art, beteiligte, landesvorwahl: str = "49") -> str:
    """Adresse, die die Unterhaltung in der Original-App öffnet, oder ein leerer Text (#212).

    Nur für eine direkte Unterhaltung mit genau einem Gegenüber. Die Adresse öffnet die Unterhaltung, nie die einzelne
    Nachricht, und verändert an der Quelle nichts. WhatsApp und Signal brauchen eine Telefonnummer, iMessage eine Nummer
    oder Mailadresse. LinkedIn bekommt keine: Die Schnittstelle liefert keine Adresse, die die Unterhaltung öffnet.
    """
    if art != "direkt" or kanal not in ("whatsapp", "signal", "imessage") or not isinstance(beteiligte, list):
        return ""
    try:
        kennungen = {kennung_lesen(kanal, wert, landesvorwahl) for wert in beteiligte}
    except Fehler:
        return ""
    if len(kennungen) != 1:
        return ""
    art_kennung, wert = kennungen.pop()
    if art_kennung == "telefon":
        if kanal == "whatsapp":
            return "https://wa.me/" + wert[1:]
        if kanal == "signal":
            return "https://signal.me/#p/" + urllib.parse.quote(wert, safe="")
    if kanal == "imessage" and art_kennung in ("telefon", "mail"):
        return "imessage://" + urllib.parse.quote(wert, safe="")
    return ""


def zeitpunkt_lesen(wert) -> str:
    """Zeitpunkt mit Zeitzone (ISO 8601) als UTC in der Form JJJJ-MM-TTTHH:MM:SSZ; so lässt er sich als Text ordnen.

    Ob ein Zeitpunkt glaubhaft ist (eine Mail aus dem Jahr 999 oder 2999), prüft das nicht; das entscheidet der Abrufer."""
    if isinstance(wert, datetime):
        zeit = wert
    else:
        try:
            zeit = datetime.fromisoformat(wert)
        except (TypeError, ValueError):
            raise Fehler("zeitpunkt") from None
    if zeit.tzinfo is None:
        raise Fehler("zeitpunkt")
    try:
        zeit = zeit.astimezone(timezone.utc)
    except (OverflowError, ValueError):
        raise Fehler("zeitpunkt") from None
    # Das Jahr immer vierstellig (strftime füllt es nicht überall auf), sonst stimmt die Ordnung als Text nicht.
    return f"{zeit.year:04d}-{zeit.month:02d}-{zeit.day:02d}T{zeit.hour:02d}:{zeit.minute:02d}:{zeit.second:02d}Z"


def werktage_nach(tag: str, n: int) -> str:
    """Der Tag `n` Werktage nach `tag` (JJJJ-MM-TT): Montag bis Freitag zählen, Samstag und Sonntag nicht. Feiertage kennt die Regel nicht
    (#422: einfach und überall gleich; am Feiertag ist Nachfassen höchstens einen Tag früher fällig als nötig)."""
    d = date.fromisoformat(tag)
    while n > 0:
        d += timedelta(days=1)
        if d.weekday() < 5:
            n -= 1
    return d.isoformat()


def tag_lesen(wert, code: str = "datum") -> str:
    """Datum als JJJJ-MM-TT prüfen und so zurückgeben."""
    try:
        if not isinstance(wert, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", wert) or not wert.isascii():
            raise ValueError
        return date.fromisoformat(wert).isoformat()
    except ValueError:
        raise Fehler(code) from None


def tag_grenzen(tag: str, zone) -> tuple[str, str]:
    """Anfang und Ende (ausschließlich) eines Tages in der Zeitzone `zone`, als UTC-Zeitpunkte; ein Tag mit Zeitumstellung dauert 23 oder 25 Stunden."""
    tag = date.fromisoformat(tag_lesen(tag))
    von, bis = (datetime(t.year, t.month, t.day, tzinfo=zone).astimezone(timezone.utc) for t in (tag, tag + timedelta(days=1)))
    return von.strftime("%Y-%m-%dT%H:%M:%SZ"), bis.strftime("%Y-%m-%dT%H:%M:%SZ")


def termin_beruehrt(beginn: str, ende: str | None, ganztags: bool, tag: str, zone) -> bool:
    """Berührt der Termin diesen Tag? Das Ende zählt ausschließlich; ohne Dauer zählt der Beginn; ganztägig gilt vom ersten bis zum letzten Tag einschließlich."""
    if ganztags:
        return beginn[:10] <= tag <= (ende or beginn)[:10]
    von, bis = tag_grenzen(tag, zone)
    if not ende or ende <= beginn:
        return von <= beginn < bis
    return beginn < bis and ende > von


def suchanfrage(eingabe) -> str:
    """Macht aus dem, was jemand ins Suchfeld tippt, eine Anfrage an den Volltext (FTS5).

    Jedes Wort steht in Anführungszeichen (damit kein Zeichen der Eingabe als Befehl an die Suche gilt) und zählt als
    Wortanfang; alle Wörter müssen vorkommen.
    """
    return " ".join(f'"{w}"*' for w in _suchwoerter(eingabe))


def _suchwoerter(eingabe) -> list[str]:
    """Die Wörter des Suchfelds, geprüft auf Leere und Länge (`suche_leer`, `suche_lang`)."""
    if not isinstance(eingabe, str):
        raise Fehler("suche_leer")
    woerter = [w for w in (re.sub(r"[^\w]+", " ", teil).strip() for teil in eingabe.split()) if w]
    if not woerter:
        raise Fehler("suche_leer")
    if len(woerter) > SUCHE_WOERTER or any(len(w) > SUCHE_WORTLAENGE for w in woerter):
        raise Fehler("suche_lang", woerter=SUCHE_WOERTER)
    return woerter


def vergleichstext(text: str | None) -> str:
    """Zum Vergleichen: ohne Groß- und Kleinschreibung und ohne Akzente. Reiner ASCII-Text gleich klein geschrieben (gleiches
    Ergebnis, ohne Zerlegung): Die Suche „alles“ vergleicht so Zehntausende Namen und Adressen (#459)."""
    if text is None or text.isascii():
        return (text or "").lower()
    zerlegt = unicodedata.normalize("NFKD", text.casefold())
    return "".join(z for z in zerlegt if not unicodedata.combining(z))


def vergleichswoerter(eingabe) -> list[str]:
    """Die Wörter des Suchfelds als Vergleichstext, für die Suche nach Personen und Terminen (Prüfung wie `suchanfrage`)."""
    return [w for wort in _suchwoerter(eingabe) for w in vergleichstext(wort).split()]


# ---- Doppelte Vorgänge (#337) -------------------------------------------------------------------------------------

def vorgang_namen_aehnlich(a: str, b: str) -> bool:
    """Die Nulllinie ohne Modell: Zwei Vorgangsnamen gelten als ähnlich, wenn die Wörter des kürzeren (mindestens zwei) im längeren
    stehen, wenigstens die Hälfte aller Wörter gleich ist oder sie ohne Trennzeichen fast gleich geschrieben sind (Büro-Umzug)."""
    w = [re.findall(r"[^\W_]{2,}", vergleichstext(n)) for n in (a, b)]
    if not w[0] or not w[1]:
        return False
    m = [set(x) for x in w]
    klein, gross = sorted(m, key=len)
    if len(klein) >= 2 and klein <= gross:
        return True
    if len(m[0] & m[1]) / len(m[0] | m[1]) >= 0.5:
        return True
    return SequenceMatcher(None, "".join(w[0]), "".join(w[1])).ratio() >= 0.85


# ---- Dieselbe Aussage in Woher und Akte (#640) --------------------------------------------------------------------------

_AUSSAGE_FUELLWOERTER = frozenset(vergleichstext(w) for w in (
    "der die das den dem des ein eine einen einem einer eines und oder aber auch noch von vom zum zur bei beim mit für auf aus über durch "
    "ist war sind waren hat hatte haben habt hast wird wurde sich ihr ihre ihren ihrer sie sein seine seiner euch dich dir ich mir uns wir "
    "dessen deren dort als mal bekannt kennst kennt kennen herkunft woher person "
    "the and from with who whom where was were has had you your her his they them she this that know known through via").split())


def _aussage_woerter(satz: str, ohne: frozenset[str]) -> set[str]:
    """Die tragenden Wörter eines Satzes, auf sechs Zeichen gekürzt (Mitgründer, Mitgründerin)."""
    return {w[:6] for w in re.findall(r"[^\W_]{3,}", vergleichstext(satz)) if w not in _AUSSAGE_FUELLWOERTER and w not in ohne}


def wiederholt_aussage(text: str, aussage: str, name: str | None = None) -> bool:
    """Steht ein Satz von `aussage` im Wesentlichen auch in `text`? Ja, wenn ein Satz in `text` mindestens drei Viertel seiner tragenden
    Wörter (wenigstens zwei; ohne den Namen der Person) enthält und zur Hälfte aus ihnen besteht. Wer nur ein Stichwort davon nennt
    oder den Satz um viel Neues erweitert, wiederholt nicht."""
    ohne = frozenset(re.findall(r"[^\W_]+", vergleichstext(name)))
    a, b = ([_aussage_woerter(s, ohne) for s in re.split(r"(?<=[.!?])\s+|\n+", x)] for x in (aussage, text))
    return any(len(w) >= 2 and len(w & v) >= 0.75 * len(w) and len(w & v) >= 0.5 * len(v) for w in a for v in b)


# ---- Zuordnung neuer Nachrichten zu Vorgängen (#418) --------------------------------------------------------------------

_BETREFF_VORSATZ = re.compile(r"^\s*((aw|re|wg|fw|fwd|antwort|weitergeleitet)\s*:\s*)+", re.IGNORECASE)
ZUORDNUNG_BEZUEGE = ("anhang", "betreff", "nennt")  # Reihenfolge der Stärke: Anhang vor Betreff vor bloßer Nennung


def betreff_kern(betreff: str | None) -> str:
    """Der Betreff ohne „AW:“, „WG:“ und Co., ohne Zeichensetzung und Akzente, zum Vergleichen."""
    return " ".join(re.findall(r"[^\W_]+", vergleichstext(_BETREFF_VORSATZ.sub("", betreff or ""))))


def _betreff_taugt(kern: str) -> bool:
    return len(kern.split()) >= 2 or len(kern) >= 10  # „Betreff“, „Termin“, „Frage“ verbinden nichts


def _anhang_kern(name: str) -> str:
    return " ".join(re.findall(r"[^\W_]+", vergleichstext(name.rsplit(".", 1)[0] if "." in name else name)))


def zuordnung_bezug(neu: dict, alt: dict) -> str | None:
    """Die Nulllinie ohne Modell (#418): Bezieht sich die neue Nachricht auf die alte? `neu` und `alt` sind {betreff, text, anhaenge
    [{name, groesse}]}. `anhang`: derselbe Anhang (Name und, wenn beide sie kennen, Größe); `betreff`: derselbe Betreff ohne Vorsatz
    (nicht zu allgemein); `nennt`: der Text oder Betreff der neuen nennt den Betreff oder einen Anhangnamen der alten. Sonst nichts."""
    for a in alt.get("anhaenge") or ():
        for b in neu.get("anhaenge") or ():
            if len(_anhang_kern(a["name"])) >= 6 and _anhang_kern(a["name"]) == _anhang_kern(b["name"]) \
                    and (not a.get("groesse") or not b.get("groesse") or a["groesse"] == b["groesse"]):
                return "anhang"
    kern_alt, kern_neu = betreff_kern(alt.get("betreff")), betreff_kern(neu.get("betreff"))
    if kern_alt and kern_alt == kern_neu and _betreff_taugt(kern_alt):
        return "betreff"
    lesbar = " ".join(re.findall(r"[^\W_]+", vergleichstext((neu.get("betreff") or "") + " " + (neu.get("text") or ""))))
    namen = [_anhang_kern(a["name"]) for a in alt.get("anhaenge") or ()]
    if (_betreff_taugt(kern_alt) and len(kern_alt.split()) >= 2 and kern_alt in lesbar) or any(len(k) >= 6 and k in lesbar for k in namen):
        return "nennt"
    return None


# ---- „Wer ist das?“ (#37) ----------------------------------------------------------------------------------------

# Allgemeine Mailanbieter: Ihre Domain sagt nichts über die Firma.
ALLGEMEINE_ANBIETER = ("gmail", "googlemail", "web.de", "gmx", "icloud", "me", "outlook", "hotmail", "live", "yahoo",
                       "t-online", "freenet", "posteo", "proton")
# Zweite Ebene unter einer Länderendung (beispiel.co.uk): Die Firma steht dann eine Ebene weiter links.
ZWEITE_EBENEN = ("co", "com", "org", "net", "ac", "gov", "edu", "ltd", "plc")
SUCHWORT_LAENGE = 120
_HOST = re.compile(r"[a-z0-9.-]+")
ANGABE_LAENGE = 2000
LINKEDIN_SUCHE = "https://www.linkedin.com/search/results/people/?keywords="
NACHSCHLAGEN_STAENDE = ("laeuft", "ungeprueft", "bestaetigt", "verworfen")
NACHSCHLAGEN_ANGABEN = ("rolle", "firma", "hintergrund")


def firma_aus_adresse(adresse) -> str:
    """Firmenname aus der Domain einer Mailadresse, ohne Endung und Unterdomänen; bei allgemeinen Anbietern leer."""
    if not isinstance(adresse, str) or "@" not in adresse:
        return ""
    teile = adresse.rsplit("@", 1)[1].strip().lower().rstrip(".").split(".")
    if len(teile) > 2 and teile[-2] in ZWEITE_EBENEN:
        teile = teile[:-2] + [teile[-2] + "." + teile[-1]]
    if len(teile) < 2 or not teile[-2]:
        return ""
    name = teile[-2]
    return "" if name in ALLGEMEINE_ANBIETER or f"{name}.{teile[-1]}" in ALLGEMEINE_ANBIETER else name


def _suchwort(wert, pflicht: bool) -> str:
    if isinstance(wert, str) and any(unicodedata.category(z) in ("Cc", "Cf", "Zl", "Zp") for z in wert):
        raise Fehler("eingabe")  # Zeilenumbrüche und Steuerzeichen
    return text_lesen(wert, SUCHWORT_LAENGE, "eingabe", pflicht=pflicht)


def suchwoerter_lesen(name, firma) -> tuple[str, str]:
    """Die Suchwörter, die beim Nachschlagen hinausgehen: Name (Pflicht) und Firma (darf leer sein)."""
    return _suchwort(name, True), _suchwort(firma, False)


# „Eine Firma?“ (#655): Der Firmenname aus der Signatur nach festen Regeln. Gesucht wird in den letzten Zeilen des eigenen Textes (ohne
# Zitat) eine Zeile mit Rechtsform oder mit Wörtern der Firmenadresse; Zeilen mit Adresse, Verweis oder Telefonnummer sind keine Namen.
_RECHTSFORM = re.compile(r"\b(?:gmbh|mbh|ag|kg|kgaa|ug|ohg|gbr|e\.\s?v\.|e\.\s?k\.|se|ltd|inc|llc|plc|sarl|bv)(?:\b|(?<=\.))", re.IGNORECASE)
_KEIN_NAME = re.compile(r"@|https?:|www\.|\d{3}")
SIGNATUR_ZEILEN = 8  # so viele letzte Zeilen des eigenen Textes gelten als Signatur


def signatur_firma(text, domain: str) -> str:
    """Der Firmenname aus der Signatur oder leer: die Zeile mit Rechtsform, sonst die mit den meisten Wörtern der Firmenadresse."""
    woerter = {w for w in re.split(r"[^a-z0-9äöüß]+", (firma_aus_adresse("x@" + domain) or "").casefold()) if len(w) >= 4}
    zeilen = [z.strip() for z in eigener_text(text or "").splitlines() if z.strip()][-SIGNATUR_ZEILEN:]
    besten, wert = "", 0
    for zeile in zeilen:
        if len(zeile) > 80 or _KEIN_NAME.search(zeile):
            continue
        treffer = sum(w in zeile.casefold() for w in woerter) + (10 if _RECHTSFORM.search(zeile) else 0)
        if treffer and treffer >= wert:
            besten, wert = zeile, treffer
    return besten


def firma_name_aus_domain(domain: str) -> str:
    """Ein lesbarer Name aus der Firmenadresse, wenn die Signatur keinen nennt: „albrecht-holzbau.example“ → „Albrecht-Holzbau“."""
    return "-".join(t[:1].upper() + t[1:] for t in (firma_aus_adresse("x@" + domain) or domain).split("-"))


def linkedin_suchverweis(name: str, firma: str) -> str:
    """Verweis auf die Personensuche von LinkedIn; er wird nur angezeigt, nie abgerufen."""
    woerter = " ".join(w.strip() for w in (name or "", firma or "") if w and w.strip())
    return LINKEDIN_SUCHE + urllib.parse.quote_plus(woerter)


def linkedin_profilverweis(profil: str) -> str:
    """Verweis auf ein Profil (#770), nur angezeigt, nie abgerufen. Ein Profil kann Zeichen schon kodiert tragen („%C3%BC“):
    erst lesen, dann einmal kodieren."""
    try:
        profil = urllib.parse.unquote(profil, errors="strict")
    except UnicodeDecodeError:
        pass
    return "https://www.linkedin.com/in/" + urllib.parse.quote(profil, safe="")


def _angabe(wert, urls: set) -> dict:
    """Eine Angabe mit Quelle; die Quelle muss unter den gelieferten Suchergebnissen stehen und nicht auf LinkedIn liegen."""
    if not isinstance(wert, dict) or not isinstance(wert.get("quelle"), str) or wert["quelle"] not in urls:
        raise Fehler("ohne_quelle")
    quelle = wert["quelle"]
    # Backslash, Leerraum und Steuerzeichen lesen Browser anders als Python (`linkedin.com\@evil.de`): ablehnen.
    if "\\" in quelle or any(z.isspace() or unicodedata.category(z)[0] == "C" for z in quelle):
        raise Fehler("ohne_quelle")
    try:
        teile = urllib.parse.urlsplit(quelle)
        host = (teile.hostname or "").lower()
    except ValueError:
        raise Fehler("ohne_quelle") from None
    # Nur einfache Hosts: Browser lesen „%2E“, „。“ oder Vollbreite als Punkt bzw. Buchstaben (Punycode bleibt erlaubt).
    if "%" in teile.netloc or not _HOST.fullmatch(host):
        raise Fehler("ohne_quelle")
    host = host.rstrip(".")
    if teile.scheme.lower() not in ("http", "https") or not host or host == "linkedin.com" or host.endswith(".linkedin.com"):
        raise Fehler("ohne_quelle")
    return {"text": text_lesen(wert.get("text"), ANGABE_LAENGE, "eingabe", pflicht=True), "quelle": wert["quelle"]}


def ergebnis_pruefen(ergebnis, gelieferte_urls) -> dict:
    """Prüft das Ergebnis einer Suche: Rolle, Firma, Hintergrund (je eine Angabe oder leer) und Unklares (Liste).
    Jede Angabe braucht eine Quelle aus `gelieferte_urls`; sonst `ohne_quelle`."""
    if not isinstance(ergebnis, dict) or not isinstance(ergebnis.get("unklar") or [], list):
        raise Fehler("ohne_quelle")
    urls = {u for u in gelieferte_urls if isinstance(u, str)}
    geprueft = {k: None if ergebnis.get(k) is None else _angabe(ergebnis[k], urls) for k in NACHSCHLAGEN_ANGABEN}
    geprueft["unklar"] = [_angabe(u, urls) for u in ergebnis.get("unklar") or []]
    return geprueft


# ---- Personen (Paket 3) --------------------------------------------------------------------------------------------

_SAMMEL = re.compile(r"^(info|kontakt|contact|office|mail|post|service|support|helpdesk|help|hilfe|kundenservice|kundendienst|team|hallo|hello|"
                     r"rechnung|rechnungen|billing|invoice|buchhaltung|accounting|bestellung|bestellungen|order|orders|versand|shop|"
                     r"vertrieb|sales|verkauf|newsletter|news|admin|abuse|datenschutz|privacy|bewerbung|jobs|zentrale|empfang|sekretariat)"
                     r"([-+.].*)?$")


def sammeladresse(art: str, wert: str) -> bool:
    """Ist das die Sammeladresse einer Firma oder eines Dienstes (info@, support@, rechnung@, noreply@ …), hinter der keine einzelne Person
    steht? Ein Paar, das nur darüber zusammenhängt, ist nie „dieselbe Person“."""
    return art == "mail" and (automatischer_absender(art, wert) or bool(_SAMMEL.fullmatch(wert.split("@")[0].casefold())))


def automatischer_absender(art: str, wert: str) -> bool:
    """Ist das eine Adresse ohne Antwortmöglichkeit (noreply@…, mailer-daemon@… und ähnliche)?"""
    return art == "mail" and bool(_OHNE_ANTWORT.fullmatch(wert.split("@")[0]))


def person_entsteht(unterhaltung_art: str, kennung_art: str, wert: str, eigen: bool, stand: str, hat_person: bool) -> bool:
    """Wird aus dieser Kennung von selbst eine Person? Nur aus Beteiligten persönlicher Unterhaltungen und Gruppen;
    nie aus Rundschreiben, automatischen Absendern, eigenen Kennungen oder einer Kennung, deren Person vergessen wurde."""
    if unterhaltung_art not in KONTAKT_ARTEN or eigen or hat_person or stand != "":
        return False
    return not automatischer_absender(kennung_art, wert)


def namensschluessel(name) -> str:
    """Woran zwei Namen als gleich gelten: ohne Titel, Akzente, Groß- und Kleinschreibung und Reihenfolge der Wörter
    („Yilmaz, Mehmet“ wie „Mehmet Yilmaz“). Leer, wenn der Name für einen Vergleich zu wenig hergibt (ein einzelnes
    Wort wie „Papa“, eine Adresse, eine Nummer)."""
    if not isinstance(name, str) or "@" in name:
        return ""
    zerlegt = unicodedata.normalize("NFKD", name.casefold().replace("ı", "i"))
    ohne_akzent = "".join(z for z in zerlegt if not unicodedata.combining(z))
    woerter = [w.strip("-") for w in re.split(r"[^\w-]+", ohne_akzent)]
    woerter = [w for w in woerter if w and not w.isdigit() and not all(teil in _TITEL for teil in w.split("-"))]
    if len(woerter) < 2 or not all(any(z.isalpha() for z in w) for w in woerter):
        return ""
    return " ".join(sorted(woerter))


# ---- Personennamen ohne Firmenzusatz (#747) -------------------------------------------------------------------------
# Viele Firmen hängen ihren Namen an den Anzeigenamen ihrer Leute („Mira Beispiel | Lindenhof e.V.“). Abgetrennt wird nur, was
# erkennbar eine Firma ist (Rechtsform, bekannte Firma der Person oder ihre Mail-Domain) und nur, wenn davor ein voller Name steht.

_ZUSATZ_TRENNER = (  # Art, Muster mit (Name, Zusatz); in dieser Reihenfolge, das deutlichste Zeichen zuerst
    ("strich", re.compile(r"^([^|]+)\|(.+)$")),
    ("klammer", re.compile(r"^(.+?)\s*[(\[]([^()\[\]]+)[)\]]$")),
    ("bindestrich", re.compile(r"^([^|]+?)\s*[-–—]\s+([^|]+)$")),
    ("wort", re.compile(r"^([^|]+?)\s+(?:@\s*|(?:bei|via)\s+)([^|]+)$")),
    ("komma", re.compile(r"^([^|,]+),\s*([^|,()\[\]]+)$")))
_FIRMENWORT = {"gmbh", "mbh", "ag", "kg", "kgaa", "ug", "ohg", "gbr", "se", "ltd", "inc", "llc", "plc", "sarl", "bv", "co", "mbb", "partg"}
_KEIN_PERSONENWORT = {"team", "service", "support", "kundenservice", "kundendienst", "kundenbetreuung", "info", "kontakt", "office", "vertrieb", "sales",
                      "marketing", "buchhaltung", "accounting", "rechnung", "event", "events", "newsletter", "redaktion", "verwaltung",
                      "sekretariat", "zentrale", "empfang", "shop", "hotel", "praxis", "kanzlei", "agentur", "verein", "stiftung", "gruppe",
                      "personal", "bewerbung", "autohaus", "stadtwerke", "sparkasse", "bank", "verlag", "versicherung", "apotheke", "restaurant",
                      "museum", "schule", "universität", "bildungswerk", "customer", "company", "und", "and", "der", "die", "das", "the", "für", "for"}
_NAMENSWORT = re.compile(r"[^\W\d_]+(?:['’´.\-]+[^\W\d_]+)*['’´.\-]*")


# Wörter, die in einer Klammer oder hinter einem Strich zu einem Menschen gehören: Geburtsname, Adelsname, Verwandtschaft.
_FAMILIE = re.compile(r"\b(?:geb|geborene[rn]?|née|nee|ehem|vormals|van|von|vom|zu|de|del|della|di|frau|mann|mutter|vater|mama|papa|sohn|tochter|bruder|"
                      r"schwester|oma|opa|tante|onkel)\b", re.IGNORECASE)
_KURZE_RECHTSFORM = {"ag", "se", "ug", "kg", "bv"}


def _rechtsform_da(text: str) -> bool:
    """Nennt der Text eine Rechtsform? Kurze gelten nur groß geschrieben und nicht am Anfang („Se Young“, „AG Jugend“ sind keine)."""
    return any(t[0].casefold() not in _KURZE_RECHTSFORM or (t[0].isupper() and text[:t.start()].strip()) for t in _RECHTSFORM.finditer(text))


def _zusatz_woerter(text: str) -> list[str]:
    """Die Wörter eines Firmennamens zum Vergleichen: ohne Rechtsform, Akzente und Groß/Klein; „ue“ gilt wie „ü“."""
    text = "".join(z for z in unicodedata.normalize("NFKD", _RECHTSFORM.sub(" ", text).casefold()) if not unicodedata.combining(z))
    return [re.sub(r"([aou])e", r"\1", w) for w in re.split(r"[\W_]+", text) if len(w) > 1 and w not in _FIRMENWORT]


def _voller_name(text: str) -> bool:
    """Steht hier der volle Name eines Menschen: mindestens zwei Wörter neben Titeln, nur Buchstaben, keine Abteilung, keine Rechtsform?"""
    woerter = text.replace(",", " ", 1).split()
    kern = [w for w in woerter if w.casefold().strip(".") not in _TITEL]
    return (2 <= len(kern) and len(woerter) <= 7 and all(_NAMENSWORT.fullmatch(w) for w in woerter) and not _rechtsform_da(text)
            and not any(teil in _KEIN_PERSONENWORT for w in kern for teil in w.casefold().split("-")))


def _im_postfach(wort: str, adressen) -> bool:
    return any(wort in "".join(_zusatz_woerter(a.partition("@")[0])) for a in adressen)


def _zusatz_ist_firma(art: str, zusatz: str, firmen: list[list[str]], adressen) -> bool:
    """Ist `zusatz` eine Firma? Ein einzelnes Wort in Klammern oder hinter einem Bindestrich könnte ein Geburts- oder Doppelname sein
    („Steffi Muster (Albrecht)“): Es zählt nur, wenn Firma und Domain genau so heißen. Hinter einem Komma könnten Vornamen stehen."""
    woerter, rechtsform = _zusatz_woerter(zusatz), _rechtsform_da(zusatz)
    if not woerter:
        return False
    domains = [d for d in ("".join(_zusatz_woerter(firma_aus_adresse(a))) for a in adressen) if d]
    ganz = "".join(woerter)
    if rechtsform:
        return True
    if art != "strich" and _FAMILIE.search(zusatz):
        return False
    if art in ("klammer", "bindestrich", "komma") and len(woerter) == 1:
        return ganz in domains and any(f[0] == ganz for f in firmen) and not _im_postfach(ganz, adressen)
    genau = ganz in domains or woerter in firmen or any(
        firma_aus_adresse(a) and ganz == "".join(_zusatz_woerter(a.rpartition("@")[2])) for a in adressen)
    if genau or art == "komma":
        return genau
    if any((set(woerter) <= set(f) and f[0] in woerter) or set(f) <= set(woerter) for f in firmen):
        return True
    teile = {t for a in adressen for t in _zusatz_woerter(firma_aus_adresse(a))}
    return any((len(w) >= 4 and w in teile) or (len(w) >= 6 and any(d.startswith(w) or d.endswith(w) for d in domains)) for w in woerter)


def _zusatz_ohne_zeichen(name: str, firmen: list[list[str]], adressen) -> str:
    """„Tom Muster Lindenhof e.V.“: ohne Trennzeichen nur, wenn hinten genau die bekannte Firma steht (oder mit Rechtsform ihr Anfang oder
    die Domain) und das Postfach der Person den Nachnamen davor nennt, nicht das letzte Wort der Firma: Sonst könnte die Firma wie sie heißen."""
    worte = name.split()
    for i in range(2, len(worte)):
        vorn, hinten = " ".join(worte[:i]), " ".join(worte[i:])
        z = _zusatz_woerter(hinten)
        nachname = (_zusatz_woerter(worte[i - 1]) or [""])[-1]
        if (not z or not _voller_name(vorn) or _im_postfach(z[-1], adressen) or not _zusatz_woerter(worte[i])
                or len(nachname) < 3 or not _im_postfach(nachname, adressen)):
            continue
        if _rechtsform_da(hinten):
            passt = any(f[:len(z)] == z for f in firmen) or "".join(z) in {"".join(_zusatz_woerter(firma_aus_adresse(a))) for a in adressen}
        else:
            passt = len(z) >= 2 and z in firmen
        if passt:
            return vorn
    return name


def ohne_firmenzusatz(name: str, firmen=(), adressen=()) -> str:
    """Der Name einer Person ohne angehängten Firmennamen (#747), im Zweifel unverändert. `firmen`: Namen der Firmen, bei denen sie
    Ansprechpartner ist; `adressen`: ihre Mailadressen. Hinter einer Sammeladresse (info@) steht keine einzelne Person."""
    if not isinstance(name, str) or (adressen and all(sammeladresse("mail", a) for a in adressen)):
        return name
    bekannt = [w for f in firmen if (w := _zusatz_woerter(f))]
    text = " ".join(name.split())
    for art, muster in _ZUSATZ_TRENNER:
        if treffer := muster.fullmatch(text):
            vorn = treffer[1].strip(" '\"„“”‚‘’,;")
            selbst_firma = _zusatz_woerter(vorn) in bekannt and not any(_im_postfach(w, adressen) for w in _zusatz_woerter(vorn))
            if _voller_name(vorn) and not selbst_firma and _zusatz_ist_firma(art, treffer[2], bekannt, adressen):
                return vorn
            if art == "strich":
                return name
    return _zusatz_ohne_zeichen(name, bekannt, adressen)


def name_ordnung(name) -> tuple:
    """Sortierschlüssel für Listen von A bis Z (#652): nach dem Namen, wie er dasteht, deutsche Ordnung: ohne Akzente und
    Umlautpunkte (Ä wie A), ß wie ss, Groß und Klein gleich; Titel zählen mit („Dr. Helene Voss“ unter D)."""
    zerlegt = unicodedata.normalize("NFKD", str(name or "").casefold().replace("ß", "ss").replace("ı", "i"))
    text = "".join(z for z in zerlegt if not unicodedata.combining(z)).lstrip(" \t.,;:-_\"'«»„“()[]")
    return (text == "", text, str(name or ""))


def namenstreffer(a: str, b: str) -> str:
    """Passen zwei Namensschlüssel zueinander? „genau“: gleich. „aehnlich“: die Wörter des einen stecken alle im anderen
    (Zusatz, zweiter Vorname), „ue“ gilt wie „ü“, beide mit mindestens zwei Wörtern. Sonst leer."""
    if not a or not b:
        return ""
    if a == b:
        return "genau"
    x, y = namenswoerter(a), namenswoerter(b)
    return "aehnlich" if min(len(x), len(y)) >= 2 and (x <= y or y <= x) else ""


_ANREDE_TITEL = {"herr", "frau", "mr", "mrs", "ms"}


def vorname(name) -> str | None:
    """Der Vorname, mit dem man eine Person anspricht, die man duzt (#534): das erste Wort ohne Titel („Dr. Ida Brandt“ →
    „Ida“), ein Bindestrich-Vorname ganz, bei „Nachname, Vorname“ das Wort nach dem Komma, ein einzelnes Wort („Papa“) so,
    wie es ist. None, wenn der Name keinen hergibt: leer, eine Adresse, eine Nummer, nur Anrede und Nachname („Herr Albrecht“)."""
    if not isinstance(name, str) or "@" in name:
        return None
    nachname, komma, rest = name.partition(",")
    woerter = [w.strip(",") for w in (rest if komma and rest.strip() else nachname).split()]
    if any(w.strip(".").casefold() in _ANREDE_TITEL for w in woerter):
        return None
    woerter = [w for w in woerter if w and not all(t.strip(".") in _TITEL for t in w.casefold().split("-"))]
    # Ein Vorname beginnt mit einem Buchstaben und ist kein Anfangsbuchstabe („A.“); „3M“ oder „+49 …“ geben keinen her.
    if not woerter or not woerter[0][0].isalpha() or len(woerter[0].rstrip(".")) < 2:
        return None
    return woerter[0]


def namenswoerter(schluessel: str) -> frozenset[str]:
    """Die Wörter eines Namensschlüssels, wie `namenstreffer` sie vergleicht („ue“ wie „ü“). Zwei Schlüssel, die zueinander
    passen, teilen immer mindestens eines davon."""
    return frozenset(re.sub(r"([aou])e", r"\1", w) for w in schluessel.split())


def adresse_grundform(wert: str) -> str:
    """Mailadresse ohne den Zusatz hinter „+“ (`ida+rechnung@…` wird `ida@…`). Zwei Adressen mit derselben Grundform
    gehören vermutlich derselben Person; sicher ist das nicht, darum nur ein Vorschlag."""
    lokal, _, domain = wert.partition("@")
    plus = lokal.find("+")
    return (lokal[:plus] if plus > 0 else lokal) + "@" + domain


_ADRESSZEICHEN = r"[A-Za-z0-9._%+-]"


def nennt_kennung(text: str, art: str, wert: str) -> bool:
    """Nennt der Text diese Mailadresse (ganz, nicht als Teil einer längeren) oder dieses LinkedIn-Profil als Adresse
    `linkedin.com/in/<profil>`? Groß- und Kleinschreibung egal. Der Text ist nur Daten (#361)."""
    if art == "mail":
        muster = r"(?<!" + _ADRESSZEICHEN + r")" + re.escape(wert) + r"(?![A-Za-z0-9_+-])(?!\.[A-Za-z0-9])"
    elif art == "linkedin":
        muster = r"linkedin\.com/in/" + re.escape(wert) + r"(?![A-Za-z0-9_%-])"
    else:
        return False
    return re.search(muster, text, re.IGNORECASE) is not None


# Wo in einer Mail das Zitat beginnt („Am … schrieb …:“, „On … wrote:“, „-----Ursprüngliche Nachricht-----“) und welche Zeilen
# ein zitierter Kopf sind („Von: …“, „From: …“); was danach oder darin steht, hat die Person nicht selbst geschrieben.
_ZITAT_ANFANG = re.compile(r"^\s*(?:-{2,}\s*(?:original|ursprüngliche|weitergeleitete|forwarded)|(?:am|on)\b.*\b(?:schrieb|wrote)\b)",
                           re.IGNORECASE)
_ZITIERTER_KOPF = re.compile(r"^\s*\*?(?:von|from|an|to|cc|bcc|gesendet|sent|datum|date|betreff|subject)\s*:", re.IGNORECASE)


def eigener_text(text: str) -> str:
    """Nur was die Person selbst geschrieben hat: ohne zitierte Zeilen („> …“), ohne zitierte Köpfe und ohne alles ab dem
    Beginn eines Zitats oder einer Weiterleitung (#361)."""
    zeilen = []
    for zeile in text.splitlines():
        if _ZITAT_ANFANG.match(zeile):
            break
        if not zeile.lstrip().startswith(">") and not _ZITIERTER_KOPF.match(zeile):
            zeilen.append(zeile)
    return "\n".join(zeilen)


# Antwort vorbereiten (#627): Der Verlauf unter einer Mail beginnt mit einem Zitatkopf („Am <Datum> schrieb …:“, „On <date>
# … wrote:“, mit Ziffer und Doppelpunkt am Ende, damit „Am Montag schrieb ich dir …“ im Text keiner ist), einer Trennlinie
# („-----Original Message-----“) oder einem Kopfblock wie in Outlook („Von: …“ und gleich darunter „Gesendet: …“).
_VERLAUF_ANFANG = re.compile(r"^\s*(?:-{2,}\s*(?:original|ursprüngliche|weitergeleitete|forwarded)|(?:am|on)\s.*\d.*\s(?:schrieb|wrote)\b.*:\s*$)",
                             re.IGNORECASE)
_VERLAUF_VON = re.compile(r"^\s*\*?(?:von|from)\s*:", re.IGNORECASE)
_VERLAUF_FOLGE = re.compile(r"^\s*\*?(?:gesendet|sent|datum|date|an|to)\s*:", re.IGNORECASE)


def ohne_verlauf(text: str) -> str:
    """Die Mail ohne den zitierten Verlauf: alles ab dem Beginn des Verlaufs fällt weg, ebenso einzelne Zeilen mit „>“."""
    zeilen = (text or "").splitlines()
    behalten = []
    for i, zeile in enumerate(zeilen):
        if _VERLAUF_ANFANG.match(zeile) or (_VERLAUF_VON.match(zeile) and any(_VERLAUF_FOLGE.match(z) for z in zeilen[i + 1:i + 3])):
            break
        if not zeile.lstrip().startswith(">"):
            behalten.append(zeile)
    return "\n".join(behalten).strip()


# Prüfpunkte eines Entwurfs (#627): Sätze über Technik statt über den Inhalt („Ausgabe war gekürzt“, „konnte ich nicht
# abrufen“, „Werkzeug“) sind keine Hilfe für den Betreiber; der Dienst übernimmt sie nicht.
_PANNE = re.compile(
    r"gekürzt|abgeschnitten|truncat|\bwerkzeug|\btools?\b|\bausgabe\b|\boutput\b|konnektor|connector"
    r"|\bkonnte\b[^.;:]*\bnicht\b[^.;:]*\b(?:abrufen|prüfen|lesen|laden|öffnen|sehen|einsehen|ermitteln|feststellen)\b"
    r"|\bnicht\s+(?:abrufbar|verfügbar|einsehbar|prüfbar)\b"
    r"|(?:could\s*n[o']t|cannot|can't|unable\s+to)\b[^.;:]*\b(?:retrieve|check|load|access|read|see|fetch|verify)\b", re.IGNORECASE)


def ist_panne(satz: str) -> bool:
    """Spricht der Satz von einer technischen Panne statt vom Inhalt der Antwort?"""
    return _PANNE.search(satz) is not None


def name_in_adresse(schluessel: str, adresse: str) -> bool:
    """Steckt ein Wort des Namensschlüssels (ab drei Buchstaben) im Teil der Mailadresse vor dem „@“? „ue“ gilt wie „ü“
    (wie bei `namenstreffer`). So gilt `k.oswald@…` als Adresse von Karin Oswald, `max@…` nicht als die einer Firma
    „Lindenhof Bau“ (#361)."""
    lokal = adresse.partition("@")[0].casefold()
    ohne_e = re.sub(r"([aou])e", r"\1", lokal)
    return any(len(w) >= 3 and (w in lokal or re.sub(r"([aou])e", r"\1", w) in ohne_e) for w in schluessel.split())


def signatur_nummern(text: str, landesvorwahl: str = "49") -> list[str]:
    """Telefonnummern aus den letzten Zeilen einer Nachricht (der Signatur), im internationalen Format.
    Zitierte Zeilen („> …“) zählen nicht. Der Text ist dabei nur Daten: Es wird nichts ausgeführt, nur gelesen."""
    zeilen = [z for z in text.splitlines() if z.strip() and not z.lstrip().startswith(">")][-SIGNATUR_ZEILEN:]
    nummern = []
    for zeile in zeilen:
        if len(zeile) > SIGNATUR_ZEILE:
            continue
        for fund in _NUMMER_IM_TEXT.finditer(zeile):
            try:
                nummer = telefonnummer_lesen(fund.group(), landesvorwahl)
            except Fehler:
                continue
            if nummer not in nummern:
                nummern.append(nummer)
    return nummern


def fehler_betreff(titel) -> bool:
    """Meldet der Betreff einen Fehler (ein Fehlerwort als ganzes Wort, etwa „fehlgeschlagen“, „down“)? Ohne Modell."""
    return isinstance(titel, str) and _FEHLERWORT.search(titel) is not None


def enthaelt_frage(text: str) -> bool:
    """Steht in der Nachricht selbst eine Frage? Zitierte Zeilen und Adressen (mit „?“ darin) zählen nicht."""
    for zeile in text.splitlines():
        if "?" in zeile and not zeile.lstrip().startswith(">"):
            if any("?" in wort and "://" not in wort for wort in zeile.split()):
                return True
    return False


# Kurzfassung in der Zeile des Eingangs (#175): feste Regeln, ohne Modell.
KURZFASSUNG_ZEICHEN = 140
_STUFE = re.compile(r"(?:(?:\d{4}-\d{2}-\d{2}[T ])?\d{2}:\d{2}(?::\d{2}(?:[.,]\d+)?)?(?:Z|[+-]\d{2}:?\d{2})?\s+)?"
                    r"\[(TRACE|DEBUG|INFO|NOTICE|WARN|WARNING|ERROR|ERR|CRITICAL|CRIT|FATAL|ALERT|EMERG)\]", re.IGNORECASE)
_FEHLERSTUFEN = {"ERROR", "ERR", "CRITICAL", "CRIT", "FATAL", "ALERT", "EMERG"}
_ANREDE = re.compile(r"^(hallo|hi|hey|moin|servus|liebe[rs]?|sehr\s+geehrte[rs]?|guten\s+(morgen|tag|abend)|dear|hello)\b[^.!?\n]{0,60}?[,!:]?\s*$",
                     re.IGNORECASE)
_ANREDE_VORN = re.compile(r"^(hallo|hi|hey|moin|servus|liebe[rs]?|sehr\s+geehrte[rs]?|guten\s+(morgen|tag|abend)|dear|hello)\b[^!?,\n]{0,60},\s*",
                          re.IGNORECASE)
_ZITAT_KOPF = re.compile(r"^\s*(am\s.{0,200}\sschrieb.{0,200}:|on\s.{0,200}\swrote:|-{2,}\s*(original|ursprüngliche).*)\s*$", re.IGNORECASE)
_SATZENDE = re.compile(r"[.!?…](?=\s|$)")
_ABKUERZUNGEN = {"dr", "prof", "nr", "bzw", "ca", "ggf", "vgl", "hr", "fr", "st", "usw", "inkl", "evtl", "mr", "mrs", "ms"}


def _gekuerzt(text: str, laenge: int = KURZFASSUNG_ZEICHEN) -> str:
    kurz = " ".join(text.split())
    return kurz if len(kurz) <= laenge else kurz[:laenge - 1].rstrip() + "…"


def _protokoll(text: str) -> list[tuple[str, str]] | None:
    """Die Einträge eines Protokolls als (Stufe, Rest) oder nichts, wenn der Text keins ist: mindestens zwei Einträge,
    mehr als die Hälfte mit Stufe (davor höchstens ein Zeitstempel). Stehen mehrere Stufen in einer Zeile, zählt jede."""
    eintraege = []
    for zeile in text.splitlines():
        if not zeile.strip():
            continue
        stellen = [m.start() for m in _STUFE.finditer(zeile)]
        teile = [zeile[a:b] for a, b in zip([0] + stellen, stellen + [len(zeile)]) if zeile[a:b].strip()]
        for teil in teile:
            treffer = _STUFE.match(teil.strip())
            eintraege.append((treffer.group(1).upper(), teil.strip()[treffer.end():].strip()) if treffer else ("", teil.strip()))
    if len(eintraege) < 2 or sum(1 for stufe, _ in eintraege if stufe) * 2 <= len(eintraege):
        return None
    return eintraege


def _erster_satz(text: str) -> str:
    """Erster Satz einer Mail ohne Anrede, ohne Zitat (Zeilen mit „>“ und alles ab „Am … schrieb …:“)."""
    zeilen = []
    for zeile in text.splitlines():
        if _ZITAT_KOPF.match(zeile):
            break
        if zeile.lstrip().startswith(">"):
            continue
        zeilen.append(zeile.strip())
    zeilen = [z for z in zeilen if z]
    if zeilen:  # Anrede: eine eigene Zeile oder vorn in der ersten Zeile bis zum Komma
        zeilen[0] = "" if _ANREDE.match(zeilen[0]) else _ANREDE_VORN.sub("", zeilen[0], count=1).strip()
        zeilen = [z for z in zeilen if z]
    # Der Satz endet am Satzzeichen (nicht nach einer Abkürzung wie „Dr.“), spätestens am Ende seiner ersten Zeile.
    erste = " ".join(zeilen[0].split()) if zeilen else ""
    for ende in _SATZENDE.finditer(erste):
        wort = re.search(r"(\w+)\.$", erste[:ende.end()])
        if not (wort and wort.group(1).casefold() in _ABKUERZUNGEN):
            return erste[:ende.end()]
    return erste


def _im_betreff(satz: str, betreff: str) -> bool:
    """Sagt der Satz nichts, was nicht schon im Betreff steht (Satzzeichen und Groß-/Kleinschreibung egal)?"""
    return re.sub(r"[\W_]+", "", satz).casefold() in re.sub(r"[\W_]+", "", betreff).casefold()


def kurzfassung(titel, text, kanal: str, richtung: str, art: str) -> dict:
    """Kurzfassung einer Zeile im Eingang nach festen Regeln (#175): {art, text, zeilen, fehler, marke}.

    `protokoll`: Zeilen, Zahl der Fehlerzeilen und als `text` die erste Fehlerzeile (sonst leer); `mail`: „Betreff ·
    erster Satz“ (ohne Anrede und Zitat; gleicht der Satz dem Betreff, steht der Betreff allein); sonst `chat`: der Text
    wörtlich, höchstens 140 Zeichen. `marke`: `fehler` (Fehler im Protokoll oder Meldung mit Fehlerwort im Betreff),
    sonst `frage` (eingehende Frage in direkter Unterhaltung oder Gruppe), sonst leer.

    Gemerkt (dieselben Angaben, dieselbe Antwort): Die Bereiche brauchen sie für jede sichtbare Zeile, je rund 0,4 ms (#447); sehr
    lange Texte nicht, damit das Gemerkte klein bleibt."""
    rechnen = _kurzfassung.__wrapped__ if isinstance(text, str) and len(text) > KURZFASSUNG_MERKEN_ZEICHEN else _kurzfassung
    return dict(rechnen(titel, text, kanal, richtung, art))


KURZFASSUNG_MERKEN_ZEICHEN = 20_000  # längere Texte merkt `kurzfassung` nicht (höchstens 2048 Einträge, also wenige MB)


@functools.lru_cache(maxsize=2048)
def _kurzfassung(titel, text, kanal: str, richtung: str, art: str) -> dict:
    titel = " ".join(titel.split()) if isinstance(titel, str) else ""
    text = text if isinstance(text, str) else ""
    eintraege = _protokoll(text)
    if eintraege is not None:
        fehler = [rest for stufe, rest in eintraege if stufe in _FEHLERSTUFEN]
        ergebnis = {"art": "protokoll", "text": _gekuerzt(next((f for f in fehler if f), "")), "zeilen": len(eintraege),
                    "fehler": len(fehler)}
    elif kanal == "mail":
        satz = _erster_satz(text)
        teile = [titel] if titel and (not satz or _im_betreff(satz, titel)) else [t for t in (titel, satz) if t]
        ergebnis = {"art": "mail", "text": _gekuerzt(" · ".join(teile)), "zeilen": 0, "fehler": 0}
    else:
        ergebnis = {"art": "chat", "text": _gekuerzt(text), "zeilen": 0, "fehler": 0}
    if ergebnis["fehler"] or (art in ("automatisch", "an_mich") and fehler_betreff(titel)):
        marke = "fehler"
    elif richtung == "eingehend" and art in ("direkt", "gruppe") and enthaelt_frage(text):
        marke = "frage"
    else:
        marke = ""
    return ergebnis | {"marke": marke}


def auszug(text, betreff) -> str:
    """Auszug einer einzelnen Nachricht nach festen Regeln (#293): der erste Satz ohne Anrede und Zitat, sonst der Betreff."""
    text = text if isinstance(text, str) else ""
    titel = " ".join(betreff.split()) if isinstance(betreff, str) else ""
    return _gekuerzt(_erster_satz(text) or titel)


def _zeit(wert: str) -> datetime:
    return datetime.strptime(wert, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)


def offen_seit(jetzt: str, tage: int) -> str:
    """Ältester Zeitpunkt, ab dem eine letzte Nachricht noch als offen gilt."""
    return zeitpunkt_lesen(_zeit(jetzt) - timedelta(days=tage))


def offen(richtung: str, zeit: str, text: str, markiert: bool, jetzt: str, frist_stunden: int, tage: int, warte_stunden: int = 48) -> str:
    """Was an einer direkten Unterhaltung offen ist, gemessen an ihrer letzten Nachricht (Zeiten in UTC, wie gespeichert).

    `wartet_auf_mich`: Die letzte Nachricht ist eingehend und älter als die Frist.
    `ich_warte`: Die letzte Nachricht ist ausgehend, enthält eine Frage oder ist als wartend markiert, und ist älter als
    `warte_stunden` (Vorgabe 48; gilt auch für selbst Markiertes).
    Leer: nichts offen, auch wenn die letzte Nachricht älter ist als `tage` (dann ist es Geschichte)."""
    if zeit < offen_seit(jetzt, tage):
        return ""
    if richtung == "eingehend":
        return "wartet_auf_mich" if _zeit(zeit) <= _zeit(jetzt) - timedelta(hours=frist_stunden) else ""
    if _zeit(zeit) > _zeit(jetzt) - timedelta(hours=warte_stunden):
        return ""
    return "ich_warte" if markiert or enthaelt_frage(text) else ""


def notiz_lesen(wert, bisher: int = 0, code: str = "notiz") -> str:
    """Die freie Notiz zu einer Person. Ist die bisherige schon länger als erlaubt (nach einer Zusammenführung), darf
    die neue so lang bleiben, aber nicht länger werden."""
    return text_lesen(wert, max(NOTIZ_HOECHSTENS, bisher), code)


def merkmale_lesen(wert, bekannte=(), bisher: int = 0) -> list[str]:
    """Merkmale einer Person: freie kurze Wörter, jedes einmal. Gibt es ein Merkmal schon in anderer Groß- und
    Kleinschreibung (`bekannte`), gilt die vorhandene Schreibweise, damit „Familie“ und „familie“ nicht auseinanderlaufen."""
    if not isinstance(wert, list):
        raise Fehler("merkmal")
    vorhanden = {b.casefold(): b for b in bekannte}
    ergebnis: dict[str, str] = {}
    for eintrag in wert:
        merkmal = " ".join(text_lesen(eintrag, 10 * MERKMAL_LAENGE, "merkmal", pflicht=True).split())
        if len(merkmal) > MERKMAL_LAENGE:
            raise Fehler("merkmal")
        ergebnis.setdefault(merkmal.casefold(), vorhanden.get(merkmal.casefold(), merkmal))
    if len(ergebnis) > max(MERKMALE_HOECHSTENS, bisher):  # nach einer Zusammenführung können es mehr sein; mehr werden dürfen sie nicht
        raise Fehler("merkmale_viele", hoechstens=MERKMALE_HOECHSTENS)
    return sorted(ergebnis.values(), key=str.casefold)


def zusammenfuehren(ziel: dict, quelle: dict) -> dict:
    """Was die bleibende Person nach einer Zusammenführung trägt. Beide als {notiz, merkmale, nicht_fuer_claude}.

    Notizen werden aneinandergehängt, Merkmale vereinigt; „Nicht für Claude“ gilt, sobald es an einer der beiden stand
    (die vorsichtigere Seite gewinnt)."""
    notizen = [n for n in (ziel["notiz"], quelle["notiz"]) if n]
    vorhanden = {m.casefold() for m in ziel["merkmale"]}
    return {"notiz": "\n\n".join(notizen),
            "merkmale": list(ziel["merkmale"]) + [m for m in quelle["merkmale"] if m.casefold() not in vorhanden],
            "nicht_fuer_claude": bool(ziel["nicht_fuer_claude"] or quelle["nicht_fuer_claude"])}


def trennen(aktuell: dict, vorher: dict, nachher: dict, kennzeichen_fest: bool) -> dict:
    """Was die bleibende Person nach dem Zurücknehmen einer Zusammenführung trägt.

    `vorher` und `nachher` sind ihr Zustand unmittelbar vor und nach der Zusammenführung, `aktuell` der von jetzt.
    Was die Zusammenführung hinzugetan hat, geht wieder weg; was der Betreiber seither geändert hat, bleibt:
    eine seither bearbeitete Notiz, und „Nicht für Claude“, wenn er es seither ausdrücklich gesetzt hat."""
    dazu = {m.casefold() for m in nachher["merkmale"]} - {m.casefold() for m in vorher["merkmale"]}
    kennzeichen = bool(aktuell["nicht_fuer_claude"])
    if not kennzeichen_fest and kennzeichen == bool(nachher["nicht_fuer_claude"]):
        kennzeichen = bool(vorher["nicht_fuer_claude"])
    return {"notiz": vorher["notiz"] if aktuell["notiz"] == nachher["notiz"] else aktuell["notiz"],
            "merkmale": [m for m in aktuell["merkmale"] if m.casefold() not in dazu],
            "nicht_fuer_claude": kennzeichen}


# ---- Einstufung von Mails (docs/datenmodell.md) -----------------------------------------------------------------------

_LISTEN_KOEPFE = ("list-unsubscribe", "list-id", "list-post")
_OHNE_ANTWORT_MUSTER = ("noreply", "donotreply", "nichtantworten", "keineantwort", "noanswer")
_POSTDIENST = ("mailer-daemon", "postmaster")
# Absender, deren ganzer Name vor dem „@“ (ohne Trennzeichen) einen Dienst nennt, nicht einen Menschen (#174).
_DIENSTE = ("alert", "alerts", "alarm", "alarms", "notification", "notifications", "notify", "monitor", "monitoring",
            "mailer")


def _ist_meine(adresse: str, meine: set[str]) -> bool:
    """Ist das eine eigene Adresse oder eine Zusatzadresse davon (`name+etwas@…`, #368)? Beides klein geschrieben."""
    return adresse in meine or adresse_grundform(adresse) in meine


def nur_an_mich(empfaenger, eigene) -> bool:
    """Geht die Mail nur an eigene Adressen (mindestens eine), auch mit Zusatz? Groß- und Kleinschreibung zählt nicht."""
    meine = {a.casefold() for a in eigene if isinstance(a, str)}
    adressen = [a.casefold() for a in empfaenger if isinstance(a, str)]
    return bool(adressen) and all(_ist_meine(a, meine) for a in adressen)


_ADRESSARTIG = re.compile(r"[^\s<>(),;:\"']+@[^\s<>(),;:\"']+")


def ohne_fremde_adresse(empfaengerzeilen, eigene) -> bool:
    """Steht in den rohen Kopfzeilen An, Kopie und Blindkopie einer eigenen Mail, aus der sich kein Empfänger lesen lässt, sicher
    niemand anderes (#736)? `empfaengerzeilen`: je Kopfzeile ein Text. Nein bei verborgenen Empfängern („undisclosed“, Gruppe
    `Name: … ;`) und bei allem, was wie eine fremde Adresse aussieht."""
    meine = {a.casefold() for a in eigene if isinstance(a, str)}
    for zeile in empfaengerzeilen:
        text = zeile.strip().casefold()
        if "undisclosed" in text or (":" in text and ";" in text) or any(not _ist_meine(a, meine) for a in _ADRESSARTIG.findall(text)):
            return False
    return True


# Betreff-Vorsatz einer automatischen Antwort für Server, die keine Kopfzeile setzen (#301). Nur am Anfang des Betreffs und mit
# Doppelpunkt, nie nach „Re:“/„AW:“: „Re: Abwesend: Planung“ schreibt ein Mensch.
_AUTOMATISCHER_BETREFF = re.compile(
    r"^\s*(automatische\s+antwort|automatic\s+reply|auto[\s-]?reply|out[\s-]of[\s-]office(\s+auto[\s-]?reply)?|abwesenheitsnotiz"
    r"|abwesenheitsnachricht|abwesend)\s*:", re.IGNORECASE)


def automatischer_betreff(betreff) -> bool:
    """Beginnt der Betreff mit dem Vorsatz einer automatischen Antwort („Automatische Antwort:“, „Out of Office:“ …)?"""
    return isinstance(betreff, str) and bool(_AUTOMATISCHER_BETREFF.match(betreff))


def listen_kennzeichen(kopf: dict) -> bool:
    """Trägt die Mail Kennzeichen einer Liste oder eines Massenversands (List-Id, List-Unsubscribe, List-Post, Precedence: bulk)?
    `kopf`: Kopfzeilen mit klein geschriebenem Namen."""
    def wert(name: str) -> str:
        eintrag = kopf.get(name)
        return eintrag.strip().lower() if isinstance(eintrag, str) else ""
    return any(wert(name) for name in _LISTEN_KOEPFE) or wert("precedence") in ("bulk", "list", "junk")


def mail_einstufen(kopf: dict, absender: str = "", empfaenger_sichtbar: bool = True, empfaenger=(), eigene=(), betreff: str = "") -> str:
    """Art einer Mail nach festen Regeln: `automatisch`, `rundschreiben`, `an_mich` oder `direkt` (persönlich).

    `kopf`: Kopfzeilen mit klein geschriebenem Namen; `absender`: Adresse des Absenders; `empfaenger_sichtbar`: Nennt
    die Mail überhaupt Empfänger (An oder Kopie)? `empfaenger`: die lesbaren Empfängeradressen; `eigene`: die eigenen
    Adressen. Die Reihenfolge entscheidet bei Mails mit mehreren Kennzeichen:
    Was sich selbst als automatisch ausweist, ist automatisch; sonst machen Listen-Kennzeichen ein Rundschreiben (auch
    wenn der Absender `noreply` heißt); ein Absender ohne Antwortmöglichkeit oder ein Dienst-Absender (`alerts@`,
    `monitoring@` …) allein ist automatisch; eine Mail von einer eigenen Adresse nur an eigene Adressen ist `an_mich`
    (Notiz an sich selbst, Bericht eines eigenen Skripts); eine Mail an verborgene Empfänger ist ein Rundschreiben.
    Ohne Kopfzeile dieser Art zählt der Betreff-Vorsatz einer automatischen Antwort (`betreff`). Der Text der Mail spielt
    keine Rolle.
    """
    def wert(name: str) -> str:
        eintrag = kopf.get(name)
        return eintrag.strip().lower() if isinstance(eintrag, str) else ""

    lokal = absender.rsplit("@", 1)[0].lower() if isinstance(absender, str) else ""
    if (wert("auto-submitted") not in ("", "no") or wert("precedence") == "auto_reply" or wert("return-path") == "<>"
            or wert("content-type").startswith("multipart/report") or wert("x-autoreply") or wert("x-autorespond")
            or lokal in _POSTDIENST or automatischer_betreff(betreff)):
        return "automatisch"
    if listen_kennzeichen(kopf):
        return "rundschreiben"
    if any(muster in re.sub(r"[-_.+]", "", lokal) for muster in _OHNE_ANTWORT_MUSTER):
        return "automatisch"
    if re.sub(r"[-_.]", "", lokal) in _DIENSTE:
        return "automatisch"
    if isinstance(absender, str) and nur_an_mich([absender], eigene) and nur_an_mich(empfaenger, eigene):
        return "an_mich"
    if not empfaenger_sichtbar:
        return "rundschreiben"
    return "direkt"


# Automatisches, das der Eingang ablehnt (#704). Einmalcodes: ein eindeutiges Codewort („Bestätigungscode“, „TAN“) mit 4 bis 8
# Ziffern kurz dahinter, ein schlichtes („Code“, „PIN“) nur mit Anrede direkt davor und 5 bis 8 Ziffern, oder „482913 ist dein
# Code“ (5 bis 8 Ziffern). Jahreszahlen sind nie ein Code. Menschen schicken sich Türcodes und PINs mit vier Ziffern und schreiben
# „dein Code in Zeile 1234“; darum zählt im Chat nur ein eindeutiges Codewort mit 5 bis 8 Ziffern direkt dahinter und einem Zeichen
# einer Codenachricht („lautet“, „nicht weitergeben“, „gültig“) oder „482913 ist dein Bestätigungscode“, nie in Ich-Form.
_CODEWORT_STARK = (r"(?:\b(?:TAN|OTP|mTAN|smsTAN)\b|(?i:(?:bestätigungs|verifizierungs|verifikations|sicherheits|anmelde|einmal|login"
                   r"|authentifizierungs)-?(?:code|kennwort|passwort)|\b(?:verification|security|confirmation|login|sign[- ]?in"
                   r"|authentication|one[- ]time)\s+(?:pass)?code|\bone[- ]time\s+password))")
_CODE_ANREDE = r"(?:(?i:\b(?:dein|deine|your)\s+)|\bIhre?\s+)(?:\w+[\s-]+)?"  # höchstens ein Wort zwischen Anrede und Codewort
_CODEWORT_SCHLICHT = _CODE_ANREDE + r"(?i:(?:pass)?code|PIN)\b"
_KEIN_JAHR = r"(?!(?:19|20)\d\d(?!\d))"


def _code_dahinter(von: int) -> str:
    return r"[^\d\n]{0,25}?(?<![\d,.])" + _KEIN_JAHR + r"\d{" + str(von) + r",8}(?![\d,.]\d)"


def _code_davor(codewort: str) -> str:
    return r"(?<![\w-])(?:[A-Z]{1,3}-)?\d{5,8}\s+(?:ist|is)\s+" + _CODE_ANREDE + codewort


_EINMALCODE_MAIL = re.compile(
    "|".join([_CODEWORT_STARK + _code_dahinter(4), _CODEWORT_SCHLICHT + _code_dahinter(5),
              _code_davor(r"(?i:[\w-]*(?:code|tan|pin|passwort|password))\b")]))
# Im Chat steht die Zahl direkt hinter dem Codewort („Bestätigungscode lautet 482913“, „TAN: 482913“), und wer von sich selbst
# schreibt („Meiner lautet …“, „Mein Login-Code …“), ist ein Mensch.
_EINMALCODE_CHAT = re.compile(_CODEWORT_STARK + r"(?:\s+(?:lautet|ist|is))?\s*:?\s*(?<![\d,.])" + _KEIN_JAHR + r"\d{5,8}(?![\d,.]\d)")
_ICH_FORM = re.compile(r"(?i:\b(?:ich|mein|meine|meiner|meinen|mir|my|mine)\b)|\bI\b")
_EINMALCODE_CHAT_DAVOR = re.compile(_code_davor(_CODEWORT_STARK))
_CODE_ZEICHEN = re.compile(r"(?i:\b(?:lautet|nicht\s+weitergeben|niemandem|do\s+not\s+share|don'?t\s+share|never\s+share"
                           r"|gültig|valid|expires?)\b)")
# Sicherheitsmeldungen eines Kontos (nur Mail von einem Dienst): ein Ereignis am Konto und ein Wort für das Konto im selben Anfang.
_SICHERHEIT = re.compile(
    r"\bneue[snr]?\s+(?:vertraute[snr]?\s+|vertrauenswürdige[snr]?\s+)?Gerät|\b(?:vertraute|vertrauenswürdige)[snr]?\s+Gerät"
    r"|\bneue\s+Anmeldung|Anmeldeversuch|\b(?:Passwort|Kennwort)\s+(?:\w+\s+){0,3}(?:geändert|zurückgesetzt|zurücksetzen)|Zwei-?Faktor"
    r"|\b2FA\b|\b(?:ungewöhnliche|verdächtige)\s+(?:Aktivität|Anmeldung)|Sicherheitswarnung|\bnew\s+(?:sign[- ]?in|login|device)"
    r"|trusted\s+device|security\s+alert|\bpassword\s+(?:reset|changed|change)|reset\s+your\s+password|two[- ]factor"
    r"|\b(?:unusual|suspicious)\s+(?:activity|sign[- ]?in)", re.IGNORECASE)
# „Anmeldung“ nicht („Neue Anmeldung für das Sommerfest“), „Vereinskonto“ und „Kontoauszug“ auch nicht.
_KONTO_WORT = re.compile(r"\b(?:Benutzer|Kunden|Nutzer)?Kontos?\b|\bAccounts?\b|\bApple[- ]?ID\b", re.IGNORECASE)
# Teile vor dem @ (getrennt an . _ + -), die nach einem Kontodienst klingen; ganze Teile, damit „krauth“ oder „kontopoulos“ nicht zählen.
_DIENST_TEILE = frozenset({"security", "sicherheit", "account", "accounts", "konto", "kontoschutz", "verify", "verification", "login",
                           "signin", "auth", "alert", "alerts", "notification", "notifications", "mfa", "2fa", "otp"})
# SMS-Absender ohne Nummer: ein Name (höchstens elf Zeichen, wie Mobilfunknetze sie zulassen) oder eine Kurzwahl.
_SMS_NAME = re.compile(r"(?=.*[A-Za-z])[A-Za-z0-9][A-Za-z0-9 .&-]{0,10}|\d{3,6}")
_IMESSAGE_CHAT = re.compile(r"chat\d+", re.IGNORECASE)


def automatisch_erkannt(kanal: str, art: str, wert: str, betreff: str | None, text: str | None) -> str:
    """Ist das eine automatische Nachricht, die der Eingang ablehnt (#704)? Feste Regeln ohne Modell; leer, wenn nicht.

    `sms_ohne_nummer`: SMS von einem Namen oder einer Kurzwahl (nur ein Dienst schreibt so). `einmalcode`: Bestätigungscode,
    TAN und Ähnliches; bei Mail nur von einem Dienst (`dienst_absender`), im Betreff und am Anfang des Textes; im Chat nur von
    einer Nummer und strenger (siehe oben). `sicherheit`: Meldung eines Dienstes über ein Konto (neues Gerät, neue Anmeldung,
    Passwort geändert), nur bei Mail. Menschen schreiben auch über Codes, Geräte und Konten; darum zählt bei Mail der Absender.
    `art`, `wert`: die Kennung des Absenders, wie `kennung_lesen` sie schreibt."""
    betreff, text = betreff or "", text or ""
    if kanal == "imessage" and art == "imessage" and _SMS_NAME.fullmatch(wert or "") and not _IMESSAGE_CHAT.fullmatch(wert):
        return "sms_ohne_nummer"
    if kanal == "mail":
        if not dienst_absender(art, wert):
            return ""
        if _EINMALCODE_MAIL.search(betreff + "\n" + text[:160]):
            return "einmalcode"
        anfang = betreff + "\n" + text[:300]
        return "sicherheit" if _SICHERHEIT.search(anfang) and _KONTO_WORT.search(anfang) else ""
    if kanal in ("imessage", "whatsapp", "signal") and art == "telefon" and not _ICH_FORM.search(text) and (
            (_EINMALCODE_CHAT.search(text) and _CODE_ZEICHEN.search(text)) or _EINMALCODE_CHAT_DAVOR.search(text)):
        return "einmalcode"
    return ""


def dienst_absender(art: str, wert: str) -> bool:
    """Steht hinter dieser Mailadresse ein Kontodienst? Adressen ohne Antwortmöglichkeit (`automatischer_absender`) und Adressen,
    bei denen ein Teil vor dem @ nach einem Kontodienst klingt (security@, konto@, verify@, login.alerts@ …). Sammeladressen wie
    info@, team@ oder hilfe@ nicht und Freemail-Adressen nie: Dahinter schreiben oft Menschen."""
    if art != "mail" or not wert or wert.rsplit("@", 1)[-1].lower() in FREEMAIL:
        return False
    lokal = wert.split("@")[0].casefold()
    return automatischer_absender(art, wert) or any(teil in _DIENST_TEILE for teil in re.split(r"[._+-]", lokal))


# Buchungsseiten bekannter Dienste (#451): Google-Terminbuchung, Calendly, Cal.com, Zcal, SavvyCal, TidyCal, HubSpot,
# Microsoft Bookings, YouCanBook.me, Doodle. Nur die Adresse zählt, nicht ein Wort wie „Termin“.
_BUCHUNGSLINK = re.compile(
    r"(?<![\w.-])(?:calendar\.app\.google/|calendar\.google\.com/calendar/(?:u/\d+/)?appointments/|calendly\.com/|cal\.com/"
    r"|zcal\.co/|savvycal\.com/|tidycal\.com/|meetings(?:-eu1)?\.hubspot\.com/|outlook\.office(?:365)?\.com/(?:bookwithme|book)/"
    r"|[\w-]+\.youcanbook\.me|doodle\.com/(?:bp|mm)/)", re.I)
# Titel eines über eine Buchungsseite gebuchten Termins: Name der Seite, dahinter in Klammern der Name der buchenden Person.
_BUCHUNGSTITEL = re.compile(r"\(([^()]+)\)\s*$")


def buchungslink(text: str) -> bool:
    """Ob ein Text die Adresse einer Buchungsseite enthält."""
    return bool(_BUCHUNGSLINK.search(text or ""))


def gebucht_von(titel: str, namen) -> bool:
    """Ob der Titel eines Termins wie eine Buchung aussieht und in der Klammer am Ende einen der Namen trägt."""
    treffer = _BUCHUNGSTITEL.search(titel or "")
    klammer = treffer.group(1).casefold() if treffer else ""
    return any(len(n.strip()) >= 3 and re.search(r"(?<!\w)" + re.escape(n.strip().casefold()) + r"(?!\w)", klammer) for n in namen if n)


# Ein Feld für Frage und Hinweis an Claude (#681): eine Frage endet auf „?“ oder beginnt mit einem Fragewort, eine Bitte ist keine Frage.
_FRAGEWORT = re.compile(r"^(was|wer|wie|wann|wo|warum|weshalb|wieso|welche\w*|woher|wohin|wozu|womit|wofür|worum|gibt es"
                        r"|what|who|how|when|where|why|which)\b", re.IGNORECASE)
_BITTE = re.compile(r"\b(bitte|please)\b|^(kannst|könntest|würdest|magst|kann|could|can|would|will) (du|sie|you)\b", re.IGNORECASE)


def ist_frage(text: str) -> bool:
    """Ob der Betreiber im Feld an Claude eine Frage stellt (Antwort mit Belegen, #425) und keinen Hinweis gibt."""
    t = (text or "").strip()
    return bool(t) and not _BITTE.search(t) and (t.endswith("?") or bool(_FRAGEWORT.match(t)))
