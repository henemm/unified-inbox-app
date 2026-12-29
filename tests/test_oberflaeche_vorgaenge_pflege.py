"""Vorgänge pflegen im echten Browser (#335, Teil von #296; freigegebener Entwurf A): Vorschlagskarte, Menü, Rückfrage.
Alle Daten sind erfunden."""
import os
from datetime import date, timedelta

import pytest

import beispiel
from test_oberflaeche import BROWSER, HANDY, RECHNER, axe_modul, dienst, seite, t  # noqa: F401 – dienst ist eine Fixture
from test_wissen_extrakte import _sichtbar


@pytest.fixture
def monat(speicher):
    tag = date.today() - timedelta(days=27)
    nummern = beispiel.anlegen(speicher, (tag - timedelta(days=tag.weekday())).isoformat())
    return speicher, nummern


@pytest.fixture
def feier(monat):
    """Zwei Vorgänge zum selben Thema mit je zwei Auszügen und Akte, ein dritter, und ein Vorschlag für die ersten beiden."""
    speicher, _ = monat
    n = _sichtbar(speicher, 6)
    ziel = speicher.vorgang_anlegen("Omas 70.", n[:2])["id"]
    quelle = speicher.vorgang_anlegen("Omas 70. – Geschenk", n[2:4])["id"]
    dritter = speicher.vorgang_anlegen("Lindenhof", n[4:6])["id"]
    for nummer, v, text in ((n[0], ziel, "Feier am Sonntag."), (n[1], ziel, "Torte bestellen."), (n[2], quelle, "Gutschein fehlt noch."),
                            (n[3], quelle, "Buchladen hat ihn."), (n[4], dritter, "Baubesprechung Do 10:00.")):
        speicher.extrakt_setzen(nummer, text, vorgang=v)
    speicher.akte_schreiben("vorgang", ziel, "Offen: Uhrzeit.\nAm Zug: **Du:** Torte bestellen.", n[:2])
    speicher.vorgang_vorschlagen(ziel, quelle, "Beide betreffen dieselbe Feier.", [n[0], n[2]])
    return speicher, ziel, quelle, dritter


async def _bild(s, name, browser):
    if os.environ.get("VORGAENGE_BILDER") and browser == BROWSER[0]:
        await s.screenshot(path=os.path.join(os.environ["VORGAENGE_BILDER"], name + ".png"))


def _namen(speicher):
    return sorted(v["name"] for v in speicher.vorgaenge())


@pytest.mark.parametrize("browser", BROWSER)
async def test_karte_fragt_nach_und_legt_erst_nach_dem_tipp_zusammen(dienst, feier, browser):
    speicher, ziel, quelle, _ = feier
    async with seite(dienst, browser, RECHNER, angemeldet=True, pfad="/#/vorgaenge") as s:
        karte = s.locator(".karte.vorschlag")
        await karte.wait_for()
        text = await karte.inner_text()
        assert "Omas 70. – Geschenk" in text and "Beide betreffen dieselbe Feier." in text
        assert await karte.locator("a.beleg").count() == 2
        await s.locator('[data-abschnitt="stand"]').wait_for()
        await _bild(s, "pflege-karte", browser)
        await karte.get_by_role("button", name=t("web.vorgaenge.zusammenlegen")).click()
        blatt = s.locator("dialog.pflege-blatt")
        rueckfrage = await blatt.inner_text()
        assert "„Omas 70. – Geschenk“ geht in „Omas 70.“ auf." in rueckfrage and "4 Nachrichten" in rueckfrage
        assert t("web.vorgaenge.folge_name") in rueckfrage
        assert await blatt.locator("input").input_value() == "Omas 70."
        await _bild(s, "pflege-rueckfrage", browser)
        await blatt.get_by_role("button", name=t("web.antwort.abbrechen")).click()
        assert len(speicher.vorgaenge()) == 3  # erst die Bestätigung legt zusammen
        await karte.get_by_role("button", name=t("web.vorgaenge.zusammenlegen")).click()
        await s.locator("dialog.pflege-blatt").get_by_role("button", name=t("web.vorgaenge.zusammenlegen")).click()
        await s.wait_for_function("() => !document.querySelector('.karte.vorschlag') && !document.querySelector('dialog')")
        await s.wait_for_function("() => document.querySelectorAll('[data-abschnitt=zeitleiste] li').length === 4")
        assert await s.locator(".vorgang-liste li").count() == 2 and s.url.endswith(f"#/vorgaenge/{ziel}")
        assert _namen(speicher) == ["Lindenhof", "Omas 70."]


@pytest.mark.parametrize("browser", BROWSER)
async def test_getrennt_lassen_nimmt_die_karte_weg(dienst, feier, browser):
    speicher = feier[0]
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad="/#/vorgaenge") as s:
        await s.locator(".karte.vorschlag").wait_for()
        await _bild(s, "pflege-handy", browser)
        await s.get_by_role("button", name=t("web.vorgaenge.getrennt")).click()
        await s.locator(".karte.vorschlag").wait_for(state="detached")
        assert speicher.vorgang_vorschlaege() == [] and len(speicher.vorgaenge()) == 3
        assert not await s.locator(".detail").is_visible()  # am Handy bleibt die Liste stehen


@pytest.mark.parametrize("browser", BROWSER)
async def test_menue_umbenennen_mit_fehlermeldung_und_zusammenlegen_mit_auswahl(dienst, feier, browser):
    speicher, ziel, quelle, dritter = feier
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad=f"/#/vorgaenge/{dritter}") as s:
        menue = s.locator(".vorgang-kopf details.mehr")
        await menue.locator("summary").click()
        await _bild(s, "pflege-menue", browser)
        await s.get_by_role("button", name=t("web.vorgaenge.umbenennen")).click()
        blatt = s.locator("dialog.pflege-blatt")
        await blatt.locator("input").fill("Omas 70.")
        await blatt.get_by_role("button", name=t("web.vorgaenge.speichern")).click()
        await blatt.get_by_text(t("fehler.vorgang_vorhanden")).wait_for()
        await blatt.locator("input").fill("Umbau Lindenhof")
        await blatt.locator("input").press("Enter")
        await s.get_by_role("heading", name="Umbau Lindenhof").wait_for()
        await menue.locator("summary").click()
        await s.get_by_role("button", name=t("web.vorgaenge.mit_anderem")).click()
        await blatt.locator("select").select_option(str(quelle))
        assert "„Omas 70. – Geschenk“ geht in „Umbau Lindenhof“ auf." in await blatt.inner_text()
        await _bild(s, "pflege-auswahl", browser)
        await blatt.get_by_role("button", name=t("web.vorgaenge.zusammenlegen")).click()
        await s.wait_for_function("() => document.querySelectorAll('[data-abschnitt=zeitleiste] li').length === 4")
        assert _namen(speicher) == ["Omas 70.", "Umbau Lindenhof"] and s.url.endswith(f"#/vorgaenge/{dritter}")


async def test_barrierefrei_mit_karte_menue_und_rueckfrage(dienst, feier):
    for farben in ("light", "dark"):
        async with seite(dienst, "chromium", RECHNER, angemeldet=True, farben=farben, pfad="/#/vorgaenge") as s:
            await s.locator('[data-abschnitt="stand"]').wait_for()
            await s.locator(".vorgang-kopf details.mehr summary").click()
            for schritt in ("menue", "rueckfrage"):
                if schritt == "rueckfrage":
                    await s.get_by_role("button", name=t("web.vorgaenge.mit_anderem")).click()
                    await s.locator("dialog.pflege-blatt").wait_for()
                ergebnis = await axe_modul.Axe().run(s)
                assert ergebnis.response["violations"] == [], ergebnis.generate_report()


@pytest.mark.parametrize("browser", BROWSER)
async def test_zweimal_enter_legt_nicht_zusammen_und_zurueck_schliesst_das_blatt(dienst, feier, browser):
    speicher = feier[0]
    async with seite(dienst, browser, RECHNER, angemeldet=True, pfad="/#/eingang") as s:
        await s.get_by_role("navigation").get_by_role("link", name=t("web.nav.vorgaenge")).click()
        knopf = s.locator(".karte.vorschlag").get_by_role("button", name=t("web.vorgaenge.zusammenlegen"))
        await knopf.press("Enter")
        await s.keyboard.press("Enter")  # steht auf „Abbrechen“
        await s.locator("dialog").wait_for(state="detached")
        await knopf.click()
        await s.locator("dialog input").press("Enter")
        assert await s.locator("dialog").count() == 1 and len(speicher.vorgaenge()) == 3
        await s.go_back()
        await s.locator("dialog").wait_for(state="detached")
        assert len(speicher.vorgaenge()) == 3


@pytest.mark.parametrize("browser", BROWSER)
async def test_menue_schliesst_daneben_und_der_fokus_bleibt_nach_dem_speichern(dienst, feier, browser):
    dritter = feier[3]
    async with seite(dienst, browser, RECHNER, angemeldet=True, pfad=f"/#/vorgaenge/{dritter}") as s:
        menue = s.locator(".vorgang-kopf details.mehr")
        await menue.locator("summary").click()
        await s.locator('.vorgaenge-seite .eingang-seite h1').click()
        await s.wait_for_function("() => !document.querySelector('.vorgang-kopf details.mehr').open")
        await menue.locator("summary").click()
        await s.locator('.vorgaenge-seite .leise').first.click()
        await s.keyboard.press("Escape")
        await s.wait_for_function("() => !document.querySelector('.vorgang-kopf details.mehr').open")
        await menue.locator("summary").click()
        await s.get_by_role("button", name=t("web.vorgaenge.umbenennen")).click()
        await s.locator("dialog input").fill("Umbau")
        await s.locator("dialog input").press("Enter")
        await s.locator("dialog").wait_for(state="detached")
        await s.wait_for_function("() => document.activeElement?.matches('.detail h1') && document.activeElement.textContent === 'Umbau'")


async def test_aufgegangener_vorgang_zeigt_am_handy_die_liste_mit_meldung(dienst, feier):
    speicher, ziel, quelle, _ = feier
    speicher.vorgaenge_zusammenlegen(ziel, quelle)
    async with seite(dienst, "chromium", HANDY, angemeldet=True, pfad=f"/#/vorgaenge/{quelle}") as s:
        await s.get_by_text(t("web.vorgaenge.fehler")).wait_for()
        assert await s.locator(".vorgang-liste li").first.is_visible()
