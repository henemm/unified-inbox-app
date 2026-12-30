"""Abruf von WhatsApp und Signal aus Beeper (inbox/abruf_beeper.py) gegen einen kleinen Ersatz-Server, über das Netz.

Form der Antworten nach der Beeper-Schnittstelle (Chatliste und Nachrichten eines Chats, Seiten mit Cursor). Alle Namen,
Nummern und Inhalte sind erfunden. Umgelenkt wird nur die Modulkonstante `abruf_beeper.ADRESSE`.
"""
import asyncio
import copy
import http.server
import json
import logging
import threading
from datetime import datetime, timezone
from urllib.parse import parse_qs, quote, unquote, urlsplit

import pytest

from inbox import abruf_beeper, abruf_mail, einstellungen as einstellungen_modul, texte
from inbox.dienst import app_bauen
from inbox.einstellungen import Einstellungen
from inbox.regeln import Fehler

ZUGANG = "erfundener-beeper-zugang-4711"
SCHLUESSEL = "ein-langer-erfundener-schluessel-fuer-tests-0123456789"
JETZT = datetime(2026, 6, 10, 12, tzinfo=timezone.utc)
KONTO_WA, KONTO_WA_AUS, KONTO_SIG = "local-whatsapp_ba_aaa", "local-whatsapp_ba_bbb", "local-signal_ba_ccc"


def person(kennung, name, nummer="", ich=False):
    return {"id": kennung, "fullName": name, "phoneNumber": nummer, "isSelf": ich}


ICH = person("@ich:beeper.local", "Robin Beispiel", "+4915100000000", ich=True)
IDA = person("@ida:beeper.local", "Ida Sommer", "+4915100000001")
JONAS = person("@jonas:beeper.local", "Jonas Albrecht", "+4915100000002")
MEHMET = person("@mehmet:beeper.local", "Mehmet Yilmaz")  # ohne Nummer


def chat(kennung, titel, art, andere, aktivitaet, konto=KONTO_WA_AUS, netz="WhatsApp"):
    return {"id": kennung, "accountID": konto, "network": netz, "title": titel, "type": art, "lastActivity": aktivitaet,
            "unreadCount": 3, "participants": {"items": [ICH, *andere], "hasMore": False, "total": len(andere) + 1}}


def nachricht(kennung, absender, zeit, text, **mehr):
    return {"id": kennung, "accountID": KONTO_WA_AUS, "chatID": "x", "senderID": absender["id"], "senderName": absender["fullName"],
            "timestamp": zeit, "sortKey": zeit, "type": "TEXT", "text": text, "isSender": absender is ICH, **mehr}


CHATS = [
    chat("!ida:beeper.local", "Ida Sommer", "single", [IDA], "2026-06-10T10:00:00Z"),
    chat("!jonas:beeper.local", "Jonas Albrecht", "single", [JONAS], "2026-05-01T08:30:00Z"),
    chat("!gruppe:beeper.local", "Lindenhof", "group", [IDA, JONAS], "2026-06-09T09:10:00Z"),
    chat("!alt:beeper.local", "Mehmet Yilmaz", "single", [MEHMET], "2022-03-01T08:00:00Z"),
    chat("!sig:beeper.local", "Ida Sommer", "single", [IDA], "2026-06-08T09:00:00Z", KONTO_SIG, "Signal"),
    chat("!eigen:beeper.local", "Hinweise", "single", [], "2026-06-10T11:00:00Z", "matrix", "Beeper"),
]
NACHRICHTEN = {
    "!ida:beeper.local": [
        nachricht("m1", IDA, "2026-06-09T10:00:00Z", "Passt dir der Dachstuhl am Freitag?"),
        nachricht("m2", ICH, "2026-06-10T10:00:00Z", "Freitag passt gut."),
        nachricht("m3", IDA, "2026-06-10T10:01:00Z", "👍", type="REACTION"),
        nachricht("m4", IDA, "2026-06-10T10:02:00Z", "Gelöscht", isDeleted=True),
        nachricht("m5", IDA, "2026-06-10T10:03:00Z", None, type="IMAGE",
                  attachments=[{"type": "img", "fileName": "dach.jpg", "fileSize": 1234}]),
        nachricht("m6", IDA, "2020-01-01T10:00:00Z", "Uralter Gruß"),
    ],
    "!jonas:beeper.local": [nachricht("j1", JONAS, "2026-05-01T08:30:00Z", "Wie war die Messe?")],
    "!gruppe:beeper.local": [nachricht("g1", IDA, "2026-06-09T09:00:00Z", "Gruppentext eins"),
                             nachricht("g2", JONAS, "2026-06-09T09:10:00Z", "Gruppentext zwei")],
    "!alt:beeper.local": [nachricht("a1", MEHMET, "2022-03-01T08:00:00Z", "Alte Anfrage")],
    "!sig:beeper.local": [nachricht("s1", IDA, "2026-06-08T09:00:00Z", "Signal-Gruß")],
    "!eigen:beeper.local": [nachricht("e1", IDA, "2026-06-10T11:00:00Z", "Nicht für uns")],
}
DIREKT = {"Passt dir der Dachstuhl am Freitag?", "Freitag passt gut.", "Wie war die Messe?"}


class Ersatz:
    """Antwortet wie Beeper, in Seiten zu zwei Einträgen (neueste zuerst), und schreibt jeden Aufruf mit."""

    def __init__(self):
        self.chats, self.nachrichten, self.aufrufe, self.immer = copy.deepcopy(CHATS), copy.deepcopy(NACHRICHTEN), [], None
        ersatz = self

        class H(http.server.BaseHTTPRequestHandler):
            def _alles(self):
                teile = urlsplit(self.path)
                angaben = {k: v[0] for k, v in parse_qs(teile.query).items()}
                ersatz.aufrufe.append({"methode": self.command, "pfad": teile.path, "angaben": angaben,
                                       "ausweis": self.headers.get("Authorization")})
                code, text = ersatz.antwort(self.command, teile.path, angaben, self.headers.get("Authorization"))
                roh = text.encode()
                self.send_response(code)
                self.send_header("Content-Length", str(len(roh)))
                self.end_headers()
                self.wfile.write(roh)

            do_GET = do_POST = do_PUT = do_PATCH = do_DELETE = _alles

            def log_message(self, *a):
                pass

        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.adresse = f"http://127.0.0.1:{self.server.server_port}"
        threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True).start()

    @staticmethod
    def seite(eintraege, zeitfeld, angaben):
        eintraege = sorted(eintraege, key=lambda e: e[zeitfeld], reverse=True)
        anfang = int(angaben.get("cursor", 0))
        teil = eintraege[anfang:anfang + 2]
        return {"items": teil, "hasMore": anfang + 2 < len(eintraege), "oldestCursor": str(anfang + 2), "newestCursor": "0"}

    def antwort(self, methode, pfad, angaben, ausweis):
        if self.immer:
            return self.immer
        if ausweis != "Bearer " + ZUGANG:
            return 401, json.dumps({"message": "nicht angemeldet"})
        if methode != "GET":
            return 405, "{}"
        if pfad == "/v1/chats":
            return 200, json.dumps(self.seite(self.chats, "lastActivity", angaben))
        if pfad.startswith("/v1/chats/") and pfad.endswith("/messages"):
            kennung = unquote(pfad[len("/v1/chats/"):-len("/messages")])
            return 200, json.dumps(self.seite(self.nachrichten.get(kennung, []), "timestamp", angaben))
        return 404, "{}"

    def gelesen(self, teil):
        return [a for a in self.aufrufe if teil in unquote(a["pfad"])]

    def stoppen(self):
        self.server.shutdown()
        self.server.server_close()


@pytest.fixture
def server(monkeypatch):
    e = Ersatz()
    monkeypatch.setattr(abruf_beeper, "ADRESSE", e.adresse)
    yield e
    e.stoppen()


@pytest.fixture
def konten(speicher):
    return {netz: abruf_beeper.konto_einrichten(speicher, netz) for netz in abruf_beeper.NETZE}


async def lauf(speicher, konten, netz="whatsapp", token=ZUGANG, **angaben) -> str:
    return await abruf_mail.lauf(speicher, konten[netz], abruf_beeper.Zugang(token, netz), abruf=abruf_beeper.abrufen,
                                 **{"jetzt": JETZT, **angaben})


def texte_im_speicher(speicher, kanal) -> set:
    return {z["text"] for z in speicher.db.execute(
        "SELECT n.text FROM nachrichten n JOIN konten k ON k.id = n.konto_id WHERE k.kanal = ?", (kanal,))}


# ---- Nur lesen ---------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("methode, pfad", [
    ("POST", "/v1/chats/x/messages"), ("POST", "/v1/chats/x/read"), ("PUT", "/v1/chats/x"), ("DELETE", "/v1/chats/x"),
    ("GET", "/v1/accounts"), ("GET", "/v1/chats/x"), ("GET", "/v1/chats/x/read"), ("GET", "/v1/chats/x/messages/1"),
    ("GET", "/v1/chats/../oauth"), ("GET", "/v1/chats/%2e%2e/messages"), ("GET", "/v1/chats/x%2Fread/messages"),
    ("GET", "/v1/chats//messages"), ("GET", "/oauth/authorize"), ("GET", "/v1/messages/search"), ("GET", "/v1/chats?x=/messages"),
])
def test_nur_die_leseliste_geht_hinaus(methode, pfad):
    assert not abruf_beeper.gelistet(methode, pfad)


@pytest.mark.parametrize("pfad", ["/v1/chats", "/v1/chats/%21ida%3Abeeper.local/messages"])
def test_die_leseliste_nennt_chatliste_und_nachrichten(pfad):
    assert abruf_beeper.gelistet("GET", pfad)


def test_ausserhalb_der_leseliste_wird_nichts_gesendet(server):
    with pytest.raises(PermissionError):
        abruf_beeper._lesen(ZUGANG, "/v1/accounts", {})
    assert server.aufrufe == []


async def test_ein_durchgang_stellt_nur_get_anfragen(server, speicher, konten):
    assert await lauf(speicher, konten) == ""
    assert server.aufrufe and {a["methode"] for a in server.aufrufe} == {"GET"}
    assert {a["pfad"] for a in server.aufrufe if "/messages" not in a["pfad"]} == {"/v1/chats"}


# ---- Chats und Nachrichten ---------------------------------------------------------------------------------------------

async def test_whatsapp_chats_kommen_an_egal_unter_welcher_konto_kennung(server, speicher, konten):
    assert await lauf(speicher, konten) == ""
    # Die Daten liegen unter der abgeschalteten Kennung: Sie zählen trotzdem. Reaktion, Gelöschtes, Uraltes und Fremdes nicht.
    assert texte_im_speicher(speicher, "whatsapp") == DIREKT | {""}
    assert texte_im_speicher(speicher, "signal") == set()
    assert server.gelesen("!eigen") == [] and server.gelesen("!alt") == []


async def test_signal_und_whatsapp_bleiben_getrennt(server, speicher, konten):
    assert await lauf(speicher, konten, "signal") == "" and await lauf(speicher, konten) == ""
    assert texte_im_speicher(speicher, "signal") == {"Signal-Gruß"}
    assert "Signal-Gruß" not in texte_im_speicher(speicher, "whatsapp")


async def test_richtung_absender_und_gegenueber(server, speicher, konten):
    await lauf(speicher, konten)
    u = next(u for u in speicher.unterhaltungen(anzahl=50)["unterhaltungen"] if u["titel"] == "Ida Sommer")
    n = {m["text"]: m for m in speicher.nachrichten(u["id"], anzahl=50)["nachrichten"]}
    assert n["Freitag passt gut."]["richtung"] == "ausgehend" and n["Passt dir der Dachstuhl am Freitag?"]["richtung"] == "eingehend"
    absender = n["Passt dir der Dachstuhl am Freitag?"]["von"]
    assert (absender["art"], absender["wert"]) == ("telefon", "+4915100000001")  # die Nummer verbindet die Netze zur Person
    assert any(m["anhaenge"] for m in n.values())


async def test_zweiter_durchgang_liest_nur_chats_mit_neuer_aktivitaet_und_doppelt_nichts(server, speicher, konten):
    await lauf(speicher, konten)
    server.aufrufe.clear()
    await lauf(speicher, konten, jetzt=JETZT.replace(hour=13))
    assert server.gelesen("!jonas") == [] and server.gelesen("!gruppe") == []  # nichts Neues dort
    assert texte_im_speicher(speicher, "whatsapp") == DIREKT | {""}
    server.nachrichten["!ida:beeper.local"].append(nachricht("m7", IDA, "2026-06-10T12:30:00Z", "Neu!"))
    server.chats[0]["lastActivity"] = "2026-06-10T12:30:00Z"
    await lauf(speicher, konten, jetzt=JETZT.replace(hour=13))
    assert "Neu!" in texte_im_speicher(speicher, "whatsapp")
    assert speicher.db.execute("SELECT COUNT(*) FROM nachrichten WHERE text = 'Freitag passt gut.'").fetchone()[0] == 1


async def test_rueckblick_begrenzt_das_ersteinlesen(server, speicher, konten):
    await lauf(speicher, konten, rueckblick=1)
    assert texte_im_speicher(speicher, "whatsapp") == {"Passt dir der Dachstuhl am Freitag?", "Freitag passt gut.", ""}


# ---- Gruppen -----------------------------------------------------------------------------------------------------------

async def test_gruppe_wird_gemeldet_aber_nicht_gelesen_bis_sie_gewaehlt_ist(server, speicher, konten):
    await lauf(speicher, konten)
    gruppe = speicher.gruppen()
    assert [(g["titel"], g["ausgewaehlt"], g["anzahl"]) for g in gruppe] == [("Lindenhof", None, 0)]
    assert server.gelesen("!gruppe") == []
    assert not any("Gruppentext" in t for t in texte_im_speicher(speicher, "whatsapp"))
    speicher.gruppe_waehlen(gruppe[0]["id"], True)
    await lauf(speicher, konten, jetzt=JETZT.replace(hour=13))
    assert {"Gruppentext eins", "Gruppentext zwei"} <= texte_im_speicher(speicher, "whatsapp")


async def test_gruppe_bringt_mitglieder_personen_und_letzte_aktivitaet_mit(server, speicher, konten):
    await lauf(speicher, konten)
    gruppe, = speicher.gruppen()
    assert (gruppe["kanal"], gruppe["mitglieder"], gruppe["personen"], gruppe["zuletzt"]) == (
        "whatsapp", ["Ida Sommer", "Jonas Albrecht"], 3, "2026-06-09T09:10:00Z")
    assert speicher.db.execute("SELECT COUNT(*) FROM beteiligte b JOIN unterhaltungen u ON u.id = b.unterhaltung_id"
                               " WHERE u.art = 'gruppe'").fetchone()[0] == 0


async def test_gruppe_aus_mir_und_derselben_person_mit_zwei_nummern_wird_eingelesen(server, speicher, konten):
    mia1, mia2 = person("@mia1:beeper.local", "Mia Sommer", "+4915100000011"), person("@mia2:beeper.local", "Mia Sommer", "+4915100000012")
    server.chats.append(chat("!mia:beeper.local", "Mia & Mia", "group", [mia1, mia2], "2026-06-10T09:00:00Z", KONTO_SIG, "Signal"))
    server.nachrichten["!mia:beeper.local"] = [nachricht("x1", mia2, "2026-06-10T09:00:00Z", "Hast du meine Nachricht bekommen?")]
    assert await lauf(speicher, konten, "signal") == ""
    assert "Hast du meine Nachricht bekommen?" in texte_im_speicher(speicher, "signal")
    assert speicher.gruppen() == []


async def test_abgewaehlte_gruppe_bleibt_ungelesen(server, speicher, konten):
    await lauf(speicher, konten)
    speicher.gruppe_waehlen(speicher.gruppen()[0]["id"], False)
    server.aufrufe.clear()
    await lauf(speicher, konten, jetzt=JETZT.replace(hour=13))
    assert not any("/messages" in a["pfad"] and "gruppe" in a["pfad"] for a in server.aufrufe)


# ---- Störungen ---------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("antwort, grund", [((401, "{}"), "schluessel"), ((403, "{}"), "schluessel"), ((429, "{}"), "pause"),
                                            ((500, "{}"), "antwort"), ((200, "kein json"), "antwort"), ((200, '{"x": 1}'), "antwort")])
async def test_stoerungen_haben_einen_grund(server, speicher, konten, antwort, grund):
    server.immer = antwort
    assert await lauf(speicher, konten) == grund
    assert speicher.konto(konten["whatsapp"])["zustand"] == "gestoert"


async def test_ohne_dienst_ist_es_verbindung(speicher, konten, monkeypatch):
    monkeypatch.setattr(abruf_beeper, "ADRESSE", "http://127.0.0.1:1")
    assert await lauf(speicher, konten) == "verbindung"


async def test_weiterleitung_wird_nicht_befolgt(server, speicher, konten):
    server.antwort_alt = server.antwort
    server.antwort = lambda m, p, a, w: (302, "{}") if p == "/v1/chats" else server.antwort_alt(m, p, a, w)
    orig = server.server.RequestHandlerClass.send_response

    def mit_ziel(self, code, *a):
        orig(self, code, *a)
        if code == 302:
            self.send_header("Location", "/v1/chats/x/read")
    server.server.RequestHandlerClass.send_response = mit_ziel
    assert await lauf(speicher, konten) == "antwort"
    assert [a["pfad"] for a in server.aufrufe] == ["/v1/chats"]


async def test_proxy_aus_der_umgebung_wird_nicht_benutzt(server, speicher, konten, monkeypatch):
    monkeypatch.setenv("http_proxy", "http://127.0.0.1:1")
    monkeypatch.setenv("HTTP_PROXY", "http://127.0.0.1:1")
    assert await lauf(speicher, konten) == "" and server.aufrufe


async def test_der_zugang_steht_in_keinem_protokoll(server, speicher, konten, caplog):
    caplog.set_level(logging.DEBUG)
    assert ZUGANG not in repr(abruf_beeper.Zugang(ZUGANG)) + repr(Einstellungen(beeper_token=ZUGANG))
    server.immer = (500, f"Fehler bei {ZUGANG}")
    await lauf(speicher, konten)
    zeilen = "\n".join(r.getMessage() + repr(r.args) for r in caplog.records)
    assert ZUGANG not in zeilen and ZUGANG not in "\n".join(speicher.db.iterdump())


# ---- Einstellungen und Verdrahtung -------------------------------------------------------------------------------------

def test_einstellungen_vorgaben_und_werte():
    e = einstellungen_modul.laden({})
    assert (e.beeper_token, e.beeper_netze, e.beeper_takt, e.beeper_rueckblick) == ("", ("signal", "whatsapp"), 300, 24)
    e = einstellungen_modul.laden({"INBOX_BEEPER_TOKEN": " t ", "INBOX_BEEPER_NETZE": "Signal", "INBOX_BEEPER_TAKT": "60",
                                   "INBOX_BEEPER_RUECKBLICK": "6"})
    assert (e.beeper_token, e.beeper_netze, e.beeper_takt, e.beeper_rueckblick) == ("t", ("signal",), 60, 6)


@pytest.mark.parametrize("name, wert", [("INBOX_BEEPER_TAKT", "59"), ("INBOX_BEEPER_RUECKBLICK", "0"),
                                        ("INBOX_BEEPER_NETZE", "signal,linkedin"), ("INBOX_BEEPER_TAKT", "bald")])
def test_einstellungen_ungueltig(name, wert):
    with pytest.raises(Fehler, match="^beeper_einstellung$"):
        einstellungen_modul.laden({name: wert})
    for sprache in ("de", "en"):
        assert "fehler.beeper_einstellung" in texte.KATALOGE[sprache]


async def test_ohne_zugang_kein_konto_und_keine_anfrage(server, aiohttp_client, tmp_path):
    client = await aiohttp_client(app_bauen(Einstellungen(daten=str(tmp_path / "inbox.sqlite"), schluessel=SCHLUESSEL)))
    await asyncio.sleep(0.2)
    antwort = await client.get("/api/konten", headers={"Authorization": "Bearer " + SCHLUESSEL})
    assert (await antwort.json()) == {"konten": []} and server.aufrufe == []


async def test_mit_zugang_laufen_beide_netze_im_dienst(server, aiohttp_client, tmp_path):
    client = await aiohttp_client(app_bauen(Einstellungen(daten=str(tmp_path / "inbox.sqlite"), schluessel=SCHLUESSEL,
                                                          beeper_token=ZUGANG, beeper_takt=60)))
    kopf = {"Authorization": "Bearer " + SCHLUESSEL}
    for _ in range(100):
        konten = (await (await client.get("/api/konten", headers=kopf)).json())["konten"]
        if len(konten) == 2 and all(k["zustand"] == "laeuft" for k in konten):
            break
        await asyncio.sleep(0.1)
    assert {(k["kanal"], k["kurzname"]) for k in konten} == {("whatsapp", "whatsapp"), ("signal", "signal")}
    assert all(k["zustand"] == "laeuft" for k in konten) and {a["methode"] for a in server.aufrufe} == {"GET"}


# ---- Fortschritt und Ränder --------------------------------------------------------------------------------------------

async def test_blaettern_endet_am_rand_des_rueckblicks(server, speicher, konten):
    await lauf(speicher, konten, rueckblick=1)
    ida = [a for a in server.gelesen("!ida") if "/messages" in a["pfad"]]
    assert [a["angaben"].get("cursor") for a in ida] == [None, "2", "4"]  # die dritte Seite reicht über den Rand; eine vierte gibt es nicht
    assert server.gelesen("!jonas") == []


async def test_ein_riesiger_chat_blockiert_nicht_den_rest(server, speicher, konten, monkeypatch):
    monkeypatch.setattr(abruf_beeper, "SEITEN_HOECHSTENS", 1)
    assert await lauf(speicher, konten) == ""
    assert texte_im_speicher(speicher, "whatsapp") == {""}  # nur die erste Seite (Bild); der Durchgang endet trotzdem sauber
    assert speicher.konto(konten["whatsapp"])["zustand"] == "laeuft"


async def test_direkter_chat_gibt_das_gegenueber_an(server, speicher, konten):
    await lauf(speicher, konten)
    ida = next(u for u in speicher.unterhaltungen(anzahl=50)["unterhaltungen"] if u["titel"] == "Ida Sommer")
    assert [(b["art"], b["wert"]) for b in speicher.unterhaltung(ida["id"])["beteiligte"]] == [("telefon", "+4915100000001")]


async def test_gegenueber_ohne_nummer_behaelt_die_kennung_des_netzes(server, speicher, konten):
    server.chats.append(chat("!mehmet:beeper.local", "Mehmet Yilmaz", "single", [MEHMET], "2026-06-10T09:00:00Z"))
    server.nachrichten["!mehmet:beeper.local"] = [nachricht("k1", MEHMET, "2026-06-10T09:00:00Z", "Hallo aus dem Netz")]
    await lauf(speicher, konten)
    assert ("whatsapp", "@mehmet:beeper.local") in {(z["art"], z["wert"]) for z in speicher.db.execute("SELECT art, wert FROM kennungen")}


async def test_nachgelieferte_nachricht_binnen_drei_tagen_kommt_an(server, speicher, konten):
    await lauf(speicher, konten)
    server.nachrichten["!ida:beeper.local"].append(nachricht("m8", IDA, "2026-06-08T08:00:00Z", "Verspätet"))
    server.chats[0]["lastActivity"] = "2026-06-10T13:00:00Z"
    await lauf(speicher, konten, jetzt=JETZT.replace(hour=13))
    assert "Verspätet" in texte_im_speicher(speicher, "whatsapp")


async def test_gruppe_nach_abwahl_und_neuer_wahl_holt_die_zwischenzeit_nach(server, speicher, konten):
    await lauf(speicher, konten)
    nummer = speicher.gruppen()[0]["id"]
    speicher.gruppe_waehlen(nummer, True)
    await lauf(speicher, konten, jetzt=JETZT.replace(hour=13))
    speicher.gruppe_waehlen(nummer, False)
    server.nachrichten["!gruppe:beeper.local"].append(nachricht("g3", IDA, "2026-06-12T09:00:00Z", "Während der Abwahl"))
    server.chats[2]["lastActivity"] = "2026-06-12T09:00:00Z"
    await lauf(speicher, konten, jetzt=JETZT.replace(day=14))
    assert "Während der Abwahl" not in texte_im_speicher(speicher, "whatsapp")
    speicher.gruppe_waehlen(nummer, True)
    await lauf(speicher, konten, jetzt=JETZT.replace(day=15))
    assert "Während der Abwahl" in texte_im_speicher(speicher, "whatsapp")


# ---- Formatierte Nachrichten (#402) ------------------------------------------------------------------------------------

FORMATIERT = ('Kurzes Update: <strong>Es ist wieder da.</strong> Seit gestern läuft es.<br><br><ol><li>Erster Punkt</li></ol><br>'
              '<ol start="2"><li>Zweiter Punkt</li></ol><br>Lieben Gruß')


def test_formatierter_text_wird_zu_reinem_text():
    text = abruf_beeper.lesbar(FORMATIERT)
    assert "<" not in text and ">" not in text
    assert "Es ist wieder da." in text and "Erster Punkt" in text and "Zweiter Punkt" in text
    assert text.splitlines()[0] == "Kurzes Update: Es ist wieder da. Seit gestern läuft es."
    assert text.endswith("Lieben Gruß") and "\n" in text


@pytest.mark.parametrize("text", ["Ich <3 dich", "Wenn a < b und c > d, passt es", "Fünf < zehn", "Mail an <ida@example.org> bitte", "Gruß 👍"])
def test_gewoehnlicher_text_bleibt_unveraendert(text):
    assert abruf_beeper.lesbar(text) == text


def test_eingeschleustes_html_wird_nie_ausgefuehrt_und_bleibt_nicht_stehen():
    text = abruf_beeper.lesbar('Hallo <b>du</b><script>alert(1)</script><img src="http://x.example/p.png" onerror="alert(2)">')
    assert text == "Hallo du" and "script" not in text and "onerror" not in text


async def test_formatierte_nachricht_kommt_ohne_tags_an(server, speicher, konten):
    server.nachrichten["!ida:beeper.local"].append(nachricht("f1", ICH, "2026-06-10T10:05:00Z", FORMATIERT))
    assert await lauf(speicher, konten) == ""
    gespeichert = texte_im_speicher(speicher, "whatsapp")
    assert not any("<" in t for t in gespeichert)
    assert any(t.startswith("Kurzes Update: Es ist wieder da.") for t in gespeichert)


def test_schon_gespeicherte_formatierte_nachrichten_werden_lesbar(speicher, konten):
    speicher.abschnitt_aufnehmen(konten["whatsapp"], [
        {"kennung": "alt1", "original": "alt1", "zeit": JETZT, "text": FORMATIERT, "richtung": "ausgehend", "von": None,
         "unterhaltung": {"kennung": "!x", "titel": "Ida Sommer", "art": "direkt", "beteiligte": []}},
        {"kennung": "alt2", "original": "alt2", "zeit": JETZT, "text": "Ich <3 dich", "richtung": "ausgehend", "von": None,
         "unterhaltung": {"kennung": "!x", "titel": "Ida Sommer", "art": "direkt", "beteiligte": []}}])
    assert abruf_beeper.nacharbeiten(speicher, konten["whatsapp"]) == 1
    texte_jetzt = texte_im_speicher(speicher, "whatsapp")
    assert "Ich <3 dich" in texte_jetzt and not any("<strong>" in t for t in texte_jetzt)
    assert speicher.db.execute("SELECT count(*) FROM volltext WHERE volltext MATCH 'Zweiter'").fetchone()[0] == 1
    assert abruf_beeper.nacharbeiten(speicher, konten["whatsapp"]) == 0


@pytest.mark.ablehnen
async def test_eigene_frage_schuetzt_die_antwort_auch_ueber_mehrere_abschnitte(server, speicher, konten):
    """#704: Beeper liefert die neueste Nachricht zuerst. Gespeichert wird älteste zuerst, auch über die Abschnitte zu 20
    Nachrichten hinweg; sonst käme die Antwort mit dem Code vor der eigenen Frage an und würde abgelehnt."""
    server.chats[1]["lastActivity"] = "2026-06-10T09:30:00Z"
    server.nachrichten["!jonas:beeper.local"] = [
        nachricht("f1", ICH, "2026-06-10T09:00:00Z", "Schick mir bitte den Login-Code fürs Portal"),
        nachricht("f2", JONAS, "2026-06-10T09:01:00Z", "Der Login-Code lautet 48291, gültig bis heute Abend"),
        *(nachricht(f"f{3 + i}", JONAS, f"2026-06-10T09:{2 + i:02d}:00Z", f"Noch was {i}") for i in range(19))]
    await lauf(speicher, konten)
    assert "Der Login-Code lautet 48291, gültig bis heute Abend" in texte_im_speicher(speicher, "whatsapp")
