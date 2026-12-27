"""Vorgang im echten Browser: „Vereinbart“ und „Offen“ mit Beleg, „Stimmt nicht“, „Ändern“ und Fassungen (#423, Epic #426) sowie die
Knöpfe der Akte am Vorgang (#397 Punkt 3). Alle Daten sind erfunden."""
import os

import pytest

from test_oberflaeche import BROWSER, HANDY, RECHNER, axe_modul, dienst, seite, t  # noqa: F401 – dienst ist eine Fixture
from test_vorgaenge_web import _aufbau


@pytest.fixture
def vorgang(monat):
    speicher, _ = monat
    u, n, v, p = _aufbau(speicher)
    erste = speicher.punkt_schreiben(v, "vereinbart", "Angebot über 4.200 € angenommen <script>window.boese = 1</script>.", [n[0]], frist="2099-03-05")["punkt"]
    zweite = speicher.punkt_schreiben(v, "offen", "Rückmeldung zum Termin fehlt.", [n[1]])["punkt"]
    return speicher, v, n, erste, zweite


def zeile(s, abschnitt, punkt):
    return s.locator(f'[data-abschnitt="{abschnitt}"] li[data-punkt="{punkt}"]')


@pytest.mark.parametrize("browser", BROWSER)
@pytest.mark.parametrize("groesse", [RECHNER, HANDY])
async def test_vereinbart_und_offen_stehen_mit_beleg_und_frist_am_vorgang(dienst, vorgang, browser, groesse):
    speicher, v, n, erste, zweite = vorgang
    async with seite(dienst, browser, groesse, angemeldet=True, pfad=f"/#/vorgaenge/{v}") as s:
        await s.locator('[data-abschnitt="vereinbart"]').wait_for()
        assert t("web.vorgaenge.vereinbart") in await s.locator('[data-abschnitt="vereinbart"] h2').inner_text()
        assert t("web.vorgaenge.offen") in await s.locator('[data-abschnitt="offen"] h2').inner_text()
        z = zeile(s, "vereinbart", erste)
        text = await z.inner_text()
        assert "Angebot über 4.200 € angenommen" in text and "<script>" in text and await s.evaluate("() => window.boese === undefined")
        assert t("web.vorgaenge.zugesagt_bis").split("{")[0].strip() in text and "5" in text  # „zugesagt bis … 5.3.“
        assert t("web.vorgaenge.beleg") in text
        href = await z.locator("a.beleg").first.get_attribute("href")
        assert href.startswith("#/unterhaltung/") and href.endswith(f"/nachricht/{n[0]}")
        assert "Rückmeldung zum Termin fehlt." in await zeile(s, "offen", zweite).inner_text()
        assert await z.get_by_role("button", name=t("web.akte.stimmt_nicht")).count() == 1
        assert await s.evaluate("() => document.documentElement.scrollWidth <= innerWidth")
        if os.environ.get("VORGAENGE_BILDER") and browser == BROWSER[0]:
            await s.screenshot(path=os.path.join(os.environ["VORGAENGE_BILDER"], f"vorgang-punkte-{groesse['width']}.png"), full_page=True)


@pytest.mark.parametrize("browser", BROWSER)
async def test_ohne_punkte_fehlen_die_abschnitte(dienst, monat, browser):
    speicher, _ = monat
    _, _, v, _ = _aufbau(speicher)
    async with seite(dienst, browser, RECHNER, angemeldet=True, pfad=f"/#/vorgaenge/{v}") as s:
        await s.locator('[data-abschnitt="zeitleiste"]').wait_for()
        assert await s.locator('[data-abschnitt="vereinbart"], [data-abschnitt="offen"]').count() == 0


@pytest.mark.parametrize("browser", BROWSER)
async def test_aendern_ist_neue_fassung_des_betreibers_und_claude_ueberschreibt_sie_nie(dienst, vorgang, browser):
    speicher, v, n, erste, zweite = vorgang
    async with seite(dienst, browser, RECHNER, angemeldet=True, pfad=f"/#/vorgaenge/{v}") as s:
        z = zeile(s, "offen", zweite)
        await z.wait_for()
        await z.get_by_role("button", name=t("web.akte.aendern")).click()
        await z.locator("textarea").fill("Rückmeldung zum Termin steht aus (Anruf am Montag).")
        await z.get_by_role("button", name=t("web.akte.speichern")).click()
        await z.locator(".marke", has_text=t("web.akte.deine_fassung")).wait_for()
        assert "Anruf am Montag" in await z.inner_text()
        assert await z.get_by_role("button", name=t("web.akte.stimmt_nicht")).count() == 0  # seine Fassung
        assert "Fassung 1" in await z.locator("details").inner_text() or await z.locator("details summary").count() == 1
        with pytest.raises(Exception) as f:
            speicher.punkt_schreiben(v, "offen", "Etwas anderes.", [n[1]], punkt=zweite)
        assert f.value.code == "punkt_betreiber"
        assert speicher.vorgang_punkte(v)[1]["wer"] == "ich"


@pytest.mark.parametrize("browser", BROWSER)
async def test_abbrechen_aendert_nichts(dienst, vorgang, browser):
    speicher, v, _, erste, zweite = vorgang
    async with seite(dienst, browser, RECHNER, angemeldet=True, pfad=f"/#/vorgaenge/{v}") as s:
        z = zeile(s, "offen", zweite)
        await z.wait_for()
        await z.get_by_role("button", name=t("web.akte.aendern")).click()
        await z.locator("textarea").fill("Verworfen.")
        await z.get_by_role("button", name=t("web.akte.abbrechen")).click()
        assert "Rückmeldung zum Termin fehlt." in await z.inner_text() and await z.locator("textarea").count() == 0
        assert [p["fassung"] for p in speicher.vorgang_punkte(v)] == [1, 1]


@pytest.mark.parametrize("browser", BROWSER)
async def test_stimmt_nicht_entfernt_den_punkt_oder_stellt_die_vorige_fassung_her(dienst, vorgang, browser):
    speicher, v, n, erste, zweite = vorgang
    speicher.punkt_schreiben(v, "offen", "Rückmeldung kommt Montag.", [n[0]], punkt=zweite)
    async with seite(dienst, browser, RECHNER, angemeldet=True, pfad=f"/#/vorgaenge/{v}") as s:
        z = zeile(s, "offen", zweite)
        await z.wait_for()
        assert "Rückmeldung kommt Montag." in await z.inner_text()
        assert await z.locator("details").count() == 1  # frühere Fassung ist lesbar
        await z.get_by_role("button", name=t("web.akte.stimmt_nicht")).click()
        await z.locator(".punkt-text", has_text="Rückmeldung zum Termin fehlt.").wait_for()
        assert "Montag" not in await z.locator(".punkt-text").inner_text()
        # die erste Fassung hat nichts davor: „Stimmt nicht“ entfernt den Punkt
        await zeile(s, "vereinbart", erste).get_by_role("button", name=t("web.akte.stimmt_nicht")).click()
        await s.locator('[data-abschnitt="vereinbart"]').wait_for(state="detached")
        assert await s.locator('[data-abschnitt="offen"]').count() == 1
    assert [p["punkt"] for p in speicher.vorgang_punkte(v)] == [zweite]


@pytest.mark.parametrize("browser", BROWSER)
async def test_akte_am_vorgang_hat_aendern_stimmt_nicht_fassungen_und_vorschlag(dienst, vorgang, browser):
    speicher, v, n, _, _ = vorgang
    speicher.akte_schreiben("vorgang", v, "Offen: Angebot fehlt [%d]." % n[0], [n[0]])
    speicher.akte_schreiben("vorgang", v, "Offen: Angebot liegt vor [%d]." % n[1], [n[1]])
    async with seite(dienst, browser, RECHNER, angemeldet=True, pfad=f"/#/vorgaenge/{v}") as s:
        stand = s.locator('[data-abschnitt="stand"]')
        await stand.wait_for()
        assert "Angebot liegt vor" in await stand.inner_text()
        await stand.get_by_role("button", name=t("web.akte.stimmt_nicht")).click()
        await s.locator('[data-abschnitt="fassungen"]', has_text="Fassung 3").wait_for()
        assert "Angebot fehlt" in await stand.inner_text()
        await stand.get_by_role("button", name=t("web.akte.aendern")).click()
        await stand.locator("textarea").fill("Offen: Angebot fehlt (meine Fassung).")
        await stand.get_by_role("button", name=t("web.akte.speichern")).click()
        await stand.locator(".marke", has_text=t("web.akte.deine_fassung")).wait_for()
        speicher.akte_schreiben("vorgang", v, "Offen: Angebot fehlt (meine Fassung).\nZusage: Lieferung Freitag.", [n[1]])
        await s.reload()
        karte = s.locator('[data-abschnitt="vorschlag"]')
        await karte.wait_for()
        assert "Lieferung Freitag" in await karte.inner_text() and "Lieferung Freitag" not in await stand.inner_text()
        await karte.get_by_role("button", name=t("web.akte.uebernehmen")).click()
        await s.locator('[data-abschnitt="vorschlag"]').wait_for(state="detached")
        assert "Lieferung Freitag" in await stand.inner_text()
        assert "Fassung 5" in await s.locator('[data-abschnitt="fassungen"]').inner_text()


async def test_barrierefrei_in_beiden_groessen(dienst, vorgang):
    speicher, v, n, _, _ = vorgang
    speicher.akte_schreiben("vorgang", v, "Offen: Angebot fehlt [%d]." % n[0], [n[0]])
    for groesse in (HANDY, RECHNER):
        async with seite(dienst, "chromium", groesse, angemeldet=True, pfad=f"/#/vorgaenge/{v}") as s:
            await s.locator('[data-abschnitt="vereinbart"]').wait_for()
            ergebnis = await axe_modul.Axe().run(s)
            assert ergebnis.response["violations"] == [], ergebnis.generate_report()
