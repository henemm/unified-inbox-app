"""Keine Sammelzeile für Rundschreiben (#716), Abhaken für jede Unterhaltung und der Bereich „Erledigt“ (Issue #448)
in drei Browsern. Alle Daten sind erfunden (Beispielmonat)."""
import pytest

from test_oberflaeche import BROWSER, HANDY, RECHNER, dienst, seite, t  # noqa: F401 – dienst ist eine Fixture
from test_oberflaeche_eingang import eingang, monat  # noqa: F401 – monat ist eine Fixture



def zeilen_von(s, u):
    return s.locator(f'.bereiche a.zeile[href="#/unterhaltung/{u["id"]}"]')


@pytest.mark.parametrize("browser", BROWSER)
@pytest.mark.parametrize("ansicht", ["neueste", "dringlichkeit"])
async def test_keine_sammelzeile_fuer_rundschreiben_und_meldungen(dienst, monat, browser, ansicht):  # #716
    speicher, _ = monat
    geschuetzt = speicher._inbox_geschuetzt()
    b = speicher.bereiche(anzahl=200)
    automatisch = [u for u in b["rundschreiben"]["unterhaltungen"] + b["meldungen"]["nichts_zu_tun"] if u["id"] not in geschuetzt]
    assert len(automatisch) >= 3
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad="/#/eingang", ansicht=ansicht) as s:
        await eingang(s)
        for u in automatisch:
            assert await zeilen_von(s, u).count() == 0
        assert await s.locator('.bereiche button.sammel[data-bereich="sammel"]').count() == 0


@pytest.mark.parametrize("browser", BROWSER)
async def test_erledigt_bereich_zeigt_abgehaktes_und_zurueckholen_bringt_es_nach_oben(dienst, monat, browser):
    speicher, _ = monat
    u = speicher.bereiche(anzahl=200)["ordnung"]["neueste"]["unterhaltungen"][0]  # eine persönliche Unterhaltung oben
    speicher.handgriff("erledigt", u["id"])
    async with seite(dienst, browser, RECHNER, angemeldet=True, pfad="/#/eingang", ansicht="neueste") as s:
        await eingang(s)
        assert await zeilen_von(s, u).count() == 0  # nicht mehr oben
        zeile = s.locator('.bereiche button.sammel[data-bereich="erledigt"]')
        assert t("web.eingang.gruppe_erledigt") in await zeile.inner_text()
        await zeile.click()
        await s.locator(".bereich-titel").wait_for()
        assert t("web.eingang.erledigt_erklaerung") in await s.locator(".bereiche").inner_text()
        await s.locator('.bereiche li[data-unterhaltung] button[data-art="zurueckholen"]').first.click()
        await s.wait_for_function("() => !document.querySelector('.bereiche li[data-unterhaltung]')")
        assert speicher.unterhaltung(u["id"])["erledigt"] is False
        assert t("web.eingang.erledigt_leer") in await s.locator(".bereiche").inner_text()
