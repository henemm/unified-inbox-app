"""Eine Mail lesen: aus den rohen Bytes wird eine Rohnachricht nach dem Vertrag des Speichers.

Hier gibt es weder Netz noch Datenbank. Alles, was in einer Mail steht, ist Daten fremder Herkunft: Es wird gelesen,
gekürzt und abgelegt, nie ausgeführt und nie als Anweisung verstanden. Eine kaputte Mail darf nichts zum Scheitern
bringen; im äußersten Fall entsteht eine Nachricht ohne Inhalt (`notbehelf`).
"""
from __future__ import annotations

import email
import email.header
import email.policy
import email.utils
import hashlib
import re
import urllib.parse
from datetime import datetime, timedelta, timezone
from html.parser import HTMLParser

from . import regeln
from .regeln import Fehler

KENNUNG_HOECHSTENS = 900  # längere Nachrichten-Kennungen werden durch einen Prüfwert ersetzt
ADRESSE_HOECHSTENS = 2000  # so lang darf die Adresse zum Öffnen in der Mail-App werden (wie im Speicher)
EMPFAENGER_HOECHSTENS = 500  # so viele Empfänger einer Mail werden gespeichert
ANHAENGE_HOECHSTENS = 200
KOPF_HOECHSTENS = 20_000  # so viele Zeichen einer Kopfzeile mit Adressen oder Kennungen werden gelesen
_KENNUNG = re.compile(r"<[^<>\s]+>")
_VORSATZ = re.compile(r"^\s*((re|aw|antw|fwd?|wg|wtr)\s*(\[\d+\])?\s*:\s*)+", re.IGNORECASE)
_FRUEHESTENS = datetime(1990, 1, 1, tzinfo=timezone.utc)
# Kopfzeilen, die für die Einstufung zählen (regeln.mail_einstufen).
_EINSTUFUNG = ("auto-submitted", "precedence", "x-autoreply", "x-autorespond", "list-unsubscribe",
               "list-id", "list-post")


# ---- HTML zu lesbarem Text -------------------------------------------------------------------------------------------

_BLOCK = {"p", "div", "tr", "table", "ul", "ol", "h1", "h2", "h3", "h4", "h5", "h6", "blockquote", "section", "article",
          "header", "footer", "pre", "hr", "address", "dl", "dt", "dd", "figure", "figcaption", "form", "center"}
_OHNE_INHALT = {"script", "style", "head", "title", "template", "noscript", "svg", "object", "iframe", "select", "textarea"}
# Diese Tags dürfen ohne Ende stehen; ein verborgenes endet darum auch am nächsten gleichen Tag.
_OHNE_ENDE = {"p", "td", "th", "tr", "li"}
_LEER = {"br", "hr", "img", "input", "meta", "link", "area", "base", "col", "embed", "source", "track", "wbr"}
_UNSICHTBAR = re.compile(r"display\s*:\s*none|visibility\s*:\s*hidden|mso-hide\s*:\s*all|font-size\s*:\s*0(px|pt)?\s*(;|$)",
                         re.IGNORECASE)


_ABSATZ = {"p", "h1", "h2", "h3", "h4", "h5", "h6", "blockquote", "hr"}


class _HtmlLeser(HTMLParser):
    """Sammelt den sichtbaren Text. Absätze, Zeilen von Tabellen und Listen werden zu Zeilen; Skripte, Stilangaben
    und unsichtbare Teile (etwa der Vorschautext von Rundschreiben) fallen weg."""

    def __init__(self, alles_sichtbar: bool = False):
        super().__init__(convert_charrefs=True)
        self.alles_sichtbar = alles_sichtbar  # die Regel für Unsichtbares nicht anwenden
        self.teile: list[str] = []
        self.verborgen: list[str] = []  # offene Tags, deren Inhalt nicht zählt
        self.umbruch = 0  # vor dem nächsten Text: 1 = neue Zeile, 2 = neuer Absatz
        self.vorsatz = ""  # Zeichen vor dem nächsten Text (Punkt einer Liste)

    def _bruch(self, tag: str) -> None:
        self.umbruch = max(self.umbruch, 2 if tag in _ABSATZ else 1)

    def handle_starttag(self, tag, attrs):
        if tag == "body" or (tag in _OHNE_ENDE and self.verborgen == [tag]):
            self.verborgen = []  # ein Kopf ohne Ende oder ein verborgener Absatz ohne Ende verschluckt nicht den Rest
        if self.verborgen:
            if tag not in _LEER:
                self.verborgen.append(tag)
            return
        merkmale = dict(attrs)
        unsichtbar = not self.alles_sichtbar and tag not in _LEER and (
            "hidden" in merkmale or _UNSICHTBAR.search(merkmale.get("style") or ""))
        if tag in _OHNE_INHALT or unsichtbar:
            self.verborgen.append(tag)
        elif tag == "br":
            self.umbruch = min(2, self.umbruch + 1)
        elif tag == "li":
            self._bruch(tag)
            self.vorsatz = "- "
        elif tag in ("td", "th"):
            if not self.umbruch:
                self.teile.append(" ")
        elif tag in _BLOCK:
            self._bruch(tag)

    def handle_endtag(self, tag):
        if self.verborgen:
            # Bis zum passenden Ende zurück; ein Ende ohne Anfang (kaputtes HTML) ändert nichts.
            if tag in self.verborgen:
                while self.verborgen.pop() != tag:
                    pass
            return
        if tag == "li":
            self.vorsatz = ""
            self._bruch(tag)
        elif tag in _BLOCK:
            self._bruch(tag)

    def handle_data(self, daten):
        if self.verborgen:
            return
        text = re.sub(r"\s+", " ", daten)
        if not text.strip():
            if text and not self.umbruch:
                self.teile.append(" ")
            return
        if self.umbruch and self.teile:
            self.teile.append("\n" * self.umbruch)
        self.teile.append(self.vorsatz + (text.lstrip() if self.umbruch or self.vorsatz else text))
        self.umbruch, self.vorsatz = 0, ""


def aufraeumen(text: str) -> str:
    """Zeilenenden vereinheitlichen, Leerraum am Zeilenende weg, höchstens eine Leerzeile hintereinander."""
    text = text.replace("\r\n", "\n").replace("\r", "\n").replace("\u00a0", " ").replace("\u200b", "").replace("\ufeff", "")
    zeilen = [re.sub(r"[ \t]+", " ", zeile).strip() if not zeile.startswith(">") else zeile.rstrip() for zeile in text.split("\n")]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(zeilen)).strip()


def html_zu_text(html: str) -> str:
    """Macht aus HTML reinen, lesbaren Text. Es bleibt kein Tag übrig und nichts, was der Browser nachladen könnte."""
    text = ""
    for alles_sichtbar in (False, True):
        leser = _HtmlLeser(alles_sichtbar)
        try:
            leser.feed(html)
            leser.close()
        except Exception:  # noqa: BLE001 – der Leser ist nachsichtig; was er bis hierher gesammelt hat, bleibt
            pass
        text = aufraeumen("".join(leser.teile))
        if text:
            break  # sonst ein zweites Mal ohne die Regel für Unsichtbares: lieber zu viel Text als gar keiner
    return text


# HTML, das als Text ankommt (im reinen Textteil einer Mail, #410). Nur diese Namen zählen, damit <name@firma.example>,
# <https://…> oder „a < b“ Text bleiben.
_TAGS = (r"a|b|i|u|s|em|strong|br|p|div|span|font|img|hr|ol|ul|li|dl|dt|dd|h[1-6]|blockquote|pre|code|sub|sup|small|big|"
         r"center|table|thead|tbody|tr|td|th|html|head|body|meta|title|link|style|script|o:p")
_MARKUP = re.compile(rf"(<!--.*?-->|<!doctype[^<>]*>|</?(?:{_TAGS})(?=[\s/>])[^<>]*>)", re.IGNORECASE | re.DOTALL)
# Echtes Markup: ein schließendes Tag, ein Umbruch oder ein Tag mit Angaben. Ein einzelnes „<b>“ im Satz genügt nicht.
_IST_MARKUP = re.compile(rf"</(?:{_TAGS})\s*>|<br\s*/?>|<(?:{_TAGS})\s[^<>]*=[^<>]*>", re.IGNORECASE)
_KEINE_ENTITAET = re.compile(r"&(?!#?\w+;)")


def lesbar(text: str) -> str:
    """Macht aus Text mit HTML darin lesbaren Text; ohne HTML bleibt er unverändert. Zeilenumbrüche und alles andere
    in spitzen Klammern bleiben erhalten."""
    if not _IST_MARKUP.search(text):
        return text
    teile = _MARKUP.split(text)  # an ungeraden Stellen stehen die Tags
    for i in range(0, len(teile), 2):
        teile[i] = _KEINE_ENTITAET.sub("&amp;", teile[i]).replace("<", "&lt;").replace("\n", "<br>")
    return html_zu_text("".join(teile)) or text


# ---- Bausteine -----------------------------------------------------------------------------------------------------------

def _kopf(mail, name: str) -> str:
    """Kopfzeile als lesbarer Text (kodierte Wörter aufgelöst), in einer Zeile; leer, wenn sie fehlt oder kaputt ist."""
    try:
        wert = mail.get(name)
    except Exception:  # noqa: BLE001
        wert = None
    if wert is None:
        return ""
    try:
        return " ".join(str(wert).split())
    except Exception:  # noqa: BLE001
        return ""


def _roh(mail, name: str) -> str:
    """Kopfzeilen dieses Namens, wie sie in der Mail stehen (alle hintereinander, in einer Zeile, begrenzt lang).

    Für Adressen und Kennungen: Der nachsichtige Leser der Bibliothek deutet kaputte Zeilen um (aus
    `chef@firma.example <andere@adresse.example>` machte er den vorderen Teil zur Adresse) und braucht für sehr lange
    Zeilen sehr lange."""
    try:
        werte = [str(wert) for kopf, wert in mail.raw_items() if kopf.lower() == name.lower()]
    except Exception:  # noqa: BLE001
        return ""
    return " ".join(", ".join(werte).split())[:KOPF_HOECHSTENS]


def _name(wert: str) -> str:
    """Anzeigename, kodierte Wörter aufgelöst."""
    try:
        wert = str(email.header.make_header(email.header.decode_header(wert)))
    except Exception:  # noqa: BLE001
        pass
    return " ".join(regeln.lesbar(wert).split())[:200]


def _adressen(mail, name: str) -> list[tuple[str, str]]:
    """(Anzeigename, Adresse) aus allen Kopfzeilen dieses Namens; was keine Adresse ist, fällt weg. Eine Zeile, die
    sich nicht eindeutig lesen lässt, ergibt keine Adresse statt einer geratenen."""
    ergebnis = []
    try:
        paare = email.utils.getaddresses([_roh(mail, name)])
    except Exception:  # noqa: BLE001
        return []
    for anzeigename, adresse in paare:
        try:
            adresse = regeln.mailadresse_lesen(adresse)
        except Fehler:
            continue
        ergebnis.append((_name(anzeigename), adresse))
    return ergebnis


def _kennungen(wert: str) -> list[str]:
    return [k for k in _KENNUNG.findall(wert) if len(k) <= KENNUNG_HOECHSTENS]


def _utc(zeit: datetime | None) -> datetime | None:
    """Zeitpunkt in UTC; nichts, wenn er fehlt oder außerhalb dessen liegt, was sich rechnen lässt."""
    try:
        zeit = zeit.astimezone(timezone.utc) if zeit is not None else None
    except (OverflowError, ValueError):
        return None
    return zeit if zeit is not None and 1971 <= zeit.year <= 9000 else None


def _zeit(mail, eingang: datetime | None) -> datetime:
    """Zeitpunkt der Mail: aus dem Kopf, wenn er glaubwürdig ist, sonst der Eingang am Server."""
    try:
        zeit = email.utils.parsedate_to_datetime(_kopf(mail, "Date"))
        if zeit.tzinfo is None:
            zeit = zeit.replace(tzinfo=timezone.utc)
        zeit = zeit.astimezone(timezone.utc)
    except Exception:  # noqa: BLE001 – fehlendes oder unlesbares Datum
        zeit = None
    eingang = _utc(eingang)
    if zeit is not None and zeit >= _FRUEHESTENS and (eingang is None or zeit <= eingang + timedelta(days=1)):
        return zeit
    return eingang if eingang is not None else (zeit if zeit is not None and zeit >= _FRUEHESTENS else _FRUEHESTENS)


def _bytes(teil) -> bytes:
    try:
        inhalt = teil.get_payload(decode=True)
    except Exception:  # noqa: BLE001
        inhalt = None
    return inhalt if isinstance(inhalt, bytes) else b""


def _text(teil) -> str:
    """Inhalt eines Textteils; ein unbekannter oder falscher Zeichensatz ersetzt einzelne Zeichen, nie die ganze Mail."""
    inhalt = _bytes(teil)
    try:
        zeichensatz = teil.get_content_charset() or "utf-8"
        return inhalt.decode(zeichensatz, "replace")
    except (LookupError, ValueError, AttributeError):
        return inhalt.decode("utf-8", "replace")


def _dateiname(teil) -> str:
    try:
        return " ".join(regeln.lesbar(str(teil.get_filename() or "")).split())
    except Exception:  # noqa: BLE001
        return ""


def _teile(mail):
    """Alle Blätter der Mail, ohne in angehängte Mails hinabzusteigen (die zählen als ein Anhang)."""
    offen, gesehen = [mail], 0
    while offen and gesehen < 2000:
        teil = offen.pop(0)
        gesehen += 1
        inhalt = teil.get_payload() if teil.is_multipart() else None
        if isinstance(inhalt, list) and teil.get_content_maintype() == "multipart":
            offen[0:0] = inhalt
        else:
            yield teil


def termin_kennung_lesen(kalender: str) -> str:
    """Die Termin-Kennung (UID) des ersten Termins in einem Kalender-Anhang; leer, wenn es keine gibt. Es zählt nur die
    Zeile des Termins selbst, nicht die einer Erinnerung darin."""
    zeilen = re.sub(r"\r?\n[ \t]", "", kalender).splitlines()  # umbrochene Zeilen wieder zusammensetzen
    offen: list[str] = []
    for zeile in zeilen[:100_000]:
        oben = zeile.strip().upper()
        if oben.startswith("BEGIN:"):
            offen.append(oben[6:].strip())
        elif oben.startswith("END:"):
            if offen:
                offen.pop()
        elif offen and offen[-1] == "VEVENT" and re.match(r"UID\s*[;:]", oben):
            # Name und Zusätze enden am ersten Doppelpunkt außerhalb von Anführungszeichen.
            treffer = re.match(r'(?:[^":]|"[^"]*")*:(.*)$', zeile.strip())
            return " ".join(regeln.lesbar(treffer.group(1)).split())[:1000] if treffer else ""
    return ""


# ---- Die Mail als Rohnachricht ---------------------------------------------------------------------------------------

def titel_aus(betreff: str) -> str:
    """Titel eines Fadens: der Betreff ohne die Vorsätze von Antworten und Weiterleitungen."""
    return _VORSATZ.sub("", betreff).strip() or betreff.strip()


def ohne_kennung(daten: bytes) -> str:
    """Ersatz für eine fehlende Nachrichten-Kennung: ein Prüfwert über die ganze Mail (dieselbe Mail, dieselbe Kennung)."""
    return "ohne-kennung:" + hashlib.sha256(daten).hexdigest()


def notbehelf(daten: bytes, eingang: datetime | None, original: str = "", gesendet: bool = False) -> dict:
    """Nachricht ohne Inhalt für eine Mail, die sich nicht lesen lässt: Sie fehlt dann nicht stillschweigend."""
    roh = {"kennung": ohne_kennung(daten), "verweise": [], "unterhaltung": {"titel": "", "art": "direkt"},
           "zeit": _utc(eingang) or _FRUEHESTENS, "original": original[:1000]}
    if gesendet:
        roh["richtung"] = "ausgehend"
    return roh


def rohnachricht(daten: bytes, eingang: datetime | None = None, original: str = "", gesendet: bool = False,
                 eigene=()) -> dict:
    """Liest eine Mail (RFC 5322) und liefert die Rohnachricht für `Speicher.rohnachricht_aufnehmen`.

    `eingang`: wann der Server die Mail angenommen hat; `original`: Verweis des Abrufers auf das Original; `gesendet`:
    Die Mail liegt im Ordner „Gesendet“, ist also von mir, auch wenn ihr Absender keine bekannte eigene Adresse ist;
    `eigene`: die eigenen Adressen des Postfachs (eine Mail nur an sie ist `an_mich`).
    """
    mail = email.message_from_bytes(daten, policy=email.policy.default)
    betreff = regeln.lesbar(_kopf(mail, "Subject"))
    selbst = _kennungen(_roh(mail, "Message-ID"))
    kennung = selbst[0] if selbst else ohne_kennung(daten)
    verweise = [k for k in dict.fromkeys(_kennungen(_roh(mail, "References")) + _kennungen(_roh(mail, "In-Reply-To"))) if k != kennung]

    absender = _adressen(mail, "From")
    an, kopie, blind = _adressen(mail, "To"), _adressen(mail, "Cc"), _adressen(mail, "Bcc")
    empfaenger, schon = [], set()
    for rolle, liste in (("an", an), ("kopie", kopie), ("blindkopie", blind)):
        for name, adresse in liste:
            if adresse not in schon and len(empfaenger) < EMPFAENGER_HOECHSTENS:
                schon.add(adresse)
                empfaenger.append({"art": "mail", "wert": adresse, "name": name, "rolle": rolle})

    texte, htmls, anhaenge, termin = [], [], [], ""
    for teil in _teile(mail):
        try:
            art = teil.get_content_type()
            verwendung = teil.get_content_disposition() or ""
        except Exception:  # noqa: BLE001
            art, verwendung = "application/octet-stream", ""
        name = _dateiname(teil)
        if art in ("text/calendar", "application/ics") or name.lower().endswith(".ics"):
            termin = termin or termin_kennung_lesen(_text(teil))
        # Ein Textteil ist Text, auch wenn er einen Namen trägt, solange er nicht ausdrücklich Anhang ist.
        ist_anhang = verwendung == "attachment" or art == "message/rfc822" or (bool(name) and art not in ("text/plain", "text/html"))
        if not ist_anhang and (art == "text/plain" or art.startswith("multipart/")):  # multipart ohne Grenze: als Text
            texte.append(_text(teil))
        elif not ist_anhang and art == "text/html":
            htmls.append(_text(teil))
        elif ist_anhang:
            # Bilder, die nur zur Gestaltung im HTML stehen (Logo in der Signatur), sind keine Anhänge.
            if verwendung != "attachment" and art.startswith("image/") and teil.get("Content-ID"):
                continue
            if len(anhaenge) < ANHAENGE_HOECHSTENS:
                groesse = len(teil.as_bytes()) if art == "message/rfc822" else len(_bytes(teil))
                anhaenge.append({"name": name, "art": art, "groesse": groesse})
    text = aufraeumen("\n\n".join(texte))
    if not text and htmls:
        text = html_zu_text("\n".join(htmls))
    text = lesbar(text)

    adressen = [e["wert"] for e in empfaenger]
    liste = False  # Rundschreiben über eine Liste oder einen Massenversand, nicht bloß an verborgene Empfänger (#704)
    if gesendet:
        art_der_mail = "an_mich" if regeln.nur_an_mich(adressen, eigene) else "direkt"
    else:
        kopf = {name: _kopf(mail, name) for name in _EINSTUFUNG}
        try:
            kopf["content-type"] = mail.get_content_type()
        except Exception:  # noqa: BLE001
            kopf["content-type"] = ""
        kopf["return-path"] = "<>" if "<>" in _roh(mail, "Return-Path").replace(" ", "") else ""
        # Empfänger gelten als sichtbar, sobald die Mail welche nennt, auch wenn deren Adressen nicht lesbar sind.
        genannt = " ".join(_roh(mail, name) for name in ("To", "Cc")).strip().lower()
        sichtbar = bool(an or kopie) or bool(genannt and "undisclosed" not in genannt and not genannt.endswith(":;"))
        art_der_mail = regeln.mail_einstufen(kopf, absender[0][1] if absender else "", sichtbar, adressen, eigene, betreff)
        liste = art_der_mail == "rundschreiben" and regeln.listen_kennzeichen(kopf)
    # Von mir und ohne lesbaren Empfänger: Bericht eines eigenen Geräts, kein Gespräch (#736).
    if (eigene and not adressen and art_der_mail == "direkt"
            and (gesendet or regeln.nur_an_mich([a for _, a in absender[:1]], eigene))
            and regeln.ohne_fremde_adresse([_roh(mail, name) for name in ("To", "Cc", "Bcc")], eigene)):
        art_der_mail = "an_mich"

    roh = {"kennung": kennung, "verweise": verweise, "unterhaltung": {"titel": titel_aus(betreff), "art": art_der_mail},
           "automatisch": art_der_mail == "automatisch",
           "zeit": _zeit(mail, eingang), "an": empfaenger, "betreff": betreff, "text": text, "original": original[:1000],
           "anhaenge": anhaenge, "termin_kennung": termin, "adresse": mail_adresse(selbst[0] if selbst else "")}
    if liste:
        roh["liste"] = True
    if antwort_an := [a for _, a in _adressen(mail, "Reply-To")][:EMPFAENGER_HOECHSTENS]:
        roh["antwort_an"] = antwort_an
    if absender:
        roh["von"] = {"art": "mail", "wert": absender[0][1], "name": absender[0][0]}
    if gesendet:
        roh["richtung"] = "ausgehend"
    return roh


def mail_adresse(kennung: str) -> str:
    """Adresse zum Öffnen der Mail in der Mail-App (message://%3C…%3E) aus ihrer Message-ID mit spitzen Klammern; leer
    ohne Kennung oder wenn sie zu lang würde."""
    if not kennung:
        return ""
    adresse = "message://%3C" + urllib.parse.quote(kennung[1:-1], safe="") + "%3E"
    return adresse if len(adresse) <= ADRESSE_HOECHSTENS else ""


def lesen(daten: bytes, eingang: datetime | None = None, original: str = "", gesendet: bool = False, eigene=()) -> dict:
    """Wie `rohnachricht`, scheitert aber nie: Lässt sich die Mail nicht lesen, kommt der Notbehelf."""
    try:
        return rohnachricht(daten, eingang, original, gesendet, eigene)
    except Exception:  # noqa: BLE001 – eine einzelne kaputte Mail hält den Abruf nicht auf
        return notbehelf(daten, eingang, original, gesendet)
