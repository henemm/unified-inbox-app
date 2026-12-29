"""„Was ist neu“ im echten Browser (#441, PWA-27): Die Karte „Neue Version“ nennt die Notiz der **wartenden** Version, mehrere
verpasste Versionen stehen zusammen, die Einzelheiten klappen auf; in den Einstellungen steht die bleibende Liste. Alle Daten
sind erfunden. Der Dienst läuft auf einer Kopie der Hülle; für „neue Version“ kommen Einträge dazu und er startet neu."""
import pytest

from inbox import aenderungen
from test_oberflaeche import BROWSER, HANDY, seite, t  # noqa: F401
from test_oberflaeche_version import bereit, dienst, huelle_aendern, instanz, monat  # noqa: F401 – Fixtures

KARTE = "#versionskarte"


def eintrag(nr, satz, punkte=(), en=None):
    return {"nr": nr, "datum": "2026-12-29", "de": {"satz": satz, "punkte": list(punkte)},
            "en": {"satz": en or satz, "punkte": list(punkte)}}


def neu_dazu(monkeypatch, *neue):
    monkeypatch.setattr(aenderungen, "EINTRAEGE", (*reversed(neue), *aenderungen.EINTRAEGE))


async def neue_version_melden(s, instanz):
    await s.goto(instanz.adresse + "/#/einstellungen")
    await s.get_by_role("button", name=t("web.version.pruefen")).click()
    await s.locator(KARTE).get_by_role("button", name=t("web.hinweis.aktualisieren")).wait_for()


@pytest.mark.parametrize("browser", BROWSER)
async def test_karte_nennt_notiz_der_wartenden_version(instanz, dienst, monkeypatch, browser):
    hoechste = aenderungen.EINTRAEGE[0]["nr"]
    async with seite(dienst, browser, HANDY, angemeldet=True) as s:
        await bereit(s)
        neu_dazu(monkeypatch, eintrag(hoechste + 1, "Die Suche zeigt jetzt Treffer in Beispiel-Anhängen.",
                                      ["Gesucht wird auch im Namen der Datei."]))
        await instanz.neu_starten()
        await neue_version_melden(s, instanz)
        karte = s.locator(KARTE)
        assert "Die Suche zeigt jetzt Treffer in Beispiel-Anhängen." in await karte.inner_text()
        assert "Gesucht wird auch im Namen der Datei." not in await karte.inner_text()  # erst auf Tipp
        await karte.get_by_role("button", name=t("web.neu.mehr")).click()
        assert "Gesucht wird auch im Namen der Datei." in await karte.inner_text()
        await karte.get_by_role("button", name=t("web.neu.weniger")).click()
        assert "Gesucht wird auch im Namen der Datei." not in await karte.inner_text()
        # Eine Notiz ist keine Aufforderung zum Aktualisieren: beide Knöpfe der Karte bleiben da.
        assert await karte.get_by_role("button", name=t("web.hinweis.spaeter")).count() == 1


@pytest.mark.parametrize("browser", BROWSER)
async def test_zwei_verpasste_versionen_stehen_zusammen(instanz, dienst, monkeypatch, browser):
    hoechste = aenderungen.EINTRAEGE[0]["nr"]
    async with seite(dienst, browser, HANDY, angemeldet=True) as s:
        await bereit(s)
        neu_dazu(monkeypatch, eintrag(hoechste + 1, "Erste erfundene Neuerung."), eintrag(hoechste + 2, "Zweite erfundene Neuerung."))
        await instanz.neu_starten()
        await neue_version_melden(s, instanz)
        karte = s.locator(KARTE)
        assert t("web.neu.mehrere").replace("{n}", "2") in await karte.inner_text()
        await karte.get_by_role("button", name=t("web.neu.mehr")).click()
        text = await karte.inner_text()
        assert text.index("Zweite erfundene Neuerung.") < text.index("Erste erfundene Neuerung.")  # neueste zuerst
        assert aenderungen.EINTRAEGE[2]["de"]["satz"] not in text  # nichts, was schon läuft


@pytest.mark.parametrize("browser", BROWSER)
async def test_ohne_notiz_bleibt_die_karte_wie_vorher(instanz, dienst, browser):
    async with seite(dienst, browser, HANDY, angemeldet=True) as s:
        await bereit(s)
        huelle_aendern(instanz)  # neue Version ohne neuen Eintrag
        await instanz.neu_starten()
        await neue_version_melden(s, instanz)
        assert await s.locator(KARTE).get_by_role("button", name=t("web.neu.mehr")).count() == 0


@pytest.mark.parametrize("browser", BROWSER)
async def test_setup_zeigt_die_letzten_versionen_auf_ihrer_seite(dienst, browser):
    jetzt = aenderungen.EINTRAEGE[0]
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad="/#/einstellungen/neu") as s:
        await s.get_by_role("heading", level=1, name=t("web.neu.titel")).wait_for()
        await bereit(s)
        await s.locator(".verlauf-liste > li").first.wait_for()
        liste = s.locator(".verlauf-liste > li")
        assert await liste.count() == 3
        assert jetzt["de"]["satz"] in await liste.nth(0).inner_text()
        assert t("web.neu.laeuft") in await liste.nth(0).locator(".laeuft").inner_text()  # die laufende ist markiert
        assert await liste.nth(1).locator(".laeuft").count() == 0  # nicht am Wort: Ein Satz darf „läuft“ enthalten
        await s.get_by_role("button", name=t("web.neu.aelter")).click()
        assert await liste.count() == 5
        # Der Fokus bleibt auf dem Knopf (Tastatur, Screenreader), auch wenn die Liste neu gezeichnet wird.
        assert await s.evaluate("document.activeElement.textContent") == t("web.neu.weniger")
        await s.get_by_role("button", name=t("web.neu.weniger")).click()
        assert await liste.count() == 3
