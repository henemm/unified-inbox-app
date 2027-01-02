"""Einstellungen der Instanz. Sie kommen aus der Umgebung, nie aus dem Repo."""
from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from . import regeln
from .regeln import Fehler

SCHLUESSEL_MINDESTENS = 32  # kürzere Schlüssel lehnt der Dienst ab (sie stehen vor allen Nachrichten)
# Je Postfach stehen diese Angaben unter INBOX_POSTFACH_<NAME>_…; <NAME> ist der Kurzname in Großbuchstaben, mit „_“
# statt „-“ (Kurzname „mail-privat“: INBOX_POSTFACH_MAIL_PRIVAT_HOST).
_HOST = re.compile(r"[A-Za-z0-9]([A-Za-z0-9.-]{0,251}[A-Za-z0-9])?")
POSTFACH_VORSATZ = "INBOX_" + "POSTFACH_"
POSTFACH_ANGABEN = ("HOST", "PORT", "BENUTZER", "PASSWORT", "ADRESSEN", "BEZEICHNUNG", "GESENDET",
                    "SMTP_HOST", "SMTP_PORT", "SMTP_BENUTZER", "SMTP_PASSWORT", "SMTP_ABLEGEN")  # SMTP_…: optional, für das Senden
SMTP_ABLEGEN = ("auto", "ja", "nein")  # Kopie einer gesendeten Antwort in „Gesendet“ ablegen (auto: außer der Server tut es selbst)
_MODELL = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:\[\]-]*")


@dataclass(frozen=True)
class SmtpZugang:
    """Zugang zum Versand eines Postfachs: Port 465 verschlüsselt von Anfang an, sonst (587) über STARTTLS."""
    host: str
    port: int = 465
    benutzer: str = ""
    passwort: str = field(default="", repr=False)  # taucht in keiner Ausgabe des Objekts auf
    ablegen: str = "auto"  # einer aus SMTP_ABLEGEN


@dataclass(frozen=True)
class Postfach:
    """Zugang zu einem Postfach (IMAP über TLS). Das Passwort steht nur in den Einstellungen der Instanz."""
    kurzname: str  # zugleich der Kurzname des Kontos
    host: str
    benutzer: str
    passwort: str = field(repr=False)  # taucht in keiner Ausgabe des Objekts auf
    port: int = 993
    adressen: tuple[str, ...] = ()  # die eigenen Adressen dieses Postfachs
    bezeichnung: str = ""
    gesendet: str = ""  # Name des Ordners „Gesendet“, wenn er sich nicht von selbst findet
    smtp: SmtpZugang | None = None  # leer: Von diesem Postfach wird nichts gesendet


@dataclass(frozen=True)
class Kalender:
    """Zugang zu einem Kalender: `caldav` (Benutzer, Passwort, Titel des Kalenders im Konto), `abo` (die Adresse selbst ist
    das Geheimnis) oder `google` (Googles Kalender-Schnittstelle mit Client-ID, Geheimnis und Erneuerungsschlüssel)."""
    kurzname: str  # zugleich der Kurzname des Kontos
    art: str
    adresse: str = field(repr=False)
    benutzer: str = ""
    passwort: str = field(default="", repr=False)
    titel: str = ""
    bezeichnung: str = ""
    zeitzone: str = "UTC"  # gilt für Zeiten ohne Zone, wenn der Kalender selbst keine nennt
    client_id: str = ""  # nur bei `google`: die Anwendung bei Google (Desktop-App)
    client_geheimnis: str = field(default="", repr=False)
    erneuerung: str = field(default="", repr=False)  # Erneuerungsschlüssel aus der einmaligen Anmeldung
    notiz: bool = False  # INBOX_KALENDER_<KURZ>_NOTIZ=ja: Angaben zur Person in die Notiz einmaliger Termine schreiben (#76, nur caldav)
    parallel: bool = False  # INBOX_KALENDER_<KURZ>_PARALLEL=ja: stumme Parallel-Termine mit den Angaben zur Person (#76, nur google)


@dataclass(frozen=True)
class Einstellungen:
    daten: str = "inbox.sqlite"  # INBOX_DATEN: Pfad der SQLite-Datei
    host: str = "127.0.0.1"  # INBOX_HOST
    port: int = 8747  # INBOX_PORT
    adresse: str = ""  # INBOX_ADRESSE: öffentliche Adresse der Instanz, ohne Schrägstrich am Ende
    # INBOX_SCHLUESSEL: vorläufiger Zugang zur Lese-Schnittstelle, bis die Anmeldung (Paket 4) steht. Ohne ihn bleibt
    # die Schnittstelle ganz zu.
    schluessel: str = ""
    landesvorwahl: str = "49"  # INBOX_LANDESVORWAHL: Vorwahl für Telefonnummern in nationaler Schreibweise, ohne „+“
    postfaecher: tuple[Postfach, ...] = ()  # INBOX_POSTFAECHER: Kurznamen, mit Komma getrennt; Angaben je Postfach siehe oben
    mail_rueckblick: int = 24  # INBOX_MAIL_RUECKBLICK: so viele Monate holt der erste Abruf eines Postfachs
    mail_takt: int = 60  # INBOX_MAIL_TAKT: alle so viele Sekunden sieht der Abruf nach neuen Mails
    kalender: tuple[Kalender, ...] = ()  # INBOX_KALENDER: Kurznamen, mit Komma getrennt; Angaben je Kalender siehe KALENDER_ANGABEN
    kalender_rueckblick: int = 24  # INBOX_KALENDER_RUECKBLICK: so viele Monate zurück werden Termine geholt
    kalender_vorschau: int = 12  # INBOX_KALENDER_VORSCHAU: so viele Monate voraus (Serien werden bis dahin aufgelöst)
    kalender_takt: int = 900  # INBOX_KALENDER_TAKT: alle so viele Sekunden wird der Kalender gelesen
    linkedin_token: str = field(default="", repr=False)  # INBOX_LINKEDIN_TOKEN: Schlüssel der amtlichen Schnittstelle; leer: kein Abruf
    linkedin_takt: int = 3600  # INBOX_LINKEDIN_TAKT: alle so viele Sekunden wird der Bestand gelesen
    linkedin_rueckblick: int = 24  # INBOX_LINKEDIN_RUECKBLICK: Nachrichten der letzten so vielen Monate
    beeper_token: str = field(default="", repr=False)  # INBOX_BEEPER_TOKEN: Zugang zum Beeper Server dieses Rechners; leer: kein Abruf
    beeper_netze: tuple[str, ...] = ("signal", "whatsapp")  # INBOX_BEEPER_NETZE: welche Netze gelesen werden; linkedin nur ausdrücklich (#8)
    beeper_takt: int = 300  # INBOX_BEEPER_TAKT: alle so viele Sekunden wird nach Neuem gesehen
    beeper_rueckblick: int = 24  # INBOX_BEEPER_RUECKBLICK: Nachrichten der letzten so vielen Monate beim ersten Abruf
    # Annahme für iMessage (Paket 10a): Der iMac schiebt seine Nachrichten über einen zweiten Empfangsweg im privaten
    # Netz. Ohne Adresse oder Schlüssel startet er nicht.
    annahme_host: str = ""  # INBOX_ANNAHME_HOST: Adresse im privaten Netz, an die sich der Annahmeweg bindet
    annahme_port: int = 8748  # INBOX_ANNAHME_PORT
    # INBOX_ANNAHME_SCHLUESSEL: kann nur einliefern, nichts lesen; muss sich vom Schlüssel der Instanz unterscheiden
    annahme_schluessel: str = field(default="", repr=False)
    imessage_rueckblick_monate: int = 12  # INBOX_IMESSAGE_RUECKBLICK_MONATE: so weit zurück holt der iMac beim ersten Mal
    annahme_anfragen_je_minute: int = 60  # INBOX_ANNAHME_ANFRAGEN_JE_MINUTE: mehr Anfragen bekommen 429
    # INBOX_ANNAHME_STILLE_MINUTEN: Meldet sich der iMac so lange nicht, steht das Konto auf „gestört“ (Grund „still“).
    annahme_stille_minuten: int = 30

    # INBOX_ANTWORTFRIST_STUNDEN: Ist die letzte Nachricht einer Unterhaltung an mich älter, „wartet sie auf mich“.
    antwortfrist_stunden: int = 24
    # INBOX_WARTEZEIT_STUNDEN: Ist meine letzte Nachricht (mit Frage oder von Hand als wartend markiert) älter, „wartest du“.
    warte_stunden: int = 48
    # INBOX_OFFEN_TAGE: Ist die letzte Nachricht älter, gilt die Unterhaltung nicht mehr als offen (sie ist Geschichte).
    offen_tage: int = 90
    zeitzone: str = "Europe/Berlin"  # INBOX_ZEITZONE: Zeitzone der Instanz; in ihr gelten „heute“, „morgen“ und die Tagesgrenzen
    # INBOX_EIGENE_DOMAENEN: kommagetrennte Domänen der eigenen Firma; Adressen dort gelten in Meets und Today als eigen (#93).
    eigene_domaenen: tuple[str, ...] = ()
    # INBOX_BUCHUNGSTITEL: kommagetrennte Titelanfänge der Buchungslinks; solche Termine gelten in Meets immer als extern (#166).
    buchungstitel: tuple[str, ...] = ()
    # „Vom Gründerabend am 17. Nov.?“ an der Person (#700), alle kommagetrennt und klein: INBOX_VERANSTALTUNG_KALENDER Kurznamen
    # der Kalender, die zählen (leer: aus), INBOX_VERANSTALTUNG_AUSSCHLUSS Wörter, die einen Termin ausschließen, INBOX_VERANSTALTUNG_WOERTER
    # nur bei Bedarf: Wörter, von denen eines im Titel stehen muss (leer: jeder Titel).
    veranstaltung_woerter: tuple[str, ...] = ()
    veranstaltung_ausschluss: tuple[str, ...] = ()
    veranstaltung_kalender: tuple[str, ...] = ()

    # „Wer ist das?“ (#44): Die Suche läuft über `claude -p` (Abo, kein Schlüssel).
    claude_befehl: str = "claude"  # INBOX_CLAUDE_BEFEHL: Befehl oder Pfad von Claude Code; „aus“ schaltet die Suche ab
    claude_modell: str = "sonnet"  # INBOX_CLAUDE_MODELL
    claude_zeitlimit: int = 180  # INBOX_CLAUDE_ZEITLIMIT: so viele Sekunden darf eine Suche dauern (10 bis 900)


def _zahl(wert: str, von: int, bis: int) -> int | None:
    if wert.isascii() and wert.isdigit() and len(wert) <= 9 and von <= int(wert) <= bis:
        return int(wert)
    return None


def _smtp(angaben: dict) -> SmtpZugang | None:
    """SMTP-Zugang eines Postfachs; fehlen Benutzer oder Passwort, gelten die des IMAP-Zugangs."""
    ablegen = angaben["SMTP_ABLEGEN"].lower() or "auto"
    if ablegen not in SMTP_ABLEGEN:
        raise Fehler("postfach")
    if not angaben["SMTP_HOST"]:
        return None
    port = _zahl(angaben["SMTP_PORT"] or "465", 1, 65535)
    if port is None or not _HOST.fullmatch(angaben["SMTP_HOST"]):
        raise Fehler("postfach")
    passwort = angaben["SMTP_PASSWORT"] if angaben["SMTP_PASSWORT"].strip() else angaben["PASSWORT"]
    return SmtpZugang(host=angaben["SMTP_HOST"], port=port, benutzer=angaben["SMTP_BENUTZER"] or angaben["BENUTZER"], passwort=passwort,
                      ablegen=ablegen)


def _postfaecher(u) -> tuple[Postfach, ...]:
    ergebnis = []
    for kurzname in [k.strip() for k in u.get("INBOX_POSTFAECHER", "").split(",") if k.strip()]:
        try:
            regeln.kurzname_lesen(kurzname)
        except Fehler:
            raise Fehler("postfach_name") from None
        if kurzname in [p.kurzname for p in ergebnis]:
            raise Fehler("postfach_name")
        vorsatz = POSTFACH_VORSATZ + kurzname.upper().replace("-", "_") + "_"
        angaben = {name: u.get(vorsatz + name, "").strip() for name in POSTFACH_ANGABEN}
        angaben["PASSWORT"] = u.get(vorsatz + "PASSWORT", "")  # ein Passwort darf mit Leerzeichen enden
        angaben["SMTP_PASSWORT"] = u.get(vorsatz + "SMTP_PASSWORT", "")
        try:
            # Der Server ist ein Name oder eine Adresse, ohne „imaps://“ und ohne Port (der steht in _PORT).
            if not (angaben["BENUTZER"] and angaben["PASSWORT"].strip() and _HOST.fullmatch(angaben["HOST"])):
                raise Fehler("postfach")
            port = _zahl(angaben["PORT"] or "993", 1, 65535)
            if port is None:
                raise Fehler("postfach")
            adressen = tuple(dict.fromkeys(regeln.mailadresse_lesen(a) for a in angaben["ADRESSEN"].split(",") if a.strip()))
            bezeichnung = regeln.text_lesen(angaben["BEZEICHNUNG"] or kurzname, 80, "postfach", pflicht=True)
            gesendet = regeln.text_lesen(angaben["GESENDET"], 200, "postfach")
            smtp = _smtp(angaben)
        except Fehler:
            raise Fehler("postfach", postfach=kurzname) from None  # nennt das Postfach, nie eine seiner Angaben
        ergebnis.append(Postfach(kurzname=kurzname, host=angaben["HOST"], benutzer=angaben["BENUTZER"], passwort=angaben["PASSWORT"],
                                 port=port, adressen=adressen, bezeichnung=bezeichnung, gesendet=gesendet, smtp=smtp))
    return tuple(ergebnis)


KALENDER_VORSATZ = "INBOX_" + "KALENDER_"
KALENDER_ANGABEN = ("ART", "ADRESSE", "BENUTZER", "PASSWORT", "TITEL", "BEZEICHNUNG", "ZEITZONE", "CLIENT_ID", "CLIENT_GEHEIMNIS",
                    "ERNEUERUNG", "NOTIZ", "PARALLEL")
GOOGLE_ADRESSE = "https://www.googleapis.com/calendar/v3/calendars/primary/events"  # Hauptkalender über die Schnittstelle


def _kalender(u) -> tuple[Kalender, ...]:
    ergebnis = []
    for kurzname in [k.strip() for k in u.get("INBOX_KALENDER", "").split(",") if k.strip()]:
        try:
            regeln.kurzname_lesen(kurzname)
        except Fehler:
            raise Fehler("kalender_name") from None
        if kurzname in [k.kurzname for k in ergebnis]:
            raise Fehler("kalender_name")
        vorsatz = KALENDER_VORSATZ + kurzname.upper().replace("-", "_") + "_"
        a = {name: u.get(vorsatz + name, "").strip() for name in KALENDER_ANGABEN}
        a["PASSWORT"] = u.get(vorsatz + "PASSWORT", "")
        if a["ART"] == "google":
            a["ADRESSE"] = a["ADRESSE"] or GOOGLE_ADRESSE
            a["BENUTZER"] = a["PASSWORT"] = a["TITEL"] = ""
        else:
            a["CLIENT_ID"] = a["CLIENT_GEHEIMNIS"] = a["ERNEUERUNG"] = ""
        try:
            ziel = urlsplit(a["ADRESSE"])
            # Nur verschlüsselt; unverschlüsselt allein zum eigenen Rechner (Tests gegen einen Ersatz-Server).
            if a["ART"] not in ("caldav", "abo", "google") or not ziel.hostname or ziel.username or ziel.password or \
                    not (ziel.scheme == "https" or (ziel.scheme == "http" and ziel.hostname == "127.0.0.1")):
                raise Fehler("kalender")
            if a["ART"] == "caldav" and not (a["BENUTZER"] and a["PASSWORT"].strip() and a["TITEL"]):
                raise Fehler("kalender")
            if a["ART"] == "google" and not (a["CLIENT_ID"] and a["CLIENT_GEHEIMNIS"] and a["ERNEUERUNG"]):
                raise Fehler("kalender")
            bezeichnung = regeln.text_lesen(a["BEZEICHNUNG"] or kurzname, 80, "kalender", pflicht=True)
            zone = a["ZEITZONE"] or "UTC"
            if a["NOTIZ"].lower() not in ("", "ja", "nein") or a["PARALLEL"].lower() not in ("", "ja", "nein"):
                raise Fehler("kalender")
            if a["PARALLEL"].lower() == "ja" and a["ART"] != "google":
                raise Fehler("kalender")  # Parallel-Termine gibt es nur im Google-Kalender
            ZoneInfo(zone)
        except (Fehler, ValueError, KeyError, ZoneInfoNotFoundError, OSError):
            raise Fehler("kalender", kalender=kurzname) from None  # nennt den Kalender, nie eine seiner Angaben
        ergebnis.append(Kalender(kurzname, a["ART"], a["ADRESSE"], a["BENUTZER"], a["PASSWORT"], a["TITEL"], bezeichnung, zone,
                                 a["CLIENT_ID"], a["CLIENT_GEHEIMNIS"], a["ERNEUERUNG"], a["NOTIZ"].lower() == "ja", a["PARALLEL"].lower() == "ja"))
    return tuple(ergebnis)


def _annahme(u, schluessel: str) -> dict:
    """Einstellungen der iMessage-Annahme; ein zu kurzer Schlüssel oder derselbe wie der der Instanz verhindert den Start."""
    vorgabe = Einstellungen()
    annahme_schluessel = u.get("INBOX_ANNAHME_SCHLUESSEL", "")
    if annahme_schluessel and (len(annahme_schluessel) < SCHLUESSEL_MINDESTENS or annahme_schluessel == schluessel):
        raise Fehler("annahme_schluessel")  # nennt den Schlüssel nie
    port = _zahl(u.get("INBOX_ANNAHME_PORT", "") or str(vorgabe.annahme_port), 1, 65535)
    if port is None:
        raise Fehler("port")
    monate = _zahl(u.get("INBOX_IMESSAGE_RUECKBLICK_MONATE", "") or str(vorgabe.imessage_rueckblick_monate), 1, 600)
    je_minute = _zahl(u.get("INBOX_ANNAHME_ANFRAGEN_JE_MINUTE", "") or str(vorgabe.annahme_anfragen_je_minute), 1, 100_000)
    stille = _zahl(u.get("INBOX_ANNAHME_STILLE_MINUTEN", "") or str(vorgabe.annahme_stille_minuten), 1, 10_080)
    if monate is None or je_minute is None or stille is None:
        raise Fehler("annahme")
    return {"annahme_host": u.get("INBOX_ANNAHME_HOST", "").strip(), "annahme_port": port, "annahme_schluessel": annahme_schluessel,
            "imessage_rueckblick_monate": monate, "annahme_anfragen_je_minute": je_minute,
            "annahme_stille_minuten": stille}


def _claude(u) -> dict:
    """Einstellungen der Suche über `claude -p`; ungültige Werte verhindern den Start, der Fehler nennt den Wert nie."""
    vorgabe = Einstellungen()
    befehl = u.get("INBOX_CLAUDE_BEFEHL", "") or vorgabe.claude_befehl
    if any(z.isspace() or not z.isprintable() for z in befehl):
        raise Fehler("claude_befehl")
    modell = u.get("INBOX_CLAUDE_MODELL", "") or vorgabe.claude_modell
    if len(modell) > 100 or not _MODELL.fullmatch(modell):
        raise Fehler("claude_modell")
    zeitlimit = _zahl(u.get("INBOX_CLAUDE_ZEITLIMIT", "") or str(vorgabe.claude_zeitlimit), 10, 900)
    if zeitlimit is None:
        raise Fehler("claude_zeitlimit")
    return {"claude_befehl": befehl, "claude_modell": modell, "claude_zeitlimit": zeitlimit}


def _eigene_domaenen(u) -> tuple[str, ...]:
    """Domänen klein geschrieben; eine Angabe mit Leerzeichen oder „@“, ohne Punkt oder zu lang verhindert den Start."""
    domaenen = tuple(d.strip().lower() for d in u.get("INBOX_EIGENE_DOMAENEN", "").split(",") if d.strip())
    for d in domaenen:
        if len(d) > 253 or "." not in d.strip(".") or any(z.isspace() or z == "@" for z in d):
            raise Fehler("eigene_domaenen")
    return domaenen


def _liste(u, name: str) -> tuple[str, ...]:
    """Kommagetrennte Einträge klein geschrieben, ohne Leerzeichen am Rand und ohne leere; ein zu langer verhindert den Start."""
    eintraege = tuple(e.strip().lower() for e in u.get(name, "").split(",") if e.strip())
    if any(len(e) > 200 for e in eintraege):
        raise Fehler(name.removeprefix("INBOX_").lower())
    return eintraege


def _buchungstitel(u) -> tuple[str, ...]:
    """Titelanfänge klein geschrieben, ohne Leerzeichen am Rand und ohne leere Einträge; ein zu langer verhindert den Start."""
    anfaenge = tuple(b.strip().lower() for b in u.get("INBOX_BUCHUNGSTITEL", "").split(",") if b.strip())
    if any(len(b) > 200 for b in anfaenge):
        raise Fehler("buchungstitel")
    return anfaenge


def laden(umgebung=None) -> Einstellungen:
    u = os.environ if umgebung is None else umgebung
    vorgabe = Einstellungen()
    schluessel = u.get("INBOX_SCHLUESSEL", "")
    if schluessel and len(schluessel) < SCHLUESSEL_MINDESTENS:
        raise Fehler("schluessel_kurz", zeichen=SCHLUESSEL_MINDESTENS)
    vorwahl = u.get("INBOX_LANDESVORWAHL", "") or vorgabe.landesvorwahl
    if not (vorwahl.isascii() and vorwahl.isdigit() and 1 <= len(vorwahl) <= 3 and vorwahl[0] != "0"):
        raise Fehler("landesvorwahl")
    roh_port = u.get("INBOX_PORT", "") or str(vorgabe.port)
    if not (roh_port.isascii() and roh_port.isdigit() and len(roh_port) <= 5 and 1 <= int(roh_port) <= 65535):
        raise Fehler("port")
    port = int(roh_port)
    frist = _zahl(u.get("INBOX_ANTWORTFRIST_STUNDEN", "") or str(vorgabe.antwortfrist_stunden), 1, 8760)
    if frist is None:
        raise Fehler("antwortfrist")
    warte_stunden = _zahl(u.get("INBOX_WARTEZEIT_STUNDEN", "") or str(vorgabe.warte_stunden), 1, 8760)
    if warte_stunden is None:
        raise Fehler("wartezeit")
    offen_tage = _zahl(u.get("INBOX_OFFEN_TAGE", "") or str(vorgabe.offen_tage), 1, 3650)
    if offen_tage is None:
        raise Fehler("offen_tage")
    zeitzone = u.get("INBOX_ZEITZONE", "") or vorgabe.zeitzone
    try:
        ZoneInfo(zeitzone)
    except (ZoneInfoNotFoundError, ValueError, OSError):
        raise Fehler("zeitzone") from None
    rueckblick = _zahl(u.get("INBOX_MAIL_RUECKBLICK", "") or str(vorgabe.mail_rueckblick), 1, 600)
    if rueckblick is None:
        raise Fehler("mail_rueckblick")
    takt = _zahl(u.get("INBOX_MAIL_TAKT", "") or str(vorgabe.mail_takt), 10, 86400)
    if takt is None:
        raise Fehler("mail_takt")
    kalender_rueckblick = _zahl(u.get("INBOX_KALENDER_RUECKBLICK", "") or str(vorgabe.kalender_rueckblick), 1, 120)
    kalender_vorschau = _zahl(u.get("INBOX_KALENDER_VORSCHAU", "") or str(vorgabe.kalender_vorschau), 1, 60)
    kalender_takt = _zahl(u.get("INBOX_KALENDER_TAKT", "") or str(vorgabe.kalender_takt), 60, 86400)
    if None in (kalender_rueckblick, kalender_vorschau, kalender_takt):
        raise Fehler("kalender_einstellung")
    linkedin_takt = _zahl(u.get("INBOX_LINKEDIN_TAKT", "") or str(vorgabe.linkedin_takt), 60, 86400)
    if linkedin_takt is None:
        raise Fehler("linkedin_takt")
    linkedin_rueckblick = _zahl(u.get("INBOX_LINKEDIN_RUECKBLICK", "") or str(vorgabe.linkedin_rueckblick), 1, 600)
    if linkedin_rueckblick is None:
        raise Fehler("linkedin_rueckblick")
    beeper_takt = _zahl(u.get("INBOX_BEEPER_TAKT", "") or str(vorgabe.beeper_takt), 60, 86400)
    beeper_rueckblick = _zahl(u.get("INBOX_BEEPER_RUECKBLICK", "") or str(vorgabe.beeper_rueckblick), 1, 600)
    beeper_netze = tuple(dict.fromkeys(n.strip().lower() for n in u.get("INBOX_BEEPER_NETZE", "").split(",") if n.strip())) or vorgabe.beeper_netze
    if None in (beeper_takt, beeper_rueckblick) or not set(beeper_netze) <= {"signal", "whatsapp", "linkedin"} \
            or "linkedin" in beeper_netze and not u.get("INBOX_LINKEDIN_TOKEN", "").strip():  # LinkedIn nur als Ergänzung des amtlichen Abrufs (#8)
        raise Fehler("beeper_einstellung")
    annahme = _annahme(u, schluessel)
    return Einstellungen(
        daten=u.get("INBOX_DATEN", "") or vorgabe.daten,
        host=u.get("INBOX_HOST", "") or vorgabe.host,
        port=port,
        adresse=u.get("INBOX_ADRESSE", "").rstrip("/"),
        schluessel=schluessel,
        landesvorwahl=vorwahl,
        antwortfrist_stunden=frist,
        warte_stunden=warte_stunden,
        offen_tage=offen_tage,
        zeitzone=zeitzone, eigene_domaenen=_eigene_domaenen(u), buchungstitel=_buchungstitel(u),
        veranstaltung_woerter=_liste(u, "INBOX_VERANSTALTUNG_WOERTER"), veranstaltung_ausschluss=_liste(u, "INBOX_VERANSTALTUNG_AUSSCHLUSS"),
        veranstaltung_kalender=_liste(u, "INBOX_VERANSTALTUNG_KALENDER"),
        postfaecher=_postfaecher(u),
        mail_rueckblick=rueckblick,
        mail_takt=takt,
        kalender=_kalender(u), kalender_rueckblick=kalender_rueckblick, kalender_vorschau=kalender_vorschau, kalender_takt=kalender_takt,
        linkedin_token=u.get("INBOX_LINKEDIN_TOKEN", "").strip(), linkedin_takt=linkedin_takt, linkedin_rueckblick=linkedin_rueckblick,
        beeper_token=u.get("INBOX_BEEPER_TOKEN", "").strip(), beeper_netze=beeper_netze, beeper_takt=beeper_takt,
        beeper_rueckblick=beeper_rueckblick,
        **annahme, **_claude(u),
    )
