"""Am Rechner scrollen Liste und Lesebereich getrennt (#457): Wer links etwas wählt, muss nicht nach oben scrollen, um es
rechts zu lesen. Gilt für Eingang und Vorgänge; am Handy bleibt es eine Seite. Alle Daten erfunden."""
from datetime import date, timedelta

import pytest

import beispiel
from test_oberflaeche import BROWSER, HANDY, RECHNER, dienst, seite  # noqa: F401 – dienst ist eine Fixture
from test_oberflaeche_vorgaenge import monat, umzug  # noqa: F401 – Fixtures

STAND = """() => {
  const sp = e => { const o = getComputedStyle(e).overflowY; return (o === 'auto' || o === 'scroll') && e.scrollHeight > e.clientHeight; };
  const liste = document.querySelector('.geteilt > :not(.detail):not(.handgriff-hinweis)');
  const detail = document.querySelector('.geteilt > .detail');
  return { seite: document.documentElement.scrollHeight - innerHeight, y: scrollY,
           listeScrollt: sp(liste), detailScrollt: sp(detail), listeTop: liste.scrollTop, detailTop: detail.scrollTop,
           detailOben: detail.getBoundingClientRect().top };
}"""


@pytest.mark.parametrize("browser", BROWSER)
async def test_eingang_getrennte_scrollbereiche_am_rechner(dienst, monat, browser):
    async with seite(dienst, browser, RECHNER, angemeldet=True, pfad="/#/eingang") as s:
        await s.locator(".geteilt .detail > *").first.wait_for()
        a = await s.evaluate(STAND)
        assert a["seite"] <= 1, "die Seite selbst scrollt nicht mehr"
        assert a["listeScrollt"], "die Liste links ist ein eigener Scrollbereich"
        # Lesebereich nach unten scrollen: die Liste bleibt, wo sie ist
        await s.evaluate("() => { const d = document.querySelector('.geteilt > .detail'); d.scrollTop = d.scrollHeight; }")
        # In der Liste weit nach unten, dann dort etwas wählen: rechts steht es oben, die Liste behält ihre Stelle
        await s.evaluate("() => { const l = document.querySelector('.geteilt > :not(.detail):not(.handgriff-hinweis)'); l.scrollTop = l.scrollHeight; }")
        zeilen = s.locator(".geteilt a.zeile:visible")
        n = await zeilen.count()
        letzte = None
        for i in range(n - 1, -1, -1):
            if await zeilen.nth(i).evaluate("e => { const r = e.getBoundingClientRect(); return r.top >= 0 && r.bottom <= innerHeight; }"):
                letzte = zeilen.nth(i)
                break
        assert letzte is not None
        vorher = (await s.evaluate(STAND))["listeTop"]
        assert vorher > 0
        await letzte.click()
        await s.wait_for_function("() => document.querySelector('.geteilt').dataset.detail === '1'")
        await s.locator(".geteilt .detail h1").first.wait_for()
        b = await s.evaluate(STAND)
        assert b["detailTop"] == 0, "der Lesebereich beginnt oben"
        assert b["y"] == 0 and b["seite"] <= 1
        assert 0 <= b["detailOben"] < 100, "der Lesebereich steht sichtbar oben"
        assert abs(b["listeTop"] - vorher) <= 2, "die Liste behält ihre Stelle"


@pytest.mark.parametrize("browser", BROWSER)
async def test_vorgaenge_getrennte_scrollbereiche_am_rechner(dienst, umzug, browser):
    async with seite(dienst, browser, RECHNER, angemeldet=True, pfad="/#/vorgaenge") as s:
        await s.locator('[data-abschnitt="stand"] .akte-zeile').first.wait_for()
        a = await s.evaluate(STAND)
        assert a["seite"] <= 1, "die Seite selbst scrollt nicht mehr"
        # Der Lesebereich ist ein eigener Scrollbereich: die Seite bleibt oben, auch wenn rechts gescrollt wird
        await s.evaluate("() => { document.querySelector('.geteilt > .detail').style.paddingBottom = '2000px'; }")
        a = await s.evaluate(STAND)
        assert a["detailScrollt"]
        await s.evaluate("() => { const d = document.querySelector('.geteilt > .detail'); d.scrollTop = 300; }")
        await s.locator(".vorgang-liste a.vorgang-zeile").nth(1).click()
        await s.wait_for_function("() => document.querySelector('.geteilt > .detail h1')?.textContent.includes('Nordlicht')")
        b = await s.evaluate(STAND)
        assert b["detailTop"] == 0 and b["y"] == 0 and 0 <= b["detailOben"] < 100


@pytest.mark.parametrize("seite_pfad", ["/#/eingang", "/#/vorgaenge"])
async def test_handy_bleibt_eine_seite(dienst, umzug, seite_pfad):
    async with seite(dienst, "chromium", HANDY, angemeldet=True, pfad=seite_pfad) as s:
        await s.locator(".geteilt").wait_for()
        r = await s.evaluate("""() => { const m = document.querySelector('.geteilt');
            return { o: getComputedStyle(m).overflowY, d: getComputedStyle(m.querySelector('.detail')).overflowY }; }""")
        assert r["o"] == "visible" and r["d"] == "visible"
