"""Die beiden Abfolgen aus #766 im echten Browser: „Rückgängig“ am Hinweis nach zurückgenommener Ablehnung, und „Stimmt nicht“ an der
zusammengeführten Person, dann „Trennen“. Alle Daten sind erfunden."""
import pytest

from test_akte_reste import _uebernommen
from test_oberflaeche import RECHNER, dienst, seite, t  # noqa: F401
from test_oberflaeche_akte import abschnitt, menue
from test_oberflaeche_claude_hinweis import zeile
from test_wissen_akten import _zwei
from test_wissen_extrakte import _sichtbar

ALT, NEU = "## Wer ist das\nKennt dich vom Büroumzug.", "## Wer ist das\nKennt dich vom Büroumzug.\nHilft beim Nachbarschaftsfest."


def _mit_hinweis(speicher):
    n = _sichtbar(speicher)
    a, b = _zwei(speicher)
    speicher.akte_schreiben("person", a, ALT, n[:1])
    _uebernommen(speicher, a, "akte", NEU, n[:1])
    return a, b


@pytest.mark.parametrize("browser", ("chromium",))
async def test_rueckgaengig_am_hinweis_nach_zurueckgenommener_ablehnung(dienst, monat, browser):
    speicher, _ = monat
    a, _ = _mit_hinweis(speicher)
    async with seite(dienst, browser, RECHNER, angemeldet=True, pfad=f"/#/personen/{a}") as s:
        await abschnitt(s).get_by_text("Nachbarschaftsfest").wait_for()
        await menue(s, "web.akte.stimmt_nicht")
        await zeile(s).get_by_text(t("web.claude_hinweis.nicht_umgesetzt")).wait_for()
        await s.locator(".handgriff-hinweis").get_by_role("button", name=t("web.handgriff.rueckgaengig")).click()
        await zeile(s).get_by_text(t("web.claude_hinweis.uebernommen")).wait_for()
        await zeile(s).get_by_role("button", name=t("web.claude_hinweis.rueckgaengig")).click()
        await zeile(s).get_by_role("button", name=t("web.claude_hinweis.uebernehmen")).wait_for()  # der Vorschlag wartet wieder
        text = await abschnitt(s).locator(".akte-text").inner_text()
        assert "Büroumzug" in text and "Nachbarschaftsfest" not in text
        # BILD rueckgaengig


@pytest.mark.parametrize("browser", ("chromium",))
async def test_stimmt_nicht_bleibt_nach_dem_trennen_bei_der_person(dienst, monat, browser):
    speicher, _ = monat
    a, b = _mit_hinweis(speicher)
    speicher.personen_zusammenfuehren(b, a)
    async with seite(dienst, browser, RECHNER, angemeldet=True, pfad=f"/#/personen/{b}") as s:
        await abschnitt(s).get_by_text("Nachbarschaftsfest").wait_for()
        await menue(s, "web.akte.stimmt_nicht")
        await abschnitt(s).get_by_text("Nachbarschaftsfest").first.wait_for(state="hidden")
        await s.get_by_role("button", name=t("web.person.trennen")).first.click()
        await abschnitt(s).wait_for(state="detached")  # die bleibende Person hatte nie eine Akte
        await s.evaluate(f"() => {{ location.hash = '#/personen/{a}'; }}")
        await zeile(s).get_by_text(t("web.claude_hinweis.nicht_umgesetzt")).wait_for()
        text = await abschnitt(s).locator(".akte-text").inner_text()
        assert "Büroumzug" in text and "Nachbarschaftsfest" not in text
        # BILD trennen
