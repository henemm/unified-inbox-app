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


async def menue(s, schluessel):
    """Öffnet das ⋯ am Fuß der Akte und tippt den Eintrag (#638)."""
    await abschnitt(s).locator(".stand-fuss details.mehr > summary").click()
    await abschnitt(s).locator(".stand-fuss details.mehr button", has_text=t(schluessel).split("{n}")[0].strip()).first.click()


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
        assert await abschnitt(s).locator(".akte-text a").count() == 0  # keine einzelnen Beleg-Links mehr (#638)
        assert await abschnitt(s).locator(".stand-fuss button.stand-belege").count() == 1  # dafür „N Belege“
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


# ---- „Stimmt nicht“, „Ändern“, Vorschlag von Claude, Fassungen (#336) ------------------------------------------------

@pytest.mark.parametrize("browser", BROWSER)
async def test_aendern_speichert_fassung_des_betreibers_und_claude_schlaegt_nur_vor(dienst, monat, browser):
    speicher, _ = monat
    _, n, p = aufbauen(speicher)
    async with seite(dienst, browser, RECHNER, angemeldet=True, pfad=f"/#/personen/{p}") as s:
        await abschnitt(s).wait_for()
        assert await abschnitt(s).get_by_role("button", name=t("web.akte.stimmt_nicht")).count() == 0  # erste Fassung: nichts zurückzunehmen
        await menue(s, "web.akte.aendern")
        await abschnitt(s).locator("textarea").fill("Meine Fassung.\nDuzt mich.")
        await abschnitt(s).get_by_role("button", name=t("web.akte.speichern")).click()
        await abschnitt(s).locator(".marke", has_text=t("web.akte.deine_fassung")).wait_for()
        assert "Duzt mich." in await abschnitt(s).locator(".akte-text").inner_text()
        # Claude schreibt dazu: die Fassung bleibt, daneben liegt der Vorschlag
        speicher.akte_schreiben("person", p, "Meine Fassung.\nDuzt mich.\nAngebot ist eingegangen.", [n[1]])
        await s.reload()
        karte = abschnitt(s).locator('[data-abschnitt="vorschlag"]')
        await karte.wait_for()
        assert "Angebot ist eingegangen." in await karte.inner_text() and "Fassung 2" in await karte.inner_text()
        assert "Angebot ist eingegangen." not in await abschnitt(s).locator(".akte-text").inner_text()
        await menue(s, "web.akte.fruehere")
        fassungen = await abschnitt(s).locator('[data-abschnitt="fassungen"]').inner_text()
        assert "Fassung 2" in fassungen and "Fassung 1" in fassungen and "Claude" in fassungen and t("web.akte.gilt") in fassungen
        await karte.get_by_role("button", name=t("web.akte.uebernehmen")).click()
        await abschnitt(s).locator('[data-abschnitt="fassungen"]', has_text="Fassung 3").wait_for(state="attached")
        assert await abschnitt(s).locator('[data-abschnitt="vorschlag"]').count() == 0
        assert "Angebot ist eingegangen." in await abschnitt(s).locator(".akte-text").inner_text()


@pytest.mark.parametrize("browser", ("chromium",))
async def test_stimmt_nicht_geht_zurueck_und_verwerfen_laesst_die_fassung(dienst, monat, browser):
    speicher, _ = monat
    _, n, p = aufbauen(speicher)
    speicher.akte_schreiben("person", p, "## Wer ist das\nEine falsche Behauptung [%d]." % n[0], [n[0]])
    async with seite(dienst, browser, RECHNER, angemeldet=True, pfad=f"/#/personen/{p}") as s:
        await abschnitt(s).wait_for()
        assert "falsche Behauptung" in await abschnitt(s).locator(".akte-text").inner_text()
        await menue(s, "web.akte.stimmt_nicht")
        await abschnitt(s).locator('[data-abschnitt="fassungen"]', has_text="Fassung 3").wait_for(state="attached")
        text = await abschnitt(s).locator(".akte-text").inner_text()
        assert "Inhaber der Musterfirma" in text and "falsche Behauptung" not in text
        # eigene Fassung, Vorschlag verwerfen
        speicher.akte_aendern("person", p, "Meine Fassung.")
        speicher.akte_schreiben("person", p, "Meine Fassung.\nNoch etwas.", [n[1]])
        await s.reload()
        await abschnitt(s).locator('[data-abschnitt="vorschlag"]').get_by_role("button", name=t("web.akte.verwerfen")).click()
        await abschnitt(s).locator('[data-abschnitt="vorschlag"]').wait_for(state="detached")
        await menue(s, "web.akte.fruehere")
        assert "Fassung 4" in await abschnitt(s).locator('[data-abschnitt="fassungen"]').inner_text()
        assert "Noch etwas." not in await abschnitt(s).locator(".akte-text").inner_text()
