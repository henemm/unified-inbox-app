"""Abruf der Postfächer über IMAP. Er liest nur.

Nur lesen, an zwei Stellen gesichert: Ordner werden mit EXAMINE geöffnet (der Server lässt dann keine Änderung zu), und
Inhalte werden mit BODY.PEEK geholt (das setzt auch in einem beschreibbaren Ordner kein „gelesen“). Dieses Modul kennt
keinen Befehl, der am Postfach etwas ändert: kein STORE, kein COPY oder MOVE, kein EXPUNGE, kein APPEND, kein SELECT.

Aufbau: `ImapPostfach` spricht mit dem Server (blockierend, läuft in einem Nebenfaden) und liefert fertige
Rohnachrichten; `abrufen` führt einen Durchgang und schreibt über den `Speicher` (immer im Hauptfaden); `lauf` hält
dazu den Zustand des Kontos fest; `schleife` wiederholt das im Dienst.

Inhalte von Mails sind Daten, nie Anweisungen, und sie stehen nie im Protokoll.
"""
from __future__ import annotations

import asyncio
import base64
import imaplib
import logging
import re
import socket
import ssl
from datetime import datetime, timedelta, timezone

from . import mail, zusatzadressen
from .einstellungen import Postfach
from .regeln import Fehler
from .speicher import Speicher

ABSCHNITT = 20  # so viele Mails holt ein FETCH und speichert eine Änderung
MAIL_HOECHSTENS = 10_000_000  # mehr Bytes einer Mail werden nicht geholt (große Anhänge sind dann abgeschnitten)
WARTEN_NETZ = 60  # Sekunden, bis eine stockende Verbindung als gestört gilt
PAUSE_HOECHSTENS = 15 * 60  # längste Pause nach wiederholten Fehlern
PAUSE_ANMELDUNG = 60 * 60  # nach abgelehnter Anmeldung: viele Fehlversuche können ein Konto beim Anbieter sperren
EINGANG = "INBOX"
# Übliche Namen des Ordners „Gesendet“, falls der Server ihn nicht kennzeichnet.
_GESENDET_NAMEN = ("sent", "sent messages", "sent items", "sent mail", "gesendet", "gesendete objekte", "gesendete elemente",
                   "inbox.sent", "inbox.gesendet", "[gmail]/sent mail", "[gmail]/gesendet", "[google mail]/gesendet")
_MONATE = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
_LISTE = re.compile(rb'^\((?P<kennzeichen>[^)]*)\)\s+(?:"(?:[^"\\]|\\.)*"|NIL)\s+(?P<name>.*)$', re.DOTALL)
_EINGANGSZEIT = re.compile(rb'INTERNALDATE "\s?(\d{1,2})-([A-Za-z]{3})-(\d{4}) (\d\d):(\d\d):(\d\d) ([+-])(\d\d)(\d\d)"')
_NUMMER = re.compile(rb"\bUID (\d+)")
_LOG = logging.getLogger("inbox.abruf")


class Gestoert(Exception):
    """Der Abruf ist gescheitert; `grund` ist einer aus `regeln.ZUSTAND_GRUENDE`."""

    def __init__(self, grund: str):
        super().__init__(grund)
        self.grund = grund


def ordnername_kodieren(name: str) -> str:
    """Ordnername in der Schreibweise von IMAP (abgewandeltes UTF-7): „Entwürfe“ wird zu „Entw&APw-rfe“."""
    teile, fremd = [], ""

    def leeren():
        nonlocal fremd
        if fremd:
            teile.append("&" + base64.b64encode(fremd.encode("utf-16-be")).decode().rstrip("=").replace("/", ",") + "-")
            fremd = ""

    for zeichen in name:
        if " " <= zeichen <= "~":
            leeren()
            teile.append("&-" if zeichen == "&" else zeichen)
        else:
            fremd += zeichen
    leeren()
    return "".join(teile)


def _in_anfuehrung(name: str) -> str:
    return '"' + name.replace("\\", "\\\\").replace('"', '\\"') + '"'


def seit_datum(jetzt: datetime, monate: int) -> str:
    """Stichtag des Rückblicks in der Schreibweise von IMAP (`2-Dec-2024`): so viele Monate zurück und einen Tag mehr,
    weil der Server in seiner eigenen Zeitzone rechnet."""
    jahr, monat = divmod(jetzt.year * 12 + jetzt.month - 1 - monate, 12)
    tag = min(jetzt.day, 28)
    stichtag = datetime(jahr, monat + 1, tag, tzinfo=timezone.utc) - timedelta(days=1)
    return f"{stichtag.day}-{_MONATE[stichtag.month - 1]}-{stichtag.year:04d}"


def _verbinden(zugang: Postfach):
    """Verbindung zum Server, immer verschlüsselt und mit geprüftem Zertifikat."""
    return imaplib.IMAP4_SSL(zugang.host, zugang.port, ssl_context=ssl.create_default_context(), timeout=WARTEN_NETZ)


class ImapPostfach:
    """Ein Postfach am Server, nur lesend. Jede Methode blockiert; `abrufen` ruft sie in einem Nebenfaden auf."""

    def __init__(self, zugang: Postfach, verbinden=None):
        self.zugang = zugang
        self._verbinden = verbinden or _verbinden
        self.imap = None
        self.beendet = False  # gesetzt von `trennen`: ein Verbindungsaufbau, der noch läuft, meldet sich nicht mehr an

    # Fehler des Netzes und des Servers werden zu `Gestoert`; ihr Text (er kann Namen von Ordnern oder Konten enthalten)
    # geht nicht weiter.
    def _befehl(self, grund: str, aufruf, *angaben):
        try:
            art, daten = aufruf(*angaben)
        except imaplib.IMAP4.abort:
            raise Gestoert("verbindung") from None
        except imaplib.IMAP4.error:
            raise Gestoert(grund) from None
        except (OSError, EOFError):
            raise Gestoert("verbindung") from None
        if art != "OK":
            raise Gestoert(grund)
        return daten

    def anmelden(self) -> None:
        try:
            imap = self._verbinden(self.zugang)
        except (OSError, EOFError, imaplib.IMAP4.error):
            raise Gestoert("verbindung") from None
        if self.beendet:  # der Dienst endet gerade
            try:
                imap.shutdown()
            except Exception:  # noqa: BLE001
                pass
            raise Gestoert("verbindung")
        self.imap = imap
        try:
            self._befehl("anmeldung", self.imap.login, self.zugang.benutzer, self.zugang.passwort)
        except UnicodeError:  # Zeichen im Anmeldenamen oder Passwort, die der Server so nicht annimmt
            raise Gestoert("anmeldung") from None

    def ordner_gesendet(self) -> str | None:
        """Name des Ordners „Gesendet“, wie der Server ihn schreibt: aus den Einstellungen, sonst am Kennzeichen
        `\\Sent`, sonst an einem üblichen Namen. Nichts, wenn er sich nicht findet."""
        namen, gekennzeichnet = [], None
        for zeile in self._befehl("antwort", self.imap.list):
            if isinstance(zeile, tuple):  # Name als eigener Block hinter der Zeile
                kopf, name = zeile[0], zeile[1]
            elif isinstance(zeile, bytes):
                kopf, name = zeile, None
            else:
                continue
            treffer = _LISTE.match(kopf)
            if not treffer:
                continue
            if name is None:
                name = treffer.group("name").strip()
                if name.startswith(b'"') and name.endswith(b'"') and len(name) >= 2:
                    name = re.sub(rb"\\(.)", rb"\1", name[1:-1])
            name = name.decode("ascii", "replace")
            kennzeichen = treffer.group("kennzeichen").decode("ascii", "replace").lower().split()
            if "\\noselect" in kennzeichen:
                continue
            namen.append(name)
            if "\\sent" in kennzeichen and gekennzeichnet is None:
                gekennzeichnet = name
        if self.zugang.gesendet:
            gewuenscht = ordnername_kodieren(self.zugang.gesendet)
            return gewuenscht if gewuenscht in namen else None
        if gekennzeichnet:
            return gekennzeichnet
        for ueblich in _GESENDET_NAMEN:
            for name in namen:
                if name.lower() == ueblich:
                    return name
        return None

    def oeffnen(self, ordner: str) -> tuple[int, int]:
        """Öffnet einen Ordner nur lesend (EXAMINE). Liefert seine Gültigkeits-Kennung und die höchste Nummer, die es
        in ihm bisher geben kann."""
        self._befehl("antwort", self.imap.select, _in_anfuehrung(ordner), True)
        try:
            gueltigkeit = int(self.imap.response("UIDVALIDITY")[1][0])
        except (TypeError, ValueError, IndexError):
            raise Gestoert("antwort") from None
        try:
            hoechste = int(self.imap.response("UIDNEXT")[1][0]) - 1
        except (TypeError, ValueError, IndexError):  # der Server nennt die nächste Nummer nicht: selbst nachsehen
            hoechste = max(self.nummern(0, None), default=0)
        return gueltigkeit, hoechste

    def nummern(self, nach: int, seit: str | None) -> list[int]:
        """Nummern (UID) der Mails im offenen Ordner oberhalb von `nach`, aufsteigend; mit `seit` nur ab dem Stichtag."""
        kriterien = [f"UID {nach + 1}:*"] + ([f"SINCE {seit}"] if seit else [])
        daten = self._befehl("antwort", self.imap.uid, "SEARCH", *kriterien)
        try:
            nummern = {int(n) for block in daten if isinstance(block, bytes) for n in block.split()}
        except ValueError:
            raise Gestoert("antwort") from None
        return sorted(n for n in nummern if n > nach)  # „n:*“ nennt immer auch die letzte Mail, selbst wenn sie älter ist

    def holen(self, ordner: str, gueltigkeit: int, nummern: list[int], gesendet: bool) -> list[dict]:
        """Holt die Mails mit diesen Nummern (ohne sie als gelesen zu markieren) und liest sie zu Rohnachrichten.
        Eine Mail, die es inzwischen nicht mehr gibt, fehlt einfach in der Antwort."""
        daten = self._befehl("antwort", self.imap.uid, "FETCH", ",".join(str(n) for n in nummern),
                             f"(UID INTERNALDATE BODY.PEEK[]<0.{MAIL_HOECHSTENS}>)")
        ergebnis, gewollt = {}, set(nummern)
        for stelle, block in enumerate(daten):
            if not (isinstance(block, tuple) and len(block) == 2 and isinstance(block[1], bytes)):
                continue
            # Nummer und Eingangszeit stehen vor dem Inhalt oder dahinter (im nächsten Stück der Antwort).
            rest = daten[stelle + 1] if stelle + 1 < len(daten) and isinstance(daten[stelle + 1], bytes) else b""
            kopf = block[0] + b" " + rest
            treffer = _NUMMER.search(kopf)
            if not treffer or int(treffer.group(1)) not in gewollt:
                continue
            nummer = int(treffer.group(1))
            roh = mail.lesen(block[1], _eingangszeit(kopf), f"imap:{ordner};{gueltigkeit};{nummer}", gesendet,
                             tuple(self.zugang.adressen))
            # Was im Eingang liegt, ist an mich, was auch immer als Absender darin steht: Der Absender einer Mail lässt
            # sich fälschen, auch auf eine eigene Adresse. „Von mir“ ist nur, was im Ordner „Gesendet“ liegt.
            roh.setdefault("richtung", "eingehend")
            ergebnis[nummer] = roh
        return [ergebnis[n] for n in sorted(ergebnis)]

    def abmelden(self) -> None:
        """Beendet die Verbindung, ohne den Ordner zu schließen (CLOSE würde in einem beschreibbaren Ordner aufräumen)."""
        imap, self.imap = self.imap, None
        if imap is None:
            return
        try:
            imap.logout()
        except Exception:  # noqa: BLE001 – die Verbindung ist ohnehin am Ende
            pass

    def trennen(self) -> None:
        """Kappt die Verbindung sofort, auch wenn ein Nebenfaden gerade auf Antwort wartet (beim Beenden des Dienstes)."""
        self.beendet = True
        imap, self.imap = self.imap, None
        if imap is None:
            return
        try:
            if getattr(imap, "sock", None) is not None:
                imap.sock.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        try:
            imap.shutdown()
        except Exception:  # noqa: BLE001
            pass


def _eingangszeit(kopf: bytes) -> datetime | None:
    treffer = _EINGANGSZEIT.search(kopf)
    if not treffer:
        return None
    tag, monat, jahr, stunde, minute, sekunde, vorzeichen, zs, zm = treffer.groups()
    try:
        if not 1971 <= int(jahr) <= 9000:  # unglaubwürdig; dann gilt, was im Kopf der Mail steht
            return None
        versatz = timedelta(hours=int(zs), minutes=int(zm)) * (1 if vorzeichen == b"+" else -1)
        return datetime(int(jahr), _MONATE.index(monat.decode().capitalize()) + 1, int(tag), int(stunde), int(minute), int(sekunde),
                        tzinfo=timezone(versatz))
    except (ValueError, OverflowError):
        return None


async def abrufen(speicher: Speicher, konto_id: int, zugang: Postfach, rueckblick: int = 24, verbinden=None,
                  jetzt: datetime | None = None, abschnitt: int = ABSCHNITT) -> dict:
    """Ein Durchgang für ein Postfach: Gesendet und Eingang, je Ordner alles oberhalb der Marke.

    Die Marke steht am Konto, je Ordner {ordner, gueltigkeit, nummer, rueckblick}: Name, Gültigkeits-Kennung des
    Servers, höchste abgeholte Nummer und ob der erste Abgleich (Rückblick) fertig ist. Sie rückt mit jedem Abschnitt in
    derselben Änderung weiter wie dessen Nachrichten; nach einem Abbruch geht es beim nächsten Mal genau dort weiter.
    Scheitert der Abruf, kommt `Gestoert`. Antwort: {aufgenommen, doppelt, gesendet_gefunden}.
    """
    speicher.texte_ersetzen(konto_id, mail.lesbar)  # Bestand aus der Zeit vor #410, danach ohne Wirkung
    postfach = ImapPostfach(zugang, verbinden)
    seit = seit_datum(jetzt or datetime.now(timezone.utc), rueckblick)
    ergebnis = {"aufgenommen": 0, "doppelt": 0, "gesendet_gefunden": True}
    stoerung = None
    try:
        await asyncio.to_thread(postfach.anmelden)
        gesendet = await asyncio.to_thread(postfach.ordner_gesendet)
        ergebnis["gesendet_gefunden"] = gesendet is not None
        # „Gesendet“ zuerst (#704): Eine Antwort über eine Liste lehnt der Eingang ab, außer meine Mail im Faden ist schon da.
        # Scheitert „Gesendet“, kommt der Eingang trotzdem; die Störung wird erst danach gemeldet.
        if gesendet is not None:
            try:
                await _ordner_abrufen(speicher, konto_id, postfach, "gesendet", gesendet, seit, abschnitt, ergebnis)
            except Exception as f:  # noqa: BLE001 – unten wieder ausgelöst
                stoerung = f
        await _ordner_abrufen(speicher, konto_id, postfach, "eingang", EINGANG, seit, abschnitt, ergebnis,
                              gesendet_fehlt=gesendet is None or stoerung is not None)
        if stoerung is not None:
            raise stoerung
        await asyncio.to_thread(postfach.abmelden)
    finally:
        postfach.trennen()
    return ergebnis


async def _ordner_abrufen(speicher: Speicher, konto_id: int, postfach: ImapPostfach, rolle: str, ordner: str, seit, abschnitt: int,
                          ergebnis: dict, gesendet_fehlt: bool = False) -> None:
    """Holt einen Ordner oberhalb seiner Marke und zählt in `ergebnis` mit. `gesendet_fehlt`: Meine Mails sind in diesem Durchgang
    nicht vollständig da; das steht dann an jeder Rohnachricht (#704)."""
    marke = speicher.konto_marke(konto_id)
    gueltigkeit, hoechste = await asyncio.to_thread(postfach.oeffnen, ordner)
    stand = marke.get(rolle)
    if not (isinstance(stand, dict) and stand.get("ordner") == ordner and stand.get("gueltigkeit") == gueltigkeit
            and isinstance(stand.get("nummer"), int)):
        # Erster Abruf, anderer Ordner oder neue Gültigkeits-Kennung (die Nummern gelten dann nicht mehr): von
        # vorn abgleichen. Was schon da ist, erkennt der Speicher an der Nachrichten-Kennung.
        stand = {"ordner": ordner, "gueltigkeit": gueltigkeit, "nummer": 0, "rueckblick": False}
    nummern = await asyncio.to_thread(postfach.nummern, stand["nummer"], None if stand.get("rueckblick") else seit)
    for anfang in range(0, len(nummern), abschnitt):
        teil = nummern[anfang:anfang + abschnitt]
        rohnachrichten = await asyncio.to_thread(postfach.holen, ordner, gueltigkeit, teil, rolle == "gesendet")
        if gesendet_fehlt:
            rohnachrichten = [{**roh, "gesendet_fehlt": True} for roh in rohnachrichten]
        stand = {**stand, "nummer": teil[-1]}
        marke = {**marke, rolle: stand}
        gespeichert = _speichern(speicher, konto_id, rohnachrichten, marke)
        ergebnis["aufgenommen"] += gespeichert["aufgenommen"]
        ergebnis["doppelt"] += gespeichert["doppelt"]
    if not stand.get("rueckblick"):
        # Der Rückblick ist fertig. Die Marke springt hinter alles, was es beim Öffnen gab: Ältere Mails als der
        # Stichtag werden auch später nicht geholt, alles Neue schon.
        stand = {**stand, "nummer": max(stand["nummer"], hoechste), "rueckblick": True}
    if marke.get(rolle) != stand:
        speicher.abschnitt_aufnehmen(konto_id, [], {**marke, rolle: stand})


def _speichern(speicher: Speicher, konto_id: int, rohnachrichten: list[dict], marke: dict) -> dict:
    """Speichert einen Abschnitt samt Marke. Lehnt der Speicher eine einzelne Nachricht ab, bleibt der Abruf nicht für
    immer an ihr hängen: Sie wird durch eine Nachricht ohne Inhalt ersetzt, die auf das Original verweist."""
    try:
        return speicher.abschnitt_aufnehmen(konto_id, rohnachrichten, marke)
    except Fehler:
        pass
    # Einzeln noch einmal. Bricht der Dienst hier ab, holt er den Abschnitt erneut; was schon da ist, zählt als doppelt.
    ergebnis = {"aufgenommen": 0, "doppelt": 0}
    for roh in rohnachrichten:
        original = str(roh.get("original", ""))
        try:
            einzeln = speicher.abschnitt_aufnehmen(konto_id, [roh])
        except Fehler:
            einzeln = speicher.abschnitt_aufnehmen(konto_id, [{
                "kennung": "nicht-lesbar:" + original[:900], "verweise": [], "unterhaltung": {"titel": "", "art": "direkt"},
                "zeit": datetime.now(timezone.utc), "original": original[:1000]}])
        ergebnis = {name: ergebnis[name] + einzeln[name] for name in ergebnis}
    speicher.abschnitt_aufnehmen(konto_id, [], marke)
    return ergebnis


async def lauf(speicher: Speicher, konto_id: int, zugang, abruf=None, **angaben) -> str:  # `abruf`: der Durchgang einer anderen Quelle
    """Ein Durchgang mit Buchführung: Danach steht das Konto auf „läuft“ oder auf „gestört“ mit Grund. Liefert den
    Grund der Störung oder einen leeren Text. Ein angehaltenes Konto wird nicht abgerufen."""
    if speicher.konto(konto_id)["zustand"] == "angehalten":
        return ""
    try:
        ergebnis = await (abruf or abrufen)(speicher, konto_id, zugang, **angaben)
        grund = "" if ergebnis["gesendet_gefunden"] else "ordner_gesendet"
    except Gestoert as f:
        grund = f.grund
    except asyncio.CancelledError:
        raise
    except Exception as f:  # noqa: BLE001 – hier endet jeder unerwartete Fehler eines Durchgangs
        # Ins Protokoll kommen nur das Konto und die Art des Fehlers, nie sein Text: Der könnte Inhalte enthalten.
        _LOG.error("Abruf %s: unerwarteter Fehler %s", zugang.kurzname, type(f).__name__)
        grund = "intern"
    vorher = speicher.konto(konto_id)
    if grund:
        speicher.konto_zustand_setzen(konto_id, "gestoert", grund)
        if (vorher["zustand"], vorher["zustand_grund"]) != ("gestoert", grund):
            _LOG.warning("Abruf %s: gestört (%s)", zugang.kurzname, grund)
    else:
        speicher.konto_zustand_setzen(konto_id, "laeuft")
        if vorher["zustand"] == "gestoert":
            _LOG.warning("Abruf %s: läuft wieder", zugang.kurzname)
    return grund


def pause_nach(grund: str, fehlversuche: int, takt: int) -> int:
    """Sekunden bis zum nächsten Durchgang: im Takt, solange alles läuft; nach Fehlern jedes Mal doppelt so lang."""
    if not grund or grund == "ordner_gesendet":  # der Eingang wird trotzdem abgeholt
        return takt
    hoechstens = PAUSE_ANMELDUNG if grund == "anmeldung" else PAUSE_HOECHSTENS
    return max(takt, min(hoechstens, takt * 2 ** min(fehlversuche, 10)))


async def schleife(speicher: Speicher, konto_id: int, zugang: Postfach, takt: int = 60, **angaben) -> None:
    """Ruft ein Postfach ab, bis der Dienst endet."""
    fehlversuche = 0
    while True:
        try:
            grund = await lauf(speicher, konto_id, zugang, **angaben)
        except Exception as f:  # noqa: BLE001 – die Schleife endet nie von selbst, sonst fehlte das Postfach stillschweigend
            _LOG.error("Abruf %s: unerwarteter Fehler %s", zugang.kurzname, type(f).__name__)
            grund = "intern"
        fehlversuche = fehlversuche + 1 if grund and grund != "ordner_gesendet" else 0
        await asyncio.sleep(pause_nach(grund, fehlversuche, takt))


def konto_einrichten(speicher: Speicher, zugang: Postfach) -> int:
    """Sorgt dafür, dass es zum Postfach aus den Einstellungen ein Konto gibt und seine Adressen als eigene gelten.
    Liefert die Nummer des Kontos. Zweimal dasselbe ändert nichts."""
    konto = next((k for k in speicher.konten() if k["kurzname"] == zugang.kurzname), None)
    if konto is None:
        konto = speicher.konto_anlegen({"kanal": "mail", "kurzname": zugang.kurzname, "bezeichnung": zugang.bezeichnung or zugang.kurzname})
    elif konto["kanal"] != "mail":
        raise Fehler("postfach", postfach=zugang.kurzname)
    for adresse in zugang.adressen:
        try:
            speicher.eigene_kennung_anlegen({"art": "mail", "wert": adresse})
        except Fehler:  # die Adresse gehört schon zu einer Person
            raise Fehler("postfach_adresse", postfach=zugang.kurzname) from None
    zusatzadressen.uebernehmen(speicher)  # was davor unter `name+etwas@…` gespeichert wurde (#368)
    return konto["id"]
