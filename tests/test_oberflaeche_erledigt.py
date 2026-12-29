"""Rundschreiben und Werbung in der Sammelzeile, Abhaken für jede Unterhaltung und der Bereich „Erledigt“ (Issue #448)
in drei Browsern. Alle Daten sind erfunden (Beispielmonat)."""
import pytest

from inbox import texte
from test_oberflaeche import BROWSER, HANDY, RECHNER, dienst, seite, t  # noqa: F401 – dienst ist eine Fixture
from test_oberflaeche_eingang import eingang, monat  # noqa: F401 – monat ist eine Fixture

HINWEIS = ".handgriff-hinweis"


def zeilen_von(s, u):
    return s.locator(f'.bereiche a.zeile[href="#/unterhaltung/{u["id"]}"]')


KNOPF_ZUSTAND = """() => [...document.querySelectorAll('.bereiche button.sammel')].map((k) => {
    const r = k.getBoundingClientRect();
    return `${k.dataset.bereich} verbunden=${k.isConnected} disabled=${k.disabled} ${Math.round(r.x)},${Math.round(r.y)} ${Math.round(r.width)}x${Math.round(r.height)} sichtbar=${getComputedStyle(k).visibility}`;
}).concat([`Hash ${location.hash}`, `Sichtbarkeit ${document.visibilityState}`, `Zeilen ${document.querySelectorAll('.bereiche li').length}`])"""


async def sammelzeile_oeffnen(s):
    """Klick auf die Sammelzeile. Hing einmal in WebKit ohne nachstellbare Ursache (#666): dann den Zustand
    des Knopfs und die letzten Meldungen der Seite ausgeben, damit der nächste Fehlschlag die Ursache zeigt."""
    knopf = s.locator('.bereiche button.sammel[data-bereich="sammel"]')
    try:
        await knopf.click(timeout=10000)
    except Exception as fehler:
        zustand = await s.evaluate(KNOPF_ZUSTAND)
        raise AssertionError(f"Sammelzeile nicht klickbar (#666): {fehler}\nKnöpfe:\n" + "\n".join(zustand)
                             + "\nSeite meldete:\n" + "\n".join(s.diagnose[-20:])) from fehler


@pytest.mark.parametrize("browser", BROWSER)
@pytest.mark.parametrize("ansicht", ["neueste", "dringlichkeit"])
async def test_sammelzeile_alle_abhaken_erledigt_und_zurueckholen(dienst, monat, browser, ansicht):
    speicher, _ = monat
    sammel = speicher.bereiche(anzahl=200)["ordnung"]["sammel"]
    n = sammel["zahl"]
    assert n >= 3
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad="/#/eingang", ansicht=ansicht) as s:
        await eingang(s)
        # Rundschreiben stehen nicht einzeln in der Liste, sondern in einer Sammelzeile.
        for u in sammel["unterhaltungen"]:
            assert await zeilen_von(s, u).count() == 0
        assert t("web.eingang.gruppe_sammel") in await s.locator('.bereiche button.sammel[data-bereich="sammel"]').inner_text()
        assert await s.locator('.bereiche button.sammel[data-bereich="erledigt"]').count() == 0  # noch nichts abgehakt
        await sammelzeile_oeffnen(s)
        # Eine Zeile einzeln: der Knopf „Erledigt“ löst keinen Fehler aus, die Zeile geht, der Hinweis bietet Rückgängig.
        erste = sammel["unterhaltungen"][0]
        zeile = s.locator(f'.bereiche li[data-unterhaltung="{erste["id"]}"]').first
        await zeile.get_by_role("button", name=t("web.handgriff.erledigt"), exact=True).click()
        await s.locator(HINWEIS).get_by_role("button", name=t("web.handgriff.rueckgaengig")).wait_for()
        assert await zeile.is_hidden() and speicher.unterhaltung(erste["id"])["erledigt"] is True
        await s.locator(HINWEIS).get_by_role("button", name=t("web.handgriff.rueckgaengig")).click()
        await zeile.wait_for(state="visible")
        assert speicher.unterhaltung(erste["id"])["erledigt"] is False
        # Alle auf einmal.
        await s.locator("button.alle-abhaken").click()
        await s.locator(HINWEIS).get_by_text(texte.text("de", "web.eingang.alle_abgehakt", n=n)).wait_for()
        assert speicher.bereiche(anzahl=200)["erledigt"]["zahl"] == n
        assert speicher.bereiche(anzahl=200)["ordnung"]["sammel"]["zahl"] == 0
        # Alle zurückholen über „Rückgängig“.
        await s.locator(HINWEIS).get_by_role("button", name=t("web.handgriff.rueckgaengig")).click()
        await s.wait_for_function("(n) => document.querySelectorAll('.bereiche li[data-unterhaltung]').length >= 1", arg=n)
        assert speicher.bereiche(anzahl=200)["erledigt"]["zahl"] == 0


@pytest.mark.parametrize("browser", BROWSER)
async def test_erledigt_bereich_zeigt_abgehaktes_und_zurueckholen_bringt_es_nach_oben(dienst, monat, browser):
    speicher, _ = monat
    u = speicher.bereiche(anzahl=200)["ordnung"]["neueste"]["unterhaltungen"][0]  # eine persönliche Unterhaltung oben
    speicher.handgriff("erledigt", u["id"])
    async with seite(dienst, browser, RECHNER, angemeldet=True, pfad="/#/eingang", ansicht="neueste") as s:
        await eingang(s)
        assert await zeilen_von(s, u).count() == 0  # nicht mehr oben
        zeile = s.locator('.bereiche button.sammel[data-bereich="erledigt"]')
        assert t("web.eingang.gruppe_erledigt") in await zeile.inner_text()
        await zeile.click()
        await s.locator(".bereich-titel").wait_for()
        assert t("web.eingang.erledigt_erklaerung") in await s.locator(".bereiche").inner_text()
        await s.locator('.bereiche li[data-unterhaltung] button[data-art="zurueckholen"]').first.click()
        await s.wait_for_function("() => !document.querySelector('.bereiche li[data-unterhaltung]')")
        assert speicher.unterhaltung(u["id"])["erledigt"] is False
        assert t("web.eingang.erledigt_leer") in await s.locator(".bereiche").inner_text()
