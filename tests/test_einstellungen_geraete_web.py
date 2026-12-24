"""Einstellungen Teil 2 (Paket 4e, Issue #47): Zugänge von Claude widerrufen, Geräte entziehen, nichts bleibt nach dem Leeren
einer abgewählten Gruppe übrig. Alle Daten erfunden."""
from datetime import datetime, timedelta, timezone

import pytest

from inbox.dienst import ANMELDUNG, app_bauen
from inbox.einstellungen import Einstellungen
from passkey import ADRESSE, Passkey
from test_dienst import MIT, SCHLUESSEL
from test_dienst_anmeldung import geraet_anlegen, mit_keks, schicken


@pytest.fixture
async def dienst(aiohttp_client, monat):
    speicher, nummern = monat
    app = app_bauen(Einstellungen(daten=":memory:", schluessel=SCHLUESSEL, adresse=ADRESSE), speicher)
    return await aiohttp_client(app), speicher, nummern


async def mcp(client, schluessel, status):
    antwort = await client.post("/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"}, headers={"Authorization": "Bearer " + schluessel})
    assert antwort.status == status, await antwort.text()


async def test_zugaenge_auflisten_ohne_schluessel_und_widerruf_wirkt_sofort(dienst):
    client, speicher, _ = dienst
    erste, schluessel_1 = speicher.zugang_anlegen("schluessel", "Claude Code am iMac")
    zweite, schluessel_2 = speicher.zugang_anlegen("claude_app", "Claude-App")
    await mcp(client, schluessel_1, 200)
    liste = (await (await client.get("/api/zugaenge", headers=MIT)).json())["zugaenge"]
    assert [z["bezeichnung"] for z in liste] == ["Claude Code am iMac", "Claude-App"] and liste[0]["zuletzt"]
    assert schluessel_1 not in str(liste) and all("hash" not in k for z in liste for k in z)
    antwort = await client.post(f"/api/zugaenge/{erste}/widerrufen", json={}, headers=MIT)
    assert antwort.status == 200
    await mcp(client, schluessel_1, 401)  # der nächste Aufruf des Konnektors wird abgelehnt
    await mcp(client, schluessel_2, 200)  # andere Zugänge lesen weiter
    assert [z["id"] for z in (await (await client.get("/api/zugaenge", headers=MIT)).json())["zugaenge"]] == [zweite]
    assert (await client.post("/api/zugaenge/99999/widerrufen", json={}, headers=MIT)).status == 404
    assert (await client.post("/api/zugaenge/x/widerrufen", json={}, headers=MIT)).status == 404
    assert (await client.get("/api/zugaenge")).status == 401  # ohne Anmeldung nichts
    assert (await client.post(f"/api/zugaenge/{zweite}/widerrufen", json={})).status == 401


async def test_entziehen_wirkt_sofort_und_nur_mit_neuem_code_kommt_das_geraet_wieder(dienst):
    client, speicher, _ = dienst
    dachs, marder = Passkey(), Passkey()
    a = await geraet_anlegen(client, dachs, name="iPhone")
    b = await geraet_anlegen(client, marder, name="MacBook")
    liste = (await (await mit_keks(client, "/api/anmeldung/geraete", a)).json())["geraete"]
    assert (await mit_keks(client, "/api/stand", b)).status == 200
    assert (await schicken(client, f"/api/anmeldung/geraete/{liste[1]['nummer']}/entziehen", sitzung=a)).status == 200
    assert (await mit_keks(client, "/api/stand", b)).status == 401  # der nächste Aufruf des Geräts wird abgelehnt
    neu = await geraet_anlegen(client, Passkey(), name="MacBook")  # nur mit neuem Code (und neuem Passkey) hinein
    assert (await mit_keks(client, "/api/stand", neu)).status == 200
    assert (await mit_keks(client, "/api/stand", b)).status == 401


async def test_das_letzte_geraet_laesst_sich_nicht_entziehen(dienst):
    client, speicher, _ = dienst
    a = await geraet_anlegen(client, Passkey(), name="iPhone")
    nummer = (await (await mit_keks(client, "/api/anmeldung/geraete", a)).json())["geraete"][0]["nummer"]
    antwort = await schicken(client, f"/api/anmeldung/geraete/{nummer}/entziehen", sitzung=a)
    assert antwort.status == 409
    assert (await antwort.json())["meldung"].startswith("Das ist dein letztes Gerät")
    assert (await mit_keks(client, "/api/stand", a)).status == 200  # weiter angemeldet
    b = await geraet_anlegen(client, Passkey(), name="MacBook")
    # Das eigene Gerät lässt sich entziehen, solange ein anderes bleibt; danach ist es das letzte.
    assert (await schicken(client, f"/api/anmeldung/geraete/{nummer}/entziehen", sitzung=a)).status == 200
    assert (await mit_keks(client, "/api/stand", a)).status == 401
    rest = [g for g in (await (await mit_keks(client, "/api/anmeldung/geraete", b)).json())["geraete"] if g["entzogen"] is None]
    assert (await schicken(client, f"/api/anmeldung/geraete/{rest[0]['nummer']}/entziehen", sitzung=b)).status == 409


def test_nach_dem_leeren_einer_gruppe_bleibt_nichts_aus_ihren_nachrichten(monat):
    speicher, nummern = monat
    familie, ida = nummern["gruppen"]["Familie Sommer"], nummern["personen"]["Ida Sommer"]
    eigene = [m[0] for m in speicher.db.execute("SELECT id FROM nachrichten WHERE unterhaltung_id = ? ORDER BY id", (familie,))]
    andere = speicher.db.execute("SELECT id FROM nachrichten WHERE unterhaltung_id != ? AND unterhaltung_id IN"
                                 " (SELECT id FROM unterhaltungen WHERE gruppe_ausgewaehlt IS NULL OR gruppe_ausgewaehlt = 1) LIMIT 1", (familie,)).fetchone()[0]
    heute = datetime.now(timezone.utc).date().isoformat()
    # Überblick: eine Aussage nur aus der Gruppe, eine daneben mit anderem Beleg
    speicher.ueberblick_setzen(heute, [{"abschnitt": "Heute", "text": "Sonntag gibt es Rouladen bei Renate.", "belege": eigene[3:4]},
                                       {"abschnitt": "Heute", "text": "Das Protokoll kommt morgen.", "belege": [andere]}])
    # Vorschlag aus der Gruppe (Claude schreibt eine Begründung) und Herkunft eines Termins
    wolfgang = nummern["personen"]["Wolfgang Sommer"]
    speicher.zusammenfuehren_vorschlagen(ida, wolfgang, {"text": "Beide schreiben von Rouladen.", "belege": eigene[:1]})
    kalender = nummern["konten"]["kalender-arbeit"]
    termin = speicher.termin_aufnehmen(kalender, {"kennung": "essen-1@kalender.example", "titel": "Essen",
                                                  "beginn": "2026-12-27T12:00:00+00:00", "ende": "2026-12-27T14:00:00+00:00"})["termin"]
    speicher.herkunft_vorschlagen(termin, eigene[:1])
    assert speicher.herkunft_vorschlagen(termin, [andere])
    assert speicher.vorschlaege() and speicher.ueberblick(heute) and speicher.termin(termin)["herkunft"]

    speicher.gruppe_waehlen(familie, False)
    assert speicher.abgewaehlte_gruppen_loeschen(datetime.now(timezone.utc) + timedelta(days=31)) == 1

    ueberblick = speicher.ueberblick(heute)
    texte = [a["text"] for ab in ueberblick["abschnitte"] for a in ab["aussagen"]]
    assert texte == ["Das Protokoll kommt morgen."]  # nichts aus der Gruppe im Überblick
    assert [v["text"] for v in speicher.vorschlaege() if "Rouladen" in v["text"]] == []
    assert not any(v["belege"] == [] and v["text"] for v in speicher.vorschlaege())
    herkunft = speicher.termin(termin)["herkunft"]
    assert [h["nachricht"]["unterhaltung"] for h in herkunft] != [familie] and all(h["nachricht"]["unterhaltung"] != familie for h in herkunft)
    for wort in ("Rouladen", "Nachtisch", "Sonntag zum Essen"):
        assert speicher.suche(wort)["treffer"] == [] or all(t["unterhaltung"] != familie for t in speicher.suche(wort)["treffer"])
    assert speicher.db.execute("SELECT COUNT(*) FROM volltext WHERE volltext MATCH 'Rouladen'").fetchone()[0] == 0
