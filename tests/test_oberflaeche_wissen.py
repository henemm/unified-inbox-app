"""Wissensschicht 5/6 im echten Browser (Issue #310, Teil von #295, Epic #287): Marke „Vorgang“ in der Zeile und im Kopf der
Unterhaltung, Auszüge je Nachricht mit ✦ (Original auf Tipp) und „Gut zu wissen“ unter „Warum“ in der Karte. Alle Daten sind erfunden."""
import pytest

from test_bewertung import _antwort_unterhaltung
from test_oberflaeche import BROWSER, HANDY, RECHNER, dienst, seite, t  # noqa: F401 – dienst ist eine Fixture
from test_oberflaeche_eingang import eingang, monat  # noqa: F401 – monat ist eine Fixture
from test_oberflaeche_ordnung import ANTWORT, bewerten

AUSZUG = "Frau Beispiel bittet um eine Antwort bis Freitag."
HINWEIS = "Frau Beispiel hat letzte Woche eine Verschiebung zugesagt."


def _vorbereiten(speicher, mit_daten=True):
    u, belege = _antwort_unterhaltung(speicher)
    bewerten(speicher, u, "antwort_auf_dich", kurz="Antwort mit einer Rückfrage.", antwort=ANTWORT,
             **({"hinweis": HINWEIS} if mit_daten else {}))
    if mit_daten:
        v = speicher.vorgang_anlegen("Büroumzug", belege[:2])
        for nummer in belege:
            speicher.extrakt_setzen(nummer, AUSZUG, vorgang=v["id"])
    return u, belege


@pytest.mark.parametrize("browser", BROWSER)
@pytest.mark.parametrize("groesse", [HANDY, RECHNER])
async def test_vorgang_auszug_und_hinweis_erscheinen(dienst, monat, browser, groesse):
    speicher, _ = monat
    u, belege = _vorbereiten(speicher)
    async with seite(dienst, browser, groesse, angemeldet=True, pfad="/#/eingang") as s:
        await eingang(s)
        zeile = s.locator(".bereiche > ul.eingang > li").filter(has=s.locator(f'a[href="#/unterhaltung/{u}"]'))
        assert t("web.marke.vorgang").replace("{name}", "Büroumzug") in await zeile.locator(".kurz-fuss").inner_text()
        await s.goto(s.url.split("#")[0] + f"#/unterhaltung/{u}")
        await s.locator(".detail .nachricht").first.wait_for()
        detail = s.locator(".detail")
        assert await detail.locator(".marke.vorgang").inner_text() == t("web.marke.vorgang").replace("{name}", "Büroumzug")
        # Auszug mit ✦, das Original erst auf Tipp.
        nachricht = detail.locator(".nachricht").first
        assert AUSZUG in await nachricht.locator(".auszug").inner_text() and "✦" in await nachricht.locator(".auszug").inner_text()
        assert not await nachricht.locator(".original-text").is_visible()
        await nachricht.locator(".auszug").click()  # Tipp auf die Blase zeigt ihre Angaben (#546)
        await nachricht.get_by_role("button", name=t("web.unterhaltung.original_zeigen")).click()
        assert await nachricht.locator(".original-text").is_visible()
        # „Gut zu wissen“ steht unter „Warum“.
        hinweis = detail.locator(".warum.hinweis")
        assert t("web.bewertung.hinweis") in await hinweis.inner_text() and HINWEIS in await hinweis.inner_text()
        reihenfolge = await detail.locator(".warum").evaluate_all("els => els.map(e => e.classList.contains('hinweis'))")
        assert reihenfolge[-1] is True and len(reihenfolge) >= 2
        assert not await s.evaluate("document.documentElement.scrollWidth > document.documentElement.clientWidth")


@pytest.mark.parametrize("browser", BROWSER)
async def test_ohne_daten_fehlen_marke_stern_und_hinweis(dienst, monat, browser):
    speicher, _ = monat
    u, _ = _vorbereiten(speicher, mit_daten=False)
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad="/#/eingang") as s:
        await eingang(s)
        await s.goto(s.url.split("#")[0] + f"#/unterhaltung/{u}")
        await s.locator(".detail .nachricht").first.wait_for()
        assert await s.locator(".detail .marke.vorgang").count() == 0 and await s.locator(".detail .warum.hinweis").count() == 0
        assert "✦ " not in "".join([await a.inner_text() for a in await s.locator(".detail .nachricht .auszug").all()])
