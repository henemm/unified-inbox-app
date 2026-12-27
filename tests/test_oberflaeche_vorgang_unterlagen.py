"""Vorgang im echten Browser: Unterlagen und Termine (#424, Epic #426). Alle Daten sind erfunden."""
import os

import pytest

from test_oberflaeche import BROWSER, HANDY, RECHNER, axe_modul, dienst, seite, t  # noqa: F401 – dienst ist eine Fixture


@pytest.fixture
def baustelle(monat):
    speicher, _ = monat
    sichtbar = {m["id"] for u in speicher.unterhaltungen(anzahl=200, fuer_claude=True)["unterhaltungen"]
                for m in speicher.nachrichten(u["id"], anzahl=200, fuer_claude=True)["nachrichten"]}
    nachrichten = [z[0] for z in speicher.db.execute(
        "SELECT n.id FROM nachrichten n WHERE EXISTS (SELECT 1 FROM anhaenge a WHERE a.nachricht_id = n.id AND a.art = 'application/pdf')"
        " ORDER BY n.zeit, n.id") if z[0] in sichtbar]
    v = speicher.vorgang_anlegen("Baustelle Lindenhof", nachrichten[:2])["id"]
    kal = speicher.konto_anlegen({"kanal": "kalender", "kurzname": "kal-baustelle", "bezeichnung": "Kalender Baustelle"})["id"]
    termin = speicher.termin_aufnehmen(kal, {"kennung": "begehung-9", "titel": "Begehung Lindenhof", "beginn": "2099-02-03T09:00:00Z", "ort": "Hafenstraße 12"})["termin"]
    speicher.db.execute("INSERT INTO herkunft (termin_id, nachricht_id, stufe, grundlage, wer, am) VALUES (?, ?, 'sicher', 'test', 'dienst', '2027-01-01T00:00:00Z')",
                        (termin, nachrichten[0]))
    leer = [z[0] for z in speicher.db.execute(
        "SELECT n.id FROM nachrichten n WHERE NOT EXISTS (SELECT 1 FROM anhaenge a WHERE a.nachricht_id = n.id) AND NOT EXISTS"
        " (SELECT 1 FROM herkunft h WHERE h.nachricht_id = n.id) ORDER BY n.id LIMIT 2")]
    ohne = speicher.vorgang_anlegen("Ohne Anhänge", leer)["id"]
    return speicher, v, ohne, termin, nachrichten[:2]


@pytest.mark.parametrize("browser", BROWSER)
@pytest.mark.parametrize("groesse", [RECHNER, HANDY])
async def test_unterlagen_und_termine_stehen_am_vorgang(dienst, baustelle, browser, groesse):
    speicher, v, ohne, termin, n = baustelle
    async with seite(dienst, browser, groesse, angemeldet=True, pfad=f"/#/vorgaenge/{v}") as s:
        unterlagen = s.locator('[data-abschnitt="unterlagen"]')
        await unterlagen.wait_for()
        assert t("web.vorgaenge.unterlagen") in await unterlagen.locator("h2").inner_text()
        namen = [z[0] for z in speicher.db.execute("SELECT name FROM anhaenge WHERE nachricht_id IN (?, ?)", n)]
        gezeigt = await unterlagen.locator("li .titel").all_inner_texts()
        assert sorted(gezeigt) == sorted(namen)
        erste = unterlagen.locator("li").first
        assert t("web.vorgaenge.beleg") in await erste.inner_text()
        href = await erste.locator("a.beleg").get_attribute("href")
        assert href.startswith("#/unterhaltung/") and "/nachricht/" in href
        termine = s.locator('[data-abschnitt="termine"]')
        assert t("web.vorgaenge.termine") in await termine.locator("h2").inner_text()
        text = await termine.inner_text()
        assert "Begehung Lindenhof" in text and "Hafenstraße 12" in text
        assert await termine.locator("a.termin").first.get_attribute("href") == f"#/termine/{termin}"
        assert (await termine.locator("a.beleg").first.get_attribute("href")).startswith("#/unterhaltung/")
        if os.environ.get("VORGAENGE_BILDER") and browser == BROWSER[0]:
            await s.screenshot(path=os.path.join(os.environ["VORGAENGE_BILDER"], f"vorgang-unterlagen-{groesse['width']}.png"), full_page=True)


@pytest.mark.parametrize("browser", BROWSER)
async def test_ohne_anhaenge_und_termine_fehlen_die_abschnitte(dienst, baustelle, browser):
    _, _, ohne, _, _ = baustelle
    async with seite(dienst, browser, RECHNER, angemeldet=True, pfad=f"/#/vorgaenge/{ohne}") as s:
        await s.locator('[data-abschnitt="zeitleiste"]').wait_for()
        assert await s.locator('[data-abschnitt="unterlagen"], [data-abschnitt="termine"]').count() == 0


async def test_barrierefrei_in_beiden_groessen(dienst, baustelle):
    _, v, _, _, _ = baustelle
    for groesse in (HANDY, RECHNER):
        async with seite(dienst, "chromium", groesse, angemeldet=True, pfad=f"/#/vorgaenge/{v}") as s:
            await s.locator('[data-abschnitt="unterlagen"]').wait_for()
            ergebnis = await axe_modul.Axe().run(s)
            assert ergebnis.response["violations"] == [], ergebnis.generate_report()
