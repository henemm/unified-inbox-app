"""Schreiben der Notiz in einen Termin (inbox/schreiben_kalender.py, Paket P2a von #76) gegen einen Ersatz-Server.

Die Kennungen AC-… verweisen auf docs/specs/feature/termin-angaben-zur-person.md. Alle Termine, Namen und Adressen sind erfunden.
"""
import ast
import base64
import http.server
import threading
from pathlib import Path

import pytest

from inbox import einstellungen as einstellungen_modul, konnektor, schreiben_kalender, termin_notiz
from inbox.abruf_mail import Gestoert
from inbox.einstellungen import Kalender
from inbox.regeln import Fehler
from inbox.speicher import Speicher

BENUTZER, PASSWORT = "tina@example.org", "erfundenes-app-passwort"
PFAD = "/dav/kal/privat/a.ics"
JONAS = {"name": "Jonas Albrecht", "woher": "bekannt seit März über LinkedIn", "zuletzt": "Angebot Carport; Preis, Termin"}
ABSCHNITT = termin_notiz.abschnitt([JONAS])


def ical(beschreibung: str | None, ende: str = "\r\n") -> str:
    zeilen = ["BEGIN:VCALENDAR", "VERSION:2.0", "BEGIN:VEVENT", "UID:t-1", "DTSTART:20261212T100000Z", "DTEND:20261212T110000Z",
              "SUMMARY:Besprechung", "SEQUENCE:3", "ORGANIZER;CN=Jonas:mailto:jonas@example.org",
              "ATTENDEE;PARTNSTAT=ACCEPTED:mailto:tina@example.org"]
    if beschreibung is not None:
        zeilen.append(beschreibung)
    zeilen += ["BEGIN:VALARM", "ACTION:DISPLAY", "DESCRIPTION:Erinnerung", "TRIGGER:-PT15M", "END:VALARM", "END:VEVENT", "END:VCALENDAR"]
    return ende.join(zeilen) + ende


class Quelle:
    """Ein nachgestellter CalDAV-Server mit einer Datei: GET liefert Inhalt und ETag, PUT prüft If-Match."""

    def __init__(self, inhalt: str):
        self.inhalt, self.zaehler, self.anfragen, self.vor_put = inhalt.encode(), 1, [], None
        q = self

        class H(http.server.BaseHTTPRequestHandler):
            def _alles(self):
                laenge = int(self.headers.get("Content-Length") or 0)
                koerper = self.rfile.read(laenge) if laenge else b""
                q.anfragen.append((self.command, self.path, dict(self.headers), koerper))
                if self.headers.get("Authorization") != "Basic " + base64.b64encode(f"{BENUTZER}:{PASSWORT}".encode()).decode():
                    return self._senden(401)
                if self.path == "/umleitung":
                    self.send_response(302)
                    self.send_header("Location", "http://localhost:1/fremd")
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                if self.path != PFAD:
                    return self._senden(404)
                if self.command == "GET":
                    return self._senden(200, q.inhalt, {"ETag": f'"v{q.zaehler}"'})
                if self.command == "PUT":
                    if q.vor_put:
                        q.vor_put()
                    if self.headers.get("If-Match") != f'"v{q.zaehler}"':
                        return self._senden(412)
                    q.inhalt, q.zaehler = koerper, q.zaehler + 1
                    return self._senden(204, b"", {"ETag": f'"v{q.zaehler}"'})
                self._senden(405)

            do_GET = do_PUT = do_DELETE = do_PROPFIND = _alles

            def _senden(self, code, roh=b"", kopf=None):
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

    def verben(self):
        return [a[0] for a in self.anfragen]

    def puts(self):
        return [a for a in self.anfragen if a[0] == "PUT"]


@pytest.fixture
def aufbau(tmp_path):
    speicher = Speicher(str(tmp_path / "t.sqlite"))
    quellen = []

    def machen(inhalt, passwort=PASSWORT, art="caldav"):
        q = Quelle(inhalt)
        quellen.append(q)
        zugang = Kalender("kal-privat", art, q.adresse + "/dav/", BENUTZER, passwort, "Privat", "Kalender privat", "Europe/Berlin")
        konto = next((k["id"] for k in speicher.konten() if k["kurzname"] == "kal-privat"), None) or speicher.konto_anlegen(
            {"kanal": "kalender", "kurzname": "kal-privat", "bezeichnung": "Kalender privat"})["id"]
        speicher.schreibzustand_setzen(konto, "t-1", "", adresse=q.adresse + PFAD, etag='"v1"')
        return q, zugang, konto

    yield machen, speicher
    for q in quellen:
        q.server.shutdown()
        q.server.server_close()
    speicher.schliessen()


def setzen(speicher, konto, zugang, abschnitt=ABSCHNITT):
    return schreiben_kalender.notiz_setzen(speicher, konto, zugang, "t-1", "", abschnitt)


def ohne_beschreibung(text: str) -> list[str]:
    """Alle Zeilen außer DESCRIPTION auf oberster Ebene des Termins (ohne die gefalteten Fortsetzungen)."""
    zeilen = text.replace("\r\n ", "").split("\r\n")
    return [z for z in zeilen if not z.startswith("DESCRIPTION:Besprechung") and not z.startswith("DESCRIPTION:Hallo")
            and "Unified Inbox" not in z]


def beschreibung(text: str) -> str:
    zeile = next(z for z in text.replace("\r\n ", "").split("\r\n") if z.startswith("DESCRIPTION:") and z != "DESCRIPTION:Erinnerung")
    return schreiben_kalender._entmaskieren(zeile.split(":", 1)[1])


def test_ac1_abschnitt_wird_gesetzt_alles_andere_bleibt_byte_genau(aufbau):
    machen, speicher = aufbau
    vorher = ical("DESCRIPTION:Hallo\\nund bis dann")
    q, zugang, konto = machen(vorher)
    assert setzen(speicher, konto, zugang)["ergebnis"] == "geschrieben"
    nachher = q.inhalt.decode()
    assert beschreibung(nachher) == termin_notiz.einsetzen("Hallo\nund bis dann", ABSCHNITT)
    rest_vorher = [z for z in vorher.split("\r\n") if not z.startswith("DESCRIPTION:Hallo")]
    assert [z for z in nachher.replace("\r\n ", "").split("\r\n") if not z.startswith("DESCRIPTION:Hallo")] == rest_vorher
    assert all(len(z.encode()) <= 75 for z in nachher.split("\r\n")), "Zeilen sind gefaltet"
    assert "SEQUENCE:3" in nachher and "ATTENDEE;PARTNSTAT=ACCEPTED:mailto:tina@example.org" in nachher


def test_fehlende_beschreibung_wird_neu_angelegt_erinnerung_bleibt(aufbau):
    machen, speicher = aufbau
    vorher = ical(None, "\n")
    q, zugang, konto = machen(vorher)
    setzen(speicher, konto, zugang)
    nachher = q.inhalt.decode()
    assert beschreibung(nachher.replace("\n", "\r\n")) == ABSCHNITT and "\r\n" not in nachher
    assert "DESCRIPTION:Erinnerung" in nachher
    assert nachher.replace("\n ", "").split("\n").index("BEGIN:VALARM") > nachher.replace("\n ", "").split("\n").index(
        next(z for z in nachher.replace("\n ", "").split("\n") if z.startswith("DESCRIPTION:") and "Unified" in z))


def test_ac1_zustand_nach_dem_schreiben(aufbau):
    machen, speicher = aufbau
    q, zugang, konto = machen(ical("DESCRIPTION:Hallo"))
    setzen(speicher, konto, zugang)
    z = speicher.schreibzustand(konto, "t-1", "")
    assert z["etag"] == '"v2"' and z["pruefwert"] == termin_notiz.pruefwert(ABSCHNITT) and z["fehler"] == "" and z["zeit"]
    assert PASSWORT not in str(z) and "Albrecht" not in str(z)


def test_ac2_zweiter_lauf_schreibt_nichts_kein_put_auch_kein_get(aufbau):
    machen, speicher = aufbau
    q, zugang, konto = machen(ical("DESCRIPTION:Hallo"))
    setzen(speicher, konto, zugang)
    anzahl, inhalt = len(q.anfragen), q.inhalt
    assert setzen(speicher, konto, zugang)["ergebnis"] == "unveraendert"
    assert len(q.anfragen) == anzahl and q.inhalt == inhalt and q.zaehler == 2


def test_gleicher_inhalt_ohne_zustand_wird_gelesen_aber_nicht_geschrieben(aufbau):
    machen, speicher = aufbau
    q, zugang, konto = machen(ical("DESCRIPTION:" + schreiben_kalender._maskieren(termin_notiz.einsetzen("Hallo", ABSCHNITT))))
    assert setzen(speicher, konto, zugang)["ergebnis"] == "unveraendert"
    assert q.verben() == ["GET"] and q.zaehler == 1
    assert speicher.schreibzustand(konto, "t-1", "")["pruefwert"] == termin_notiz.pruefwert(ABSCHNITT)


def test_ac3_geaenderte_angaben_ersetzen_nur_den_bereich(aufbau):
    machen, speicher = aufbau
    q, zugang, konto = machen(ical("DESCRIPTION:Davor"))
    setzen(speicher, konto, zugang)
    neu = termin_notiz.abschnitt([{**JONAS, "zuletzt": "Rechnung"}])
    assert setzen(speicher, konto, zugang, neu)["ergebnis"] == "geschrieben"
    text = beschreibung(q.inhalt.decode())
    assert text == termin_notiz.einsetzen("Davor", neu) and text.count("Unified Inbox ---") == 2 and "Carport" not in text


def test_ac4_entfernen_laesst_den_uebrigen_text_und_ohne_abschnitt_kein_put(aufbau):
    machen, speicher = aufbau
    q, zugang, konto = machen(ical("DESCRIPTION:Davor"))
    setzen(speicher, konto, zugang)
    assert setzen(speicher, konto, zugang, "")["ergebnis"] == "geschrieben"
    assert beschreibung(q.inhalt.decode()) == "Davor"
    assert speicher.schreibzustand(konto, "t-1", "")["pruefwert"] == ""
    puts = len(q.puts())
    assert setzen(speicher, konto, zugang, "")["ergebnis"] == "unveraendert" and len(q.puts()) == puts


def test_ac7_put_nur_mit_if_match_bei_412_einmal_neu_lesen(aufbau):
    machen, speicher = aufbau
    q, zugang, konto = machen(ical("DESCRIPTION:Hallo"))
    einmal = []

    def dazwischen():  # jemand anderes ändert den Termin, einmal
        if not einmal:
            einmal.append(1)
            q.inhalt, q.zaehler = q.inhalt.replace(b"Besprechung", b"Besprechung neu"), q.zaehler + 1

    q.vor_put = dazwischen
    assert setzen(speicher, konto, zugang)["ergebnis"] == "geschrieben"
    assert q.verben() == ["GET", "PUT", "GET", "PUT"] and b"Besprechung neu" in q.inhalt
    assert all(p[2].get("If-Match") for p in q.puts()) and q.puts()[0][2]["If-Match"] != q.puts()[1][2]["If-Match"]


def test_ac7_bleibt_der_konflikt_bleibt_der_termin_unberuehrt(aufbau):
    machen, speicher = aufbau
    q, zugang, konto = machen(ical("DESCRIPTION:Hallo"))

    def immer():
        q.zaehler += 1

    q.vor_put = immer
    vorher = q.inhalt
    ergebnis = setzen(speicher, konto, zugang)
    assert ergebnis["ergebnis"] == "fehler" and ergebnis["fehler"] == "veraendert"
    assert q.inhalt == vorher and q.verben() == ["GET", "PUT", "GET", "PUT"]
    z = speicher.schreibzustand(konto, "t-1", "")
    assert z["fehler"] == "veraendert" and z["pruefwert"] == ""


def test_ohne_etag_im_get_wird_nie_geschrieben(aufbau, monkeypatch):
    machen, speicher = aufbau
    q, zugang, konto = machen(ical("DESCRIPTION:Hallo"))
    monkeypatch.setattr(schreiben_kalender, "_http", lambda *a, **k: (200, {}, q.inhalt))
    assert setzen(speicher, konto, zugang)["fehler"] == "antwort"
    assert not q.puts()


def test_fehler_stehen_ohne_zugangsdaten_und_inhalt_im_zustand(aufbau):
    machen, speicher = aufbau
    q, zugang, konto = machen(ical("DESCRIPTION:Hallo"), passwort="falsches-passwort")
    ergebnis = setzen(speicher, konto, zugang)
    assert ergebnis == {"ergebnis": "fehler", "fehler": "anmeldung"}
    z = speicher.schreibzustand(konto, "t-1", "")
    assert z["fehler"] == "anmeldung" and "falsches" not in str(z) and z["etag"] == '"v1"'
    assert not q.puts()


def test_ohne_adresse_im_zustand_wird_nichts_gesendet(aufbau):
    machen, speicher = aufbau
    q, zugang, konto = machen(ical("DESCRIPTION:Hallo"))
    speicher.schreibzustand_setzen(konto, "t-2", "", etag='"x"')
    assert schreiben_kalender.notiz_setzen(speicher, konto, zugang, "t-2", "", ABSCHNITT)["fehler"] == "adresse"
    assert schreiben_kalender.notiz_setzen(speicher, konto, zugang, "unbekannt", "", ABSCHNITT)["fehler"] == "adresse"
    assert not q.anfragen


def test_ac10_nur_get_und_put_nur_caldav_nur_eigener_host(aufbau):
    machen, speicher = aufbau
    q, zugang, konto = machen(ical("DESCRIPTION:Hallo"))
    for verb in ("DELETE", "PROPFIND", "POST", "REPORT", "get"):
        with pytest.raises(Gestoert):
            schreiben_kalender._http(zugang, verb, q.adresse + PFAD)
    with pytest.raises(Gestoert):
        schreiben_kalender._http(zugang, "GET", "http://localhost:1/fremd")
    with pytest.raises(Gestoert):
        schreiben_kalender._http(zugang, "GET", "https://caldav.example.org/dav/")
    assert not q.anfragen
    for art in ("abo", "google"):
        q2, z2, k2 = machen(ical("DESCRIPTION:Hallo"), art=art)
        assert setzen(speicher, k2, z2)["fehler"] == "art" and not q2.anfragen
    with pytest.raises(Gestoert):  # Weiterleitung aus dem Host wird nicht befolgt
        schreiben_kalender._http(zugang, "GET", q.adresse + "/umleitung")


def test_zeilenfaltung_und_maskierung_roundtrip(aufbau):
    machen, speicher = aufbau
    lang = "DESCRIPTION:Erste\\, Zeile mit Semikolon\\; und Umlaut ä\\nZweite " + "ö" * 90 + "\r\n \\\\ Rest"
    q, zugang, konto = machen(ical(lang))
    setzen(speicher, konto, zugang)
    text = beschreibung(q.inhalt.decode())
    erwartet = "Erste, Zeile mit Semikolon; und Umlaut ä\nZweite " + "ö" * 90 + "\\ Rest"
    assert text == termin_notiz.einsetzen(erwartet, ABSCHNITT)
    assert all(len(z.encode()) <= 75 for z in q.inhalt.decode().split("\r\n"))
    assert "\\," in q.inhalt.decode().replace("\r\n ", "") and "ö" * 90 in q.inhalt.decode().replace("\r\n ", "")


def test_beschreibung_mit_parametern_bleibt_mit_parametern(aufbau):
    machen, speicher = aufbau
    q, zugang, konto = machen(ical('DESCRIPTION;LANGUAGE=de;X-ZIEL="a:b":Hallo'))
    setzen(speicher, konto, zugang)
    assert 'DESCRIPTION;LANGUAGE=de;X-ZIEL="a:b":Hallo\\n\\n--- Unified Inbox' in q.inhalt.decode().replace("\r\n ", "")


def test_schalter_notiz_vorgabe_nein_ja_nein_ungueltig_fehlerart_kalender():
    basis = {"INBOX_KALENDER": "kal", "INBOX_KALENDER_KAL_ART": "caldav", "INBOX_KALENDER_KAL_ADRESSE": "https://caldav.example.org/",
             "INBOX_KALENDER_KAL_BENUTZER": BENUTZER, "INBOX_KALENDER_KAL_PASSWORT": PASSWORT, "INBOX_KALENDER_KAL_TITEL": "Privat"}
    laden = einstellungen_modul.laden
    assert laden(basis).kalender[0].notiz is False
    assert laden({**basis, "INBOX_KALENDER_KAL_NOTIZ": "nein"}).kalender[0].notiz is False
    assert laden({**basis, "INBOX_KALENDER_KAL_NOTIZ": "ja"}).kalender[0].notiz is True
    with pytest.raises(Fehler) as f:
        laden({**basis, "INBOX_KALENDER_KAL_NOTIZ": "vielleicht"})
    assert f.value.art == "kalender" if hasattr(f.value, "art") else "kalender" in str(f.value)


def test_ac10_konnektor_hat_kein_schreibwerkzeug_fuer_kalender_und_bindet_es_nicht_ein():
    quelle = Path(konnektor.__file__).read_text(encoding="utf-8")
    module = {n.module or "" for n in ast.walk(ast.parse(quelle)) if isinstance(n, ast.ImportFrom)}
    module |= {a.name for n in ast.walk(ast.parse(quelle)) if isinstance(n, ast.Import) for a in n.names}
    assert not [m for m in module if "schreiben_kalender" in m]
    assert "schreiben_kalender" not in quelle and "termin_notiz" not in quelle
    assert not [n for n in konnektor.WERKZEUGE if ("termin" in n or "kalender" in n) and any(v in n for v in ("schreib", "notiz", "setzen", "aender"))]
