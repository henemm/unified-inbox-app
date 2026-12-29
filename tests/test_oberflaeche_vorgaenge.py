"""Seite Vorgänge im echten Browser (#333, Teil von #296, Epic #287; freigegebener Entwurf aus #287). Alle Daten sind erfunden."""
import asyncio
import os
from datetime import date, datetime, timedelta, timezone

import pytest

import beispiel
from test_oberflaeche import BROWSER, HANDY, RECHNER, axe_modul, dienst, seite, t  # noqa: F401 – dienst ist eine Fixture
from test_vorgaenge_web import _bewerten, _faden


@pytest.fixture
def monat(speicher):
    tag = date.today() - timedelta(days=27)
    nummern = beispiel.anlegen(speicher, (tag - timedelta(days=tag.weekday())).isoformat())
    return speicher, nummern


@pytest.fixture
def umzug(monat):
    """Ein Vorgang mit Akte, zwei Auszügen, offener Frist und neuer Nachricht; dazu ein zweiter ohne Akte."""
    speicher, _ = monat
    u, n = _faden(speicher)
    v = speicher.vorgang_anlegen("Umzug Büro Hafenstraße 12", n[:2])["id"]
    p = speicher.personen(fuer_claude=True)[0]["id"]
    speicher.extrakt_setzen(n[0], "Schlüsselübergabe Fr 10:00, Ausweis mitbringen.", person=p, vorgang=v)
    speicher.extrakt_setzen(n[1], "Angebot der Umzugsfirma fehlt noch.", vorgang=v)
    speicher.akte_schreiben("vorgang", v, "Offen: Angebot fehlt, **bis 1.2.** wird es knapp.\nAm Zug: **Du:** Schlüsselübergabe bestätigen.\n"
                            "Nächster Schritt: Umzugsfirma anrufen.\nSchlüsselübergabe Fr 10:00 im Büro, Details: https://beispiel.test/umzug", n[:2])
    ende = (date.today() + timedelta(days=5)).isoformat()
    speicher.bewertung_setzen(u, {"kurzfassung": "Kurz.", "einschaetzung": "wartet_auf_dich", "wichtig": False, "grund": "g",
                                  "kernpunkte": [{"art": "frist", "text": "Vertrag", "datum": ende}]}, n[:1])
    gestern = (datetime.now(timezone.utc) - timedelta(hours=20)).strftime("%Y-%m-%dT%H:%M:%SZ")
    speicher.db.execute("UPDATE nachrichten SET zeit = ? WHERE id IN (?, ?) AND richtung = 'eingehend'", (gestern, n[0], n[1]))
    # Ein zweiter Vorgang aus einer anderen Unterhaltung, ebenfalls mit einer neuen eingehenden Nachricht, ohne Am Zug und ohne Akte
    zweite = next(x["id"] for x in speicher.unterhaltungen(anzahl=200, fuer_claude=True)["unterhaltungen"] if x["id"] != u)
    m = next(x for x in speicher.nachrichten(zweite, anzahl=200, fuer_claude=True)["nachrichten"] if x["richtung"] == "eingehend")["id"]
    w = speicher.vorgang_anlegen("Nordlicht Büroumbau", [m], anlass="Gehört zusammen.")["id"]
    speicher.extrakt_setzen(m, "Vertrag liegt zur Prüfung vor.", vorgang=w)
    speicher.db.execute("UPDATE nachrichten SET zeit = ? WHERE id = ?", (gestern, m))
    return speicher, v, u, n


@pytest.mark.parametrize("browser", BROWSER)
async def test_navigation_liste_und_vorgang_am_rechner(dienst, umzug, browser):
    speicher, v, u, n = umzug
    async with seite(dienst, browser, RECHNER, angemeldet=True, pfad="/#/vorgaenge") as s:
        nav = s.get_by_role("navigation")
        await nav.get_by_role("link", name=t("web.nav.vorgaenge")).wait_for()
        assert (await nav.locator("a[aria-current=page]").inner_text()).startswith(t("web.nav.vorgaenge"))
        await s.locator(".vorgang-liste li").first.wait_for()
        zeile = s.locator(".vorgang-liste li").first
        text = await zeile.inner_text()
        assert "Umzug Büro Hafenstraße 12" in text and t("web.vorgaenge.zustand.du") in text and "Vertrag" in text
        assert await zeile.locator(".marke-neu").count() <= 1
        # Am Rechner steht der erste Vorgang schon rechts; Stand heute mit Zeilen und Belegen, Zeitleiste mit Beleg je Auszug
        await s.locator('[data-abschnitt="stand"] .akte-zeile').first.wait_for()
        stand = s.locator('[data-abschnitt="stand"]')
        assert t("web.vorgaenge.stand_heute") in await stand.inner_text()
        namen = await stand.locator(".akte-name").all_inner_texts()
        assert namen == ["Offen", "Am Zug", "Nächster Schritt"]  # Uhrzeit und Adresse machen keine Kopfzeile
        assert "Fr 10:00 im Büro" in await stand.locator(".akte-wert").last.inner_text()
        assert await stand.locator("b").all_inner_texts() == ["bis 1.2.", "Du:"]
        assert await stand.locator("a.beleg").count() == 0  # die Belege stehen als „2 Belege“ in der leisen Zeile (#571)
        assert t("web.vorgaenge.belege_viele").replace("{n}", "2") in await stand.locator(".stand-fuss").inner_text()
        zeit = s.locator('[data-abschnitt="zeitleiste"] li')
        assert await zeit.count() == 2
        if os.environ.get("VORGAENGE_BILDER") and browser == BROWSER[0]:
            await s.screenshot(path=os.path.join(os.environ["VORGAENGE_BILDER"], "vorgaenge-rechner.png"), full_page=True)
        assert "Schlüsselübergabe Fr 10:00" in await s.locator('[data-abschnitt="zeitleiste"]').inner_text()
        href = await zeit.first.locator("a.beleg").get_attribute("href")
        assert href.startswith("#/unterhaltung/") and "/nachricht/" in href
        # Geöffnet: die Lesemarke ist gesetzt; der zweite Vorgang ist noch neu, also bleibt der Punkt an der Navigation
        for _ in range(50):  # das Setzen der Lesemarke läuft nach dem Zeichnen
            if {z["id"]: z["neu"] for z in speicher.vorgaenge_seite()}[v] == 0:
                break
            await asyncio.sleep(0.1)
        assert {z["id"]: z["neu"] for z in speicher.vorgaenge_seite()}[v] == 0
        zweiter = s.locator(".vorgang-liste li").nth(1)
        assert await zweiter.locator(".marke-neu").count() == 1 and await s.locator("nav b.neu").inner_text() == "2"  # die Zahl zählt „Heute dran“ (#420)
        await zweiter.locator("a").click()
        await s.wait_for_function("() => !document.querySelector('.marke-neu')")
        assert all(z["neu"] == 0 for z in speicher.vorgaenge_seite())


@pytest.mark.parametrize("browser", BROWSER)
async def test_am_handy_erst_liste_dann_vorgang_und_zurueck(dienst, umzug, browser):
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad="/#/vorgaenge") as s:
        await s.locator(".vorgang-liste li").first.wait_for()
        assert not await s.locator(".detail").is_visible()
        assert await s.locator(".marke-neu").count() == 2
        if os.environ.get("VORGAENGE_BILDER") and browser == BROWSER[0]:
            await s.screenshot(path=os.path.join(os.environ["VORGAENGE_BILDER"], "vorgaenge-handy-liste.png"), full_page=True)
        await s.locator(".vorgang-liste a").first.click()
        await s.locator('[data-abschnitt="stand"]').wait_for()
        assert s.url.endswith("/#/vorgaenge/" + await s.locator(".vorgang-liste li").first.get_attribute("data-vorgang"))
        assert not await s.locator(".vorgang-liste").is_visible()
        if os.environ.get("VORGAENGE_BILDER") and browser == BROWSER[0]:
            await s.screenshot(path=os.path.join(os.environ["VORGAENGE_BILDER"], "vorgaenge-handy-vorgang.png"), full_page=True)
        await s.get_by_role("link", name="‹ " + t("web.nav.vorgaenge")).click()
        await s.locator(".vorgang-liste").wait_for()
        assert await s.locator(".marke-neu").count() == 1  # der geöffnete ist nicht mehr neu, der andere schon


@pytest.mark.parametrize("browser", BROWSER)
async def test_ohne_vorgaenge_steht_ein_leerer_zustand(dienst, monat, browser):
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad="/#/vorgaenge") as s:
        await s.get_by_text(t("web.vorgaenge.leer")).wait_for()
        assert await s.locator("nav b.neu").count() == 0


@pytest.mark.parametrize("browser", BROWSER)
async def test_vorgang_ohne_akte_und_ohne_claude_sicht(dienst, monat, browser):
    speicher, _ = monat
    u, n = _faden(speicher)
    speicher.vorgang_anlegen("Ohne Stand", n[:2])
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad="/#/vorgaenge/1") as s:
        await s.get_by_text(t("web.vorgaenge.keine_akte")).wait_for()
        assert await s.locator('[data-abschnitt="zeitleiste"] p.leise').inner_text() == t("web.vorgaenge.zeitleiste_leer")


async def test_barrierefrei_in_beiden_groessen(dienst, umzug):
    for groesse in (HANDY, RECHNER):
        async with seite(dienst, "chromium", groesse, angemeldet=True, pfad="/#/vorgaenge/1") as s:
            await s.locator('[data-abschnitt="stand"]').wait_for()
            ergebnis = await axe_modul.Axe().run(s)
            assert ergebnis.response["violations"] == [], ergebnis.generate_report()
