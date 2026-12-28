"""Weg zum Code beim Anmelden und Anleitung „Claude verbinden“ in Setup (docs/specs/fast/anmelde-code-claude-verbinden.md,
Issue #100), im echten Browser (Chromium, Firefox, WebKit). Alle Daten sind erfunden."""
import json
import re
from pathlib import Path

import pytest

from inbox import texte
from inbox.dienst import app_bauen
from inbox.einstellungen import Einstellungen
from test_dienst import MIT, SCHLUESSEL
from test_oberflaeche import BROWSER, HANDY, axe_modul, dienst, seite, t, ueberschrift  # noqa: F401 – dienst ist eine Fixture

APP_JS = Path(texte.__file__).parent / "oberflaeche" / "app.js"
SCHRITTE = [f"web.einstellungen.schritt_{n}" for n in range(1, 6)]
NEUE_TEXTE = ["web.anmelden.code", "web.erstes.satz", "web.einstellungen.verbinden", "web.einstellungen.anleitung", *SCHRITTE,
              "web.einstellungen.kopieren", "web.einstellungen.kopiert", "web.einstellungen.ohne_adresse"]

# Zwischenablage ersetzen: erfolgreich (merkt sich den Text) oder verweigert. So gleich in allen drei Browsern.
ABLAGE = """(gelingt) => {
  window.__ablage = null;
  Object.defineProperty(navigator, 'clipboard', { configurable: true, value: {
    writeText: (text) => gelingt ? (window.__ablage = text, Promise.resolve()) : Promise.reject(new Error('verweigert')) } });
}"""


async def anleitung_oeffnen(s):
    knopf = s.get_by_role("button", name=t("web.einstellungen.verbinden"), exact=True)
    await knopf.wait_for()
    await knopf.click()
    await s.get_by_text(t("web.einstellungen.anleitung")).wait_for()
    return knopf


# ---- AC-1: „Ich habe einen Code“ ------------------------------------------------------------------------------------

@pytest.mark.parametrize("browser", BROWSER)
async def test_link_ich_habe_einen_code(dienst, browser):
    async with seite(dienst, browser) as s:
        assert await ueberschrift(s) == t("web.anmelden.titel")
        link = s.get_by_role("link", name=t("web.anmelden.code"))
        assert await link.get_attribute("href") == "#/erstes-geraet"
        assert (await link.bounding_box())["height"] >= 44
        await link.click()
        await s.get_by_role("heading", level=1, name=t("web.erstes.titel")).wait_for()
    async with seite(dienst, browser) as s:  # per Tastatur erreichbar
        await ueberschrift(s)
        taste = "Alt+Tab" if browser == "webkit" else "Tab"  # Safari erreicht Links wie unter macOS üblich mit ⌥-Tab
        for _ in range(6):
            await s.keyboard.press(taste)
            if await s.evaluate("() => document.activeElement.textContent") == t("web.anmelden.code"):
                break
        else:
            pytest.fail("Link per Tab nicht erreichbar")
        await s.keyboard.press("Enter")
        await s.get_by_role("heading", level=1, name=t("web.erstes.titel")).wait_for()


# ---- AC-2: beide Wege zum Code ------------------------------------------------------------------------------------

def test_satz_mit_beiden_wegen_in_beiden_sprachen():
    de, en = t("web.erstes.satz"), t("web.erstes.satz", "en")
    assert "Server" in de and "Setup › Geräte › Gerät hinzufügen" in de
    assert "server" in en and "Setup › Devices › Add device" in en
    assert t("web.einstellungen.geraete") in de and t("web.einstellungen.geraet_hinzufuegen") in de
    assert t("web.einstellungen.geraete", "en") in en and t("web.einstellungen.geraet_hinzufuegen", "en") in en


@pytest.mark.parametrize("browser", BROWSER)
async def test_satz_auf_erstes_geraet(dienst, browser):
    async with seite(dienst, browser, pfad="/#/erstes-geraet") as s:
        await ueberschrift(s)
        assert await s.get_by_text(t("web.erstes.satz")).is_visible()
        englisch = await s.evaluate("async () => (await (await fetch('/api/texte', {headers: {'Accept-Language': 'en'}})).json())")
        assert t("web.erstes.satz", "en") in json.dumps(englisch, ensure_ascii=False)


# ---- AC-3: „Claude verbinden“ immer da, auf- und zuklappen ---------------------------------------------------------

@pytest.mark.parametrize("browser", BROWSER)
@pytest.mark.parametrize("mit_zugang", [False, True])
async def test_claude_verbinden_immer_da_und_klappt(dienst, monat, browser, mit_zugang):
    speicher, _ = monat
    if mit_zugang:
        speicher.zugang_anlegen("claude_app", "Claude-App")
    async with seite(dienst, browser, angemeldet=True, pfad="/#/einstellungen/zugaenge") as s:
        await s.get_by_role("heading", level=1, name=t("web.einstellungen.zugaenge")).wait_for()
        knopf = s.get_by_role("button", name=t("web.einstellungen.verbinden"), exact=True)
        assert await knopf.get_attribute("aria-expanded") == "false"
        assert not await s.get_by_text(t("web.einstellungen.anleitung")).is_visible()
        await knopf.click()
        assert await knopf.get_attribute("aria-expanded") == "true"
        assert await s.get_by_text(t("web.einstellungen.anleitung")).is_visible()
        await knopf.click()
        assert await knopf.get_attribute("aria-expanded") == "false"
        assert not await s.get_by_text(t("web.einstellungen.anleitung")).is_visible()


# ---- AC-4: fünf Schritte, Adresse aus den Einstellungen ------------------------------------------------------------

@pytest.mark.parametrize("browser", BROWSER)
async def test_fuenf_schritte_mit_adresse(dienst, monat, browser):
    adresse, _ = dienst
    async with seite(dienst, browser, angemeldet=True, pfad="/#/einstellungen/zugaenge") as s:
        await anleitung_oeffnen(s)
        schritte = s.locator("ol.anleitung > li")
        assert await schritte.count() == 5
        for n, schluessel in enumerate(SCHRITTE):
            assert t(schluessel) in await schritte.nth(n).inner_text()
        assert (await schritte.nth(1).locator("code").inner_text()).strip() == adresse + "/mcp"
        assert await schritte.nth(1).get_by_role("button", name=t("web.einstellungen.kopieren")).is_visible()


@pytest.mark.parametrize("browser", BROWSER)
async def test_ohne_adresse_satz_statt_adresse(dienst, monat, browser):
    async with seite(dienst, browser, angemeldet=True, pfad="/", worker=False) as s:
        async def ohne(route):
            antwort = await route.fetch()
            daten = await antwort.json()
            await route.fulfill(response=antwort, json={**daten, "adresse": ""})
        await s.route("**/api/zugaenge", ohne)
        await s.goto(dienst[0] + "/#/einstellungen/zugaenge")
        await anleitung_oeffnen(s)
        zwei = s.locator("ol.anleitung > li").nth(1)
        assert t("web.einstellungen.ohne_adresse") in await zwei.inner_text()
        assert await zwei.locator("code").count() == 0
        assert await zwei.get_by_role("button", name=t("web.einstellungen.kopieren")).count() == 0


async def test_dienst_liefert_adresse(aiohttp_client, monat):
    speicher, _ = monat
    for eingestellt in ("https://inbox.example.org", ""):
        client = await aiohttp_client(app_bauen(Einstellungen(daten=":memory:", schluessel=SCHLUESSEL, adresse=eingestellt), speicher))
        antwort = await (await client.get("/api/zugaenge", headers=MIT)).json()
        assert antwort["adresse"] == eingestellt and "zugaenge" in antwort


def test_keine_adresse_im_repo():
    # Kein Host einer Instanz im Quelltext; öffentliche Konstanten: W3C-Namensraum und LinkedIn-Nachrichten (#366).
    quelle = APP_JS.read_text(encoding="utf-8").replace("https://www.linkedin.com/messaging/", "")
    assert not re.search(r"https?://(?!www\.w3\.org)[\w-]+\.", quelle)
    for sprache in ("de", "en"):
        for schluessel in NEUE_TEXTE:
            assert not re.search(r"https?://|\.org|\.de/|/mcp", texte.KATALOGE[sprache][schluessel]), schluessel


# ---- AC-5: Kopieren ------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("browser", BROWSER)
async def test_kopieren_legt_adresse_ab(dienst, monat, browser):
    adresse, _ = dienst
    async with seite(dienst, browser, angemeldet=True, pfad="/#/einstellungen/zugaenge") as s:
        await anleitung_oeffnen(s)
        await s.evaluate(ABLAGE, True)
        zwei = s.locator("ol.anleitung > li").nth(1)
        await zwei.get_by_role("button", name=t("web.einstellungen.kopieren")).click()
        zeile = zwei.get_by_role("status")
        await zeile.get_by_text(t("web.einstellungen.kopiert")).wait_for()
        assert await s.evaluate("() => window.__ablage") == adresse + "/mcp"
        assert t("web.fehler") not in await zwei.inner_text()


@pytest.mark.parametrize("browser", BROWSER)
async def test_kopieren_misslingt_fehlertext(dienst, monat, browser):
    adresse, _ = dienst
    async with seite(dienst, browser, angemeldet=True, pfad="/#/einstellungen/zugaenge") as s:
        await anleitung_oeffnen(s)
        await s.evaluate(ABLAGE, False)
        zwei = s.locator("ol.anleitung > li").nth(1)
        await zwei.get_by_role("button", name=t("web.einstellungen.kopieren")).click()
        await zwei.get_by_text(t("web.fehler")).wait_for()
        assert t("web.einstellungen.kopiert") not in await zwei.inner_text()
        assert await zwei.locator("code").evaluate("e => getComputedStyle(e).userSelect") != "none"
        assert (await zwei.locator("code").inner_text()).strip() == adresse + "/mcp"


# ---- AC-6: Katalog, axe, 390 px ------------------------------------------------------------------------------------

def test_neue_texte_in_beiden_katalogen():
    for schluessel in NEUE_TEXTE:
        assert texte.KATALOGE["de"][schluessel].strip() and texte.KATALOGE["en"][schluessel].strip(), schluessel
    assert t("web.anmelden.code") == "Ich habe einen Code"
    assert t("web.einstellungen.verbinden") == "Claude verbinden"
    assert t("web.einstellungen.kopiert") == "Kopiert."


PRUEFEN = """() => {
  const f = [], de = document.documentElement;
  if (de.scrollWidth > de.clientWidth) f.push('seitwärts rollbar');
  for (const e of document.querySelectorAll('a, button')) {
    const r = e.getBoundingClientRect();
    if (r.width && r.height < 44) f.push('zu niedrig: ' + e.textContent.trim() + ' ' + r.height);
  }
  return f;
}"""


@pytest.mark.parametrize("browser", BROWSER)
@pytest.mark.parametrize("farben", ["light", "dark"])
async def test_masse_und_barrierefreiheit(dienst, monat, browser, farben):
    async with seite(dienst, browser, HANDY, farben=farben) as s:
        await s.get_by_role("link", name=t("web.anmelden.code")).wait_for()
        assert not await s.evaluate(PRUEFEN)
        assert not [(v["id"], v["help"]) for v in (await axe_modul.Axe().run(s)).response["violations"]]
    async with seite(dienst, browser, HANDY, angemeldet=True, farben=farben, pfad="/#/einstellungen/zugaenge") as s:
        await anleitung_oeffnen(s)
        await s.evaluate(ABLAGE, True)
        await s.get_by_role("button", name=t("web.einstellungen.kopieren")).click()
        await s.get_by_text(t("web.einstellungen.kopiert")).wait_for()
        assert not await s.evaluate(PRUEFEN)
        assert not [(v["id"], v["help"]) for v in (await axe_modul.Axe().run(s)).response["violations"]]
