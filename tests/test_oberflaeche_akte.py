"""Akte an der Person im echten Browser (Issue #334, Teil von #296, Epic #287): Karten „Wer ist das“ und „Offen zwischen euch“ aus
dem Text der Akte, Vorgänge als Marken, „Letzte Kontakte“ als Auszüge, jede Aussage mit Beleg. Alle Daten sind erfunden."""
import pytest

from test_oberflaeche import BROWSER, HANDY, RECHNER, dienst, seite, t  # noqa: F401
from test_vorgaenge_web import _aufbau

AKTE = ("## Wer ist das\nInhaber der Musterfirma, dein Partner im Büroumzug [{n0}].\n\n"
        "## Offen zwischen euch\n- **Du bist dran:** Termin bestätigen [{n1}]\n- **Er ist dran:** Angebot nachreichen\n"
        "<script>window.boese = 1</script>")


def aufbauen(speicher):
    u, n, v, p = _aufbau(speicher)
    speicher.akte_schreiben("person", p, AKTE.format(n0=n[0], n1=n[1]), n[:2])
    return u, n, p


def abschnitt(s):
    return s.locator('[data-abschnitt="akte"]')


@pytest.mark.parametrize("browser", BROWSER)
async def test_akte_zeigt_karten_marken_und_auszuege(dienst, monat, browser):
    speicher, _ = monat
    _, n, p = aufbauen(speicher)
    async with seite(dienst, browser, RECHNER, angemeldet=True, pfad=f"/#/personen/{p}") as s:
        await abschnitt(s).wait_for()
        text = await abschnitt(s).inner_text()
        for teil in ("Wer ist das", "Inhaber der Musterfirma", "Offen zwischen euch", "Du bist dran:", "Er ist dran:", "Büroumzug",
                     t("web.akte.letzte"), "Der Umzug ist für März geplant.", t("web.akte.pflege")):
            assert teil in text, teil
        assert await abschnitt(s).locator("a.verweis").count() >= 2  # Beleg je Aussage mit Nachrichtennummer und im Fuß
        assert "<script>" in text and await s.evaluate("() => window.boese === undefined")  # fremder Text bleibt Text
        assert "[" not in await abschnitt(s).locator(".akte-text").inner_text()  # die Nummern sind Verweise geworden
        # Spalte „Letzte Kontakte“ läuft normal breit (nicht schmal umbrochen wie im Entwurfsbild)
        breite = await abschnitt(s).locator(".akte-kontakte li > div").first.evaluate("e => e.getBoundingClientRect().width")
        assert breite > 250


@pytest.mark.parametrize("browser", BROWSER)
async def test_akte_am_handy_untereinander(dienst, monat, browser):
    speicher, _ = monat
    _, _, p = aufbauen(speicher)
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad=f"/#/personen/{p}") as s:
        await abschnitt(s).wait_for()
        a = await abschnitt(s).locator(".akte-karte").nth(0).bounding_box()
        b = await abschnitt(s).locator(".akte-karte").nth(1).bounding_box()
        assert b["y"] > a["y"] + a["height"] - 1 and a["width"] > 300 and b["width"] > 300
        assert await s.evaluate("() => document.documentElement.scrollWidth <= innerWidth")


@pytest.mark.parametrize("browser", ("chromium",))
async def test_person_ohne_akte_und_ohne_auszuege_zeigt_nichts(dienst, monat, browser):
    speicher, _ = monat
    p = speicher.personen(fuer_claude=True)[0]["id"]
    async with seite(dienst, browser, RECHNER, angemeldet=True, pfad=f"/#/personen/{p}") as s:
        await s.get_by_role("heading", level=1).wait_for()
        await s.locator('[data-abschnitt="termine"], .person-inhalt h2').first.wait_for()
        assert await abschnitt(s).count() == 0
