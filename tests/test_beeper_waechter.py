"""Beeper-Wächter für den Dauerbetrieb (#355, Teil 2): betrieb/beeper-waechter/waechter.py.

Gegen einen nachgebauten Beeper-Dienst auf 127.0.0.1 mit erfundenen Konten und Chats. `systemctl`, `journalctl` und das
Meldeprogramm sind ersetzt; der Wächter ruft sonst nichts auf. Geprüft wird: Aktivität je Netz mit eigener Schwelle,
Anhalten nur bei Warnzeichen, nie Neustart, nur GET von der Leseliste, keine Inhalte im Protokoll."""
import importlib.util
import json
import threading
import types
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

PFAD = Path(__file__).resolve().parents[1] / "betrieb" / "beeper-waechter" / "waechter.py"
ZUGANG = "erfundener-zugang"
TRENNEN = "/v1/bridges/local-linkedin/logins/erfunden%3A1/remove"
GEHEIM = "Erfundener Chatname Müller"  # darf nirgends im Protokoll auftauchen
JETZT = datetime(2026, 12, 27, 12, 0, tzinfo=timezone.utc)


def vor(stunden):
    return (JETZT - timedelta(hours=stunden)).strftime("%Y-%m-%dT%H:%M:%SZ")


class Nachbau:
    def __init__(self):
        self.anfragen, self.status = [], 200
        self.konten = self.standard_konten()
        self.chats = {"whatsapp": [vor(2)], "signal": [vor(30)]}  # letzte Aktivität je Chat, Stunden vor JETZT
        self.seitengroesse = 2
        self.trennbar = True
        nachbau = self

        class Griff(BaseHTTPRequestHandler):
            def log_message(self, *_):
                pass

            def do_GET(self):
                nachbau.anfragen.append(("GET", self.path, self.headers.get("authorization")))
                pfad, _, suche = self.path.partition("?")
                if nachbau.status != 200:
                    return self.antwort(nachbau.status, {})
                if pfad == "/v1/accounts":
                    return self.antwort(200, nachbau.konten)
                if pfad == "/v1/chats":
                    return self.antwort(200, nachbau.seite(suche))
                self.antwort(404, {})

            def do_POST(self):
                inhalt = json.loads(self.rfile.read(int(self.headers.get("content-length") or 0)) or "null")
                nachbau.anfragen.append(("POST", self.path, self.headers.get("authorization")))
                if nachbau.trennbar and self.path == TRENNEN and inhalt == {"scope": "current-device"}:
                    nachbau.konten = [k for k in nachbau.konten if k["network"] != "LinkedIn"]
                    return self.antwort(200, {"status": "removed"})
                self.antwort(500, {})

            do_PUT = do_DELETE = do_PATCH = do_POST

            def antwort(self, code, inhalt):
                roh = json.dumps(inhalt).encode()
                self.send_response(code)
                self.send_header("content-length", str(len(roh)))
                self.end_headers()
                self.wfile.write(roh)

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Griff)
        self.server.daemon_threads = True
        self.api = f"http://127.0.0.1:{self.server.server_address[1]}"
        threading.Thread(target=self.server.serve_forever, args=(0.05,), daemon=True).start()

    @staticmethod
    def standard_konten():
        # Wie beim echten Server: je Netz zwei Einträge, der mit den Daten steht auf „disabled“.
        return [{"accountID": f"{n}-{i}", "network": n.capitalize(), "status": s}
                for n in ("signal", "whatsapp") for i, s in ((1, "connected"), (2, "disabled"))]

    def seite(self, suche):
        alle = sorted(((s, n) for n, ls in self.chats.items() for s in ls), reverse=True)  # neueste zuerst
        ab = int(dict(p.split("=") for p in suche.split("&") if "=" in p).get("cursor", "0"))
        teil = alle[ab:ab + self.seitengroesse]
        return {"items": [{"id": f"!c{ab + i}:x", "title": GEHEIM, "network": n, "lastActivity": s,
                           "preview": {"text": GEHEIM}} for i, (s, n) in enumerate(teil)],
                "hasMore": ab + self.seitengroesse < len(alle), "oldestCursor": str(ab + self.seitengroesse)}


@pytest.fixture
def lauf(tmp_path, monkeypatch):
    nachbau = Nachbau()
    ziel = tmp_path / "ziel.json"
    ziel.write_text(json.dumps({"auth": {"accessToken": ZUGANG}}))
    (tmp_path / "waechter.conf").write_text('MELDE_BENUTZER="x"\nMELDE_PROGRAMM="/mq/send.sh"\nMELDE_ABSENDER="infra"\nMELDE_EMPFAENGER="broadcast"\n')
    for name, wert in (("API", nachbau.api), ("STAND", str(tmp_path / "stand")), ("ZIEL", str(ziel)),
                       ("KONF", str(tmp_path / "waechter.conf")), ("DATEN", str(tmp_path / "daten"))):
        monkeypatch.setenv("BEEPER_WAECHTER_" + name, wert)
    spec = importlib.util.spec_from_file_location("waechter", PFAD)
    w = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(w)
    w.jetzt = lambda: JETZT
    w.befehle, w.meldungen, w.log_treffer, w.log_linkedin, w.aktiv = [], [], (0, 0), (0, 0), True
    w.NACHSEHEN = (0, 0)
    w.systemctl = lambda *a: w.befehle.append(a) or (w.aktiv if a[0] == "is-active" else True)
    w.protokoll_treffer = lambda z, linkedin=None: (*w.log_treffer, *w.log_linkedin)
    w.melden = lambda betreff, text, prio="high": w.meldungen.append((prio, betreff, text))
    w.nachbau, w.ordner = nachbau, tmp_path / "stand"
    w.protokoll = lambda: [json.loads(z) for z in (w.ordner / "waechter.jsonl").read_text().splitlines()]
    return w


def test_ruhiger_lauf_haelt_nichts_an_und_meldet_nichts(lauf):
    lauf.waechter()
    assert lauf.meldungen == [] and not [b for b in lauf.befehle if b[0] != "is-active"]
    eintrag = lauf.protokoll()[-1]
    assert eintrag["grund"] is None and eintrag["alter_h"] == {"whatsapp": 2.0, "signal": 30.0}


def test_status_der_eintraege_zaehlt_nicht_der_abgeschaltete_mit_den_daten_ist_normal(lauf):
    lauf.waechter()
    assert lauf.protokoll()[-1]["grund"] is None  # Standardkonten: ein Eintrag „disabled“ je Netz


@pytest.mark.parametrize("netz, stunden, still", [("signal", 100, False), ("signal", 170, True),
                                                  ("whatsapp", 30, False), ("whatsapp", 40, True)])
def test_jedes_netz_hat_seine_eigene_schwelle(lauf, netz, stunden, still):
    lauf.nachbau.chats[netz] = [vor(stunden)]
    lauf.waechter()
    assert bool(lauf.meldungen) is still
    assert not [b for b in lauf.befehle if b[0] != "is-active"]  # Stille allein hält nichts an


def test_schwelle_aus_den_einstellungen(lauf, tmp_path):
    (tmp_path / "waechter.conf").write_text("SCHWELLE_WHATSAPP_STUNDEN=1\n")
    lauf.waechter()
    assert len(lauf.meldungen) == 1 and "WhatsApp" in lauf.meldungen[0][2]


def test_stille_wird_einmal_gemeldet_und_nach_der_erholung_wieder(lauf):
    lauf.nachbau.chats["whatsapp"] = [vor(50)]
    lauf.waechter(); lauf.waechter()
    assert len(lauf.meldungen) == 1
    lauf.nachbau.chats["whatsapp"] = [vor(1)]
    lauf.waechter()
    assert [m[0] for m in lauf.meldungen] == ["normal", "low"]  # Stille: normal, Ende: low
    lauf.nachbau.chats["whatsapp"] = [vor(60)]
    lauf.waechter()
    assert len(lauf.meldungen) == 3


def test_netz_ohne_jeden_chat_gilt_als_still(lauf):
    lauf.nachbau.chats["signal"] = []
    lauf.waechter()
    assert len(lauf.meldungen) == 1 and "Signal" in lauf.meldungen[0][2]


def test_aktivitaet_wird_ueber_alle_seiten_gesucht(lauf):
    lauf.nachbau.chats = {"whatsapp": [vor(1), vor(2), vor(3)], "signal": [vor(4)]}
    lauf.waechter()
    assert lauf.protokoll()[-1]["alter_h"]["signal"] == 4.0 and len(lauf.nachbau.anfragen) >= 3


@pytest.mark.parametrize("status", ["connection_required", "reconnect_required", "attention_required"])
def test_status_der_neu_verbinden_verlangt_haelt_an(lauf, status):
    lauf.nachbau.konten[2]["status"] = status
    lauf.waechter()
    assert ("disable", "--now", "beeper-server.service") in lauf.befehle
    assert any("whatsapp" in m.lower() and status in m for m in (x[2] for x in lauf.meldungen))


def test_warntext_an_einem_eintrag_haelt_an(lauf):
    lauf.nachbau.konten[0]["statusText"] = "Your account is temporarily banned"
    lauf.waechter()
    assert ("disable", "--now", "beeper-server.service") in lauf.befehle and len(lauf.meldungen) == 1


def test_verschwundenes_netz_haelt_an(lauf):
    lauf.nachbau.konten = [k for k in lauf.nachbau.konten if k["network"] != "Signal"]
    lauf.waechter()
    assert ("disable", "--now", "beeper-server.service") not in lauf.befehle  # einmal leer kann der Start des Servers sein
    lauf.waechter()
    assert ("disable", "--now", "beeper-server.service") in lauf.befehle
    assert lauf.protokoll()[-1]["grund"] == "signal:verschwunden"


def test_warnung_im_protokoll_haelt_an(lauf):
    lauf.log_treffer = (1, 0)
    lauf.waechter()
    assert lauf.protokoll()[-1]["grund"] == "protokoll:warnung"


def test_abmeldung_im_protokoll_zaehlt_nur_mit_stille_und_einen_tag_lang(lauf):
    lauf.log_treffer = (0, 3)
    lauf.waechter()
    assert lauf.protokoll()[-1]["grund"] is None
    lauf.log_treffer = (0, 0)
    lauf.nachbau.chats["whatsapp"] = [vor(50)]  # die Stille kommt erst Stunden nach der Abmeldung
    lauf.waechter()
    assert lauf.protokoll()[-1]["grund"] == "protokoll:abmeldung"


def test_alte_abmeldung_zaehlt_nach_einem_tag_nicht_mehr(lauf):
    (lauf.ordner).mkdir()
    (lauf.ordner / "zustand.json").write_text(json.dumps({"abmeldung_zeit": "2026-12-26T06:00:00Z"}))
    lauf.nachbau.chats["whatsapp"] = [vor(50)]
    lauf.waechter()
    assert lauf.protokoll()[-1]["grund"] is None


def test_ein_gescheiterter_versand_verliert_den_vermerk_angehalten_nicht(lauf):
    lauf.log_treffer = (1, 0)
    def kaputt(*a, **k):
        raise OSError("sudo fehlt")
    lauf.melden = kaputt
    with pytest.raises(SystemExit):
        lauf.waechter()
    assert "angehalten" in (lauf.ordner / "zustand.json").read_text()
    assert lauf.protokoll()[-1]["fehler"].startswith("ausnahme:")


def test_unerwartete_ausnahme_steht_im_protokoll_und_der_lauf_scheitert(lauf):
    lauf.token = lambda: (_ for _ in ()).throw(KeyError("x"))
    lauf.zustand_sichern = lambda z: (_ for _ in ()).throw(OSError("platte"))
    with pytest.raises(SystemExit):
        lauf.waechter()
    assert lauf.protokoll()[-1]["fehler"] == "ausnahme:OSError"


def test_nach_dem_anhalten_passiert_nichts_mehr_und_nie_ein_start(lauf):
    lauf.log_treffer = (1, 0)
    lauf.waechter()
    anfragen, befehle, meldungen = len(lauf.nachbau.anfragen), len(lauf.befehle), len(lauf.meldungen)
    lauf.log_treffer = (0, 0)
    lauf.waechter()
    assert (len(lauf.nachbau.anfragen), len(lauf.befehle), len(lauf.meldungen)) == (anfragen, befehle, meldungen)
    assert not [b for b in lauf.befehle if b[0] in ("start", "restart", "enable") or "start" in b]


def test_freigeben_hebt_nur_den_vermerk_auf_und_startet_nichts(lauf):
    lauf.log_treffer = (1, 0)
    lauf.waechter()
    befehle = len(lauf.befehle)
    lauf.freigeben()
    assert len(lauf.befehle) == befehle and "angehalten" not in (lauf.ordner / "zustand.json").read_text()


def test_dienst_aus_wird_einmal_gemeldet_und_nicht_gestartet(lauf):
    lauf.aktiv = False
    lauf.waechter(); lauf.waechter()
    assert len(lauf.meldungen) == 1 and lauf.meldungen[0][0] == "high" and lauf.nachbau.anfragen == []
    assert all(b[0] == "is-active" for b in lauf.befehle)
    lauf.aktiv = True
    lauf.waechter()
    assert [m[0] for m in lauf.meldungen] == ["high", "low"]


@pytest.mark.parametrize("code", [401, 403])
def test_abgelehnter_zugang_wird_gemeldet_aber_nichts_angehalten_oder_erneuert(lauf, code):
    lauf.nachbau.status = code
    lauf.waechter(); lauf.waechter()
    assert len(lauf.meldungen) == 1 and lauf.meldungen[0][0] == "high" and not [b for b in lauf.befehle if b[0] != "is-active"]
    assert {a[0] for a in lauf.nachbau.anfragen} == {"GET"}
    lauf.nachbau.status = 200
    lauf.waechter(); lauf.waechter()
    assert [m[0] for m in lauf.meldungen] == ["high", "low"]


def test_unerreichbarer_dienst_wird_nach_sechs_laeufen_einmal_gemeldet(lauf):
    lauf.nachbau.status = 500
    for _ in range(8):
        lauf.waechter()
    assert len(lauf.meldungen) == 1 and lauf.meldungen[0][0] == "high" and not [b for b in lauf.befehle if b[0] != "is-active"]
    lauf.nachbau.status = 200
    lauf.waechter(); lauf.waechter()
    assert [m[0] for m in lauf.meldungen] == ["high", "low"]


def test_anhalten_meldet_einmal_mit_prioritaet_high_und_freigeben_meldet_das_ende(lauf):
    lauf.log_treffer = (1, 0)
    lauf.waechter(); lauf.waechter()
    assert [m[0] for m in lauf.meldungen] == ["high"] and "Grund: protokoll:warnung" in lauf.meldungen[0][2]
    lauf.freigeben()
    assert [m[0] for m in lauf.meldungen] == ["high", "low"]


def test_nur_get_auf_der_leseliste_mit_dem_zugang(lauf):
    lauf.waechter()
    assert lauf.nachbau.anfragen and all(m == "GET" and a == "Bearer " + ZUGANG for m, _, a in lauf.nachbau.anfragen)
    assert {p.partition("?")[0] for _, p, _ in lauf.nachbau.anfragen} <= {"/v1/accounts", "/v1/chats"}


@pytest.mark.parametrize("methode, pfad", [("POST", "/v1/accounts"), ("GET", "/v1/chats/abc/messages"), ("GET", "/v1/messages/search"),
                                           ("DELETE", "/v1/chats"), ("GET", "/v1/chats/../accounts"), ("GET", "/v1/app/setup/start")])
def test_alles_ausser_konten_und_chatliste_wird_vor_dem_senden_abgewiesen(lauf, methode, pfad):
    with pytest.raises(PermissionError):
        lauf.anfrage(methode, pfad, ZUGANG)
    assert lauf.nachbau.anfragen == []


def test_protokoll_enthaelt_nur_zahlen_nie_namen_oder_kennungen(lauf):
    lauf.nachbau.chats["whatsapp"] = [vor(50)]
    lauf.waechter()
    text = "".join(p.read_text() for p in lauf.ordner.iterdir()) + "".join(m[2] for m in (x[2] for x in lauf.meldungen))
    assert GEHEIM not in text and "!c" not in text and ZUGANG not in text


def echt(tmp_path, monkeypatch):
    """Das Modul ohne Ersatz für Meldung und Protokoll."""
    monkeypatch.setenv("BEEPER_WAECHTER_KONF", str(tmp_path / "k.conf"))
    monkeypatch.setenv("BEEPER_WAECHTER_DATEN", str(tmp_path / "daten"))
    spec = importlib.util.spec_from_file_location("waechter_echt", PFAD)
    w = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(w)
    monkeypatch.setattr(w.subprocess, "run", lambda *a, **k: (_ for _ in ()).throw(FileNotFoundError()))
    return w


def test_melden_scheitert_still_und_meldet_es_zurueck(tmp_path, monkeypatch):
    w = echt(tmp_path, monkeypatch)
    (tmp_path / "k.conf").write_text("MELDE_BENUTZER=x\nMELDE_PROGRAMM=/mq/send.sh\nMELDE_ABSENDER=infra\nMELDE_EMPFAENGER=broadcast\n")
    assert w.melden("Betreff", "text") is False


def test_melden_ruft_claude_mq_mit_absender_empfaenger_prioritaet_betreff_und_text(tmp_path, monkeypatch):
    w = echt(tmp_path, monkeypatch)
    (tmp_path / "k.conf").write_text("MELDE_BENUTZER=hem\nMELDE_PROGRAMM=/mq/send.sh\nMELDE_ABSENDER=infra\nMELDE_EMPFAENGER=broadcast\n")
    aufrufe = []
    monkeypatch.setattr(w.subprocess, "run", lambda cmd, **k: aufrufe.append(cmd) or types.SimpleNamespace(returncode=0))
    assert w.melden("Anhalten", "Text", "high") is True
    assert aufrufe == [["sudo", "-u", "hem", "-H", "/mq/send.sh", "infra", "broadcast", "high", "Beeper-Wächter: Anhalten", "Text"]]


def test_melden_ohne_vollstaendige_einstellungen_sendet_nichts(tmp_path, monkeypatch):
    w = echt(tmp_path, monkeypatch)
    (tmp_path / "k.conf").write_text("LEITSTAND=t1\nMELDE_BENUTZER=x\nMELDE_PROGRAMM=/bin/hc\n")  # altes Ziel genügt nicht
    assert w.melden("B", "t") is False


def test_eine_kaputte_zeile_der_einstellungen_verwirft_nur_sich(tmp_path, monkeypatch):
    w = echt(tmp_path, monkeypatch)
    (tmp_path / "k.conf").write_text('SCHWELLE_SIGNAL_STUNDEN=5\nKAPUTT="offen\n')
    assert w.schwellen()["signal"] == 5.0


def test_protokoll_zaehlt_nur_was_seit_dem_letzten_lauf_neu_ist(tmp_path, monkeypatch):
    w = echt(tmp_path, monkeypatch)
    monkeypatch.setattr(w.subprocess, "run", lambda *a, **k: type("R", (), {"stdout": ""})())
    logs = tmp_path / "daten" / "logs"
    logs.mkdir(parents=True)
    datei = logs / "a.log"
    datei.write_text("alt: account is temporarily banned\n")
    z = {}
    assert w.protokoll_treffer(z)[:2] == (0, 0)  # erster Lauf: Altes zählt nie
    assert w.protokoll_treffer(z)[:2] == (0, 0)
    with open(datei, "a") as f:
        f.write("neu: logged out\n")
    assert w.protokoll_treffer(z)[:2] == (0, 1)
    assert w.protokoll_treffer(z)[:2] == (0, 0)
    datei.write_text("account is suspended\n")  # neu angefangen: kürzer als zuvor
    assert w.protokoll_treffer(z)[:2] == (1, 0)


# LinkedIn (#8): Ein Warnzeichen trennt nur LinkedIn; WhatsApp und Signal laufen weiter.

HALT = ("disable", "--now", "beeper-server.service")
LINKEDIN = {"accountID": "li-1", "loginID": "erfunden:1", "network": "LinkedIn", "status": "connected",
            "bridge": {"id": "local-linkedin", "type": "linkedin", "provider": "local"}}


@pytest.fixture
def li(lauf, tmp_path):
    with open(tmp_path / "waechter.conf", "a") as f:
        f.write("LINKEDIN=an\n")
    lauf.nachbau.konten.append(dict(LINKEDIN))
    lauf.waechter()
    assert lauf.meldungen == [] and lauf.protokoll()[-1]["linkedin"] == {"warnung": 0, "abmeldung": 0, "verbunden": True}
    return lauf


def getrennt(w):
    return [a for a in w.nachbau.anfragen if a[0] != "GET"]


@pytest.mark.parametrize("zeichen", [{"status": "reconnect_required"}, {"statusText": "Your account is restricted"}, (1, 0), (0, 1)])
def test_warnzeichen_trennt_nur_linkedin_einmal(li, zeichen):
    if isinstance(zeichen, dict):
        li.nachbau.konten[-1].update(zeichen)
    else:
        li.log_linkedin = zeichen
    li.waechter(); li.waechter(); li.waechter()
    assert getrennt(li) == [("POST", TRENNEN, "Bearer " + ZUGANG)] and HALT not in li.befehle
    assert [(m[0], m[1]) for m in li.meldungen] == [("high", "LinkedIn getrennt")]
    assert li.protokoll()[-1]["grund"] is None and li.protokoll()[-1]["linkedin"]["verbunden"] is False


def test_laesst_es_sich_nicht_trennen_haelt_der_ganze_server_an(li):
    li.nachbau.trennbar, li.log_linkedin = False, (1, 0)
    li.waechter()
    assert HALT in li.befehle and li.protokoll()[-1]["grund"] == "linkedin:protokoll:warnung:nicht-getrennt"
    assert len(li.meldungen) == 1


@pytest.mark.parametrize("fehlend", [{"loginID": None}, {"bridge": None}, {"bridge": {"id": "local-whatsapp"}}, {"bridge": {"id": "linkedin/../x"}}])
def test_ohne_eindeutige_anmeldung_wird_nichts_getrennt_sondern_angehalten(li, fehlend):
    li.nachbau.konten[-1].update(fehlend)
    li.log_linkedin = (1, 0)
    li.waechter()
    assert getrennt(li) == [] and HALT in li.befehle


def test_verschwindet_linkedin_wird_nur_gemeldet_und_die_rueckkehr_auch(li):
    li.nachbau.konten.pop()
    li.waechter()
    assert li.meldungen == []
    li.waechter(); li.waechter()
    assert [m[1] for m in li.meldungen] == ["LinkedIn nicht mehr verbunden"]
    li.nachbau.konten.append(dict(LINKEDIN))
    li.waechter(); li.waechter()
    assert [m[0] for m in li.meldungen] == ["high", "low"] and getrennt(li) == [] and HALT not in li.befehle


def test_noch_nie_verbunden_meldet_nichts(lauf, tmp_path):
    with open(tmp_path / "waechter.conf", "a") as f:
        f.write("LINKEDIN=an\n")
    lauf.log_linkedin = (1, 1)
    lauf.waechter(); lauf.waechter(); lauf.waechter()
    assert lauf.meldungen == [] and getrennt(lauf) == [] and HALT not in lauf.befehle


def test_antwortet_beeper_nicht_wartet_ein_warnzeichen_einen_lauf(li):
    li.nachbau.status, li.log_linkedin = 500, (1, 0)
    li.waechter()
    assert HALT not in li.befehle
    li.nachbau.status, li.log_linkedin = 200, (0, 0)
    li.waechter()
    assert len(getrennt(li)) == 1 and HALT not in li.befehle


def test_antwortet_beeper_weiter_nicht_wird_angehalten(li):
    li.nachbau.status, li.log_linkedin = 500, (1, 0)
    li.waechter()
    li.log_linkedin = (0, 0)
    li.waechter()
    assert HALT in li.befehle and getrennt(li) == []


def test_warnzeichen_eines_anderen_netzes_haelt_weiter_alles_an_ohne_zu_trennen(li):
    li.nachbau.konten[2]["status"] = "reconnect_required"
    li.log_linkedin = (1, 0)
    li.waechter()
    assert HALT in li.befehle and getrennt(li) == []


def test_ohne_einstellung_bleibt_linkedin_unbeachtet(lauf):
    lauf.nachbau.konten.append({**LINKEDIN, "status": "reconnect_required"})
    lauf.waechter()
    assert lauf.meldungen == [] and getrennt(lauf) == [] and "linkedin" not in lauf.protokoll()[-1]


def test_weder_protokoll_noch_meldung_nennen_die_anmeldung(li):
    li.log_linkedin = (1, 0)
    li.waechter()
    assert "erfunden:1" not in "".join(p.read_text() for p in li.ordner.iterdir()) + "".join(m[2] for m in li.meldungen)


@pytest.mark.parametrize("zeile, mit, ohne", [
    ('{"login_id": "erfunden:1", "message": "account suspended"}', (0, 0, 1, 0), (1, 0, 0, 0)),
    ("local-linkedin: logged out", (0, 0, 0, 1), (0, 1, 0, 0)),
    ("local-linkedin: dauer 402", (0, 0, 0, 0), (0, 1, 0, 0)),
    ("local-whatsapp: account suspended", (1, 0, 0, 0), (1, 0, 0, 0)),
    ("account suspended", (1, 0, 0, 0), (1, 0, 0, 0)),
    ("linkedin, whatsapp: account suspended", (1, 0, 0, 0), (1, 0, 0, 0))])
def test_protokollzeilen_zaehlen_nur_sicher_erkannt_fuer_linkedin(tmp_path, monkeypatch, zeile, mit, ohne):
    for kennungen, erwartet in ((["erfunden:1"], mit), (None, ohne)):
        w = echt(tmp_path, monkeypatch)
        logs = tmp_path / "daten" / "logs"
        logs.mkdir(parents=True, exist_ok=True)
        (logs / "a.log").write_text("")
        z = {}
        w.protokoll_treffer(z, kennungen)
        (logs / "a.log").write_text(zeile + "\n")
        assert w.protokoll_treffer(z, kennungen) == erwartet
