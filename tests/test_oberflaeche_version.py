"""Web-App installierbar im echten Browser (docs/specs/feature/web-app-installierbar.md, #55, AC-4 bis AC-7). Alle Daten sind erfunden.

Der Dienst läuft auf einer Kopie der Hülle; für „neue Version“ wird eine Datei verändert und der Dienst neu gestartet."""
import shutil
import socket

import pytest
from aiohttp import web

import beispiel
from inbox import seiten
from inbox.dienst import ANMELDUNG, app_bauen
from inbox.einstellungen import Einstellungen
from test_dienst import SCHLUESSEL
from test_oberflaeche import BROWSER, HANDY, axe_modul, playwright_api, seite, sitzung_aus_kopf, t  # noqa: F401

NEU = "Neue Version bereit"


@pytest.fixture
def monat(speicher):
    return speicher, beispiel.anlegen(speicher)


class Instanz:
    def __init__(self, speicher, ordner):
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            self.port = s.getsockname()[1]
        self.adresse, self.speicher, self.ordner, self.runner, self.app = f"http://localhost:{self.port}", speicher, ordner, None, None

    async def start(self):
        self.app = app_bauen(Einstellungen(daten=":memory:", schluessel=SCHLUESSEL, adresse=self.adresse), self.speicher)
        self.app.middlewares.insert(0, sitzung_aus_kopf)
        self.runner = web.AppRunner(self.app)
        await self.runner.setup()
        await web.TCPSite(self.runner, "127.0.0.1", self.port).start()

    async def neu_starten(self):
        await self.runner.cleanup()
        await self.start()

    def anmeldung(self):
        return self.app[ANMELDUNG]


@pytest.fixture
async def instanz(monat, tmp_path, monkeypatch):
    ordner = tmp_path / "oberflaeche"
    shutil.copytree(seiten.ORDNER, ordner)
    monkeypatch.setattr(seiten, "ORDNER", ordner)
    i = Instanz(monat[0], ordner)
    await i.start()
    yield i
    await i.runner.cleanup()


@pytest.fixture
def dienst(instanz):
    return instanz.adresse, instanz.anmeldung()


def huelle_aendern(instanz):
    css = instanz.ordner / "app.css"
    css.write_text(css.read_text(encoding="utf-8") + "\n/* neue Fassung */\n", encoding="utf-8")


async def bereit(s):
    await s.get_by_role("heading", level=1).wait_for()
    await s.wait_for_function("() => navigator.serviceWorker && navigator.serviceWorker.controller !== undefined", timeout=4000)
    await s.evaluate("() => Promise.race([navigator.serviceWorker.ready, new Promise((_, nein) => setTimeout(() => nein(new Error('kein Worker')), 3000))]).then(() => true)")


async def hinweise(s) -> int:
    return await s.get_by_role("status").filter(has_text=NEU).count()


@pytest.mark.parametrize("browser", BROWSER)
async def test_kein_phantom_hinweis(dienst, browser):  # AC-4
    async with seite(dienst, browser, HANDY, angemeldet=True) as s:
        await bereit(s)
        assert await hinweise(s) == 0  # Erstinstallation
        await s.reload()
        await bereit(s)
        assert await hinweise(s) == 0  # Neuladen mit gleicher Version
        await s.goto(dienst[0] + "/#/einstellungen")
        await s.get_by_role("button", name=t("web.version.pruefen")).click()
        await s.get_by_text("· aktuell").wait_for()
        assert await hinweise(s) == 0  # Prüflauf ohne Änderung


@pytest.mark.parametrize("browser", BROWSER)
async def test_neue_version_hinweis_und_aktualisieren(instanz, dienst, browser):  # AC-5
    async with seite(dienst, browser, HANDY, angemeldet=True) as s:
        await bereit(s)
        huelle_aendern(instanz)
        await instanz.neu_starten()
        await s.goto(dienst[0] + "/#/einstellungen")
        await s.get_by_role("button", name=t("web.version.pruefen")).click()
        await s.get_by_role("status").filter(has_text=NEU).wait_for()
        assert await hinweise(s) == 1
        ladungen = []
        s.on("load", lambda *_: ladungen.append(1))
        await s.get_by_role("button", name=t("web.hinweis.aktualisieren")).first.click()
        await s.wait_for_function("() => !document.body.innerText.includes('Neue Version bereit')")
        await s.wait_for_timeout(500)
        assert len(ladungen) == 1  # genau ein Neuladen
        assert await hinweise(s) == 0


@pytest.mark.parametrize("browser", ["chromium"])
async def test_start_ohne_netz(dienst, browser):  # AC-6
    async with seite(dienst, browser, HANDY, angemeldet=True) as s:
        await bereit(s)
        await s.context.set_offline(True)
        await s.reload()
        await s.get_by_role("heading", level=1).wait_for()
        assert await s.locator("#app").inner_text()
        # Nicht-GET und /api/ (außer Texte) gehen nie durch den Worker-Cache
        antwort = await s.evaluate("""async () => { try { const r = await fetch('/api/stand'); return r.status; } catch (e) { return 'netz'; } }""")
        assert antwort == "netz"


@pytest.mark.parametrize("browser", BROWSER)
async def test_einstellungen_abschnitt_version(dienst, browser):  # AC-7
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad="/#/einstellungen") as s:
        await s.get_by_role("heading", level=2, name=t("web.version.titel")).wait_for()
        await bereit(s)
        assert "· aktuell" in await s.locator(".einstellungen-inhalt").inner_text()
        knopf = s.get_by_role("button", name=t("web.version.pruefen"))
        assert (await knopf.bounding_box())["height"] >= 44
        meta = await s.locator('meta[name="huellenversion"]').get_attribute("content")
        assert t("web.version.stand", ).replace("{v}", meta) in await s.locator(".einstellungen-inhalt").inner_text()


@pytest.mark.parametrize("browser", ["chromium"])
async def test_ohne_worker_nur_version(dienst, browser):  # AC-7
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad="/") as s:
        await s.add_init_script("Object.defineProperty(navigator, 'serviceWorker', {value: undefined})")
        await s.goto(dienst[0] + "/#/einstellungen")
        await s.reload()
        await s.get_by_role("heading", level=2, name=t("web.version.titel")).wait_for()
        assert await s.get_by_role("button", name=t("web.version.pruefen")).count() == 0
        assert "Version " in await s.locator(".einstellungen-inhalt").inner_text()
