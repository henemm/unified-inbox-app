"""Der Job nach dem Abruf (inbox/notiz_job.py, Paket P2b von #76) gegen einen Ersatz-Server mit Abruf, GET und PUT.

Die Kennungen AC-… verweisen auf docs/specs/feature/termin-angaben-zur-person.md. Alle Termine, Namen und Adressen sind erfunden.
"""
import asyncio
import base64
import http.server
import threading
from datetime import datetime, timezone
from xml.sax.saxutils import escape

import pytest

from inbox import abruf_kalender, notiz_job, termin_notiz
from inbox.einstellungen import Kalender
from inbox.speicher import Speicher

JETZT = datetime(2026, 6, 10, 12, tzinfo=timezone.utc)
BENUTZER, PASSWORT = "tina@example.org", "erfundenes-app-passwort"
ICH = {"art": "mail", "wert": "robin@keller.example"}
JONAS = {"art": "mail", "wert": "jonas@lindenhof.example", "name": "Jonas Albrecht"}
LEA = {"art": "mail", "wert": "lea@hafen.example", "name": "Lea Brandt"}
WOHER = "bekannt seit März über LinkedIn"


def ical(uid, beginn="20260612T100000Z", beschreibung="", gaeste=("jonas@lindenhof.example",), extra=""):
    zeilen = ["BEGIN:VCALENDAR", "VERSION:2.0", "BEGIN:VEVENT", f"UID:{uid}", f"DTSTART:{beginn}", f"DTEND:{beginn[:9]}1{beginn[10:]}",
              "SUMMARY:Besprechung", "SEQUENCE:2", "ORGANIZER:mailto:robin@keller.example", *([extra] if extra else [])]
    zeilen += [f"ATTENDEE;PARTSTAT=ACCEPTED:mailto:{g}" for g in gaeste]
    if beschreibung:
        zeilen.append("DESCRIPTION:" + beschreibung)
    zeilen += ["BEGIN:VALARM", "ACTION:DISPLAY", "DESCRIPTION:Erinnerung", "TRIGGER:-PT15M", "END:VALARM", "END:VEVENT", "END:VCALENDAR"]
    return "\r\n".join(zeilen) + "\r\n"


class Quelle:
    """Ein nachgestellter CalDAV-Server mit Abruf (PROPFIND, REPORT) und Dateien mit GET und PUT (If-Match)."""

    def __init__(self):
        self.dateien, self.anfragen, self.put_status = {}, [], None  # Name → [Text, Version]
        q = self

        class H(http.server.BaseHTTPRequestHandler):
            def _alles(self):
                laenge = int(self.headers.get("Content-Length") or 0)
                koerper = self.rfile.read(laenge) if laenge else b""
                q.anfragen.append((self.command, self.path, dict(self.headers), koerper))
                if self.headers.get("Authorization") != "Basic " + base64.b64encode(f"{BENUTZER}:{PASSWORT}".encode()).decode():
                    return self._senden(401)
                href = lambda p: f"<d:href>{p}</d:href>"  # noqa: E731
                kopf = '<d:multistatus xmlns:d="DAV:" xmlns:c="urn:ietf:params:xml:ns:caldav">'
                if self.command == "PROPFIND" and self.path == "/dav/":
                    return self._senden(207, f'{kopf}<d:response>{href("/dav/")}<d:propstat><d:prop><d:current-user-principal>{href("/dav/ich/")}'
                                        "</d:current-user-principal></d:prop></d:propstat></d:response></d:multistatus>")
                if self.command == "PROPFIND" and self.path == "/dav/ich/":
                    return self._senden(207, f'{kopf}<d:response>{href("/dav/ich/")}<d:propstat><d:prop><c:calendar-home-set>{href("/dav/kal/")}'
                                        "</c:calendar-home-set></d:prop></d:propstat></d:response></d:multistatus>")
                if self.command == "PROPFIND" and self.path == "/dav/kal/":
                    return self._senden(207, f'{kopf}<d:response>{href("/dav/kal/privat/")}<d:propstat><d:prop><d:displayname>Privat</d:displayname>'
                                        "<d:resourcetype><d:collection/><c:calendar/></d:resourcetype></d:prop></d:propstat></d:response></d:multistatus>")
                if self.command == "REPORT" and self.path == "/dav/kal/privat/":
                    daten = "".join(f"<d:response>{href('/dav/kal/privat/' + n)}<d:propstat><d:prop><d:getetag>&quot;v{v}&quot;</d:getetag>"
                                    f"<c:calendar-data>{escape(t.decode())}</c:calendar-data></d:prop></d:propstat></d:response>"
                                    for n, (t, v) in q.dateien.items())
                    return self._senden(207, f"{kopf}{daten}</d:multistatus>")
                name = self.path.rpartition("/")[2]
                if not self.path.startswith("/dav/kal/privat/") or name not in q.dateien:
                    return self._senden(404)
                text, version = q.dateien[name]
                if self.command == "GET":
                    return self._senden(200, text, {"ETag": f'"v{version}"'})
                if self.command == "PUT":
                    if q.put_status:
                        return self._senden(q.put_status)
                    if self.headers.get("If-Match") != f'"v{version}"':
                        return self._senden(412)
                    q.dateien[name] = [koerper, version + 1]
                    return self._senden(204, b"", {"ETag": f'"v{version + 1}"'})
                self._senden(405)

            do_GET = do_PUT = do_DELETE = do_PROPFIND = do_REPORT = _alles

            def _senden(self, code, roh=b"", kopf=None):
                roh = roh.encode() if isinstance(roh, str) else roh
                self.send_response(code)
                for k, w in (kopf or {}).items():
                    self.send_header(k, w)
                self.send_header("Content-Length", str(len(roh)))
                self.end_headers()
                self.wfile.write(roh)

            def log_message(self, *a):
                pass

        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.adresse = f"http://127.0.0.1:{self.server.server_port}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def setzen(self, name, text):
        self.dateien[name] = [text.encode(), self.dateien.get(name, [b"", 0])[1] + 1]

    def text(self, name):
        return self.dateien[name][0].decode()

    def puts(self):
        return [a for a in self.anfragen if a[0] == "PUT"]


class Welt:
    """Eine Quelle, ein Speicher mit eigener Adresse und Personen, ein Kalender-Konto."""

    def __init__(self, tmp_path):
        self.q, self.s, self.nr = Quelle(), Speicher(str(tmp_path / "t.sqlite")), 0
        self.s.eigene_kennung_anlegen(ICH)
        self.post = self.s.konto_anlegen({"kanal": "mail", "kurzname": "mail-a", "bezeichnung": "Mail A"})["id"]
        self.jonas = self.person(JONAS, "Angebot Carport")
        self.s.woher_setzen(self.jonas, WOHER)

    def person(self, von, titel):
        self.nr += 1
        self.s.rohnachricht_aufnehmen(self.post, {
            "kennung": f"<m{self.nr}@lindenhof.example>", "unterhaltung": {"kennung": f"d{self.nr}", "titel": titel, "art": "direkt"},
            "zeit": "2026-05-01T09:00:00+02:00", "von": von, "an": [ICH], "betreff": titel, "text": "Bis bald."})
        return next(p["id"] for p in self.s.personen() if any(k["wert"] == von["wert"] for k in p["kennungen"]))

    def zugang(self, notiz=True):
        return Kalender("kal-privat", "caldav", self.q.adresse + "/dav/", BENUTZER, PASSWORT, "Privat", "Kalender privat", "Europe/Berlin",
                        notiz=notiz)

    def lauf(self, notiz=True):
        """Abruf und danach der Job, wie im Dienst."""
        zugang = self.zugang(notiz)
        konto = abruf_kalender.konto_einrichten(self.s, zugang)
        zahlen = asyncio.run(notiz_job.abrufen(self.s, konto, zugang, jetzt=JETZT))
        return konto, zahlen


@pytest.fixture
def welt(tmp_path):
    w = Welt(tmp_path)
    yield w
    w.q.server.shutdown()
    w.q.server.server_close()
    w.s.schliessen()


def beschreibung(text):
    zeilen = text.replace("\r\n ", "").split("\r\n")
    return next((z for z in zeilen if z.startswith("DESCRIPTION:") and "Erinnerung" not in z), "")


def ohne_beschreibung(text):
    return [z for z in text.replace("\r\n ", "").split("\r\n") if z != beschreibung(text)]


def test_ac1_abschnitt_gesetzt_uebriger_termin_unveraendert_andere_termine_nicht_angefasst(welt):
    welt.q.setzen("a.ics", ical("t-1", beschreibung="Hallo zusammen"))
    welt.q.setzen("b.ics", ical("t-2", gaeste=("robin@keller.example",)))  # keine externe Person
    vorher_a, vorher_b = welt.q.text("a.ics"), welt.q.text("b.ics")
    welt.lauf()
    neu = welt.q.text("a.ics")
    assert "Jonas Albrecht · " + WOHER + " · zuletzt: Angebot Carport" in neu.replace("\r\n ", "").replace("\\", "")
    assert neu.replace("\r\n ", "").count(termin_notiz.texte.text("de", "termin_notiz.anfang")) == 1
    assert ohne_beschreibung(neu) == ohne_beschreibung(vorher_a) and "Hallo zusammen" in beschreibung(neu)
    assert welt.q.text("b.ics") == vorher_b and len(welt.q.puts()) == 1


def test_ac2_ac9_zweiter_lauf_schreibt_nichts_und_die_eigene_aenderung_ist_keine_terminaenderung(welt):
    welt.q.setzen("a.ics", ical("t-1"))
    welt.lauf()
    assert len(welt.q.puts()) == 1
    konto, zahlen = welt.lauf()  # Abruf sieht den neuen ETag und den Abschnitt
    assert (zahlen["aufgenommen"], zahlen["geaendert"]) == (0, 0)
    assert len(welt.q.puts()) == 1 and welt.q.dateien["a.ics"][1] == 2


def test_ac4_serien_abgesagte_vergangene_und_termine_ohne_externe_person_bleiben_unberuehrt(welt):
    welt.q.setzen("serie.ics", ical("t-1", extra="RRULE:FREQ=WEEKLY;COUNT=3"))
    welt.q.setzen("abgesagt.ics", ical("t-2", extra="STATUS:CANCELLED"))
    welt.q.setzen("alt.ics", ical("t-3", beginn="20260601T100000Z"))
    welt.q.setzen("intern.ics", ical("t-4", gaeste=("robin@keller.example",)))
    vorher = {n: welt.q.text(n) for n in welt.q.dateien}
    welt.lauf()
    assert welt.q.puts() == [] and {n: welt.q.text(n) for n in welt.q.dateien} == vorher


def test_ac4_wird_ein_termin_abgesagt_verschwindet_sein_abschnitt(welt):
    welt.q.setzen("a.ics", ical("t-1", beschreibung="Hallo zusammen"))
    welt.lauf()
    assert "Jonas Albrecht" in welt.q.text("a.ics")
    welt.q.setzen("a.ics", welt.q.text("a.ics").replace("SEQUENCE:2", "SEQUENCE:3\r\nSTATUS:CANCELLED"))
    welt.lauf()
    assert "Jonas" not in welt.q.text("a.ics") and "Hallo zusammen" in beschreibung(welt.q.text("a.ics"))


def test_ac4_ein_vergangener_termin_wird_nicht_neu_beschrieben_sein_abschnitt_bleibt_solange_es_angaben_gibt(welt):
    welt.q.setzen("a.ics", ical("t-1", beginn="20260611T100000Z"))
    welt.lauf()
    assert "Jonas Albrecht" in welt.q.text("a.ics")
    welt.s.woher_setzen(welt.jonas, "kennen sich aus dem Chor")
    asyncio.run(notiz_job.notizen_abgleichen(welt.s, 1, welt.zugang(), jetzt=datetime(2026, 6, 20, tzinfo=timezone.utc)))
    assert WOHER in welt.q.text("a.ics").replace("\r\n ", "") and len(welt.q.puts()) == 1


def test_ac5_nicht_fuer_claude_und_vergessen_erscheinen_nie_ein_abschnitt_nur_mit_ihnen_verschwindet(welt):
    lea = welt.person(LEA, "Fahrplan")
    welt.q.setzen("a.ics", ical("t-1", gaeste=("jonas@lindenhof.example", "lea@hafen.example")))
    welt.q.setzen("b.ics", ical("t-2", gaeste=("jonas@lindenhof.example",)))
    welt.lauf()
    assert "Lea Brandt" in welt.q.text("a.ics") and "Jonas Albrecht" in welt.q.text("b.ics")
    welt.s.person_aendern(lea, {"nicht_fuer_claude": True})
    welt.s.person_vergessen(welt.jonas)
    welt.lauf()
    for n in ("a.ics", "b.ics"):
        assert "Lea" not in welt.q.text(n) and "Jonas Albrecht" not in welt.q.text(n) and termin_notiz.texte.text("de", "termin_notiz.anfang") not in welt.q.text(n)


def test_ac5_eine_verborgene_person_laesst_die_anderen_im_abschnitt(welt):
    lea = welt.person(LEA, "Fahrplan")
    welt.q.setzen("a.ics", ical("t-1", gaeste=("jonas@lindenhof.example", "lea@hafen.example")))
    welt.s.person_aendern(lea, {"nicht_fuer_claude": True})
    welt.lauf()
    text = welt.q.text("a.ics")
    assert "Jonas Albrecht" in text and "Lea" not in text


def test_ac5_ein_konto_nicht_fuer_claude_wird_nie_beschrieben(welt):
    konto = abruf_kalender.konto_einrichten(welt.s, welt.zugang())
    welt.s.konto_nicht_fuer_claude(konto, True)
    welt.q.setzen("a.ics", ical("t-1"))
    welt.lauf()
    assert welt.q.puts() == []


def test_ac6_ohne_schalter_wird_nie_geschrieben(welt):
    welt.q.setzen("a.ics", ical("t-1"))
    welt.lauf(notiz=False)
    assert welt.q.puts() == [] and Kalender("k", "caldav", "https://x.example/", "b", "p", "t", "b", notiz=False).notiz is False


def test_ac6_abschalten_entfernt_alle_eigenen_abschnitte_der_rest_bleibt_und_der_zustand_ist_weg(welt):
    welt.q.setzen("a.ics", ical("t-1", beschreibung="Hallo zusammen"))
    welt.q.setzen("b.ics", ical("t-2", beginn="20260613T100000Z"))
    welt.q.setzen("c.ics", ical("t-3", gaeste=("robin@keller.example",), beschreibung="Nur Text"))
    welt.lauf()
    assert termin_notiz.texte.text("de", "termin_notiz.anfang") in welt.q.text("b.ics")
    konto, _ = welt.lauf(notiz=False)
    assert "Jonas" not in welt.q.text("a.ics") and "Hallo zusammen" in beschreibung(welt.q.text("a.ics"))
    assert "Jonas" not in welt.q.text("b.ics") and "Nur Text" in beschreibung(welt.q.text("c.ics"))
    assert [z for z in welt.s.schreibzustaende(konto) if z["pruefwert"]] == []
    puts = len(welt.q.puts())
    welt.lauf(notiz=False)
    assert len(welt.q.puts()) == puts  # ein weiterer Lauf bei nein ändert nichts


def test_ac6_abschalten_nach_geloeschtem_termin_loescht_den_zustand_trotzdem(welt):
    welt.q.setzen("a.ics", ical("t-1"))
    konto, _ = welt.lauf()
    del welt.q.dateien["a.ics"]
    welt.lauf(notiz=False)
    welt.lauf(notiz=False)
    assert welt.s.schreibzustaende(konto) == []


def test_ac6_ein_veralteter_termin_fehler_verhindert_das_entfernen_nicht_solange_der_termin_existiert(welt):
    welt.q.setzen("a.ics", ical("t-1"))
    konto, _ = welt.lauf()
    assert "Jonas" in welt.q.text("a.ics")
    welt.s.schreibzustand_setzen(konto, "t-1", "", fehler="termin")  # ein einmaliges 404 früher; der Termin ist inzwischen wieder da
    welt.lauf(notiz=False)
    assert "Jonas" not in welt.q.text("a.ics")
    assert [z for z in welt.s.schreibzustaende(konto) if z["pruefwert"]] == []


def test_ac7_ein_an_der_quelle_geloeschter_termin_hinterlaesst_keine_dauerhafte_fehleranzeige(welt):
    welt.q.setzen("a.ics", ical("t-1"))
    konto, _ = welt.lauf()
    del welt.q.dateien["a.ics"]
    welt.lauf()
    welt.lauf()
    assert welt.s.schreibzustaende(konto) == []


def test_ac1_ein_fremd_ersetzter_oder_wiedergekehrter_termin_bekommt_den_abschnitt_neu(welt):
    welt.q.setzen("a.ics", ical("t-1"))
    welt.lauf()
    assert "Jonas" in welt.q.text("a.ics")
    welt.q.setzen("a.ics", ical("t-1", beschreibung="Neu von Hand"))  # fremder Editor ersetzt die Beschreibung, der ETag ändert sich
    welt.lauf()
    assert "Jonas" in welt.q.text("a.ics") and "Neu von Hand" in beschreibung(welt.q.text("a.ics"))
    puts = len(welt.q.puts())
    welt.lauf()
    assert len(welt.q.puts()) == puts  # danach ruht es wieder


def test_ac7_nur_get_und_put_mit_if_match_ein_schreibfehler_stoppt_den_abruf_nicht(welt):
    welt.q.setzen("a.ics", ical("t-1"))
    welt.q.put_status = 500
    konto, zahlen = welt.lauf()
    assert zahlen["aufgenommen"] == 1  # der Abruf blieb grün
    assert welt.s.schreibzustand(konto, "t-1", "")["fehler"] == "antwort" and PASSWORT not in str(welt.s.schreibzustaende(konto))
    assert notiz_job.notiz_fehler(welt.s, konto) == 1
    welt.q.put_status = None
    welt.lauf()
    assert notiz_job.notiz_fehler(welt.s, konto) == 0 and "Jonas Albrecht" in welt.q.text("a.ics")
    assert {a[0] for a in welt.q.anfragen} <= {"GET", "PUT", "PROPFIND", "REPORT"}
    assert all(a[2].get("If-Match") for a in welt.q.puts())


def test_ac7_ein_fehler_im_job_laesst_den_abruf_gruen(welt, monkeypatch):
    async def kaputt(*a, **k):
        raise RuntimeError("erfunden")
    monkeypatch.setattr(notiz_job, "notizen_abgleichen", kaputt)
    welt.q.setzen("a.ics", ical("t-1"))
    _, zahlen = welt.lauf()
    assert zahlen["aufgenommen"] == 1 and welt.q.puts() == []


def test_ac7_der_job_blockiert_die_schleife_nicht_netzaufrufe_laufen_im_thread(welt, monkeypatch):
    from inbox import schreiben_kalender
    threads = []
    echt = schreiben_kalender._netz
    monkeypatch.setattr(schreiben_kalender, "_netz", lambda *a: (threads.append(threading.current_thread()), echt(*a))[1])
    welt.q.setzen("a.ics", ical("t-1"))
    welt.lauf()
    assert threads and all(t is not threading.main_thread() for t in threads)


def test_fehleranzeige_der_konten_nennt_die_zahl_der_nicht_geschriebenen_notizen(tmp_path):
    from aiohttp.test_utils import TestClient, TestServer
    from inbox.dienst import app_bauen
    from inbox.einstellungen import Einstellungen
    pfad = str(tmp_path / "d.sqlite")
    s = Speicher(pfad)
    konto = s.konto_anlegen({"kanal": "kalender", "kurzname": "kal-privat", "bezeichnung": "Kalender privat"})["id"]
    s.schreibzustand_setzen(konto, "t-1", "", adresse="http://127.0.0.1:1/x", fehler="veraendert")
    s.schreibzustand_setzen(konto, "t-2", "", adresse="http://127.0.0.1:1/y")
    s.schliessen()

    async def lauf():
        async with TestClient(TestServer(app_bauen(Einstellungen(daten=pfad, schluessel="ein-langer-erfundener-schluessel-0123456789")))) as c:
            antwort = await c.get("/api/konten", headers={"Authorization": "Bearer ein-langer-erfundener-schluessel-0123456789"})
            return (await antwort.json())["konten"]
    konten = asyncio.run(lauf())
    assert konten[0]["notiz_fehler"] == 1


def test_wunsch_laesst_den_dienst_je_person_und_nur_eigene_termine(welt, monkeypatch):
    """#490: Die Angaben zur Person eines Termins kosten je Person einige Millisekunden; an der Instanz brauchte ein Termin mit vielen
    Gästen bis 280 ms, der ganze Wunsch 0,35 s am Stück. Jetzt kommt der Dienst nach jeder Person dran, und gelesen werden nur die
    Termine des eigenen Kontos."""
    welt.person(LEA, "Hafenfest")
    welt.q.setzen("a.ics", ical("t-1", gaeste=("jonas@lindenhof.example", "lea@hafen.example")))
    konto, _ = welt.lauf()
    fremd = welt.s.konto_anlegen({"kanal": "kalender", "kurzname": "kal-fremd", "bezeichnung": "Fremd"})["id"]
    welt.s.termin_aufnehmen(fremd, {"kennung": "f-1", "titel": "Fremd", "beginn": "2026-06-12T10:00:00Z", "teilnehmer": [JONAS]})
    takte, gesehen, termine = [0], [], []
    person, alle = welt.s.person, welt.s.termine
    monkeypatch.setattr(welt.s, "person", lambda *a, **k: gesehen.append(takte[0]) or person(*a, **k))
    monkeypatch.setattr(welt.s, "termine", lambda *a, **k: termine.extend(alle(*a, **k)) or alle(*a, **k))

    async def wunsch():
        async def ticken():
            while True:
                takte[0] += 1
                await asyncio.sleep(0)
        nebenher = asyncio.create_task(ticken())
        try:
            return await notiz_job._wunsch(welt.s, konto, JETZT)
        finally:
            nebenher.cancel()
    wunsch_, _ = asyncio.run(wunsch())
    assert list(wunsch_) == [("t-1", "")] and "Lea Brandt" in wunsch_["t-1", ""]
    assert len(gesehen) == 2 and gesehen[0] != gesehen[1]
    assert {t["konto"]["id"] for t in termine} == {konto}
