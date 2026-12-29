"""Hinweis-Zeile auf der Seite der Person im echten Browser (Issue #353). Alle Daten sind erfunden."""
import pytest

from test_oberflaeche import BROWSER, HANDY, dienst, seite, t  # noqa: F401

TEXT = "Ergänze: Wir kennen uns auch vom Nachbarschaftsfest 2025."


def zeile(s):
    return s.locator('[data-abschnitt="hinweis"]')


@pytest.mark.parametrize("browser", BROWSER)
async def test_eine_zeile_klappt_auf_sendet_und_laesst_sich_zuruecknehmen(dienst, monat, browser):
    speicher, _ = monat
    p = speicher.personen(fuer_claude=True)[0]["id"]
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad=f"/#/personen/{p}") as s:
        feld = zeile(s).get_by_role("textbox")
        await feld.wait_for()
        assert (await zeile(s).bounding_box())["height"] <= 48  # im Ruhezustand eine Zeile
        assert await feld.get_attribute("placeholder") == t("web.claude_hinweis.platzhalter")
        assert await s.locator(".person-inhalt > *").first.get_attribute("data-abschnitt") == "hinweis"
        await feld.click()
        assert (await feld.bounding_box())["height"] > 60
        await zeile(s).get_by_role("button", name=t("web.claude_hinweis.abbrechen")).click()
        assert (await feld.bounding_box())["height"] <= 48
        await feld.fill(TEXT)
        await zeile(s).get_by_role("button", name=t("web.claude_hinweis.senden")).click()
        await zeile(s).get_by_text(TEXT[:20]).wait_for()
        assert speicher.person(p)["hinweis"]["stand"] == "offen"
        assert (await zeile(s).bounding_box())["height"] <= 48
        assert await s.evaluate("() => document.documentElement.scrollWidth <= innerWidth")
        await zeile(s).get_by_role("button", name=t("web.claude_hinweis.zuruecknehmen")).click()
        await zeile(s).get_by_role("textbox").wait_for()
        assert speicher.person(p)["hinweis"] is None


@pytest.mark.parametrize("browser", ("chromium",))
async def test_eingearbeitet_nennt_den_text_und_bietet_neuen_hinweis(dienst, monat, browser):
    speicher, _ = monat
    p = speicher.personen(fuer_claude=True)[0]["id"]
    n = speicher._kontakt_nachricht(p, True)["nachricht"]
    h = speicher.hinweis_geben(p, TEXT)
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad=f"/#/personen/{p}") as s:
        await zeile(s).get_by_text(TEXT[:20]).wait_for()
        speicher.einordnung_setzen("woher", {"person": p}, "", "Vom Nachbarschaftsfest.", [n], hinweis=h["id"])
        speicher.hinweis_lauf(h["id"], True, "2027-01-10T10:00:00Z")
        # die offene Seite sieht selbst nach und zeichnet neu
        await zeile(s).get_by_text(t("web.claude_hinweis.text.woher")).wait_for(timeout=20000)
        await s.get_by_text("Vom Nachbarschaftsfest.").wait_for()
        await zeile(s).get_by_role("button", name=t("web.claude_hinweis.neu")).click()
        await zeile(s).get_by_role("textbox").wait_for()


@pytest.mark.parametrize("browser", ("chromium",))
async def test_antwort_ohne_aenderung_zeigt_claudes_antwort(dienst, monat, browser):
    # #678: Antwortet Claude nur (etwa „kann ich noch nicht“), steht seine Antwort da, nicht „In … eingearbeitet“
    speicher, _ = monat
    p = speicher.personen(fuer_claude=True)[0]["id"]
    h = speicher.hinweis_geben(p, TEXT)
    speicher.hinweis_antworten(h["id"], "Firmen zuordnen kann ich noch nicht.")
    speicher.hinweis_lauf(h["id"], True, "2027-01-10T10:00:00Z")
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad=f"/#/personen/{p}") as s:
        await zeile(s).get_by_text("✦ Firmen zuordnen kann ich noch nicht.").wait_for()
        assert await zeile(s).get_by_text("eingearbeitet").count() == 0


@pytest.mark.parametrize("browser", ("chromium",))
async def test_person_nicht_fuer_claude_hat_keine_zeile(dienst, monat, browser):
    speicher, _ = monat
    p = speicher.personen(fuer_claude=True)[0]["id"]
    speicher.person_aendern(p, {"nicht_fuer_claude": True})
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad=f"/#/personen/{p}") as s:
        await s.locator('[data-abschnitt="woher"]').wait_for()
        assert await zeile(s).count() == 0


@pytest.mark.parametrize("browser", BROWSER)
async def test_woher_aus_dem_hinweis_steht_als_von_dir(dienst, monat, browser):
    """#640: Was aus dem Hinweis des Betreibers stammt, trägt „von dir“ mit dem Tag des Hinweises, nicht „Claude“."""
    speicher, _ = monat
    p, andere = [x["id"] for x in speicher.personen(fuer_claude=True)[:2]]
    n = speicher._kontakt_nachricht(p, True)["nachricht"]
    h = speicher.hinweis_geben(p, TEXT)
    e = speicher.einordnung_setzen("woher", {"person": p}, "", "Vom Nachbarschaftsfest.", [n], hinweis=h["id"])
    speicher.hinweis_lauf(h["id"], True, "2027-01-10T10:00:00Z")
    speicher.woher_schreiben(andere, "Aus dem Umzug.", [speicher._kontakt_nachricht(andere, True)["nachricht"]])
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad=f"/#/personen/{p}") as s:
        karte = s.locator('[data-abschnitt="woher"]')
        await karte.get_by_text("Vom Nachbarschaftsfest.").wait_for()
        fuss = await karte.locator(".stand-fuss").inner_text()
        assert fuss.startswith(t("web.person.woher_aus_hinweis").split("{")[0]) and "Claude" not in fuss
        assert await karte.get_by_role("button", name=t("web.vorgaenge.belege_eins")).count() == 1
        assert await s.evaluate("() => document.documentElement.scrollWidth <= innerWidth")
        await karte.locator("details.mehr summary").click()
        await karte.get_by_role("button", name=t("web.person.woher_hinweis_stimmt_nicht")).click()
        await s.get_by_text(t("web.person.woher_entfernt")).wait_for()
        assert speicher.person(p)["woher"]["text"] is None
        await s.locator(".handgriff-hinweis").get_by_role("button", name=t("web.handgriff.rueckgaengig")).click()
        await karte.get_by_text("Vom Nachbarschaftsfest.").wait_for()
        assert speicher.person(p)["woher"]["id"] == e["id"] and speicher.person(p)["woher"]["hinweis_am"]
        await s.evaluate(f"() => {{ location.hash = '#/personen/{andere}'; }}")
        await karte.get_by_text("Aus dem Umzug.").wait_for()
        assert "✦ Claude" in await karte.locator(".stand-fuss").inner_text()  # ohne Hinweis bleibt es Claudes Aussage
