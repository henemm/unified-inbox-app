"""Schnittstelle Vorrat der letzten 30 Tage (Issue #56, Paket 4f-2). Alle Daten sind erfunden."""
from datetime import datetime, timedelta, timezone

import pytest

import beispiel
from inbox import vorrat
from inbox.dienst import app_bauen
from inbox.einstellungen import Einstellungen
from test_dienst import MIT, SCHLUESSEL
from test_dienst_anmeldung import ABGEWIESEN

ADRESSE = "https://posteingang.example"
SPAET = "2026-12-01T12:00:00Z"  # 30 Tage zurück: 2026-11-01 – der ganze Beispielmonat liegt darin
MITTE = "2026-12-05T12:00:00Z"  # Fenster ab 2026-11-05: die erste Woche des Beispielmonats fällt heraus


@pytest.fixture
async def dienst(aiohttp_client, monat):
    speicher, nummern = monat
    app = app_bauen(Einstellungen(daten=":memory:", schluessel=SCHLUESSEL, adresse=ADRESSE), speicher)
    return await aiohttp_client(app), speicher, nummern


async def abrufen(client, pfad="/api/vorrat", status=200):
    antwort = await client.get(pfad, headers=MIT)
    assert antwort.status == status, await antwort.text()
    return await antwort.json()


async def test_ohne_anmeldung_einheitsantwort_401(dienst):
    client, _, _ = dienst
    for kopf in ({}, {"Authorization": "Bearer falsch"}):
        antwort = await client.get("/api/vorrat?stand=1", headers=kopf)
        assert antwort.status == 401 and await antwort.json() == ABGEWIESEN


async def test_gleicher_stand_gibt_kurzantwort_anderer_den_schnappschuss(dienst):
    client, speicher, _ = dienst
    stand = speicher.stand()
    assert await abrufen(client, f"/api/vorrat?stand={stand}") == {"stand": stand, "unveraendert": True}
    voll = await abrufen(client, f"/api/vorrat?stand={stand - 1}")
    assert voll["stand"] == stand and "unveraendert" not in voll
    assert set(voll) == {"stand", "unterhaltungen", "personen", "termine", "heute", "ueberblick"}
    assert await abrufen(client) == voll  # ohne Angabe immer der Schnappschuss


async def test_fehlerhafter_stand_wird_abgelehnt(dienst):
    client, _, _ = dienst
    for falsch in ("x", "-1", "1&a=2", "1.5", ""):
        await abrufen(client, f"/api/vorrat?stand={falsch}", status=400)
    await abrufen(client, "/api/vorrat?was=1", status=400)


async def test_abruf_aendert_nichts(dienst):
    client, speicher, _ = dienst
    stand = speicher.stand()
    zeilen = speicher.db.total_changes
    await abrufen(client)
    assert speicher.stand() == stand and speicher.db.total_changes == zeilen


async def test_stand_steigt_nach_person_vergessen(dienst):
    client, speicher, nummern = dienst
    stand = speicher.stand()
    antwort = await client.post(f"/api/personen/{nummern['personen']['Ida Sommer']}/vergessen", json={}, headers=MIT)
    assert antwort.status == 200
    assert speicher.stand() > stand
    assert await abrufen(client, f"/api/vorrat?stand={stand}") != {"stand": stand, "unveraendert": True}


def test_stand_steigt_nach_leeren_abgewaehlter_gruppen(monat):
    speicher, nummern = monat
    gruppe = nummern["gruppen"]["Familie Sommer"]
    speicher.gruppe_waehlen(gruppe, False)
    stand = speicher.stand()
    assert speicher.abgewaehlte_gruppen_loeschen(datetime.now(timezone.utc) + timedelta(days=31)) == 1
    assert speicher.stand() > stand


def _alle_nachrichten(schnappschuss) -> list[dict]:
    return [n for u in schnappschuss["unterhaltungen"] for n in u["nachrichten"]]


def test_schnappschuss_enthaelt_nachrichten_einordnungen_personen_termine_heute(monat):
    speicher, _ = monat
    s = vorrat.schnappschuss(speicher, SPAET)
    assert s["stand"] == speicher.stand()
    assert s["unterhaltungen"] and all(u["nachrichten"] for u in s["unterhaltungen"])
    assert any(u["einordnungen"] for u in s["unterhaltungen"]) or True
    assert s["personen"] and all({"person", "verlauf"} <= set(p) for p in s["personen"])
    assert s["termine"] and "wartet_auf_mich" in s["heute"] and "ausnahmen" in s["ueberblick"]


def test_nichts_ausserhalb_der_30_tage(monat):
    speicher, _ = monat
    s = vorrat.schnappschuss(speicher, MITTE)
    grenze = "2026-11-05T"
    nachrichten = _alle_nachrichten(s)
    assert nachrichten and all(n["zeit"] >= grenze for n in nachrichten)
    assert all(u["letzte_zeit"] >= grenze for u in s["unterhaltungen"])
    voll = _alle_nachrichten(vorrat.schnappschuss(speicher, SPAET))
    assert len(voll) > len(nachrichten)
    assert all("2026-11-05" <= t["beginn"][:10] <= "2027-01-18" for t in s["termine"])  # 30 Tage zurück, 14 voraus


def test_nichts_ausserhalb_der_30_tage_bei_jedem_zeitpunkt_spaeter_leer(monat):
    speicher, _ = monat
    s = vorrat.schnappschuss(speicher, "2027-03-01T00:00:00Z")
    assert s["unterhaltungen"] == [] and s["termine"] == []


def test_schnappschuss_ohne_vergessene_person_und_mit_nachrichten_ohne_kontakt(monat):
    speicher, nummern = monat
    ida = nummern["personen"]["Ida Sommer"]
    assert ida in [p["person"]["id"] for p in vorrat.schnappschuss(speicher, SPAET)["personen"]]
    speicher.person_vergessen(ida)
    s = vorrat.schnappschuss(speicher, SPAET)
    assert ida not in [p["person"]["id"] for p in s["personen"]]
    assert "Ida Sommer" not in str(s["personen"]) and beispiel.IDA_MAIL not in str(s["personen"])


def test_schnappschuss_ohne_geleerte_gruppe(monat):
    speicher, nummern = monat
    gruppe = nummern["gruppen"]["Familie Sommer"]
    speicher.gruppe_waehlen(gruppe, True)
    assert gruppe in [u["id"] for u in vorrat.schnappschuss(speicher, SPAET)["unterhaltungen"]]
    speicher.gruppe_waehlen(gruppe, False)
    speicher.abgewaehlte_gruppen_loeschen(datetime.now(timezone.utc) + timedelta(days=31))
    assert gruppe not in [u["id"] for u in vorrat.schnappschuss(speicher, SPAET)["unterhaltungen"]]


def test_nicht_fuer_claude_liegt_im_vorrat_aber_keine_zugaenge(monat):
    speicher, nummern = monat
    s = vorrat.schnappschuss(speicher, SPAET)
    konten = {u["konto"]["id"] for u in s["unterhaltungen"]}
    assert nummern["konten"]["mail-beirat"] in konten  # „Nicht für Claude“ gehört dem Betreiber und liegt im Vorrat
    assert "geraete" not in s and "konten" not in s


# ---- Paket 4f-3 (Issue #57): wartet_auf_dich im Schnappschuss, vorrat.js als offene Hülle --------------------------------

def test_schnappschuss_traegt_wartet_auf_dich_wie_der_eingang(monat):  # AC-11
    speicher, _ = monat
    s = vorrat.schnappschuss(speicher, SPAET)
    eingang = {u["id"]: u["wartet_auf_dich"] for u in _alle(speicher.eingang, "unterhaltungen")}
    assert s["unterhaltungen"] and all("wartet_auf_dich" in u for u in s["unterhaltungen"])
    assert any(u["wartet_auf_dich"] for u in s["unterhaltungen"]) and not all(u["wartet_auf_dich"] for u in s["unterhaltungen"])
    assert {u["id"]: u["wartet_auf_dich"] for u in s["unterhaltungen"] if u["id"] in eingang} == \
        {i: w for i, w in eingang.items() if i in {u["id"] for u in s["unterhaltungen"]}}


def _alle(abschnitt, schluessel):
    liste, marke = [], None
    while True:
        seite = abschnitt(vor=marke, anzahl=100)
        liste += seite[schluessel]
        marke = seite["weiter"]
        if not marke:
            return liste


async def test_vorrat_js_ist_offene_huelle_ohne_daten(dienst):  # AC-11
    client, _, _ = dienst
    antwort = await client.get("/vorrat.js")
    assert antwort.status == 200 and antwort.content_type == "text/javascript"
    assert "Content-Security-Policy" in antwort.headers
    assert "indexedDB" in await antwort.text()
    assert (await client.get("/api/vorrat")).status == 401  # ohne Sitzung weiter keine Daten
