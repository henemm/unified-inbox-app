"""Claude-Verlauf auf der Seite einer Unterhaltung im echten Browser (Issue #682): derselbe Baustein wie an Person (#678) und Firma (#680).
Alle Daten sind erfunden."""
import os
from datetime import datetime, timedelta, timezone

import pytest

from test_oberflaeche import BROWSER, HANDY, RECHNER, dienst, seite, t  # noqa: F401
from test_oberflaeche_eintrag_regeln import _einzel, _gruppe
from test_unterhaltung_hinweis import _direkt

TEXT = "Das ist erledigt; der Absender ist wichtig."


def zeile(s):
    return s.locator('[data-abschnitt="hinweis"]')


@pytest.mark.parametrize("browser", BROWSER)
async def test_hinweis_an_der_unterhaltung_vorschlag_uebernehmen_und_rueckgaengig(dienst, monat, browser):
    """Unter „Stand heute“ die Eingabe; Claudes Vorschlag steht als Karte da, erst „Übernehmen“ wirkt an der Unterhaltung."""
    speicher, _ = monat
    u = _direkt(speicher, "eingehend")
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad=f"/#/unterhaltung/{u}") as s:
        feld = zeile(s).get_by_role("textbox")
        await feld.wait_for()
        assert await feld.get_attribute("placeholder") == t("web.claude_hinweis.platzhalter")
        await feld.fill(TEXT)
        await zeile(s).get_by_role("button", name=t("web.claude_hinweis.senden")).click()
        await zeile(s).locator(".cv-du").get_by_text(TEXT).wait_for()
        h = speicher.unterhaltung(u)["claude_verlauf"][0]["id"]
        bis = (datetime.now(timezone.utc) + timedelta(days=6)).strftime("%Y-%m-%dT07:00:00Z")
        speicher.unterhaltung_hinweis_vorschlagen(h, "spaeter", bis=bis)
        speicher.unterhaltung_hinweis_vorschlagen(h, "wichtig")
        speicher.hinweis_antworten(h, "Ich lege es dir später wieder hin und hebe den Absender hervor.")
        speicher.hinweis_lauf(h, True, "2027-01-10T10:00:00Z")
        karte = zeile(s).locator(".cv-karte")
        await karte.wait_for(timeout=20000)  # die offene Seite sieht selbst nach
        arten = [await z.locator("small").inner_text() for z in await karte.locator(".cv-vorschlag").all()]
        assert arten == [t("web.claude_hinweis.stelle.spaeter"), t("web.claude_hinweis.stelle.wichtig")]
        assert await karte.locator('.cv-vorschlag[data-art="spaeter"] p').inner_text() != ""  # der Tag, bis wann
        assert await karte.locator('.cv-vorschlag[data-art="wichtig"] p').count() == 0  # ohne leere Zeile
        assert await s.locator('.handgriffe [data-art="wichtig"]').count() == 1  # nichts ändert sich vor dem Übernehmen
        assert await s.evaluate("() => document.documentElement.scrollWidth <= innerWidth")
        if os.environ.get("BELEG_ORDNER") and browser == "chromium":
            await s.screenshot(path=os.path.join(os.environ["BELEG_ORDNER"], "unterhaltung-vorschlag.png"), full_page=True)
        await karte.get_by_role("button", name=t("web.claude_hinweis.uebernehmen")).click()
        await zeile(s).get_by_text(t("web.claude_hinweis.uebernommen")).wait_for()
        await s.locator('.handgriffe [data-art="nicht_mehr_wichtig"]').wait_for(state="attached")  # die Leiste zeigt den neuen Stand (hinter ⋯)
        assert speicher.unterhaltung(u)["wichtig"] is True and speicher.unterhaltung(u)["spaeter"]
        if os.environ.get("BELEG_ORDNER") and browser == "chromium":
            await s.screenshot(path=os.path.join(os.environ["BELEG_ORDNER"], "unterhaltung-uebernommen.png"), full_page=True)
        await zeile(s).get_by_role("button", name=t("web.claude_hinweis.rueckgaengig")).click()
        await zeile(s).get_by_role("button", name=t("web.claude_hinweis.uebernehmen")).wait_for()
        await s.locator('.handgriffe [data-art="wichtig"]').wait_for(state="attached")
        assert speicher.unterhaltung(u)["wichtig"] is False and speicher.unterhaltung(u)["spaeter"] is None


@pytest.mark.parametrize("browser", ("chromium",))
async def test_rueckfrage_an_der_unterhaltung_bleibt_im_chat(dienst, monat, browser):
    speicher, _ = monat
    u = _direkt(speicher, "eingehend")
    h = speicher.unterhaltung_hinweis_geben(u, "Leg das weg.")["id"]
    speicher.hinweis_antworten(h, "Erledigt oder später?", True)
    speicher.hinweis_lauf(h, True, "2027-01-10T10:00:00Z")
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad=f"/#/unterhaltung/{u}") as s:
        await zeile(s).locator(".cv-claude").get_by_text("Erledigt oder später?").wait_for()
        feld = zeile(s).get_by_role("textbox")
        assert await feld.get_attribute("placeholder") == t("web.claude_hinweis.antworten")
        await feld.fill("Später, Montag.")
        await feld.press("Enter")
        await zeile(s).locator(".cv-du").first.get_by_text("Später, Montag.").wait_for()
        assert [v["text"] for v in speicher.unterhaltung(u)["claude_verlauf"]] == ["Später, Montag.", "Leg das weg."]


@pytest.mark.parametrize("browser", ("chromium",))
async def test_die_zeile_steht_unter_stand_heute(dienst, monat, browser):
    speicher, _ = monat
    u = _direkt(speicher, "eingehend")
    n = speicher.db.execute("SELECT id FROM nachrichten WHERE unterhaltung_id = ? ORDER BY zeit DESC LIMIT 1", (u,)).fetchone()[0]
    speicher.bewertung_setzen(u, {"kurzfassung": "Kurz.", "einschaetzung": "wartet_auf_dich", "wichtig": False, "grund": "g",
                                  "kernpunkte": []}, [n])  # mit Bewertung steht oben „Stand heute“
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad=f"/#/unterhaltung/{u}") as s:
        await zeile(s).wait_for()
        vorher = await zeile(s).evaluate("(e) => e.previousElementSibling && e.previousElementSibling.className")
        assert "bewertung" in (vorher or "")


# ---- Abstand zwischen Knopfleiste und Hinweisfeld (#724) ----------------------------------------------------------------

async def luecke(s) -> float:
    """Freier Raum über dem Hinweisfeld bis zum untersten sichtbaren Teil davor (Knopfleiste, Karte oder Abschnitt)."""
    await zeile(s).locator(".frage-zeile").wait_for()
    return await zeile(s).evaluate("""(abschnitt) => {
        const oben = abschnitt.querySelector('.frage-zeile').getBoundingClientRect().top;
        for (let e = abschnitt; e; e = e.parentElement) {
            for (let v = e.previousElementSibling; v; v = v.previousElementSibling) {
                // Die Leiste selbst hat keinen Rand: gemessen wird an ihren Knöpfen, sonst am Element.
                const teile = v.matches('.handgriffe') ? [...v.querySelectorAll(':scope > button, :scope > details > summary')] : [v];
                const unten = teile.map((x) => x.getBoundingClientRect()).filter((r) => r.height > 0).map((r) => r.bottom);
                if (unten.length) return oben - Math.max(...unten);
            }
        }
        return null;
    }""")


@pytest.mark.parametrize("browser", BROWSER)
@pytest.mark.parametrize("groesse", [HANDY, RECHNER])
@pytest.mark.parametrize("art", [_einzel, _gruppe])
async def test_abstand_zwischen_knopfleiste_und_hinweisfeld(dienst, monat, browser, groesse, art):
    """Ohne Karte „Stand heute“ klebten Erledigt, Später und ⋯ am Feld; jetzt liegt der Kartenabstand (12 px) dazwischen."""
    speicher, _ = monat
    async with seite(dienst, browser, groesse, angemeldet=True, pfad=f"/#/unterhaltung/{art(speicher)}") as s:
        await s.locator('.handgriffe [data-art="erledigt"]').wait_for()
        assert await s.locator(".einordnung.bewertung").count() == 0
        assert 11 <= await luecke(s) <= 13
        if os.environ.get("BELEG_ORDNER") and browser == "webkit":
            await s.screenshot(path=os.path.join(os.environ["BELEG_ORDNER"], f"abstand-{art.__name__[1:]}-{groesse['width']}.png"))


@pytest.mark.parametrize("browser", ("chromium",))
@pytest.mark.parametrize("groesse", [HANDY, RECHNER])
async def test_abstand_ueber_dem_feld_an_karte_vorgang_person_und_firma(dienst, monat, browser, groesse):
    """Auch dort derselbe eine Abstand: nicht geklebt (Vorgang ohne Stand, Person) und nicht doppelt (Karte, Firma)."""
    speicher, _ = monat
    u = _direkt(speicher, "eingehend")
    n = speicher.db.execute("SELECT id FROM nachrichten WHERE unterhaltung_id = ? ORDER BY zeit DESC LIMIT 1", (u,)).fetchone()[0]
    speicher.bewertung_setzen(u, {"kurzfassung": "Kurz.", "einschaetzung": "wartet_auf_dich", "wichtig": False, "grund": "g",
                                  "kernpunkte": []}, [n])
    vorgang = speicher.vorgang_anlegen("Beispielvorgang Gartenhaus", [n], anlass="Erfundener Anlass für den Test")["id"]
    person = speicher.personen(fuer_claude=True)[0]["id"]
    firma = speicher.firma_anlegen({"name": "Beispiel GmbH", "personen": [{"person": person, "rolle": "Vertrieb"}]})["firma"]["id"]
    for pfad in (f"/#/unterhaltung/{u}", f"/#/vorgaenge/{vorgang}", f"/#/personen/{person}", f"/#/personen/firmen/{firma}"):
        async with seite(dienst, browser, groesse, angemeldet=True, pfad=pfad) as s:
            abstand = await luecke(s)
            assert 11 <= abstand <= 13, (pfad, abstand)
