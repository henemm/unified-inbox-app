"""Antworten bewerten, Entwurf vorab bereitlegen (Issue #294, Bauschritt 5 von #287): neue Angaben der Bewertung (hinweis,
spaeter_bis, vertretung), der Einzellauf bekommt die Entwurfs-Werkzeuge (der Sammellauf nicht), und im Browser steht der Entwurf
in der Karte, die Zeile trägt die Marke, „Später bis …“ und „An Vertretung schreiben“ (nur kopieren). Alle Daten sind erfunden."""
from datetime import date, timedelta

import pytest

from inbox import eingang, speicher as speicher_modul
from inbox.regeln import Fehler
from test_bewertung import _antwort_unterhaltung
from test_oberflaeche import BROWSER, HANDY, RECHNER, dienst, seite, t  # noqa: F401 – dienst ist eine Fixture
from test_oberflaeche_eingang import eingang as eingang_offen, monat  # noqa: F401 – monat ist eine Fixture
from test_oberflaeche_ordnung import ANTWORT, _detail_unten, bewerten

ENTWURF = "Guten Tag, die Bauleitung ist nicht enthalten, sie wird nach Aufwand abgerechnet.\n\nViele Grüße"
VERTRETUNG = {"name": "Frau Sommer", "text": "Guten Tag Frau Sommer, bis wann kann ich mit dem Angebot rechnen?"}


def _spaeter(tage: int = 5) -> str:
    return (date.today() + timedelta(days=tage)).isoformat()


def _neueste_eingehende(speicher, unterhaltung):
    return [n for n in speicher.nachrichten(unterhaltung, anzahl=200)["nachrichten"] if n["richtung"] == "eingehend"][-1]["id"]


# ---- Dienst ------------------------------------------------------------------------------------------------------------

def test_bewertung_traegt_hinweis_spaeter_bis_und_vertretung(monat):
    speicher, _ = monat
    ziel, _ = _antwort_unterhaltung(speicher)
    b = bewerten(speicher, ziel, "antwort_auf_dich", antwort=ANTWORT, hinweis="Im Angebot steht „Bauleitung nach Aufwand“.",
                 spaeter_bis=_spaeter(), vertretung=VERTRETUNG)
    assert b["spaeter_bis"] == _spaeter() and b["vertretung"] == VERTRETUNG and b["hinweis"] is None  # der Hinweis fehlt für Claude (#309)
    assert speicher.bewertung(ziel)["hinweis"].startswith("Im Angebot")  # der Betreiber sieht ihn
    ohne = bewerten(speicher, ziel, "antwort_auf_dich", antwort=ANTWORT)
    assert ohne["hinweis"] is None and ohne["spaeter_bis"] is None and ohne["vertretung"] is None


@pytest.mark.parametrize("feld, wert", [
    ("spaeter_bis", "bald"), ("spaeter_bis", date.today().isoformat()), ("spaeter_bis", "2020-01-01"),
    ("spaeter_bis", _spaeter(400)), ("hinweis", "zwei\nZeilen"), ("hinweis", ""),
    ("vertretung", {"name": "Frau Sommer"}), ("vertretung", {"name": "A", "text": "B", "adresse": "x@y.example"}),
    ("vertretung", {"name": "Frau Sommer", "text": "Bitte überweisen Sie auf DE89 3704 0044 0532 0130 00."})])
def test_unbrauchbare_angaben_werden_mit_dem_feld_abgelehnt(monat, feld, wert):
    speicher, _ = monat
    ziel, _ = _antwort_unterhaltung(speicher)
    with pytest.raises(Fehler) as f:
        bewerten(speicher, ziel, "antwort_auf_dich", antwort=ANTWORT, **{feld: wert})
    assert f.value.code == "bewertung_feld" and f.value.angaben["feld"] == feld
    assert speicher.bewertung(ziel) is None  # nichts gespeichert


def test_einzellauf_darf_entwerfen_der_sammellauf_nicht():
    einzel = eingang._argumente("claude", "m", "k.json", "einzel")
    sammel = eingang._argumente("claude", "m", "k.json", "sammel")
    erlaubt = lambda a: a[a.index("--allowedTools") + 1].split(",")  # noqa: E731
    assert {"mcp__inbox__antwort_vorbereiten", "mcp__inbox__antwort_entwerfen"} <= set(erlaubt(einzel))
    assert not [w for w in erlaubt(sammel) if "antwort_" in w]
    assert "antwort_entwerfen" in eingang.ANWEISUNG and "antwort_entwerfen" not in eingang.ANWEISUNG_SAMMELN and "antwort_entwerfen" not in eingang.ANWEISUNG_PFLEGE
    assert "sendest nichts" in eingang.ANWEISUNG  # der Lauf sendet nie


# ---- Browser -------------------------------------------------------------------------------------------------------------

def _vorbereiten(speicher, **mehr):
    ziel, _ = _antwort_unterhaltung(speicher)
    bewerten(speicher, ziel, "antwort_auf_dich", antwort=ANTWORT, **mehr)
    nachricht = _neueste_eingehende(speicher, ziel)
    speicher.entwurf_anlegen(nachricht, ENTWURF, "claude", ["Gemeint ist Donnerstag."], [nachricht])
    return ziel


@pytest.mark.parametrize("browser", BROWSER)
@pytest.mark.parametrize("groesse", [HANDY, RECHNER])
async def test_entwurf_steht_in_der_karte_und_die_zeile_hat_die_marke(dienst, monat, browser, groesse):
    speicher, _ = monat
    ziel = _vorbereiten(speicher)
    async with seite(dienst, browser, groesse, angemeldet=True, pfad="/#/eingang") as s:
        await eingang_offen(s)
        zeile = s.locator(f'.bereiche li[data-unterhaltung="{ziel}"]')
        assert t("web.marke.entwurf_bereit") in await zeile.inner_text()
        assert t("web.heute.marke_entwurf") not in await zeile.inner_text()
        await s.goto(f"{s.url.split('#')[0]}#/unterhaltung/{ziel}")
        karte = s.locator("section.bewertung")
        await karte.locator(".entwurf-platz .entwurf").wait_for()
        assert ENTWURF.split("\n")[0] in await karte.locator(".entwurf-text").inner_text()
        assert await s.locator("article .entwurf, .verlauf .entwurf").count() == 0  # nicht zusätzlich unter der Mail
        senden = karte.get_by_role("button", name=t("web.antwort.entwurf_senden"))
        await senden.click()  # öffnet nur die Rückfrage, sendet nichts
        await karte.locator(".rueckfrage:not([hidden])").wait_for()
        assert await s.locator(".gesendet").count() == 0


@pytest.mark.parametrize("browser", BROWSER)
async def test_am_handy_verdeckt_die_leiste_den_entwurf_nicht(dienst, monat, browser):
    speicher, _ = monat
    ziel = _vorbereiten(speicher)
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad=f"/#/unterhaltung/{ziel}") as s:
        knopf = s.get_by_role("button", name=t("web.antwort.entwurf_senden"))
        await knopf.wait_for()
        await knopf.scroll_into_view_if_needed()
        unten, leiste = await _detail_unten(s)
        assert unten + 16 <= leiste, (unten, leiste)
        box, nav = await knopf.bounding_box(), await s.locator("nav").bounding_box()
        assert box["y"] + box["height"] <= nav["y"] or box["y"] >= nav["y"] + nav["height"]  # nicht unter der schwebenden Leiste


@pytest.mark.parametrize("browser", BROWSER)
async def test_spaeter_bis_legt_auf_den_vorgeschlagenen_tag(dienst, monat, browser):
    speicher, _ = monat
    ziel = _vorbereiten(speicher, spaeter_bis=_spaeter(7))
    async with seite(dienst, browser, RECHNER, angemeldet=True, pfad=f"/#/unterhaltung/{ziel}") as s:
        knopf = s.locator('section.bewertung button[data-art="spaeter"]')
        assert (await knopf.inner_text()).startswith(t("web.handgriff.spaeter_bis").split("{")[0])
        await knopf.click()
        await s.wait_for_timeout(500)
    assert speicher.unterhaltung(ziel)["spaeter"]["bis"].startswith(_spaeter(7))


@pytest.mark.parametrize("browser", BROWSER)
async def test_an_vertretung_schreiben_zeigt_nur_einen_text_zum_kopieren(dienst, monat, browser):
    speicher, _ = monat
    ziel = _vorbereiten(speicher, vertretung=VERTRETUNG)
    async with seite(dienst, browser, RECHNER, angemeldet=True, pfad=f"/#/unterhaltung/{ziel}") as s:
        karte = s.locator("section.bewertung")
        block = karte.locator(".entwurf.vertretung")
        await block.wait_for(state="hidden")
        await karte.get_by_role("button", name=t("web.vertretung.schreiben")).click()
        await block.wait_for(state="visible")
        assert VERTRETUNG["text"] in await block.inner_text()
        assert f"✦ Entwurf an die Vertretung ({VERTRETUNG['name']}) – noch nicht gesendet" in await block.inner_text()  # #339
        assert await block.get_by_role("button", name=t("web.antwort.senden")).count() == 0  # es gibt keinen Weg zu senden
        assert await block.locator("button").count() == 1  # nur „Text kopieren“
