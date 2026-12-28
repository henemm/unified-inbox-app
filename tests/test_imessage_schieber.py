"""Programm auf dem iMac (Paket 10c, docs/specs/fast/imessage-programm.md). Alle Daten sind erfunden.

Die erfundene chat.db wird im Test aufgebaut (Schema wie bei der echten Nachrichten-Datenbank). Gegenüber steht ein lokaler
Testserver aus der Standardbibliothek (eigener Thread, eigener Speicher im Arbeitsspeicher), der Marke und Stapel an die
echte Annahme (`annahme_imessage._einliefern`, `rueckblick_ab`) weitergibt und Fehler einspielen kann. Pausen werden mit
einer Ersatzfunktion gesammelt, nie echt gewartet.
"""
import base64
import hashlib
import json
import logging
import os
import queue
import sqlite3
import sys
import threading
import urllib.request
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

import beispiel
from imac import imessage_schieber
from imac.imessage_schieber import Schieber
from inbox import annahme_imessage
from inbox.speicher import Speicher
from test_annahme_imessage import attributed

SCHLUESSEL = "nur-fuer-tests-erfunden-annahme-0123456789abcd"
FALSCH = "nur-fuer-tests-erfunden-falsch-0123456789abcdef"
GEHEIM = "Geheimtext-Kirschbluete-4711"  # darf nie im Protokoll stehen
APPLE = datetime(2001, 1, 1, tzinfo=timezone.utc)
GRUPPE = "chat-gruppe-erfunden"

SCHEMA = """
CREATE TABLE handle (ROWID INTEGER PRIMARY KEY AUTOINCREMENT, id TEXT, service TEXT);
CREATE TABLE chat (ROWID INTEGER PRIMARY KEY AUTOINCREMENT, guid TEXT, style INTEGER, chat_identifier TEXT,
                   display_name TEXT, service_name TEXT);
CREATE TABLE message (ROWID INTEGER PRIMARY KEY AUTOINCREMENT, guid TEXT UNIQUE, text TEXT, attributedBody BLOB,
                      handle_id INTEGER DEFAULT 0, date INTEGER, is_from_me INTEGER DEFAULT 0,
                      associated_message_type INTEGER DEFAULT 0, service TEXT, date_edited INTEGER DEFAULT 0);
CREATE TABLE chat_message_join (chat_id INTEGER, message_id INTEGER, message_date INTEGER DEFAULT 0,
                                PRIMARY KEY (chat_id, message_id));
CREATE TABLE chat_handle_join (chat_id INTEGER, handle_id INTEGER, PRIMARY KEY (chat_id, handle_id));
CREATE TABLE attachment (ROWID INTEGER PRIMARY KEY AUTOINCREMENT, guid TEXT, filename TEXT, transfer_name TEXT,
                         mime_type TEXT, total_bytes INTEGER);
CREATE TABLE message_attachment_join (message_id INTEGER, attachment_id INTEGER);
"""


# ---- erfundene chat.db ----------------------------------------------------------------------------------------------

# Festgehaltene Uhr: Eingetragene und erwartete Zeit dürfen nicht über einen Sekundenwechsel auseinanderlaufen.
JETZT = datetime.now(timezone.utc).replace(microsecond=0)


def vor_tagen(tage: float) -> int:
    """Zeit im Format von chat.db (Nanosekunden ab 2001), ganze Sekunden, `tage` vor JETZT."""
    return int((JETZT - timedelta(days=tage) - APPLE).total_seconds()) * 1_000_000_000


def zeit_text(apple_ns: int) -> str:
    return (APPLE + timedelta(seconds=apple_ns // 1_000_000_000)).strftime("%Y-%m-%dT%H:%M:%SZ")


def guid_von(rowid: int) -> str:
    return f"GUID-ERFUNDEN-{rowid}"


class ChatDb:
    """Baut eine erfundene chat.db auf; jede Änderung wird sofort festgeschrieben und die Verbindung geschlossen."""

    def __init__(self, pfad):
        self.pfad = str(pfad)
        self._ausfuehren(lambda c: c.executescript(SCHEMA))
        self.einzel = self.chat(beispiel.IDA_TELEFON, 45, "", [beispiel.IDA_TELEFON])

    def _ausfuehren(self, fn):
        c = sqlite3.connect(self.pfad)
        try:
            ergebnis = fn(c)
            c.commit()
            return ergebnis
        finally:
            c.close()

    def chat(self, kennung, style, titel, teilnehmer) -> int:
        def tun(c):
            chat_id = c.execute("INSERT INTO chat (guid, style, chat_identifier, display_name, service_name) "
                                "VALUES (?, ?, ?, ?, 'iMessage')", ("chat;" + kennung, style, kennung, titel)).lastrowid
            for t in teilnehmer:
                zeile = c.execute("SELECT ROWID FROM handle WHERE id = ?", (t,)).fetchone()
                handle_id = zeile[0] if zeile else c.execute("INSERT INTO handle (id, service) VALUES (?, 'iMessage')", (t,)).lastrowid
                c.execute("INSERT INTO chat_handle_join VALUES (?, ?)", (chat_id, handle_id))
            return chat_id
        return self._ausfuehren(tun)

    def nachricht(self, rowid, text="Hallo, erfunden", *, chat=None, handle=beispiel.IDA_TELEFON, von_mir=0, tage=10,
                  roh=None, typ=0, anhaenge=()):
        """`roh`: Bytes für attributedBody; `anhaenge`: (Dateiname, Anzeigename, Art, Größe)."""
        def tun(c):
            datum = vor_tagen(tage) + rowid * 1_000_000_000 if tage is not None else 0  # je Zeile eine Sekunde später
            handle_id = 0
            if handle:
                zeile = c.execute("SELECT ROWID FROM handle WHERE id = ?", (handle,)).fetchone()
                handle_id = zeile[0] if zeile else c.execute("INSERT INTO handle (id, service) VALUES (?, 'iMessage')", (handle,)).lastrowid
            c.execute("INSERT INTO message (ROWID, guid, text, attributedBody, handle_id, date, is_from_me, "
                      "associated_message_type, service) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'iMessage')",
                      (rowid, guid_von(rowid), text, roh, handle_id, datum, von_mir, typ))
            c.execute("INSERT INTO chat_message_join VALUES (?, ?, ?)", (chat or self.einzel, rowid, datum))
            for datei, name, art, groesse in anhaenge:
                nummer = c.execute("INSERT INTO attachment (guid, filename, transfer_name, mime_type, total_bytes) "
                                   "VALUES (?, ?, ?, ?, ?)", (f"ANHANG-{rowid}-{name}", datei, name, art, groesse)).lastrowid
                c.execute("INSERT INTO message_attachment_join VALUES (?, ?)", (rowid, nummer))
            return datum
        return self._ausfuehren(tun)

    def viele(self, rowids, **mehr):
        for r in rowids:
            self.nachricht(r, **mehr)


@pytest.fixture
def db(tmp_path):
    return ChatDb(tmp_path / "chat.db")


# ---- lokaler Testserver mit der echten Annahme ----------------------------------------------------------------------

class Annahmeserver:
    """Eigener Thread, der den Speicher besitzt (sqlite verlangt den Thread des Anlegers); Zugriff des Tests über `fuehre`."""

    def __init__(self, schluessel=SCHLUESSEL):
        self.schluessel = schluessel
        self.versuche: list[list] = []      # Zeilen jeder Stapelanfrage mit gültigem Schlüssel, auch abgelehnte
        self.groessen: list[int] = []       # Größe des Körpers je Stapelanfrage
        self.angenommen: list[list] = []    # Zeilen der mit 200 bestätigten Stapel
        self.antworten: list[dict] = []     # Antworten dieser Stapel
        self.fehler: list = []              # Folge vorab: "netz" (Verbindung ohne Antwort) oder ein Statuscode je Stapelanfrage
        self.ablehnen = None                # Funktion(Zeilen) -> Statuscode oder None
        self.gruppenweg = True              # False: ein älterer Server ohne Gruppenliste (Auffang-Antwort 401)
        self.gruppen_grenze = None          # höchstens so viele Gruppen je Anfrage, sonst 413
        self.gruppenlisten: list[list] = [] # angenommene Gruppenlisten (#404)
        self.auftraege: queue.Queue = queue.Queue()
        self.beenden = threading.Event()
        bereit = threading.Event()
        self.thread = threading.Thread(target=self._lauf, args=(bereit,), daemon=True)
        self.thread.start()
        assert bereit.wait(10)
        self.url = f"http://127.0.0.1:{self.port}"

    def fuehre(self, fn):
        antwort: queue.Queue = queue.Queue()
        self.auftraege.put((fn, antwort))
        art, wert = antwort.get(timeout=10)
        if art == "fehler":
            raise wert
        return wert

    def stoppen(self):
        self.beenden.set()
        self.thread.join(10)

    def _lauf(self, bereit):
        speicher = Speicher(":memory:")
        konto = annahme_imessage.konto_einrichten(speicher)
        aussen = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def _antworten(self, status, daten):
                roh = json.dumps(daten).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(roh)))
                self.end_headers()
                self.wfile.write(roh)

            def _angemeldet(self):
                if self.headers.get("Authorization") == "Bearer " + aussen.schluessel:
                    return True
                self._antworten(401, {"fehler": "anmeldung"})
                return False

            def do_GET(self):
                if not self._angemeldet():
                    return
                if self.path != annahme_imessage.MARKE:
                    return self._antworten(404, {})
                self._antworten(200, {"marke": speicher.konto_marke(konto),
                                      "rueckblick_ab": annahme_imessage.rueckblick_ab(12).isoformat()})

            def do_POST(self):
                koerper = self.rfile.read(int(self.headers.get("Content-Length", 0)))
                if not self._angemeldet():
                    return
                if self.path == annahme_imessage.GRUPPEN and not aussen.gruppenweg:
                    return self._antworten(401, {})
                if self.path == annahme_imessage.GRUPPEN:
                    gruppen = json.loads(koerper)["gruppen"]
                    if aussen.gruppen_grenze is not None and len(gruppen) > aussen.gruppen_grenze:
                        return self._antworten(413, {})
                    aussen.gruppenlisten.append(gruppen)
                    return self._antworten(200, annahme_imessage.gruppen_einliefern(speicher, konto, gruppen))
                if self.path != annahme_imessage.STAPEL:
                    return self._antworten(404, {})
                zeilen = json.loads(koerper)["nachrichten"]
                aussen.versuche.append(zeilen)
                aussen.groessen.append(len(koerper))
                if aussen.fehler:
                    f = aussen.fehler.pop(0)
                    if f == "netz":
                        return  # keine Antwort: die Verbindung wird ohne Antwort geschlossen
                    return self._antworten(f, {"fehler": "erfunden"})
                if len(koerper) > annahme_imessage.GROESSE_HOECHSTENS or len(zeilen) > annahme_imessage.STAPEL_HOECHSTENS:
                    return self._antworten(413, {"fehler": "zu_gross"})
                if aussen.ablehnen and (status := aussen.ablehnen(zeilen)):
                    return self._antworten(status, {"fehler": "abgelehnt"})
                try:
                    ergebnis = annahme_imessage._einliefern(speicher, konto, zeilen)
                    speicher.konto_zustand_setzen(konto, "laeuft")
                except Exception:  # noqa: BLE001
                    return self._antworten(500, {"fehler": "intern"})
                aussen.angenommen.append(zeilen)
                aussen.antworten.append(ergebnis)
                self._antworten(200, ergebnis)

        server = HTTPServer(("127.0.0.1", 0), Handler)
        server.timeout = 0.02
        self.port = server.server_address[1]
        self.speicher, self.konto = speicher, konto
        bereit.set()
        while not self.beenden.is_set():
            server.handle_request()
            while True:
                try:
                    fn, antwort = self.auftraege.get_nowait()
                except queue.Empty:
                    break
                try:
                    antwort.put(("ok", fn(speicher, konto)))
                except Exception as f:  # noqa: BLE001
                    antwort.put(("fehler", f))
        server.server_close()
        speicher.schliessen()


@pytest.fixture
def server():
    s = Annahmeserver()
    yield s
    s.stoppen()


@pytest.fixture
def pausen():
    return []


@pytest.fixture
def bauen(db, server, pausen):
    def machen(**mehr) -> Schieber:
        return Schieber(db.pfad, server.url, mehr.pop("schluessel", SCHLUESSEL), pause=pausen.append, **mehr)
    return machen


def gespeichert(server) -> list[dict]:
    return server.fuehre(lambda s, k: [dict(z) for z in s.db.execute(
        "SELECT id, quelle_kennung, text, zeit, richtung FROM nachrichten WHERE konto_id = ? ORDER BY quelle_kennung", (k,))])


def kennungen(server) -> list[str]:
    return [n["quelle_kennung"] for n in gespeichert(server)]


def marke(server) -> dict:
    return server.fuehre(lambda s, k: s.konto_marke(k))


def gesendet(server) -> list[int]:
    """rowid aller Zeilen, die der Server in dieser Reihenfolge angefragt hat."""
    return [z["rowid"] for stapel in server.versuche for z in stapel]


def vorab_aufnehmen(server, rowids, **mehr):
    """Der Server kennt diese Nachrichten schon (gleiche guid wie in der Datenbank) und hat die Marke auf die letzte."""
    def tun(s, k):
        zeilen = [{"rowid": r, "guid": guid_von(r), "chat_identifier": beispiel.IDA_TELEFON, "style": 45, "display_name": "",
                   "participants": [beispiel.IDA_TELEFON], "handle": beispiel.IDA_TELEFON, "is_from_me": 0,
                   "date": vor_tagen(10) + r * 1_000_000_000, "text": "schon da", "attributedBody": None,
                   "is_reaction": False, "attachments": [], **mehr} for r in rowids]
        return annahme_imessage._einliefern(s, k, zeilen)
    server.fuehre(tun)


# ---- Test 1 (AC-1): voller Durchgang gegen die echte Annahme --------------------------------------------------------

def test_voller_durchgang_gegen_die_echte_annahme(db, server, bauen):
    gruppe = db.chat(GRUPPE, 43, "Wandergruppe (erfunden)", [beispiel.IDA_TELEFON, beispiel.MEHMET_TELEFON])
    server.fuehre(lambda s, k: s.gruppe_waehlen(
        s.gruppe_melden(k, {"kennung": GRUPPE, "titel": "Wandergruppe (erfunden)"})["id"], True))
    db.nachricht(1, "Kommst du morgen?")
    db.nachricht(2, "Ja, gegen zehn.", von_mir=1)
    db.nachricht(3, "Treffpunkt am Parkplatz", chat=gruppe, handle=beispiel.MEHMET_TELEFON)
    db.nachricht(4, 'Gefällt „Kommst du morgen?“', typ=2000)
    db.nachricht(5, None, roh=base64.b64decode(attributed("Schöne Grüße 👋")))
    zeit6 = db.nachricht(6, None, anhaenge=[("~/Library/Messages/Attachments/ab/12/foto-erfunden.heic", "foto-erfunden.heic", "image/heic", 123456),
                                            ("~/Library/Messages/Attachments/cd/34/plan-erfunden.pdf", "plan-erfunden.pdf", "application/pdf", 4096)])
    assert bauen().durchgang() == 6

    nachrichten = {n["quelle_kennung"]: n for n in gespeichert(server)}
    assert set(nachrichten) == {guid_von(r) for r in (1, 2, 3, 5, 6)}  # alles außer der Reaktion
    assert nachrichten[guid_von(1)]["richtung"] == "eingehend" and nachrichten[guid_von(2)]["richtung"] == "ausgehend"
    assert nachrichten[guid_von(1)]["text"] == "Kommst du morgen?"
    assert nachrichten[guid_von(3)]["text"] == "Treffpunkt am Parkplatz"
    assert nachrichten[guid_von(5)]["text"] == "Schöne Grüße 👋"  # aus attributedBody
    assert nachrichten[guid_von(6)]["zeit"] == zeit_text(zeit6)
    assert nachrichten[guid_von(1)]["zeit"] == zeit_text(vor_tagen(10) + 1_000_000_000)
    arten = dict(server.fuehre(lambda s, k: [tuple(z) for z in s.db.execute(
        "SELECT quelle_kennung, art FROM unterhaltungen WHERE konto_id = ?", (k,))]))
    assert arten == {beispiel.IDA_TELEFON: "direkt", GRUPPE: "gruppe"}
    anhaenge = server.fuehre(lambda s, k: [tuple(z) for z in s.db.execute(
        "SELECT name, art, groesse FROM anhaenge WHERE nachricht_id = ? ORDER BY name", (nachrichten[guid_von(6)]["id"],))])
    assert anhaenge == [("foto-erfunden.heic", "image/heic", 123456), ("plan-erfunden.pdf", "application/pdf", 4096)]
    assert marke(server) == {"rowid": 6, "guid": guid_von(6)}
    # Form der Zeilen: Reaktion gekennzeichnet, Anhänge nur mit Name, Art und Größe, attributedBody unverändert als base64
    zeilen = {z["rowid"]: z for stapel in server.versuche for z in stapel}
    assert zeilen[4]["is_reaction"] is True and zeilen[1]["is_reaction"] is False
    assert zeilen[3]["style"] == 43 and zeilen[3]["chat_identifier"] == GRUPPE and zeilen[3]["display_name"] == "Wandergruppe (erfunden)"
    assert set(zeilen[3]["participants"]) == {beispiel.IDA_TELEFON, beispiel.MEHMET_TELEFON}
    assert zeilen[3]["handle"] == beispiel.MEHMET_TELEFON and zeilen[2]["is_from_me"] == 1
    assert zeilen[5]["attributedBody"] == attributed("Schöne Grüße 👋")
    assert all(set(a) == {"name", "mime_type", "total_bytes"} for a in zeilen[6]["attachments"]) and len(zeilen[6]["attachments"]) == 2
    assert [z["rowid"] for stapel in server.versuche for z in stapel] == [1, 2, 3, 4, 5, 6]


# ---- Test 2 (AC-2): nur lesen ---------------------------------------------------------------------------------------

def test_datenbank_bleibt_byte_gleich_und_schreiben_scheitert(db, server, bauen, tmp_path):
    db.nachricht(1)
    db.nachricht(2, None, roh=base64.b64decode(attributed("Nur verpackt")))
    vorher = (open(db.pfad, "rb").read(), sorted(os.listdir(tmp_path)))
    assert bauen().durchgang() == 2
    nachher = (open(db.pfad, "rb").read(), sorted(os.listdir(tmp_path)))
    assert hashlib.sha256(vorher[0]).hexdigest() == hashlib.sha256(nachher[0]).hexdigest() and vorher == nachher
    assert len(kennungen(server)) == 2
    # dieselbe Verbindungsart (nur Lesen) kann nicht schreiben
    nur_lesen = sqlite3.connect(f"file:{db.pfad}?mode=ro", uri=True)
    try:
        assert nur_lesen.execute("SELECT count(*) FROM message").fetchone() == (2,)
        with pytest.raises(sqlite3.OperationalError):
            nur_lesen.execute("UPDATE message SET text = 'verändert'")
        with pytest.raises(sqlite3.OperationalError):
            nur_lesen.execute("INSERT INTO handle (id) VALUES ('+49000')")
    finally:
        nur_lesen.close()
    assert open(db.pfad, "rb").read() == vorher[0]


# ---- Test 3 (AC-3, AC-4, AC-5): Start-Abgleich ----------------------------------------------------------------------

def test_passende_marke_schickt_nur_neuere_zeilen(db, server, bauen):
    db.viele(range(1, 6))
    vorab_aufnehmen(server, [1, 2, 3])
    assert marke(server) == {"rowid": 3, "guid": guid_von(3)}
    assert bauen().durchgang() == 2
    assert gesendet(server) == [4, 5]
    assert kennungen(server) == [guid_von(r) for r in range(1, 6)] and marke(server)["rowid"] == 5


@pytest.mark.parametrize("fremde_rowid", [3, 99])
def test_unpassende_guid_beginnt_bei_der_rueckblick_grenze(db, server, bauen, fremde_rowid):
    db.nachricht(1, tage=400)  # älter als der Rückblick von 12 Monaten
    db.viele([2, 3, 4], tage=20)
    vorab_aufnehmen(server, [2, 3])
    server.fuehre(lambda s, k: s.db.execute("UPDATE konten SET marke = ? WHERE id = ?",
                                            (json.dumps({"rowid": fremde_rowid, "guid": "GUID-NEUAUFBAU"}), k)))
    assert bauen().durchgang() == 3
    assert gesendet(server) == [2, 3, 4]  # nicht ab 1, nicht ab der fremden rowid
    assert kennungen(server) == [guid_von(r) for r in (2, 3, 4)]  # nichts doppelt im Speicher
    assert (server.antworten[-1]["aufgenommen"], server.antworten[-1]["doppelt"]) == (1, 2)


def test_marke_weit_ueber_dem_stapel_laesst_keine_zeile_aus(db, server, bauen):
    db.viele(range(1, 451))
    server.fuehre(lambda s, k: s.db.execute("UPDATE konten SET marke = ? WHERE id = ?",
                                            (json.dumps({"rowid": 5000, "guid": "GUID-NEUAUFBAU"}), k)))
    assert bauen().durchgang() == 450
    assert [len(z) for z in server.versuche] == [200, 200, 50]
    assert gesendet(server) == list(range(1, 451)) and len(gespeichert(server)) == 450


def test_leere_marke_beginnt_bei_der_rueckblick_grenze(db, server, bauen):
    db.nachricht(1, tage=400)
    db.nachricht(2, tage=200)
    db.nachricht(3, tage=1)
    assert marke(server) == {}
    assert bauen().durchgang() == 2
    assert gesendet(server) == [2, 3]
    assert kennungen(server) == [guid_von(2), guid_von(3)]


def test_nach_dem_start_geht_es_vom_eigenen_lesestand_weiter(db, server, bauen):
    db.viele([1, 2])
    schieber = bauen()
    assert schieber.durchgang() == 2
    db.viele([3, 4])
    assert schieber.durchgang() == 2
    assert gesendet(server) == [1, 2, 3, 4] and kennungen(server) == [guid_von(r) for r in (1, 2, 3, 4)]


# ---- Test 4 (AC-6, AC-10): Stapelgrenzen ------------------------------------------------------------------------------

def test_450_zeilen_gehen_in_drei_stapeln(db, server, bauen):
    db.viele(range(1, 451))
    assert bauen().durchgang() == 450
    assert [len(z) for z in server.versuche] == [200, 200, 50]
    assert gesendet(server) == list(range(1, 451))
    assert max(server.groessen) < 256 * 1024
    assert len(gespeichert(server)) == 450 and marke(server) == {"rowid": 450, "guid": guid_von(450)}


def test_kleinere_stapelgrenze_laesst_sich_einstellen(db, server, bauen):
    db.viele(range(1, 11))
    assert bauen(stapel_max=4).durchgang() == 10
    assert [len(z) for z in server.versuche] == [4, 4, 2]


def test_stapel_bleiben_auch_nach_bytes_unter_der_grenze(db, server, bauen):
    db.viele(range(1, 21), text="x" * 20_000)  # 20 Zeilen zu je rund 20 KB: zusammen weit über 200 KB
    assert bauen().durchgang() == 20
    assert len(server.versuche) >= 2 and all(g < 256 * 1024 for g in server.groessen)
    assert gesendet(server) == list(range(1, 21)) and len(gespeichert(server)) == 20


def test_uebergrosse_zeile_geht_ohne_text_und_attributed_body(db, server, bauen):
    db.nachricht(1, "davor")
    db.nachricht(2, "y" * 300_000, roh=base64.b64decode(attributed("y" * 300_000, "82")))
    db.nachricht(3, "danach")
    assert bauen().durchgang() == 3
    assert gesendet(server) == [1, 2, 3] and all(g < 256 * 1024 for g in server.groessen)
    zwei = next(z for stapel in server.versuche for z in stapel if z["rowid"] == 2)
    assert zwei["text"] in (None, "") and zwei["attributedBody"] in (None, "") and zwei["guid"] == guid_von(2)
    texte = {n["quelle_kennung"]: n["text"] for n in gespeichert(server)}
    assert texte == {guid_von(1): "davor", guid_von(2): "", guid_von(3): "danach"}
    assert marke(server)["rowid"] == 3


# ---- Test 5 (AC-7, AC-8): Fehler, Wiederholen, Halbieren ---------------------------------------------------------------

def test_fehlerfolge_wiederholt_denselben_stapel_mit_wachsender_pause(db, server, bauen, pausen):
    db.viele([1, 2, 3])
    server.fehler = ["netz", 429, 500]
    assert bauen().durchgang() == 3
    assert pausen == [1, 2, 4]
    assert [[z["rowid"] for z in s] for s in server.versuche] == [[1, 2, 3]] * 4  # immer derselbe Stapel
    assert len(server.angenommen) == 1 and kennungen(server) == [guid_von(r) for r in (1, 2, 3)]  # nichts fehlt, nichts doppelt
    assert marke(server) == {"rowid": 3, "guid": guid_von(3)}


def test_pause_waechst_bis_hoechstens_300_sekunden(db, server, bauen, pausen):
    db.viele([1, 2])
    server.fehler = [500] * 11
    assert bauen().durchgang() == 2
    assert pausen == [1, 2, 4, 8, 16, 32, 64, 128, 256, 300, 300]
    assert len(gespeichert(server)) == 2


def test_lesestand_rueckt_bei_fehlern_nicht_vor(db, server, bauen, pausen):
    db.viele([1, 2, 3, 4])
    schieber = bauen(stapel_max=2)
    server.fehler = [500]
    assert schieber.durchgang() == 4
    # der zweite Stapel [3, 4] kam erst nach dem ersten Stapel [1, 2] (der einmal scheitern musste), nichts wurde ausgelassen
    assert [[z["rowid"] for z in s] for s in server.versuche] == [[1, 2], [1, 2], [3, 4]]
    assert kennungen(server) == [guid_von(r) for r in range(1, 5)]


def test_bei_413_wird_der_stapel_halbiert(db, server, bauen, pausen):
    db.viele(range(1, 9))
    server.ablehnen = lambda zeilen: 413 if len(zeilen) > 3 else None
    assert bauen().durchgang() == 8
    assert [len(z) for z in server.versuche][:2] == [8, 4]
    angenommen = [z for stapel in server.angenommen for z in stapel]
    assert all(len(s) <= 3 for s in server.angenommen)
    assert [z["rowid"] for z in angenommen] == list(range(1, 9))
    assert kennungen(server) == [guid_von(r) for r in range(1, 9)] and pausen == []


@pytest.mark.parametrize("status", [413, 400])
def test_abgelehnte_einzelzeile_wird_uebersprungen(db, server, bauen, pausen, status):
    db.viele(range(1, 6))
    server.ablehnen = lambda zeilen: status if any(z["rowid"] == 3 for z in zeilen) else None
    bauen_schieber = bauen()
    bauen_schieber.durchgang()
    assert kennungen(server) == [guid_von(r) for r in (1, 2, 4, 5)]
    assert marke(server)["rowid"] == 5 and pausen == []
    vorher = len(server.versuche)
    assert bauen_schieber.durchgang() == 0  # die übersprungene Zeile wird nicht noch einmal geschickt
    assert all(z["rowid"] != 3 for stapel in server.versuche[vorher:] for z in stapel)


# ---- Test 6 (AC-9): Lebenszeichen ---------------------------------------------------------------------------------------

def test_ohne_neues_geht_ein_leerer_stapel_und_hebt_die_stoerung_auf(db, server, bauen):
    db.viele([1, 2])
    vorab_aufnehmen(server, [1, 2])
    server.fuehre(lambda s, k: s.konto_zustand_setzen(k, "gestoert", "still"))
    assert server.fuehre(lambda s, k: s.konto(k)["zustand"]) == "gestoert"
    schieber = bauen()
    assert schieber.durchgang() == 0
    assert server.versuche == [[]]
    assert server.fuehre(lambda s, k: s.konto(k)["zustand"]) == "laeuft"
    assert schieber.durchgang() == 0 and server.versuche == [[], []]  # in jedem Durchgang


def test_lebenszeichen_auch_bei_ganz_leerer_datenbank(db, server, bauen):
    server.fuehre(lambda s, k: s.konto_zustand_setzen(k, "gestoert", "verbindung"))
    assert bauen().durchgang() == 0
    assert server.versuche == [[]] and server.fuehre(lambda s, k: s.konto(k)["zustand"]) == "laeuft"
    assert gespeichert(server) == []


# ---- Test 7 (AC-11, AC-12): Fehlerfälle ohne Inhalt, fehlende Einstellungen ------------------------------------------------

VERBOTEN = (GEHEIM, SCHLUESSEL, FALSCH, "127.0.0.1", beispiel.IDA_TELEFON, beispiel.MEHMET_TELEFON, "GUID-ERFUNDEN", "Wandergruppe")


def test_fehlende_datenbank_endet_ohne_absturz_und_wird_wieder_versucht(tmp_path, server, pausen, caplog):
    caplog.set_level(logging.DEBUG)
    pfad = tmp_path / "gibt-es-nicht.db"
    schieber = Schieber(str(pfad), server.url, SCHLUESSEL, pause=pausen.append)
    assert schieber.durchgang() == 0
    assert caplog.records and server.versuche == []
    ChatDb(pfad).nachricht(1, GEHEIM)
    assert schieber.durchgang() == 1  # der nächste Durchgang versucht es wieder
    assert kennungen(server) == [guid_von(1)]
    for verboten in VERBOTEN:
        assert verboten not in caplog.text, verboten


def test_kaputte_datenbank_endet_ohne_absturz(tmp_path, server, pausen, caplog):
    caplog.set_level(logging.DEBUG)
    pfad = tmp_path / "kaputt.db"
    pfad.write_bytes(b"das ist keine Datenbank " * 200)
    assert Schieber(str(pfad), server.url, SCHLUESSEL, pause=pausen.append).durchgang() == 0
    assert caplog.records and server.versuche == []
    for verboten in VERBOTEN:
        assert verboten not in caplog.text, verboten


def test_falscher_schluessel_endet_ohne_absturz_und_wird_wieder_versucht(db, server, pausen, caplog):
    caplog.set_level(logging.DEBUG)
    db.nachricht(1, GEHEIM)
    schieber = Schieber(db.pfad, server.url, FALSCH, pause=pausen.append)
    assert schieber.durchgang() == 0
    assert caplog.records and gespeichert(server) == [] and pausen == []
    for verboten in VERBOTEN:
        assert verboten not in caplog.text, verboten
    server.schluessel = FALSCH  # der Schlüssel wurde richtiggestellt
    assert schieber.durchgang() == 1
    assert kennungen(server) == [guid_von(1)]
    for verboten in VERBOTEN:
        assert verboten not in caplog.text, verboten


def test_protokoll_nennt_nie_text_namen_adressen_oder_schluessel(db, server, bauen, pausen, caplog):
    caplog.set_level(logging.DEBUG)
    gruppe = db.chat(GRUPPE, 43, "Wandergruppe (erfunden)", [beispiel.IDA_TELEFON, beispiel.MEHMET_TELEFON])
    server.fuehre(lambda s, k: s.gruppe_waehlen(s.gruppe_melden(k, {"kennung": GRUPPE, "titel": "Wandergruppe (erfunden)"})["id"], True))
    db.nachricht(1, GEHEIM)
    db.nachricht(2, GEHEIM, chat=gruppe, handle=beispiel.MEHMET_TELEFON)
    db.nachricht(3, GEHEIM, roh=base64.b64decode(attributed(GEHEIM)))
    server.fehler = ["netz", 429, 500]
    server.ablehnen = lambda zeilen: 413 if len(zeilen) > 1 else None
    assert bauen().durchgang() == 3
    assert caplog.records
    for verboten in VERBOTEN:
        assert verboten not in caplog.text, verboten


def test_server_nicht_erreichbar_wird_gemeldet_ohne_adresse(db, server, pausen, caplog):
    """Ein Netzfehler wird wiederholt; zum Abbruch der Schleife lässt die Ersatzpause den Server wieder antworten."""
    caplog.set_level(logging.DEBUG)
    db.nachricht(1, GEHEIM)
    server.fehler = ["netz"] * 3
    assert Schieber(db.pfad, server.url, SCHLUESSEL, pause=pausen.append).durchgang() == 1
    assert pausen == [1, 2, 4] and caplog.records
    for verboten in VERBOTEN:
        assert verboten not in caplog.text, verboten


@pytest.mark.parametrize("fehlt", [("INBOX_ANNAHME_URL",), ("INBOX_ANNAHME_SCHLUESSEL",),
                                   ("INBOX_ANNAHME_URL", "INBOX_ANNAHME_SCHLUESSEL")])
@pytest.mark.parametrize("argumente", [["--einmal"], []])
def test_ohne_adresse_oder_schluessel_endet_das_programm_mit_meldung(tmp_path, monkeypatch, capsys, fehlt, argumente):
    umgebung = {"INBOX_ANNAHME_URL": "http://127.0.0.1:9", "INBOX_ANNAHME_SCHLUESSEL": SCHLUESSEL,
                "IMESSAGE_DB": str(tmp_path / "gibt-es-nicht.db")}
    for name in fehlt:
        del umgebung[name]
    nichts = []
    monkeypatch.setattr(sqlite3, "connect", lambda *a, **k: nichts.append("db") or (_ for _ in ()).throw(AssertionError("DB geöffnet")))
    monkeypatch.setattr(urllib.request, "urlopen", lambda *a, **k: nichts.append("netz") or (_ for _ in ()).throw(AssertionError("gesendet")))
    monkeypatch.setattr(sys, "argv", ["imessage_schieber", *argumente])
    assert imessage_schieber.haupt(umgebung) != 0
    aus = capsys.readouterr()
    assert all(name in aus.err for name in fehlt)
    assert SCHLUESSEL not in aus.out + aus.err and nichts == []
    assert not (tmp_path / "gibt-es-nicht.db").exists()


def test_kommandozeile_einmal_macht_einen_durchgang(db, server, monkeypatch):
    db.viele([1, 2, 3])
    monkeypatch.setattr(sys, "argv", ["imessage_schieber", "--einmal"])
    umgebung = {"INBOX_ANNAHME_URL": server.url, "INBOX_ANNAHME_SCHLUESSEL": SCHLUESSEL, "IMESSAGE_DB": db.pfad}
    assert imessage_schieber.haupt(umgebung) == 0
    assert kennungen(server) == [guid_von(r) for r in (1, 2, 3)] and marke(server)["rowid"] == 3


# ---- Gruppenliste (#404) --------------------------------------------------------------------------------------------

def test_gruppenliste_nach_dem_start_und_dann_stuendlich(db, server, bauen):
    gruppe = db.chat(GRUPPE, 43, "", [beispiel.IDA_TELEFON, beispiel.MEHMET_TELEFON])
    datum = db.nachricht(1, "Nur in der Gruppe", chat=gruppe, tage=40)
    db.chat("chat-uralt", 43, "Uralt", [beispiel.IDA_TELEFON])  # ohne Nachricht seit der Rückblick-Grenze: nicht dabei
    uhr = [JETZT]
    s = bauen(jetzt=lambda: uhr[0])
    s.durchgang()
    assert server.gruppenlisten == [[{"chat_identifier": GRUPPE, "display_name": "", "date": datum,
                                      "participants": [beispiel.IDA_TELEFON, beispiel.MEHMET_TELEFON]}]]
    karte = server.fuehre(lambda sp, k: sp.gruppen())[0]
    assert (karte["mitglieder"], karte["personen"], karte["zuletzt"], karte["anzahl"]) == (
        [beispiel.IDA_TELEFON, beispiel.MEHMET_TELEFON], 3, zeit_text(datum), 0)
    s.durchgang()
    assert len(server.gruppenlisten) == 1  # erst nach einer Stunde wieder
    uhr[0] = JETZT + timedelta(seconds=imessage_schieber.GRUPPEN_TAKT)
    s.durchgang()
    assert len(server.gruppenlisten) == 2


def test_aelterer_server_ohne_gruppenweg_stoert_die_nachrichten_nicht(db, server, bauen, pausen):
    server.gruppenweg = False
    db.chat(GRUPPE, 43, "Wandern", [beispiel.IDA_TELEFON])
    db.nachricht(1, "Hallo")
    assert bauen().durchgang() == 1 and pausen == []
    assert [z["text"] for z in gespeichert(server)] == ["Hallo"]


def test_zu_grosse_gruppenliste_geht_in_haelften(db, server, bauen):
    server.gruppen_grenze = 1
    for i in range(3):
        db.nachricht(i + 1, "Hallo", chat=db.chat(f"chat-g{i}", 43, f"G{i}", [beispiel.IDA_TELEFON]))
    bauen().durchgang()
    assert sorted(g[0]["chat_identifier"] for g in server.gruppenlisten) == ["chat-g0", "chat-g1", "chat-g2"]
