"""Start der Web-App bei hängendem Netz (#391). Echter Dienst, echter Browser, alle Daten erfunden.

Hängendes Netz heißt: Die Verbindung kommt zustande, aber keine Antwort (Filter im Netz, schwaches Funknetz). Anders als
„ohne Netz“ (`set_offline`) scheitert dabei kein Abruf von selbst. Nachgestellt wird es im Dienst: Auf Zuruf hält er jede
Anfrage an, bis der Test sie freigibt. Ohne Frist blieb die Seite dabei weiß, weil der Worker unbegrenzt auf das Netz wartete."""
import asyncio
import re
import socket
import time

import pytest
from aiohttp import web

from inbox import texte
from inbox.dienst import ANMELDUNG, app_bauen
from inbox.einstellungen import Einstellungen
from test_dienst import SCHLUESSEL
from test_oberflaeche import BROWSER, HANDY, seite, sitzung_aus_kopf
from test_oberflaeche_vorrat import huelle_bereit, monat, vorrat_gefuellt  # noqa: F401

# Der Hinweis „Ohne Netz“ in beiden Sprachen (Firefox fragt unter Playwright englisch an), ohne die Zeitangabe.
HEUTE = "^(" + "|".join(texte.KATALOGE[sp]["web.nav.heute"] for sp in ("de", "en")) + ")$"
OHNE_NETZ = "|".join(texte.KATALOGE[sp]["web.hinweis.ohne_netz"].split(" ·")[0] for sp in ("de", "en"))

# Bis die Seite aus Hülle und Vorrat steht: Frist des Workers, Frist des Starts, Frist eines Abrufs ohne Netz, Spielraum.
GRENZE = 15


class Netz:
    def __init__(self):
        self.haengt = False
        self.frei = asyncio.Event()

    @web.middleware
    async def halten(self, anfrage, handler):
        if self.haengt:
            await self.frei.wait()
        return await handler(anfrage)


@pytest.fixture
async def netz():
    n = Netz()
    yield n
    n.frei.set()


@pytest.fixture
async def dienst(monat, netz):  # noqa: F811
    with socket.socket() as so:
        so.bind(("127.0.0.1", 0))
        port = so.getsockname()[1]
    adresse = f"http://localhost:{port}"
    app = app_bauen(Einstellungen(daten=":memory:", schluessel=SCHLUESSEL, adresse=adresse), monat[0])
    app.middlewares.insert(0, sitzung_aus_kopf)
    app.middlewares.insert(0, netz.halten)
    runner = web.AppRunner(app, shutdown_timeout=1)
    await runner.setup()
    await web.TCPSite(runner, "127.0.0.1", port).start()
    yield adresse, app[ANMELDUNG]
    netz.frei.set()
    await runner.cleanup()


@pytest.mark.parametrize("browser", BROWSER)
async def test_start_bei_haengendem_netz_zeigt_den_vorrat(dienst, netz, browser):
    async with seite(dienst, browser, HANDY, angemeldet=True) as s:
        await vorrat_gefuellt(s)
        await huelle_bereit(s)
        netz.haengt = True
        beginn = time.monotonic()
        await s.goto(dienst[0] + "/", wait_until="commit", timeout=GRENZE * 1000)
        await s.get_by_role("heading", level=1, name=re.compile(HEUTE)).wait_for(timeout=GRENZE * 1000)
        await s.locator("#leiste").filter(has_text=re.compile(OHNE_NETZ)).wait_for(timeout=GRENZE * 1000)
        assert time.monotonic() - beginn < GRENZE
        # Inhalt aus dem Vorrat, nicht nur die leere Hülle
        await s.locator("#app").get_by_text("Sommer").first.wait_for(timeout=GRENZE * 1000)


@pytest.mark.parametrize("browser", ["chromium"])
async def test_antwortet_das_netz_wieder_ist_die_app_wieder_mit_netz(dienst, netz, browser):
    async with seite(dienst, browser, HANDY, angemeldet=True) as s:
        await vorrat_gefuellt(s)
        await huelle_bereit(s)
        netz.haengt = True
        await s.goto(dienst[0] + "/", wait_until="commit", timeout=GRENZE * 1000)
        await s.locator("#leiste").filter(has_text=re.compile(OHNE_NETZ)).wait_for(timeout=GRENZE * 1000)
        netz.haengt = False
        netz.frei.set()
        await s.goto(dienst[0] + "/#/heute")
        await s.reload()
        await s.get_by_role("heading", level=1, name=re.compile(HEUTE)).wait_for()
        await s.wait_for_function("(muster) => !new RegExp(muster).test(document.querySelector('#leiste').innerText)", arg=OHNE_NETZ)
