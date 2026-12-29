"""Claude-Verlauf auf der Firmenseite im echten Browser (Issue #680): derselbe Baustein wie an der Person (#678). Alle Daten sind erfunden."""
import os

import pytest

from test_oberflaeche import BROWSER, HANDY, dienst, seite, t  # noqa: F401

TEXT = "Die heißen jetzt Beispiel Werke AG und sind Kunde."


def zeile(s):
    return s.locator('[data-abschnitt="hinweis"]')


def firma_anlegen(speicher):
    p = speicher.personen(fuer_claude=True)[0]["id"]
    return speicher.firma_anlegen({"name": "Beispiel GmbH", "personen": [{"person": p, "rolle": "Vertrieb"}]})["firma"]["id"]


@pytest.mark.parametrize("browser", BROWSER)
async def test_hinweis_an_der_firma_vorschlag_uebernehmen_und_rueckgaengig(dienst, monat, browser):
    """Oben auf der Firmenseite die Eingabe; Claudes Vorschlag steht als Karte da, erst „Übernehmen“ ändert die Firma."""
    speicher, _ = monat
    f = firma_anlegen(speicher)
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad=f"/#/personen/firmen/{f}") as s:
        feld = zeile(s).get_by_role("textbox")
        await feld.wait_for()
        assert await feld.get_attribute("placeholder") == t("web.claude_hinweis.platzhalter")
        assert await s.locator(".person-inhalt > *").first.get_attribute("data-abschnitt") == "hinweis"  # ohne „Was gerade läuft“ ganz oben
        await feld.fill(TEXT)
        await zeile(s).get_by_role("button", name=t("web.claude_hinweis.senden")).click()
        await zeile(s).locator(".cv-du").get_by_text(TEXT).wait_for()
        await zeile(s).locator(".cv-arbeitet").wait_for()
        h = speicher.firma_ansicht(f)["claude_verlauf"][0]["id"]
        speicher.firma_hinweis_vorschlagen(h, "name", name="Beispiel Werke AG")
        speicher.firma_hinweis_vorschlagen(h, "bezug", bezug="kunde")
        speicher.hinweis_antworten(h, "Ich schlage Namen und Bezug vor.")
        speicher.hinweis_lauf(h, True, "2027-01-10T10:00:00Z")
        karte = zeile(s).locator(".cv-karte")
        await karte.wait_for(timeout=20000)  # die offene Seite sieht selbst nach
        zeilen = [(await z.locator("small").inner_text(), await z.locator("p").inner_text()) for z in await karte.locator(".cv-vorschlag").all()]
        assert zeilen == [(t("web.claude_hinweis.stelle.name"), "Beispiel Werke AG"),
                          (t("web.claude_hinweis.stelle.bezug"), t("web.firmen.bezug.kunde"))]
        assert await s.locator("h1").inner_text() == "Beispiel GmbH"  # nichts ändert sich vor dem Übernehmen
        assert await s.evaluate("() => document.documentElement.scrollWidth <= innerWidth")
        if os.environ.get("BELEG_ORDNER") and browser == "chromium":
            await s.screenshot(path=os.path.join(os.environ["BELEG_ORDNER"], "firma-vorschlag.png"))
        await karte.get_by_role("button", name=t("web.claude_hinweis.uebernehmen")).click()
        await s.locator("h1", has_text="Beispiel Werke AG").wait_for()
        await zeile(s).get_by_text(t("web.claude_hinweis.uebernommen")).wait_for()
        assert speicher.firma(f)["bezug"] == "kunde"
        if os.environ.get("BELEG_ORDNER") and browser == "chromium":
            await s.screenshot(path=os.path.join(os.environ["BELEG_ORDNER"], "firma-uebernommen.png"))
        await zeile(s).get_by_role("button", name=t("web.claude_hinweis.rueckgaengig")).click()
        await s.locator("h1", has_text="Beispiel GmbH").wait_for()
        await zeile(s).get_by_role("button", name=t("web.claude_hinweis.uebernehmen")).wait_for()
        assert (speicher.firma(f)["name"], speicher.firma(f)["bezug"]) == ("Beispiel GmbH", "sonstiges")


@pytest.mark.parametrize("browser", ("chromium",))
async def test_rueckfrage_an_der_firma_bleibt_im_chat(dienst, monat, browser):
    speicher, _ = monat
    f = firma_anlegen(speicher)
    h = speicher.firma_hinweis_geben(f, TEXT)["id"]
    speicher.hinweis_antworten(h, "Ab wann gilt der neue Name?", True)
    speicher.hinweis_lauf(h, True, "2027-01-10T10:00:00Z")
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad=f"/#/personen/firmen/{f}") as s:
        await zeile(s).locator(".cv-claude").get_by_text("Ab wann gilt der neue Name?").wait_for()
        feld = zeile(s).get_by_role("textbox")
        assert await feld.get_attribute("placeholder") == t("web.claude_hinweis.antworten")
        await feld.fill("Seit Januar.")
        await feld.press("Enter")
        await zeile(s).locator(".cv-du").first.get_by_text("Seit Januar.").wait_for()
        assert [v["text"] for v in speicher.firma_ansicht(f)["claude_verlauf"]] == ["Seit Januar.", TEXT]


@pytest.mark.parametrize("browser", ("chromium",))
async def test_die_zeile_steht_gleich_unter_was_gerade_laeuft(dienst, monat, browser):
    speicher, _ = monat
    f = firma_anlegen(speicher)
    p = speicher.firma(f)["personen"][0]["id"]
    u = speicher.unterhaltungen(anzahl=50, person=p, fuer_claude=True)["unterhaltungen"][0]
    speicher.firma_lauf_setzen(f, [{"text": "Angebot liegt vor.", "belege": [u["letzte"]["id"]]}])
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad=f"/#/personen/firmen/{f}") as s:
        await zeile(s).wait_for()
        kinder = await s.locator(".person-inhalt > *").evaluate_all("(e) => e.slice(0, 2).map((x) => x.dataset.abschnitt || x.className)")
        assert kinder == ["karte firma-lauf", "hinweis"]
