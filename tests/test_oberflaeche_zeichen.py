"""Farbige Dienst-Zeichen und Zeichen je Bereich als gemeinsamer Baustein (Issue #548, Umbau Design Schritt 1).

Maßgeblich ist die Seite „Inbox und Vorgänge: gültiges Design“ (Kommentar in #566, 28.12.2026): fünf Dienst-Zeichen in
festen Farben, neun Bereichs-Zeichen; der Name des Dienstes oder Bereichs ist der zugängliche Name, nie nur Farbe.
Alle Daten sind erfunden (Beispielmonat, tests/beispiel.py).
"""
from datetime import date, timedelta

import pytest

import beispiel
from test_oberflaeche import BROWSER, HANDY, RECHNER, dienst, seite, t  # noqa: F401 – dienst ist eine Fixture

FARBEN = {"imessage": "#1E9E45", "whatsapp": "#0B7A6B", "signal": "#3A5BD9", "linkedin": "#0A66C2", "mail": "#B4501E"}
BEREICHE = ["braucht_dich", "antwort", "zur_kenntnis", "neu", "spaeter", "wieder_da", "meldung", "rundschreiben", "werbung"]

ALLE_ZEICHEN = """async () => {
  const m = await import('/app.js');
  const kanaele = ['imessage', 'whatsapp', 'signal', 'linkedin', 'mail'];
  const wurzel = document.createElement('div'); wurzel.id = 'probe'; document.body.append(wurzel);
  const lesen = (e) => { const r = e.getBoundingClientRect(), c = getComputedStyle(e);
    return { name: e.getAttribute('aria-label'), rolle: e.getAttribute('role'), breite: r.width, hoehe: r.height,
             hintergrund: c.backgroundColor, farbe: c.color, svg: e.querySelectorAll('svg').length, teile: e.querySelectorAll('svg > *').length,
             sichtbarerText: e.textContent.trim() }; };
  const dienste = {}, klein = {}, bereiche = {};
  for (const k of kanaele) { const e = m.dienstZeichen(k); wurzel.append(e); dienste[k] = lesen(e);
    const f = m.dienstZeichen(k, true); wurzel.append(f); klein[k] = lesen(f); }
  for (const b of m.BEREICHE) { const e = m.bereichZeichen(b); wurzel.append(e); bereiche[b] = lesen(e); }
  return { dienste, klein, bereiche, liste: m.BEREICHE };
}"""


def rgb(hexwert: str) -> str:
    h = hexwert.lstrip("#")
    return "rgb(%d, %d, %d)" % tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def leuchtdichte(css: str) -> float:
    kanaele = [int(x) for x in css[css.index("(") + 1:css.index(")")].split(",")[:3]]
    lin = [(c / 255 / 12.92) if c / 255 <= 0.03928 else ((c / 255 + 0.055) / 1.055) ** 2.4 for c in kanaele]
    return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]


@pytest.fixture
def monat(speicher):
    tag = date.today() - timedelta(days=27)
    return speicher, beispiel.anlegen(speicher, (tag - timedelta(days=tag.weekday())).isoformat())


@pytest.mark.parametrize("browser", BROWSER)
@pytest.mark.parametrize("farben", ["light", "dark"])
async def test_baustein_dienst_und_bereichszeichen(dienst, browser, farben):
    async with seite(dienst, browser, HANDY, angemeldet=True, farben=farben, pfad="/#/eingang") as s:
        await s.get_by_role("heading", level=1).first.wait_for()  # erst wenn die App ihren Textkatalog geladen hat (sonst Wackler: leerer Name)
        r = await s.evaluate(ALLE_ZEICHEN)
    assert list(r["dienste"]) == list(FARBEN)
    for kanal, farbe in FARBEN.items():
        z, k = r["dienste"][kanal], r["klein"][kanal]
        assert z["name"] == t("web.kanal." + kanal) and z["rolle"] == "img", z  # Name statt Farbe
        assert (z["breite"], z["hoehe"]) == (20, 20) and (k["breite"], k["hoehe"]) == (14, 14), (z, k)
        assert z["hintergrund"] == rgb(farbe), (kanal, z)
        assert z["svg"] == 1 and z["teile"] >= 1, z
        # Kontrast weißes Symbol auf der Farbe des Dienstes: mindestens 3 : 1 (Zeichen, nicht Fließtext)
        assert 1.05 / (leuchtdichte(z["hintergrund"]) + 0.05) >= 3, (kanal, z)
    assert r["liste"] == BEREICHE
    for b in BEREICHE:
        z = r["bereiche"][b]
        assert z["name"] == t("web.zeichen." + b) and z["rolle"] == "img", z
        assert z["breite"] > 0 and z["svg"] == 1 and z["teile"] >= 1, z
    assert len({r["bereiche"][b]["name"] for b in BEREICHE}) == 9


@pytest.mark.parametrize("browser", BROWSER)
@pytest.mark.parametrize("groesse", [HANDY, RECHNER])
async def test_liste_und_verlauf_zeigen_farbige_zeichen(dienst, monat, browser, groesse):
    async with seite(dienst, browser, groesse, angemeldet=True, pfad="/#/eingang") as s:
        zeilen = s.locator(".bereiche ul.eingang > li > a.zeile")
        await zeilen.first.wait_for()
        farben = await zeilen.evaluate_all("(a) => a.map((z) => { const d = z.querySelector(':scope > .karte-zeichen > .dienst');"
                                           " return [d.dataset.dienst, getComputedStyle(d).backgroundColor, z.innerText]; })")
        assert farben
        for kanal, hintergrund, text in farben:
            assert hintergrund == rgb(FARBEN[kanal]), (kanal, hintergrund)
            assert t("web.kanal." + kanal) not in text.split("\n")[:1]  # kein Wort mehr in der Kachel
        assert await s.locator(".kanalwort, .kanalzeichen").count() == 0
