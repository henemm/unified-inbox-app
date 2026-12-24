"""Probe der amtlichen LinkedIn-Schnittstelle gegen einen kleinen Ersatz-Server. Alle Daten sind erfunden."""
import http.server
import json
import stat
import sys
import threading
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "docs/context/proben"))
import linkedin as li  # noqa: E402
import quellen  # noqa: E402
import zugaenge_seite as zs  # noqa: E402

TOKEN, CODE = "AQX-erfunden_1", "LINDE-4711"
JETZT = datetime(2026, 6, 10, 12, tzinfo=timezone.utc)
MS = int(JETZT.timestamp() * 1000)


def nachricht(von, datum, faden="f1"):
    return {"CONVERSATION ID": faden, "FROM": von, "SENDER PROFILE URL": "https://www.linkedin.com/in/x", "DATE": datum, "CONTENT": "Dachstuhl"}


def kontakt(vor, nach):
    return {"First Name": vor, "Last Name": nach, "URL": f"https://www.linkedin.com/in/{vor}", "Connected On": "03 May 2024", "Company": ""}


BESTAND = {
    "PROFILE": [[{"First Name": "Robin", "Last Name": "Beispiel"}]],
    "INBOX": [[nachricht("Robin Beispiel", "2026-06-10 10:00:00 UTC"), nachricht("Ida Sommer", "2026-06-09 10:00:00 UTC")],
              [nachricht("Jon Winter", "2019-01-05 08:00:00 UTC", "f2")]],
    "CONNECTIONS": [[kontakt("Ida", "Sommer"), kontakt("Jon", "Winter")], [kontakt("Jon", "Winter")]],
}


def ereignis(nr, wer, name="messages"):
    return {"id": nr, "owner": "ich", "actor": wer, "resourceName": name, "method": "CREATE", "activity": {"text": "Dachstuhl"},
            "capturedAt": MS - 100_000 + nr * 1000, "processedAt": MS - 98_000 + nr * 1000}


EREIGNISSE = [ereignis(n, "ich" if n % 3 == 0 else "du") for n in range(1, 71)] + [ereignis(71, "ich", "invitations")]


@pytest.fixture
def dienst(monkeypatch):
    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            s.aufrufe.append((self.command, self.path, self.headers["Linkedin-Version"]))
            pfad, f = urlsplit(self.path).path, {k: v[0] for k, v in parse_qs(urlsplit(self.path).query).items()}
            code, daten = 200, {"elements": []}
            if s.umleiten:
                self.send_response(302)
                self.send_header("Location", "/rest/anderswo")
                self.end_headers()
                return
            if self.headers["Authorization"] != "Bearer " + TOKEN:
                code, daten = 401, {"message": "Invalid access token"}
            elif s.code:
                code, daten = s.code, {"message": "Dachstuhl"}
            elif pfad.endswith("memberSnapshotData"):
                seiten, start = BESTAND.get(f["domain"], []), int(f.get("start", 0))
                if start < len(seiten):
                    daten = {"elements": [{"snapshotDomain": f["domain"], "snapshotData": seiten[start]}]}
                else:
                    code, daten = 404, {"message": "No data found for this memberId"}
            elif pfad.endswith("memberChangeLogs"):
                assert 1 <= int(f["count"]) <= 50
                daten = {"elements": [e for e in EREIGNISSE if e["processedAt"] >= int(f["startTime"])][:int(f["count"])]}
            elif pfad.endswith("memberAuthorizations"):
                daten = {"elements": [{}]}
            roh = json.dumps(daten).encode()
            self.send_response(code)
            self.send_header("Content-Length", str(len(roh)))
            self.end_headers()
            self.wfile.write(roh)

        def log_message(self, *a):
            pass

    s = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
    s.aufrufe, s.code, s.umleiten = [], 0, False
    monkeypatch.setattr(li, "ADRESSE", f"http://127.0.0.1:{s.server_port}/rest/")
    threading.Thread(target=s.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True).start()
    yield s
    s.shutdown()
    s.server_close()


def test_messung_zaehlt_alles_und_nennt_keine_inhalte(dienst):
    w = li.messen(TOKEN, JETZT)
    erwartet = {
        "INBOX": {"eintraege": 3, "seiten": 2, "gesendet": 1, "empfangen": 2, "unterhaltungen": 2, "aelteste": "2019-01-05",
                  "in_24_monaten": 2, "neueste_vor_stunden": 2.0},
        "CONNECTIONS": {"eintraege": 3, "name_nur_einmal": 1, "mit_profil": 3, "mit_firma": 0},
        # 71 Ereignisse über zwei Seiten; das doppelte an der Grenze zählt einmal
        "Änderungen": {"ereignisse": 71, "nachrichten": 70, "neu_gesendet": 23, "neu_empfangen": 47, "verzug_mitte_s": 2.0},
        "PREMIUM_NOTES": {"eintraege": 0}, "Zustimmung": {"eintraege": 1}}
    for bereich, zahlen in erwartet.items():
        assert {k: w[bereich].get(k) for k in zahlen} == zahlen
    for inhalt in ("Dachstuhl", "Ida", "Robin", "linkedin.com", TOKEN):
        assert inhalt not in repr(w)
    assert {(a, v) for a, _, v in dienst.aufrufe} == {("GET", "202312")} and TOKEN not in repr(dienst.aufrufe)


@pytest.mark.parametrize("code, grund", [(403, "anmeldung"), (429, "pause"), (500, "antwort")])
def test_stoerungen(dienst, code, grund):
    dienst.code = code
    assert li.anmeldung_pruefen(TOKEN) == grund
    w = li.messen(TOKEN, JETZT)
    assert w["INBOX"]["gestoert"] == grund and w["INBOX"]["code"] == code and "Dachstuhl" not in repr(w)


def test_keine_weiterleitung(dienst):
    dienst.umleiten = True
    assert li.anmeldung_pruefen(TOKEN) == "antwort" and len(dienst.aufrufe) == 1


def test_noch_kein_bestand_ist_trotzdem_angemeldet(dienst, monkeypatch):
    monkeypatch.setitem(BESTAND, "PROFILE", [])
    assert li.anmeldung_pruefen(TOKEN) == "" and li.anmeldung_pruefen("falsch") == "anmeldung"


def test_unbekannte_feldnamen_werden_verdeckt():
    assert li._namen(["First Name", "ida@example.org"]) == ["(anderes)", "First Name"]


async def test_zugang_ueber_die_seite(dienst, aiohttp_client, tmp_path):
    datei = tmp_path / "geschuetzt" / "zugaenge"
    client = await aiohttp_client(zs.Seite(datei, CODE).app())
    kopf = {"Origin": f"http://{client.host}:{client.port}"}
    abgelaufen = await client.post("/linkedin", data={"token": TOKEN}, headers=kopf)
    assert abgelaufen.status == 403 and zs.T["code_erneut"] in await abgelaufen.text() and not datei.exists()
    await client.post("/code", data={"code": CODE}, headers=kopf)
    for token, text in (("falsch", "f_anmeldung"), ("zwei worte", "f_eingabe")):
        assert zs.T[text] in await (await client.post("/linkedin", data={"token": token}, headers=kopf)).text() and not datei.exists()
    antwort = await client.post("/linkedin", data={"token": f" {TOKEN} "}, headers=kopf)
    text = await antwort.text()
    assert antwort.status == 200 and TOKEN not in text and "<li>LinkedIn</li>" in text
    assert quellen.datei_lesen(datei)[li.SCHLUESSEL] == TOKEN and stat.S_IMODE(datei.stat().st_mode) == 0o600
