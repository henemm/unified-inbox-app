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
STARTSEITE = "^(" + "|".join(texte.KATALOGE[sp]["web.nav.eingang"] for sp in ("de", "en")) + ")$"
OHNE_NETZ = "|".join(texte.KATALOGE[sp]["web.hinweis.ohne_netz"].split(" ·")[0] for sp in ("de", "en"))

# Bis die Seite aus Hülle und Vorrat steht: Frist des Workers, Frist des Starts, Frist eines Abrufs ohne Netz, Spielraum.
GRENZE = 15


class Netz:
    """`haengt`: jede Anfrage wartet, bis der Test sie freigibt. `langsam`: jede Anfrage antwortet erst nach so vielen Sekunden
    (ein Dienst, der beschäftigt ist, wie auf der Instanz am 27.12.2026, #435)."""

    def __init__(self):
        self.haengt = False
        self.langsam = 0.0
        self.frei = asyncio.Event()

    @web.middleware
    async def halten(self, anfrage, handler):
        if self.haengt:
            await self.frei.wait()
        if self.langsam:
            await asyncio.sleep(self.langsam)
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
        await s.get_by_role("heading", level=1, name=re.compile(STARTSEITE)).wait_for(timeout=GRENZE * 1000)
        await s.locator("#leiste").filter(has_text=re.compile(OHNE_NETZ)).wait_for(timeout=GRENZE * 1000)
        assert time.monotonic() - beginn < GRENZE
        # Inhalt aus dem Vorrat, nicht nur die leere Hülle
        await s.locator("#app").get_by_text("Sommer").first.wait_for(timeout=GRENZE * 1000)


@pytest.mark.parametrize("browser", BROWSER)
async def test_antwortet_das_netz_wieder_ist_die_app_wieder_mit_netz(dienst, netz, browser):
    async with seite(dienst, browser, HANDY, angemeldet=True) as s:
        await vorrat_gefuellt(s)
        await huelle_bereit(s)
        netz.haengt = True
        await s.goto(dienst[0] + "/", wait_until="commit", timeout=GRENZE * 1000)
        await s.locator("#leiste").filter(has_text=re.compile(OHNE_NETZ)).wait_for(timeout=GRENZE * 1000)
        netz.haengt = False
        netz.frei.set()
        await s.goto(dienst[0] + "/#/eingang")
        await s.reload()
        await s.get_by_role("heading", level=1, name=re.compile(STARTSEITE)).wait_for()
        await s.wait_for_function("(muster) => !new RegExp(muster).test(document.querySelector('#leiste').innerText)", arg=OHNE_NETZ)


def leiste_ohne_netz_weg(s):
    return s.wait_for_function("(muster) => !new RegExp(muster).test(document.querySelector('#leiste').innerText)",
                               arg=OHNE_NETZ, timeout=GRENZE * 1000)


@pytest.mark.parametrize("browser", BROWSER)
async def test_langsamer_dienst_holt_die_app_ohne_neuladen_wieder_ans_netz(dienst, netz, browser):
    """Der Fall des PO (#435): Der Dienst antwortet, aber langsamer als die Frist des Starts. Die App startet ohne Netz aus dem
    Vorrat; kommt die Antwort danach, ist sie wieder am Netz, ohne dass jemand neu lädt oder etwas antippt."""
    async with seite(dienst, browser, HANDY, angemeldet=True) as s:
        await vorrat_gefuellt(s)
        await huelle_bereit(s)
        netz.langsam = 6
        await s.goto(dienst[0] + "/", wait_until="commit", timeout=GRENZE * 1000)
        await s.locator("#leiste").filter(has_text=re.compile(OHNE_NETZ)).wait_for(timeout=GRENZE * 1000)
        await leiste_ohne_netz_weg(s)


@pytest.mark.parametrize("browser", BROWSER)
async def test_ohne_netz_prueft_die_app_im_hintergrund_ob_der_dienst_wieder_antwortet(dienst, netz, browser):
    """Hängt das Netz eine Weile ganz und kommt dann wieder, fragt die App von selbst nach (alle 15 Sekunden, solange die Seite sichtbar ist, Muster aus Gregor)
    und verlässt „Ohne Netz“, ohne Neuladen und ohne das Ereignis `online`, das bei schwachem Netz oft nie kommt."""
    async with seite(dienst, browser, HANDY, angemeldet=True) as s:
        await vorrat_gefuellt(s)
        await huelle_bereit(s)
        netz.haengt = True
        await s.goto(dienst[0] + "/", wait_until="commit", timeout=GRENZE * 1000)
        await s.locator("#leiste").filter(has_text=re.compile(OHNE_NETZ)).wait_for(timeout=GRENZE * 1000)
        await s.wait_for_timeout(12000)  # die hängenden Abrufe sind aufgegeben (Frist 10 s), keiner kann die App mehr zurückholen
        netz.haengt = False
        netz.frei.set()
        await s.wait_for_function("(muster) => !new RegExp(muster).test(document.querySelector('#leiste').innerText)",
                                  arg=OHNE_NETZ, timeout=25000)


@pytest.mark.parametrize("browser", BROWSER)
async def test_zurueck_zur_seite_prueft_sofort(dienst, netz, browser):
    """Kehrt die Person zur Seite zurück (Tab, App vom Home-Bildschirm), prüft die App gleich, nicht erst im Takt."""
    async with seite(dienst, browser, HANDY, angemeldet=True) as s:
        await vorrat_gefuellt(s)
        await huelle_bereit(s)
        netz.haengt = True
        await s.goto(dienst[0] + "/", wait_until="commit", timeout=GRENZE * 1000)
        await s.locator("#leiste").filter(has_text=re.compile(OHNE_NETZ)).wait_for(timeout=GRENZE * 1000)
        await s.wait_for_timeout(12000)
        netz.haengt = False
        netz.frei.set()
        await s.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
        await s.wait_for_function("(muster) => !new RegExp(muster).test(document.querySelector('#leiste').innerText)",
                                  arg=OHNE_NETZ, timeout=5000)



@pytest.mark.parametrize("browser", BROWSER)
async def test_ereignis_online_allein_holt_die_app_nicht_ans_netz(dienst, netz, browser):
    """`online` meldet nur eine Netzschnittstelle, keinen erreichbaren Dienst (Muster aus Gregor): Hängt der Dienst weiter,
    bleibt „Ohne Netz“ stehen; erst seine Antwort hebt es auf."""
    async with seite(dienst, browser, HANDY, angemeldet=True) as s:
        await vorrat_gefuellt(s)
        await huelle_bereit(s)
        netz.haengt = True
        await s.goto(dienst[0] + "/", wait_until="commit", timeout=GRENZE * 1000)
        leiste = s.locator("#leiste").filter(has_text=re.compile(OHNE_NETZ))
        await leiste.wait_for(timeout=GRENZE * 1000)
        await s.evaluate("() => window.dispatchEvent(new Event('online'))")
        await s.wait_for_timeout(1500)
        assert await leiste.is_visible()
        netz.haengt = False
        netz.frei.set()
        await s.evaluate("() => window.dispatchEvent(new Event('online'))")
        await leiste_ohne_netz_weg(s)


@pytest.mark.parametrize("browser", BROWSER)
async def test_abgemeldet_ohne_netz_raeumt_ohne_netz_ab(dienst, netz, browser):
    """Ist die Sitzung abgelaufen, während die App ohne Netz startete, zeigt sie nach der späten Antwort die Anmeldung, ohne
    „Ohne Netz“ darüber und ohne weitere Nachfrage, die die Anmeldung wieder zurücksetzt."""
    async with seite(dienst, browser, HANDY, angemeldet=True) as s:
        await vorrat_gefuellt(s)
        await huelle_bereit(s)
        await s.context.clear_cookies()
        await s.context.set_extra_http_headers({})  # WebKit schickt die Sitzung als Kopfzeile des Kontexts (seite())
        netz.langsam = 6
        await s.goto(dienst[0] + "/", wait_until="commit", timeout=GRENZE * 1000)
        await s.locator("#leiste").filter(has_text=re.compile(OHNE_NETZ)).wait_for(timeout=GRENZE * 1000)
        netz.langsam = 0
        await s.wait_for_function("() => location.hash === '#/anmelden'", timeout=GRENZE * 1000)
        await leiste_ohne_netz_weg(s)
        await s.evaluate("() => { location.hash = '#/erstes-geraet'; }")
        await s.evaluate("() => document.dispatchEvent(new Event('visibilitychange'))")
        await s.wait_for_timeout(1500)
        assert await s.evaluate("() => location.hash") == "#/erstes-geraet"
