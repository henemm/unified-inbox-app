"""Vorgangskarte mit langem Titel und langem Fristtext (#533): Der Titel behält seine Breite, das Kennzeichen bricht um und bleibt in der Karte.
Echter Browser, Rechner und Handy. Alle Daten sind erfunden."""
import pytest

from test_oberflaeche import BROWSER, HANDY, RECHNER, dienst, seite  # noqa: F401 – dienst ist eine Fixture
from test_oberflaeche_vorgaenge_zustand import monat  # noqa: F401 – monat ist eine Fixture
from test_vorgaenge_web import _aufbau

TITEL = "Sommerfest 2027 (23.–25.6.) Teilnahme"
FRIST = "Entscheidung zum Frühbucherpreis für das Sommerfest 2027 und die Anreise der gesamten Abteilung"


@pytest.fixture
def langer_vorgang(monat):
    speicher, _ = monat
    u, n, v, _ = _aufbau(speicher)
    speicher.vorgang_umbenennen(v, TITEL)
    speicher.bewertung_setzen(u, {"kurzfassung": "Kurz.", "einschaetzung": "wartet_auf_dich", "wichtig": False, "grund": "g",
                                  "kernpunkte": [{"art": "frist", "text": FRIST, "datum": "2099-03-05"}]}, n[:1])
    return speicher, v


@pytest.mark.parametrize("browser", BROWSER)
@pytest.mark.parametrize("groesse", [RECHNER, HANDY])
async def test_langer_titel_und_langes_kennzeichen_bleiben_lesbar_in_der_karte(dienst, langer_vorgang, browser, groesse):
    _, v = langer_vorgang
    async with seite(dienst, browser, groesse, angemeldet=True, pfad="/#/vorgaenge") as s:
        zeile = s.locator(f'li[data-vorgang="{v}"] a.vorgang-zeile')
        await zeile.wait_for()
        titel, marke = zeile.locator(".kopf b"), zeile.locator(".kopf .marke-frist")
        assert await marke.count() == 1
        k, t_, m = await zeile.bounding_box(), await titel.bounding_box(), await marke.bounding_box()
        assert t_["width"] >= 100, f"Titel nur {t_['width']}px breit"
        assert t_["height"] <= 5 * 24, f"Titel {t_['height']}px hoch (Zeichen untereinander)"
        assert m["x"] + m["width"] <= k["x"] + k["width"] + 0.5, "Kennzeichen läuft über den rechten Kartenrand"
        assert await s.evaluate("() => document.documentElement.scrollWidth <= innerWidth")
