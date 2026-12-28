"""Fahrtenschreiber der Web-App im Browser (#444). Echter Dienst, echter Browser, alle Daten erfunden.

Belegt werden nur die Browser-Teile: Eine hängende Anfrage erzeugt einen Eintrag, der beim nächsten Kontakt beim Dienst ankommt;
der Start und die Wechsel „ohne Netz“/„wieder da“ kommen an; auf dem Gerät steht nie ein Suchteil oder eine Kennung. Was der Dienst
annimmt und wie lange er es hält, steht in `test_geraeteprotokoll.py`."""
import asyncio
import json
import re
import time

import pytest

from test_oberflaeche import HANDY, seite
from test_oberflaeche_haengendes_netz import GRENZE, OHNE_NETZ, dienst, leiste_ohne_netz_weg, netz  # noqa: F401
from test_oberflaeche_vorrat import huelle_bereit, monat, vorrat_gefuellt  # noqa: F401


def zeilen(dienst):
    """Was der Dienst bisher vom Gerät hat: [(Art, Felder)], in der Reihenfolge des Geräts."""
    speicher = dienst[1].speicher
    return [(r["art"], json.loads(r["daten"])) for r in speicher.db.execute("SELECT art, daten FROM geraeteprotokoll ORDER BY t, s")]


async def warten_auf(bedingung, sekunden=GRENZE):
    ende = time.monotonic() + sekunden
    while time.monotonic() < ende:
        if bedingung():
            return
        await asyncio.sleep(0.2)
    raise AssertionError("nicht eingetreten")


@pytest.mark.parametrize("browser", ["chromium"])
async def test_haengende_anfrage_erzeugt_einen_eintrag_der_beim_dienst_ankommt(dienst, netz, browser):  # noqa: F811
    async with seite(dienst, browser, HANDY, angemeldet=True) as s:
        await vorrat_gefuellt(s)
        await huelle_bereit(s)
        netz.haengt = True
        # Eine Anfrage, die der Dienst festhält; der Suchteil ist erfunden und darf nirgends auftauchen.
        # Nichts zurückgeben: `evaluate` wartete sonst auf die Antwort der festgehaltenen Anfrage.
        await s.evaluate("() => { import('/fahrtenschreiber.js').then((m) => { m.messen('/api/stand?q=Mietvertrag-Lindenhof').catch(() => {}); }); }")
        await s.wait_for_function("() => (localStorage.getItem('fahrt.log') || '').includes('haengt')", timeout=(GRENZE - 2) * 1000)
        # Auf dem Gerät steht der Eintrag schon, beim Dienst noch nicht: Er ist ja nicht erreichbar.
        assert not any(art == "haengt" for art, _ in zeilen(dienst))
        netz.haengt = False
        netz.frei.set()
        await warten_auf(lambda: any(art == "haengt" for art, _ in zeilen(dienst)))
        haengt = next(d for art, d in zeilen(dienst) if art == "haengt")
        assert haengt["p"] == "/api/stand" and haengt["m"] == "GET" and haengt["ms"] >= 5000
        # Sobald der Dienst antwortet, steht auch der Ausgang der Anfrage da.
        await warten_auf(lambda: any(art == "req" and d.get("p") == "/api/stand" and d.get("ms", 0) >= 5000 for art, d in zeilen(dienst)))
        # Nie ein Suchteil: weder auf dem Gerät noch beim Dienst.
        auf_dem_geraet = await s.evaluate("() => localStorage.getItem('fahrt.log')")
        assert "Mietvertrag" not in auf_dem_geraet and "Lindenhof" not in auf_dem_geraet
        assert "Mietvertrag" not in json.dumps(zeilen(dienst))


@pytest.mark.parametrize("browser", ["chromium", "webkit"])
async def test_start_und_anfragen_kommen_beim_dienst_an(dienst, browser):  # noqa: F811
    async with seite(dienst, browser, HANDY, angemeldet=True) as s:
        await huelle_bereit(s)
        version = await s.evaluate("() => document.querySelector('meta[name=\"huellenversion\"]').content")
        await warten_auf(lambda: any(art == "start" for art, _ in zeilen(dienst)))
        start = next(d for art, d in zeilen(dienst) if art == "start")
        assert start["v"] == version and isinstance(start["online"], bool)
        pfade = {d["p"] for art, d in zeilen(dienst) if art == "req"}
        assert {"/api/texte", "/api/anmeldung/geraete"} <= pfade
        assert all(re.fullmatch(r"/[a-z/:_-]*", p) for p in pfade)


@pytest.mark.parametrize("browser", ["chromium"])
async def test_wechsel_ohne_netz_und_wieder_da_kommen_an(dienst, netz, browser):  # noqa: F811
    async with seite(dienst, browser, HANDY, angemeldet=True) as s:
        await vorrat_gefuellt(s)
        await huelle_bereit(s)
        netz.langsam = 6
        await s.goto(dienst[0] + "/", wait_until="commit", timeout=GRENZE * 1000)
        await s.locator("#leiste").filter(has_text=re.compile(OHNE_NETZ)).wait_for(timeout=GRENZE * 1000)
        await leiste_ohne_netz_weg(s)
        netz.langsam = 0
        await warten_auf(lambda: {"weg", "da"} <= {d.get("z") for art, d in zeilen(dienst) if art == "netz"})
        folge = [d["z"] for art, d in zeilen(dienst) if art == "netz"]
        assert folge.index("weg") < len(folge) - 1 - folge[::-1].index("da")


@pytest.mark.parametrize("browser", ["chromium"])
async def test_auf_dem_geraet_bleibt_nichts_aelter_als_eine_woche(dienst, browser):  # noqa: F811
    async with seite(dienst, browser, HANDY, angemeldet=True) as s:
        await huelle_bereit(s)
        rest = await s.evaluate("""() => import('/fahrtenschreiber.js').then((m) => {
            const jetzt = Date.now(), tag = 24 * 3600 * 1000;
            return m.gekuerzt([{ s: 1, t: jetzt - 8 * tag }, { s: 2, t: jetzt - 6 * tag }, { s: 3, t: jetzt }], jetzt).map((z) => z.s);
        })""")
        assert rest == [2, 3]


@pytest.mark.parametrize("browser", ["chromium"])
async def test_javascript_fehler_kommen_ohne_text_beim_dienst_an(dienst, browser):  # noqa: F811
    """#482: Ein Fehler und eine unbehandelte Zusage auf dem Gerät kommen mit Stelle und Art an, nie mit ihrem Text."""
    async with seite(dienst, browser, HANDY, angemeldet=True) as s:
        await huelle_bereit(s)
        # Die Seite erlaubt nur eigene Skripte; die Fehler kommen darum aus dem Auswerten und aus einer Anfrage, die nie abgefangen wird.
        # Die Texte sind erfundene Inhalte und dürfen nirgends auftauchen.
        await s.evaluate("""() => {
            setTimeout(() => { throw new TypeError('Anna Beispiel schrieb: Mietvertrag Lindenhof'); }, 0);
            Promise.reject(new RangeError('Mietvertrag Anna Beispiel'));
            import('/fahrtenschreiber.js').then((m) => { m.messen('/api/stand', { method: 'GET', body: 'Anna' }); });  // fetch lehnt ab
        }""")
        await s.wait_for_function("() => /fehler/.test(localStorage.getItem('fahrt.log') || '') && /zusage/.test(localStorage.getItem('fahrt.log') || '')", timeout=GRENZE * 1000)
        # Das Hochladen folgt dem nächsten Kontakt mit dem Dienst; einen anstoßen.
        await s.evaluate("() => import('/fahrtenschreiber.js').then((m) => m.messen('/api/stand'))")
        await warten_auf(lambda: {"fehler", "zusage"} <= {art for art, _ in zeilen(dienst)})
        fehler = next(d for art, d in zeilen(dienst) if art == "fehler")
        assert fehler["n"] == "TypeError"
        arten = {(art, d.get("n")) for art, d in zeilen(dienst)}
        assert ("zusage", "RangeError") in arten
        # Die abgelehnte Anfrage hat eine Stelle in der Seite: Datei und Zeile, ohne Pfad.
        assert any(art == "zusage" and re.fullmatch(r"fahrtenschreiber\.js:\d+", d.get("at", "")) for art, d in zeilen(dienst))
        gesamt = json.dumps(zeilen(dienst)) + await s.evaluate("() => localStorage.getItem('fahrt.log')")
        for inhalt in ("Anna", "Mietvertrag", "Lindenhof"):
            assert inhalt not in gesamt
