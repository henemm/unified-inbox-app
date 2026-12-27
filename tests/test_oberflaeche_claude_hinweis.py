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
async def test_person_nicht_fuer_claude_hat_keine_zeile(dienst, monat, browser):
    speicher, _ = monat
    p = speicher.personen(fuer_claude=True)[0]["id"]
    speicher.person_aendern(p, {"nicht_fuer_claude": True})
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad=f"/#/personen/{p}") as s:
        await s.locator('[data-abschnitt="woher"]').wait_for()
        assert await zeile(s).count() == 0
