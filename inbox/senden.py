"""Senden einer Antwort auf eine E-Mail über den SMTP-Zugang des Postfachs (Ausbaustufe „Antworten“, #117).

Die einzige Stelle, an der der Dienst etwas sendet. Ablauf: Vor jedem Senden entsteht ein Eintrag im Ausgangs-Protokoll
(Ergebnis „offen“), danach geht die Mail los, dann steht das Ergebnis im Eintrag. Ein Einmal-Schlüssel verhindert, dass
dieselbe Antwort zweimal gesendet wird. Empfänger ist allein der Absender der beantworteten Nachricht; `Reply-To` wird
nicht gelesen. Der Text der Antwort steht nur in der Unterhaltung, im Protokoll steht sein Prüfwert.

Nach erfolgreichem Senden legt der Dienst eine Kopie im Ordner „Gesendet“ des Postfachs ab (#124, IMAP APPEND): die
einzige Stelle, an der er an einer Quelle schreibt, und nur dieses eine Mal je Sendung. Scheitert die Ablage, bleibt das
Senden erfolgt; der Grund steht getrennt im Protokoll. Die Datenbank bleibt im Faden des Aufrufers, nur die Netzzugriffe
laufen bei `antwort_senden_async` in einem Nebenfaden.
"""
from __future__ import annotations

import asyncio
import email.policy
import hashlib
import imaplib
import logging
import smtplib
import sqlite3
import ssl
import time
from email.headerregistry import Address
from email.message import EmailMessage
from email.utils import formatdate, make_msgid

from . import abruf_mail, mail, regeln
from .einstellungen import Postfach, SmtpZugang
from .regeln import Fehler
from .speicher import Speicher

_log = logging.getLogger(__name__)

ZEITLIMIT = 30  # Sekunden für Verbindung und Antwort des Mail-Servers
TEXT_HOECHSTENS = 100_000  # Zeichen einer Antwort
# Diese Mail-Server legen gesendete Mails selbst in „Gesendet“ ab; bei `auto` legt der Dienst dort keine zweite Kopie ab.
LEGT_SELBST_AB = ("smtp.gmail.com", "smtp.googlemail.com", "smtp.office365.com", "smtp-mail.outlook.com", "smtp.live.com")


def _verbinden(zugang: SmtpZugang) -> smtplib.SMTP:
    """Verbindung mit Anmeldung, immer verschlüsselt: Port 465 von Anfang an, jeder andere über STARTTLS."""
    kontext = ssl.create_default_context()
    if zugang.port == 465:
        verbindung = smtplib.SMTP_SSL(zugang.host, zugang.port, timeout=ZEITLIMIT, context=kontext)
    else:
        verbindung = smtplib.SMTP(zugang.host, zugang.port, timeout=ZEITLIMIT)
        verbindung.starttls(context=kontext)
    verbindung.login(zugang.benutzer, zugang.passwort)
    return verbindung


def _fehlertext(fehler: Exception) -> str:
    """Was der Mail-Server oder die Verbindung gemeldet hat, ohne Zugangsdaten."""
    if isinstance(fehler, smtplib.SMTPRecipientsRefused):
        return "; ".join(f"{adresse}: {code} {_lesbar(text)}" for adresse, (code, text) in fehler.recipients.items())
    if isinstance(fehler, smtplib.SMTPResponseException):
        return f"{fehler.smtp_code} {_lesbar(fehler.smtp_error)}"
    return f"{type(fehler).__name__}: {fehler}"


def _lesbar(text) -> str:
    return text.decode("utf-8", "replace") if isinstance(text, bytes) else str(text)


def uebermitteln(zugang: SmtpZugang, nachricht: EmailMessage, von: str, an: list[str], verbinden=None) -> tuple[str, str]:
    """Übergibt die Mail dem Mail-Server: (Ergebnis, Fehlertext). `gesendet`: angenommen; `abgelehnt`: alle Empfänger
    abgewiesen; `teilweise`: einige abgewiesen; `fehler`: Verbindung, TLS, Anmeldung oder Annahme gescheitert.
    `verbinden` liefert eine fertige Verbindung (Tests ohne TLS); sonst verbindet sich der Dienst selbst."""
    try:
        verbindung = (verbinden or _verbinden)(zugang)
    except (smtplib.SMTPException, OSError) as fehler:
        return "fehler", _fehlertext(fehler)
    try:
        abgewiesen = verbindung.send_message(nachricht, from_addr=von, to_addrs=an)
        if abgewiesen:
            return "teilweise", "; ".join(f"{a}: {code} {_lesbar(t)}" for a, (code, t) in abgewiesen.items())
        return "gesendet", ""
    except smtplib.SMTPRecipientsRefused as fehler:
        return "abgelehnt", _fehlertext(fehler)
    except (smtplib.SMTPException, OSError) as fehler:
        return "fehler", _fehlertext(fehler)
    finally:
        try:
            verbindung.quit()
        except (smtplib.SMTPException, OSError):
            verbindung.close()


def absender(postfach: Postfach) -> str:
    """Erste eigene Adresse des Postfachs, sonst der Benutzer, wenn er eine Adresse ist; geraten wird nicht."""
    try:
        return regeln.mailadresse_lesen(postfach.adressen[0] if postfach.adressen else postfach.benutzer)
    except Fehler:
        raise Fehler("postfach", postfach=postfach.kurzname) from None


def betreff_antwort(betreff: str) -> str:
    """„Re: …“ davor, außer der Betreff ist schon eine Antwort („Re:“, „AW:“ in jeder Schreibung; #626)."""
    return betreff if betreff.lower().startswith(("re:", "aw:")) else f"Re: {betreff}".rstrip()


def nachricht_bauen(von: str, an: dict, betreff: str, text: str, kennung: str, verweise: list[str]) -> EmailMessage:
    """Die Antwort als Mail (nur Text, ein Empfänger). Ein Zeilenumbruch in einem Kopfwert führt zur Ablehnung."""
    kopf = [von, an["wert"], an["name"], betreff, kennung, *verweise]
    if any(not isinstance(w, str) or any(z in w for z in "\r\n") for w in kopf):
        raise Fehler("eingabe")
    if not isinstance(text, str) or not text.strip() or len(text) > TEXT_HOECHSTENS:
        raise Fehler("eingabe")
    nachricht = EmailMessage(policy=email.policy.SMTP)
    try:
        nachricht["From"] = Address(addr_spec=von)
        nachricht["To"] = Address(display_name=an["name"], addr_spec=an["wert"])
        nachricht["Subject"] = betreff
        nachricht["Date"] = formatdate(usegmt=True)
        nachricht["Message-ID"] = make_msgid(domain=von.split("@", 1)[1])
        nachricht["In-Reply-To"] = kennung
        nachricht["References"] = " ".join([*verweise, kennung])
        nachricht.set_content(text)
    except (ValueError, TypeError, IndexError):  # die Kopfzeilen-Regeln der Policy lehnen den Wert ab
        raise Fehler("eingabe") from None
    return nachricht


def _vorbereiten(speicher: Speicher, postfach: Postfach, nachricht_nr: int, text: str) -> tuple[dict, EmailMessage, str]:
    """Bezug, fertige Mail und Absender; scheitert hier etwas, gibt es weder Eintrag noch Sendung."""
    if postfach.smtp is None:
        raise Fehler("nur_lesen", postfach=postfach.kurzname)  # dieses Konto bleibt „nur lesen“
    bezug = speicher.antwort_bezug(nachricht_nr)
    if bezug["konto"] != postfach.kurzname or bezug["kanal"] != "mail":
        raise Fehler("unbekannt")
    if not bezug["von"] or bezug["von"]["art"] != "mail":
        raise Fehler("eingabe")
    von = absender(postfach)
    nachricht = nachricht_bauen(von, bezug["von"], betreff_antwort(bezug["betreff"]), text, bezug["kennung"], bezug["verweise"])
    return bezug, nachricht, von


def ablegen_noetig(zugang: SmtpZugang) -> bool:
    """Soll der Dienst die Kopie selbst ablegen? `ja` immer, `nein` nie, `auto` außer bei Servern, die es selbst tun."""
    if zugang.ablegen == "auto":
        return zugang.host.lower() not in LEGT_SELBST_AB
    return zugang.ablegen == "ja"


def kopie_ablegen(postfach: Postfach, nachricht: EmailMessage, verbinden=None) -> tuple[str, str]:
    """Legt die gesendete Mail als gelesen in den Ordner „Gesendet“ (wie der Abruf ihn findet): (Ablage, Grund).
    `abgelegt`, oder `fehler` mit einem Grund aus `regeln.ZUSTAND_GRUENDE`, nie mit Zugangsdaten. Blockiert."""
    imap = abruf_mail.ImapPostfach(postfach, verbinden)
    try:
        imap.anmelden()
        ordner = imap.ordner_gesendet()
        if ordner is None:
            return "fehler", "ordner_gesendet"
        imap._befehl("antwort", imap.imap.append, abruf_mail._in_anfuehrung(ordner), r"(\Seen)",
                     imaplib.Time2Internaldate(time.time()), nachricht.as_bytes())
        return "abgelegt", ""
    except abruf_mail.Gestoert as gestoert:
        return "fehler", gestoert.grund
    except Exception as fehler:  # noqa: BLE001 – das Senden ist erfolgt; die Ablage darf nicht „offen“ stehen bleiben
        return "fehler", f"unerwartet: {type(fehler).__name__}"
    finally:
        imap.abmelden()


def _fertig(eintrag: dict) -> dict:
    """Ein Eintrag, der schon ein Ergebnis hat, geht unverändert zurück. Steht er noch auf „offen“, sendet der erste
    Aufruf mit diesem Einmal-Schlüssel noch: Die Wiederholung bekommt „läuft“ (409) statt eines halben Eintrags."""
    if eintrag["ergebnis"] == "offen":
        raise Fehler("laeuft")
    return eintrag


def _beginnen(speicher: Speicher, postfach: Postfach, nachricht_nr: int, text: str, herkunft: dict, geaendert: bool,
              geraet: str, einmal_schluessel: str) -> tuple[dict, tuple | None]:
    """Erster Teil (Datenbank): der Eintrag „offen“ vor dem Senden. Ist der Einmal-Schlüssel schon benutzt, kommt der
    gespeicherte Eintrag ohne Auftrag zurück, sonst der neue mit (Bezug, Mail, Absender)."""
    if not isinstance(einmal_schluessel, str):
        raise Fehler("eingabe")
    schon = speicher.ausgang_holen(einmal_schluessel=einmal_schluessel)
    if schon is not None:
        return _fertig(schon), None
    bezug, nachricht, von = _vorbereiten(speicher, postfach, nachricht_nr, text)
    try:
        eintrag = speicher.ausgang_anlegen({
            "einmal_schluessel": einmal_schluessel, "konto": postfach.kurzname, "an_name": bezug["von"]["name"],
            "an_adresse": bezug["von"]["wert"], "betreff": str(nachricht["Subject"]), "herkunft": herkunft,
            "geaendert": geaendert, "geraet": geraet, "pruefwert": hashlib.sha256(text.encode("utf-8")).hexdigest(),
            "message_id": str(nachricht["Message-ID"]), "unterhaltung": bezug["unterhaltung"], "nachricht": bezug["nachricht"]})
    except sqlite3.IntegrityError:  # derselbe Schlüssel kam gleichzeitig noch einmal (UNIQUE oder Trigger)
        return _fertig(speicher.ausgang_holen(einmal_schluessel=einmal_schluessel)), None
    return eintrag, (bezug, nachricht, von)


def _unerwartet(speicher: Speicher, eintrag: dict, fehler: Exception) -> None:
    """Unerwarteter Fehler beim Senden: nicht „offen“ stehen lassen; der Text nennt nur die Art, nie Zugangsdaten."""
    speicher.ausgang_ergebnis(eintrag["nummer"], "fehler", f"unerwartet: {type(fehler).__name__}")


def _ergebnis(speicher: Speicher, eintrag: dict, bezug: dict, nachricht: EmailMessage, ergebnis: str, fehlertext: str) -> dict:
    """Dritter Teil (Datenbank): Ergebnis eintragen; bei Erfolg steht die Mail als ausgehende in der Unterhaltung."""
    eintrag = speicher.ausgang_ergebnis(eintrag["nummer"], ergebnis, fehlertext)
    if ergebnis == "gesendet":
        speicher.abschnitt_aufnehmen(bezug["konto_id"], [mail.rohnachricht(nachricht.as_bytes(), gesendet=True)])
    return eintrag


def antwort_senden(speicher: Speicher, postfach: Postfach, nachricht_nr: int, text: str, herkunft: dict, geaendert: bool,
                   geraet: str, einmal_schluessel: str, verbinden=None) -> dict:
    """Sendet eine Antwort auf die Nachricht `nachricht_nr` an deren Absender und liefert den Protokoll-Eintrag.

    `herkunft`: {art: claude, zeit, belege} oder {art: betreiber}; `geaendert`: der Entwurf wurde vor dem Senden
    geändert; `geraet`: von welchem Gerät der Tipp kam. Ein schon benutzter Einmal-Schlüssel sendet nicht noch einmal,
    sondern liefert den gespeicherten Eintrag. Bei Erfolg steht die Mail als ausgehende Nachricht in der Unterhaltung.
    Dieser Weg blockiert und legt keine Kopie in „Gesendet“ ab (Ablage `keine`); die Schnittstelle nimmt
    `antwort_senden_async`."""
    eintrag, auftrag = _beginnen(speicher, postfach, nachricht_nr, text, herkunft, geaendert, geraet, einmal_schluessel)
    if auftrag is None:
        return eintrag
    bezug, nachricht, von = auftrag
    try:
        ergebnis, fehlertext = uebermitteln(postfach.smtp, nachricht, von, [bezug["von"]["wert"]], verbinden)
    except Exception as fehler:
        _unerwartet(speicher, eintrag, fehler)
        raise
    eintrag = _ergebnis(speicher, eintrag, bezug, nachricht, ergebnis, fehlertext)
    if eintrag["ablage"] == "offen":
        eintrag = speicher.ausgang_ablage(eintrag["nummer"], "keine")
    return eintrag


async def antwort_senden_async(speicher: Speicher, postfach: Postfach, nachricht_nr: int, text: str, herkunft: dict,
                               geaendert: bool, geraet: str, einmal_schluessel: str, verbinden=None,
                               imap_verbinden=None) -> dict:
    """Wie `antwort_senden`, ohne den Dienst zu blockieren, und nach erfolgreichem Senden mit Kopie in „Gesendet“, wenn
    `ablegen_noetig`. `verbinden` ersetzt die Verbindung zum SMTP-Server, `imap_verbinden` die zum Postfach (Tests)."""
    eintrag, auftrag = _beginnen(speicher, postfach, nachricht_nr, text, herkunft, geaendert, geraet, einmal_schluessel)
    if auftrag is None:
        return eintrag
    bezug, nachricht, von = auftrag
    try:
        ergebnis, fehlertext = await asyncio.to_thread(uebermitteln, postfach.smtp, nachricht, von, [bezug["von"]["wert"]], verbinden)
    except Exception as fehler:
        _unerwartet(speicher, eintrag, fehler)
        raise
    eintrag = _ergebnis(speicher, eintrag, bezug, nachricht, ergebnis, fehlertext)
    if eintrag["ablage"] == "offen":
        ablage, grund = "keine", ""
        if ablegen_noetig(postfach.smtp):
            ablage, grund = await asyncio.to_thread(kopie_ablegen, postfach, nachricht, imap_verbinden)
        try:
            eintrag = speicher.ausgang_ablage(eintrag["nummer"], ablage, grund)
        except Exception as fehler:
            # Gesendet ist gesendet: Lässt sich die Ablage nicht speichern, bleibt sie „offen“ (bekannte Grenze), und die
            # Antwort meldet trotzdem den Erfolg. Das Protokoll nennt nur die Art des Fehlers, nie Zugangsdaten.
            _log.warning("Ablage nicht gespeichert: %s", type(fehler).__name__)
    return eintrag
