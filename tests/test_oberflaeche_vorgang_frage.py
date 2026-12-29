"""„Frag Claude zu diesem Vorgang“ im echten Browser (#425, Epic #426): Feld und „Fragen“ im Vorgang, Antwort mit Beleg-Link, Ablehnung ohne Beleg mit
dem Satz des Dienstes, „Nicht für Claude“ ohne Feld. Der Lauf von Claude ist hier ersetzt (die Kette bis `claude -p` prüft tests/test_frage.py).
Texte aus dem Entscheid zu #406. Alle Daten sind erfunden."""
import os
import socket

import pytest
from aiohttp import web

from inbox.dienst import ANMELDUNG, app_bauen
from inbox.einstellungen import Einstellungen
from inbox.regeln import Fehler
from test_dienst import SCHLUESSEL
from test_oberflaeche import BROWSER, HANDY, RECHNER, axe_modul, seite, sitzung_aus_kopf, t  # noqa: F401
from test_vorgaenge_web import _aufbau


@pytest.fixture
async def dienst_frage(monat):
    """Wie `dienst` aus test_oberflaeche, aber mit ersetzter Frage: „Bauleitung“ wird mit der ersten Nachricht des Vorgangs belegt, alles andere abgelehnt."""
    speicher, _ = monat
    u, n, v, p = _aufbau(speicher)
    fragen = []

    def antwort(vorgang, text, adresse):
        fragen.append((vorgang, text))
        if "Bauleitung" not in text:
            raise Fehler("frage_ohne_beleg")
        return {"antwort": "Im Angebot steht: „die Bauleitung rechnen wir nach Aufwand ab“.", "belege": [n[0]],
                "verbrauch": {}}  # die Verweise ergänzt die Schnittstelle

    with socket.socket() as sk:
        sk.bind(("127.0.0.1", 0))
        port = sk.getsockname()[1]
    adresse = f"http://localhost:{port}"
    app = app_bauen(Einstellungen(daten=":memory:", schluessel=SCHLUESSEL, adresse=adresse), speicher, frage_antwort=antwort)
    app.middlewares.insert(0, sitzung_aus_kopf)
    runner = web.AppRunner(app)
    await runner.setup()
    await web.TCPSite(runner, "127.0.0.1", port).start()
    yield (adresse, app[ANMELDUNG]), speicher, v, n, fragen
    await runner.cleanup()


async def _stellen(s, text):
    await s.get_by_placeholder(t("web.vorgaenge.frage_platz")).fill(text)
    await s.get_by_role("button", name=t("web.vorgaenge.frage_senden")).click()


@pytest.mark.parametrize("browser", BROWSER)
@pytest.mark.parametrize("groesse", [RECHNER, HANDY])
async def test_frage_mit_beleg_zeigt_antwort_und_beleg_link(dienst_frage, browser, groesse):
    dienst, speicher, v, n, fragen = dienst_frage
    async with seite(dienst, browser, groesse, angemeldet=True, pfad=f"/#/vorgaenge/{v}") as s:
        abschnitt = s.locator('[data-abschnitt="frage"]')
        await abschnitt.wait_for()
        # #565: eine Zeile, keine eigene Karte und keine Überschrift, direkt unter dem Stand und über der Zeitleiste
        assert await abschnitt.locator("h2").count() == 0
        assert "karte" not in (await abschnitt.get_attribute("class") or "")
        assert (await abschnitt.bounding_box())["height"] <= 60
        reihe = await s.evaluate("() => [...document.querySelectorAll('[data-abschnitt]')].map((e) => e.dataset.abschnitt)")
        assert reihe.index("stand") < reihe.index("frage") < reihe.index("zeitleiste")
        assert await s.get_by_role("button", name=t("web.vorgaenge.frage_senden")).count() == 1
        await _stellen(s, "Was hatte ich zur Bauleitung geschrieben?")
        antwort = abschnitt.locator("[data-antwort]")
        await antwort.wait_for()
        assert "die Bauleitung rechnen wir nach Aufwand ab" in await antwort.inner_text()
        href = await antwort.locator("a.beleg").first.get_attribute("href")
        assert href.startswith("#/unterhaltung/") and href.endswith(f"/nachricht/{n[0]}")
        assert fragen == [(v, "Was hatte ich zur Bauleitung geschrieben?")]
        assert await s.evaluate("() => document.documentElement.scrollWidth <= innerWidth")
        ergebnis = await axe_modul.Axe().run(s)
        assert ergebnis.response["violations"] == [], ergebnis.generate_report()
        if os.environ.get("VORGAENGE_BILDER") and browser == BROWSER[0]:
            await s.screenshot(path=os.path.join(os.environ["VORGAENGE_BILDER"], f"vorgang-frage-{groesse['width']}.png"))


@pytest.mark.parametrize("browser", BROWSER)
async def test_ohne_beleg_zeigt_die_seite_den_satz_des_dienstes(dienst_frage, browser):
    dienst, speicher, v, n, fragen = dienst_frage
    async with seite(dienst, browser, RECHNER, angemeldet=True, pfad=f"/#/vorgaenge/{v}") as s:
        await s.locator('[data-abschnitt="frage"]').wait_for()
        await _stellen(s, "Was ist mit dem Zeppelinhangar?")
        satz = t("fehler.frage_ohne_beleg")
        await s.get_by_text(satz).wait_for()
        assert await s.locator("[data-antwort]").count() == 0
        assert await s.get_by_role("button", name=t("web.vorgaenge.frage_senden")).is_enabled()   # man kann neu fragen


@pytest.mark.parametrize("browser", BROWSER)
async def test_nicht_fuer_claude_hat_kein_feld(dienst_frage, browser):
    dienst, speicher, v, n, fragen = dienst_frage
    speicher.db.execute("UPDATE konten SET nicht_fuer_claude = 1")
    async with seite(dienst, browser, RECHNER, angemeldet=True, pfad=f"/#/vorgaenge/{v}") as s:
        abschnitt = s.locator('[data-abschnitt="frage"]')
        await abschnitt.wait_for()
        assert t("web.vorgaenge.frage_gesperrt") in await abschnitt.inner_text()
        assert await abschnitt.get_by_role("button").count() == 0 and fragen == []
