"""Setup als Übersicht mit Unterseiten (#521, Entwurf A) im echten Browser. Alle Daten sind erfunden."""
import asyncio
import json

import pytest

from inbox import texte
from test_oberflaeche import BROWSER, HANDY, RECHNER, axe_modul, dienst, seite, t  # noqa: F401 – dienst ist eine Fixture
from test_oberflaeche_frisch import grundlage_abwarten
from test_oberflaeche_gelernt import mit_regeln
from test_oberflaeche_leiste import _stoerung
from test_oberflaeche_vorrat import vorrat_gefuellt

ZEILEN = ["quellen", "gruppen", "antworten", "gelernt", "mitteilungen", "zugaenge", "geraete", "installieren", "neu"]
TITEL = {"quellen": "Quellen", "gruppen": "Gruppen", "antworten": "Antworten", "gelernt": "Gelernt", "mitteilungen": "Mitteilungen",
         "zugaenge": "Zugänge von Claude", "geraete": "Geräte", "installieren": "Als App installieren", "neu": "Was ist neu"}


async def _spaet(route):
    await asyncio.sleep(1)
    await route.continue_()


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
        assert "Zuletzt am " in await mit_stand(s, "neu")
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
        await s.get_by_role("heading", level=1, name=TITEL[ZEILEN[-1]], exact=True).wait_for()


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
    # #523 (Wahl B): der Satz erklärt „wichtig“ und die Ruhezeit am Gerät; der Hinweis auf „Gruppen“ entfiel mit den neuen Anlässen
    assert "Fokus" in t("web.mitteilungen.satz") and "hier" not in t("web.mitteilungen.satz")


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


# ---- Verbesserungen V1, V2, V5 ---------------------------------------------------------------------------------------

@pytest.mark.parametrize("browser", BROWSER)
async def test_gestoerte_quelle_steht_oben_rot_mit_grund(dienst, monat, browser):  # V1
    speicher, _ = monat
    letzte = speicher.konten()[-1]
    speicher.konto_zustand_setzen(letzte["id"], "gestoert", "schluessel")
    speicher.konto_zustand_setzen(speicher.konten()[0]["id"], "laeuft")
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad="/#/einstellungen/quellen") as s:
        erste = s.locator(".detail .karte").first
        await erste.wait_for()
        text = await erste.inner_text()
        assert letzte["bezeichnung"] in text and t("stoerung.schluessel") in text
        assert await s.locator(".detail .grundzeile").count() == 1  # nur die gestörte nennt einen Grund
        farbe = "(e) => getComputedStyle(e).color"
        rot, gruen = s.locator(".detail .marke", has_text="gestört").first, s.locator(".detail .marke", has_text="läuft").first
        assert await rot.evaluate(farbe) != await gruen.evaluate(farbe)
        assert not (await axe_modul.Axe().run(s)).response["violations"]


def test_stoerungstexte_verweisen_nicht_auf_einstellungen():  # V1: die App hat dafür keine Stelle
    for sprache, wort in (("de", "Einstellungen"), ("en", "settings")):
        for schluessel, text in texte.KATALOGE[sprache].items():
            if schluessel.startswith("stoerung."):
                assert wort not in text, schluessel


@pytest.mark.parametrize("browser", BROWSER)
async def test_entschiedene_gruppen_als_schmale_zeilen_mit_schalter(dienst, monat, browser):  # V2
    speicher, nummern = monat
    familie = nummern["gruppen"]["Familie Sommer"]
    wahl = lambda: next(g for g in speicher.gruppen() if g["id"] == familie)["ausgewaehlt"]  # noqa: E731
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad="/#/einstellungen/gruppen") as s:
        zeile_ = s.locator(".gruppen-zeile", has_text="Familie Sommer")
        await zeile_.wait_for()
        assert await s.locator(".detail h2").all_inner_texts() == ["Noch nicht entschieden · 1", "Entschieden · 2"]
        assert (await zeile_.bounding_box())["height"] <= 80  # heute rund 130
        schalter = zeile_.get_by_role("switch")
        assert await schalter.get_attribute("aria-checked") == "true" and "Familie Sommer" in await schalter.get_attribute("aria-label")
        # Ausschalten fragt erst nach; „Abbrechen“ ändert nichts und der Schalter bleibt an.
        await schalter.click()
        frage = s.get_by_role("alertdialog")
        assert "30 Tagen gelöscht" in await frage.inner_text() and wahl() is True
        assert not (await axe_modul.Axe().run(s)).response["violations"]
        await s.keyboard.press("Escape")
        assert await s.locator('[role="alertdialog"]:not([hidden])').count() == 0
        assert wahl() is True and await schalter.get_attribute("aria-checked") == "true"
        await schalter.click()
        await frage.get_by_role("button", name=t("web.einstellungen.abwahl_ja")).click()
        await s.wait_for_function("() => [...document.querySelectorAll('.gruppen-zeile')].find((z) => z.textContent.includes('Familie Sommer')).querySelector('[role=switch]').ariaChecked === 'false'")
        assert wahl() is False
        await s.wait_for_function("() => document.activeElement?.getAttribute('aria-label')?.includes('Familie Sommer')")  # der Fokus bleibt an der Zeile
        # Einschalten braucht keine Rückfrage.
        await zeile_.get_by_role("switch").click()
        await s.wait_for_function("() => [...document.querySelectorAll('.gruppen-zeile')].find((z) => z.textContent.includes('Familie Sommer')).querySelector('[role=switch]').ariaChecked === 'true'")
        assert wahl() is True


async def test_senden_einrichten_ist_ein_satz_statt_eines_verweises(dienst, monat):  # V5
    async with seite(dienst, "chromium", HANDY, angemeldet=True, pfad="/#/einstellungen/antworten") as s:
        await s.get_by_text(t("web.antworten.senden_einrichten"), exact=True).wait_for()
        assert await s.locator(".detail a[href*='github.com']").count() == 0
    assert "web.antworten.senden_einrichten_ziel" not in texte.KATALOGE["de"]


# ---- Funde der unabhängigen Prüfung (28.12.2026) ---------------------------------------------------------------------

async def test_gelernt_zuruecknehmen_aendert_auch_den_stand_links(dienst, monat):
    mit_regeln(monat[0])
    async with seite(dienst, "chromium", RECHNER, angemeldet=True, pfad="/#/einstellungen/gelernt") as s:
        assert "2 Regeln wirken" in await mit_stand(s, "gelernt")
        regel = s.locator("[data-regel]").first
        await regel.get_by_role("button", name=t("web.gelernt.zuruecknehmen")).click()
        await regel.get_by_role("alertdialog").get_by_role("button", name=t("web.gelernt.zuruecknehmen")).click()
        await s.wait_for_function("() => document.querySelector('[data-setup=gelernt] small').textContent.startsWith('1 Regel')")


async def test_breiter_geworden_zeigt_rechts_die_quellen(dienst, monat):
    async with seite(dienst, "chromium", {"width": 1024, "height": 1366}, angemeldet=True, pfad="/#/einstellungen") as s:
        await mit_stand(s, "quellen")
        assert await s.locator(".detail h1").count() == 0
        await s.set_viewport_size({"width": 1366, "height": 1024})
        await s.locator(".detail h1", has_text="Quellen").wait_for()
        assert await zeile(s, "quellen").get_attribute("aria-current") == "true"


async def test_abmelden_scheitert_meldung_an_der_zeile_und_weg_nach_dem_wechsel(dienst, monat):
    async with seite(dienst, "chromium", HANDY, angemeldet=True, pfad="/#/einstellungen", worker=False) as s:
        await s.route("**/api/anmeldung/abmelden", lambda r: r.fulfill(status=500, body="{}"))
        await s.get_by_role("button", name=t("web.einstellungen.abmelden"), exact=True).click()
        await s.get_by_role("alertdialog").get_by_role("button", name=t("web.vorrat.abmelden_ja")).click()
        await s.locator(".abmelden-zeile .ortzeile", has_text=t("web.fehler")).wait_for()
        await zeile(s, "quellen").click()
        await s.get_by_role("link", name="‹ Setup").click()
        await zeile(s, "quellen").wait_for()
        assert await s.locator('.abmelden-zeile .ortzeile.fehler, [role="alertdialog"]:not([hidden])').count() == 0


async def test_uebersicht_beginnt_oben_auch_nach_gerolltem_eingang(dienst, monat):
    async with seite(dienst, "chromium", {"width": 390, "height": 500}, angemeldet=True) as s:
        await s.locator(".bereiche li").first.wait_for()
        await s.evaluate("() => scrollTo(0, 400)")
        assert await s.evaluate("() => scrollY") > 100
        await s.evaluate("() => { location.hash = '#/einstellungen/geraete'; }")
        await s.get_by_role("link", name="‹ Setup").click()
        await zeile(s, "quellen").wait_for()
        assert await s.evaluate("() => scrollY") == 0


async def test_blockierte_mitteilungen_heissen_auch_links_aus(dienst, monat):
    async with seite(dienst, "chromium", RECHNER, angemeldet=True, worker=False) as s:
        await s.route("**/api/mitteilungen", lambda r: r.fulfill(json={"verfuegbar": True, "angemeldet": True, "schluessel": "AA",
                                                                       "anlaesse": {"ueberblick": True, "person": True, "quelle": True}}))
        await s.evaluate("() => Object.defineProperty(Notification, 'permission', { value: 'denied', configurable: true })")
        await s.evaluate("() => { location.hash = '#/einstellungen/mitteilungen'; }")
        assert t("web.setup.mitteilungen_aus") in await mit_stand(s, "mitteilungen")


@pytest.mark.parametrize("langsam", [False, True])
async def test_auffrischen_erneuert_auch_die_offene_unterseite(dienst, monat, langsam):
    speicher, _ = monat
    async with seite(dienst, "chromium", RECHNER, angemeldet=True, pfad="/#/einstellungen/quellen") as s:
        if langsam:  # wie unter Last in der CI (#666): die erste Frage nach dem Stand antwortet erst nach der Seite
            await s.route("**/api/stand", _spaet)
        await grundlage_abwarten(s)
        await s.locator(".detail .karte").first.wait_for()
        assert await s.locator(".detail .marke.rot").count() == 0
        _stoerung(speicher, 1)
        await s.clock.install()
        await s.clock.fast_forward(180000)
        await s.evaluate("() => window.dispatchEvent(new Event('pageshow'))")
        await s.locator(".detail .marke.rot").wait_for()
        await s.locator('[data-setup="quellen"] .marke.rot').wait_for()


async def test_tasten_des_eingangs_ruhen_in_setup(dienst, monat):
    async with seite(dienst, "chromium", RECHNER, angemeldet=True, pfad="/#/einstellungen") as s:
        await mit_stand(s, "quellen")
        await s.keyboard.press("?")
        assert await s.locator("dialog").count() == 0


async def test_unbekannte_unterseite_zeigt_die_uebersicht_und_fragt_einmal(dienst, monat):
    async with seite(dienst, "chromium", HANDY, angemeldet=True) as s:
        abfragen = []
        s.on("request", lambda r: abfragen.append(r.url) if r.url.endswith("/api/gruppen") else None)
        # Erst nach dem Start umschalten (#563): Kommt das hashchange erst nach dem ersten Zeichnen des Starts an, das die neue
        # Adresse schon gelesen hat, zeichnet die App zweimal; das prüft dieser Test nicht.
        await s.wait_for_function("() => window.__startFertig")
        await s.evaluate("() => { location.hash = '#/einstellungen/unbekannt'; }")
        await mit_stand(s, "gruppen")
        await s.wait_for_timeout(300)
        assert len(abfragen) == 1


async def test_ein_einzelner_aussetzer_sperrt_setup_nicht(dienst, monat):
    """Scheitert nur ein Abruf (etwa beim Neustart des Dienstes), gilt die App nicht als ohne Netz, und kein Knopf ist gesperrt."""
    async with seite(dienst, "chromium", HANDY, angemeldet=True, worker=False) as s:
        await vorrat_gefuellt(s)
        await s.route("**/api/konten", lambda r: r.abort())
        async with s.expect_event("requestfailed"):
            await s.evaluate("() => { location.hash = '#/einstellungen'; }")
        await mit_stand(s, "geraete")
        await s.wait_for_timeout(1500)
        assert "Ohne Netz" not in await s.locator("#leiste").inner_text()
        assert await s.locator("[data-gesperrt]").count() == 0


async def test_wieder_netz_holt_stand_und_unterseite_nach(dienst, monat):
    async with seite(dienst, "chromium", RECHNER, angemeldet=True, worker=False) as s:
        await vorrat_gefuellt(s)  # der Start ist durch: Setup muss den Ausfall selbst bemerken
        await s.route("**/api/**", lambda r: r.abort())
        await s.evaluate("() => { location.hash = '#/einstellungen/geraete'; }")
        await s.locator(".detail .ortzeile.fehler").wait_for()
        await s.locator("#leiste", has_text="Ohne Netz").wait_for()
        await s.unroute("**/api/**")
        await s.evaluate("() => window.dispatchEvent(new Event('online'))")
        assert "angemeldet" in await mit_stand(s, "geraete")
        await s.get_by_role("button", name=t("web.einstellungen.geraet_hinzufuegen")).wait_for()


@pytest.mark.parametrize("browser", BROWSER)
async def test_rueckfrage_steht_ueber_der_leiste(dienst, monat, browser):
    async with seite(dienst, browser, {"width": 390, "height": 560}, angemeldet=True, pfad="/#/einstellungen/gruppen") as s:
        schalter = s.locator(".gruppen-zeile", has_text="Familie Sommer").get_by_role("switch")
        await schalter.wait_for()
        # Der Schalter steht knapp über der Leiste: die Knöpfe der Rückfrage lägen darunter.
        await schalter.evaluate("(e) => scrollBy(0, e.getBoundingClientRect().bottom - (document.querySelector('nav').getBoundingClientRect().top - 8))")
        await schalter.click()
        nein = s.get_by_role("alertdialog").get_by_role("button", name=t("web.einstellungen.abwahl_nein"))
        await nein.wait_for()
        await s.wait_for_timeout(300)
        assert await nein.evaluate("(e) => e.getBoundingClientRect().bottom <= document.querySelector('nav').getBoundingClientRect().top")


@pytest.mark.parametrize("teil,knopf,daneben", [("gruppen", "web.einstellungen.nicht_einlesen", "web.einstellungen.einlesen"),
                                                ("zugaenge", "web.einstellungen.widerrufen", "web.protokoll.knopf")])
async def test_offene_rueckfrage_quetscht_den_knopf_daneben_nicht(dienst, monat, teil, knopf, daneben):
    monat[0].zugang_anlegen("claude_app", "Claude-App")
    async with seite(dienst, "chromium", HANDY, angemeldet=True, pfad="/#/einstellungen/" + teil) as s:
        await s.locator(".detail .karte").get_by_role("button", name=t(knopf), exact=True).first.click()
        await s.get_by_role("alertdialog").wait_for()
        neben = s.locator(".detail .karte").get_by_role("button", name=t(daneben), exact=True).first
        assert await neben.evaluate("(e) => e.scrollWidth <= e.clientWidth && e.clientHeight < 60")
