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


async def menue(z, schluessel, **teile):
    """Öffnet das ⋯ der Zeile und tippt den Eintrag (#573)."""
    await z.locator("details.mehr > summary").click()
    await z.locator("details.mehr button", has_text=t(schluessel).split("{n}")[0].strip()).first.click()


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
        # Umbau Schritt 9 (#573): „1 Beleg“ und ⋯ statt „Beleg“-Link und offener Knöpfe
        assert t("web.vorgaenge.belege_eins") in text and await z.locator("a.beleg").count() == 0
        assert "⋯" in await z.locator(".punkt-fuss").inner_text()
        for offen in ("web.akte.aendern", "web.akte.stimmt_nicht"):
            assert await z.get_by_role("button", name=t(offen), exact=True).count() == 0, "kein offener Knopf mehr"
        if os.environ.get("VORGAENGE_BILDER") and browser == BROWSER[0]:
            await s.screenshot(path=os.path.join(os.environ["VORGAENGE_BILDER"], f"vorgang-punkte-{groesse['width']}.png"), full_page=True)
        await z.locator("button.stand-belege").click()
        blatt = s.locator("dialog.belege-blatt[open]")
        await blatt.wait_for()
        assert await blatt.locator("li.beleg-zeile").count() == 1 and await blatt.locator(f'li[data-nachricht="{n[0]}"]').count() == 1
        await s.keyboard.press("Escape")
        assert "Rückmeldung zum Termin fehlt." in await zeile(s, "offen", zweite).inner_text()
        await z.locator("details.mehr > summary").click()
        assert await z.locator("details.mehr button").all_inner_texts() == [t("web.akte.aendern"), t("web.akte.stimmt_nicht")]
        assert await s.evaluate("() => document.documentElement.scrollWidth <= innerWidth")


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
        await menue(z, "web.akte.aendern")
        await z.locator("textarea").fill("Rückmeldung zum Termin steht aus (Anruf am Montag).")
        await z.get_by_role("button", name=t("web.akte.speichern")).click()
        await z.locator(".marke", has_text=t("web.akte.deine_fassung")).wait_for()
        assert "Anruf am Montag" in await z.inner_text()
        await z.locator("details.mehr > summary").click()
        assert await z.locator("details.mehr button", has_text=t("web.akte.stimmt_nicht")).count() == 0  # seine Fassung
        await z.locator("details.mehr > summary").click()
        await menue(z, "web.akte.fruehere", n=1)
        assert "Fassung 1" in await z.locator(".punkt-fassungen").inner_text()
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
        await menue(z, "web.akte.aendern")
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
        await menue(z, "web.akte.fruehere", n=1)
        assert "Rückmeldung zum Termin fehlt." in await z.locator(".punkt-fassungen").inner_text()  # frühere Fassung ist lesbar
        await menue(z, "web.akte.stimmt_nicht_zurueck", n=1)
        await z.locator(".punkt-text", has_text="Rückmeldung zum Termin fehlt.").wait_for()
        assert "Montag" not in await z.locator(".punkt-text").inner_text()
        # die erste Fassung hat nichts davor: „Stimmt nicht“ entfernt den Punkt
        await menue(zeile(s, "vereinbart", erste), "web.akte.stimmt_nicht")
        await s.locator('[data-abschnitt="vereinbart"]').wait_for(state="detached")
        assert await s.locator('[data-abschnitt="offen"]').count() == 1
    assert [p["punkt"] for p in speicher.vorgang_punkte(v)] == [zweite]


async def stand_menue(stand, schluessel, **teile):
    """Öffnet das ⋯ am Stand und tippt den Eintrag (#571: „Ändern“, „Stimmt nicht“ und frühere Fassungen liegen dahinter)."""
    await stand.locator("details.mehr > summary").click()
    await stand.locator("details.mehr button", has_text=t(schluessel).split("{n}")[0].strip()).first.click()


@pytest.mark.parametrize("browser", BROWSER)
@pytest.mark.parametrize("groesse", [RECHNER, HANDY])
async def test_stand_hat_ueberschriften_leise_zeile_und_menue(dienst, vorgang, browser, groesse):
    """Umbau Schritt 7 (#571): Überschrift über dem Text, darunter „✦ Claude · Zeit · N Belege · ⋯“; Ändern, Stimmt nicht und frühere
    Fassungen nur im ⋯, „Angelegt …“ im ⋯ oben."""
    speicher, v, n, _, _ = vorgang
    speicher.akte_schreiben("vorgang", v, "Stand: Angebot fehlt [%d].\nAm Zug: **Du:** Angebot anfragen." % n[0], n[:1])
    speicher.akte_schreiben("vorgang", v, "Stand: Angebot liegt vor [%d].\nAm Zug: **Du:** Angebot prüfen." % n[1], n[:2])
    async with seite(dienst, browser, groesse, angemeldet=True, pfad=f"/#/vorgaenge/{v}") as s:
        stand = s.locator('[data-abschnitt="stand"]')
        await stand.locator(".akte-zeile").first.wait_for()
        name, wert = (await stand.locator(".akte-name").first.bounding_box(), await stand.locator(".akte-wert").first.bounding_box())
        assert name["y"] + name["height"] <= wert["y"] + 1, "die Überschrift steht über dem Text, nicht in einer Spalte"
        assert await stand.locator(".akte-name").first.evaluate("e => getComputedStyle(e).color") == await stand.locator("h2").evaluate(
            "e => getComputedStyle(e).color"), "grüne Überschrift wie „Stand heute“"
        fuss = (await stand.locator(".stand-fuss").inner_text()).replace("\n", " ")
        assert "Claude" in fuss and t("web.vorgaenge.belege_viele").replace("{n}", "2") in fuss and "⋯" in fuss
        assert await stand.locator("a.beleg").count() == 0 and "Stützt sich" not in await stand.inner_text()
        for offen in ("web.akte.aendern", "web.akte.stimmt_nicht"):
            assert await stand.get_by_role("button", name=t(offen), exact=True).count() == 0, "kein offener Knopf mehr"
        assert await s.locator('[data-abschnitt="fassungen"]').is_hidden(), "die Karte der Fassungen entfällt"
        await stand.locator("details.mehr > summary").click()
        menue = await stand.locator("details.mehr button").all_inner_texts()
        assert menue == [t("web.akte.aendern"), t("web.akte.stimmt_nicht_zurueck").replace("{n}", "1"), t("web.akte.fruehere").replace("{n}", "1")]
        await s.keyboard.press("Escape")
        # „Angelegt …“ steht nicht mehr im Text, sondern im ⋯ oben
        assert t("web.vorgaenge.angelegt").split("{")[0].strip() not in await s.locator(".detail").evaluate(
            "d => [...d.children].filter(c => !c.matches('.vorgang-kopf')).map(c => c.innerText).join(' ')")
        await s.locator(".vorgang-kopf details.mehr > summary").click()
        assert t("web.vorgaenge.angelegt").split("{")[0].strip() in await s.locator(".vorgang-kopf details.mehr").inner_text()
        if os.environ.get("VORGAENGE_BILDER") and browser == BROWSER[0]:
            await s.screenshot(path=os.path.join(os.environ["VORGAENGE_BILDER"], f"stand-{groesse['width']}.png"), full_page=True)


@pytest.mark.parametrize("browser", BROWSER)
async def test_akte_am_vorgang_hat_aendern_stimmt_nicht_fassungen_und_vorschlag(dienst, vorgang, browser):
    speicher, v, n, _, _ = vorgang
    speicher.akte_schreiben("vorgang", v, "Offen: Angebot fehlt [%d]." % n[0], [n[0]])
    speicher.akte_schreiben("vorgang", v, "Offen: Angebot liegt vor [%d]." % n[1], [n[1]])
    async with seite(dienst, browser, RECHNER, angemeldet=True, pfad=f"/#/vorgaenge/{v}") as s:
        stand = s.locator('[data-abschnitt="stand"]')
        await stand.wait_for()
        assert "Angebot liegt vor" in await stand.inner_text()
        await stand_menue(stand, "web.akte.stimmt_nicht_zurueck", n=1)
        await stand_menue(stand, "web.akte.fruehere", n=2)
        await s.locator('[data-abschnitt="fassungen"]', has_text="Fassung 3").wait_for()
        assert "Angebot fehlt" in await stand.inner_text()
        await stand_menue(stand, "web.akte.aendern")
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
        await stand_menue(stand, "web.akte.fruehere", n=4)
        assert "Fassung 5" in await s.locator('[data-abschnitt="fassungen"]').inner_text()


@pytest.mark.parametrize("browser", BROWSER)
@pytest.mark.parametrize("groesse", [RECHNER, HANDY])
@pytest.mark.parametrize("art", ["offen", "vereinbart"])
async def test_erledigter_punkt_laesst_sich_ansehen_wieder_oeffnen_und_zuruecknehmen(dienst, vorgang, browser, groesse, art):
    speicher, v, n, erste, zweite = vorgang
    punkt = zweite if art == "offen" else erste
    speicher.punkt_schreiben(v, art, None, [n[1]], punkt=punkt, entfaellt=True)
    async with seite(dienst, browser, groesse, angemeldet=True, pfad=f"/#/vorgaenge/{v}") as s:
        klappe = s.locator(f'[data-abschnitt="{art}"] details.punkte-erledigt')
        await klappe.wait_for()
        z = klappe.locator(f'li[data-punkt="{punkt}"]')
        assert await klappe.locator("summary").inner_text() == t("web.vorgaenge.erledigt_zahl").replace("{n}", "1") and not await z.is_visible()
        await klappe.locator("summary").click()
        anfang = " ".join(speicher.db.execute("SELECT text FROM nachrichten WHERE id = ?", (n[1],)).fetchone()[0].split())[:40]
        assert anfang in await z.locator(".punkt-warum").inner_text()
        for flaeche in (klappe.locator("summary"), *[z.locator("button").nth(i) for i in range(2)]):
            assert (await flaeche.bounding_box())["height"] >= 44
        assert await s.evaluate("() => document.documentElement.scrollWidth <= innerWidth && window.boese === undefined")
        await z.get_by_role("button", name=t("web.vorgaenge.belege_eins")).click()
        await s.locator(f'dialog.belege-blatt[open] li[data-nachricht="{n[1]}"]').wait_for()
        await s.keyboard.press("Escape")
        await z.get_by_role("button", name=t("web.vorgaenge.wieder_oeffnen")).click()
        await s.locator(f'[data-abschnitt="{art}"] > ul > li[data-punkt="{punkt}"]').wait_for()
        assert await klappe.count() == 0 and punkt in [p["punkt"] for p in speicher.vorgang_punkte(v)]
        hinweis = s.locator(".handgriff-hinweis")
        assert t("web.vorgaenge.wieder_offen") in await hinweis.inner_text()
        await hinweis.get_by_role("button", name=t("web.handgriff.rueckgaengig")).click()
        await klappe.wait_for()
        assert punkt not in [p["punkt"] for p in speicher.vorgang_punkte(v)]


async def test_barrierefrei_in_beiden_groessen(dienst, vorgang):
    speicher, v, n, _, zweite = vorgang
    speicher.punkt_schreiben(v, "offen", None, [n[1]], punkt=zweite, entfaellt=True)
    speicher.akte_schreiben("vorgang", v, "Offen: Angebot fehlt [%d]." % n[0], [n[0]])
    for groesse in (HANDY, RECHNER):
        async with seite(dienst, "chromium", groesse, angemeldet=True, pfad=f"/#/vorgaenge/{v}") as s:
            await s.locator("details.punkte-erledigt > summary").click()
            ergebnis = await axe_modul.Axe().run(s)
            assert ergebnis.response["violations"] == [], ergebnis.generate_report()
