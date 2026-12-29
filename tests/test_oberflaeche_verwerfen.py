"""Verwerfen mit Rückgängig, Antwortfeld erst auf Tipp, Senden beim Bearbeiten im echten Browser (#629, Schritt 4 von #617).
Alle Namen und Texte sind erfunden."""
import pytest

from test_oberflaeche import HANDY, RECHNER, seite
from test_oberflaeche_antworten import (EIGENE, ENTWURF, KARTE, RUECKFRAGE, anna, claude, dienst, oeffnen,  # noqa: F401
                                        t)
from test_senden_schnittstelle import imap, smtp, zugang  # noqa: F401 (Fixtures)

BROWSER = ("chromium",)
HINWEIS = ".handgriff-hinweis"
LEER = EIGENE + ".zu"  # „Noch keine Antwort. Antworten“


@pytest.mark.parametrize("browser", BROWSER)
async def test_verwerfen_und_rueckgaengig_bringt_denselben_entwurf_zurueck(dienst, anna, smtp, browser):  # noqa: F811
    speicher, _, nummer, u, _ = anna
    e = claude(speicher, nummer)
    async with seite(dienst, browser, HANDY, angemeldet=True) as s:
        await oeffnen(s, u)
        karte = s.locator(KARTE)
        await karte.get_by_role("button", name=t("web.antwort.verwerfen")).click()
        await s.wait_for_function("() => !document.querySelector('.detail .entwurf')")
        assert speicher.entwurf(e["id"])["zustand"] == "verworfen"
        hinweis = s.locator(HINWEIS)
        assert t("web.antwort.verworfen") in await hinweis.inner_text()
        await s.locator(LEER).wait_for()  # statt des Entwurfs: „Noch keine Antwort. Antworten“
        await hinweis.get_by_role("button", name=t("web.handgriff.rueckgaengig")).click()
        await karte.wait_for()
        assert speicher.entwurf(e["id"])["zustand"] == "offen"
        assert ENTWURF.split("\n\n")[1] in await karte.inner_text()  # derselbe Text
        assert await s.locator(EIGENE).count() == 0
    assert smtp.mails == []


@pytest.mark.parametrize("browser", BROWSER)
@pytest.mark.parametrize("groesse", [HANDY, RECHNER])
async def test_ohne_entwurf_kein_offenes_feld_antworten_oeffnet_abbrechen_schliesst(dienst, anna, browser, groesse):  # noqa: F811
    speicher, _, nummer, u, _ = anna
    async with seite(dienst, browser, groesse, angemeldet=True) as s:
        await oeffnen(s, u)
        leer = s.locator(LEER)
        await leer.wait_for()
        assert t("web.antwort.noch_keine") in await leer.inner_text()
        assert await s.locator(".detail textarea").count() == 0
        await leer.get_by_role("button", name=t("web.antwort.antworten")).click()
        feld = s.locator(EIGENE + " textarea")
        await feld.wait_for()
        assert await s.evaluate("() => document.activeElement === document.querySelector('.detail .eigene-antwort textarea')")
        assert await feld.evaluate("(f) => getComputedStyle(f).resize") == "none"  # kein Größengriff
        await feld.fill("Nur ein Versuch.")
        await s.locator(EIGENE).get_by_role("button", name=t("web.antwort.abbrechen")).click()
        await leer.wait_for()
        assert await s.locator(".detail textarea").count() == 0
        assert speicher.entwuerfe(nummer) == []  # ohne Spur


@pytest.mark.parametrize("browser", BROWSER)
async def test_senden_aus_bearbeiten_oeffnet_das_sendefenster_mit_dem_neuen_text(dienst, anna, smtp, browser):  # noqa: F811
    speicher, _, nummer, u, _ = anna
    e = claude(speicher, nummer)
    neu = "Hallo Frau Beispiel,\n\nDonnerstag um elf passt mir besser.\n\nViele Grüße\nRobin"
    async with seite(dienst, browser, HANDY, angemeldet=True) as s:
        await oeffnen(s, u)
        karte = s.locator(KARTE)
        await karte.get_by_role("button", name=t("web.antwort.bearbeiten")).click()
        feld = karte.locator("textarea")
        await feld.wait_for()
        assert await feld.evaluate("(f) => getComputedStyle(f).resize") == "none"
        namen = [n.strip() for n in await karte.locator(".knoepfe button").all_inner_texts()]
        assert namen == [t("web.antwort.abbrechen"), t("web.antwort.sichern"), t("web.antwort.senden")]
        await feld.fill(neu)
        await karte.get_by_role("button", name=t("web.antwort.senden"), exact=True).click()
        frage = s.locator(RUECKFRAGE)
        await frage.wait_for()
        assert "elf passt mir besser" in await frage.inner_text()
        await frage.get_by_role("button", name=t("web.antwort.senden_jetzt")).click()
        await s.locator(".detail .gesendet").wait_for()
    assert speicher.entwurf(e["id"])["zustand"] == "gesendet" and speicher.entwurf(e["id"])["text"] == neu
    assert len(smtp.mails) == 1
