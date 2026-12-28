"""Startfehler der Web-App sichtbar statt leerer Seite (#445, Teil von #436). Echter Dienst, echter Browser, alle Daten erfunden.

Der Start wird absichtlich zerstört: ein Syntaxfehler in `app.js`, ein Wurf beim Laden von `app.js`, ein kaputtes Modul, das
`app.js` einbindet. Immer muss die Seite den Text und „Neu laden“ zeigen; ein normaler Start setzt den Merker `__startFertig`.
Der Router (`route`) braucht den Service Worker aus (`worker=False`), sonst fängt WebKit die Anfragen nicht ab."""
import re

import pytest

from inbox import texte
from test_oberflaeche import BROWSER, HANDY, dienst, seite  # noqa: F401

DE = {k: texte.text("de", f"web.startfehler.{k}") for k in ("titel", "satz", "neu_laden")}
EN = {k: texte.text("en", f"web.startfehler.{k}") for k in ("titel", "satz", "neu_laden")}
# Firefox fragt unter Playwright englisch an; der Test fordert „de-DE“ an, prüft aber beide Wortlaute.
TITEL = re.compile("^(" + "|".join(re.escape(x["titel"]) for x in (DE, EN)) + ")$")
KNOPF = re.compile("^(" + "|".join(re.escape(x["neu_laden"]) for x in (DE, EN)) + ")$")

KAPUTT = {
    "syntaxfehler": ("/app.js", "const x = ;\n"),
    "wurf": ("/app.js", "throw new Error('Start kaputt');\n"),
    "modul": ("/hinweise.js", "export const x = ;\n"),
}


async def kaputt_laden(s, pfad: str, inhalt: str):
    async def antwort(route):
        await route.fulfill(status=200, content_type="text/javascript", body=inhalt)
    await s.route(f"**{pfad}", antwort)
    await s.reload()


@pytest.mark.parametrize("browser", BROWSER)
@pytest.mark.parametrize("art", KAPUTT)
async def test_kaputter_start_zeigt_text_und_knopf(dienst, browser, art):  # noqa: F811
    async with seite(dienst, browser, groesse=HANDY, worker=False) as s:
        await kaputt_laden(s, *KAPUTT[art])
        meldung = s.get_by_role("alert")
        await meldung.wait_for()
        assert await meldung.get_by_text(TITEL).is_visible()
        knopf = meldung.get_by_role("button", name=KNOPF)
        assert await knopf.is_visible()
        assert await s.evaluate("() => window.__startFertig") is not True
        # „Neu laden“ lädt wirklich neu: ohne die Zerstörung startet die App und die Meldung verschwindet.
        await s.unroute(f"**{KAPUTT[art][0]}")
        await knopf.click()
        await s.get_by_role("heading", level=1).first.wait_for()
        assert await s.get_by_role("alert").filter(has_text=TITEL).count() == 0


@pytest.mark.parametrize("browser", BROWSER)
async def test_normaler_start_setzt_den_merker(dienst, browser):  # noqa: F811
    async with seite(dienst, browser, groesse=HANDY, worker=False) as s:
        await s.get_by_role("heading", level=1).first.wait_for()
        await s.wait_for_function("() => window.__startFertig === true")
        assert await s.get_by_role("alert").filter(has_text=TITEL).count() == 0


@pytest.mark.parametrize("browser", BROWSER)
async def test_ohne_katalog_gilt_der_feste_rueckfall(dienst, browser):  # noqa: F811
    async with seite(dienst, browser, groesse=HANDY, worker=False) as s:
        await s.route("**/api/texte", lambda route: route.abort())
        await kaputt_laden(s, *KAPUTT["wurf"])
        meldung = s.get_by_role("alert")
        await meldung.wait_for()
        assert await meldung.get_by_text(TITEL).is_visible()
        assert await meldung.get_by_role("button", name=KNOPF).is_visible()


async def test_ein_fehler_nach_dem_start_bleibt_still(dienst):  # noqa: F811
    async with seite(dienst, "chromium", groesse=HANDY, worker=False) as s:
        await s.wait_for_function("() => window.__startFertig === true")
        await s.evaluate("() => { setTimeout(() => { throw new Error('später'); }, 0); }")
        await s.wait_for_timeout(300)
        assert await s.get_by_role("alert").filter(has_text=TITEL).count() == 0
