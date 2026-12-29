"""Kopf und Karten-Kopfzeile am Handy nach dem gültigen Design (#632): Dienst-Zeichen, Name und Datum stehen auf einer Linie,
auch wenn der Name antippbar ist; die Tippfläche bleibt dabei mindestens 44 px hoch. Alle Daten sind erfunden."""
import pytest

from test_bewertung import _antwort_unterhaltung
from test_oberflaeche import BROWSER, HANDY, dienst, seite, t  # noqa: F401 – dienst ist eine Fixture
from test_oberflaeche_ordnung import ANTWORT, bewerten
from test_oberflaeche_vorgaenge import monat, umzug  # noqa: F401 – Fixtures

MITTEN = """(k) => { const m = (e) => { const r = e.getBoundingClientRect(); return r.top + r.height / 2; };
  const z = k.querySelector('.karte-zeichen [data-dienst]'), n = k.querySelector('.karte-name'), d = k.querySelector('.karte-kopf time');
  const a = n.querySelector('a');
  const r = a ? a.getBoundingClientRect() : null;
  const w = document.createRange(); w.selectNodeContents(n); const tr = w.getBoundingClientRect();
  let flaeche = null;
  if (a) { const x = r.left + r.width / 2, y = tr.top + tr.height / 2;
    const trifft = (dy) => { const e = document.elementFromPoint(x, y + dy); return !!e && (e === a || a.contains(e)); };
    flaeche = trifft(-20) && trifft(20); }
  return { zeichen: m(z), name: tr.top + tr.height / 2, datum: d ? m(d) : null, link: !!a, flaeche }; }"""


async def _pruefen(karten):
    n = await karten.count()
    assert n >= 2
    arten = set()
    for i in range(n):
        k = karten.nth(i)
        await k.evaluate("(e) => e.scrollIntoView({ block: 'center' })")
        m = await k.evaluate(MITTEN)
        arten.add(m["link"])
        assert abs(m["zeichen"] - m["name"]) <= 3, m  # Zeichen und Name auf einer Linie
        if m["datum"] is not None:
            assert abs(m["datum"] - m["name"]) <= 4, m
        if m["link"]:
            assert m["flaeche"], m  # die Tippfläche reicht 20 px über und unter die Zeile
    assert arten == {True, False}, arten  # mit und ohne antippbaren Namen geprüft


@pytest.mark.parametrize("browser", BROWSER)
async def test_karte_zeichen_name_datum_auf_einer_linie_in_unterhaltung(dienst, monat, browser):
    speicher, _ = monat
    ziel, _ = _antwort_unterhaltung(speicher)
    bewerten(speicher, ziel, "antwort_auf_dich", kurz="Antwort mit zwei Rückfragen.", antwort=ANTWORT)
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad=f"/#/unterhaltung/{ziel}") as s:
        await s.locator(".detail .eine-karte.chat").first.wait_for()
        await _pruefen(s.locator(".detail .eine-karte.chat"))


@pytest.mark.parametrize("browser", BROWSER)
async def test_karte_zeichen_name_datum_auf_einer_linie_in_zeitleiste(dienst, umzug, browser):
    speicher, v, u, n = umzug
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad=f"/#/vorgaenge/{v}") as s:
        karten = s.locator('[data-abschnitt="zeitleiste"] li > .eine-karte')
        await karten.first.wait_for()
        await _pruefen(karten)


UNTERSEITE = """() => { const m = (e) => { const r = e.getBoundingClientRect(); return { mitte: r.top + r.height / 2, oben: r.top, unten: r.bottom, links: r.left, rechts: r.right, b: r.width, h: r.height }; };
  const z = document.querySelector('main .zurueck'), s = document.querySelector('.kopf-setup');
  const mehr = document.querySelector('main .kopf-zeile details.mehr > summary');
  return { zurueck: z ? m(z) : null, setup: s ? m(s) : null, mehr: mehr && mehr.offsetParent ? m(mehr) : null }; }"""


async def _unterseite_pruefen(s):
    m = await s.evaluate(UNTERSEITE)
    assert m["zurueck"] and m["setup"], m
    assert abs(m["setup"]["mitte"] - m["zurueck"]["mitte"]) <= 2, m  # Setup-Knopf auf der Linie von „‹ Inbox“
    assert m["setup"]["h"] == 44 and m["setup"]["b"] == 44, m
    if m["mehr"]:
        assert m["mehr"]["b"] == 44 and m["mehr"]["h"] == 44, m  # ⋯ ist ebenso ein 44-px-Knopf …
        assert m["mehr"]["links"] >= m["setup"]["rechts"] or m["mehr"]["rechts"] <= m["setup"]["links"] \
            or m["mehr"]["oben"] >= m["setup"]["unten"] or m["mehr"]["unten"] <= m["setup"]["oben"], m  # … und überlappt nichts
        radius = await s.evaluate("() => getComputedStyle(document.querySelector('main .kopf-zeile details.mehr > summary')).borderRadius")
        assert radius in ("50%", "22px"), radius  # rund wie der Setup-Knopf


@pytest.mark.parametrize("browser", BROWSER)
async def test_unterseite_setup_knopf_auf_linie_des_rueckwegs_unterhaltung(dienst, monat, browser):
    speicher, _ = monat
    ziel, _ = _antwort_unterhaltung(speicher)
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad=f"/#/unterhaltung/{ziel}") as s:
        await s.locator("main .zurueck").first.wait_for()
        await _unterseite_pruefen(s)


@pytest.mark.parametrize("browser", BROWSER)
async def test_unterseite_setup_knopf_auf_linie_des_rueckwegs_vorgang(dienst, umzug, browser):
    speicher, v, u, n = umzug
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad=f"/#/vorgaenge/{v}") as s:
        await s.locator("main .zurueck").first.wait_for()
        await _unterseite_pruefen(s)
