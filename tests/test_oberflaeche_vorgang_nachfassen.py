"""Vorgänge 6 (#422, Teil von Epic #426): Nachfassen in der Liste und im Vorgang. „Heute dran“ nimmt fällige Vorgänge auf (Marke „Nachfassen fällig“,
„Entwurf ansehen“, „Noch warten“), „Andere sind dran“ zeigt „Nachfassen ab …“. Echter Browser, Rechner und Handy; Texte aus dem Entscheid zu #406.
Alle Daten sind erfunden."""
import os
from datetime import date, timedelta

import pytest

from test_oberflaeche import BROWSER, HANDY, RECHNER, axe_modul, dienst, seite, t  # noqa: F401 – dienst ist eine Fixture
from test_oberflaeche_vorgaenge_zustand import monat  # noqa: F401 – monat ist eine Fixture

BILDER = os.environ.get("VORGAENGE_BILDER")


@pytest.fixture
def nachfassen(monat):
    """Drei Vorgänge, bei denen andere dran sind: „Angebot Umzugsfirma“ seit zehn Tagen ohne Antwort mit bereitliegendem Entwurf (fällig),
    „Lindenhof Fassade“ mit einer Zusage, die vor vier Tagen verstrich (fällig, ohne Entwurf), „Jahresabschluss 2026“ erst seit heute."""
    speicher, _ = monat
    nachrichten = []
    for u in speicher.unterhaltungen(anzahl=200, fuer_claude=True)["unterhaltungen"]:
        eingehend = [m for m in speicher.nachrichten(u["id"], anzahl=200, fuer_claude=True)["nachrichten"] if m["richtung"] == "eingehend"]
        if eingehend:
            nachrichten.append((u["id"], eingehend[0]["id"]))
    v = {}
    for name, (u, n) in zip(("Angebot Umzugsfirma", "Lindenhof Fassade", "Jahresabschluss 2026"), nachrichten):
        v[name] = speicher.vorgang_anlegen(name, [n], anlass="Gehört zusammen.")["id"]
        speicher.vorgang_zustand_waehlen(v[name], "andere")
    speicher.db.execute("UPDATE vorgang_zustaende SET bis = ? WHERE vorgang_id = ?", ((date.today() - timedelta(days=4)).isoformat(), v["Lindenhof Fassade"]))
    speicher.db.execute("UPDATE vorgang_zustaende SET seit = strftime('%Y-%m-%dT%H:%M:%SZ', 'now', '-10 days') WHERE vorgang_id IN (?, ?)",
                        (v["Angebot Umzugsfirma"], v["Lindenhof Fassade"]))
    n = nachrichten[0]
    speicher.entwurf_anlegen(n[1], "Guten Tag, kurze Nachfrage zu unserem Angebot: Haben Sie schon einen Termin für die Besichtigung?", "claude", [], [n[1]])
    return speicher, v, nachrichten


@pytest.mark.parametrize("browser", BROWSER)
async def test_nachfassen_in_der_liste_am_rechner(dienst, nachfassen, browser):
    speicher, v, nachrichten = nachfassen
    async with seite(dienst, browser, RECHNER, angemeldet=True, pfad="/#/vorgaenge") as s:
        await s.locator(".vorgang-gruppe").first.wait_for()
        kopf = lambda art: s.locator(f'[data-gruppe="{art}"]').locator("h2, summary").first  # noqa: E731
        assert await kopf("heute").inner_text() == "Heute dran · 2"
        assert await kopf("andere").inner_text() == "Andere sind dran · 1"
        heute = s.locator('[data-gruppe="heute"] li')
        umzug = heute.filter(has_text="Angebot Umzugsfirma")
        assert t("web.vorgaenge.nachfassen_faellig") in await umzug.inner_text()
        href = await umzug.get_by_role("link", name=t("web.vorgaenge.entwurf_ansehen")).get_attribute("href")
        assert href == f"#/unterhaltung/{nachrichten[0][0]}/nachricht/{nachrichten[0][1]}"
        assert await umzug.get_by_role("button", name=t("web.vorgaenge.noch_warten")).count() == 1
        lindenhof = heute.filter(has_text="Lindenhof Fassade")
        assert t("web.vorgaenge.nachfassen_faellig") in await lindenhof.inner_text()
        assert await lindenhof.get_by_role("link", name=t("web.vorgaenge.entwurf_ansehen")).count() == 0  # kein Entwurf bereit
        assert await lindenhof.get_by_role("button", name=t("web.vorgaenge.noch_warten")).count() == 1
        jahres = await s.locator('[data-gruppe="andere"] li').inner_text()
        assert "Jahresabschluss 2026" in jahres and t("web.vorgaenge.nachfassen_ab").split("{")[0] in jahres
        assert t("web.vorgaenge.nachfassen_faellig") not in jahres
        if BILDER and browser == BROWSER[0]:
            await s.screenshot(path=os.path.join(BILDER, "liste-rechner.png"), full_page=True)


@pytest.mark.parametrize("browser", BROWSER)
async def test_noch_warten_schiebt_den_vorgang_nach_unten(dienst, nachfassen, browser):
    speicher, v, _ = nachfassen
    async with seite(dienst, browser, RECHNER, angemeldet=True, pfad="/#/vorgaenge") as s:
        await s.locator(".vorgang-gruppe").first.wait_for()
        zeile = s.locator('[data-gruppe="heute"] li').filter(has_text="Angebot Umzugsfirma")
        await zeile.get_by_role("button", name=t("web.vorgaenge.noch_warten")).click()
        await s.locator('[data-gruppe="heute"] h2').filter(has_text="Heute dran · 1").wait_for()
        andere = await s.locator('[data-gruppe="andere"] li').all_inner_texts()
        assert any("Angebot Umzugsfirma" in x and t("web.vorgaenge.nachfassen_ab").split("{")[0] in x for x in andere)
        assert speicher.vorgang_seite(v["Angebot Umzugsfirma"])["nachfassen"]["faellig"] is False
        assert speicher.db.execute("SELECT COUNT(*) FROM ausgang").fetchone()[0] == 0  # gesendet wurde nichts


@pytest.mark.parametrize("browser", BROWSER)
async def test_nachfassen_im_vorgang_am_handy(dienst, nachfassen, browser):
    speicher, v, nachrichten = nachfassen
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad=f"/#/vorgaenge/{v['Angebot Umzugsfirma']}") as s:
        karte = s.locator('[data-abschnitt="naechster"]')
        await karte.wait_for()
        assert t("web.vorgaenge.nachfassen_faellig") in await s.locator(".zustand-kopf").inner_text()
        assert await karte.get_by_role("link", name=t("web.vorgaenge.entwurf_ansehen")).count() == 1
        if BILDER and browser == BROWSER[0]:
            await s.screenshot(path=os.path.join(BILDER, "vorgang-handy.png"), full_page=True)
        await karte.get_by_role("button", name=t("web.vorgaenge.noch_warten")).click()
        await s.locator('[data-abschnitt="naechster"]').wait_for(state="detached")
        assert t("web.vorgaenge.nachfassen_faellig") not in await s.locator(".zustand-kopf").inner_text()


async def test_liste_am_handy_und_zahl_an_der_leiste(dienst, nachfassen):
    async with seite(dienst, "chromium", HANDY, angemeldet=True, pfad="/#/vorgaenge") as s:
        await s.locator(".vorgang-gruppe").first.wait_for()
        assert "2" in await s.locator('nav a[href="#/vorgaenge"] b.neu').inner_text()
        if BILDER:
            await s.screenshot(path=os.path.join(BILDER, "liste-handy.png"), full_page=True)
        assert await s.evaluate("document.documentElement.scrollWidth <= window.innerWidth")


async def test_barrierefrei_mit_nachfassen(dienst, nachfassen):
    _, v, _ = nachfassen
    for groesse in (HANDY, RECHNER):
        for pfad in ("/#/vorgaenge", "/#/vorgaenge/" + str(v["Angebot Umzugsfirma"])):
            async with seite(dienst, "chromium", groesse, angemeldet=True, pfad=pfad) as s:
                await s.locator(".detail h1" if pfad.endswith(str(v["Angebot Umzugsfirma"])) else ".vorgang-gruppe h2").first.wait_for()
                ergebnis = await axe_modul.Axe().run(s)
                assert ergebnis.response["violations"] == [], ergebnis.generate_report()


async def test_faellig_mit_frage_erledigt_steht_nur_unter_stimmt_das_noch(dienst, nachfassen):
    speicher, v, nachrichten = nachfassen
    speicher.vorgang_erledigt_fragen(v["Lindenhof Fassade"], [nachrichten[1][1]], "Die Zusage wurde laut Mail eingehalten.")
    async with seite(dienst, "chromium", RECHNER, angemeldet=True, pfad="/#/vorgaenge") as s:
        await s.locator(".vorgang-gruppe").first.wait_for()
        assert await s.locator('[data-gruppe="heute"] h2').inner_text() == "Heute dran · 1"
        assert "Lindenhof Fassade" in await s.locator('[data-gruppe="frage"]').inner_text()
        assert "1" in await s.locator('nav a[href="#/vorgaenge"] b.neu').inner_text()
