"""Abruf von Kalendern (inbox/abruf_kalender.py) gegen einen kleinen Ersatz-Server, über das Netz.

Die Kennungen AC-… verweisen auf docs/specs/fast/kalender-abruf.md. Alle Termine, Namen und Adressen sind erfunden.
"""
import asyncio
import base64
import http.server
import threading
from datetime import datetime, timezone

import pytest

from inbox import abruf_kalender, abruf_mail, einstellungen as einstellungen_modul
from inbox.einstellungen import Kalender
from inbox.regeln import Fehler
from inbox.speicher import Speicher

JETZT = datetime(2026, 6, 10, 12, tzinfo=timezone.utc)
BENUTZER, PASSWORT = "tina@example.org", "erfundenes-app-passwort"


def termin(kennung, beginn, titel, extra="", ende=None):
    ende = ende or beginn.replace("T10", "T11")
    return (f"BEGIN:VCALENDAR\r\nVERSION:2.0\r\nBEGIN:VEVENT\r\nUID:{kennung}\r\nDTSTART:{beginn}\r\nDTEND:{ende}\r\n"
            f"SUMMARY:{titel}\r\n{extra}END:VEVENT\r\nEND:VCALENDAR\r\n")


class Quelle:
    """Ein nachgestellter Kalender-Server: CalDAV unter /dav/ und eine Abo-Adresse unter /abo/geheim."""

    def __init__(self):
        self.termine = {}  # Dateiname → iCalendar-Text
        self.anfragen = []
        self.abo = None
        q = self

        class H(http.server.BaseHTTPRequestHandler):
            def _alles(self):
                laenge = int(self.headers.get("Content-Length") or 0)
                koerper = self.rfile.read(laenge).decode() if laenge else ""
                q.anfragen.append((self.command, self.path, self.headers.get("Authorization"), koerper))
                if self.path.startswith("/abo/"):
                    return self._senden(200 if q.abo is not None and self.path == "/abo/geheim" else 404, q.abo or "")
                if self.path == "/umleitung":
                    self.send_response(302)
                    self.send_header("Location", "http://localhost:1/fremd")
                    self.end_headers()
                    return
                ausweis = "Basic " + base64.b64encode(f"{BENUTZER}:{PASSWORT}".encode()).decode()
                if self.headers.get("Authorization") != ausweis:
                    return self._senden(401, "")
                href = lambda p: f"<d:href>{p}</d:href>"  # noqa: E731
                if self.command == "PROPFIND" and self.path == "/dav/":
                    return self._senden(207, f'<d:multistatus xmlns:d="DAV:"><d:response>{href("/dav/")}<d:propstat><d:prop>'
                                        f'<d:current-user-principal>{href("/dav/ich/")}</d:current-user-principal></d:prop></d:propstat></d:response></d:multistatus>')
                if self.command == "PROPFIND" and self.path == "/dav/ich/":
                    return self._senden(207, f'<d:multistatus xmlns:d="DAV:" xmlns:c="urn:ietf:params:xml:ns:caldav"><d:response>{href("/dav/ich/")}'
                                        f'<d:propstat><d:prop><c:calendar-home-set>{href("/dav/kal/")}</c:calendar-home-set></d:prop></d:propstat></d:response></d:multistatus>')
                if self.command == "PROPFIND" and self.path == "/dav/kal/":
                    def zeile(pfad, name, kalender):
                        art = "<d:collection/><c:calendar/>" if kalender else "<d:collection/>"
                        return (f"<d:response>{href(pfad)}<d:propstat><d:prop><d:displayname>{name}</d:displayname>"
                                f"<d:resourcetype>{art}</d:resourcetype></d:prop></d:propstat></d:response>")
                    return self._senden(207, '<d:multistatus xmlns:d="DAV:" xmlns:c="urn:ietf:params:xml:ns:caldav">'
                                        + zeile("/dav/kal/", "Ordner", False) + zeile("/dav/kal/privat/", "Privat", True)
                                        + zeile("/dav/kal/arbeit/", "Arbeit", True) + "</d:multistatus>")
                if self.command == "REPORT" and self.path == "/dav/kal/privat/":
                    daten = "".join(f"<d:response>{href('/dav/kal/privat/' + n)}<d:propstat><d:prop><d:getetag>&quot;etag-{n}&quot;</d:getetag><c:calendar-data>{t}</c:calendar-data></d:prop></d:propstat></d:response>"
                                    for n, t in q.termine.items())
                    return self._senden(207, f'<d:multistatus xmlns:d="DAV:" xmlns:c="urn:ietf:params:xml:ns:caldav">{daten}</d:multistatus>')
                self._senden(404, "")

            do_GET = do_PROPFIND = do_REPORT = do_PUT = do_DELETE = _alles

            def _senden(self, code, text):
                roh = text.encode()
                self.send_response(code)
                self.send_header("Content-Length", str(len(roh)))
                self.end_headers()
                self.wfile.write(roh)

            def log_message(self, *a):
                pass

        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.adresse = f"http://127.0.0.1:{self.server.server_port}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()


@pytest.fixture
def quelle():
    q = Quelle()
    yield q
    q.server.shutdown()
    q.server.server_close()


@pytest.fixture
def speicher(tmp_path):
    s = Speicher(str(tmp_path / "t.sqlite"))
    yield s
    s.schliessen()


def caldav(q, titel="Privat", passwort=PASSWORT):
    return Kalender("kal-privat", "caldav", q.adresse + "/dav/", BENUTZER, passwort, titel, "Kalender privat", "Europe/Berlin")


def holen(speicher, zugang, **a):
    konto = abruf_kalender.konto_einrichten(speicher, zugang)
    return konto, asyncio.run(abruf_kalender.abrufen(speicher, konto, zugang, jetzt=JETZT, **a))


def alle(speicher):
    return [(t["titel"], t["beginn"]) for t in speicher.termine()]


def test_ac1_termine_stehen_im_speicher(quelle, speicher):
    quelle.termine = {"a.ics": termin("t-1", "20260612T100000Z", "Zahnarzt"), "b.ics": termin("t-2", "20250102T100000Z", "Altes")}
    _, ergebnis = holen(speicher, caldav(quelle))
    assert ergebnis["aufgenommen"] == 2 and ergebnis["entfernt"] == 0
    assert alle(speicher) == [("Altes", "2025-01-02T10:00:00Z"), ("Zahnarzt", "2026-06-12T10:00:00Z")]


def test_ac2_zweiter_durchgang_aendert_nichts_geaenderte_werden_aktualisiert(quelle, speicher):
    quelle.termine = {"a.ics": termin("t-1", "20260612T100000Z", "Zahnarzt")}
    holen(speicher, caldav(quelle))
    _, z = holen(speicher, caldav(quelle))
    assert z["aufgenommen"] == z["geaendert"] == z["entfernt"] == 0
    quelle.termine = {"a.ics": termin("t-1", "20260612T100000Z", "Zahnarzt verschoben")}
    _, z = holen(speicher, caldav(quelle))
    assert z["geaendert"] == 1 and alle(speicher) == [("Zahnarzt verschoben", "2026-06-12T10:00:00Z")]


def test_ac3_an_der_quelle_entfernte_termine_verschwinden_auch_hier(quelle, speicher):
    quelle.termine = {"a.ics": termin("t-1", "20260612T100000Z", "Zahnarzt"), "b.ics": termin("t-2", "20260613T100000Z", "Friseur")}
    holen(speicher, caldav(quelle))
    quelle.termine = {"b.ics": quelle.termine["b.ics"]}
    _, z = holen(speicher, caldav(quelle))
    assert z["entfernt"] == 1 and alle(speicher) == [("Friseur", "2026-06-13T10:00:00Z")]


def test_ac4_ausserhalb_des_zeitraums_bleibt_stehen(quelle, speicher):
    konto, _ = holen(speicher, caldav(quelle))
    speicher.termin_aufnehmen(konto, {"kennung": "uralt", "titel": "Vor drei Jahren", "beginn": "2023-01-02T10:00:00Z"})
    speicher.termin_aufnehmen(konto, {"kennung": "fern", "titel": "In drei Jahren", "beginn": "2029-01-02T10:00:00Z"})
    _, z = holen(speicher, caldav(quelle))
    assert z["entfernt"] == 0 and len(alle(speicher)) == 2


def test_ac5_serien_werden_im_zeitraum_aufgeloest(quelle, speicher):
    quelle.termine = {"s.ics": termin("serie", "20260601T080000Z", "Montagsrunde", "RRULE:FREQ=WEEKLY;COUNT=4\r\n")}
    _, z = holen(speicher, caldav(quelle))
    assert z["aufgenommen"] == 4 and len(alle(speicher)) == 4


def test_ac6_nur_lesende_anfragen_und_zugangsdaten_nur_an_den_anbieter(quelle, speicher):
    quelle.termine = {"a.ics": termin("t-1", "20260612T100000Z", "Zahnarzt")}
    holen(speicher, caldav(quelle))
    assert {m for m, *_ in quelle.anfragen} <= {"GET", "PROPFIND", "REPORT"}
    with pytest.raises(abruf_mail.Gestoert) as f:
        abruf_kalender._anfrage(caldav(quelle), "GET", quelle.adresse.replace("127.0.0.1", "localhost"))
    assert f.value.grund == "verbindung"
    with pytest.raises(abruf_mail.Gestoert) as f:
        abruf_kalender._anfrage(caldav(quelle), "GET", quelle.adresse + "/umleitung")
    assert f.value.grund == "antwort"
    with pytest.raises(abruf_mail.Gestoert):
        abruf_kalender._anfrage(caldav(quelle), "PUT", quelle.adresse + "/dav/")


def test_ac7_abo_adresse(quelle, speicher):
    quelle.abo = termin("a-1", "20260614T100000Z", "Grillen")
    zugang = Kalender("kal-abo", "abo", quelle.adresse + "/abo/geheim", bezeichnung="Abo")
    _, z = holen(speicher, zugang)
    assert z["aufgenommen"] == 1 and alle(speicher) == [("Grillen", "2026-06-14T10:00:00Z")]
    quelle.abo = "<html>keine Termine</html>"
    with pytest.raises(abruf_mail.Gestoert) as f:
        holen(speicher, zugang)
    assert f.value.grund == "antwort" and len(alle(speicher)) == 1


@pytest.mark.parametrize("zugang_aendern, grund", [
    (dict(passwort="falsch"), "anmeldung"), (dict(titel="Gibt es nicht"), "kalender")])
def test_ac8_stoerungen_nennen_den_grund_und_lassen_den_speicher_unberuehrt(quelle, speicher, zugang_aendern, grund):
    quelle.termine = {"a.ics": termin("t-1", "20260612T100000Z", "Zahnarzt")}
    konto, _ = holen(speicher, caldav(quelle))
    zugang = caldav(quelle, **zugang_aendern)
    assert asyncio.run(abruf_mail.lauf(speicher, konto, zugang, abruf=abruf_kalender.abrufen, jetzt=JETZT)) == grund
    assert speicher.konto(konto)["zustand"] == "gestoert" and speicher.konto(konto)["zustand_grund"] == grund
    assert len(alle(speicher)) == 1
    assert asyncio.run(abruf_mail.lauf(speicher, konto, caldav(quelle), abruf=abruf_kalender.abrufen, jetzt=JETZT)) == ""
    assert speicher.konto(konto)["zustand"] == "laeuft"


def test_ac9_einstellungen_je_kalender():
    u = {"INBOX_KALENDER": "kal-privat,kal-abo", "INBOX_KALENDER_KAL_PRIVAT_ART": "caldav",
         "INBOX_KALENDER_KAL_PRIVAT_ADRESSE": "https://caldav.example.org/", "INBOX_KALENDER_KAL_PRIVAT_BENUTZER": BENUTZER,
         "INBOX_KALENDER_KAL_PRIVAT_PASSWORT": PASSWORT, "INBOX_KALENDER_KAL_PRIVAT_TITEL": "Privat",
         "INBOX_KALENDER_KAL_PRIVAT_ZEITZONE": "Europe/Berlin",
         "INBOX_KALENDER_KAL_ABO_ART": "abo", "INBOX_KALENDER_KAL_ABO_ADRESSE": "https://kalender.example.org/geheim"}
    e = einstellungen_modul.laden(u)
    assert [k.kurzname for k in e.kalender] == ["kal-privat", "kal-abo"]
    assert (e.kalender_rueckblick, e.kalender_vorschau, e.kalender_takt) == (24, 12, 900)
    assert PASSWORT not in repr(e) and "geheim" not in repr(e)
    for kaputt in ({"INBOX_KALENDER_KAL_ABO_ADRESSE": "http://kalender.example.org/x"}, {"INBOX_KALENDER_KAL_ABO_ART": "ftp"},
                   {"INBOX_KALENDER_KAL_PRIVAT_TITEL": ""}, {"INBOX_KALENDER_KAL_PRIVAT_ZEITZONE": "Nirgendwo/Stadt"},
                   {"INBOX_KALENDER_TAKT": "5"}, {"INBOX_KALENDER": "kal-privat,kal-privat"}):
        with pytest.raises(Fehler) as f:
            einstellungen_modul.laden({**u, **kaputt})
        assert PASSWORT not in str(f.value.__dict__) and "geheim" not in str(f.value.__dict__)


def test_ac10_dienst_legt_konten_an_und_ruft_ab(quelle, tmp_path):
    from aiohttp.test_utils import TestClient, TestServer
    from inbox.dienst import SPEICHER, app_bauen
    from inbox.einstellungen import Einstellungen
    quelle.termine = {"a.ics": termin("t-1", "20260612T100000Z", "Zahnarzt")}
    e = Einstellungen(daten=str(tmp_path / "d.sqlite"), kalender=(caldav(quelle),), kalender_takt=3600,
                      kalender_rueckblick=36)  # 36: damit der feste Test-Tag den Termin sicher einschließt

    async def lauf():
        async with TestClient(TestServer(app_bauen(e))) as client:
            sp = client.app[SPEICHER]
            for _ in range(100):
                if sp.termine():
                    break
                await asyncio.sleep(0.05)
            return [k["kanal"] for k in sp.konten()], [t["titel"] for t in sp.termine()]
    kanaele, titel = asyncio.run(lauf())
    assert kanaele == ["kalender"] and titel == ["Zahnarzt"]


def test_durchgang_liest_im_nebenfaden_und_laesst_den_dienst_zwischendurch_antworten(quelle, speicher, monkeypatch):
    """#490: Ein Kalender-Durchgang hielt den Dienst an der Instanz alle 15 Minuten 1–1,7 s an (Lesen der Kalenderdaten und
    Ablegen von rund 2 000 Terminen am Stück). Jetzt liest ein Nebenfaden, und beim Ablegen kommt der Dienst regelmäßig dran."""
    from inbox import kalender
    quelle.termine = {f"{i}.ics": termin(f"t-{i}", f"202606{12 + i % 10}T10{i % 60:02d}00Z", f"Termin {i}") for i in range(250)}
    zugang = caldav(quelle)
    konto = abruf_kalender.konto_einrichten(speicher, zugang)
    faeden, takte, gesehen = set(), [0], []
    lesen, aufnehmen = kalender.termine_lesen, speicher.termin_aufnehmen
    monkeypatch.setattr(kalender, "termine_lesen", lambda *a, **k: faeden.add(threading.current_thread()) or lesen(*a, **k))
    monkeypatch.setattr(speicher, "termin_aufnehmen", lambda *a, **k: gesehen.append(takte[0]) or aufnehmen(*a, **k))

    async def durchgang():
        async def ticken():
            while True:
                takte[0] += 1
                await asyncio.sleep(0)
        nebenher = asyncio.create_task(ticken())
        try:
            return await abruf_kalender.abrufen(speicher, konto, zugang, jetzt=JETZT)
        finally:
            nebenher.cancel()
    assert asyncio.run(durchgang())["aufgenommen"] == 250
    assert faeden and threading.main_thread() not in faeden
    assert len(gesehen) == 250 and len(set(gesehen)) >= 250 // abruf_kalender.ABSCHNITT
