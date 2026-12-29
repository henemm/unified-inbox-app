"""Die Marke „Vorgang …“ in der Inbox-Zeile ist umrandet wie ein Knopf und öffnet den Vorgang (Issue #535); „‹ Zurück“ führt in
die Inbox. Alle Daten sind erfunden."""
import json

import pytest
from playwright.async_api import Error

from inbox import texte
from test_bewertung import _antwort_unterhaltung
from test_oberflaeche import BROWSER, HANDY, RECHNER, dienst, seite, t  # noqa: F401 – dienst ist eine Fixture
from test_oberflaeche_eingang import eingang, monat  # noqa: F401 – monat ist eine Fixture
from test_oberflaeche_ordnung import ANTWORT, ZEILEN, bewerten

NAME = "Silvester 2026 bei Familie Muster"


def _mit_vorgang(daten, ziel, vorgang):
    """Setzt die Vorgangs-Marke, wie der Dienst sie liefert, an die Unterhaltung `ziel` (überall im Antwortbaum)."""
    if isinstance(daten, dict):
        if daten.get("id") == ziel and "kurzfassung" in daten:
            daten["vorgang"] = vorgang
        for x in daten.values():
            _mit_vorgang(x, ziel, vorgang)
    elif isinstance(daten, list):
        for x in daten:
            _mit_vorgang(x, ziel, vorgang)


@pytest.mark.parametrize("browser", BROWSER)
@pytest.mark.parametrize("groesse", [HANDY, RECHNER])
async def test_tipp_auf_vorgangs_marke_oeffnet_den_vorgang_und_zurueck_fuehrt_in_die_inbox(dienst, monat, browser, groesse):
    speicher, _ = monat
    ziel, _ = _antwort_unterhaltung(speicher)
    bewerten(speicher, ziel, "antwort_auf_dich", kurz="Antwort mit zwei Rückfragen.", antwort=ANTWORT)
    nachricht = speicher.nachrichten(ziel, anzahl=1)["nachrichten"][0]["id"]
    vorgang = speicher.vorgang_anlegen(NAME, [nachricht], anlass="Beispiel")["id"]

    async def bereiche(route):
        try:
            antwort = await route.fetch()
            daten = await antwort.json()
        except Error:  # die Seite wurde schon geschlossen
            return
        _mit_vorgang(daten, ziel, {"id": vorgang, "name": NAME})
        await route.fulfill(response=antwort, body=json.dumps(daten))

    async with seite(dienst, browser, groesse, angemeldet=True, pfad="/", worker=False) as s:
        await s.route("**/api/eingang/bereiche*", bereiche)
        # Die Seite hat die Bereiche schon beim Öffnen geholt, oft bevor `route` stand; erst das Neuladen geht sicher hindurch.
        await s.reload()
        await s.goto(s.url.split("#")[0] + "#/eingang")
        await eingang(s)
        zeile = s.locator(ZEILEN).filter(has=s.locator(f'a[href="#/unterhaltung/{ziel}"]'))
        marke = zeile.locator(".hinweis[data-hinweis='vorgang']")
        await marke.wait_for()
        assert await marke.inner_text() == texte.text("de", "web.marke.vorgang", name=NAME)
        assert await marke.evaluate("(e) => e.tagName") == "A"  # sieht wie ein Knopf aus, also tut er etwas
        assert await marke.get_attribute("href") == f"#/vorgaenge/{vorgang}"
        await marke.click()
        await s.wait_for_function("(h) => location.hash === h", arg=f"#/vorgaenge/{vorgang}")
        await s.locator(".vorgang-kopf h1").wait_for()
        assert await s.locator(".vorgang-kopf h1").inner_text() == NAME
        if groesse is HANDY:
            zurueck = s.locator(".detail a.zurueck")
            assert await zurueck.get_attribute("href") == "#/eingang"
            assert await zurueck.inner_text() == "‹ " + t("web.nav.eingang")
            await zurueck.click()
            await s.wait_for_function("() => location.hash === '#/eingang'")
