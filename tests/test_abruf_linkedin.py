"""Abruf von LinkedIn (inbox/abruf_linkedin.py) gegen einen kleinen Ersatz-Server, über das Netz.

Die Kennungen AC-… verweisen auf docs/specs/fast/linkedin-abruf.md. Alle Namen, Profile und Inhalte sind erfunden.
Umgelenkt wird nur die Modulkonstante `abruf_linkedin.ADRESSE`; eine Einstellung dafür gibt es absichtlich nicht.
"""
import asyncio
import http.server
import importlib
import json
import logging
import os
import socket
import struct
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest

from inbox import abruf_mail, einstellungen as einstellungen_modul, regeln, speicher as speicher_modul, texte
from inbox.dienst import SPEICHER, app_bauen
from inbox.einstellungen import Einstellungen
from inbox.regeln import Fehler
from inbox.speicher import Speicher

TOKEN = "AQX-erfundener-linkedin-schluessel-4711"
SCHLUESSEL = "ein-langer-erfundener-schluessel-fuer-tests-0123456789"
JETZT = datetime(2026, 6, 10, 12, tzinfo=timezone.utc)
PROFILE = "https://www.linkedin.com/in/"
ROBIN, IDA, JONAS, MEHMET = (("Robin Beispiel", "robin-beispiel"), ("Ida Sommer", "ida-sommer"),
                             ("Jonas Albrecht", "jonas-albrecht"), ("Mehmet Yilmaz", "mehmet-yilmaz"))


# ---- Erfundener Bestand ----------------------------------------------------------------------------------------------

def nachricht(faden, von, an, datum, text, titel=""):
    """Eine Zeile aus `INBOX`; `an` ist eine Liste von (Name, Profil), `datum` ein Text oder ein Zeitpunkt."""
    if isinstance(datum, datetime):
        datum = datum.strftime("%Y-%m-%d %H:%M:%S UTC")
    return {"CONVERSATION ID": faden, "CONVERSATION TITLE": titel, "FROM": von[0], "SENDER PROFILE URL": PROFILE + von[1],
            "TO": ",".join(n for n, _ in an), "RECIPIENT PROFILE URLS": ",".join(PROFILE + p for _, p in an), "DATE": datum,
            "SUBJECT": "", "CONTENT": text, "FOLDER": "INBOX", "ATTACHMENTS": ""}


def kontakt(vor, nach, adresse, tag="03 May 2024"):
    return {"First Name": vor, "Last Name": nach, "URL": adresse, "Connected On": tag}


IDA_1 = nachricht("f-ida", IDA, [ROBIN], "2026-06-09 10:00:00 UTC", "Passt dir der Dachstuhl am Freitag?")
IDA_2 = nachricht("f-ida", ROBIN, [IDA], "2026-06-10 10:00:00 UTC", "Freitag passt gut.")
JONAS_1 = nachricht("f-jonas", ROBIN, [JONAS], "2025-01-15 08:30:00 UTC", "Wie war die Messe?")
JONAS_ALT = nachricht("f-jonas", JONAS, [ROBIN], "2019-01-05 08:00:00 UTC", "Uralter Gruß")
MEHMET_ALT = nachricht("f-mehmet", MEHMET, [ROBIN], "2022-03-01 08:00:00 UTC", "Alte Anfrage")
# Jede Zeile nennt für sich nur ein Gegenüber; dass es eine Gruppe ist, zeigt erst die ganze Unterhaltung.
GRUPPE = [nachricht("f-gruppe", IDA, [ROBIN], "2026-06-01 09:00:00 UTC", "Gruppentext eins", "Lindenhof"),
          nachricht("f-gruppe", JONAS, [ROBIN], "2026-06-01 09:05:00 UTC", "Gruppentext zwei", "Lindenhof"),
          nachricht("f-gruppe", ROBIN, [IDA, JONAS], "2026-06-01 09:10:00 UTC", "Gruppentext drei", "Lindenhof")]
DIREKTE_TEXTE = {IDA_1["CONTENT"], IDA_2["CONTENT"], JONAS_1["CONTENT"]}
KONTAKTE = {("Ida Sommer", "ida-sommer", "2024-05-03"), ("Jonas Albrecht", "jonas-albrecht", "2023-11-21"),
            ("Helene Voss", "helene-voss", "2020-02-29")}


def bestand() -> dict:
    """Je Bereich die Seiten, wie LinkedIn sie liefert; danach kommt „No data found“."""
    return {
        "PROFILE": [[{"First Name": "Robin", "Last Name": "Beispiel"}]],
        "CONNECTIONS": [[kontakt("Ida", "Sommer", PROFILE + "Ida-Sommer/"), kontakt("", "", PROFILE + "ohne-namen")],
                        [kontakt("Jonas", "Albrecht", PROFILE + "jonas-albrecht", "21 Nov 2023"), kontakt("Ohne", "Profil", "")],
                        [kontakt("Helene", "Voss", PROFILE + "helene-voss", "29 Feb 2020")]],
        "INBOX": [[IDA_2, IDA_1, GRUPPE[0]], [GRUPPE[1], GRUPPE[2], JONAS_1], [MEHMET_ALT, JONAS_ALT]],
    }


# ---- Ersatz-Server ---------------------------------------------------------------------------------------------------

class Ersatz:
    """Antwortet wie die Schnittstelle und schreibt jeden Aufruf mit: Methode, Pfad, Angaben, Kopfzeilen."""

    def __init__(self):
        self.bestand, self.aufrufe = bestand(), []
        self.immer = None  # (Code, Text, Kopfzeilen): beantwortet jeden Aufruf so
        self.reissen = False  # Die Verbindung bricht nach dem Kopf und einem Teil des Inhalts ab
        self.bei = {}  # (Bereich, Seite): (Code, Text, Kopfzeilen)
        self.ereignisse = []  # Elemente von `memberChangeLogs`, wie LinkedIn sie liefert
        self.aenderungen_antwort = None  # (Code, Text, Kopfzeilen) statt der Ereignisse
        ersatz = self

        class H(http.server.BaseHTTPRequestHandler):
            def _alles(self):
                teile = urlsplit(self.path)
                angaben = {k: v[0] for k, v in parse_qs(teile.query).items()}
                ersatz.aufrufe.append({"methode": self.command, "adresse": self.path, "pfad": teile.path, "angaben": angaben,
                                       "kopf": dict(self.headers.items())})
                code, text, kopf = ersatz.antwort(teile.path, angaben, self.headers.get("Authorization"))
                roh = text.encode()
                self.send_response(code)
                for name, wert in {**kopf, "Content-Length": str(len(roh) + 1000 * ersatz.reissen)}.items():
                    self.send_header(name, wert)
                self.end_headers()
                self.wfile.write(roh)
                if ersatz.reissen:
                    time.sleep(0.2)  # erst kommt der Kopf an, dann reißt die Verbindung (RST statt eines ordentlichen Endes)
                    self.connection.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("ii", 1, 0))
                    os.close(self.connection.detach())

            do_GET = do_POST = do_PUT = do_PATCH = do_DELETE = do_HEAD = do_OPTIONS = _alles

            def log_message(self, *a):
                pass

        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.adresse = f"http://127.0.0.1:{self.server.server_port}/rest/"
        self.laeuft = True
        threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True).start()

    def antwort(self, pfad, angaben, ausweis):
        if self.immer:
            return self.immer
        if ausweis != "Bearer " + TOKEN:
            return 401, json.dumps({"message": f"Invalid access token {ausweis}"}), {}
        if pfad == "/rest/memberChangeLogs" and angaben.get("q") == "memberAndApplication":
            if self.aenderungen_antwort:
                return self.aenderungen_antwort
            ab = int(angaben.get("startTime", 0))
            return 200, json.dumps({"elements": [e for e in self.ereignisse if e["processedAt"] >= ab][:int(angaben.get("count", 10))]}), {}
        if pfad != "/rest/memberSnapshotData" or angaben.get("q") != "criteria":
            return 400, json.dumps({"message": "unbekannte Abfrage"}), {}
        bereich, seite = angaben.get("domain"), int(angaben.get("start", 0))
        if (bereich, seite) in self.bei:
            return self.bei[bereich, seite]
        seiten = self.bestand.get(bereich, [])
        if seite >= len(seiten):
            return 404, json.dumps({"message": "No data found for this memberId"}), {}
        return 200, json.dumps({"elements": [{"snapshotDomain": bereich, "snapshotData": seiten[seite]}]}), {}

    def stoppen(self):
        if self.laeuft:
            self.laeuft = False
            self.server.shutdown()
            self.server.server_close()


@pytest.fixture
def li():
    """Das Modul des Abrufs. Fehlt es, scheitert jeder Test für sich und nicht das Einsammeln der ganzen Datei."""
    try:
        return importlib.import_module("inbox.abruf_linkedin")
    except ModuleNotFoundError as f:
        if f.name != "inbox.abruf_linkedin":
            raise
        pytest.fail("Der Abruf fehlt noch: inbox/abruf_linkedin.py gibt es nicht (Issue #39)", pytrace=False)


@pytest.fixture
def server(li, monkeypatch):
    e = Ersatz()
    monkeypatch.setattr(li, "ADRESSE", e.adresse)
    yield e
    e.stoppen()


@pytest.fixture
def konto(li, speicher):
    return li.konto_einrichten(speicher)


async def lauf(li, speicher, konto, token=TOKEN, **angaben) -> str:
    return await abruf_mail.lauf(speicher, konto, li.Zugang(token), abruf=li.abrufen, **{"jetzt": JETZT, **angaben})


EIGENE_URN, IDA_URN = "urn:li:person:EIGENE1", "urn:li:person:IDA0001"


def ereignis(faden, urn, zeit: datetime, text, nr=1, format="TEXT"):
    """Ein Ereignis `messages` aus dem Änderungsabruf; die Unterhaltung heißt dort `urn:li:messagingThread:<Kennung>`."""
    ms = int(zeit.timestamp() * 1000)
    return {"owner": EIGENE_URN, "resourceName": "messages", "method": "CREATE", "id": nr, "processedAt": ms + 500, "capturedAt": ms + 500,
            "activity": {"author": urn, "thread": "urn:li:messagingThread:" + faden, "createdAt": ms, "attachments": [],
                         "content": {"format": format, "formatVersion": 1, "fallback": text}}}


def kontakte(speicher) -> set:
    zeilen = [(z["name"], z["profil"], z["verbunden_am"]) for z in speicher.db.execute("SELECT * FROM linkedin_kontakte")]
    assert len(zeilen) == len(set(zeilen))
    return set(zeilen)


def texte_im_speicher(speicher) -> list[str]:
    return sorted(z["text"] for z in speicher.db.execute("SELECT text FROM nachrichten"))


def faeden(speicher) -> dict:
    """Je Unterhaltung mit Nachrichten: Text der ersten Nachricht -> (Kopf, Nachrichten)."""
    ergebnis = {}
    for u in speicher.unterhaltungen(anzahl=200)["unterhaltungen"]:
        n = speicher.nachrichten(u["id"], anzahl=200)["nachrichten"]
        ergebnis[n[0]["text"]] = (u, n)
    return ergebnis


def protokoll(caplog) -> str:
    form = logging.Formatter("%(name)s %(levelname)s %(message)s")  # samt Spur eines Fehlers, wenn eine dabei ist
    return "\n".join(form.format(e) + repr(e.args) for e in caplog.records)


async def warten_bis(bedingung, sekunden: float = 10.0):
    ende = asyncio.get_running_loop().time() + sekunden
    while not bedingung():
        assert asyncio.get_running_loop().time() < ende, "Zeit abgelaufen"
        await asyncio.sleep(0.02)


# ---- Einstellungen und Schlüssel (AC-1) --------------------------------------------------------------------------------

def test_einstellungen_vorgaben_und_werte():
    e = einstellungen_modul.laden({})
    assert (e.linkedin_token, e.linkedin_takt, e.linkedin_rueckblick) == ("", 3600, 24)
    e = einstellungen_modul.laden({"INBOX_LINKEDIN_TOKEN": TOKEN, "INBOX_LINKEDIN_TAKT": "7200", "INBOX_LINKEDIN_RUECKBLICK": "6"})
    assert (e.linkedin_token, e.linkedin_takt, e.linkedin_rueckblick) == (TOKEN, 7200, 6)
    e = einstellungen_modul.laden({"INBOX_LINKEDIN_TOKEN": "", "INBOX_LINKEDIN_TAKT": "", "INBOX_LINKEDIN_RUECKBLICK": ""})
    assert (e.linkedin_token, e.linkedin_takt, e.linkedin_rueckblick) == ("", 3600, 24)


def test_takt_hat_eine_untergrenze():
    assert einstellungen_modul.laden({"INBOX_LINKEDIN_TAKT": "60"}).linkedin_takt == 60
    with pytest.raises(Fehler, match="^linkedin_takt$"):
        einstellungen_modul.laden({"INBOX_LINKEDIN_TAKT": "59"})


@pytest.mark.parametrize("name, code", [("INBOX_LINKEDIN_TAKT", "linkedin_takt"), ("INBOX_LINKEDIN_RUECKBLICK", "linkedin_rueckblick")])
@pytest.mark.parametrize("wert", ["0", "-1", "bald", "1.5", "٣٦٠٠", "999999999"])
def test_einstellungen_ungueltige_werte(name, code, wert):
    with pytest.raises(Fehler, match=f"^{code}$"):
        einstellungen_modul.laden({name: wert})
    for sprache in regeln.SPRACHEN:
        assert "fehler." + code in texte.KATALOGE[sprache]


def test_vorlage_nennt_linkedin_ohne_schluessel():
    vorlage = (Path(__file__).resolve().parents[1] / "betrieb/einstellungen.beispiel").read_text(encoding="utf-8")
    zeilen = dict(z.split("=", 1) for z in vorlage.splitlines() if z and not z.startswith("#"))
    assert {k: v for k, v in zeilen.items() if k.startswith("INBOX_LINKEDIN")} == {
        "INBOX_LINKEDIN_TOKEN": "", "INBOX_LINKEDIN_TAKT": "3600", "INBOX_LINKEDIN_RUECKBLICK": "24"}


async def test_ac1_ohne_schluessel_kein_konto_und_keine_anfrage(li, server, aiohttp_client, tmp_path):
    client = await aiohttp_client(app_bauen(Einstellungen(daten=str(tmp_path / "inbox.sqlite"), schluessel=SCHLUESSEL, linkedin_takt=1)))
    await asyncio.sleep(0.3)
    antwort = await client.get("/api/konten", headers={"Authorization": "Bearer " + SCHLUESSEL})
    assert (await antwort.json()) == {"konten": []} and server.aufrufe == []


async def test_ac1_der_schluessel_steht_in_keinem_protokoll(li, server, speicher, konto, caplog):
    caplog.set_level(logging.DEBUG)
    assert TOKEN not in repr(Einstellungen(linkedin_token=TOKEN)) + repr(li.Zugang(TOKEN))
    assert await lauf(li, speicher, konto) == ""
    server.immer = (500, f"Fehler bei Bearer {TOKEN}: Dachstuhl", {"X-Echo": TOKEN})  # die Quelle wiederholt den Schlüssel
    assert await lauf(li, speicher, konto) == "antwort"
    server.immer = None
    anzahl = len(server.aufrufe)
    kaputt = TOKEN + "\nX-Fremd: 1"  # so nicht versendbar; der Fehlertext der Bibliothek enthielte ihn
    assert await lauf(li, speicher, konto, kaputt) != "" and len(server.aufrufe) == anzahl
    assert await lauf(li, speicher, konto, "falsch-" + TOKEN) == "schluessel"
    zeilen = protokoll(caplog)
    assert "linkedin" in zeilen.lower() and "antwort" in zeilen  # die Störung ist vermerkt
    for geheim in (TOKEN, "Dachstuhl", "Ida", "ida-sommer", "Robin", "Traceback"):
        assert geheim not in zeilen
    assert TOKEN not in "\n".join(speicher.db.iterdump())


# ---- Kontakte (AC-2) ---------------------------------------------------------------------------------------------------

async def test_ac2_kontakte_mit_name_profil_und_tag(li, server, speicher, konto):
    server.bestand["INBOX"] = [[IDA_1, IDA_2]]
    assert await lauf(li, speicher, konto) == ""
    assert kontakte(speicher) == KONTAKTE  # über alle Seiten; ohne Name oder ohne Profil: übergangen
    # Jonas und Helene sind nur Kontakte, ohne Nachricht: Aus ihnen wird keine Person und keine Kennung.
    assert [p["name"] for p in speicher.personen()] == ["Ida Sommer"]
    assert {z["wert"] for z in speicher.db.execute("SELECT wert FROM kennungen")} <= {"ida-sommer", "robin-beispiel"}


async def test_verschwundener_kontakt_bleibt_und_ein_neuer_name_ergibt_keinen_zweiten(li, server, speicher, konto):
    assert await lauf(li, speicher, konto) == ""
    server.bestand["CONNECTIONS"] = [[kontakt("Ida", "Sommer-Voss", "https://de.linkedin.com/in/IDA-SOMMER?trk=x")]]
    assert await lauf(li, speicher, konto) == ""
    assert kontakte(speicher) == {k for k in KONTAKTE if k[1] != "ida-sommer"} | {("Ida Sommer-Voss", "ida-sommer", "2024-05-03")}
    server.bestand["CONNECTIONS"] = []  # „No data found“ schon auf der ersten Seite
    assert await lauf(li, speicher, konto) == "" and len(kontakte(speicher)) == 3


# ---- Nachrichten (AC-3) ------------------------------------------------------------------------------------------------

async def test_ac3_direkte_nachrichten_mit_richtung_zeit_und_text(li, server, speicher, konto):
    assert await lauf(li, speicher, konto) == ""
    alle = faeden(speicher)
    assert set(alle) == {IDA_1["CONTENT"], JONAS_1["CONTENT"]}  # älter als 24 Monate: fehlt, auch in derselben Unterhaltung
    u, n = alle[IDA_1["CONTENT"]]
    assert u["art"] == "direkt" and [(b["art"], b["wert"], b["name"]) for b in u["beteiligte"]] == [("linkedin", "ida-sommer", "Ida Sommer")]
    assert [(x["richtung"], x["zeit"], x["text"], x["von"]["wert"]) for x in n] == [
        ("eingehend", "2026-06-09T10:00:00Z", IDA_1["CONTENT"], "ida-sommer"),
        ("ausgehend", "2026-06-10T10:00:00Z", IDA_2["CONTENT"], "robin-beispiel")]
    # Nur eine eigene Nachricht im Zeitraum: Das Gegenüber ist trotzdem bekannt.
    u, n = alle[JONAS_1["CONTENT"]]
    assert [(x["richtung"], x["zeit"]) for x in n] == [("ausgehend", "2025-01-15T08:30:00Z")]
    assert [b["wert"] for b in u["beteiligte"]] == ["jonas-albrecht"]
    assert sorted(p["name"] for p in speicher.personen()) == ["Ida Sommer", "Jonas Albrecht"]  # ich bin keine Person
    assert speicher.konto(konto)["kanal"] == speicher.konto(konto)["kurzname"] == "linkedin"
    assert speicher.konto(konto)["zustand"] == "laeuft" and speicher.konto(konto)["letzter_abruf"]


async def test_ac3_der_rueckblick_gilt(li, server, speicher, konto):
    assert await lauf(li, speicher, konto, rueckblick=1) == ""
    assert texte_im_speicher(speicher) == sorted([IDA_1["CONTENT"], IDA_2["CONTENT"]])


async def test_ac3_grenze_des_rueckblicks(li, server, speicher, konto):
    server.bestand["INBOX"].append([nachricht("f-ida", IDA, [ROBIN], JETZT - timedelta(days=720), "gerade noch"),
                                    nachricht("f-ida", IDA, [ROBIN], JETZT - timedelta(days=740), "knapp zu alt")])
    assert await lauf(li, speicher, konto) == ""
    assert texte_im_speicher(speicher) == sorted(DIREKTE_TEXTE | {"gerade noch"})


async def test_wer_nur_heisst_wie_ich_ist_nicht_ich(li, server, speicher, konto):
    """Das eigene Profil ist die Absender-Adresse mit meinem Namen, die in den meisten Unterhaltungen vorkommt."""
    namensvetter = ("Robin Beispiel", "robin-beispiel-2")
    # Er schreibt öfter als ich, aber nur in einer Unterhaltung.
    server.bestand["INBOX"].insert(0, [nachricht("f-vetter", namensvetter, [ROBIN], JETZT - timedelta(hours=n), f"Wir heißen gleich {n}")
                                       for n in range(1, 9)])
    assert await lauf(li, speicher, konto) == ""
    u, n = faeden(speicher)["Wir heißen gleich 8"]
    assert {x["richtung"] for x in n} == {"eingehend"} and [b["wert"] for b in u["beteiligte"]] == ["robin-beispiel-2"]
    assert [x["richtung"] for x in faeden(speicher)[IDA_1["CONTENT"]][1]] == ["eingehend", "ausgehend"]


async def test_gleichstand_beim_eigenen_profil_gilt_als_nicht_bestimmbar(li, server, speicher, konto):
    server.bestand["INBOX"] = [[IDA_1, IDA_2, nachricht("f-vetter", ("Robin Beispiel", "robin-beispiel-2"), [ROBIN], "2026-06-10 11:00:00 UTC", "Hallo")]]
    assert await lauf(li, speicher, konto) == "antwort" and texte_im_speicher(speicher) == [] and kontakte(speicher) == KONTAKTE
    server.bestand["INBOX"] = []  # auch ganz ohne Nachrichten ist es nicht bestimmbar
    assert await lauf(li, speicher, konto) == "antwort" and kontakte(speicher) == KONTAKTE


@pytest.mark.parametrize("profil", [[], [[{"First Name": "Ganz", "Last Name": "Anders"}]], [[{"First Name": "", "Last Name": ""}]]])
async def test_eigenes_profil_nicht_bestimmbar_nur_kontakte(li, server, speicher, konto, profil):
    server.bestand["PROFILE"] = profil
    assert await lauf(li, speicher, konto) == "antwort"
    k = speicher.konto(konto)
    assert (k["zustand"], k["zustand_grund"]) == ("gestoert", "antwort")
    assert kontakte(speicher) == KONTAKTE and texte_im_speicher(speicher) == []
    assert speicher.personen() == [] and speicher.gruppen() == []
    server.bestand = bestand()
    assert await lauf(li, speicher, konto) == "" and set(texte_im_speicher(speicher)) == DIREKTE_TEXTE


# ---- Nicht doppelt (AC-4) ----------------------------------------------------------------------------------------------

async def test_ac4_zweiter_durchgang_aendert_nichts_und_neues_kommt_einmal(li, server, speicher, konto):
    def abbild():  # alles außer dem Zeitpunkt des letzten Abrufs, der allein zählt nicht als Änderung
        return [z for z in speicher.db.iterdump() if not z.startswith('INSERT INTO "konten"')]

    assert await lauf(li, speicher, konto) == ""
    vorher, stand = abbild(), speicher.stand()
    assert len(texte_im_speicher(speicher)) == 3
    assert await lauf(li, speicher, konto) == ""
    assert speicher.stand() == stand and abbild() == vorher
    # Neues steht vorn; dadurch rücken alle Zeilen weiter. Gleicher Text zu anderer Zeit ist eine andere Nachricht.
    server.bestand["INBOX"].insert(0, [nachricht("f-ida", ROBIN, [IDA], "2026-06-10 11:00:00 UTC", IDA_2["CONTENT"])])
    for _ in range(2):
        assert await lauf(li, speicher, konto) == ""
        assert texte_im_speicher(speicher) == sorted([*DIREKTE_TEXTE, IDA_2["CONTENT"]])
        assert len(faeden(speicher)) == 2 and kontakte(speicher) == KONTAKTE
    assert speicher.stand() > stand


@pytest.mark.parametrize("alt, neu", [(IDA, "ida-sommer-berlin"), (ROBIN, "robin-b")])
async def test_ac4_neue_profiladresse_ergibt_keine_doppelten(li, server, speicher, konto, alt, neu):
    """Nach dem Wechsel einer Profiladresse nennt der Bestand die neue auch bei alten Nachrichten."""
    assert await lauf(li, speicher, konto) == ""
    vorher = {t: (u["id"], [(x["id"], x["richtung"]) for x in n]) for t, (u, n) in faeden(speicher).items()}
    server.bestand = json.loads(json.dumps(server.bestand).replace(PROFILE + alt[1], PROFILE + neu))
    assert await lauf(li, speicher, konto) == ""
    assert {t: (u["id"], [(x["id"], x["richtung"]) for x in n]) for t, (u, n) in faeden(speicher).items()} == vorher
    server.bestand["INBOX"].insert(0, [nachricht("f-ida", (alt[0], neu), [ROBIN if alt == IDA else IDA], "2026-06-10 11:00:00 UTC", "Neue Adresse")])
    assert await lauf(li, speicher, konto) == "" and texte_im_speicher(speicher) == sorted([*DIREKTE_TEXTE, "Neue Adresse"])


async def test_ac4_ein_spaeter_bekannter_absender_ergibt_keine_doppelte(li, server, speicher, konto):
    namenlos = {**nachricht("f-ida", ("", ""), [ROBIN], "2026-06-10 11:00:00 UTC", "Erst ohne Absender"), "SENDER PROFILE URL": ""}
    server.bestand["INBOX"].insert(0, [namenlos])
    assert await lauf(li, speicher, konto) == ""
    vorher, stand = texte_im_speicher(speicher), speicher.stand()
    assert "Erst ohne Absender" in vorher
    for bekannt in ({"FROM": IDA[0]}, {"SENDER PROFILE URL": PROFILE + IDA[1]}):
        namenlos.update(bekannt)
        assert await lauf(li, speicher, konto) == "" and texte_im_speicher(speicher) == vorher and speicher.stand() == stand


async def test_ac4_in_einer_gruppe_zaehlt_wer_geschrieben_hat(li, server, speicher, konto):
    """Zwei Leute schreiben in derselben Sekunde dasselbe: Das sind zwei Nachrichten."""
    server.bestand["INBOX"].insert(0, [nachricht("f-gruppe", wer, [ROBIN], "2026-06-02 09:00:00 UTC", "Bin dabei") for wer in (IDA, JONAS)])
    assert await lauf(li, speicher, konto) == ""
    speicher.gruppe_waehlen(speicher.gruppen()[0]["id"], True)
    for _ in range(2):
        assert await lauf(li, speicher, konto) == "" and texte_im_speicher(speicher).count("Bin dabei") == 2


# ---- Gruppen (AC-5) ----------------------------------------------------------------------------------------------------

async def test_ac5_gruppe_wird_gemeldet_und_erst_nach_auswahl_gespeichert(li, server, speicher, konto):
    assert await lauf(li, speicher, konto) == ""
    gruppe, = speicher.gruppen()
    assert (gruppe["titel"], gruppe["ausgewaehlt"], gruppe["anzahl"], gruppe["konto"]) == ("Lindenhof", None, 0, konto)
    # Für die Karte (#404): Mitglieder, Personen samt mir und letzte Aktivität, ohne gespeicherte Nachricht.
    assert (sorted(gruppe["mitglieder"]), gruppe["personen"], gruppe["zuletzt"]) == (["Ida Sommer", "Jonas Albrecht"], 3, "2026-06-01T09:10:00Z")
    assert not [t for t in texte_im_speicher(speicher) if "Gruppentext" in t]
    assert speicher.suche("Gruppentext")["treffer"] == []
    speicher.gruppe_waehlen(gruppe["id"], True)
    assert await lauf(li, speicher, konto) == ""
    n = speicher.nachrichten(gruppe["id"])["nachrichten"]
    assert [(x["text"], x["richtung"]) for x in n] == [("Gruppentext eins", "eingehend"), ("Gruppentext zwei", "eingehend"),
                                                       ("Gruppentext drei", "ausgehend")]


async def test_ac5_gruppe_allein_an_den_empfaengern_erkannt(li, server, speicher, konto):
    server.bestand["INBOX"].insert(0, [nachricht("f-rund", ROBIN, [IDA, MEHMET], "2026-06-08 09:00:00 UTC", "An euch beide", "Sommerfest")])
    assert await lauf(li, speicher, konto) == ""
    assert {(g["titel"], g["ausgewaehlt"]) for g in speicher.gruppen()} == {("Lindenhof", None), ("Sommerfest", None)}
    assert set(texte_im_speicher(speicher)) == DIREKTE_TEXTE and "Mehmet Yilmaz" not in {p["name"] for p in speicher.personen()}


async def test_ac5_aus_einer_direkten_unterhaltung_wird_spaeter_eine_gruppe(li, server, speicher, konto):
    """Kommt später jemand dazu, wird von da an nichts mehr daraus gespeichert, und der übrige Abruf läuft weiter."""
    assert await lauf(li, speicher, konto) == ""
    server.bestand["INBOX"].insert(0, [nachricht("f-ida", MEHMET, [ROBIN], "2026-06-10 11:00:00 UTC", "Bin jetzt auch dabei"),
                                       nachricht("f-jonas", JONAS, [ROBIN], "2026-06-10 11:30:00 UTC", "Messe war gut")])
    assert await lauf(li, speicher, konto) == ""
    assert set(texte_im_speicher(speicher)) == DIREKTE_TEXTE | {"Messe war gut"}


def ohne_profil(zeile, absender=False, empfaenger=False):
    return {**zeile, **({"SENDER PROFILE URL": ""} if absender else {}), **({"RECIPIENT PROFILE URLS": ""} if empfaenger else {})}


async def test_ac5_ein_unbekannter_name_ohne_profil_zaehlt_als_weiteres_gegenueber(li, server, speicher, konto):
    fremd = ("LinkedIn Member", "x")
    server.bestand["INBOX"].insert(0, [
        # einmal als Absender, einmal nur als zweiter Name unter den Empfängern
        ohne_profil(nachricht("f-ida", fremd, [ROBIN], "2026-06-10 11:00:00 UTC", "Hallo zusammen", "Runde A"), absender=True),
        {**nachricht("f-b", ROBIN, [MEHMET, fremd], "2026-06-10 11:05:00 UTC", "An euch beide", "Runde B"),
         "RECIPIENT PROFILE URLS": PROFILE + MEHMET[1]}])
    assert await lauf(li, speicher, konto) == ""
    assert {g["titel"] for g in speicher.gruppen()} == {"Runde A", "Runde B", "Lindenhof"}
    assert texte_im_speicher(speicher) == [JONAS_1["CONTENT"]]


def zeile(von, an, adressen, text="Fremder Text", datum="2026-06-08 09:00:00 UTC"):
    """Eine Zeile der Unterhaltung `f-g` mit genau diesen Angaben; `von` ist (Name, Adresse)."""
    return {**nachricht("f-g", ROBIN, [], datum, text, "Runde"), "FROM": von[0], "SENDER PROFILE URL": von[1], "TO": an, "RECIPIENT PROFILE URLS": adressen}


ICH, IHR, SEIN = (ROBIN[0], PROFILE + ROBIN[1]), (IDA[0], PROFILE + IDA[1]), (JONAS[0], PROFILE + JONAS[1])


@pytest.mark.parametrize("fremde", [
    # Namensgleich mit dem Gegenüber oder mit mir und ohne Profil: In derselben Zeile ist der Name schon vergeben.
    zeile(ICH, "Ida Sommer,Ida Sommer", IHR[1]), zeile(IHR, "Ida Sommer", ""), zeile((IDA[0], ""), "Robin Beispiel,Ida Sommer", f"{ICH[1]},{IHR[1]}"),
    zeile(ICH, "Ida Sommer,Robin Beispiel", IHR[1]), zeile(ICH, "Robin Beispiel", ""),
    # Zwei Leute ohne Profil und mit gleichem Namen.
    zeile(ICH, "LinkedIn Member,LinkedIn Member", ""),
    # Andere Trennzeichen.
    zeile(ICH, "Ida Sommer;Jonas Albrecht", f"{IHR[1]};{SEIN[1]}"), zeile(ICH, "Ida Sommer; Jonas Albrecht", ""),
    zeile(ICH, "Ida Sommer Jonas Albrecht", f"{IHR[1]} {SEIN[1]}"), zeile(ICH, "", f"{IHR[1]}\n{SEIN[1]}"),
    # Eine Adresse, die kein Profil ist, steht für jemanden ohne Profil.
    zeile(ICH, "Ida Sommer,Jonas Albrecht", f"{IHR[1]},n/a"), zeile(ICH, "", f"{IHR[1]},n/a"),
    zeile(("Holzbau Linde", "https://www.linkedin.com/company/holzbau-linde"), ROBIN[0], ICH[1]), zeile(("Holzbau Linde", "n/a"), ROBIN[0], ICH[1])])
@pytest.mark.parametrize("allein", [False, True])
async def test_ac5_im_zweifel_eine_gruppe(li, server, speicher, konto, fremde, allein):
    """Ob mit oder ohne weitere Zeilen von Ida: Nichts davon darf als Gespräch zu zweit gespeichert werden."""
    server.bestand["INBOX"].insert(0, [fremde] if allein else [zeile(IHR, ROBIN[0], ICH[1], "Text von Ida"), fremde])
    assert await lauf(li, speicher, konto) == ""
    assert set(texte_im_speicher(speicher)) == DIREKTE_TEXTE
    assert allein or {g["titel"] for g in speicher.gruppen()} == {"Runde", "Lindenhof"}


@pytest.mark.parametrize("eigene", [
    zeile(ICH, "Ida Sommer", "n/a"), zeile(ICH, "Ida Sommer", "nicht bekannt"), zeile(ICH, "Ida Sommer", ""), zeile((ROBIN[0], ""), "Ida Sommer", IHR[1]),
    zeile(ICH, "Ida Sommer,Robin Beispiel", f"{IHR[1]},{ICH[1]}"),  # ich stehe auch unter den Empfängern
    zeile(ICH, "Robin Beispiel", ICH[1]), zeile(ICH, "Ida Sommer", IHR[1] + ", "), zeile(ICH, "Ida Sommer, ", IHR[1]), zeile(ICH, "", IHR[1])])
async def test_ac5_ein_gespraech_zu_zweit_bleibt_eines(li, server, speicher, konto, eigene):
    server.bestand["INBOX"].insert(0, [zeile(IHR, ROBIN[0], ICH[1], "Text von Ida", "2026-06-07 09:00:00 UTC"), eigene])
    assert await lauf(li, speicher, konto) == ""
    u, n = faeden(speicher)["Text von Ida"]
    assert [x["richtung"] for x in n] == ["eingehend", "ausgehend"] and [b["wert"] for b in u["beteiligte"]] == ["ida-sommer"]


async def test_kein_profil_ist_auch_kein_kontakt_und_keine_person(li, server, speicher, konto):
    for nr, adresse in enumerate(("n/a", "https://www.linkedin.com/company/holzbau-linde", "https://example.org/linkedin.com/in/x", "nur-text")):
        server.bestand["CONNECTIONS"][0].append(kontakt("Kein", "Profil", adresse))
        server.bestand["INBOX"].insert(0, [{**zeile(("Kein Profil", adresse), ROBIN[0], ICH[1]), "CONVERSATION ID": f"f-{nr}"}])
    assert await lauf(li, speicher, konto) == "" and kontakte(speicher) == KONTAKTE
    assert set(texte_im_speicher(speicher)) == DIREKTE_TEXTE and {p["name"] for p in speicher.personen()} == {"Ida Sommer", "Jonas Albrecht"}


async def test_in_einer_gruppe_wird_ein_namensgleicher_nicht_zugeordnet(li, server, speicher, konto):
    server.bestand["INBOX"].insert(0, [zeile(IHR, "Robin Beispiel,Ida Sommer", ICH[1], "Von Ida"),
                                       zeile((IDA[0], ""), ROBIN[0], ICH[1], "Von wem?")])
    assert await lauf(li, speicher, konto) == ""
    speicher.gruppe_waehlen(next(g["id"] for g in speicher.gruppen() if g["titel"] == "Runde"), True)
    for _ in range(2):
        assert await lauf(li, speicher, konto) == ""
        n = {x["text"]: x["von"] for x in faeden(speicher)["Von Ida"][1]}
        assert n["Von Ida"]["wert"] == "ida-sommer" and n["Von wem?"] is None and len(texte_im_speicher(speicher)) == 5


async def test_fehlt_nur_einer_zeile_das_profil_gilt_der_name(li, server, speicher, konto):
    """Dieselben Leute, einmal ohne Profiladresse: keine Gruppe, und die Richtung stimmt."""
    server.bestand["INBOX"].insert(0, [
        ohne_profil(nachricht("f-ida", IDA, [ROBIN], "2026-06-10 11:00:00 UTC", "von Ida"), absender=True, empfaenger=True),
        ohne_profil(nachricht("f-ida", ROBIN, [IDA], "2026-06-10 11:05:00 UTC", "von mir"), absender=True, empfaenger=True)])
    assert await lauf(li, speicher, konto) == ""
    u, n = faeden(speicher)[IDA_1["CONTENT"]]
    assert [(x["text"], x["richtung"], x["von"]["wert"]) for x in n[2:]] == [("von Ida", "eingehend", "ida-sommer"),
                                                                           ("von mir", "ausgehend", "robin-beispiel")]
    assert [b["wert"] for b in u["beteiligte"]] == ["ida-sommer"]


async def test_zeile_ganz_ohne_absender_macht_aus_einem_gespraech_keine_gruppe(li, server, speicher, konto):
    leer = {**nachricht("f-ida", ("", ""), [], "2026-06-10 11:00:00 UTC", "Hinweis ohne Absender"), "SENDER PROFILE URL": ""}
    # Dass irgendwo ein leerer Name neben einem Profil steht, macht leere Empfänger nicht zu einem Gegenüber.
    server.bestand["INBOX"].insert(0, [leer, nachricht("f-jonas", ("", "jonas-albrecht"), [], "2026-06-10 11:01:00 UTC", "Bis bald")])
    assert await lauf(li, speicher, konto) == ""
    assert [g["titel"] for g in speicher.gruppen()] == ["Lindenhof"]
    assert set(texte_im_speicher(speicher)) == DIREKTE_TEXTE | {"Hinweis ohne Absender", "Bis bald"}
    n = faeden(speicher)[IDA_1["CONTENT"]][1]
    assert (n[2]["richtung"], n[2]["von"]) == ("eingehend", None)


async def test_name_mit_komma_aus_den_kontakten_ist_ein_gegenueber(li, server, speicher, konto):
    server.bestand["CONNECTIONS"].append([kontakt("Mehmet", "Yilmaz, MBA", PROFILE + MEHMET[1])])
    server.bestand["INBOX"].insert(0, [nachricht("f-m", ROBIN, [("Mehmet Yilmaz, MBA", MEHMET[1])], "2026-06-10 11:00:00 UTC", "Glückwunsch")])
    assert await lauf(li, speicher, konto) == ""
    u, _ = faeden(speicher)["Glückwunsch"]
    assert [(b["wert"], b["name"]) for b in u["beteiligte"]] == [("mehmet-yilmaz", "Mehmet Yilmaz, MBA")]


async def test_einziges_gegenueber_ohne_profil_wird_uebergangen_und_gezaehlt(li, server, speicher, konto, caplog):
    fremd = ("Ehemaliges Mitglied", "x")
    server.bestand["INBOX"].insert(0, [
        ohne_profil(nachricht("f-weg", fremd, [ROBIN], "2026-06-10 11:00:00 UTC", "Geheimer Abschied"), absender=True),
        ohne_profil(nachricht("f-weg", ROBIN, [fremd], "2026-06-10 11:05:00 UTC", "Mach es gut"), empfaenger=True),
        ohne_profil(nachricht("f-weg-2", ROBIN, [("Noch Jemand", "x")], "2026-06-10 11:06:00 UTC", "Bist du noch da?"), empfaenger=True)])
    assert await lauf(li, speicher, konto) == ""
    assert set(texte_im_speicher(speicher)) == DIREKTE_TEXTE and [g["titel"] for g in speicher.gruppen()] == ["Lindenhof"]
    zeilen = protokoll(caplog)
    assert "2 Unterhaltungen ohne Profil" in zeilen
    for geheim in ("Ehemaliges", "Noch Jemand", "f-weg", "Abschied"):
        assert geheim not in zeilen


async def test_gruppe_ohne_nachricht_im_rueckblick_wird_nicht_gemeldet(li, server, speicher, konto):
    server.bestand["INBOX"].append([nachricht("f-alt", ROBIN, [IDA, JONAS], "2020-01-01 10:00:00 UTC", "Alte Runde", "Alte Runde")])
    assert await lauf(li, speicher, konto) == "" and [g["titel"] for g in speicher.gruppen()] == ["Lindenhof"]


# ---- Änderungsabruf (#11): neue Nachrichten, bevor der Bestand sie führt -------------------------------------------------

NEU = datetime(2026, 6, 10, 11, 30, 5, tzinfo=timezone.utc)  # nach IDA_2, vor JETZT


async def test_11_eine_neue_nachricht_steht_schon_vor_dem_bestand_da(li, server, speicher, konto):
    server.ereignisse = [ereignis("f-ida", IDA_URN, NEU, "Neu aus dem Änderungsabruf")]
    assert await lauf(li, speicher, konto) == ""
    _, nachrichten = faeden(speicher)[IDA_1["CONTENT"]]
    neu = [n for n in nachrichten if n["text"] == "Neu aus dem Änderungsabruf"]
    assert len(neu) == 1 and neu[0]["richtung"] == "eingehend" and neu[0]["zeit"].startswith("2026-06-10T11:30:05")


async def test_11_eigene_nachricht_ist_ausgehend(li, server, speicher, konto):
    server.ereignisse = [ereignis("f-ida", EIGENE_URN, NEU, "Meine neue Antwort")]
    assert await lauf(li, speicher, konto) == ""
    neu = [n for n in faeden(speicher)[IDA_1["CONTENT"]][1] if n["text"] == "Meine neue Antwort"]
    assert len(neu) == 1 and neu[0]["richtung"] == "ausgehend"


async def test_11_dieselbe_nachricht_aus_dem_bestand_wird_keine_dublette(li, server, speicher, konto):
    server.ereignisse = [ereignis("f-ida", IDA_URN, NEU, "Kommt zweimal an"), ereignis("f-ida", EIGENE_URN, NEU + timedelta(minutes=1), "Ich auch", 2)]
    assert await lauf(li, speicher, konto) == ""
    vorher = texte_im_speicher(speicher)
    server.bestand["INBOX"].append([nachricht("f-ida", IDA, [ROBIN], NEU, "Kommt zweimal an"),
                                    nachricht("f-ida", ROBIN, [IDA], NEU + timedelta(minutes=1), "Ich auch")])
    assert await lauf(li, speicher, konto) == "" and texte_im_speicher(speicher) == vorher
    assert await lauf(li, speicher, konto) == "" and texte_im_speicher(speicher) == vorher


async def test_11_bestand_zuerst_dann_ereignis_ist_ebenfalls_keine_dublette(li, server, speicher, konto):
    server.bestand["INBOX"].append([nachricht("f-ida", IDA, [ROBIN], NEU, "Erst Bestand")])
    server.ereignisse = [ereignis("f-ida", IDA_URN, NEU, "Erst Bestand")]
    assert await lauf(li, speicher, konto) == ""
    assert texte_im_speicher(speicher).count("Erst Bestand") == 1


async def test_11_unbekannte_unterhaltung_und_gruppe_und_anderes_format_warten_auf_den_bestand(li, server, speicher, konto):
    server.ereignisse = [ereignis("f-unbekannt", IDA_URN, NEU, "Fremder Faden"), ereignis("f-gruppe", IDA_URN, NEU, "In der Gruppe", 2),
                         ereignis("f-ida", IDA_URN, NEU, "Anderes Format", 3, format="RICH"),
                         {**ereignis("f-ida", IDA_URN, NEU, "Anderer Name", 4), "resourceName": "invitations"}]
    assert await lauf(li, speicher, konto) == ""
    gespeichert = texte_im_speicher(speicher)
    assert not {"Fremder Faden", "In der Gruppe", "Anderes Format", "Anderer Name"} & set(gespeichert)


async def test_11_ein_gestoerter_aenderungsabruf_haelt_den_bestand_nicht_auf(li, server, speicher, konto):
    server.aenderungen_antwort = (500, "kaputt", {})
    assert await lauf(li, speicher, konto) == "" and set(texte_im_speicher(speicher)) == DIREKTE_TEXTE


async def test_11_unbrauchbare_ereignisse_halten_nichts_auf(li, server, speicher, konto):
    gut = [ereignis("f-ida", IDA_URN, NEU + timedelta(seconds=i), f"Ohne Kennung {i}") for i in range(2)]
    for e in gut:
        del e["id"]
    schief = [{**ereignis("f-ida", IDA_URN, NEU, "Zeit sinnlos", 8), "activity": {**ereignis("f-ida", IDA_URN, NEU, "x")["activity"], "createdAt": 10**20}},
              ereignis("f-ida", IDA_URN, NEU, "Kennung ist eine Liste", [1])]
    server.ereignisse = [*gut, *schief]
    assert await lauf(li, speicher, konto) == ""
    assert {"Ohne Kennung 0", "Ohne Kennung 1", "Kennung ist eine Liste"} <= set(texte_im_speicher(speicher))
    assert "Zeit sinnlos" not in texte_im_speicher(speicher)


async def test_11_der_aenderungsabruf_blaettert_und_liest_nur(li, server, speicher, konto):
    server.ereignisse = [ereignis("f-ida", IDA_URN, NEU + timedelta(seconds=i), f"Viele {i}", i + 1) for i in range(120)]
    assert await lauf(li, speicher, konto) == ""
    assert sum(t.startswith("Viele ") for t in texte_im_speicher(speicher)) == 120
    aufrufe = [a for a in server.aufrufe if a["pfad"].endswith("memberChangeLogs")]
    assert len(aufrufe) >= 3 and {a["methode"] for a in aufrufe} == {"GET"} and all(a["angaben"]["count"] == "50" for a in aufrufe)


# ---- Nur lesen (AC-6) --------------------------------------------------------------------------------------------------

async def test_ac6_nur_get_und_nur_der_bestand(li, server, speicher, konto):
    assert await lauf(li, speicher, konto) == ""
    assert {a["methode"] for a in server.aufrufe} == {"GET"} and {a["pfad"] for a in server.aufrufe} == {"/rest/memberSnapshotData", "/rest/memberChangeLogs"}
    assert all(a["kopf"]["Authorization"] == "Bearer " + TOKEN and a["kopf"]["Linkedin-Version"] == "202312" for a in server.aufrufe)
    assert TOKEN not in "".join(a["adresse"] for a in server.aufrufe)  # der Schlüssel steht nur im Kopf
    # Jeder Bereich wird Seite für Seite gelesen, bis „No data found“ kommt, und keiner darüber hinaus.
    gelesen = {}
    for a in (a for a in server.aufrufe if a["pfad"].endswith("memberSnapshotData")):
        gelesen.setdefault(a["angaben"]["domain"], []).append(int(a["angaben"].get("start", 0)))
    assert set(gelesen) == {"PROFILE", "CONNECTIONS", "INBOX", "INVITATIONS"}
    assert gelesen["CONNECTIONS"] == [0, 1, 2, 3] and gelesen["INBOX"] == [0, 1, 2, 3]


@pytest.mark.parametrize("code", [301, 302, 303, 307, 308])
async def test_ac6_eine_weiterleitung_wird_nicht_befolgt(li, server, speicher, konto, code):
    ziel = Ersatz()  # gäbe bereitwillig alles heraus
    try:
        server.immer = (code, "", {"Location": ziel.adresse + "memberSnapshotData?q=criteria&domain=PROFILE&start=0"})
        assert await lauf(li, speicher, konto) == "antwort"
        assert ziel.aufrufe == [] and server.aufrufe and {a["methode"] for a in server.aufrufe} == {"GET"}
        # Auch nicht mitten im Bestand.
        server.bei["INBOX", 1], server.immer = server.immer, None
        assert await lauf(li, speicher, konto) == "antwort" and ziel.aufrufe == []
    finally:
        ziel.stoppen()


def test_ac6_im_betrieb_geht_es_nur_an_linkedin(li):
    assert li.ADRESSE == "https://api.linkedin.com/rest/"
    # Keine Einstellung lenkt den Abruf um: Es gibt genau die drei aus der Spec.
    assert {f for f in Einstellungen.__dataclass_fields__ if "linkedin" in f} == {"linkedin_token", "linkedin_takt", "linkedin_rueckblick"}


# ---- Störungen (AC-7) --------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("antwort, grund", [
    ((401, '{"message": "Expired"}', {}), "schluessel"), ((403, '{"message": "Denied"}', {}), "schluessel"),
    ((429, '{"message": "Too many"}', {}), "pause"), ((500, "", {}), "antwort"), ((404, '{"message": "Not here"}', {}), "antwort"), ((426, '{"message": "Version"}', {}), "antwort"),
    ((200, "<html>Wartung</html>", {}), "antwort"), ((200, '{"anders": 1}', {}), "antwort"), ((200, "[]", {}), "antwort"),
    (None, "verbindung")])
async def test_ac7_stoerung_mit_grund_und_wieder_gut(li, server, speicher, konto, monkeypatch, antwort, grund):
    if antwort is None:
        aus = Ersatz()
        aus.stoppen()  # unter dieser Adresse antwortet niemand mehr
        monkeypatch.setattr(li, "ADRESSE", aus.adresse)
    else:
        server.immer = antwort
    assert await lauf(li, speicher, konto) == grund
    k = speicher.konto(konto)
    assert (k["zustand"], k["zustand_grund"], k["letzter_abruf"]) == ("gestoert", grund, None) and k["zustand_seit"]
    monkeypatch.setattr(li, "ADRESSE", server.adresse)
    server.immer = None
    assert await lauf(li, speicher, konto) == ""
    k = speicher.konto(konto)
    assert (k["zustand"], k["zustand_grund"]) == ("laeuft", "") and k["letzter_abruf"]
    assert set(texte_im_speicher(speicher)) == DIREKTE_TEXTE


@pytest.mark.parametrize("bereich", ["CONNECTIONS", "INBOX"])
@pytest.mark.parametrize("code, grund", [(401, "schluessel"), (403, "schluessel"), (429, "pause"), (500, "antwort"), (503, "antwort"), (302, "antwort")])
async def test_ac7_ende_gilt_nur_bei_passendem_status(li, server, speicher, konto, bereich, code, grund):
    """„No data found“ mitten im Bestand unter einem anderen Status: lieber sichtbar gestört als still unvollständig."""
    server.bei[bereich, 1] = (code, '{"message": "No data found for this memberId"}', {})
    assert await lauf(li, speicher, konto) == grund and speicher.konto(konto)["zustand_grund"] == grund
    assert texte_im_speicher(speicher) == [] and speicher.gruppen() == []


@pytest.mark.parametrize("code", [400, 404, 422])
async def test_ende_bei_jedem_status_fuer_eine_unpassende_anfrage(li, server, speicher, konto, code):
    for bereich in ("PROFILE", "CONNECTIONS", "INBOX"):
        server.bei[bereich, len(server.bestand[bereich])] = (code, '{"message": "NO DATA FOUND"}', {})
    assert await lauf(li, speicher, konto) == "" and set(texte_im_speicher(speicher)) == DIREKTE_TEXTE


@pytest.mark.parametrize("code", [500, 200])
async def test_ac7_abriss_mitten_in_der_antwort_ist_eine_stoerung_der_verbindung(li, server, speicher, konto, code):
    server.immer, server.reissen = (code, '{"elements": [', {}), True
    assert await lauf(li, speicher, konto) == "verbindung"
    server.immer, server.reissen = None, False
    assert await lauf(li, speicher, konto) == "" and set(texte_im_speicher(speicher)) == DIREKTE_TEXTE


def test_ac7_jeder_grund_hat_einen_eigenen_text():
    gruende = ("schluessel", "pause", "verbindung", "antwort", "intern")
    assert set(gruende) <= set(regeln.ZUSTAND_GRUENDE)
    for sprache in regeln.SPRACHEN:
        saetze = [texte.text(sprache, "stoerung." + g) for g in gruende]
        assert len(set(saetze)) == len(gruende)
        # Diese beiden gelten jetzt für jede Quelle, nicht nur für ein Postfach.
        for g in ("verbindung", "antwort"):
            assert not any(wort in texte.text(sprache, "stoerung." + g).lower() for wort in ("postfach", "mailbox"))


async def test_angehaltenes_konto_wird_nicht_abgerufen(li, server, speicher, konto):
    speicher.konto_zustand_setzen(konto, "angehalten")
    assert await lauf(li, speicher, konto) == "" and server.aufrufe == [] and speicher.konto(konto)["zustand"] == "angehalten"


# ---- Abbruch und unlesbare Zeilen (AC-8) -------------------------------------------------------------------------------

async def test_ac8_abbruch_an_der_quelle_und_nachholen(li, server, speicher, konto):
    server.bei["INBOX", 1] = (500, "", {})
    assert await lauf(li, speicher, konto) == "antwort"
    assert kontakte(speicher) == KONTAKTE  # was gespeichert ist, gilt
    # Aus der halb gelesenen Quelle entsteht nichts Falsches: Die Gruppe wäre so nur ein Gespräch mit Ida gewesen.
    assert not [t for t in texte_im_speicher(speicher) if "Gruppentext" in t]
    server.bei.clear()
    assert await lauf(li, speicher, konto) == ""
    assert texte_im_speicher(speicher) == sorted(DIREKTE_TEXTE) and kontakte(speicher) == KONTAKTE


async def test_ac8_abbruch_beim_speichern_und_nachholen(li, server, speicher, konto):
    server.bestand["INBOX"] = [[nachricht("f-ida", IDA if n % 2 else ROBIN, [ROBIN] if n % 2 else [IDA], JETZT - timedelta(minutes=n),
                                          f"Nachricht {n:03d}") for n in range(1, 201)]]
    # Die Datenbank selbst lehnt eine Nachricht aus der Mitte ab; so scheitert der Durchgang mitten im Speichern.
    speicher.db.execute("CREATE TRIGGER panne BEFORE INSERT ON nachrichten WHEN NEW.text = 'Nachricht 100'"
                        " BEGIN SELECT RAISE(ABORT, 'Panne mit Nachricht 100'); END")
    assert await lauf(li, speicher, konto) == "intern"
    vorher = texte_im_speicher(speicher)
    assert 0 < len(vorher) < 200 and len(set(vorher)) == len(vorher) and kontakte(speicher) == KONTAKTE
    u, = speicher.unterhaltungen()["unterhaltungen"]
    assert u["anzahl"] == len(vorher)  # nichts Halbes
    speicher.db.execute("DROP TRIGGER panne")
    assert await lauf(li, speicher, konto) == ""
    assert texte_im_speicher(speicher) == [f"Nachricht {n:03d}" for n in range(1, 201)]
    assert speicher.unterhaltungen()["unterhaltungen"][0]["anzahl"] == 200


@pytest.mark.parametrize("zeile", [
    None, "kein Eintrag", {}, {**IDA_1, "CONVERSATION ID": "f-halb", "CONTENT": "halbes Zeichen \ud800"}, nachricht("f-kaputt", IDA, [ROBIN], "irgendwann", "ohne lesbares Datum"),
    nachricht("f" * 1500, IDA, [ROBIN], "2026-06-07 10:00:00 UTC", "überlange Kennung"),
    nachricht("f-kaputt", ("Zu Lang", "x" * 400), [ROBIN], "2026-06-07 10:00:00 UTC", "überlanges Profil"),
    {**IDA_1, "CONVERSATION ID": "f-kaputt", "CONTENT": {"kein": "Text"}}, {**IDA_1, "CONVERSATION ID": None, "FROM": 7, "DATE": 12}])
async def test_ac8_eine_unlesbare_nachricht_haelt_den_abruf_nicht_auf(li, server, speicher, konto, zeile):
    server.bestand["INBOX"][0].insert(1, zeile)
    assert await lauf(li, speicher, konto) == ""
    assert set(texte_im_speicher(speicher)) >= DIREKTE_TEXTE and len(speicher.gruppen()) == 1
    stand = speicher.stand()
    assert await lauf(li, speicher, konto) == "" and speicher.stand() == stand  # auch sie ergibt nichts Doppeltes


@pytest.mark.parametrize("zeile", [None, "kein Eintrag", {}, kontakt("Zu", "Lang", PROFILE + "x" * 400), kontakt("Halbes", "Zeichen \ud800", PROFILE + "halb"), {**kontakt("Falsch", "Art", 7), "First Name": ["x"]}])
async def test_ac8_ein_unlesbarer_kontakt_haelt_den_abruf_nicht_auf(li, server, speicher, konto, zeile):
    server.bestand["CONNECTIONS"][0].insert(0, zeile)
    assert await lauf(li, speicher, konto) == ""
    assert kontakte(speicher) >= KONTAKTE and set(texte_im_speicher(speicher)) == DIREKTE_TEXTE


# ---- „Nicht für Claude“ (AC-9) -----------------------------------------------------------------------------------------

async def test_ac9_ausgenommenes_konto_liefert_claude_nichts(li, server, speicher):
    nummer = speicher.konto_anlegen({"kanal": "linkedin", "kurzname": "linkedin", "bezeichnung": "LinkedIn", "nicht_fuer_claude": True})["id"]
    assert li.konto_einrichten(speicher) == nummer and speicher.konto(nummer)["nicht_fuer_claude"] is True
    assert await lauf(li, speicher, nummer) == ""
    speicher.gruppe_waehlen(speicher.gruppen()[0]["id"], True)
    assert await lauf(li, speicher, nummer) == ""
    offen = speicher.unterhaltungen()["unterhaltungen"]
    assert len(offen) == 3 and len(speicher.personen()) == 2 and speicher.suche("Dachstuhl")["treffer"]  # mir zeigt er alles
    assert speicher.unterhaltungen(fuer_claude=True)["unterhaltungen"] == [] and speicher.suche("Dachstuhl", fuer_claude=True)["treffer"] == []
    assert speicher.personen(fuer_claude=True) == [] and speicher.gruppen(fuer_claude=True) == [] and speicher.konten(fuer_claude=True) == []
    for u in offen:
        with pytest.raises(Fehler, match="^unbekannt$"):
            speicher.nachrichten(u["id"], fuer_claude=True)
    for p in speicher.personen():
        with pytest.raises(Fehler, match="^unbekannt$"):
            speicher.person(p["id"], fuer_claude=True)


# ---- Schema, Konto und Dienst ------------------------------------------------------------------------------------------

def unterhaltungszeilen(s) -> list[tuple]:
    """Die Unterhaltungen als Zeilen der Tabelle; `Speicher.unterhaltungen` liest Tabellen, die eine alte Stufe noch nicht hat."""
    return [tuple(z) for z in s.db.execute("SELECT id, konto_id, titel, anzahl, letzte_zeit FROM unterhaltungen ORDER BY id")]


async def test_stufe_4_kommt_zu_einer_vorhandenen_datei_der_stufe_3(li, server, tmp_path, monkeypatch):
    assert len(speicher_modul.SCHEMA) >= 4, "Stufe 4 (linkedin_kontakte) fehlt"
    pfad = str(tmp_path / "inbox.sqlite")
    with monkeypatch.context() as m:
        m.setattr(speicher_modul, "SCHEMA", speicher_modul.SCHEMA[:3])
        alt = Speicher(pfad)
        post = alt.konto_anlegen({"kanal": "mail", "kurzname": "mail-privat", "bezeichnung": "Mail privat"})["id"]
        alt.rohnachricht_aufnehmen(post, {"kennung": "<a>", "zeit": "2026-06-01T08:00:00Z", "text": "Alte Mail",
                                          "von": {"art": "mail", "wert": "ida@sommer-familie.example", "name": "Ida Sommer"}})
        assert alt.db.execute("PRAGMA user_version").fetchone()[0] == 3
        assert not alt.db.execute("SELECT 1 FROM sqlite_master WHERE name = 'linkedin_kontakte'").fetchone()
        davor = (alt.stand(), alt.konten(), alt.personen(), unterhaltungszeilen(alt))
        alt.schliessen()
    neu = Speicher(pfad)
    assert neu.db.execute("PRAGMA user_version").fetchone()[0] == len(speicher_modul.SCHEMA)
    assert (neu.stand(), neu.konten(), neu.personen(), unterhaltungszeilen(neu)) == davor and kontakte(neu) == set()
    assert await lauf(li, neu, li.konto_einrichten(neu)) == ""
    assert kontakte(neu) == KONTAKTE and "Alte Mail" in texte_im_speicher(neu)
    neu.schliessen()
    wieder = Speicher(pfad)
    assert kontakte(wieder) == KONTAKTE
    wieder.schliessen()


def test_konto_einrichten_ist_wiederholbar(li, speicher):
    nummer = li.konto_einrichten(speicher)
    stand = speicher.stand()
    assert li.konto_einrichten(speicher) == nummer and speicher.stand() == stand
    assert [(k["kanal"], k["kurzname"], k["zustand"]) for k in speicher.konten()] == [("linkedin", "linkedin", "neu")]


def test_kurzname_linkedin_gehoert_schon_einem_postfach(li):
    speicher = Speicher(":memory:")
    speicher.konto_anlegen({"kanal": "mail", "kurzname": "linkedin", "bezeichnung": "Mail"})
    with pytest.raises(Fehler, match="^kurzname_vergeben$"):
        li.konto_einrichten(speicher)
    assert len(speicher.konten()) == 1
    with pytest.raises(Fehler, match="^kurzname_vergeben$"):  # der Dienst startet so nicht
        app_bauen(Einstellungen(linkedin_token=TOKEN), speicher)


async def test_der_dienst_ruft_linkedin_im_takt_ab(li, server, aiohttp_client, tmp_path, caplog):
    caplog.set_level(logging.DEBUG)
    jetzt = datetime.now(timezone.utc)
    server.bestand["INBOX"] = [[nachricht("f-ida", ROBIN, [IDA], jetzt - timedelta(hours=2), "Freitag passt gut."),
                                nachricht("f-ida", IDA, [ROBIN], jetzt - timedelta(hours=3), "Passt dir Freitag?")]]
    einstellungen = Einstellungen(daten=str(tmp_path / "inbox.sqlite"), schluessel=SCHLUESSEL, linkedin_token=TOKEN, linkedin_takt=1)
    kopf, antworten = {"Authorization": "Bearer " + SCHLUESSEL}, []

    async def lesen(pfad):
        antworten.append(await (await client.get(pfad, headers=kopf)).text())
        return json.loads(antworten[-1])

    client = await aiohttp_client(app_bauen(einstellungen))
    speicher = client.app[SPEICHER]
    await warten_bis(lambda: speicher.konten()[0]["zustand"] == "laeuft")
    konto, = (await lesen("/api/konten"))["konten"]
    assert (konto["kanal"], konto["kurzname"], konto["zustand"], konto["zustand_grund"]) == ("linkedin", "linkedin", "laeuft", "")
    u, = (await lesen("/api/unterhaltungen?kanal=linkedin"))["unterhaltungen"]
    assert (u["anzahl"], u["letzte"]["richtung"]) == (2, "ausgehend")
    # Der nächste Durchgang bringt Neues von selbst; danach lehnt die Quelle den Schlüssel ab.
    server.bestand["INBOX"].insert(0, [nachricht("f-ida", IDA, [ROBIN], jetzt - timedelta(hours=1), "Dann bis Freitag!")])
    await warten_bis(lambda: len(texte_im_speicher(speicher)) == 3)
    server.immer = (401, f"Bearer {TOKEN}", {})
    await warten_bis(lambda: speicher.konten()[0]["zustand"] == "gestoert")
    assert (await lesen("/api/konten"))["konten"][0]["zustand_grund"] == "schluessel"
    for pfad in ("/api/personen", "/api/gruppen", f"/api/unterhaltungen/{u['id']}/nachrichten", "/api/suche?q=Freitag"):
        await lesen(pfad)
    await client.close()
    # Zweiter Start auf derselben Datei: kein zweites Konto, nichts doppelt.
    server.immer = None
    client = await aiohttp_client(app_bauen(einstellungen))
    speicher = client.app[SPEICHER]
    await warten_bis(lambda: speicher.konten()[0]["zustand"] == "laeuft")
    assert len(speicher.konten()) == 1 and len(texte_im_speicher(speicher)) == 3
    await client.close()
    assert TOKEN not in "".join(antworten) and TOKEN not in protokoll(caplog)
