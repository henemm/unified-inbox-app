"""Senden einer Antwort auf eine E-Mail über den SMTP-Zugang des Postfachs (Ausbaustufe „Antworten“, #117).

Die einzige Stelle, an der der Dienst etwas sendet. Ablauf: Vor jedem Senden entsteht ein Eintrag im Ausgangs-Protokoll
(Ergebnis „offen“), danach geht die Mail los, dann steht das Ergebnis im Eintrag. Ein Einmal-Schlüssel verhindert, dass
dieselbe Antwort zweimal gesendet wird. Empfänger ist allein der Absender der beantworteten Nachricht; `Reply-To` wird
nicht gelesen. Der Text der Antwort steht nur in der Unterhaltung, im Protokoll steht sein Prüfwert.
"""
from __future__ import annotations

import email.policy
import hashlib
import smtplib
import sqlite3
import ssl
from email.headerregistry import Address
from email.message import EmailMessage
from email.utils import formatdate, make_msgid

from . import mail, regeln
from .einstellungen import Postfach, SmtpZugang
from .regeln import Fehler
from .speicher import Speicher

ZEITLIMIT = 30  # Sekunden für Verbindung und Antwort des Mail-Servers
TEXT_HOECHSTENS = 100_000  # Zeichen einer Antwort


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


def _absender(postfach: Postfach) -> str:
    """Erste eigene Adresse des Postfachs, sonst der Benutzer, wenn er eine Adresse ist; geraten wird nicht."""
    try:
        return regeln.mailadresse_lesen(postfach.adressen[0] if postfach.adressen else postfach.benutzer)
    except Fehler:
        raise Fehler("postfach", postfach=postfach.kurzname) from None


def _betreff(betreff: str) -> str:
    return betreff if betreff.lower().startswith("re:") else f"Re: {betreff}".rstrip()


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
        raise Fehler("postfach", postfach=postfach.kurzname)  # dieses Konto bleibt „nur lesen“
    bezug = speicher.antwort_bezug(nachricht_nr)
    if bezug["konto"] != postfach.kurzname or bezug["kanal"] != "mail":
        raise Fehler("unbekannt")
    if not bezug["von"] or bezug["von"]["art"] != "mail":
        raise Fehler("eingabe")
    von = _absender(postfach)
    nachricht = nachricht_bauen(von, bezug["von"], _betreff(bezug["betreff"]), text, bezug["kennung"], bezug["verweise"])
    return bezug, nachricht, von


def antwort_senden(speicher: Speicher, postfach: Postfach, nachricht_nr: int, text: str, herkunft: dict, geaendert: bool,
                   geraet: str, einmal_schluessel: str, verbinden=None) -> dict:
    """Sendet eine Antwort auf die Nachricht `nachricht_nr` an deren Absender und liefert den Protokoll-Eintrag.

    `herkunft`: {art: claude, zeit, belege} oder {art: betreiber}; `geaendert`: der Entwurf wurde vor dem Senden
    geändert; `geraet`: von welchem Gerät der Tipp kam. Ein schon benutzter Einmal-Schlüssel sendet nicht noch einmal,
    sondern liefert den gespeicherten Eintrag. Bei Erfolg steht die Mail als ausgehende Nachricht in der Unterhaltung."""
    if not isinstance(einmal_schluessel, str):
        raise Fehler("eingabe")
    schon = speicher.ausgang_holen(einmal_schluessel=einmal_schluessel)
    if schon is not None:
        return schon
    bezug, nachricht, von = _vorbereiten(speicher, postfach, nachricht_nr, text)
    try:
        eintrag = speicher.ausgang_anlegen({
            "einmal_schluessel": einmal_schluessel, "konto": postfach.kurzname, "an_name": bezug["von"]["name"],
            "an_adresse": bezug["von"]["wert"], "betreff": str(nachricht["Subject"]), "herkunft": herkunft,
            "geaendert": geaendert, "geraet": geraet, "pruefwert": hashlib.sha256(text.encode("utf-8")).hexdigest(),
            "message_id": str(nachricht["Message-ID"]), "unterhaltung": bezug["unterhaltung"], "nachricht": bezug["nachricht"]})
    except sqlite3.IntegrityError:  # derselbe Schlüssel kam gleichzeitig noch einmal (UNIQUE oder Trigger)
        return speicher.ausgang_holen(einmal_schluessel=einmal_schluessel)
    try:
        ergebnis, fehlertext = uebermitteln(postfach.smtp, nachricht, von, [bezug["von"]["wert"]], verbinden)
    except Exception as fehler:  # unerwartet: nicht „offen“ stehen lassen; der Text nennt nur die Art, nie Zugangsdaten
        speicher.ausgang_ergebnis(eintrag["nummer"], "fehler", f"unerwartet: {type(fehler).__name__}")
        raise
    eintrag = speicher.ausgang_ergebnis(eintrag["nummer"], ergebnis, fehlertext)
    if ergebnis == "gesendet":
        speicher.abschnitt_aufnehmen(bezug["konto_id"], [mail.rohnachricht(nachricht.as_bytes(), gesendet=True)])
    return eintrag
