"""Umbau Schritt 8 (#572): Tipp auf „N Belege“ öffnet das Blatt „Worauf sich der Stand stützt“; „Original“ ersetzt den Inhalt im selben Blatt, mit
Rückweg „‹ Belege“ und dem Knopf „In der Unterhaltung öffnen“. Am Handy ein Blatt von unten, am Rechner ein Fenster in der Mitte. Den Satz von Claude
je Beleg zeigt das Blatt nur, wo es ihn gibt (#597). Alle Daten sind erfunden."""
import os

import pytest

from test_oberflaeche import BROWSER, HANDY, RECHNER, axe_modul, dienst, seite, t  # noqa: F401 – dienst ist eine Fixture
from test_vorgaenge_web import _aufbau


@pytest.fixture
def vorgang(monat):
    speicher, _ = monat
    _, _, v, _ = _aufbau(speicher)
    ids = []
    for u in speicher.unterhaltungen(anzahl=200, fuer_claude=True)["unterhaltungen"]:
        ids += [m["id"] for m in speicher.nachrichten(u["id"], anzahl=200, fuer_claude=True)["nachrichten"]]
        if len(ids) >= 7:
            break
    ids = ids[:7]
    assert len(ids) == 7
    speicher.akte_schreiben("vorgang", v, "Stand: Angebot liegt vor [%d]." % ids[0], ids)
    return speicher, v, ids


@pytest.mark.parametrize("browser", BROWSER)
@pytest.mark.parametrize("groesse", [RECHNER, HANDY])
async def test_belege_blatt_original_und_rueckweg(dienst, vorgang, browser, groesse):
    speicher, v, ids = vorgang
    async with seite(dienst, browser, groesse, angemeldet=True, pfad=f"/#/vorgaenge/{v}") as s:
        stand = s.locator('[data-abschnitt="stand"]')
        await stand.locator(".stand-belege").wait_for()
        assert await stand.locator("button.stand-belege").count() == 1, "„N Belege“ ist ein Knopf"
        await stand.locator("button.stand-belege").click()
        blatt = s.locator("dialog.belege-blatt[open]")
        await blatt.wait_for()
        assert await s.locator("dialog[open]").count() == 1
        assert t("web.stuetzt.titel") in await blatt.locator("h2").inner_text()
        assert "7" in await blatt.locator(".belege-unter").inner_text()
        zeilen = blatt.locator("li.beleg-zeile")
        assert await zeilen.count() == 5, "zuerst fünf, die älteren auf Wunsch"
        erste = zeilen.first
        assert await erste.locator(".kanal-zeichen, svg, img").count() >= 1 and await erste.locator("time").count() == 1
        assert await erste.get_by_role("button", name=t("web.stuetzt.original"), exact=True).count() == 1
        assert "✦" not in await blatt.inner_text(), "kein Satz von Claude, kein Platzhalter (#597)"
        await blatt.get_by_role("button", name=t("web.stuetzt.aelter").replace("{n}", "2")).click()
        assert await zeilen.count() == 7
        assert await s.evaluate("() => document.documentElement.scrollWidth <= innerWidth")
        if os.environ.get("VORGAENGE_BILDER") and browser == BROWSER[0]:
            await s.screenshot(path=os.path.join(os.environ["VORGAENGE_BILDER"], f"belege-{groesse['width']}.png"))
        if groesse is HANDY:
            kasten = await blatt.bounding_box()
            assert kasten["y"] + kasten["height"] >= groesse["height"] - 2 and kasten["width"] >= groesse["width"] - 2, "Blatt von unten"
        # Original im selben Blatt
        await zeilen.first.get_by_role("button", name=t("web.stuetzt.original"), exact=True).click()
        assert await s.locator("dialog[open]").count() == 1, "nie zwei Blätter übereinander"
        assert await blatt.locator("li.beleg-zeile").count() == 0
        assert await blatt.locator(".original-text").inner_text()
        assert t("web.stuetzt.zurueck") in await blatt.inner_text()
        assert "✦" not in await blatt.inner_text()
        if os.environ.get("VORGAENGE_BILDER") and browser == BROWSER[0]:
            await s.screenshot(path=os.path.join(os.environ["VORGAENGE_BILDER"], f"original-{groesse['width']}.png"))
        await blatt.get_by_role("button", name=t("web.stuetzt.zurueck"), exact=True).click()
        assert await blatt.locator("li.beleg-zeile").count() >= 5
        await zeilen.first.get_by_role("button", name=t("web.stuetzt.original"), exact=True).click()
        await blatt.get_by_role("link", name=t("web.stuetzt.oeffnen"), exact=True).click()
        await s.locator("dialog[open]").wait_for(state="detached")
        assert s.url.split("#", 1)[1].startswith("/unterhaltung/")


@pytest.mark.parametrize("browser", BROWSER)
async def test_blatt_schliesst_mit_escape_und_gibt_den_fokus_zurueck(dienst, vorgang, browser):
    _, v, _ = vorgang
    async with seite(dienst, browser, RECHNER, angemeldet=True, pfad=f"/#/vorgaenge/{v}") as s:
        knopf = s.locator('[data-abschnitt="stand"] button.stand-belege')
        await knopf.click()
        await s.locator("dialog.belege-blatt[open]").wait_for()
        await s.keyboard.press("Escape")
        await s.locator("dialog.belege-blatt").wait_for(state="detached")
        assert await knopf.evaluate("e => e === document.activeElement")


async def test_blatt_und_original_sind_barrierefrei(dienst, vorgang):
    _, v, _ = vorgang
    for groesse in (HANDY, RECHNER):
        async with seite(dienst, "chromium", groesse, angemeldet=True, pfad=f"/#/vorgaenge/{v}") as s:
            await s.locator('[data-abschnitt="stand"] button.stand-belege').click()
            blatt = s.locator("dialog.belege-blatt[open]")
            await blatt.wait_for()
            for erst in (True, False):
                ergebnis = await axe_modul.Axe().run(s)
                assert ergebnis.response["violations"] == [], ergebnis.generate_report()
                if erst:
                    await blatt.get_by_role("button", name=t("web.stuetzt.original"), exact=True).first.click()


@pytest.mark.parametrize("browser", BROWSER)
async def test_original_zeigt_den_grund_der_zuordnung(dienst, vorgang, browser):
    speicher, v, ids = vorgang
    vorhanden = sorted(speicher.vorgang_nachrichten_ids(v))
    ziel = next(i for i in ids if i in vorhanden)
    speicher.vorgang_zuordnen(v, ziel, [vorhanden[0]] if vorhanden[0] != ziel else [vorhanden[-1]], "Nennt dasselbe Angebot wie die Mail vom Montag.")
    async with seite(dienst, browser, RECHNER, angemeldet=True, pfad=f"/#/vorgaenge/{v}") as s:
        await s.locator("button.stand-belege").click()
        blatt = s.locator("dialog.belege-blatt[open]")
        await blatt.get_by_role("button", name=t("web.stuetzt.aelter").replace("{n}", "2")).click()
        zeilen = blatt.locator("li.beleg-zeile")
        gefunden = 0
        for i in range(await zeilen.count()):
            await zeilen.nth(i).get_by_role("button", name=t("web.stuetzt.original"), exact=True).click()
            if await blatt.locator(".beleg-warum").count():
                gefunden += 1
                assert "Nennt dasselbe Angebot wie die Mail vom Montag." in await blatt.locator(".beleg-warum").inner_text()
            await blatt.get_by_role("button", name=t("web.stuetzt.zurueck"), exact=True).click()
        assert gefunden == 1, "der Grund steht nur bei der Nachricht, die einen hat"


@pytest.mark.parametrize("browser", BROWSER)
@pytest.mark.parametrize("groesse", [RECHNER, HANDY])
async def test_satz_von_claude_je_beleg_nur_wo_es_ihn_gibt(dienst, vorgang, browser, groesse):
    """#597: Hat Claude zu einem Beleg einen Satz geschrieben, steht er in der Zeile (✦) und im Original („Claude fasst zusammen: …“);
    ohne Satz bleibt die Stelle leer, ohne Platzhalter."""
    speicher, v, ids = vorgang
    satz = "Sie sagt den Termin am Donnerstag zu."
    speicher.akte_schreiben("vorgang", v, "Stand: Angebot liegt vor [%d]." % ids[0], ids, saetze={ids[0]: satz})
    async with seite(dienst, browser, groesse, angemeldet=True, pfad=f"/#/vorgaenge/{v}") as s:
        await s.locator('[data-abschnitt="stand"] button.stand-belege').click()
        blatt = s.locator("dialog.belege-blatt[open]")
        await blatt.wait_for()
        mit = blatt.locator(f'li.beleg-zeile[data-nachricht="{ids[0]}"]')
        ohne = blatt.locator(f'li.beleg-zeile[data-nachricht="{ids[1]}"]')
        if await mit.count() == 0:
            await blatt.get_by_role("button", name=t("web.stuetzt.aelter").replace("{n}", "2")).click()
        assert await mit.locator(".beleg-satz").inner_text() == "✦ " + satz
        assert await ohne.locator(".beleg-satz").count() == 0
        assert await s.evaluate("() => document.documentElement.scrollWidth <= innerWidth")
        if os.environ.get("VORGAENGE_BILDER") and browser == BROWSER[0]:
            await s.screenshot(path=os.path.join(os.environ["VORGAENGE_BILDER"], f"belege-satz-{groesse['width']}.png"))
        await mit.get_by_role("button", name=t("web.stuetzt.original"), exact=True).click()
        assert await blatt.locator(".beleg-fasst").inner_text() == t("web.stuetzt.fasst") + " " + satz
        if os.environ.get("VORGAENGE_BILDER") and browser == BROWSER[0]:
            await s.screenshot(path=os.path.join(os.environ["VORGAENGE_BILDER"], f"original-satz-{groesse['width']}.png"))
        await blatt.get_by_role("button", name=t("web.stuetzt.zurueck"), exact=True).click()
        if await ohne.count() == 0:
            await blatt.get_by_role("button", name=t("web.stuetzt.aelter").replace("{n}", "2")).click()
        await ohne.get_by_role("button", name=t("web.stuetzt.original"), exact=True).click()
        assert await blatt.locator(".beleg-fasst").count() == 0
