"""Proben der Erkundung: Eingabeseite für Zugänge und Prüfprogramm (docs/context/proben). Alle Daten sind erfunden."""
import base64
import http.server
import json
import stat
import sys
import threading
from pathlib import Path

import pytest

import postfach as pf

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "docs/context/proben"))
import quellen  # noqa: E402
import zugaenge_seite as zs  # noqa: E402
from inbox import einstellungen  # noqa: E402

CODE = "LINDE-4711"
ERLAUBT = {"CAPABILITY", "LOGIN", "LIST", "EXAMINE", "UID SEARCH", "UID FETCH", "LOGOUT"}
ICAL = ("BEGIN:VCALENDAR\r\nBEGIN:VEVENT\r\nUID:bau-1@example.org\r\nORGANIZER:mailto:a@example.org\r\nATTENDEE;CN=\"Ida\r\n  Sommer\":"
        "mailto:ida@example.org\r\nATTENDEE:mailto:b@example.org\r\nEND:VEVENT\r\nBEGIN:VEVENT\r\nUID:chor-1@example.org\r\n"
        "RRULE:FREQ=WEEKLY\r\nEND:VEVENT\r\nEND:VCALENDAR\r\n")


@pytest.fixture
def server():
    p = pf.beispiel_postfach()
    p.starten()
    yield p
    p.stoppen()


@pytest.fixture
def caldav():
    """Kleiner Kalender-Server: Benutzer, Verzeichnis, zwei Kalender. `befehle` führt Buch."""
    befehle = []

    class H(http.server.BaseHTTPRequestHandler):
        def antworten(self):
            befehle.append(self.command)
            self.rfile.read(int(self.headers.get("Content-Length") or 0))
            if self.headers.get("Authorization") != "Basic " + base64.b64encode(b"robin@example.org:geheim-1").decode():
                self.send_error(401)
                return
            d = 'xmlns:d="DAV:" xmlns:c="urn:ietf:params:xml:ns:caldav"'
            kalender = "".join(f"<d:response><d:href>/heim/{n}/</d:href><d:propstat><d:prop><d:displayname>{n}</d:displayname><d:resourcetype>"
                               "<d:collection/><c:calendar/></d:resourcetype></d:prop></d:propstat></d:response>" for n in ("privat", "Familie"))
            text = {"/": "<d:current-user-principal><d:href>/ich/</d:href></d:current-user-principal>",
                    "/ich/": "<c:calendar-home-set><d:href>/heim/</d:href></c:calendar-home-set>", "/heim/": kalender,
                    "/heim/Familie/": f"<c:calendar-data>{ICAL}</c:calendar-data>"}[self.path]
            daten = f"<d:multistatus {d}>{text}</d:multistatus>".encode()
            self.send_response(207)
            self.send_header("Content-Length", str(len(daten)))
            self.end_headers()
            self.wfile.write(daten)
        do_PROPFIND = do_REPORT = antworten

        def log_message(self, *a):
            pass

    s = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=s.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True).start()
    yield f"http://127.0.0.1:{s.server_port}/", befehle
    s.shutdown()
    s.server_close()


@pytest.fixture
async def seite(server, tmp_path, aiohttp_client):
    server.benutzer = "robin@example.org"
    datei = tmp_path / "geschuetzt" / "zugaenge"
    return await aiohttp_client(zs.Seite(datei, CODE, "imap.example.org", server.verbinden).app()), datei


def herkunft(client):
    return {"Origin": f"http://{client.host}:{client.port}"}


async def hinein(client):
    antwort = await client.post("/code", data={"code": CODE.lower()}, headers=herkunft(client))
    # Der Testclient merkt sich Cookies für IP-Adressen nicht von selbst.
    client.session.cookie_jar.update_cookies({"zugang": antwort.history[0].cookies["zugang"].value}, antwort.url)
    assert zs.T["mail"] in await (await client.get("/")).text()


def postfach(**mehr):
    return {"anbieter": "icloud", "name": "Büro Süd", "mail": "robin@example.org", "passwort": pf.PASSWORT, **mehr}


async def test_ohne_code_kommt_niemand_hinein(seite):
    client, datei = seite
    assert zs.T["mail"] not in await (await client.get("/")).text()
    assert (await client.post("/postfach", data=postfach(), headers=herkunft(client))).status == 403
    for _ in range(zs.VERSUCHE):
        assert (await client.post("/code", data={"code": "falsch"}, headers=herkunft(client))).status == 403
    antwort = await client.post("/code", data={"code": CODE}, headers=herkunft(client))
    assert antwort.status == 403 and zs.T["code_gesperrt"] in await antwort.text()
    assert not datei.exists()


async def test_fremde_seite_kann_nichts_eintragen(seite):
    client, datei = seite
    await hinein(client)
    assert (await client.post("/postfach", data=postfach(), headers={"Origin": "http://boese.example"})).status == 403
    assert (await client.post("/postfach", data=postfach())).status == 403
    assert not datei.exists()


async def test_postfach_wird_geprueft_und_geschuetzt_gespeichert(seite, server):
    client, datei = seite
    await hinein(client)
    vorher = server.zustand()
    text = await (await client.post("/postfach", data=postfach(), headers=herkunft(client))).text()
    assert "„Büro Süd“ ist gespeichert" in text and pf.PASSWORT not in text
    assert stat.S_IMODE(datei.stat().st_mode) == 0o600 and stat.S_IMODE(datei.parent.stat().st_mode) == 0o700
    zugang, = einstellungen.laden(quellen.datei_lesen(datei)).postfaecher
    assert (zugang.kurzname, zugang.host, zugang.passwort) == ("buero-sued", "imap.mail.me.com", pf.PASSWORT)
    # Noch einmal derselbe Name ersetzt den Zugang.
    await client.post("/postfach", data=postfach(), headers=herkunft(client))
    assert len(einstellungen.laden(quellen.datei_lesen(datei)).postfaecher) == 1
    assert set(server.befehle()) <= {"CAPABILITY", "LOGIN", "LOGOUT"} and server.zustand() == vorher


@pytest.mark.parametrize("mehr, text", [({"passwort": "falsch"}, "f_anmeldung"), ({"passwort": "a\nINBOX_HOST=0.0.0.0"}, "f_eingabe"),
                                        ({"mail": "keine"}, "f_eingabe"), ({"anbieter": "fremd"}, "f_eingabe"), ({"name": " "}, "f_eingabe")])
async def test_was_nicht_stimmt_wird_nicht_gespeichert(seite, mehr, text):
    client, datei = seite
    await hinein(client)
    antwort = await client.post("/postfach", data=postfach(**mehr), headers=herkunft(client))
    assert antwort.status == 422 and zs.T[text] in await antwort.text()
    assert not datei.exists()


async def test_eigener_server_meldet_ohne_domain_an(seite, server):
    client, datei = seite
    server.benutzer = "robin"
    await hinein(client)
    assert (await client.post("/postfach", data=postfach(anbieter="eigener"), headers=herkunft(client))).status == 200
    assert einstellungen.laden(quellen.datei_lesen(datei)).postfaecher[0].host == "imap.example.org"


@pytest.mark.parametrize("klappt", [True, False])
async def test_eigener_server_erzeugt_app_kennwort(server, tmp_path, aiohttp_client, klappt):
    """Gespeichert wird nur das erzeugte Kennwort; geht das Erzeugen nicht, wird nichts gespeichert."""
    server.benutzer, neu, gesehen = "robin", "app_erfunden4711", []

    class H(http.server.BaseHTTPRequestHandler):
        def do_POST(self):
            gesehen.append((self.headers["Authorization"], json.loads(self.rfile.read(int(self.headers["Content-Length"])))))
            if klappt:
                server.passwort = neu
            daten = json.dumps({"methodResponses": [["x:AppPassword/set", {"created": {"neu": {"id": "a", "secret": neu}}} if klappt
                                                     else {"notCreated": {"neu": {"type": "forbidden"}}}, "0"]]}).encode()
            self.send_response(200)
            self.send_header("Content-Length", str(len(daten)))
            self.end_headers()
            self.wfile.write(daten)

        def log_message(self, *a):
            pass

    s = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=s.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True).start()
    try:
        datei = tmp_path / "geschuetzt" / "zugaenge"
        client = await aiohttp_client(zs.Seite(datei, CODE, "imap.example.org", server.verbinden, f"http://127.0.0.1:{s.server_port}/jmap").app())
        await hinein(client)
        antwort = await client.post("/postfach", data=postfach(anbieter="eigener"), headers=herkunft(client))
    finally:
        s.shutdown()
        s.server_close()
    assert gesehen[0][0] == "Basic " + base64.b64encode(f"robin:{pf.PASSWORT}".encode()).decode()
    assert gesehen[0][1]["methodCalls"][0][0] == "x:AppPassword/set"
    text = await antwort.text()
    assert neu not in text and pf.PASSWORT not in text
    if klappt:
        assert antwort.status == 200 and pf.PASSWORT not in datei.read_text() and neu in datei.read_text()
    else:
        assert antwort.status == 422 and zs.T["f_kennwort"] in text and not datei.exists()


async def test_icloud_kalender_ueber_die_seite(seite, caldav, monkeypatch):
    client, datei = seite
    monkeypatch.setattr(zs, "ICLOUD_KALENDER", caldav[0])
    await hinein(client)
    angaben = {"titel": "familie", "mail": "robin@example.org", "passwort": "geheim-1"}
    for mehr, text in (({"titel": "Chor"}, "f_kalender"), ({"passwort": "x"}, "f_anmeldung")):
        assert zs.T[text] in await (await client.post("/icloud", data={**angaben, **mehr}, headers=herkunft(client))).text()
        assert not datei.exists()
    assert (await client.post("/icloud", data=angaben, headers=herkunft(client))).status == 200
    k, = quellen.kalender_laden(quellen.datei_lesen(datei))
    zahlen = quellen.kalender_messen(k)
    assert {z: zahlen[z] for z in ("termine", "mit_kennung", "mit_teilnehmern", "teilnehmer", "wiederkehrend")} == {
        "termine": 2, "mit_kennung": 2, "mit_teilnehmern": 1, "teilnehmer": 2, "wiederkehrend": 1}
    assert set(caldav[1]) == {"PROPFIND", "REPORT"}


async def test_google_kalender_nur_von_google(seite):
    client, datei = seite
    await hinein(client)
    antwort = await client.post("/google", data={"titel": "Arbeit", "adresse": "https://boese.example/calendar.ics"}, headers=herkunft(client))
    assert antwort.status == 422 and not datei.exists()


def test_zugangsdaten_bleiben_beim_anbieter():
    heimat = "https://caldav.icloud.com/"
    assert quellen._erlaubt("https://p12-caldav.icloud.com/1/", heimat)
    for fremd in ("http://caldav.icloud.com/", "https://icloud.com.boese.example/", "https://boeseicloud.com/"):
        assert not quellen._erlaubt(fremd, heimat)


def test_messung_liest_nur_und_nennt_nur_zahlen(server):
    zugang = einstellungen.Postfach("privat", "imap.example.org", pf.BENUTZER, pf.PASSWORT)
    vorher = server.zustand()
    werte = quellen.postfach_messen(zugang, 24, server.verbinden, pf.JETZT)
    assert server.zustand() == vorher and set(server.befehle()) <= ERLAUBT
    im_rueckblick = {rolle: sum(n.eingang.year > 2023 for n in server.ordner[name].nachrichten)
                     for rolle, name in (("eingang", "INBOX"), ("gesendet", "Sent Messages"))}
    assert werte["gesendet_gefunden"] and {r: werte[r]["mails"] for r in im_rueckblick} == im_rueckblick
    assert werte["abruf"]["mails"] + werte["abruf"]["doppelt"] == sum(im_rueckblick.values())
    assert set(werte["abruf"]["einstufung_der_faeden"]) == {"direkt", "rundschreiben", "automatisch"}
    assert "Dachstuhl" not in repr(werte) and "example" not in repr(werte)


def test_messung_meldet_stoerung_und_haelt_die_tagesgrenze(server, monkeypatch):
    falsch = einstellungen.Postfach("privat", "imap.example.org", pf.BENUTZER, "falsch")
    assert quellen.postfach_messen(falsch, 1, server.verbinden, pf.JETZT) == {"gestoert": "anmeldung"}
    monkeypatch.setattr(quellen, "TAGESGRENZE", 100)
    richtig = einstellungen.Postfach("privat", "imap.example.org", pf.BENUTZER, pf.PASSWORT)
    ab = len(server.protokoll)
    assert "ausgelassen" in quellen.postfach_messen(richtig, 24, server.verbinden, pf.JETZT)["abruf"]
    assert not any("BODY" in e["angaben"] for e in server.protokoll[ab:])


def test_nur_private_adressen():
    assert zs.privat("127.0.0.1") and zs.privat("100.100.1.1")
    assert not zs.privat("0.0.0.0") and not zs.privat("203.0.113.5")


def test_teilnehmer_nur_der_besitzer_wird_gezaehlt():
    """Google-Abo: X-WR-CALNAME ist die Adresse des Besitzers; steht nur er als Teilnehmer, zählt das gesondert."""
    google = ("BEGIN:VCALENDAR\r\nX-WR-CALNAME:robin@example.org\r\n"
              "BEGIN:VEVENT\r\nUID:a@google.com\r\nATTENDEE;CN=robin@example.org:mailto:Robin@example.org\r\nEND:VEVENT\r\n"
              "BEGIN:VEVENT\r\nUID:b@google.com\r\nATTENDEE:mailto:robin@example.org\r\nATTENDEE;CN=Ida\r\n Sommer:mailto:ida@example.org\r\nEND:VEVENT\r\n"
              "BEGIN:VEVENT\r\nUID:c@google.com\r\nEND:VEVENT\r\nEND:VCALENDAR\r\n")
    zahlen = quellen.termine_zaehlen([google])
    assert (zahlen["termine"], zahlen["mit_teilnehmern"]) == (3, 2)
    assert (zahlen["nur_besitzer_als_teilnehmer"], zahlen["mit_anderen_teilnehmern"]) == (1, 1)
    assert quellen.termine_zaehlen([google], eigene={"ida@example.org"})["nur_besitzer_als_teilnehmer"] == 0
