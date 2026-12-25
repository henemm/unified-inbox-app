"""Achtungskarten für Sicherheitsmeldungen auf „Heute“ im echten Browser (docs/specs/fast/meldung-haeufung-zugaenge.md, AC-9,
Issue #177). Alle Daten sind erfunden.

Schnittstelle, auf die sich diese Tests stützen (Namen wie in tests/test_meldungen.py):
  Speicher: meldung_anlegen(anlass, schluessel, anzahl=1, jetzt=None), meldungen_offen(), oauth_zugang_anlegen(...) meldet
            einen neuen Zugang der Claude-App.
  Textkatalog (de/en): web.meldung.haeufung.titel, web.meldung.haeufung.text, web.meldung.zugang.titel,
            web.meldung.zugang.text, web.meldung.gesehen.
  Seite: je offene Meldung eine `.hinweiskarte.achtung` mit Titel, Text und Schaltfläche „Gesehen“; „Gesehen“ ruft
         POST /api/meldungen/{id}/quittieren, danach ist die Karte weg. Zeiten in der Zeitzone der Instanz (Europe/Berlin).
"""
import os

import pytest

from inbox import texte
from test_oberflaeche import BROWSER, HANDY, RECHNER, axe_modul, dienst, seite, t  # noqa: F401 – dienst ist eine Fixture

SCHLUESSEL = ("haeufung.titel", "haeufung.text", "zugang.titel", "zugang.text", "gesehen")
ZEIT = "2026-12-25T13:32:00Z"  # 14:32 Uhr MEZ
HAEUFUNG = ("Viele fehlgeschlagene Anmeldungen", "5 Versuche von derselben Herkunft, zuletzt um 14:32 Uhr MEZ. Niemand wurde angemeldet.")
ZUGANG = ("Neuer Zugang für Claude", "„Claude Beispiel-App“ wurde am 25.12. um 14:32 Uhr MEZ verbunden. Warst du das nicht, "
                                     "widerrufe den Zugang unter Setup, Abschnitt „Zugänge von Claude“.")


@pytest.fixture
def monat(speicher):
    """Eine leere Instanz; die Tests legen ihre Meldungen selbst an."""
    return speicher, {}


def _meldungen(speicher) -> None:
    speicher.meldung_anlegen("fehlanmeldungen", "0123456789ab", anzahl=5, jetzt=ZEIT)
    speicher.oauth_zugang_anlegen("programm-1", "Claude Beispiel-App", "pruefwert-zugang-1", "2026-12-25T14:32:00Z",
                                  "pruefwert-erneuerung-1", "2027-01-25T13:32:00Z", ZEIT)


def test_texte_in_beiden_sprachen():
    for sprache in ("de", "en"):
        for k in SCHLUESSEL:
            assert texte.KATALOGE[sprache].get("web.meldung." + k), (sprache, k)
    assert t("web.meldung.haeufung.titel") == HAEUFUNG[0]
    assert t("web.meldung.zugang.titel") == ZUGANG[0]
    assert t("web.meldung.gesehen") == "Gesehen"


def _karte(s, titel):
    return s.locator(".hinweiskarte.achtung", has_text=titel)


@pytest.mark.parametrize("farben", ("light", "dark"))
@pytest.mark.parametrize("groesse", (HANDY, RECHNER))
@pytest.mark.parametrize("browser", BROWSER)
async def test_karten_auf_heute_und_gesehen(dienst, monat, browser, groesse, farben):  # AC-9
    speicher, _ = monat
    _meldungen(speicher)
    async with seite(dienst, browser, groesse, angemeldet=True, farben=farben) as s:
        haeufung, zugang = _karte(s, HAEUFUNG[0]), _karte(s, ZUGANG[0])
        await haeufung.wait_for()
        await zugang.wait_for()
        if os.environ.get("MELDUNG_BILD") and farben == "light" and groesse is RECHNER and browser == BROWSER[0]:
            await s.screenshot(path=os.environ["MELDUNG_BILD"])  # Nachweisbild für das Qualitätstor
        for karte, (titel, text) in ((haeufung, HAEUFUNG), (zugang, ZUGANG)):
            assert await karte.count() == 1
            assert await karte.get_attribute("role") == "alert"
            assert (await karte.locator("b").first.inner_text()).strip().endswith(titel)
            assert " ".join((await karte.locator("p").first.inner_text()).split()) == text
            assert await karte.get_by_role("button", name="Gesehen").is_visible()
            box = await karte.bounding_box()
            assert box["x"] >= 0 and box["x"] + box["width"] <= groesse["width"]  # passt in die Breite
        ergebnis = await axe_modul.Axe().run(s, options={"runOnly": ["wcag2a", "wcag2aa"]})
        assert ergebnis.response["violations"] == []
        await haeufung.get_by_role("button", name="Gesehen").click()
        await haeufung.wait_for(state="detached")
        assert await zugang.count() == 1  # die andere bleibt
        assert [m["anlass"] for m in speicher.meldungen_offen()] == ["neuer_zugang"]
        await s.reload()
        await zugang.wait_for()
        assert await haeufung.count() == 0  # quittiert bleibt quittiert
        await zugang.get_by_role("button", name="Gesehen").click()
        await zugang.wait_for(state="detached")
        assert speicher.meldungen_offen() == []


@pytest.mark.parametrize("browser", BROWSER)
async def test_ohne_meldung_keine_karte(dienst, monat, browser):  # AC-9
    async with seite(dienst, browser, HANDY, angemeldet=True) as s:
        await s.get_by_role("heading", level=1).wait_for()
        await s.locator("main").wait_for()
        assert await _karte(s, HAEUFUNG[0]).count() == 0 and await _karte(s, ZUGANG[0]).count() == 0
