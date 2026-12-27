"""Meldungen bei gehäuften Fehlanmeldungen und neuen Zugängen an der Schnittstelle (docs/specs/fast/meldung-haeufung-zugaenge.md,
Issue #177). Alle Daten sind erfunden; Herkünfte nur aus den Dokumentationsnetzen (192.0.2.0/24, 198.51.100.0/24, 2001:db8::/32).

Schnittstelle, auf die sich diese Tests stützen (Namen wie in tests/test_meldungen.py):

  Speicher: meldung_anlegen(anlass, schluessel, anzahl=1, jetzt=None), meldungen_offen(fuer_claude=False),
            meldung_quittieren(meldung_id, jetzt=None); Tabelle `sicherheitsmeldungen`.
  Dienst:   Gezählt je Herkunft (inbox/bremse.py, `Haeufung`, Schlüssel `kurzwert(herkunft)`) werden abgewiesene
            Kopplungs-Codes und `anmeldung`-Fehler an /api/anmeldung/aufgabe|anlegen|anmelden sowie `invalid_grant` und
            `invalid_request` an /oauth/bestaetigen und /oauth/token; nicht gezählt: Bremse (429) und /oauth/register.
            Ab `HAEUFUNG_FEHLER` Fehlern im Fenster ruft der Dienst `meldung_anlegen("fehlanmeldungen", kurzwert, …)` mit der
            Zeit seiner Uhr (`uhr` von `app_bauen`).
            GET /api/meldungen liefert `meldungen` (früher Teil von /api/heute, #421).
            POST /api/meldungen/{id}/quittieren (Sitzung, passender Origin): 200; unbekannt: 404 `unbekannt`.
"""
import hashlib
import logging

import pytest

from inbox.dienst import ANMELDUNG
from passkey import ADRESSE, Passkey
from test_dienst import MIT
from test_dienst_anmeldung import ABGEWIESEN, ANMELDEN, falscher, geraet_anlegen, mit_adresse, schicken, uhr, von  # noqa: F401
from test_konnektor import aufruf, rpc
from test_oauth import erneuern, verbinden


def kurz(herkunft: str) -> str:
    return hashlib.sha256(herkunft.encode()).hexdigest()[:12]


def _zeilen(speicher):
    return [dict(z) for z in speicher.db.execute("SELECT * FROM sicherheitsmeldungen ORDER BY id")]


def _haeufungen(speicher):
    return [z for z in _zeilen(speicher) if z["anlass"] == "fehlanmeldungen"]


async def heute(client) -> dict:
    antwort = await client.get("/api/meldungen", headers=MIT)
    assert antwort.status == 200, await antwort.text()
    return await antwort.json()


async def falscher_code(client, herkunft: str):
    """Ein abgewiesener Kopplungs-Code von dieser Herkunft."""
    codes = [client.app[ANMELDUNG].code_ausstellen()["code"]]
    antwort = await schicken(client, "/api/anmeldung/aufgabe", {"zweck": "anlegen", "code": falscher(*codes), "name": "x"},
                             koepfe=von(herkunft))
    assert antwort.status == 401 and await antwort.json() == ABGEWIESEN
    return antwort


# ---- Zählen an den echten Pfaden (AC-1 bis AC-4) -----------------------------------------------------------------

async def test_fuenf_falsche_kopplungs_codes_melden_genau_einmal(mit_adresse, monat, uhr):
    # AC-1
    speicher, _ = monat
    herkunft = "192.0.2.21"
    for _ in range(4):
        await falscher_code(mit_adresse, herkunft)
    assert _haeufungen(speicher) == []  # vier lösen nichts aus
    assert (await heute(mit_adresse))["meldungen"] == []
    await falscher_code(mit_adresse, herkunft)
    (zeile,) = _haeufungen(speicher)
    assert (zeile["schluessel"], zeile["anzahl"], zeile["quittiert"]) == (kurz(herkunft), 5, None)
    (m,) = (await heute(mit_adresse))["meldungen"]
    assert m == {"id": zeile["id"], "anlass": "fehlanmeldungen", "anzahl": 5, "bezeichnung": None, "zuletzt": "2026-12-23T09:00:00Z"}


async def test_weitere_fehler_zaehlen_die_offene_meldung_hoch(mit_adresse, monat, uhr):
    # AC-2
    speicher, _ = monat
    herkunft = "192.0.2.22"
    for _ in range(5):
        await falscher_code(mit_adresse, herkunft)
    for _ in range(2):
        uhr.vor(seconds=6)  # die enge Bremse lässt nach sechs Sekunden wieder einen Versuch zu
        await falscher_code(mit_adresse, herkunft)
    (zeile,) = _haeufungen(speicher)
    assert (zeile["anzahl"], zeile["zuletzt"], zeile["angelegt"]) == (7, "2026-12-23T09:00:12Z", "2026-12-23T09:00:00Z")
    assert [m["anzahl"] for m in (await heute(mit_adresse))["meldungen"]] == [7]


async def test_alle_anmeldepfade_zaehlen_zusammen(mit_adresse, monat):
    # AC-1: Kopplungs-Code, Anmeldeschritte, Bestätigen und Tausch der Claude-App zählen für dieselbe Herkunft zusammen
    speicher, _ = monat
    herkunft = "198.51.100.40"
    kopf = von(herkunft)
    await falscher_code(mit_adresse, herkunft)
    for pfad in ("/api/anmeldung/anmelden", "/api/anmeldung/anlegen"):
        antwort = await schicken(mit_adresse, pfad, {}, koepfe=kopf)
        assert antwort.status == 401 and await antwort.json() == ABGEWIESEN, pfad
    bestaetigt = await mit_adresse.post("/oauth/bestaetigen", json={"anfrage": {}, "antwort": {}},
                                        headers={"Origin": "https://boese.example", **kopf})
    assert bestaetigt.status == 400 and await bestaetigt.json() == {"error": "invalid_request"}
    assert _haeufungen(speicher) == []
    getauscht = await mit_adresse.post("/oauth/token", data={"grant_type": "authorization_code", "code": "erfunden",
                                                             "client_id": "erfunden"}, headers=kopf)
    assert getauscht.status == 400 and await getauscht.json() == {"error": "invalid_grant"}
    (zeile,) = _haeufungen(speicher)
    assert (zeile["schluessel"], zeile["anzahl"]) == (kurz(herkunft), 5)


async def test_token_mit_falscher_form_zaehlt(mit_adresse, monat):
    # AC-1: `invalid_request` an /oauth/token zählt ebenfalls
    speicher, _ = monat
    kopf = von("198.51.100.41")
    for _ in range(5):
        antwort = await mit_adresse.post("/oauth/token", json={"grant_type": "authorization_code"}, headers=kopf)
        assert antwort.status == 400 and await antwort.json() == {"error": "invalid_request"}
    assert [z["anzahl"] for z in _haeufungen(speicher)] == [5]


async def test_verschiedene_herkuenfte_zaehlen_getrennt(mit_adresse, monat):
    # AC-3
    speicher, _ = monat
    for herkunft in ("192.0.2.31", "192.0.2.32", "2001:db8:31:1::5"):
        for _ in range(4):
            await falscher_code(mit_adresse, herkunft)
    assert _haeufungen(speicher) == []
    assert (await heute(mit_adresse))["meldungen"] == []


async def test_fehler_ausserhalb_des_fensters_zaehlen_nicht_zusammen(mit_adresse, monat, uhr):
    # AC-4
    speicher, _ = monat
    herkunft = "192.0.2.33"
    for _ in range(4):
        await falscher_code(mit_adresse, herkunft)
    uhr.vor(minutes=10, seconds=1)
    for _ in range(4):
        await falscher_code(mit_adresse, herkunft)
    assert _haeufungen(speicher) == []
    uhr.vor(seconds=6)
    await falscher_code(mit_adresse, herkunft)  # nun fünf im Fenster
    assert [z["anzahl"] for z in _haeufungen(speicher)] == [5]


async def test_bremse_und_programm_anmelden_zaehlen_nicht(mit_adresse, monat):
    # AC-4
    speicher, _ = monat
    gebremst = von("192.0.2.34")
    for _ in range(5):  # erschöpft den Vorrat der engen Bremse
        assert (await schicken(mit_adresse, "/api/anmeldung/aufgabe", ANMELDEN, koepfe=gebremst)).status == 200
    for pfad in ("/api/anmeldung/anmelden", "/api/anmeldung/aufgabe", "/oauth/bestaetigen") * 3:
        antwort = await schicken(mit_adresse, pfad, {}, koepfe=gebremst)
        assert antwort.status == 429, (pfad, await antwort.text())
    register = von("192.0.2.35")
    for _ in range(8):
        antwort = await mit_adresse.post("/oauth/register", json={"client_name": "x"}, headers=register)
        assert antwort.status == 400, await antwort.text()
    assert _haeufungen(speicher) == []
    assert (await heute(mit_adresse))["meldungen"] == []


# ---- Neuer Zugang (AC-5) -----------------------------------------------------------------------------------------

async def test_neuer_zugang_der_claude_app_erscheint_auf_heute(mit_adresse, monat):
    # AC-5
    speicher, _ = monat
    client_id, schluessel, _ = await verbinden(mit_adresse)
    (zugang,) = [z for z in speicher.zugaenge() if z["art"] == "claude_app"]
    (m,) = (await heute(mit_adresse))["meldungen"]
    assert (m["anlass"], m["anzahl"], m["bezeichnung"]) == ("neuer_zugang", 1, zugang["bezeichnung"])
    assert m["zuletzt"] == zugang["angelegt"]
    assert _zeilen(speicher)[0]["schluessel"] == str(zugang["id"])
    erneuert = await erneuern(mit_adresse, client_id, schluessel["refresh_token"])
    assert erneuert.status == 200, await erneuert.text()
    assert len((await heute(mit_adresse))["meldungen"]) == 1  # Erneuern ist kein neuer Zugang


async def test_schluessel_zugang_meldet_nicht(mit_adresse, monat):
    # AC-5
    speicher, _ = monat
    speicher.zugang_anlegen("schluessel", "Claude Code am iMac")
    assert (await heute(mit_adresse))["meldungen"] == []


# ---- Quittieren (AC-6, AC-7) ---------------------------------------------------------------------------------------

async def test_quittieren_mit_sitzung_und_origin(mit_adresse, monat, uhr):
    # AC-6, AC-7
    speicher, _ = monat
    sitzung = await geraet_anlegen(mit_adresse, Passkey())
    nummer = speicher.meldung_anlegen("fehlanmeldungen", kurz("192.0.2.41"), anzahl=5, jetzt="2026-12-23T08:59:00Z")
    pfad = f"/api/meldungen/{nummer}/quittieren"
    for koepfe in ({"Origin": None}, {"Origin": "https://boese.example"}):
        antwort = await schicken(mit_adresse, pfad, {}, sitzung=sitzung, koepfe=koepfe)
        assert antwort.status == 401 and await antwort.json() == ABGEWIESEN, koepfe
    ohne = await schicken(mit_adresse, pfad, {})  # ohne Sitzung
    assert ohne.status == 401 and await ohne.json() == ABGEWIESEN
    assert len((await heute(mit_adresse))["meldungen"]) == 1  # nichts davon hat gewirkt
    antwort = await schicken(mit_adresse, pfad, {}, sitzung=sitzung)
    assert antwort.status == 200, await antwort.text()
    assert (await heute(mit_adresse))["meldungen"] == []
    quittiert = _zeilen(speicher)[0]["quittiert"]
    assert quittiert
    uhr.vor(minutes=5)
    nochmal = await schicken(mit_adresse, pfad, {}, sitzung=sitzung)  # schon quittiert: ohne Wirkung
    assert nochmal.status == 200
    assert _zeilen(speicher)[0]["quittiert"] == quittiert
    unbekannt = await schicken(mit_adresse, f"/api/meldungen/{nummer + 100}/quittieren", {}, sitzung=sitzung)
    assert unbekannt.status == 404 and (await unbekannt.json())["fehler"] == "unbekannt"


async def test_nach_quittieren_meldet_die_naechste_haeufung_neu(mit_adresse, monat, uhr):
    # AC-6
    speicher, _ = monat
    herkunft = "192.0.2.42"
    sitzung = await geraet_anlegen(mit_adresse, Passkey())
    for _ in range(5):
        await falscher_code(mit_adresse, herkunft)
    (alt,) = _haeufungen(speicher)
    antwort = await schicken(mit_adresse, f"/api/meldungen/{alt['id']}/quittieren", {}, sitzung=sitzung)
    assert antwort.status == 200, await antwort.text()
    uhr.vor(minutes=10, seconds=1)
    for _ in range(5):
        await falscher_code(mit_adresse, herkunft)
    alt_jetzt, neu = _haeufungen(speicher)
    assert alt_jetzt["id"] == alt["id"] and alt_jetzt["quittiert"] and neu["quittiert"] is None
    assert [m["id"] for m in (await heute(mit_adresse))["meldungen"]] == [neu["id"]]


async def test_claude_kann_meldungen_weder_lesen_noch_quittieren(mit_adresse, monat):
    # AC-7
    speicher, _ = monat
    _, konnektor = speicher.zugang_anlegen("schluessel", "Claude Code am iMac")
    for _ in range(5):
        await falscher_code(mit_adresse, "192.0.2.43")
    (zeile,) = _haeufungen(speicher)
    werkzeuge = [w["name"] for w in (await rpc(mit_adresse, konnektor, "tools/list"))["result"]["tools"]]
    assert werkzeuge and not [w for w in werkzeuge if "meldung" in w or "quittier" in w]
    text, fehler = await aufruf(mit_adresse, konnektor, "heute_lesen")
    assert not fehler
    for wort in ("fehlanmeldungen", "Fehlgeschlagen", "fehlgeschlagene", "Häufung", zeile["schluessel"]):
        assert wort not in text, wort
    antwort = await mit_adresse.post(f"/api/meldungen/{zeile['id']}/quittieren", json={},
                                     headers={"Authorization": "Bearer " + konnektor, "Origin": ADRESSE})
    assert antwort.status == 401
    assert _haeufungen(speicher)[0]["quittiert"] is None


# ---- Keine Adressen (AC-8) -----------------------------------------------------------------------------------------

async def test_keine_adresse_in_datenbank_antworten_und_protokoll(mit_adresse, monat, uhr, caplog):
    # AC-8
    caplog.set_level(logging.DEBUG)
    speicher, _ = monat
    vier, sechs = "192.0.2.44", "2001:db8:77:1::5"
    antworten = []
    for herkunft in (vier, sechs):
        for _ in range(6):
            antworten.append(await (await falscher_code(mit_adresse, herkunft)).text())
            uhr.vor(seconds=6)
    gelesen = await (await mit_adresse.get("/api/meldungen", headers=MIT)).text()
    sitzung = await geraet_anlegen(mit_adresse, Passkey())
    for z in _haeufungen(speicher):
        antworten.append(await (await schicken(mit_adresse, f"/api/meldungen/{z['id']}/quittieren", {}, sitzung=sitzung)).text())
    assert len(_haeufungen(speicher)) == 2
    inhalt = "\n".join(speicher.db.iterdump())
    for adresse in (vier, "2001:db8:77:1"):
        assert adresse not in inhalt, adresse
        assert adresse not in gelesen and not [a for a in antworten if adresse in a], adresse
        assert adresse not in caplog.text, adresse
    assert kurz(vier) in inhalt and kurz("2001:db8:77:1::/64") in inhalt  # nur der Kurzwert (IPv6 je /64-Netz)
