"""Annahme für iMessage (Paket 10a, docs/specs/feature/imessage-annahme.md). Alle Daten sind erfunden.

Der iMac schickt Zeilen fast roh, mit den Namen der Spalten seiner Datenbank (Abschnitt „Stapel-Format“ der Spec):
rowid, guid, chat_identifier, style (43 = Gruppe), display_name, participants, handle, is_from_me, date (Apple-Epoche
2001 in Nanosekunden), service, text, attributedBody (base64), is_reaction, is_edited, has_attachments,
attachments [{name, mime_type, total_bytes}].
"""
import asyncio
import base64
import json
import logging
import socket
from datetime import datetime, timedelta, timezone

import aiohttp
import pytest

import beispiel
from inbox import annahme_imessage, dienst as dienst_modul
from inbox import einstellungen as einstellungen_modul
from inbox.einstellungen import Einstellungen
from inbox.imessage_text import text_aus_attributed_body
from inbox.regeln import Fehler
from inbox.speicher import Speicher

LESEN = "nur-fuer-tests-erfunden-lesen-0123456789abcdef"
ANNAHME = "nur-fuer-tests-erfunden-annahme-0123456789abcd"
MIT = {"Authorization": "Bearer " + ANNAHME}
MARKE = "/annahme/imessage/marke"
STAPEL = "/annahme/imessage/stapel"
APPLE = datetime(2001, 1, 1, tzinfo=timezone.utc)
GEHEIM = "Geheimtext-Kirschbluete-4711"  # darf nie im Protokoll stehen


def apple(iso: str) -> int:
    return int((datetime.fromisoformat(iso) - APPLE).total_seconds()) * 1_000_000_000


def zeile(rowid: int, text: str = "Hallo, erfunden", **mehr) -> dict:
    z = {"rowid": rowid, "guid": f"GUID-ERFUNDEN-{rowid}", "chat_identifier": beispiel.IDA_TELEFON, "style": 45,
         "display_name": "", "participants": [beispiel.IDA_TELEFON], "handle": beispiel.IDA_TELEFON, "is_from_me": 0,
         "date": apple("2026-12-01T10:00:00+00:00"), "service": "iMessage", "text": text, "attributedBody": None,
         "is_reaction": False, "is_edited": False, "has_attachments": False, "attachments": []}
    z.update(mehr)
    return z


def einstellungen(**mehr) -> Einstellungen:
    return Einstellungen(daten=":memory:", schluessel=LESEN, annahme_schluessel=ANNAHME, **mehr)


def gespeichert(speicher: Speicher, konto_id: int) -> list[dict]:
    return [dict(z) for z in speicher.db.execute(
        "SELECT id, quelle_kennung, text, zeit, richtung FROM nachrichten WHERE konto_id = ? ORDER BY quelle_kennung", (konto_id,))]


def attributed(text: str, form: str = "kurz") -> str:
    """Selbst gebautes typedstream-Feld wie in chat.db, als base64: Vorspann, NSString, „+“, Länge, Text."""
    roh = text.encode("utf-8")
    laenge = {"kurz": lambda: bytes([len(roh)]), "81": lambda: b"\x81" + len(roh).to_bytes(2, "little"),
              "82": lambda: b"\x82" + len(roh).to_bytes(4, "little")}[form]()
    daten = (b"\x04\x0bstreamtyped\x81\xe8\x03\x84\x01@\x84\x84\x84\x12NSAttributedString\x00\x84\x84\x08NSObject\x00\x85"
             b"\x92\x84\x84\x84\x08NSString\x01\x94\x84\x01+" + laenge + roh + b"\x86\x84\x02iI\x01")
    return base64.b64encode(daten).decode()


def frei() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture
def konto(speicher):
    return annahme_imessage.konto_einrichten(speicher)


@pytest.fixture
async def annahme(aiohttp_client, speicher, konto):
    return await aiohttp_client(annahme_imessage.app_bauen(einstellungen(), speicher, konto))


@pytest.fixture
async def auffang(aiohttp_client, speicher):
    """Status und Inhalt der Auffangroute des Hauptdienstes (ohne Schlüssel, unbekannter Pfad)."""
    haupt = await aiohttp_client(dienst_modul.app_bauen(Einstellungen(daten=":memory:", schluessel=LESEN), Speicher(":memory:")))
    antwort = await haupt.get("/gibt-es-nicht")
    return antwort.status, await antwort.read()


async def schicken(annahme, zeilen, status=200, koepfe=MIT):
    antwort = await annahme.post(STAPEL, json={"nachrichten": zeilen}, headers=koepfe)
    assert antwort.status == status, await antwort.text()
    return await antwort.json()


# ---- AC-1, AC-2, AC-21: Einstellungen und Start -------------------------------------------------------------------

def test_einstellungen_der_annahme_mit_vorgaben():
    vorgabe = einstellungen_modul.laden({})
    assert (vorgabe.annahme_host, vorgabe.annahme_port, vorgabe.annahme_schluessel) == ("", 8748, "")
    assert (vorgabe.imessage_rueckblick_monate, vorgabe.annahme_anfragen_je_minute) == (12, 60)
    e = einstellungen_modul.laden({"INBOX_SCHLUESSEL": LESEN, "INBOX_ANNAHME_HOST": "127.0.0.1", "INBOX_ANNAHME_PORT": "9002",
                                   "INBOX_ANNAHME_SCHLUESSEL": ANNAHME, "INBOX_IMESSAGE_RUECKBLICK_MONATE": "3",
                                   "INBOX_ANNAHME_ANFRAGEN_JE_MINUTE": "5"})
    assert (e.annahme_host, e.annahme_port, e.annahme_schluessel, e.imessage_rueckblick_monate, e.annahme_anfragen_je_minute) == \
        ("127.0.0.1", 9002, ANNAHME, 3, 5)
    assert ANNAHME not in repr(e)  # der Schlüssel taucht in keiner Ausgabe auf


def test_vorlage_nennt_die_neuen_einstellungen():
    vorlage = (dienst_modul.__file__.rsplit("/inbox/", 1)[0] + "/betrieb/einstellungen.beispiel")
    zeilen = dict(z.split("=", 1) for z in open(vorlage, encoding="utf-8").read().splitlines() if z and not z.startswith("#"))
    neu = {"INBOX_ANNAHME_HOST", "INBOX_ANNAHME_PORT", "INBOX_ANNAHME_SCHLUESSEL", "INBOX_IMESSAGE_RUECKBLICK_MONATE",
           "INBOX_ANNAHME_ANFRAGEN_JE_MINUTE"}
    assert neu <= set(zeilen) and zeilen["INBOX_ANNAHME_SCHLUESSEL"] == "" and zeilen["INBOX_ANNAHME_HOST"] == ""
    geladen = einstellungen_modul.laden(zeilen)
    assert (geladen.annahme_host, geladen.imessage_rueckblick_monate, geladen.annahme_anfragen_je_minute) == ("", 12, 60)


def test_gleiche_schluessel_verweigern_den_start():
    with pytest.raises(Fehler, match="^annahme_schluessel$") as f:
        einstellungen_modul.laden({"INBOX_SCHLUESSEL": LESEN, "INBOX_ANNAHME_SCHLUESSEL": LESEN})
    assert LESEN not in repr(f.value) and LESEN not in str(f.value.angaben)
    with pytest.raises(Fehler, match="^annahme_schluessel$") as f:
        dienst_modul.app_bauen(Einstellungen(daten=":memory:", schluessel=LESEN, annahme_host="127.0.0.1", annahme_schluessel=LESEN))
    assert LESEN not in repr(f.value) and LESEN not in str(f.value.angaben)


async def _erreichbar(port: int) -> bool:
    try:
        async with aiohttp.ClientSession() as s, s.get(f"http://127.0.0.1:{port}{MARKE}", headers=MIT) as antwort:
            return antwort.status == 200
    except aiohttp.ClientConnectionError:
        return False


@pytest.mark.parametrize("mehr", [{}, {"annahme_host": "127.0.0.1"}, {"annahme_schluessel": ANNAHME}])
async def test_ohne_einstellung_kein_zweiter_weg(aiohttp_client, speicher, mehr):
    port = frei()
    haupt = await aiohttp_client(dienst_modul.app_bauen(
        Einstellungen(daten=":memory:", schluessel=LESEN, annahme_port=port, **mehr), speicher))
    await asyncio.sleep(0.2)
    assert not await _erreichbar(port)
    assert not [k for k in speicher.konten() if k["kanal"] == "imessage"]
    assert (await haupt.get("/api/konten", headers={"Authorization": "Bearer " + LESEN})).status == 200


async def test_mit_einstellung_laeuft_der_zweite_weg_neben_dem_hauptdienst(aiohttp_client, speicher):
    port = frei()
    haupt = await aiohttp_client(dienst_modul.app_bauen(einstellungen(annahme_host="127.0.0.1", annahme_port=port), speicher))
    for _ in range(50):
        if await _erreichbar(port):
            break
        await asyncio.sleep(0.05)
    assert await _erreichbar(port)
    konten = [k for k in speicher.konten() if k["kanal"] == "imessage"]
    assert len(konten) == 1
    # Die Lese-Schnittstelle ist auf dem Annahmeweg nicht eingehängt.
    async with aiohttp.ClientSession() as s, s.get(f"http://127.0.0.1:{port}/api/konten",
                                                   headers={"Authorization": "Bearer " + LESEN}) as antwort:
        assert antwort.status != 200
    assert (await haupt.get("/api/konten", headers={"Authorization": "Bearer " + LESEN})).status == 200


def test_konto_einrichten_ist_wiederholbar(speicher):
    eins = annahme_imessage.konto_einrichten(speicher)
    assert annahme_imessage.konto_einrichten(speicher) == eins
    assert speicher.konto(eins)["kanal"] == "imessage"


# ---- AC-3, AC-4: Zugang -------------------------------------------------------------------------------------------

async def test_schluessel_gelten_nur_auf_ihrem_weg(aiohttp_client, speicher, konto, annahme, auffang):
    haupt = await aiohttp_client(dienst_modul.app_bauen(einstellungen(), speicher))
    antwort = await haupt.get("/api/konten", headers=MIT)  # Annahme-Schlüssel an der Lese-Schnittstelle
    assert antwort.status == 401
    for pfad, methode in ((MARKE, "get"), (STAPEL, "post"), (annahme_imessage.GRUPPEN, "post")):
        antwort = await getattr(annahme, methode)(pfad, headers={"Authorization": "Bearer " + LESEN}, json={"nachrichten": []})
        assert (antwort.status, await antwort.read()) == auffang, pfad


async def test_alles_uebrige_bekommt_die_auffang_antwort(annahme, speicher, konto, auffang):
    falsch = ({}, {"Authorization": "Bearer falsch"}, {"Authorization": ANNAHME}, {"Authorization": "Bearer " + ANNAHME + "x"},
              {"Authorization": "bearer " + ANNAHME}, {"Authorization": "Bearer "})
    for koepfe in falsch:
        for methode, pfad in (("get", MARKE), ("post", STAPEL), ("post", annahme_imessage.GRUPPEN)):
            antwort = await getattr(annahme, methode)(pfad, headers=koepfe, json={"nachrichten": [zeile(1)]})
            assert (antwort.status, await antwort.read()) == auffang, (pfad, koepfe)
    for methode, pfad in (("get", "/"), ("get", "/api/konten"), ("get", "/annahme/imessage"), ("get", STAPEL),
                          ("post", MARKE), ("put", STAPEL), ("delete", STAPEL), ("get", "/annahme/imessage/marke/x"),
                          ("get", annahme_imessage.GRUPPEN)):
        antwort = await getattr(annahme, methode)(pfad, headers=MIT, json={"nachrichten": [zeile(1)]})
        assert (antwort.status, await antwort.read()) == auffang, (methode, pfad)
    assert gespeichert(speicher, konto) == [] and speicher.konto_marke(konto) == {}


@pytest.mark.parametrize("adresse, erlaubt", [
    ("100.64.0.1", True), ("100.100.12.34", True), ("100.127.255.254", True), ("127.0.0.1", True), ("::1", True),
    ("100.63.255.255", False), ("100.128.0.1", False), ("10.0.0.5", False), ("192.168.1.20", False), ("203.0.113.5", False),
    ("::ffff:203.0.113.5", False), ("2001:db8::1", False), ("", False), (None, False), ("kein-adresse", False)])
def test_absender_nur_aus_privatem_netz_und_loopback(adresse, erlaubt):
    assert annahme_imessage.absender_erlaubt(adresse) is erlaubt


async def test_fremde_absenderadresse_bekommt_die_auffang_antwort(aiohttp_client, speicher, konto, auffang):
    app = annahme_imessage.app_bauen(einstellungen(), speicher, konto)

    @aiohttp.web.middleware
    async def von_aussen(anfrage, handler):
        return await handler(anfrage.clone(remote="203.0.113.5"))

    app.middlewares.insert(0, von_aussen)
    fremd = await aiohttp_client(app)
    for methode, pfad in (("get", MARKE), ("post", STAPEL)):
        antwort = await getattr(fremd, methode)(pfad, headers={**MIT, "X-Forwarded-For": "100.64.0.1"},
                                                json={"nachrichten": [zeile(1)]})
        assert (antwort.status, await antwort.read()) == auffang
    assert gespeichert(speicher, konto) == []


# ---- AC-5: Marke abfragen -----------------------------------------------------------------------------------------

def _grenze(daten) -> timedelta:
    return datetime.now(timezone.utc) - datetime.fromisoformat(daten["rueckblick_ab"])


async def test_marke_leer_mit_rueckblick(annahme, aiohttp_client, speicher, konto):
    antwort = await annahme.get(MARKE, headers=MIT)
    assert antwort.status == 200
    daten = await antwort.json()
    assert daten["marke"] == {}
    assert abs(_grenze(daten) - timedelta(days=365)) <= timedelta(days=2)
    drei = await aiohttp_client(annahme_imessage.app_bauen(einstellungen(imessage_rueckblick_monate=3), speicher, konto))
    daten = await (await drei.get(MARKE, headers=MIT)).json()
    assert timedelta(days=88) <= _grenze(daten) <= timedelta(days=93)


# ---- AC-6, AC-7, AC-8: Stapel, Doppelte, Marke nur vorwärts -----------------------------------------------------------

async def test_stapel_doppelt_und_marke_nur_vorwaerts(annahme, speicher, konto):
    gruppe = speicher.gruppe_melden(konto, {"kennung": "chat-gruppe-erfunden", "titel": "Wandergruppe (erfunden)"})
    speicher.gruppe_waehlen(gruppe["id"], True)
    zeilen = [zeile(10, "Kommst du morgen?", date=apple("2026-12-01T09:15:30+00:00")),
              zeile(11, "Ja, gegen zehn.", is_from_me=1, date=apple("2026-12-01T09:20:00+00:00")),
              zeile(12, "Treffpunkt am Parkplatz", chat_identifier="chat-gruppe-erfunden", style=43,
                    display_name="Wandergruppe (erfunden)", participants=[beispiel.IDA_TELEFON, beispiel.MEHMET_TELEFON],
                    handle=beispiel.MEHMET_TELEFON)]
    daten = await schicken(annahme, zeilen)
    assert (daten["aufgenommen"], daten["doppelt"], daten["uebersprungen"]) == (3, 0, 0)
    assert daten["marke"] == {"rowid": 12, "guid": "GUID-ERFUNDEN-12"} == speicher.konto_marke(konto)
    nachrichten = {n["quelle_kennung"]: n for n in gespeichert(speicher, konto)}
    assert set(nachrichten) == {"GUID-ERFUNDEN-10", "GUID-ERFUNDEN-11", "GUID-ERFUNDEN-12"}
    assert nachrichten["GUID-ERFUNDEN-10"]["zeit"] == "2026-12-01T09:15:30Z"
    assert nachrichten["GUID-ERFUNDEN-10"]["richtung"] == "eingehend" and nachrichten["GUID-ERFUNDEN-11"]["richtung"] == "ausgehend"
    assert nachrichten["GUID-ERFUNDEN-12"]["text"] == "Treffpunkt am Parkplatz"
    unterhaltungen = {u["quelle_kennung"]: u["art"] for u in speicher.db.execute(
        "SELECT quelle_kennung, art FROM unterhaltungen WHERE konto_id = ?", (konto,))}
    assert unterhaltungen == {beispiel.IDA_TELEFON: "direkt", "chat-gruppe-erfunden": "gruppe"}
    # AC-7: derselbe Stapel noch einmal
    daten = await schicken(annahme, zeilen)
    assert (daten["aufgenommen"], daten["doppelt"], daten["uebersprungen"]) == (0, 3, 0)
    assert len(gespeichert(speicher, konto)) == 3 and speicher.konto_marke(konto) == {"rowid": 12, "guid": "GUID-ERFUNDEN-12"}
    # AC-8: eine ältere Zeile lässt die Marke stehen, eine neuere rückt sie vor
    daten = await schicken(annahme, [zeile(5, "Nachzügler")])
    assert daten["aufgenommen"] == 1 and daten["marke"] == {"rowid": 12, "guid": "GUID-ERFUNDEN-12"} == speicher.konto_marke(konto)
    daten = await schicken(annahme, [zeile(13)])
    assert daten["marke"] == {"rowid": 13, "guid": "GUID-ERFUNDEN-13"} == speicher.konto_marke(konto)
    assert (await (await annahme.get(MARKE, headers=MIT)).json())["marke"] == {"rowid": 13, "guid": "GUID-ERFUNDEN-13"}


async def test_neue_gruppe_wird_gemeldet_und_nicht_eingelesen(annahme, speicher, konto):
    await schicken(annahme, [zeile(20, "In der Gruppe", chat_identifier="chat-neue-gruppe", style=43, display_name="Neue Gruppe")])
    gruppen = [g for g in speicher.gruppen() if g["konto"] == konto]
    assert [(g["titel"], g["ausgewaehlt"]) for g in gruppen] == [("Neue Gruppe", None)]
    assert gespeichert(speicher, konto) == []
    assert speicher.konto_marke(konto)["rowid"] == 20


# ---- AC-9: alles oder nichts --------------------------------------------------------------------------------------

async def test_fehler_in_der_speicherung_laesst_nichts_zurueck(annahme, speicher, konto, monkeypatch):
    await schicken(annahme, [zeile(1)])
    echt, aufrufe = Speicher._aufnehmen, []

    def kaputt(self, konto_zeile, roh):
        aufrufe.append(1)
        if len(aufrufe) == 2:
            raise RuntimeError("erfundener Fehler")
        return echt(self, konto_zeile, roh)

    monkeypatch.setattr(Speicher, "_aufnehmen", kaputt)
    antwort = await annahme.post(STAPEL, json={"nachrichten": [zeile(2, GEHEIM), zeile(3, GEHEIM), zeile(4)]}, headers=MIT)
    assert antwort.status >= 500 and GEHEIM not in await antwort.text()
    assert [n["quelle_kennung"] for n in gespeichert(speicher, konto)] == ["GUID-ERFUNDEN-1"]
    assert speicher.konto_marke(konto) == {"rowid": 1, "guid": "GUID-ERFUNDEN-1"}


# ---- AC-10: Größe -------------------------------------------------------------------------------------------------

async def test_stapelgrenzen(annahme, speicher, konto):
    for zeilen in ([zeile(i) for i in range(1, 202)], [zeile(i, "x" * 30_000) for i in range(1, 11)]):
        antwort = await annahme.post(STAPEL, json={"nachrichten": zeilen}, headers=MIT)
        assert antwort.status in (400, 413)
        assert gespeichert(speicher, konto) == [] and speicher.konto_marke(konto) == {}
    daten = await schicken(annahme, [zeile(i) for i in range(1, 201)])
    assert daten["aufgenommen"] == 200 and len(gespeichert(speicher, konto)) == 200


async def test_falscher_inhalt_wird_abgelehnt(annahme, speicher, konto):
    for koerper in (b"kein json", b"[]", b'{"nachrichten": 5}', b'{"anders": []}'):
        antwort = await annahme.post(STAPEL, data=koerper, headers={**MIT, "Content-Type": "application/json"})
        assert antwort.status == 400, koerper
    assert gespeichert(speicher, konto) == []


# ---- AC-11, AC-12: Text aus attributedBody --------------------------------------------------------------------------

@pytest.mark.parametrize("form, text", [("kurz", "Grüße aus Köln 🌧️"), ("81", "Ä" * 100 + " 🎉"), ("81", "ü" * 3000),
                                        ("82", "Straße " * 12_000)])
def test_decoder_liest_alle_laengenformen(form, text):
    assert text_aus_attributed_body(attributed(text, form)) == text
    assert text_aus_attributed_body(base64.b64decode(attributed(text, form))) == text  # auch rohe Bytes


@pytest.mark.parametrize("wert", [None, "", b"", "!!kein base64!!", base64.b64encode(b"streamtyped ohne Text").decode(),
                                  attributed("abgeschnitten wird das")[:-20], base64.b64encode(b"NSString\x01+").decode(),
                                  base64.b64encode(b"NSString\x01+\x82\xff\xff").decode(), 12345])
def test_decoder_liefert_leer_ohne_fehler(wert):
    assert text_aus_attributed_body(wert) == ""


async def test_text_kommt_aus_dem_verpackten_feld_wenn_text_leer(annahme, speicher, konto):
    await schicken(annahme, [zeile(1, "", attributedBody=attributed("Schöne Grüße 👋")),
                             zeile(2, None, attributedBody=attributed("Ä" * 200, "81")),
                             zeile(3, "Klartext gilt", attributedBody=attributed("verpackt")),
                             zeile(4, "", attributedBody="!!kaputt!!")])
    texte = {n["quelle_kennung"]: n["text"] for n in gespeichert(speicher, konto)}
    assert texte == {"GUID-ERFUNDEN-1": "Schöne Grüße 👋", "GUID-ERFUNDEN-2": "Ä" * 200, "GUID-ERFUNDEN-3": "Klartext gilt",
                     "GUID-ERFUNDEN-4": ""}


# ---- #704: TAN-SMS von einem Absender ohne Nummer kommt nicht in die App ---------------------------------------------

@pytest.mark.ablehnen
async def test_tan_sms_ohne_nummer_wird_uebersprungen(annahme, speicher, konto):
    tan = zeile(40, "Ihre SignDienst TAN: 123456", chat_identifier="SignDienst", participants=["SignDienst"], handle="SignDienst",
                service="SMS")
    daten = await schicken(annahme, [zeile(39, "Bis gleich"), tan])
    assert (daten["aufgenommen"], daten["doppelt"], daten["uebersprungen"]) == (1, 0, 1)
    assert [n["quelle_kennung"] for n in gespeichert(speicher, konto)] == ["GUID-ERFUNDEN-39"]
    assert daten["marke"] == {"rowid": 40, "guid": "GUID-ERFUNDEN-40"}


# ---- AC-13, AC-14, AC-15: Reaktionen, Anhänge, ungültige Zeilen -------------------------------------------------------

async def test_reaktionen_werden_uebersprungen_und_die_marke_rueckt_vor(annahme, speicher, konto):
    daten = await schicken(annahme, [zeile(30, "Normal"), zeile(31, "Gefällt mir", is_reaction=True),
                                     zeile(32, "Hat gelacht", is_reaction=True)])
    assert (daten["aufgenommen"], daten["doppelt"], daten["uebersprungen"]) == (1, 0, 2)
    assert [n["quelle_kennung"] for n in gespeichert(speicher, konto)] == ["GUID-ERFUNDEN-30"]
    assert daten["marke"] == {"rowid": 32, "guid": "GUID-ERFUNDEN-32"} == speicher.konto_marke(konto)


async def test_nachricht_nur_mit_anhang_wird_aufgenommen(annahme, speicher, konto):
    anhaenge = [{"name": "foto-erfunden.heic", "mime_type": "image/heic", "total_bytes": 123456},
                {"name": "plan-erfunden.pdf", "mime_type": "application/pdf", "total_bytes": 4096, "inhalt": "AAAA"}]
    daten = await schicken(annahme, [zeile(40, "", has_attachments=True, attachments=anhaenge)])
    assert daten["aufgenommen"] == 1
    nachricht, = gespeichert(speicher, konto)
    assert nachricht["text"] == ""
    gespeicherte = [tuple(z) for z in speicher.db.execute(
        "SELECT name, art, groesse FROM anhaenge WHERE nachricht_id = ? ORDER BY name", (nachricht["id"],))]
    assert gespeicherte == [("foto-erfunden.heic", "image/heic", 123456), ("plan-erfunden.pdf", "application/pdf", 4096)]
    assert "AAAA" not in json.dumps([dict(z) for z in speicher.db.execute("SELECT * FROM anhaenge")])


@pytest.mark.parametrize("kaputt", [{"guid": None}, {"guid": ""}, {"chat_identifier": None}, {"rowid": "zwölf"},
                                    {"rowid": True}, {"is_from_me": "ja"}, {"date": apple("1980-05-01T12:00:00+00:00")},
                                    {"date": "gestern"}, {"text": 42},
                                    {"date": int((datetime.now(timezone.utc) + timedelta(days=2) - APPLE).total_seconds()) * 10**9}])
async def test_ungueltige_zeilen_blockieren_den_stapel_nicht(annahme, speicher, konto, kaputt):
    daten = await schicken(annahme, [zeile(50, "ohne guid", guid=None), zeile(**{"rowid": 51, **kaputt}), zeile(52, "gültig")])
    assert (daten["aufgenommen"], daten["uebersprungen"]) == (1, 2)
    assert [n["quelle_kennung"] for n in gespeichert(speicher, konto)] == ["GUID-ERFUNDEN-52"]


async def test_keine_zeile_als_eintrag(annahme, speicher, konto):
    daten = await schicken(annahme, ["kein eintrag", 7, None, zeile(60)])
    assert (daten["aufgenommen"], daten["uebersprungen"]) == (1, 3)


# ---- AC-16: bearbeitete Nachricht ---------------------------------------------------------------------------------

async def test_bearbeitete_nachricht_behaelt_die_erste_fassung(annahme, speicher, konto):
    await schicken(annahme, [zeile(70, "Erste Fassung")])
    daten = await schicken(annahme, [zeile(70, "Zweite Fassung", is_edited=True)])
    assert (daten["aufgenommen"], daten["doppelt"]) == (0, 1)
    assert [n["text"] for n in gespeichert(speicher, konto)] == ["Erste Fassung"]


# ---- AC-17: Lebenszeichen -----------------------------------------------------------------------------------------

async def test_leerer_stapel_setzt_das_konto_auf_laeuft(annahme, speicher, konto):
    speicher.konto_zustand_setzen(konto, "gestoert", "verbindung")
    speicher.db.execute("UPDATE konten SET letzter_abruf = ? WHERE id = ?", ("2026-01-01T00:00:00Z", konto))
    await schicken(annahme, [], koepfe={"Authorization": "Bearer falsch"}, status=401)
    assert speicher.konto(konto)["zustand"] == "gestoert"
    daten = await schicken(annahme, [])
    assert (daten["aufgenommen"], daten["doppelt"], daten["uebersprungen"]) == (0, 0, 0)
    k = speicher.konto(konto)
    assert k["zustand"] == "laeuft"
    assert datetime.now(timezone.utc) - datetime.fromisoformat(k["letzter_abruf"]) < timedelta(minutes=1)


# ---- AC-18: Mengenbegrenzung --------------------------------------------------------------------------------------

async def test_mengenbegrenzung_je_minute(aiohttp_client, speicher, konto):
    jetzt = [1000.0]
    app = annahme_imessage.app_bauen(einstellungen(annahme_anfragen_je_minute=3), speicher, konto, uhr=lambda: jetzt[0])
    annahme = await aiohttp_client(app)
    for i in range(3):
        await schicken(annahme, [zeile(i + 1)])
    antwort = await annahme.post(STAPEL, json={"nachrichten": [zeile(99)]}, headers=MIT)
    assert antwort.status == 429
    assert "GUID-ERFUNDEN-99" not in [n["quelle_kennung"] for n in gespeichert(speicher, konto)]
    jetzt[0] += 61
    assert (await schicken(annahme, [zeile(99)]))["aufgenommen"] == 1


async def test_anfragen_ohne_schluessel_zaehlen_nicht_zur_mengengrenze(aiohttp_client, speicher, konto):
    app = annahme_imessage.app_bauen(einstellungen(annahme_anfragen_je_minute=2), speicher, konto, uhr=lambda: 1000.0)
    annahme = await aiohttp_client(app)
    for _ in range(5):
        antwort = await annahme.post(STAPEL, json={"nachrichten": []}, headers={"Authorization": "Bearer falsch"})
        assert antwort.status != 429
    assert (await schicken(annahme, [zeile(1)]))["aufgenommen"] == 1


async def test_rowid_ueber_der_grenze_wird_uebersprungen_und_setzt_keine_marke(annahme, speicher, konto):
    ergebnis = await schicken(annahme, [zeile(2 ** 70), zeile(5)])
    assert ergebnis["aufgenommen"] == 1
    assert speicher.konto_marke(konto)["rowid"] == 5


# ---- AC-19: Binden scheitert zuerst -------------------------------------------------------------------------------

async def test_binden_wird_wiederholt_bis_die_adresse_da_ist(aiohttp_client, speicher, monkeypatch):
    monkeypatch.setattr(annahme_imessage, "BINDEN_WARTEN_ERST", 0.05)
    monkeypatch.setattr(annahme_imessage, "BINDEN_VERSUCHE", 40)
    besetzt = socket.socket()
    besetzt.bind(("127.0.0.1", 0))
    besetzt.listen()
    port = besetzt.getsockname()[1]
    haupt = await aiohttp_client(dienst_modul.app_bauen(einstellungen(annahme_host="127.0.0.1", annahme_port=port), speicher))
    assert (await haupt.get("/api/gesundheit")).status == 200
    await asyncio.sleep(0.2)
    assert (await haupt.get("/api/konten", headers={"Authorization": "Bearer " + LESEN})).status == 200
    besetzt.close()
    for _ in range(60):
        if await _erreichbar(port):
            break
        await asyncio.sleep(0.05)
    assert await _erreichbar(port)


async def test_binden_gibt_nach_den_versuchen_auf_ohne_absturz(aiohttp_client, speicher, monkeypatch, caplog):
    monkeypatch.setattr(annahme_imessage, "BINDEN_WARTEN_ERST", 0.01)
    monkeypatch.setattr(annahme_imessage, "BINDEN_VERSUCHE", 3)
    caplog.set_level(logging.DEBUG)
    with socket.socket() as besetzt:
        besetzt.bind(("127.0.0.1", 0))
        besetzt.listen()
        port = besetzt.getsockname()[1]
        haupt = await aiohttp_client(dienst_modul.app_bauen(einstellungen(annahme_host="127.0.0.1", annahme_port=port), speicher))
        await asyncio.sleep(0.5)
        assert (await haupt.get("/api/gesundheit")).status == 200
    assert "binden" in caplog.text and "127.0.0.1" not in caplog.text


def test_wartezeiten_beim_binden_wachsen_bis_hoechstens_60_sekunden():
    zeiten = annahme_imessage.binden_wartezeiten(1.0, 12)
    assert len(zeiten) == 12 and zeiten == sorted(zeiten) and zeiten[0] == 1.0 and max(zeiten) == 60
    assert annahme_imessage.BINDEN_WARTEN_HOECHSTENS == 60


# ---- AC-20: Protokoll ---------------------------------------------------------------------------------------------

async def test_protokoll_nennt_nur_die_fehlerart(aiohttp_client, speicher, konto, caplog):
    caplog.set_level(logging.DEBUG)
    annahme = await aiohttp_client(annahme_imessage.app_bauen(einstellungen(), speicher, konto))
    await annahme.post(STAPEL, json={"nachrichten": [zeile(1, GEHEIM)]}, headers={"Authorization": "Bearer " + GEHEIM})
    await annahme.post(STAPEL, json={"nachrichten": [zeile(i, GEHEIM) for i in range(201)]}, headers=MIT)
    await annahme.post(STAPEL, json={"nachrichten": [zeile(2, GEHEIM, guid=None)]}, headers=MIT)
    await annahme.post(STAPEL, json={"nachrichten": [zeile(3, GEHEIM, date="kaputt")]}, headers=MIT)
    protokoll = caplog.text
    for art in ("schluessel", "zu_gross", "ungueltig"):
        assert art in protokoll, art
    for verboten in (GEHEIM, ANNAHME, LESEN, beispiel.IDA_TELEFON, "GUID-ERFUNDEN", "127.0.0.1"):
        assert verboten not in protokoll, verboten


# ---- Verweis „Im Original öffnen“ (#212, AC-3) ------------------------------------------------------------------------

@pytest.mark.parametrize("mehr, erwartet", [
    ({"chat_identifier": "+491515550101", "participants": ["+491515550101"], "handle": "+491515550101"}, "imessage://%2B491515550101"),
    ({"chat_identifier": "anna@beispiel.example", "participants": ["anna@beispiel.example"], "handle": "anna@beispiel.example"},
     "imessage://anna%40beispiel.example"),
    ({"style": 43, "participants": ["+491515550101", "+491515550102"]}, ""),
])
def test_zeile_traegt_die_adresse_der_unterhaltung(mehr, erwartet):
    assert annahme_imessage._abbilden(zeile(60, **mehr), "49")["adresse"] == erwartet
