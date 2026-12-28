"""Mitteilungen, die drei Anlässe, im echten Browser (docs/specs/fast/mitteilungen-anlaesse.md, #27, AC-11).

Chromium, Rechner und Handy, gegen den Testdienst mit dem Beispielmonat (tests/beispiel.py). Alle Daten sind erfunden.

Vertrag mit der Oberfläche, auf den sich diese Tests stützen:
- Auf der Seite der Person ein Schalter role="switch" mit dem Namen „Sofort melden“ und aria-checked, darunter der Satz
  „Mitteilung, wenn {Name} schreibt, ohne Namen und Text“.
- Unter Setup ein Abschnitt [data-abschnitt="mitteilungen"] mit der Überschrift „Mitteilungen“, drei Schaltern
  role="switch" mit den Wortlauten des Entwurfs und dem Satz darunter; nur, wenn Mitteilungen verfügbar sind.
"""
import json
import os

import pytest

from inbox import texte
from test_oberflaeche import HANDY, RECHNER, dienst, seite, t  # noqa: F401 – dienst ist eine Fixture

BROWSER = "chromium"
GROESSEN = pytest.mark.parametrize("groesse", [HANDY, RECHNER], ids=["handy", "rechner"])
ANLAESSE = ("nachricht", "wichtig", "vorgang", "nachfassen", "termin", "ueberblick", "quelle")  # Wahl B, #523


def abschnitt(s):
    return s.locator('[data-abschnitt="mitteilungen"]')


def anlass_schalter(s, anlass):
    return abschnitt(s).get_by_role("switch", name=t(f"web.mitteilungen.{anlass}"), exact=True)


def sofort_schalter(s):
    return s.get_by_role("switch", name=t("web.person.sofort_melden"), exact=True)


@GROESSEN
async def test_person_zeigt_sofort_melden_und_schaltet(dienst, monat, groesse):  # AC-11
    speicher, nummern = monat
    jonas = nummern["personen"]["Jonas Albrecht"]
    async with seite(dienst, BROWSER, groesse, angemeldet=True, pfad=f"/#/personen/{jonas}") as s:
        await sofort_schalter(s).wait_for()
        assert await sofort_schalter(s).get_attribute("aria-checked") == "false"  # Vorgabe: niemand
        satz = texte.text("de", "web.person.sofort_melden_satz", name="Jonas Albrecht")
        await s.get_by_text(satz, exact=True).wait_for()
        await sofort_schalter(s).click()
        await s.wait_for_selector('[role="switch"][aria-checked="true"] >> text=' + t("web.person.sofort_melden"))
        assert speicher.person(jonas)["sofort_melden"] is True
        if bild := os.environ.get("MITTEILUNGEN_BILD"):
            await sofort_schalter(s).scroll_into_view_if_needed()
            await s.screenshot(path=bild.replace(".png", f"-person-{groesse['width']}.png"))  # Nachweisbild
        await s.reload()
        await sofort_schalter(s).wait_for()
        assert await sofort_schalter(s).get_attribute("aria-checked") == "true"
        assert await s.get_by_role("switch", name=t("web.person.nicht_fuer_claude")).get_attribute("aria-checked") == "false"


@GROESSEN
async def test_setup_zeigt_sieben_schalter_mit_dem_wortlaut(dienst, monat, groesse):  # AC-11
    async with seite(dienst, BROWSER, groesse, angemeldet=True, pfad="/#/einstellungen/mitteilungen") as s:
        await abschnitt(s).wait_for()
        assert (await abschnitt(s).locator("h2").inner_text()).strip() == t("web.setup.wann")
        for anlass in ANLAESSE:
            assert await anlass_schalter(s, anlass).get_attribute("aria-checked") == "true"  # Vorgabe an
        assert t("web.mitteilungen.satz") in await abschnitt(s).inner_text()
        if bild := os.environ.get("MITTEILUNGEN_BILD"):
            await abschnitt(s).scroll_into_view_if_needed()
            await s.screenshot(path=bild.replace(".png", f"-setup-{groesse['width']}.png"), full_page=True)  # Nachweisbild


async def test_setup_umschalten_wirkt_auf_den_dienst(dienst, monat):  # AC-11
    speicher, _ = monat
    async with seite(dienst, BROWSER, RECHNER, angemeldet=True, pfad="/#/einstellungen/mitteilungen") as s:
        await anlass_schalter(s, "wichtig").wait_for()
        await anlass_schalter(s, "wichtig").click()
        await s.wait_for_function("() => document.querySelector('[data-abschnitt=mitteilungen] [data-anlass=wichtig]')"
                                  "?.getAttribute('aria-checked') === 'false'")
        assert speicher.mitteilung_anlaesse() == {**dict.fromkeys(ANLAESSE, True), "wichtig": False}
        await s.reload()
        await anlass_schalter(s, "wichtig").wait_for()
        assert await anlass_schalter(s, "wichtig").get_attribute("aria-checked") == "false"
        assert await anlass_schalter(s, "quelle").get_attribute("aria-checked") == "true"
        await anlass_schalter(s, "wichtig").focus()
        await s.keyboard.press("Space")
        await s.wait_for_function("() => document.querySelector('[data-abschnitt=mitteilungen] [data-anlass=wichtig]')"
                                  "?.getAttribute('aria-checked') === 'true'")
        assert speicher.mitteilung_anlaesse()["wichtig"] is True


async def test_setup_schalter_springt_bei_fehler_zurueck(dienst, monat):  # AC-11
    speicher, _ = monat
    async with seite(dienst, BROWSER, RECHNER, angemeldet=True, pfad="/#/einstellungen/mitteilungen", worker=False) as s:
        await s.route("**/api/mitteilungen/anlaesse", lambda r: r.fulfill(status=500, content_type="application/json", body="{}"))
        await anlass_schalter(s, "quelle").wait_for()
        await anlass_schalter(s, "quelle").click()
        await s.get_by_role("alert").filter(has_text=t("web.fehler")).first.wait_for()
        await s.wait_for_function("() => document.querySelector('[data-abschnitt=mitteilungen] [data-anlass=quelle]')"
                                  "?.getAttribute('aria-checked') === 'true'")
    assert speicher.mitteilung_anlaesse()["quelle"] is True


async def test_ohne_verfuegbare_mitteilungen_fehlt_der_block(dienst, monat):  # AC-11
    async def nicht_verfuegbar(route):
        if route.request.method != "GET":
            return await route.continue_()
        await route.fulfill(status=200, content_type="application/json", body=json.dumps(
            {"verfuegbar": False, "schluessel": None, "angemeldet": False,
             "anlaesse": dict.fromkeys(ANLAESSE, True)}))

    async with seite(dienst, BROWSER, RECHNER, angemeldet=True, pfad="/#/einstellungen/mitteilungen", worker=False) as s:
        await s.route("**/api/mitteilungen", nicht_verfuegbar)
        await s.reload()
        await s.wait_for_function("() => document.querySelector('[data-setup=mitteilungen]')?.hidden")  # auch keine Zeile in der Übersicht (#521)
        assert await abschnitt(s).count() == 0
        assert t("web.mitteilungen.satz") not in await s.locator("main").inner_text()


async def test_setup_ohne_antwort_des_stands_zeigt_den_rest(dienst, monat):  # AC-11 (der Block fehlt, der Rest bleibt)
    async with seite(dienst, BROWSER, RECHNER, angemeldet=True, pfad="/#/einstellungen/mitteilungen", worker=False) as s:
        await s.route("**/api/mitteilungen", lambda r: r.fulfill(status=403, content_type="application/json",
                                                                  body=json.dumps({"fehler": "nur_sitzung"})))
        await s.reload()
        await s.locator(".detail .ortzeile", has_text=t("web.fehler")).wait_for()
        await s.locator('[data-setup="quellen"] small', has_text="Quellen").wait_for()
        assert await abschnitt(s).count() == 0
