"""„Ruhen lassen bis …“ (#641): Die Datumswahl steht in normaler Größe unter den Knöpfen, mit „Ruhen lassen“ und „Abbrechen“; die
übrigen Knöpfe behalten ihre Form. Echter Browser, Rechner und Handy. Alle Daten sind erfunden."""
import os
from datetime import date, timedelta

import pytest

from test_oberflaeche import BROWSER, HANDY, RECHNER, dienst, seite, t  # noqa: F401 – dienst ist eine Fixture
from test_oberflaeche_vorgaenge_zustand import monat, zustaende  # noqa: F401

BILDER = os.environ.get("VORGAENGE_BILDER")


@pytest.mark.parametrize("groesse", [RECHNER, HANDY], ids=["rechner", "handy"])
@pytest.mark.parametrize("browser", BROWSER)
async def test_datumswahl_in_normaler_groesse(dienst, zustaende, browser, groesse):
    speicher, v, _ = zustaende
    nummer = v["Büroumbau Nordlicht"]
    async with seite(dienst, browser, groesse, angemeldet=True, pfad=f"/#/vorgaenge/{nummer}") as s:
        karte = s.locator('[data-abschnitt="naechster"]')
        entwurf = karte.get_by_role("link", name=t("web.vorgaenge.entwurf_ansehen"))
        ruhen = karte.get_by_role("button", name=t("web.vorgaenge.ruhen_bis"))
        await entwurf.wait_for()
        vorher = await entwurf.bounding_box()
        await ruhen.click()
        feld = karte.locator("input[type=date]")
        if BILDER and browser == BROWSER[0]:
            await s.screenshot(path=os.path.join(BILDER, f"ruhen-{groesse['width']}.png"))
        nachher, datum = await entwurf.bounding_box(), await feld.bounding_box()
        assert (nachher["width"], nachher["height"]) == pytest.approx((vorher["width"], vorher["height"]), abs=1)
        assert datum["height"] <= 60 and 120 <= datum["width"] <= 300, datum
        ja = karte.get_by_role("button", name=t("web.vorgaenge.ruhen_ja"), exact=True)
        nein = karte.get_by_role("button", name=t("web.vorgaenge.ruhen_nein"))
        assert await ja.is_visible() and await nein.is_visible()

        await nein.click()  # Abbrechen: die Wahl ist weg, nichts gespeichert
        assert await feld.count() == 0 and speicher.vorgang_zustand(nummer)["zustand"] == "du"

        await ruhen.click()
        await ja.click()  # ohne Datum geschieht nichts
        assert await feld.count() == 1 and speicher.vorgang_zustand(nummer)["zustand"] == "du"
        bis = (date.today() + timedelta(days=9)).isoformat()
        await feld.fill(bis)
        await s.wait_for_timeout(300)  # das Datum allein speichert noch nicht (am iPhone meldet das Rad jede Drehung)
        assert speicher.vorgang_zustand(nummer)["zustand"] == "du"
        await ja.click()
        await s.wait_for_function("() => document.querySelector('.zustand-kopf .marke')?.classList.contains('zustand-ruht')")
        z = speicher.vorgang_zustand(nummer)
        assert (z["zustand"], z["bis"]) == ("ruht", bis)


@pytest.mark.parametrize("browser", BROWSER)
async def test_datumswahl_unter_zustand_aendern(dienst, zustaende, browser):
    speicher, v, _ = zustaende
    nummer = v["Büroumbau Nordlicht"]
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad=f"/#/vorgaenge/{nummer}") as s:
        await s.locator(".zustand-menue summary").click()
        erledigt = s.locator(".zustand-wahl").get_by_role("button", name=t("web.vorgaenge.erledigt"))
        vorher = await erledigt.bounding_box()
        await s.locator('.zustand-wahl button[data-zustand="ruht"]').click()
        nachher = await erledigt.bounding_box()
        assert (nachher["width"], nachher["height"]) == pytest.approx((vorher["width"], vorher["height"]), abs=1)
        menue = s.locator(".zustand-menue")
        assert (await menue.locator("input[type=date]").bounding_box())["height"] <= 60
        await menue.locator("input[type=date]").fill((date.today() + timedelta(days=5)).isoformat())
        await menue.get_by_role("button", name=t("web.vorgaenge.ruhen_ja"), exact=True).click()
        await s.wait_for_function("() => document.querySelector('.zustand-kopf .marke')?.classList.contains('zustand-ruht')")
        assert speicher.vorgang_zustand(nummer)["zustand"] == "ruht"
