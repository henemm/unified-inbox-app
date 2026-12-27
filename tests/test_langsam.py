"""Langsame Abrufe im Dienstprotokoll (#461, Teil von #450). Alle Daten sind erfunden.

Die Grenzen sind in den Tests klein (50 ms statt 1 s und 200 ms), damit die Tests schnell bleiben."""
import asyncio
import logging
import time

import pytest

from inbox import langsam
from inbox.dienst import app_bauen
from inbox.einstellungen import Einstellungen
from inbox.speicher import Speicher

SCHLUESSEL = "nur-fuer-tests-erfunden-0123456789abcdef"
MIT = {"Authorization": "Bearer " + SCHLUESSEL}


@pytest.fixture
async def dienst(aiohttp_client, monat, monkeypatch):
    monkeypatch.setattr(langsam, "ABRUF_GRENZE", 0.05)
    monkeypatch.setattr(langsam, "BLOCK_GRENZE", 0.05)
    monkeypatch.setattr(langsam, "TAKT", 0.01)
    speicher, _ = monat
    return await aiohttp_client(app_bauen(Einstellungen(daten=":memory:", schluessel=SCHLUESSEL), speicher))


def _verlangsamt(echt):
    def langsam_lesen(self, *a, **k):
        time.sleep(0.15)  # rechnet in der Anfrage-Schleife, ohne abzugeben
        return echt(self, *a, **k)
    return langsam_lesen


def _zeilen(caplog) -> list[str]:
    return [r.getMessage() for r in caplog.records if r.name == "inbox.langsam"]


async def test_langsamer_abruf_steht_mit_weg_und_dauer_im_protokoll(dienst, monkeypatch, caplog):
    """Ein Abruf über der Grenze steht im Protokoll: Art, Muster des Wegs und Dauer, nie die Nummer oder Angaben der Adresse.
    Er rechnet in der Anfrage-Schleife (wie die Bereiche vor #447); das meldet der Wächter als Blockade."""
    for name in ("unterhaltung", "suche"):
        monkeypatch.setattr(Speicher, name, _verlangsamt(getattr(Speicher, name)))
    caplog.set_level(logging.WARNING, logger="inbox.langsam")
    for pfad in ("/api/unterhaltungen/1", "/api/suche?q=Lindenhof"):
        assert (await dienst.get(pfad, headers=MIT)).status == 200
    await asyncio.sleep(0.05)  # der Wächter kommt nach der Blockade dran
    zeilen = _zeilen(caplog)
    abruf = [z for z in zeilen if z.startswith("Langsamer Abruf: ")]
    assert len(abruf) == 2 and abruf[0].startswith("Langsamer Abruf: GET /api/unterhaltungen/{") and abruf[1].startswith("Langsamer Abruf: GET /api/suche ")
    assert all(z.endswith(" ms") and int(z.split()[-2]) >= 150 for z in abruf)
    assert not any("Lindenhof" in z or "/1 " in z or "q=" in z for z in abruf)
    blockiert = [z for z in zeilen if z.startswith("Schleife blockiert: ")]
    assert blockiert and int(blockiert[0].split()[-2]) >= 100


async def test_schneller_abruf_steht_nicht_im_protokoll(dienst, caplog):
    caplog.set_level(logging.WARNING, logger="inbox.langsam")
    for pfad in ("/api/stand", "/api/unterhaltungen/1", "/api/gibt-es-nicht"):
        await dienst.get(pfad, headers=MIT)
    await asyncio.sleep(0.05)
    assert [z for z in _zeilen(caplog) if z.startswith("Langsamer Abruf")] == []


async def test_unbekannter_weg_nennt_kein_muster(dienst, monkeypatch, caplog):
    """Ein Weg, den es nicht gibt, steht ohne seine Adresse im Protokoll (sie könnte alles enthalten)."""
    monkeypatch.setattr(langsam, "ABRUF_GRENZE", -1)  # jeder Abruf zählt als langsam
    caplog.set_level(logging.WARNING, logger="inbox.langsam")
    await dienst.get("/api/geheim-erfunden", headers=MIT)
    abruf = [z for z in _zeilen(caplog) if z.startswith("Langsamer Abruf")]
    assert abruf and "geheim" not in abruf[0]


async def test_die_frage_an_claude_zaehlt_nicht_als_langsam(aiohttp_client, monat, monkeypatch, caplog):
    """Die Frage zu einem Vorgang wartet von Haus aus auf einen Lauf von Claude (#425): kein Eintrag, sonst warnt die Überwachung bei jeder Frage."""
    monkeypatch.setattr(langsam, "ABRUF_GRENZE", 0.05)
    speicher, _ = monat

    def lang(vorgang, text, adresse):
        time.sleep(0.15)
        return {"antwort": "Ja.", "belege": [], "verbrauch": {}}
    client = await aiohttp_client(app_bauen(Einstellungen(daten=":memory:", schluessel=SCHLUESSEL), speicher, frage_antwort=lang))
    u, n = next((u["id"], [m["id"] for m in speicher.nachrichten(u["id"], anzahl=9, fuer_claude=True)["nachrichten"]]) for u in speicher.unterhaltungen(anzahl=50, fuer_claude=True)["unterhaltungen"])
    v = speicher.vorgang_anlegen("Probe", n[:1], anlass="Probe")["id"]
    with caplog.at_level(logging.WARNING, logger="inbox.langsam"):
        assert (await client.post(f"/api/vorgaenge/{v}/frage", json={"frage": "Was?"}, headers=MIT)).status == 200
    assert _zeilen(caplog) == []
