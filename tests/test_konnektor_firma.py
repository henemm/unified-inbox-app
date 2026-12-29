"""Konnektor-Werkzeuge zur Firma (#656): `firma_lesen` zeigt Kopf, Ansprechpartner, bisherigen Stand und die letzten Unterhaltungen;
`firma_lauf_schreiben` legt „Was gerade läuft“ ab, nur mit Belegen. Dr. Helene Voss („Nicht für Claude“) taucht nirgends auf. Alle Daten erfunden."""
import pytest

from inbox import texte
from inbox.dienst import app_bauen
from inbox.einstellungen import Einstellungen

SCHLUESSEL = "nur-fuer-tests-erfunden-0123456789abcdef"


@pytest.fixture
def welt(monat):
    speicher, nummern = monat
    p = nummern["personen"]
    firma = speicher.firma_anlegen({"name": "Lindenhof Bau", "bezug": "beteiligt", "adressen": ["lindenhof-bau.example"],
                                    "personen": [{"person": p["Jonas Albrecht"], "rolle": "Bauleiter"},
                                                 {"person": p["Dr. Helene Voss"], "rolle": "Steuerberaterin"}]})["firma"]["id"]
    _, schluessel = speicher.zugang_anlegen("schluessel", "Claude Code am iMac")
    jonas = [u["letzte"]["id"] for u in speicher.unterhaltungen(anzahl=50, person=p["Jonas Albrecht"], fuer_claude=True)["unterhaltungen"]]
    helene = [u["letzte"]["id"] for u in speicher.unterhaltungen(anzahl=50, person=p["Dr. Helene Voss"])["unterhaltungen"]]
    return {"s": speicher, "firma": firma, "schluessel": schluessel, "jonas": jonas, "helene": helene}


@pytest.fixture
async def dienst(aiohttp_client, welt):
    return await aiohttp_client(app_bauen(Einstellungen(daten=":memory:", schluessel=SCHLUESSEL), welt["s"]))


async def aufruf(dienst, schluessel, werkzeug, eingaben):
    nachricht = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": werkzeug, "arguments": eingaben}}
    antwort = await dienst.post("/mcp", json=nachricht, headers={"Authorization": "Bearer " + schluessel})
    ergebnis = (await antwort.json())["result"]
    return "\n".join(t["text"] for t in ergebnis["content"]), bool(ergebnis.get("isError"))


async def test_firma_suchen_und_lesen_ohne_verborgene(dienst, welt):
    w = welt
    liste, fehler = await aufruf(dienst, w["schluessel"], "firma_lesen", {"suche": "linden"})
    assert not fehler and "Lindenhof Bau" in liste and f"Firma {w['firma']}" in liste
    text, fehler = await aufruf(dienst, w["schluessel"], "firma_lesen", {"firma": w["firma"]})
    assert not fehler
    assert "Jonas Albrecht" in text and "Bauleiter" in text and "Unterhaltung" in text
    assert "Helene" not in text and "Voss" not in text and "Steuerberaterin" not in text


async def test_lauf_nur_mit_belegen_und_danach_lesbar(dienst, welt):
    w = welt
    ohne, fehler = await aufruf(dienst, w["schluessel"], "firma_lauf_schreiben", {"firma": w["firma"], "punkte": [{"text": "Offen", "belege": []}]})
    assert fehler
    verborgen, fehler = await aufruf(dienst, w["schluessel"], "firma_lauf_schreiben",
                                     {"firma": w["firma"], "punkte": [{"text": "Steuer", "belege": [w["helene"][0]]}]})
    assert fehler and verborgen == texte.text("de", "fehler.beleg_unbekannt")
    assert w["s"].firma_lauf(w["firma"]) is None
    gut, fehler = await aufruf(dienst, w["schluessel"], "firma_lauf_schreiben",
                               {"firma": w["firma"], "punkte": [{"text": "Dachstuhl: Angebot liegt vor.", "belege": [w["jonas"][0]]}]})
    assert not fehler, gut
    text, _ = await aufruf(dienst, w["schluessel"], "firma_lesen", {"firma": w["firma"]})
    assert "Dachstuhl: Angebot liegt vor." in text and str(w["jonas"][0]) in text
