"""Kasten „Stimmt das?“ über dem Antwort-Entwurf im echten Browser (#628, Schritt 3 von #617). Der Entwurf entsteht über
den Konnektor wie bei Claude (antwort_entwerfen mit Prüfpunkten und Textstellen). Alle Namen und Texte sind erfunden."""
import aiohttp
import pytest

from test_konnektor import aufruf
from test_oberflaeche import HANDY, RECHNER, seite
from test_oberflaeche_antworten import (KARTE, ENTWURF, anna, claude, dienst, knoepfe, oeffnen, t)  # noqa: F401 (Fixtures)
from test_senden_schnittstelle import imap, smtp, zugang  # noqa: F401 (Fixtures)

BROWSER = ("chromium",)
STELLE = "Donnerstag um zehn"
MIT_STELLE = "Ob Donnerstag um zehn wirklich passt, steht in keiner Nachricht."
OHNE_STELLE = "Annas Frage, welcher Raum betroffen ist, ist im Entwurf nicht beantwortet."
PANNE = "Das Stilprofil konnte ich nicht abrufen."
KASTEN = KARTE + " .pruefen"
PUNKT = KARTE + " .pruefpunkt"


async def von_claude(dienst, speicher, nummer: int) -> None:  # noqa: F811
    """Der Entwurf kommt über den Konnektor; die Panne fällt dort heraus, zwei Punkte bleiben."""
    _, schluessel = speicher.zugang_anlegen("schluessel", "Claude Code am iMac")
    punkte = [{"text": MIT_STELLE, "stelle": STELLE}, {"text": PANNE, "stelle": None}, {"text": OHNE_STELLE, "stelle": None}]
    async with aiohttp.ClientSession(base_url=dienst[0]) as sitzung:
        text, fehler = await aufruf(sitzung, schluessel, "antwort_entwerfen",
                                    {"nachricht": nummer, "text": ENTWURF, "belege": [nummer], "annahmen": punkte})
    assert not fehler, text


async def auswahl(s) -> dict:
    return await s.evaluate("""() => { const f = document.querySelector('.detail .entwurf textarea');
      return { start: f.selectionStart, ende: f.selectionEnd, richtung: f.selectionDirection, fokus: document.activeElement === f }; }""")


@pytest.mark.parametrize("browser", BROWSER)
@pytest.mark.parametrize("groesse", [HANDY, RECHNER])
async def test_kasten_ueber_dem_text_und_tipp_oeffnet_bearbeiten_an_der_stelle(dienst, anna, browser, groesse):  # noqa: F811
    speicher, _, nummer, u, _ = anna
    await von_claude(dienst, speicher, nummer)
    async with seite(dienst, browser, groesse, angemeldet=True) as s:
        await oeffnen(s, u)
        karte = s.locator(KARTE)
        await karte.wait_for()
        text = await karte.inner_text()
        assert t("web.antwort.stimmt_das") in text and "Angenommen" not in text and PANNE not in text
        assert "Im Stil mit" not in text
        assert await s.locator(PUNKT).all_inner_texts() == [MIT_STELLE + "\n›", OHNE_STELLE + "\n›"]
        assert await s.locator(KASTEN).get_by_role("button").count() == 2  # nur die Punkte, keine Knöpfe je Punkt
        ueber = await s.evaluate("""() => { const k = document.querySelector('.detail .entwurf .pruefen'),
          x = document.querySelector('.detail .entwurf .entwurf-text');
          return !!(k.compareDocumentPosition(x) & Node.DOCUMENT_POSITION_FOLLOWING); }""")
        assert ueber, "der Kasten steht über dem Text"
        # Senden bleibt mit Punkten möglich
        assert t("web.antwort.senden") in await knoepfe(karte)
        assert await karte.get_by_role("button", name=t("web.antwort.senden"), exact=True).is_enabled()

        # Tipp auf den Punkt mit Textstelle: Bearbeiten, Punkt darüber, Stelle markiert, Cursor dahinter
        await s.locator(PUNKT).first.click()
        feld = karte.locator("textarea")
        await feld.wait_for()
        assert await s.locator(KASTEN).inner_text() == f"{t('web.antwort.stimmt_das')}\n{MIT_STELLE}"
        assert await s.locator(KASTEN).get_by_role("button").count() == 0
        ab = ENTWURF.index(STELLE)
        assert await auswahl(s) == {"start": ab, "ende": ab + len(STELLE), "richtung": "forward", "fokus": True}
        assert await s.evaluate("() => { const k = document.querySelector('.detail .entwurf .pruefen'), "
                                "f = document.querySelector('.detail .entwurf textarea'); "
                                "return !!(k.compareDocumentPosition(f) & Node.DOCUMENT_POSITION_FOLLOWING); }")

        # Abbrechen stellt die Karte wie vorher her
        await karte.get_by_role("button", name=t("web.antwort.abbrechen")).click()
        await s.locator(PUNKT).nth(1).wait_for()
        assert await karte.locator("textarea").count() == 0
        assert await karte.inner_text() == text

        # Punkt ohne Textstelle: Cursor am Anfang
        await s.locator(PUNKT).nth(1).click()
        await karte.locator("textarea").wait_for()
        assert await s.locator(KASTEN).inner_text() == f"{t('web.antwort.stimmt_das')}\n{OHNE_STELLE}"
        a = await auswahl(s)  # die Richtung eines leeren Bereichs meldet jeder Browser anders
        assert (a["start"], a["ende"], a["fokus"]) == (0, 0, True), a
        await karte.get_by_role("button", name=t("web.antwort.abbrechen")).click()

        # „Bearbeiten“ ohne Punkt: kein Kasten über dem Feld
        await karte.get_by_role("button", name=t("web.antwort.bearbeiten"), exact=True).click()
        await karte.locator("textarea").wait_for()
        assert await s.locator(KASTEN).count() == 0


@pytest.mark.parametrize("browser", BROWSER)
async def test_hoechstens_drei_punkte_und_ohne_punkte_kein_kasten(dienst, anna, browser):  # noqa: F811
    speicher, konto, nummer, u, _ = anna
    claude(speicher, nummer, annahmen=[f"Punkt {i} zum Inhalt." for i in range(1, 6)])
    async with seite(dienst, browser, HANDY, angemeldet=True) as s:
        await oeffnen(s, u)
        await s.locator(PUNKT).first.wait_for()
        assert await s.locator(PUNKT).count() == 3
    claude(speicher, nummer, annahmen=[])
    async with seite(dienst, browser, HANDY, angemeldet=True) as s:
        await oeffnen(s, u)
        await s.locator(KARTE).wait_for()
        assert await s.locator(KASTEN).count() == 0
