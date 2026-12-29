"""Zeitleiste im Vorgang als Chat aus den Originalnachrichten (Issue #574, Umbau Design Schritt 11).

Maßgeblich ist die Seite „Inbox und Vorgänge: gültiges Design“ (Kommentar in #566): Kopf „Zeitleiste · N Nachrichten“, die Karte aus
Schritt 2 (andere links in Weiß, eigene rechts in Grün, Dienst-Zeichen), das Neueste oben, unten „N ältere zeigen“; ein Tipp auf eine
Nachricht zeigt das genaue Datum und „Gehört nicht dazu“. Alle Daten sind erfunden (Beispielmonat, tests/beispiel.py).
"""
import os

import pytest

from test_oberflaeche import BROWSER, HANDY, RECHNER, dienst, seite, t  # noqa: F401 – dienst ist eine Fixture
from test_oberflaeche_vorgaenge import monat, umzug  # noqa: F401 – Fixtures (Beispielmonat, Vorgang mit zwei Nachrichten)
from test_vorgaenge_web import _faden


def _bild(name, browser):
    return os.environ.get("ZEITLEISTE_BILDER") and browser == BROWSER[0] and os.path.join(os.environ["ZEITLEISTE_BILDER"], name)


def _zeitfolge(speicher, ids):
    """Die Nummern, älteste zuerst (nach Zeit, dann Nummer)."""
    return [m["id"] for m in sorted((speicher.nachricht(i) for i in ids), key=lambda m: (m["zeit"], m["id"]))]


def test_die_seite_liefert_die_ersten_nachrichten_mit_kanal_und_die_aelteren_auf_wunsch(umzug):
    speicher, v, u, n = umzug
    chat = speicher.vorgang_seite(v)["chat"]
    assert chat["gesamt"] == 2 and chat["weiter"] is None
    assert [m["id"] for m in chat["nachrichten"]] == _zeitfolge(speicher, n[:2])  # zeitlich geordnet, mit dem Originaltext
    assert all(m["text"] and m["kanal"] for m in chat["nachrichten"])
    alt, neu = _zeitfolge(speicher, n[:2])
    erste = speicher.vorgang_chat(v, anzahl=1)
    assert [m["id"] for m in erste["nachrichten"]] == [neu] and erste["weiter"] == neu
    zweite = speicher.vorgang_chat(v, vor=erste["weiter"], anzahl=1)
    assert [m["id"] for m in zweite["nachrichten"]] == [alt] and zweite["weiter"] is None


@pytest.mark.parametrize("browser", BROWSER)
@pytest.mark.parametrize("groesse", [HANDY, RECHNER])
async def test_zeitleiste_ist_ein_chat_aus_den_originalnachrichten(dienst, umzug, browser, groesse):
    speicher, v, u, n = umzug
    original = {m: speicher.nachricht(m)["text"] for m in n[:2]}
    async with seite(dienst, browser, groesse, angemeldet=True, pfad=f"/#/vorgaenge/{v}") as s:
        abschnitt = s.locator('[data-abschnitt="zeitleiste"]')
        await abschnitt.locator("li").first.wait_for()
        assert await abschnitt.locator("h2").inner_text() == t("web.vorgaenge.zeitleiste_viele").replace("{n}", "2")
        karten = abschnitt.locator("li > .eine-karte.chat")
        assert await karten.count() == 2 and await abschnitt.locator("li .karte-zeichen [data-dienst]").count() == 2
        text = await abschnitt.inner_text()
        assert all(o.strip()[:30] in text for o in original.values())  # der Originaltext, kein Auszug
        assert "Schlüsselübergabe Fr 10:00, Ausweis" not in text and await abschnitt.locator("a.beleg").count() == 0
        assert await abschnitt.locator("button.nicht-dazu").count() == 0 and await abschnitt.locator(".genau").count() == 0  # erst nach dem Tipp
        ids = await karten.evaluate_all("(a) => a.map((k) => Number(k.dataset.id))")
        assert ids == _zeitfolge(speicher, n[:2])[::-1]  # das Neueste oben
        assert await abschnitt.locator("button.mehr").is_hidden()  # weniger als sechs: nichts weiter zu zeigen
        if _bild(f"zeitleiste-{groesse['width']}.png", browser):
            await abschnitt.scroll_into_view_if_needed()
            await abschnitt.screenshot(path=_bild(f"zeitleiste-{groesse['width']}.png", browser))


@pytest.mark.parametrize("browser", BROWSER)
async def test_tipp_zeigt_datum_und_gehoert_nicht_dazu(dienst, umzug, browser):
    speicher, v, u, n = umzug
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad=f"/#/vorgaenge/{v}") as s:
        abschnitt = s.locator('[data-abschnitt="zeitleiste"]')
        karte = abschnitt.locator("li > .eine-karte").first
        await karte.wait_for()
        await karte.locator(".text").first.click()
        assert await karte.locator(".genau").count() == 1
        knopf = karte.get_by_role("button", name=t("web.vorgaenge.gehoert_nicht_dazu"))
        assert (await knopf.bounding_box())["height"] >= 44
        if _bild("zeitleiste-tipp.png", browser):
            await karte.scroll_into_view_if_needed()
            await abschnitt.screenshot(path=_bild("zeitleiste-tipp.png", browser))
        gewaehlt = int(await karte.get_attribute("data-id"))
        await knopf.click()
        linie = abschnitt.locator(".trennstelle")   # die Linie an der Trennstelle mit „Rückgängig“ (#616), dann blendet alles aus
        await linie.wait_for()
        assert t("web.vorgaenge.nicht_mehr_linie").split("„")[0] in await linie.inner_text()
        await s.wait_for_function("() => document.querySelectorAll('[data-abschnitt=zeitleiste] li').length === 1", timeout=15000)
        assert await abschnitt.locator("h2").inner_text() == t("web.vorgaenge.zeitleiste_eine").replace("{n}", "1")
    assert gewaehlt not in speicher.vorgang(v)["belege"]
    # ein zweiter Tipp blendet Datum und Knopf wieder aus
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad=f"/#/vorgaenge/{v}") as s:
        karte = s.locator('[data-abschnitt="zeitleiste"] li > .eine-karte').first
        await karte.wait_for()
        await karte.locator(".text").first.click()
        await karte.locator(".text").first.click()
        assert await karte.locator(".genau, .nicht-dazu").count() == 0


@pytest.mark.parametrize("browser", BROWSER)
async def test_aeltere_zeigen_laedt_den_rest(dienst, monat, browser):
    speicher, _ = monat
    u, n = _faden(speicher)
    alle = [m for x in speicher.unterhaltungen(anzahl=200, fuer_claude=True)["unterhaltungen"]
            for m in (y["id"] for y in speicher.nachrichten(x["id"], anzahl=200, fuer_claude=True)["nachrichten"])]
    assert len(alle) > 8
    v = speicher.vorgang_anlegen("Sammelvorgang", alle[:8])["id"]
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad=f"/#/vorgaenge/{v}") as s:
        abschnitt = s.locator('[data-abschnitt="zeitleiste"]')
        await abschnitt.locator("li").first.wait_for()
        assert await abschnitt.locator("h2").inner_text() == t("web.vorgaenge.zeitleiste_viele").replace("{n}", "8")
        assert await abschnitt.locator("li").count() == 5
        mehr = abschnitt.locator("button.mehr")
        assert await mehr.inner_text() == t("web.unterhaltung.aeltere").replace("{n}", "3")
        if _bild("zeitleiste-aeltere.png", browser):
            await abschnitt.screenshot(path=_bild("zeitleiste-aeltere.png", browser))
        await mehr.click()
        await s.wait_for_function("() => document.querySelectorAll('[data-abschnitt=zeitleiste] li').length === 8")
        assert await mehr.is_hidden()
        ids = await abschnitt.locator("li > .eine-karte").evaluate_all("(a) => a.map((k) => Number(k.dataset.id))")
        assert ids == _zeitfolge(speicher, alle[:8])[::-1]
