"""„Aus Inbox entfernen“ steht offen neben „Erledigt“ und „Später“, auch ohne fremdes Gegenüber (#736). Alle Daten sind erfunden."""
import os

import pytest

from inbox import texte
from test_oberflaeche import BROWSER, HANDY, RECHNER, dienst, seite, t  # noqa: F401 – dienst ist eine Fixture
from test_oberflaeche_eingang import monat  # noqa: F401
from test_oberflaeche_handgriffe import HINWEIS, oeffnen, rueckgaengig

pytestmark = pytest.mark.ablehnen

OFFEN = '.handgriffe > button[data-art="nicht_persoenlich"]'


def bericht(speicher, betreff="Anruf von 030 1234567"):
    """Eine eigene Mail ohne fremden Empfänger, die der Eingang noch annimmt (fremde Antwortadresse)."""
    konto = next(k["id"] for k in speicher.konten() if k["kanal"] == "mail")
    ich = speicher.db.execute("SELECT wert, name FROM kennungen WHERE eigen = 1 AND art = 'mail' ORDER BY id").fetchone()
    von = {"art": "mail", "wert": ich["wert"], "name": ich["name"]}
    return speicher.rohnachricht_aufnehmen(konto, {
        "kennung": "<geraet-" + betreff.replace(" ", "-") + "@beispiel.example>",
        "unterhaltung": {"kennung": betreff, "titel": betreff, "art": "direkt"}, "zeit": "2026-01-05T10:00:00+01:00",
        "richtung": "ausgehend", "von": von, "an": [], "antwort_an": ["geraet@fremd.example"], "betreff": betreff,
        "text": "Der Anrufbeantworter hat einen Anruf aufgezeichnet."})["unterhaltung"]


@pytest.mark.parametrize("browser", BROWSER)
@pytest.mark.parametrize("groesse", [HANDY, RECHNER])
async def test_knopf_steht_offen_und_wirkt(dienst, monat, browser, groesse):
    speicher, _ = monat
    u = bericht(speicher)
    async with seite(dienst, browser, groesse, angemeldet=True, pfad="/#/eingang") as s:
        await oeffnen(s, u)
        knopf = s.locator(OFFEN)
        await knopf.wait_for()
        assert await knopf.inner_text() == t("web.handgriff.nicht_persoenlich")
        assert await s.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth")
        if (ziel := os.environ.get("BILDER")) and browser == "chromium":
            await s.screenshot(path=f"{ziel}/entfernen-{groesse['width']}.png")
        await knopf.click()
        await s.locator(HINWEIS).get_by_text(t("web.handgriff.rueckgaengig")).wait_for()
        assert "Neues kommt nicht mehr" not in await s.locator(HINWEIS).inner_text() and speicher.regeln() == []
        assert speicher.handgriffe(unterhaltung=u)["handgriffe"]
        await rueckgaengig(s).click()
        await s.locator(OFFEN).wait_for()
        assert speicher.handgriffe(unterhaltung=u)["handgriffe"] == []


async def test_bei_geschuetztem_absender_hinter_mehr(dienst, monat):
    speicher, _ = monat
    u = next(u for u in speicher.bereiche(anzahl=50)["wartet"]["unterhaltungen"]
             if u["art"] == "direkt" and speicher.unterhaltung(u["id"])["entfernbar"] == "mehr")
    async with seite(dienst, "chromium", HANDY, angemeldet=True, pfad="/#/eingang") as s:
        await oeffnen(s, u["id"])
        await s.locator(".handgriffe details.mehr > summary").first.wait_for()
        assert await s.locator(OFFEN).count() == 0
        assert await s.locator('.handgriffe details.mehr button[data-art="nicht_persoenlich"]').count() >= 1

