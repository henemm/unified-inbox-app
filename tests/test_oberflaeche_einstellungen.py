"""Die Seite „Einstellungen“, Teil 1, im echten Browser (Paket 4e, Issue #46): Quellen und Gruppen. Alle Daten sind erfunden."""
from datetime import date, timedelta

import pytest

import beispiel
from inbox import texte
from test_oberflaeche import BROWSER, HANDY, RECHNER, axe_modul, dienst, seite, t  # noqa: F401 – dienst ist eine Fixture


@pytest.fixture
def monat(speicher):
    tag = date.today() - timedelta(days=27)
    nummern = beispiel.anlegen(speicher, (tag - timedelta(days=tag.weekday())).isoformat())
    return speicher, nummern


def karte(s, name):
    return s.locator(".einstellungen-inhalt .karte", has=s.locator("b", has_text=name)).first


@pytest.mark.parametrize("browser", BROWSER)
async def test_quellen_und_gruppen_wie_im_entwurf(dienst, monat, browser):
    speicher, nummern = monat
    async with seite(dienst, browser, angemeldet=True, pfad="/#/einstellungen") as s:
        await s.get_by_role("heading", level=2, name=t("web.einstellungen.quellen")).wait_for()
        alle = await s.locator(".einstellungen-inhalt").inner_text()
        for k in speicher.konten():
            assert k["bezeichnung"] in alle
        assert await s.get_by_role("switch", name=t("web.person.nicht_fuer_claude")).count() == len(speicher.konten())
        assert texte.text("de", "web.einstellungen.gruppen_neu", n=1) in alle  # „Gruppen · 1 neu“, neue stehen oben
        erste = await s.locator(".einstellungen-inhalt h2").nth(1).locator("xpath=following-sibling::div[1]").inner_text()
        assert "Laufgruppe Dienstag" in erste and t("web.einstellungen.offen") in erste
        assert t("web.einstellungen.wird_gelesen") in await karte(s, "Familie Sommer").inner_text()


@pytest.mark.parametrize("browser", BROWSER)
async def test_nicht_fuer_claude_je_konto(dienst, monat, browser):
    speicher, nummern = monat
    konto = next(k for k in speicher.konten() if not k["nicht_fuer_claude"])
    async with seite(dienst, browser, angemeldet=True, pfad="/#/einstellungen") as s:
        schalter = karte(s, konto["bezeichnung"]).get_by_role("switch")
        await schalter.wait_for()
        assert await schalter.get_attribute("aria-checked") == "false"
        await schalter.click()
        await s.wait_for_selector('.einstellungen-inhalt [role="switch"][aria-checked="true"] >> nth=0')
        assert speicher.konto(konto["id"])["nicht_fuer_claude"] is True
        assert konto["id"] not in {k["id"] for k in speicher.konten(fuer_claude=True)}  # wirkt sofort für Claude


@pytest.mark.parametrize("browser", BROWSER)
async def test_gruppe_einlesen_und_abwaehlen_mit_rueckfrage(dienst, monat, browser):
    speicher, nummern = monat
    laufen, familie = nummern["gruppen"]["Laufgruppe Dienstag"], nummern["gruppen"]["Familie Sommer"]
    wahl = lambda g: next(x for x in speicher.gruppen() if x["id"] == g)["ausgewaehlt"]  # noqa: E731
    async with seite(dienst, browser, angemeldet=True, pfad="/#/einstellungen") as s:
        await karte(s, "Laufgruppe Dienstag").wait_for()
        await karte(s, "Laufgruppe Dienstag").get_by_role("button", name=t("web.einstellungen.einlesen"), exact=True).click()
        await s.wait_for_function("() => !document.body.innerText.includes('noch nicht entschieden')")
        assert wahl(laufen) is True
        # Abwählen: erst die Rückfrage mit dem Wortlaut; „Abbrechen“ ändert nichts.
        await karte(s, "Familie Sommer").get_by_role("button", name=t("web.einstellungen.nicht_einlesen"), exact=True).click()
        frage = s.get_by_role("alertdialog")
        assert (await frage.inner_text()).startswith(texte.text("de", "web.einstellungen.abwahl_frage", gruppe="Familie Sommer")[:60])
        assert "30 Tagen gelöscht" in await frage.inner_text() and "zurücknehmen" in await frage.inner_text()
        await frage.get_by_role("button", name=t("web.einstellungen.abwahl_nein")).click()
        assert wahl(familie) is True and await s.locator('[role="alertdialog"]:not([hidden])').count() == 0
        await karte(s, "Familie Sommer").get_by_role("button", name=t("web.einstellungen.nicht_einlesen"), exact=True).click()
        await s.get_by_role("alertdialog").get_by_role("button", name=t("web.einstellungen.abwahl_ja")).click()
        await karte(s, "Familie Sommer").get_by_text(t("web.einstellungen.wird_nicht_gelesen")).wait_for()
        assert wahl(familie) is False
        # Bis zur Löschung lässt sich die Abwahl zurücknehmen.
        await karte(s, "Familie Sommer").get_by_role("button", name=t("web.einstellungen.einlesen"), exact=True).click()
        await karte(s, "Familie Sommer").get_by_text(t("web.einstellungen.wird_gelesen")).wait_for()
        assert wahl(familie) is True


@pytest.mark.parametrize("browser", BROWSER)
async def test_masse_und_barrierefreiheit(dienst, monat, browser):
    for groesse, farben in ((HANDY, "light"), (RECHNER, "light"), (HANDY, "dark")):
        async with seite(dienst, browser, groesse, angemeldet=True, farben=farben, pfad="/#/einstellungen") as s:
            await s.wait_for_selector(".einstellungen-inhalt .karte")
            await karte(s, "Familie Sommer").get_by_role("button", name=t("web.einstellungen.nicht_einlesen"), exact=True).click()  # auch die Rückfrage prüfen
            fehler = await s.evaluate("""() => {
              const f = [], de = document.documentElement;
              if (de.scrollWidth > de.clientWidth) f.push('seitwärts rollbar');
              for (const e of document.querySelectorAll('a, button, input, select')) {
                const r = e.getBoundingClientRect();
                if (!r.width) continue;
                if (r.height < 44) f.push('zu niedrig: ' + (e.textContent || e.id).trim() + ' ' + r.height);
              }
              return f;
            }""")
            assert not fehler, (groesse, fehler)
            verstoesse = [(v["id"], v["help"]) for v in (await axe_modul.Axe().run(s)).response["violations"]]
            assert not verstoesse, (farben, verstoesse)
