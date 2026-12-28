"""Programm auf dem iMac (Paket 10c, docs/specs/fast/imessage-programm.md): liest chat.db nur lesend und schiebt Neues
in Stapeln an die Annahme auf dem Server. Nur Standardbibliothek. Ins Protokoll kommen nur Art und Zahlen, nie Text,
Namen, Adressen, Schlüssel oder guid."""
from __future__ import annotations

import argparse
import base64
import http.client
import json
import logging
import os
import sqlite3
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

MARKE = "/annahme/imessage/marke"
STAPEL = "/annahme/imessage/stapel"
GRUPPEN = "/annahme/imessage/gruppen"
GRUPPEN_TAKT = 3600  # Sekunden zwischen zwei Gruppenlisten
GRUPPEN_JE_ANFRAGE = 100
STANDARD_DB = "~/Library/Messages/chat.db"
TAKT = 60  # Sekunden zwischen zwei Durchgängen
PAUSE_HOECHSTENS = 300
_APPLE = datetime(2001, 1, 1, tzinfo=timezone.utc)  # Beginn der Zeitrechnung in chat.db (Nanosekunden ab hier)
_LOG = logging.getLogger("imac.imessage_schieber")

_NACHRICHTEN = ("SELECT m.ROWID, m.guid, m.text, m.attributedBody, h.id, m.date, m.is_from_me, m.associated_message_type, "
                "c.chat_identifier, c.style, c.display_name, c.ROWID FROM message m "
                "LEFT JOIN handle h ON h.ROWID = m.handle_id "
                "LEFT JOIN chat c ON c.ROWID = (SELECT MIN(chat_id) FROM chat_message_join WHERE message_id = m.ROWID) "
                "WHERE m.ROWID > ? AND m.date >= ? ORDER BY m.ROWID LIMIT ?")
_BETEILIGTE = ("SELECT h.id FROM chat_handle_join j JOIN handle h ON h.ROWID = j.handle_id WHERE j.chat_id = ? "
               "ORDER BY h.ROWID")
_GRUPPEN = ("SELECT c.ROWID, c.chat_identifier, c.display_name, MAX(m.date) FROM chat c "
            "JOIN chat_message_join j ON j.chat_id = c.ROWID JOIN message m ON m.ROWID = j.message_id "
            "WHERE c.style = 43 GROUP BY c.ROWID HAVING MAX(m.date) >= ? ORDER BY c.ROWID")
_ANHAENGE = ("SELECT a.transfer_name, a.mime_type, a.total_bytes FROM message_attachment_join j "
             "JOIN attachment a ON a.ROWID = j.attachment_id WHERE j.message_id = ? ORDER BY a.ROWID")


class Abbruch(Exception):
    """Der Durchgang endet ohne Pause; der nächste versucht es wieder."""


def _ns(zeit: datetime) -> int:
    """Zeitpunkt im Format von chat.db (Nanosekunden ab 2001)."""
    return int((zeit - _APPLE).total_seconds()) * 1_000_000_000


def _groesse(zeile: dict) -> int:
    return len(json.dumps(zeile)) + 2


class Schieber:
    def __init__(self, db_pfad, url, schluessel, *, stapel_max=200, bytes_max=200 * 1024, pause=time.sleep,
                 post=None, jetzt=None):
        self.db_pfad, self.url, self.schluessel = str(db_pfad), url.rstrip("/"), schluessel
        self.stapel_max, self.bytes_max, self.pause = stapel_max, bytes_max, pause
        self.post = post or self._http
        self.jetzt = jetzt or (lambda: datetime.now(timezone.utc))
        self.stand: int | None = None  # höchste rowid, die der Server bestätigt hat (oder die übersprungen wurde)
        self.ab = 0                    # früheste Zeit (chat.db-Format), ab der gelesen wird
        self.gruppen_ab = 0            # Rückblick-Grenze für die Gruppenliste (chat.db-Format)
        self.gruppen_faellig: datetime | None = None  # nächste Gruppenliste; leer: gleich

    # ---- Netz ----------------------------------------------------------------------------------------------------

    def _http(self, pfad, daten):
        """GET (daten ist None) oder POST; liefert (Status, Antwort als Wörterbuch)."""
        roh = None if daten is None else json.dumps(daten).encode()
        anfrage = urllib.request.Request(self.url + pfad, data=roh, headers={
            "Authorization": "Bearer " + self.schluessel, "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(anfrage, timeout=30) as antwort:
                status, koerper = antwort.status, antwort.read()
        except urllib.error.HTTPError as f:
            status, koerper = f.code, b""
            f.close()
        try:
            antwort_daten = json.loads(koerper) if koerper else {}
        except ValueError:
            antwort_daten = {}
        return status, antwort_daten if isinstance(antwort_daten, dict) else {}

    def _anfragen(self, pfad, daten):
        """Wiederholt bei Netzfehler, 429 und 5xx mit wachsender Pause; 401/403 beenden den Durchgang."""
        versuch = 0
        while True:
            try:
                status, antwort = self.post(pfad, daten)
            except (OSError, http.client.HTTPException) as f:
                art = "Netz (%s)" % type(f).__name__
            else:
                if status in (401, 403):
                    raise Abbruch("Anmeldung abgelehnt (Status %d)" % status)
                if status != 429 and status < 500:
                    return status, antwort
                art = "Status %d" % status
            warten = min(2 ** versuch, PAUSE_HOECHSTENS)
            _LOG.warning("Fehler: %s, Wiederholung in %d s", art, warten)
            self.pause(warten)
            versuch += 1

    # ---- Lesen ---------------------------------------------------------------------------------------------------

    def _oeffnen(self) -> sqlite3.Connection:
        return sqlite3.connect("file:" + urllib.parse.quote(os.path.abspath(self.db_pfad)) + "?mode=ro", uri=True)

    def _abgleichen(self, db):
        """Start: ab der Marke des Servers, wenn die guid lokal zur rowid passt, sonst ab der Rückblick-Grenze."""
        status, antwort = self._anfragen(MARKE, None)
        if status != 200:
            raise Abbruch("Marke nicht lesbar (Status %d)" % status)
        marke = antwort.get("marke") if isinstance(antwort.get("marke"), dict) else {}
        try:
            grenze = datetime.fromisoformat(antwort["rueckblick_ab"])
            grenze = grenze if grenze.tzinfo else grenze.replace(tzinfo=timezone.utc)
        except (KeyError, TypeError, ValueError):
            grenze = self.jetzt() - timedelta(days=365)
        self.gruppen_ab = _ns(grenze)
        if isinstance(marke.get("rowid"), int) and isinstance(marke.get("guid"), str):
            zeile = db.execute("SELECT guid FROM message WHERE ROWID = ?", (marke["rowid"],)).fetchone()
            if zeile and zeile[0] == marke["guid"]:
                self.stand, self.ab = marke["rowid"], 0
                _LOG.info("Abgleich: Marke passt (rowid %d)", self.stand)
                return
        self.stand, self.ab = 0, _ns(grenze)
        _LOG.info("Abgleich: Beginn bei der Rückblick-Grenze")

    def _zeile(self, db, m) -> dict:
        rowid, guid, text, roh, handle, datum, von_mir, typ, chat, stil, titel, chat_id = m
        beteiligte = [r[0] for r in db.execute(_BETEILIGTE, (chat_id,))] if chat_id is not None else []
        anhaenge = [{"name": n, "mime_type": a, "total_bytes": g} for n, a, g in db.execute(_ANHAENGE, (rowid,))]
        return {"rowid": rowid, "guid": guid, "chat_identifier": chat, "style": stil, "display_name": titel or "",
                "participants": beteiligte, "handle": handle, "is_from_me": von_mir, "date": datum, "text": text,
                "attributedBody": None if roh is None else base64.b64encode(bytes(roh)).decode(),
                "is_reaction": 2000 <= (typ or 0) <= 3999, "attachments": anhaenge}

    def _stapel_lesen(self, db) -> list[dict]:
        """Die nächsten Zeilen nach dem Lesestand, aufsteigend, höchstens stapel_max und rund bytes_max."""
        zeilen, summe = [], 0
        for m in db.execute(_NACHRICHTEN, (self.stand, self.ab, self.stapel_max)).fetchall():
            zeile = self._zeile(db, m)
            if _groesse(zeile) > self.bytes_max:  # übergroß: ohne Text und ohne attributedBody
                zeile["text"] = zeile["attributedBody"] = None
            if zeilen and summe + _groesse(zeile) > self.bytes_max:
                break
            zeilen.append(zeile)
            summe += _groesse(zeile)
        return zeilen

    # ---- Senden --------------------------------------------------------------------------------------------------

    def _senden(self, zeilen: list[dict]) -> int:
        """Schickt den Stapel; bei 400/413 halbiert, eine einzelne abgelehnte Zeile wird übersprungen. Liefert die Zahl
        der bestätigten Zeilen."""
        status, antwort = self._anfragen(STAPEL, {"nachrichten": zeilen})
        if status == 200:
            if zeilen:  # bis zur letzten Zeile dieses Stapels, nicht bis zur Marke der Antwort
                self.stand = max(self.stand, zeilen[-1]["rowid"])
            _LOG.info("Stapel bestätigt: %d Zeilen", len(zeilen))
            return len(zeilen)
        if status not in (400, 413):
            raise Abbruch("Stapel abgelehnt (Status %d)" % status)
        if len(zeilen) == 1:
            self.stand = max(self.stand, zeilen[0]["rowid"])
            _LOG.warning("Einzelne Zeile abgelehnt (Status %d), übersprungen", status)
            return 0
        _LOG.warning("Stapel von %d Zeilen abgelehnt (Status %d), halbiert", len(zeilen), status)
        mitte = len(zeilen) // 2
        return self._senden(zeilen[:mitte]) + self._senden(zeilen[mitte:])

    def _gruppen_senden(self, db) -> None:
        """Nach dem Start und dann stündlich die Liste der Gruppen mit Aktivität seit der Rückblick-Grenze: Kennung, Titel,
        Teilnehmer und Zeit der letzten Nachricht, nie Text (#404). So kennt der Server ihre Mitglieder, auch wenn dort lange
        nichts geschrieben wurde. Eine Annahme ohne diesen Weg (älterer Server) stört die Nachrichten nicht."""
        jetzt = self.jetzt()
        if self.gruppen_faellig is not None and jetzt < self.gruppen_faellig:
            return
        self.gruppen_faellig = jetzt + timedelta(seconds=GRUPPEN_TAKT)
        gruppen = [{"chat_identifier": kennung, "display_name": titel or "", "date": datum,
                    "participants": [r[0] for r in db.execute(_BETEILIGTE, (chat_id,))]}
                   for chat_id, kennung, titel, datum in db.execute(_GRUPPEN, (self.gruppen_ab,)).fetchall()]
        try:
            gesendet = sum(self._gruppen_teil(gruppen[anfang:anfang + GRUPPEN_JE_ANFRAGE])
                           for anfang in range(0, len(gruppen), GRUPPEN_JE_ANFRAGE))
        except Abbruch:  # ein älterer Server kennt den Weg nicht und antwortet mit seiner Auffang-Antwort
            _LOG.warning("Gruppenliste nicht angenommen (älterer Server?)")
            return
        _LOG.info("Gruppenliste gesendet: %d von %d Gruppen", gesendet, len(gruppen))

    def _gruppen_teil(self, gruppen: list) -> int:
        """Sendet einen Teil der Gruppenliste; ist er dem Server zu groß, in zwei Hälften. Liefert die Zahl angenommener Gruppen."""
        status, _ = self._anfragen(GRUPPEN, {"gruppen": gruppen})
        if status == 200:
            return len(gruppen)
        if status == 413 and len(gruppen) > 1:
            mitte = len(gruppen) // 2
            return self._gruppen_teil(gruppen[:mitte]) + self._gruppen_teil(gruppen[mitte:])
        _LOG.warning("Gruppenliste nicht angenommen (Status %d, %d Gruppen)", status, len(gruppen))
        return 0

    def durchgang(self) -> int:
        """Ein Durchgang; liefert die Zahl gesendeter Zeilen, bei Störung 0, und stürzt nie ab."""
        try:
            return self._durchgang()
        except Abbruch as f:
            _LOG.warning("Durchgang beendet: %s", f)
        except sqlite3.Error as f:
            _LOG.warning("Datenbank nicht lesbar (%s)", type(f).__name__)
        except Exception as f:  # noqa: BLE001 – nur die Art des Fehlers, nie sein Text
            _LOG.error("Durchgang beendet: Fehler (%s)", type(f).__name__)
        return 0

    def _durchgang(self) -> int:
        db = self._oeffnen()
        try:
            if self.stand is None:
                self._abgleichen(db)
            gesamt = 0
            while True:
                zeilen = self._stapel_lesen(db)
                if not zeilen:
                    break
                gesamt += self._senden(zeilen)
            if gesamt == 0:  # Lebenszeichen: ein leerer Stapel
                self._senden([])
            self._gruppen_senden(db)
            return gesamt
        finally:
            db.close()


def haupt(umgebung=None) -> int:
    umgebung = os.environ if umgebung is None else umgebung
    parser = argparse.ArgumentParser(description="Schiebt iMessage-Nachrichten an die Annahme.")
    parser.add_argument("--einmal", action="store_true", help="nur einen Durchgang machen")
    argumente = parser.parse_args(sys.argv[1:])
    fehlend = [n for n in ("INBOX_ANNAHME_URL", "INBOX_ANNAHME_SCHLUESSEL") if not umgebung.get(n)]
    if fehlend:
        print("Es fehlt in der Umgebung: " + ", ".join(fehlend), file=sys.stderr)
        return 2
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    db = umgebung.get("IMESSAGE_DB") or os.path.expanduser(STANDARD_DB)
    schieber = Schieber(db, umgebung["INBOX_ANNAHME_URL"], umgebung["INBOX_ANNAHME_SCHLUESSEL"])
    try:
        while True:
            schieber.durchgang()
            if argumente.einmal:
                return 0
            time.sleep(TAKT)
    except KeyboardInterrupt:
        return 0


if __name__ == "__main__":
    sys.exit(haupt())
