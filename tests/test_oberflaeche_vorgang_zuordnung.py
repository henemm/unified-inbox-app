"""„Gehört nicht dazu“ im echten Browser (#418, Teil von #426): Der Betreiber nimmt eine zugeordnete Nachricht aus dem Vorgang; sie
kommt nie wieder hinein. Alle Daten sind erfunden."""
from datetime import date, timedelta

import pytest

import beispiel
from inbox.regeln import Fehler
from test_oberflaeche import BROWSER, HANDY, RECHNER, axe_modul, dienst, seite, t  # noqa: F401 – dienst ist eine Fixture
from test_vorgaenge_web import _faden


@pytest.fixture
def monat(speicher):
    tag = date.today() - timedelta(days=27)
    nummern = beispiel.anlegen(speicher, (tag - timedelta(days=tag.weekday())).isoformat())
    return speicher, nummern


@pytest.fixture
def zugeordnet(monat):
    """Ein Vorgang mit einem Auszug aus der Anlage und einer von Claude zugeordneten Nachricht aus einer anderen Unterhaltung."""
    speicher, _ = monat
    _, n = _faden(speicher)
    andere = next(m for m in beispiel_nachrichten(speicher) if speicher.nachricht(m, fuer_claude=True)["unterhaltung"]
                  != speicher.nachricht(n[0], fuer_claude=True)["unterhaltung"])
    v = speicher.vorgang_anlegen("Umzug Büro Hafenstraße 12", n[:2])["id"]
    speicher.extrakt_setzen(n[0], "Schlüsselübergabe Fr 10:00.", vorgang=v)
    speicher.vorgang_zuordnen(v, andere, [n[0]], "Nennt dieselbe Schlüsselübergabe.")
    speicher.extrakt_setzen(andere, "Ida hilft beim Tragen.")
    return speicher, v, n, andere


def beispiel_nachrichten(speicher):
    return [m["id"] for u in speicher.unterhaltungen(anzahl=200, fuer_claude=True)["unterhaltungen"]
            for m in speicher.nachrichten(u["id"], anzahl=200, fuer_claude=True)["nachrichten"] if m["richtung"] == "eingehend"]


@pytest.mark.parametrize("browser", BROWSER)
async def test_gehoert_nicht_dazu_nimmt_die_nachricht_aus_dem_vorgang(dienst, zugeordnet, browser):
    speicher, v, n, andere = zugeordnet
    async with seite(dienst, browser, RECHNER, angemeldet=True, pfad=f"/#/vorgaenge/{v}") as s:
        zeit = s.locator('[data-abschnitt="zeitleiste"] li')
        await zeit.nth(1).wait_for()
        assert await zeit.count() == 2
        assert "Nennt dieselbe Schlüsselübergabe." in await s.locator('[data-abschnitt="zeitleiste"]').inner_text()
        zeile = s.locator('[data-abschnitt="zeitleiste"] li', has_text="Ida hilft beim Tragen.")
        await zeile.get_by_role("button", name=t("web.vorgaenge.gehoert_nicht_dazu")).click()
        await s.wait_for_function("() => document.querySelectorAll('[data-abschnitt=zeitleiste] li').length === 1")
        assert "Ida hilft" not in await s.locator('[data-abschnitt="zeitleiste"]').inner_text()
    assert andere not in speicher.vorgang(v)["belege"]
    with pytest.raises(Fehler) as f:   # sie kommt nie wieder
        speicher.vorgang_zuordnen(v, andere, [n[0]], "Nochmal versucht.")
    assert f.value.code == "zuordnung_zurueckgenommen"
    assert speicher.vorgang_zuordnung_kandidaten(andere, fuer_claude=True) == []


@pytest.mark.parametrize("browser", BROWSER)
async def test_am_handy_ist_der_knopf_erreichbar(dienst, zugeordnet, browser):
    speicher, v, n, andere = zugeordnet
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad=f"/#/vorgaenge/{v}") as s:
        knopf = s.get_by_role("button", name=t("web.vorgaenge.gehoert_nicht_dazu")).first
        await knopf.wait_for()
        box = await knopf.bounding_box()
        assert box["height"] >= 44
