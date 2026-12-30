"""Die Unterhaltung nach dem gültigen Design (#527, Umbau Schritt 5): Kopf mit ‹ Inbox, Name, ⋯ und „Braucht dich“, Karte
„✦ Stand heute“, Erledigt und Später offen, seltene Handgriffe hinter ⋯, Tipp auf eine Nachricht zeigt das genaue Datum.
Alle Daten sind erfunden (tests/beispiel.py)."""
import pytest

from test_bewertung import _antwort_unterhaltung
from test_oberflaeche import BROWSER, HANDY, RECHNER, dienst, seite, t  # noqa: F401 – dienst ist eine Fixture
from test_oberflaeche_eingang import monat  # noqa: F401 – monat ist eine Fixture
from test_oberflaeche_ordnung import ANTWORT, bewerten


@pytest.mark.parametrize("browser", BROWSER)
@pytest.mark.parametrize("groesse", [HANDY, RECHNER])
async def test_kopf_und_karte_stand_heute(dienst, monat, browser, groesse):
    speicher, _ = monat
    ziel, _ = _antwort_unterhaltung(speicher)
    bewerten(speicher, ziel, "antwort_auf_dich", kurz="Antwort mit zwei Rückfragen.", antwort=ANTWORT)
    async with seite(dienst, browser, groesse, angemeldet=True, pfad=f"/#/unterhaltung/{ziel}") as s:
        karte = s.locator("section.bewertung")
        await karte.wait_for()
        # Kopf: ‹ Inbox, Name, ⋯ und die Marke „Braucht dich“ (Du bist am Zug).
        assert (await s.locator(".detail a.zurueck").inner_text()).strip() == "‹ " + t("web.nav.eingang")
        assert await s.locator(".detail .kopf-zeile h1").inner_text()
        assert await s.locator(".detail .marke-braucht").inner_text() == t("web.eingang.braucht_dich")
        # Karte: „✦ Stand heute“, „Stand“ und „Am Zug“ als Überschrift über dem Text, Erledigt und Später offen, der Rest hinter ⋯.
        text = await karte.inner_text()
        assert text.startswith("✦ " + t("web.bewertung.titel"))
        assert await karte.locator("dt").first.inner_text() == t("web.bewertung.stand")
        assert t("web.bewertung.am_zug") in await karte.locator("dt").all_inner_texts()
        for art in ("erledigt", "spaeter"):
            assert await karte.locator(f'button[data-art="{art}"]').is_visible()
        assert await karte.locator('button[data-art="wichtig"]').is_hidden()
        await karte.locator("details.mehr > summary").click()
        assert await karte.locator('button[data-art="wichtig"]').is_visible()
        assert await karte.get_by_role("button", name=t("web.unterhaltung.warten")).count() <= 1  # „Ich warte auf Antwort“ liegt dort, wo es gilt
        # Der Verlauf trägt die Zahl und steht unter der Karte, das Neueste oben.
        titel = await s.locator(".detail .verlauf-titel").inner_text()
        assert titel.startswith(t("web.unterhaltung.titel_viele").split("{n}")[0])
        zeiten = [await x.get_attribute("datetime") for x in await s.locator(".detail .nachricht time").all()]
        assert zeiten == sorted(zeiten, reverse=True)


@pytest.mark.parametrize("browser", BROWSER)
async def test_tipp_auf_nachricht_zeigt_das_genaue_datum(dienst, monat, browser):
    speicher, _ = monat
    ziel, _ = _antwort_unterhaltung(speicher)
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad=f"/#/unterhaltung/{ziel}") as s:
        karte = s.locator(".detail .nachricht").first
        await karte.wait_for()
        assert await karte.locator(".genau").count() == 0
        await karte.locator(".text").first.click()
        genau = karte.locator(".genau")
        await genau.wait_for()
        zeit = await karte.locator("time").get_attribute("datetime")
        assert zeit[:4] in await genau.inner_text()  # Jahr, Wochentag und Uhrzeit stehen dort
        await karte.locator(".text").first.click()
        assert await karte.locator(".genau").count() == 0


# ---- Gruppe: Erledigt und Später offen, „Stimmt nicht“ hinter ⋯ (#715) ----------------------------------------------

def _gruppe(speicher) -> int:
    return next(u["id"] for u in speicher.eingang(anzahl=200)["unterhaltungen"] if u["art"] == "gruppe")


@pytest.mark.parametrize("browser", BROWSER)
@pytest.mark.parametrize("groesse", [HANDY, RECHNER])
async def test_gruppe_mit_stand_hat_erledigt_spaeter_und_stimmt_nicht_hinter_mehr(dienst, monat, browser, groesse):
    speicher, _ = monat
    ziel = _gruppe(speicher)
    bewerten(speicher, ziel, "zur_kenntnis", kurz="Einladung an die ganze Gruppe.")
    async with seite(dienst, browser, groesse, angemeldet=True, pfad=f"/#/unterhaltung/{ziel}") as s:
        karte = s.locator("section.bewertung")
        await karte.wait_for()
        for art in ("erledigt", "spaeter"):
            assert await karte.locator(f'button[data-art="{art}"]').is_visible()
        # Wichtig und Persönlich gelten einem Absender; in einer Gruppe gibt es sie hier nicht.
        assert await karte.locator('button[data-art="wichtig"], button[data-art="doch_persoenlich"]').count() == 0
        stimmt = karte.get_by_role("button", name=t("web.bewertung.stimmt_nicht"), include_hidden=True)
        assert await stimmt.count() == 1 and await stimmt.is_hidden()
        assert await karte.get_by_role("button", name=t("web.unterhaltung.stimmt_nicht"), exact=True, include_hidden=True).count() == 0
        await karte.locator("details.mehr > summary").click()
        assert await stimmt.is_visible()
        # Erledigt wirkt: die Gruppe ist abgehakt.
        await karte.locator("details.mehr > summary").click()
        await karte.locator('button[data-art="erledigt"]').click()
        await s.locator(".handgriff-hinweis").wait_for()
    assert speicher.unterhaltung(ziel)["erledigt"] is True


@pytest.mark.parametrize("browser", BROWSER)
async def test_stimmt_nicht_hinter_mehr_nimmt_den_stand_zurueck(dienst, monat, browser):
    speicher, _ = monat
    ziel = _gruppe(speicher)
    bewerten(speicher, ziel, "zur_kenntnis", kurz="Einladung an die ganze Gruppe.")
    async with seite(dienst, browser, RECHNER, angemeldet=True, pfad=f"/#/unterhaltung/{ziel}") as s:
        karte = s.locator("section.bewertung")
        await karte.wait_for()
        await karte.locator("details.mehr > summary").click()
        await karte.get_by_role("button", name=t("web.bewertung.stimmt_nicht")).click()
        await karte.wait_for(state="detached")
        # Ohne Stand stehen Erledigt und Später wieder über dem Verlauf.
        await s.locator('.detail .handgriffe button[data-art="erledigt"]').wait_for()
        assert await s.locator('.detail .handgriffe button[data-art="spaeter"]').is_visible()
    assert speicher.unterhaltung(ziel)["bewertung"] is None


@pytest.mark.parametrize("browser", BROWSER)
async def test_gruppe_ohne_stand_hat_erledigt_und_spaeter(dienst, monat, browser):
    speicher, _ = monat
    ziel = _gruppe(speicher)
    async with seite(dienst, browser, RECHNER, angemeldet=True, pfad=f"/#/unterhaltung/{ziel}") as s:
        await s.locator(".detail .nachricht").first.wait_for()
        for art in ("erledigt", "spaeter"):
            assert await s.locator(f'.detail .handgriffe button[data-art="{art}"]').is_visible()
