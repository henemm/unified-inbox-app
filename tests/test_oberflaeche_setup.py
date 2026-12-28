"""Setup als Übersicht mit Unterseiten (#521, Entwurf A) im echten Browser. Alle Daten sind erfunden."""
import json

import pytest

from inbox import texte
from test_oberflaeche import BROWSER, HANDY, RECHNER, axe_modul, dienst, seite, t  # noqa: F401 – dienst ist eine Fixture
from test_oberflaeche_leiste import _stoerung

ZEILEN = ["quellen", "gruppen", "antworten", "gelernt", "mitteilungen", "zugaenge", "geraete"]
TITEL = {"quellen": "Quellen", "gruppen": "Gruppen", "antworten": "Antworten", "gelernt": "Gelernt", "mitteilungen": "Mitteilungen",
         "zugaenge": "Zugänge von Claude", "geraete": "Geräte"}


def zeile(s, name):
    return s.locator(f'[data-setup="{name}"]')


async def mit_stand(s, name):
    await s.wait_for_function("(n) => document.querySelector(`[data-setup=${n}] small`)?.textContent", arg=name)
    return await zeile(s, name).inner_text()


@pytest.mark.parametrize("browser", BROWSER)
async def test_uebersicht_nennt_je_bereich_den_stand(dienst, monat, browser):
    speicher, _ = monat
    _stoerung(speicher, 1)
    speicher.zugang_anlegen("claude_app", "Claude-App")
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad="/#/einstellungen") as s:
        await zeile(s, "geraete").wait_for()
        assert await s.locator("[data-setup]").evaluate_all("(a) => a.map((e) => e.dataset.setup)") == ZEILEN
        assert await s.locator(".setup-uebersicht h2").all_inner_texts() == ["Nachrichten", "Zugang und Geräte", "Diese App"]
        quellen = await mit_stand(s, "quellen")
        assert "1 gestört" in quellen and "ohne Verbindung" in quellen
        gruppen = await mit_stand(s, "gruppen")
        assert "1 von 3 eingelesen" in gruppen and "1 neu" in gruppen
        assert t("web.antworten.vorbereiten") in await mit_stand(s, "antworten")
        assert t("web.gelernt.einstieg_leer") in await mit_stand(s, "gelernt")
        assert "1 verbunden" in await mit_stand(s, "zugaenge")
        assert "1 angemeldet" in await mit_stand(s, "geraete")
        assert await s.locator("main .karte:visible").count() == 0  # keine Karten mehr auf der Übersicht
        # Kurz: weniger als zwei Bildschirme statt gut acht.
        assert await s.evaluate("() => document.documentElement.scrollHeight") < 2 * HANDY["height"]


@pytest.mark.parametrize("browser", BROWSER)
async def test_jede_zeile_oeffnet_ihre_unterseite_und_zurueck(dienst, monat, browser):
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad="/#/einstellungen") as s:
        for name in ZEILEN:
            await zeile(s, name).click()
            await s.get_by_role("heading", level=1, name=TITEL[name], exact=True).wait_for()
            assert await s.evaluate("() => location.hash") == "#/einstellungen/" + name
            assert await s.title() == TITEL[name]
            assert await s.evaluate("() => scrollY") == 0
            assert not await zeile(s, "quellen").is_visible()  # am Handy eines von beiden
            assert await s.locator(".kopf-setup").get_attribute("aria-current") == "page"
            await s.get_by_role("link", name="‹ Setup").click()
            await s.get_by_role("heading", level=1, name="Setup", exact=True).wait_for()
            assert await zeile(s, name).is_visible()
        await s.go_back()  # auch die Taste „Zurück“ des Geräts
        await s.get_by_role("heading", level=1, name=TITEL["geraete"], exact=True).wait_for()


@pytest.mark.parametrize("browser", BROWSER)
async def test_am_rechner_uebersicht_links_seite_daneben(dienst, monat, browser):
    async with seite(dienst, browser, RECHNER, angemeldet=True, pfad="/#/einstellungen") as s:
        await s.get_by_role("heading", level=1, name="Quellen", exact=True).wait_for()  # nie eine leere Fläche
        assert await s.evaluate("() => location.hash") == "#/einstellungen" and await s.title() == "Setup"
        assert await zeile(s, "quellen").get_attribute("aria-current") == "true"
        await zeile(s, "geraete").click()
        await s.get_by_role("heading", level=1, name="Geräte", exact=True).wait_for()
        assert await zeile(s, "quellen").is_visible() and await zeile(s, "geraete").get_attribute("aria-current") == "true"
        assert await s.locator("[data-setup][aria-current]").count() == 1
        links, rechts = await zeile(s, "geraete").bounding_box(), await s.get_by_role("heading", level=1, name="Geräte", exact=True).bounding_box()
        assert rechts["x"] > links["x"] + links["width"]


@pytest.mark.parametrize("browser", BROWSER)
async def test_setup_steht_am_rechner_nur_einmal(dienst, browser):  # V3
    async with seite(dienst, browser, RECHNER, angemeldet=True) as s:
        await s.get_by_role("navigation").wait_for()
        assert not await s.locator(".kopf-setup").is_visible()
        assert await s.get_by_role("link", name="Setup", exact=True).count() == 1


@pytest.mark.parametrize("browser", BROWSER)
async def test_aenderung_rechts_aendert_den_stand_links(dienst, monat, browser):
    async with seite(dienst, browser, RECHNER, angemeldet=True, pfad="/#/einstellungen/gruppen") as s:
        assert "1 neu" in await mit_stand(s, "gruppen")
        await s.locator(".detail .karte", has_text="Laufgruppe Dienstag").get_by_role("button", name="Einlesen", exact=True).click()
        await s.wait_for_function("() => document.querySelector('[data-setup=gruppen]').innerText.includes('2 von 3 eingelesen')")
        assert "neu" not in await zeile(s, "gruppen").inner_text()


@pytest.mark.parametrize("browser", BROWSER)
async def test_faellt_eine_abfrage_aus_bleibt_der_rest(dienst, monat, browser):
    async with seite(dienst, browser, RECHNER, angemeldet=True, worker=False) as s:
        await s.route("**/api/gruppen", lambda r: r.fulfill(status=500, body=json.dumps({})))
        await s.evaluate("() => { location.hash = '#/einstellungen/gruppen'; }")
        await s.locator(".detail .ortzeile", has_text=t("web.fehler")).wait_for()
        assert await mit_stand(s, "quellen") and await zeile(s, "gruppen").is_visible()
        await zeile(s, "quellen").click()
        await s.locator(".detail .karte").first.wait_for()


@pytest.mark.parametrize("browser", BROWSER)
async def test_eigenes_geraet_mit_vorrat_andere_darunter(dienst, monat, browser):
    from test_oberflaeche_einstellungen import zweites_geraet
    zweites_geraet(dienst)
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad="/#/einstellungen/geraete") as s:
        await s.get_by_role("heading", level=2, name="Andere Geräte").wait_for()
        assert await s.locator(".detail h2").all_inner_texts() == ["Dieses Gerät", "Andere Geräte"]
        dieses = s.locator(".detail .karte", has_text="Telefon Dachs")
        assert await dieses.get_by_role("button", name=t("web.einstellungen.entziehen")).count() == 0
        assert await dieses.locator(".vorrat-karte").count() == 1


@pytest.mark.parametrize("ziel,adresse", [("quelle", "quellen"), ("probe", "mitteilungen")])
def test_mitteilung_fuehrt_auf_die_unterseite(ziel, adresse):  # V4
    from pathlib import Path
    worker = (Path(__file__).parent.parent / "inbox/oberflaeche/sw.js").read_text()
    assert f"{ziel}: '#/einstellungen/{adresse}'" in worker


def test_texte_nennen_den_neuen_ort():
    assert "Setup › Geräte › Gerät hinzufügen" in t("web.erstes.satz")
    assert "Setup › Devices › Add device" in texte.text("en", "web.erstes.satz")
    assert "unter „Gruppen“" in t("web.mitteilungen.satz") and "hier" not in t("web.mitteilungen.satz")


@pytest.mark.parametrize("browser", BROWSER)
async def test_masse_und_barrierefreiheit(dienst, monat, browser):
    speicher, _ = monat
    _stoerung(speicher, 1)
    speicher.zugang_anlegen("claude_app", "Claude-App")
    for groesse, farben in ((HANDY, "light"), (RECHNER, "light"), (HANDY, "dark")):
        async with seite(dienst, browser, groesse, angemeldet=True, farben=farben, pfad="/#/einstellungen") as s:
            await mit_stand(s, "geraete")
            for name in ["", *ZEILEN]:
                await s.evaluate("(n) => { location.hash = '#/einstellungen' + (n && '/' + n); }", name)
                await s.get_by_role("heading", level=1, name=TITEL.get(name, "Setup"), exact=True).wait_for()
                await s.wait_for_timeout(150)
                fehler = await s.evaluate("""() => {
                  const f = [], de = document.documentElement;
                  if (de.scrollWidth > de.clientWidth) f.push('seitwärts rollbar');
                  for (const e of document.querySelectorAll('main a, main button, main input, main select')) {
                    const r = e.getBoundingClientRect();
                    if (r.width && r.height < 44) f.push('zu niedrig: ' + e.textContent.trim() + ' ' + r.height);
                  }
                  return f;
                }""")
                assert not fehler, (name, groesse, fehler)
                verstoesse = [(v["id"], v["help"]) for v in (await axe_modul.Axe().run(s)).response["violations"]]
                assert not verstoesse, (name, farben, verstoesse)
