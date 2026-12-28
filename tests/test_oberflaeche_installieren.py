"""Hilfe zum Installieren (#481, PWA-24, BED-01/02/09): einmaliger Hinweis für iPhone und Android, Anleitung in den Einstellungen.
Das Gerät wird per Kennung nachgestellt (kein echtes iPhone, kein echtes Android); alle Daten sind erfunden."""
import pytest

import beispiel  # noqa: F401
from test_oberflaeche import BROWSER, HANDY, axe_modul, dienst, playwright_api, seite, t  # noqa: F401
from test_oberflaeche_version import monat  # noqa: F401

IPHONE = "Mozilla/5.0 (iPhone; CPU iPhone OS 27_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/27.0 Mobile/15E148 Safari/604.1"
ANDROID = "Mozilla/5.0 (Linux; Android 16; Pixel 9) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0.0.0 Mobile Safari/537.36"
KARTE = "#installkarte"

# Kennung setzen und die Uhr der Seite von außen vorstellbar machen (der Hinweis wartet nach dem Start einige Sekunden).
def geraet(kennung, standalone=False):
    return f"""Object.defineProperty(navigator, 'userAgent', {{get: () => {kennung!r}}});
      {"Object.defineProperty(navigator, 'standalone', {get: () => true});" if standalone else ''}
      (() => {{ const j = Date.now; window.__vor = 0; Date.now = () => j.call(Date) + window.__vor; }})();"""


async def vorstellen(s, kennung, standalone=False):
    await s.add_init_script(geraet(kennung, standalone))
    await s.reload()
    await s.get_by_role("heading", level=1).wait_for()


async def spaeter(s):
    await s.evaluate("() => { window.__vor = 10000; }")  # der Anlauf nach dem Start ist vorbei


@pytest.mark.parametrize("browser", BROWSER)
async def test_iphone_karte_einmal(dienst, browser):
    async with seite(dienst, browser, HANDY, angemeldet=True) as s:
        await vorstellen(s, IPHONE)
        await spaeter(s)
        karte = s.locator(KARTE)
        await karte.wait_for(state="visible")
        text = await karte.inner_text()
        assert t("web.installieren.titel") in text and t("web.installieren.karte.iphone") in text
        assert await karte.get_by_role("button").count() == 1  # BED-01: höchstens zwei Knöpfe
        await karte.get_by_role("button", name=t("web.installieren.verstanden")).click()
        await karte.wait_for(state="hidden")
        await s.reload()
        await s.get_by_role("heading", level=1).wait_for()
        await spaeter(s)
        await s.wait_for_timeout(2500)
        assert await karte.is_hidden()  # von selbst nur einmal


async def test_einmal_auch_ohne_tipp(dienst):
    async with seite(dienst, "chromium", HANDY, angemeldet=True) as s:
        await vorstellen(s, IPHONE)
        await spaeter(s)
        await s.locator(KARTE).wait_for(state="visible")
        await s.reload()  # nicht weggetippt, nur weitergegangen
        await s.get_by_role("heading", level=1).wait_for()
        await spaeter(s)
        await s.wait_for_timeout(2500)
        assert await s.locator(KARTE).is_hidden()


async def test_android_mit_knopf_des_browsers(dienst):
    async with seite(dienst, "chromium", HANDY, angemeldet=True) as s:
        await vorstellen(s, ANDROID)
        await s.evaluate("""() => { window.__prompt = 0; const e = new Event('beforeinstallprompt', {cancelable: true});
          e.prompt = () => { window.__prompt++; }; e.userChoice = Promise.resolve({outcome: 'accepted'}); window.dispatchEvent(e); }""")
        await spaeter(s)
        karte = s.locator(KARTE)
        await karte.wait_for(state="visible")
        assert t("web.installieren.karte.android_knopf") in await karte.inner_text()
        assert await karte.get_by_role("button").count() == 2
        await karte.get_by_role("button", name=t("web.installieren.knopf"), exact=True).click()
        assert await s.evaluate("() => window.__prompt") == 1
        await karte.wait_for(state="hidden")


async def test_android_ohne_knopf_nennt_den_weg(dienst):
    async with seite(dienst, "chromium", HANDY, angemeldet=True) as s:
        await vorstellen(s, ANDROID)
        await spaeter(s)
        karte = s.locator(KARTE)
        await karte.wait_for(state="visible")
        assert t("web.installieren.karte.android") in await karte.inner_text()
        await karte.get_by_role("button", name=t("web.installieren.verstanden")).click()
        await karte.wait_for(state="hidden")


async def test_nie_zugleich_mit_dem_versionshinweis(dienst):
    async with seite(dienst, "chromium", HANDY, angemeldet=True) as s:
        await vorstellen(s, IPHONE)
        # Eine neue Version wartet: Der Takt der Versionsprüfung blendet die leere Karte sonst wieder aus, darum hält ein Takt sie offen.
        await s.evaluate("() => { window.__halten = setInterval(() => document.getElementById('versionskarte').removeAttribute('hidden'), 50); }")
        await spaeter(s)
        await s.wait_for_timeout(1500)
        assert await s.locator(KARTE).is_hidden()
        await s.evaluate("() => { clearInterval(window.__halten); document.getElementById('versionskarte').setAttribute('hidden', ''); }")
        await s.locator(KARTE).wait_for(state="visible")
        await s.evaluate("() => { window.__halten = setInterval(() => document.getElementById('versionskarte').removeAttribute('hidden'), 50); }")  # sie kommt, während der Tipp steht
        await s.locator(KARTE).wait_for(state="hidden")


async def test_nie_ueber_ungespeicherter_eingabe(dienst):
    async with seite(dienst, "chromium", HANDY, angemeldet=True) as s:
        await vorstellen(s, IPHONE)
        await s.evaluate("""() => { const f = document.createElement('textarea'); f.id = 'probe'; document.body.append(f);
          f.value = 'Entwurf an Frau Beispiel'; f.dispatchEvent(new Event('input', {bubbles: true})); }""")
        await spaeter(s)
        await s.wait_for_timeout(1500)
        assert await s.locator(KARTE).is_hidden()
        await s.evaluate("() => document.getElementById('probe').remove()")
        await s.locator(KARTE).wait_for(state="visible")


async def test_nicht_in_der_installierten_app(dienst):
    async with seite(dienst, "chromium", HANDY, angemeldet=True, pfad="/#/einstellungen") as s:
        await vorstellen(s, IPHONE, standalone=True)
        await spaeter(s)
        await s.get_by_role("heading", level=2, name=t("web.setup.app")).wait_for()
        await s.wait_for_timeout(2500)
        assert await s.locator(KARTE).is_hidden()
        assert await s.locator('[data-setup="installieren"]').is_hidden()  # die Zeile entfällt in der installierten App


async def test_nicht_am_rechner_von_selbst(dienst):
    async with seite(dienst, "chromium", HANDY, angemeldet=True) as s:
        await s.get_by_role("heading", level=1).wait_for()
        await spaeter(s)
        await s.wait_for_timeout(2500)
        assert await s.locator(KARTE).is_hidden()


@pytest.mark.parametrize("kennung,art,schritte", [(IPHONE, "iphone", 4), (ANDROID, "android", 3)])
async def test_anleitung_in_setup(dienst, kennung, art, schritte):
    async with seite(dienst, "chromium", HANDY, angemeldet=True, pfad="/#/einstellungen") as s:
        await vorstellen(s, kennung)
        zeile = s.locator('[data-setup="installieren"]')
        await zeile.wait_for(state="visible")
        assert t("web.setup.installieren") in await zeile.inner_text()  # „Mit Symbol auf dem Startbildschirm“
        await zeile.click()
        await s.get_by_role("heading", level=1, name=t("web.installieren.titel"), exact=True).wait_for()
        liste = s.locator(".install-schritte li")
        assert await liste.count() == schritte
        assert await liste.first.inner_text() == t(f"web.installieren.{art}.1")


async def test_anleitung_am_rechner_ohne_schritte(dienst):
    async with seite(dienst, "chromium", HANDY, angemeldet=True, pfad="/#/einstellungen/installieren") as s:
        await s.get_by_role("heading", level=1, name=t("web.installieren.titel"), exact=True).wait_for()
        assert await s.locator(".install-schritte").count() == 0
        assert t("web.installieren.sonst") in await s.locator("main").inner_text()
