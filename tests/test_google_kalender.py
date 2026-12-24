"""Dienstlicher Google-Kalender über die Schnittstelle (inbox/google_kalender.py) gegen einen nachgestellten Google-Dienst.

Die Kennungen AC-… verweisen auf docs/specs/fast/google-kalender.md. Alle Termine, Namen, Adressen und Schlüssel sind erfunden.

Festgelegte Schnittstelle (die Umsetzung trifft genau diese Namen):
- inbox.einstellungen.Kalender: neue Felder hinter `zeitzone` (also nur als Schlüsselwort): `client_id: str = ""`,
  `client_geheimnis: str = field(default="", repr=False)`, `erneuerung: str = field(default="", repr=False)`.
  Art `google` liest INBOX_KALENDER_<NAME>_CLIENT_ID, _CLIENT_GEHEIMNIS, _ERNEUERUNG (Pflicht); _ADRESSE ist optional,
  Vorgabe `einstellungen.GOOGLE_ADRESSE` = "https://www.googleapis.com/calendar/v3/calendars/primary/events".
- inbox.google_kalender (Modulkonstanten werden zur Laufzeit gelesen; die Tests ersetzen sie per monkeypatch):
  TOKEN_ADRESSE = "https://oauth2.googleapis.com/token", ANMELDE_ADRESSE = "https://accounts.google.com/o/oauth2/v2/auth",
  BEREICH = "https://www.googleapis.com/auth/calendar.events.readonly", ANMELDE_PORT (fester Port der Anmeldehilfe).
  `ical_text(ereignisse: list[dict]) -> str`: ein VCALENDAR mit einem VEVENT je Ereignis der Schnittstelle.
  `ical_texte(zugang: Kalender, von: datetime, bis: datetime) -> list[str]`: Abruf wie `abruf_kalender.ical_texte`,
  Störungen als `abruf_mail.Gestoert` mit Grund.
  `anmeldehilfe(client: str, ziel: str, kurzname: str, *, port: int = ANMELDE_PORT) -> http.server.HTTPServer`: ein noch
  nicht laufender Server auf 127.0.0.1 (port 0: frei gewählt); GET / leitet zu Google, die Rückkehradresse (redirect_uri)
  liegt auf demselben Server. Wer ihn baut, betreibt ihn (serve_forever oder handle_request).
  `main(argv: list[str]) -> int`: --client, --ziel, --kurzname; baut den Server über `anmeldehilfe(...)` (port nur als
  Schlüsselwort), gibt die Startadresse aus und endet nach erfolgreicher Rückkehr mit 0.
- inbox.abruf_kalender.abrufen: bei Art `google` kommen die Texte aus `google_kalender.ical_texte`.
- Textkatalog (texte_de, texte_en): "google.anmeldung_fertig" (Rückkehrseite), "google.anmeldung_fehler" (Fehlerseite).
"""
import asyncio
import base64
import hashlib
import html
import http.server
import importlib
import json
import re
import stat
import threading
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from urllib.parse import parse_qs, parse_qsl, urlencode, urlsplit

import pytest

from inbox import abruf_kalender, abruf_mail, einstellungen as einstellungen_modul, kalender, texte
from inbox.einstellungen import Kalender
from inbox.regeln import Fehler

JETZT = datetime(2026, 6, 10, 12, tzinfo=timezone.utc)
VON, BIS = abruf_kalender.monate_versetzt(JETZT, -24), abruf_kalender.monate_versetzt(JETZT, 12)  # wie in abrufen
CLIENT_ID = "123-erfunden.apps.googleusercontent.com"
GEHEIMNIS = "erfundenes-client-geheimnis"
ERNEUERUNG = "1//erfundener-erneuerungsschluessel"
ZEICHEN = "ya29.erfundenes-zugangszeichen"
CODE = "4/erfundener-anmeldecode"
BEREICH = "https://www.googleapis.com/auth/calendar.events.readonly"
KALENDER_PFAD = "/calendar/v3/calendars/primary/events"
STANDARD_ADRESSE = "https://www.googleapis.com" + KALENDER_PFAD
# So sieht die Datei aus, die Google für eine Desktop-App herunterladen lässt. Die Adressen darin zeigen ins Leere:
# Die Anmeldehilfe nimmt ihre eigenen (Modulkonstanten).
CLIENT_DATEI = {"installed": {"client_id": CLIENT_ID, "project_id": "erfundenes-projekt",
                              "auth_uri": "https://anmeldung.beispiel.test/auth", "token_uri": "https://anmeldung.beispiel.test/token",
                              "client_secret": GEHEIMNIS, "redirect_uris": ["http://localhost"]}}
ZUGANG_OHNE_ERNEUERUNG = {"access_token": ZEICHEN, "expires_in": 3599, "scope": BEREICH, "token_type": "Bearer"}
ZUGANG_MIT_ERNEUERUNG = {**ZUGANG_OHNE_ERNEUERUNG, "refresh_token": ERNEUERUNG}


def zeit(text):
    return {"dateTime": text, "timeZone": "Europe/Berlin"}


def ereignis(uid, beginn, ende, titel, **mehr):
    """Ein Ereignis, wie es die Schnittstelle liefert (Auszug der Felder)."""
    return {"kind": "calendar#event", "id": uid.split("@")[0].replace("-", ""), "status": "confirmed", "iCalUID": uid,
            "sequence": 0, "summary": titel, "start": beginn, "end": ende, "eventType": "default", **mehr}


def einfach(uid, tag, titel):
    return ereignis(uid, zeit(f"2026-06-{tag}T10:00:00+02:00"), zeit(f"2026-06-{tag}T11:00:00+02:00"), titel)


BESPRECHUNG = ereignis(
    "b-1@google.com", zeit("2026-06-12T10:00:00+02:00"), zeit("2026-06-12T11:00:00+02:00"), "Planung Herbst",
    location="Haus 2, Raum Blau",
    organizer={"email": "tina.muster@firma.beispiel.test", "displayName": "Tina Muster", "self": True},
    creator={"email": "tina.muster@firma.beispiel.test", "self": True},
    attendees=[
        {"email": "tina.muster@firma.beispiel.test", "displayName": "Tina Muster", "organizer": True, "self": True,
         "responseStatus": "accepted"},
        {"email": "ina.weber@firma.beispiel.test", "displayName": "Ina Weber", "responseStatus": "needsAction"},
        {"email": "jo.berg@kunde.beispiel.test", "displayName": "Jo Berg", "responseStatus": "tentative"},
        {"email": "lea.kurz@kunde.beispiel.test", "responseStatus": "declined"},
        {"email": "raum-blau@firma.beispiel.test", "displayName": "Raum Blau", "resource": True, "responseStatus": "accepted"},
    ])


class Google:
    """Ein nachgestellter Google-Dienst: Token-Adresse /token, Kalender unter KALENDER_PFAD, eine Weiterleitung /umleitung."""

    def __init__(self):
        self.seiten = [[]]  # je Seite die Ereignisse
        self.endlos = False  # jede Seite verweist auf eine weitere
        self.token_antwort = (200, ZUGANG_OHNE_ERNEUERUNG)
        self.kalender_antwort = None  # (Status, Körper) statt der Seiten
        self.anfragen = []  # (Methode, Pfad mit Anfrage, Authorization, Körper)
        q = self

        class H(http.server.BaseHTTPRequestHandler):
            def _alles(self):
                laenge = int(self.headers.get("Content-Length") or 0)
                koerper = self.rfile.read(laenge).decode() if laenge else ""
                q.anfragen.append((self.command, self.path, self.headers.get("Authorization"), koerper))
                teile = urlsplit(self.path)
                if teile.path == "/token":
                    return self._senden(*q.token_antwort) if self.command == "POST" else self._senden(405, {})
                if teile.path == "/umleitung":
                    self.send_response(302)
                    self.send_header("Location", f"http://localhost:{q.server.server_port}/fremd")
                    self.end_headers()
                    return
                if teile.path != KALENDER_PFAD:
                    return self._senden(404, {"error": {"code": 404, "message": "Not Found"}})
                if q.kalender_antwort is not None:
                    return self._senden(*q.kalender_antwort)
                if self.headers.get("Authorization") != "Bearer " + ZEICHEN:
                    return self._senden(401, {"error": {"code": 401, "message": "Invalid Credentials", "status": "UNAUTHENTICATED"}})
                marke = parse_qs(teile.query).get("pageToken", ["seite-0"])[0]
                nummer = int(marke.removeprefix("seite-"))
                if q.endlos:
                    return self._senden(200, {"kind": "calendar#events", "items": [], "nextPageToken": f"seite-{nummer + 1}"})
                antwort = {"kind": "calendar#events", "timeZone": "Europe/Berlin", "items": q.seiten[nummer]}
                if nummer + 1 < len(q.seiten):
                    antwort["nextPageToken"] = f"seite-{nummer + 1}"
                self._senden(200, antwort)

            do_GET = do_POST = do_PUT = do_PATCH = do_DELETE = _alles

            def _senden(self, code, koerper):
                roh = (koerper if isinstance(koerper, str) else json.dumps(koerper)).encode()
                self.send_response(code)
                self.send_header("Content-Type", "application/json; charset=UTF-8")
                self.send_header("Content-Length", str(len(roh)))
                self.end_headers()
                self.wfile.write(roh)

            def log_message(self, *a):
                pass

        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.adresse = f"http://127.0.0.1:{self.server.server_port}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def kalender_anfragen(self):
        return [a for a in self.anfragen if urlsplit(a[1]).path == KALENDER_PFAD]

    def token_anfragen(self):
        return [a for a in self.anfragen if urlsplit(a[1]).path == "/token"]


@pytest.fixture
def gk():
    """Das neue Modul; fehlt es, scheitert jeder Test einzeln."""
    return importlib.import_module("inbox.google_kalender")


@pytest.fixture
def google(gk, monkeypatch):
    g = Google()
    monkeypatch.setattr(gk, "TOKEN_ADRESSE", g.adresse + "/token")
    monkeypatch.setattr(gk, "ANMELDE_ADRESSE", g.adresse + "/auth")
    yield g
    g.server.shutdown()
    g.server.server_close()


def zugang(g, adresse=None):
    return Kalender("kal-dienst", "google", adresse or g.adresse + KALENDER_PFAD, bezeichnung="Kalender Dienst",
                    zeitzone="Europe/Berlin", client_id=CLIENT_ID, client_geheimnis=GEHEIMNIS, erneuerung=ERNEUERUNG)


def holen(speicher, z):
    konto = abruf_kalender.konto_einrichten(speicher, z)
    return konto, asyncio.run(abruf_kalender.abrufen(speicher, konto, z, jetzt=JETZT))


def alle(speicher):
    return [(t["titel"], t["beginn"]) for t in speicher.termine()]


def kurz(termine):
    return sorted((t["kennung"], t["folge"], t["beginn"], t["ende"], t["ganztags"]) for t in termine)


class _Halt(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a):
        return None


def ohne_weiterleitung(adresse):
    """(Status, Köpfe, Seite) wie ein Browser, der der Weiterleitung nicht folgt."""
    try:
        with urllib.request.build_opener(_Halt).open(adresse, timeout=5) as antwort:
            return antwort.status, antwort.headers, antwort.read().decode()
    except urllib.error.HTTPError as f:
        return f.code, f.headers, f.read().decode()


def zeigt(seite, schluessel):
    text = texte.text("de", schluessel)
    return text in seite or html.escape(text) in seite or html.escape(text, quote=False) in seite


def zeilen(ical):
    return re.split(r"\r\n|\n|\r", re.sub(r"\r?\n[ \t]", "", ical))


# ---- Abruf -----------------------------------------------------------------------------------------------------------

def test_ac1_termine_mit_veranstalter_und_teilnehmern_ohne_raeume(google, speicher):
    """GIVEN ein nachgestellter Google-Dienst mit zwei erfundenen Terminen, einer davon vom Betreiber angelegt mit drei
    Teilnehmern und einem Raum / WHEN ein Durchgang mit Art google läuft / THEN stehen beide Termine im Speicher, die
    Besprechung nennt Veranstalter und Teilnehmer mit Namen und Adresse, der Raum fehlt."""
    google.seiten = [[BESPRECHUNG, einfach("z-1@google.com", "13", "Zahnarzt")]]
    _, ergebnis = holen(speicher, zugang(google))
    assert ergebnis["aufgenommen"] == 2 and ergebnis["uebergangen"] == 0
    assert alle(speicher) == [("Planung Herbst", "2026-06-12T08:00:00Z"), ("Zahnarzt", "2026-06-13T08:00:00Z")]
    termin = speicher.termine()[0]
    assert termin["ende"] == "2026-06-12T09:00:00Z" and termin["ort"] == "Haus 2, Raum Blau"
    assert (termin["veranstalter"]["wert"], termin["veranstalter"]["name"]) == ("tina.muster@firma.beispiel.test", "Tina Muster")
    assert {(p["wert"], p["name"] or "") for p in termin["teilnehmer"]} == {
        ("tina.muster@firma.beispiel.test", "Tina Muster"), ("ina.weber@firma.beispiel.test", "Ina Weber"),
        ("jo.berg@kunde.beispiel.test", "Jo Berg"), ("lea.kurz@kunde.beispiel.test", "")}


ABO_TEXT = (
    "BEGIN:VCALENDAR\r\nPRODID:-//Google Inc//Google Calendar 70.9054//EN\r\nVERSION:2.0\r\nX-WR-TIMEZONE:Europe/Berlin\r\n"
    "BEGIN:VEVENT\r\nDTSTART;TZID=Europe/Berlin:20260612T100000\r\nDTEND;TZID=Europe/Berlin:20260612T110000\r\n"
    "UID:b-1@google.com\r\nSEQUENCE:0\r\nSUMMARY:Planung Herbst\r\nEND:VEVENT\r\n"
    "BEGIN:VEVENT\r\nDTSTART;TZID=Europe/Berlin:20260615T090000\r\nDTEND;TZID=Europe/Berlin:20260615T093000\r\n"
    "RRULE:FREQ=WEEKLY;COUNT=3\r\nUID:s-1@google.com\r\nSEQUENCE:0\r\nSUMMARY:Wochenrunde\r\nEND:VEVENT\r\n"
    "BEGIN:VEVENT\r\nDTSTART;TZID=Europe/Berlin:20260622T100000\r\nDTEND;TZID=Europe/Berlin:20260622T103000\r\n"
    "RECURRENCE-ID;TZID=Europe/Berlin:20260622T090000\r\nUID:s-1@google.com\r\nSEQUENCE:1\r\n"
    "SUMMARY:Wochenrunde (verschoben)\r\nEND:VEVENT\r\n"
    "BEGIN:VEVENT\r\nDTSTART;VALUE=DATE:20260620\r\nDTEND;VALUE=DATE:20260622\r\nUID:g-1@google.com\r\n"
    "SEQUENCE:0\r\nSUMMARY:Betriebsausflug\r\nEND:VEVENT\r\nEND:VCALENDAR\r\n")


def serie(tag, beginn, ende, titel):
    """Ein Einzeltermin der Serie s-1, wie ihn die Schnittstelle mit singleEvents=true liefert."""
    return ereignis("s-1@google.com", zeit(f"2026-06-{beginn}+02:00"), zeit(f"2026-06-{ende}+02:00"), titel,
                    id=f"s1_202606{tag}T070000Z", recurringEventId="s1", originalStartTime=zeit(f"2026-06-{tag}T09:00:00+02:00"))


SCHNITTSTELLE = [
    ereignis("b-1@google.com", zeit("2026-06-12T10:00:00+02:00"), zeit("2026-06-12T11:00:00+02:00"), "Planung Herbst"),
    serie("15", "15T09:00:00", "15T09:30:00", "Wochenrunde"),
    serie("22", "22T10:00:00", "22T10:30:00", "Wochenrunde (verschoben)") | {"sequence": 1},
    serie("29", "29T09:00:00", "29T09:30:00", "Wochenrunde"),
    ereignis("g-1@google.com", {"date": "2026-06-20"}, {"date": "2026-06-22"}, "Betriebsausflug"),
]


def test_ac2_abo_und_schnittstelle_ergeben_dieselben_termine(gk):
    """GIVEN derselbe Kalender einmal als Abo-Text und einmal als Antwort der Schnittstelle, mit einem gewöhnlichen
    Termin, einer Serie samt verschobenem Einzeltermin und einem ganztägigen / WHEN beide gelesen werden / THEN sind
    Kennung, Folge, Beginn, Ende und Ganztags gleich, ein Wechsel von abo auf google legt also nichts doppelt an."""
    abo = kalender.termine_lesen(ABO_TEXT, "Europe/Berlin", VON, BIS)
    schnittstelle = kalender.termine_lesen(gk.ical_text(SCHNITTSTELLE), "Europe/Berlin", VON, BIS)
    assert abo["uebergangen"] == schnittstelle["uebergangen"] == 0
    assert len(abo["termine"]) == 5
    assert kurz(schnittstelle["termine"]) == kurz(abo["termine"])
    assert ("s-1@google.com", "2026-06-22T07:00:00Z", "2026-06-22T08:00:00Z", "2026-06-22T08:30:00Z", False) in kurz(abo["termine"])
    assert ("g-1@google.com", "", "2026-06-20", "2026-06-21", True) in kurz(schnittstelle["termine"])


def test_ac3_zwei_seiten_werden_gelesen_und_der_abgleich_stimmt(google, speicher):
    """GIVEN eine Antwort über zwei Seiten / WHEN ein Durchgang läuft / THEN werden beide Seiten gelesen, ein zweiter
    Durchgang ändert nichts, und was an der Quelle fehlt, verschwindet im Zeitraum."""
    a, b, c = einfach("a-1@google.com", "11", "Arzt"), einfach("b-2@google.com", "12", "Bank"), einfach("c-3@google.com", "13", "Chor")
    google.seiten = [[a, b], [c]]
    _, z = holen(speicher, zugang(google))
    assert z["aufgenommen"] == 3 and [t for t, _ in alle(speicher)] == ["Arzt", "Bank", "Chor"]
    marken = [parse_qs(urlsplit(p).query).get("pageToken") for _, p, *_ in google.kalender_anfragen()]
    assert marken == [None, ["seite-1"]]
    _, z = holen(speicher, zugang(google))
    assert z["aufgenommen"] == z["geaendert"] == z["entfernt"] == 0
    google.seiten = [[a], [c]]
    _, z = holen(speicher, zugang(google))
    assert z["entfernt"] == 1 and [t for t, _ in alle(speicher)] == ["Arzt", "Chor"]


def test_ac3_endlose_seiten_sind_eine_kaputte_antwort(google, speicher):
    """GIVEN eine Schnittstelle, deren Seiten immer auf eine weitere verweisen / WHEN ein Durchgang läuft / THEN hört der
    Abruf nach höchstens 50 Seiten mit dem Grund antwort auf."""
    konto = abruf_kalender.konto_einrichten(speicher, zugang(google))
    google.endlos = True
    assert asyncio.run(abruf_mail.lauf(speicher, konto, zugang(google), abruf=abruf_kalender.abrufen, jetzt=JETZT)) == "antwort"
    assert 1 <= len(google.kalender_anfragen()) <= 50


def kontingent(grund):
    return {"error": {"errors": [{"domain": "usageLimits", "reason": grund, "message": "Rate Limit Exceeded"}],
                      "code": 403, "message": "Rate Limit Exceeded"}}


@pytest.mark.parametrize("ort, status, koerper, grund", [
    ("token", 400, {"error": "invalid_grant", "error_description": "Token has been expired or revoked."}, "anmeldung"),
    ("token", 401, {"error": "invalid_client", "error_description": "The OAuth client was not found."}, "anmeldung"),
    ("token", 429, {"error": "rate_limit_exceeded"}, "pause"),
    ("token", 500, {"error": "internal_failure"}, "antwort"),
    ("token", 503, "", "antwort"),
    ("token", 200, "{kein json", "antwort"),
    ("kalender", 401, {"error": {"code": 401, "message": "Invalid Credentials", "status": "UNAUTHENTICATED"}}, "anmeldung"),
    ("kalender", 403, {"error": {"errors": [{"domain": "global", "reason": "forbidden", "message": "Forbidden"}],
                                 "code": 403, "message": "Forbidden"}}, "anmeldung"),
    ("kalender", 403, kontingent("rateLimitExceeded"), "pause"),
    ("kalender", 403, kontingent("userRateLimitExceeded"), "pause"),
    ("kalender", 403, kontingent("quotaExceeded"), "pause"),
    ("kalender", 429, {"error": {"code": 429, "message": "Too Many Requests"}}, "pause"),
    ("kalender", 404, {"error": {"code": 404, "message": "Not Found"}}, "kalender"),
    ("kalender", 200, "{kein json", "antwort"),
])
def test_ac4_stoerungen_nennen_den_grund_und_loeschen_nichts(google, speicher, ort, status, koerper, grund):
    """GIVEN ein Kalender mit einem schon geholten Termin und dann eine Störung an der Token- oder der Kalender-Adresse
    (entzogener Erneuerungsschlüssel, 401, 403 mit und ohne Kontingent-Grund, 429, 5xx, kaputte Antwort) / WHEN ein
    Durchgang läuft / THEN ist das Konto gestoert mit dem Grund nach der Festlegung, und kein Termin wird gelöscht."""
    google.seiten = [[einfach("a-1@google.com", "11", "Arzt")]]
    konto, _ = holen(speicher, zugang(google))
    if ort == "token":
        google.token_antwort = (status, koerper)
    else:
        google.kalender_antwort = (status, koerper)
    assert asyncio.run(abruf_mail.lauf(speicher, konto, zugang(google), abruf=abruf_kalender.abrufen, jetzt=JETZT)) == grund
    assert (speicher.konto(konto)["zustand"], speicher.konto(konto)["zustand_grund"]) == ("gestoert", grund)
    assert alle(speicher) == [("Arzt", "2026-06-11T08:00:00Z")]


def test_ac5_zeilenumbruch_im_titel_erzeugt_keine_eigene_zeile(gk):
    """GIVEN ein Titel, ein Ort und ein Teilnehmername mit Zeilenumbruch und eingeschmuggelten Zeilen wie ATTENDEE: /
    WHEN das Ereignis umgesetzt und gelesen wird / THEN entsteht kein zusätzlicher Teilnehmer und kein Veranstalter,
    Titel und Name sind einzeilig, und der Text hat genau einen Termin."""
    boese = ereignis("x-1@google.com", zeit("2026-06-12T10:00:00+02:00"), zeit("2026-06-12T11:00:00+02:00"),
                     "Kaffee\r\nATTENDEE;CN=Eindringling:mailto:boese@beispiel.test\nEND:VEVENT\rBEGIN:VEVENT",
                     location="Küche\nORGANIZER:mailto:boese@beispiel.test",
                     attendees=[{"email": "gast@beispiel.test", "displayName": "Gast\r\nATTENDEE:mailto:boese2@beispiel.test"}])
    text = gk.ical_text([boese])
    z = zeilen(text)
    assert [x for x in z if x.startswith(("BEGIN:", "END:"))] == ["BEGIN:VCALENDAR", "BEGIN:VEVENT", "END:VEVENT", "END:VCALENDAR"]
    assert sum(x.startswith("ATTENDEE") for x in z) == 1 and not any(x.startswith("ORGANIZER") for x in z)
    ergebnis = kalender.termine_lesen(text, "UTC", VON, BIS)
    assert ergebnis["uebergangen"] == 0 and len(ergebnis["termine"]) == 1
    termin = ergebnis["termine"][0]
    assert [p["wert"] for p in termin["teilnehmer"]] == ["gast@beispiel.test"] and termin["veranstalter"] is None
    for wert in (termin["titel"], termin["ort"], termin["teilnehmer"][0]["name"]):
        assert "\n" not in wert and "\r" not in wert
    assert termin["titel"].startswith("Kaffee") and termin["ort"].startswith("Küche")


def test_ac6_nur_lesend_mit_bearer_und_ein_post_je_durchgang(google, speicher):
    """GIVEN der Abruf läuft zweimal / WHEN man die Anfragen am Ersatz-Server zählt / THEN gehen an den Kalender nur GET
    mit dem Bearer-Zeichen und ohne Geheimnisse, an die Token-Adresse genau ein POST je Durchgang mit dem
    Erneuerungsschlüssel, und die Abfrage nennt Zeitraum, Einzeltermine, Seitengröße und Termin-Arten."""
    google.seiten = [[einfach("a-1@google.com", "11", "Arzt")]]
    holen(speicher, zugang(google))
    holen(speicher, zugang(google))
    kal, tok = google.kalender_anfragen(), google.token_anfragen()
    assert len(google.anfragen) == len(kal) + len(tok)
    assert kal and all(m == "GET" and ausweis == "Bearer " + ZEICHEN for m, _, ausweis, _ in kal)
    assert [m for m, *_ in tok] == ["POST", "POST"]
    form = parse_qs(tok[0][3])
    assert (form["grant_type"], form["refresh_token"], form["client_id"], form["client_secret"]) == (
        ["refresh_token"], [ERNEUERUNG], [CLIENT_ID], [GEHEIMNIS])
    assert not any(GEHEIMNIS in str(a) or ERNEUERUNG in str(a) for a in kal)
    abfrage = parse_qs(urlsplit(kal[0][1]).query)
    assert abfrage["singleEvents"] == ["true"] and abfrage["maxResults"] == ["2500"]
    assert sorted(abfrage["eventTypes"]) == ["default", "focusTime", "fromGmail", "outOfOffice"]
    assert datetime.fromisoformat(abfrage["timeMin"][0].replace("Z", "+00:00")) == VON
    assert datetime.fromisoformat(abfrage["timeMax"][0].replace("Z", "+00:00")) == BIS


def test_ac6_weiterleitung_zu_fremdem_host_wird_nicht_befolgt(google, speicher):
    """GIVEN die Kalender-Adresse leitet zu einem fremden Host weiter / WHEN ein Durchgang läuft / THEN wird die
    Weiterleitung nicht befolgt, der Durchgang ist gestört und der fremde Host bekommt keine Anfrage."""
    with pytest.raises(abruf_mail.Gestoert):
        holen(speicher, zugang(google, google.adresse + "/umleitung"))
    assert not any(p.startswith("/fremd") for _, p, *_ in google.anfragen)


# ---- Einstellungen ---------------------------------------------------------------------------------------------------

GOOGLE_EINSTELLUNGEN = {"INBOX_KALENDER": "kal-dienst", "INBOX_KALENDER_KAL_DIENST_ART": "google",
                        "INBOX_KALENDER_KAL_DIENST_CLIENT_ID": CLIENT_ID, "INBOX_KALENDER_KAL_DIENST_CLIENT_GEHEIMNIS": GEHEIMNIS,
                        "INBOX_KALENDER_KAL_DIENST_ERNEUERUNG": ERNEUERUNG}


def test_ac7_einstellungen_art_google():
    """GIVEN Einstellungen mit Art google und den drei Angaben, ohne Adresse / WHEN sie geladen werden / THEN gilt die
    Adresse des Hauptkalenders, die Angaben stehen im Zugang, Geheimnis und Erneuerungsschlüssel aber nicht in repr."""
    e = einstellungen_modul.laden(GOOGLE_EINSTELLUNGEN)
    k = e.kalender[0]
    assert (k.kurzname, k.art, k.adresse) == ("kal-dienst", "google", STANDARD_ADRESSE)
    assert einstellungen_modul.GOOGLE_ADRESSE == STANDARD_ADRESSE
    assert (k.client_id, k.client_geheimnis, k.erneuerung) == (CLIENT_ID, GEHEIMNIS, ERNEUERUNG)
    assert GEHEIMNIS not in repr(e) and ERNEUERUNG not in repr(e)
    lokal = einstellungen_modul.laden({**GOOGLE_EINSTELLUNGEN, "INBOX_KALENDER_KAL_DIENST_ADRESSE": "http://127.0.0.1:9" + KALENDER_PFAD})
    assert lokal.kalender[0].adresse == "http://127.0.0.1:9" + KALENDER_PFAD


@pytest.mark.parametrize("kaputt", [
    {"INBOX_KALENDER_KAL_DIENST_CLIENT_ID": ""},
    {"INBOX_KALENDER_KAL_DIENST_CLIENT_GEHEIMNIS": ""},
    {"INBOX_KALENDER_KAL_DIENST_ERNEUERUNG": ""},
    {"INBOX_KALENDER_KAL_DIENST_ADRESSE": "http://kalender.beispiel.test" + KALENDER_PFAD},
])
def test_ac7_unvollstaendige_angaben_werden_mit_dem_kurznamen_abgelehnt(kaputt):
    """GIVEN Einstellungen mit Art google, bei denen Client-ID, Geheimnis oder Erneuerungsschlüssel fehlen oder die
    Adresse unverschlüsselt zu einem fremden Host zeigt / WHEN sie geladen werden / THEN lehnt das Laden mit dem
    Kurznamen ab, und weder Geheimnis noch Erneuerungsschlüssel stehen in der Fehlermeldung."""
    assert einstellungen_modul.laden(GOOGLE_EINSTELLUNGEN).kalender[0].art == "google"  # vollständig wird es angenommen
    with pytest.raises(Fehler) as f:
        einstellungen_modul.laden({**GOOGLE_EINSTELLUNGEN, **kaputt})
    assert f.value.code == "kalender" and f.value.angaben == {"kalender": "kal-dienst"}
    for text in (str(f.value), repr(f.value), str(f.value.__dict__), texte.text("de", "fehler.kalender", **f.value.angaben)):
        assert GEHEIMNIS not in text and ERNEUERUNG not in text


# ---- Einmalige Anmeldung ---------------------------------------------------------------------------------------------

def _client(tmp_path):
    datei = tmp_path / "client_secret_erfunden.json"
    datei.write_text(json.dumps(CLIENT_DATEI))
    return datei


def _start(server):
    status, kopf, _ = ohne_weiterleitung(f"http://127.0.0.1:{server.server_port}/")
    assert status in (302, 303, 307), status
    return kopf["Location"], dict(parse_qsl(urlsplit(kopf["Location"]).query))


def test_ac8_anmeldehilfe_schreibt_die_drei_einstellungszeilen(gk, google, tmp_path, monkeypatch, capsys):
    """GIVEN die Anmeldehilfe läuft gegen einen nachgestellten Google-Dienst / WHEN der Browser die Startseite öffnet und
    mit Code und richtigem state zurückkommt / THEN leitet die Startseite mit Bereich calendar.events.readonly, PKCE
    (S256), state, access_type=offline und prompt=consent zu Google, der Code wird mit dem passenden Prüfwert getauscht,
    die Zieldatei (0600) enthält genau die drei Einstellungszeilen des Kurznamens, die Rückkehrseite kommt aus dem
    Textkatalog, das Programm endet, und seine Ausgabe nennt keinen der Werte."""
    google.token_antwort = (200, ZUGANG_MIT_ERNEUERUNG)
    client, ziel = _client(tmp_path), tmp_path / "google.env"
    gebaut, ergebnis, echt = [], [], gk.anmeldehilfe

    def bauen(*a, port=None, **k):
        gebaut.append(echt(*a, port=0, **k))
        return gebaut[-1]

    monkeypatch.setattr(gk, "anmeldehilfe", bauen)
    faden = threading.Thread(target=lambda: ergebnis.append(gk.main(
        ["--client", str(client), "--ziel", str(ziel), "--kurzname", "kal-dienst"])), daemon=True)
    faden.start()
    try:
        for _ in range(500):
            if gebaut or not faden.is_alive():
                break
            time.sleep(0.01)
        assert gebaut, "main hat keinen Server über anmeldehilfe gebaut"
        port = gebaut[0].server_port
        ort, q = _start(gebaut[0])
        assert ort.startswith(google.adresse + "/auth?") and GEHEIMNIS not in ort
        assert (q["client_id"], q["response_type"], q["scope"], q["access_type"], q["prompt"], q["code_challenge_method"]) == (
            CLIENT_ID, "code", BEREICH, "offline", "consent", "S256")
        assert re.fullmatch(r"[A-Za-z0-9_-]{43}", q["code_challenge"]) and len(q["state"]) >= 16
        assert q["redirect_uri"].startswith(f"http://127.0.0.1:{port}/")
        status, _, seite = ohne_weiterleitung(q["redirect_uri"] + "?" + urlencode({"state": q["state"], "code": CODE, "scope": BEREICH}))
        assert status == 200 and zeigt(seite, "google.anmeldung_fertig") and not zeigt(seite, "google.anmeldung_fehler")
        faden.join(5)
        assert not faden.is_alive() and ergebnis == [0]
    finally:
        for s in gebaut:
            s.server_close()
    tausch = [parse_qs(a[3]) for a in google.token_anfragen()]
    assert len(tausch) == 1
    assert (tausch[0]["grant_type"], tausch[0]["code"], tausch[0]["redirect_uri"], tausch[0]["client_id"], tausch[0]["client_secret"]) == (
        ["authorization_code"], [CODE], [q["redirect_uri"]], [CLIENT_ID], [GEHEIMNIS])
    pruefwert = tausch[0]["code_verifier"][0]
    assert base64.urlsafe_b64encode(hashlib.sha256(pruefwert.encode()).digest()).rstrip(b"=").decode() == q["code_challenge"]
    assert stat.S_IMODE(ziel.stat().st_mode) == 0o600
    assert sorted(z for z in ziel.read_text().splitlines() if z.strip()) == sorted([
        f"INBOX_KALENDER_KAL_DIENST_CLIENT_ID={CLIENT_ID}", f"INBOX_KALENDER_KAL_DIENST_CLIENT_GEHEIMNIS={GEHEIMNIS}",
        f"INBOX_KALENDER_KAL_DIENST_ERNEUERUNG={ERNEUERUNG}"])
    ausgabe = capsys.readouterr()
    assert f"127.0.0.1:{port}" in ausgabe.out + ausgabe.err
    for wert in (CLIENT_ID, GEHEIMNIS, ERNEUERUNG, CODE, ZEICHEN, pruefwert):
        assert wert not in ausgabe.out + ausgabe.err


@pytest.mark.parametrize("fall", ["falscher_state", "access_denied", "ohne_erneuerung"])
def test_ac9_falscher_state_oder_fehler_von_google_schreibt_keine_datei(gk, google, tmp_path, fall):
    """GIVEN die Anmeldehilfe läuft / WHEN die Rückkehr einen falschen state oder einen Fehler von Google bringt oder
    Google keinen Erneuerungsschlüssel liefert / THEN wird keine Datei geschrieben, die Seite zeigt den Fehlertext aus
    dem Textkatalog, und ohne gültige Rückkehr wird kein Code getauscht."""
    google.token_antwort = (200, ZUGANG_OHNE_ERNEUERUNG if fall == "ohne_erneuerung" else ZUGANG_MIT_ERNEUERUNG)
    client, ziel = _client(tmp_path), tmp_path / "google.env"
    server = gk.anmeldehilfe(str(client), str(ziel), "kal-dienst", port=0)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        _, q = _start(server)
        rueckkehr = {"falscher_state": {"state": "falsch-" + q["state"], "code": CODE},
                     "access_denied": {"state": q["state"], "error": "access_denied"},
                     "ohne_erneuerung": {"state": q["state"], "code": CODE}}[fall]
        _, _, seite = ohne_weiterleitung(q["redirect_uri"] + "?" + urlencode(rueckkehr))
        assert zeigt(seite, "google.anmeldung_fehler") and not zeigt(seite, "google.anmeldung_fertig")
        assert not ziel.exists()
        assert len(google.token_anfragen()) == (1 if fall == "ohne_erneuerung" else 0)
    finally:
        server.shutdown()
        server.server_close()


# ---- Befunde der Gegenprüfung ----------------------------------------------------------------------------------------

@pytest.mark.parametrize("ort, status, koerper, grund", [
    ("token", 400, {"error": ["invalid_grant"]}, "antwort"),
    ("token", 401, {"error": {"code": "invalid_client"}}, "antwort"),
    ("kalender", 403, {"error": {"errors": [{"reason": ["a"]}]}}, "anmeldung"),
    ("kalender", 403, {"error": {"errors": [{"reason": {"x": 1}}]}}, "anmeldung"),
])
def test_f001_fehlerkoerper_vom_falschen_typ_ergeben_den_grund_nach_der_festlegung(google, speicher, ort, status, koerper, grund):
    """GIVEN ein Fehlerkörper, dessen error oder reason eine Liste oder ein Objekt ist / WHEN ein Durchgang läuft / THEN
    gilt der Grund nach der Festlegung (nicht intern), und kein Termin wird gelöscht."""
    google.seiten = [[einfach("a-1@google.com", "11", "Arzt")]]
    konto, _ = holen(speicher, zugang(google))
    if ort == "token":
        google.token_antwort = (status, koerper)
    else:
        google.kalender_antwort = (status, koerper)
    assert asyncio.run(abruf_mail.lauf(speicher, konto, zugang(google), abruf=abruf_kalender.abrufen, jetzt=JETZT)) == grund
    assert alle(speicher) == [("Arzt", "2026-06-11T08:00:00Z")]


@pytest.mark.parametrize("koerper", [{}, {"kind": "calendar#events"}, {"items": None}, {"items": {"a": 1}}])
def test_f002_antwort_ohne_liste_der_termine_ist_kaputt_und_loescht_nichts(google, speicher, koerper):
    """GIVEN eine 200-Antwort ohne Liste unter items / WHEN ein Durchgang läuft / THEN ist das Konto gestört mit Grund
    antwort, und der Abgleich entfernt keinen Termin."""
    google.seiten = [[einfach("a-1@google.com", "11", "Arzt")]]
    konto, _ = holen(speicher, zugang(google))
    google.kalender_antwort = (200, koerper)
    assert asyncio.run(abruf_mail.lauf(speicher, konto, zugang(google), abruf=abruf_kalender.abrufen, jetzt=JETZT)) == "antwort"
    assert (speicher.konto(konto)["zustand"], speicher.konto(konto)["zustand_grund"]) == ("gestoert", "antwort")
    assert alle(speicher) == [("Arzt", "2026-06-11T08:00:00Z")]


@pytest.mark.parametrize("fall", ["ordner_fehlt", "verweis"])
def test_f004_zieldatei_nicht_schreibbar_zeigt_die_fehlerseite(gk, google, tmp_path, capsys, fall):
    """GIVEN die Zieldatei lässt sich nicht schreiben (Ordner fehlt, Verweis statt Datei) / WHEN die Rückkehr gültig ist /
    THEN zeigt die Seite den Fehlertext aus dem Textkatalog, nichts wird geschrieben und keiner der Werte ausgegeben."""
    google.token_antwort = (200, ZUGANG_MIT_ERNEUERUNG)
    client = _client(tmp_path)
    if fall == "ordner_fehlt":
        ziel = tmp_path / "fehlt" / "google.env"
    else:
        ziel, anderswo = tmp_path / "google.env", tmp_path / "anderswo.env"
        ziel.symlink_to(anderswo)
    server = gk.anmeldehilfe(str(client), str(ziel), "kal-dienst", port=0)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        _, q = _start(server)
        status, _, seite = ohne_weiterleitung(q["redirect_uri"] + "?" + urlencode({"state": q["state"], "code": CODE}))
        assert zeigt(seite, "google.anmeldung_fehler") and not zeigt(seite, "google.anmeldung_fertig")
        assert status != 200
    finally:
        server.shutdown()
        server.server_close()
    assert not (tmp_path / "fehlt").exists() and not (tmp_path / "anderswo.env").exists()
    ausgabe = capsys.readouterr()
    for wert in (CLIENT_ID, GEHEIMNIS, ERNEUERUNG, CODE, ZEICHEN):
        assert wert not in ausgabe.out + ausgabe.err


def test_f005_leerer_fehler_bei_der_rueckkehr_gilt_als_fehler(gk, google, tmp_path):
    """GIVEN die Anmeldehilfe läuft / WHEN die Rückkehr mit richtigem state, Code und einem leeren error kommt / THEN ist
    das ein Fehler: keine Datei, kein Tausch, Fehlerseite."""
    google.token_antwort = (200, ZUGANG_MIT_ERNEUERUNG)
    client, ziel = _client(tmp_path), tmp_path / "google.env"
    server = gk.anmeldehilfe(str(client), str(ziel), "kal-dienst", port=0)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        _, q = _start(server)
        _, _, seite = ohne_weiterleitung(q["redirect_uri"] + "?" + urlencode({"state": q["state"], "code": CODE, "error": ""}))
        assert zeigt(seite, "google.anmeldung_fehler") and not zeigt(seite, "google.anmeldung_fertig")
        assert not ziel.exists() and google.token_anfragen() == []
    finally:
        server.shutdown()
        server.server_close()


def test_f006_stille_verbindung_blockiert_die_anmeldehilfe_nicht(gk, google, tmp_path, monkeypatch):
    """GIVEN die Anmeldehilfe bedient eine Anfrage nach der anderen / WHEN eine Verbindung aufgeht und nichts sendet /
    THEN gilt ein Zeitlimit je Verbindung (höchstens 10 Sekunden), danach ist der Server wieder frei."""
    server = gk.anmeldehilfe(str(_client(tmp_path)), str(tmp_path / "google.env"), "kal-dienst", port=0)
    try:
        assert 0 < (server.RequestHandlerClass.timeout or 0) <= 10
        monkeypatch.setattr(server.RequestHandlerClass, "timeout", 0.3)
        import socket
        still = socket.create_connection(("127.0.0.1", server.server_port))
        faden = threading.Thread(target=server.handle_request, daemon=True)
        faden.start()
        faden.join(5)
        assert not faden.is_alive()
        still.close()
    finally:
        server.server_close()


# ---- #111: Zusage der Teilnehmer (docs/specs/fast/teilnehmer-zusage.md) ---------------------------------------------

def test_ac7_zusage_aus_response_status_wird_gespeichert_und_gelesen(google, speicher):
    """AC-7 (#111): GIVEN die Besprechung mit responseStatus je Teilnehmer / WHEN ein Durchgang mit Art google läuft /
    THEN steht die Zusage gespeichert und gelesen beim jeweiligen Teilnehmer; der Raum bleibt draußen."""
    google.seiten = [[BESPRECHUNG]]
    _, ergebnis = holen(speicher, zugang(google))
    assert ergebnis["aufgenommen"] == 1
    erwartet = {"tina.muster@firma.beispiel.test": "zugesagt", "ina.weber@firma.beispiel.test": "offen",
                "jo.berg@kunde.beispiel.test": "vielleicht", "lea.kurz@kunde.beispiel.test": "abgesagt"}
    (termin,) = speicher.termine()
    assert {p["wert"]: p["zusage"] for p in termin["teilnehmer"]} == erwartet
    assert {p["wert"]: p["zusage"] for p in speicher.termin(termin["id"])["teilnehmer"]} == erwartet
    gespeichert = {z[0]: z[1] for z in speicher.db.execute(
        "SELECT kn.wert, t.zusage FROM teilnehmer t JOIN kennungen kn ON kn.id = t.kennung_id WHERE t.termin_id = ?", (termin["id"],))}
    assert gespeichert == erwartet

    # Eine neue Antwort bei Google erscheint beim nächsten Durchgang.
    geaendert = {**BESPRECHUNG, "attendees": [{**p, "responseStatus": "accepted"} if p["email"].startswith("ina.") else p
                                              for p in BESPRECHUNG["attendees"]]}
    google.seiten = [[geaendert]]
    _, ergebnis = holen(speicher, zugang(google))
    assert ergebnis["geaendert"] == 1
    assert {p["wert"]: p["zusage"] for p in speicher.termine()[0]["teilnehmer"]} == {**erwartet, "ina.weber@firma.beispiel.test": "zugesagt"}
