"""Leiste der Web-App nach Gestaltung A (#85): fünf Punkte, runder Suchknopf, Störungszahl an Setup. Alle Daten sind erfunden."""
import re

import pytest

import beispiel
from test_oberflaeche import BROWSER, HANDY, RECHNER, axe_modul, dienst, seite, t  # noqa: F401 – dienst ist eine Fixture

SCHMAL = {"width": 288, "height": 700}
KLEIN = {"width": 375, "height": 700}
NAMEN = ("Today", "Inbox", "Vorgänge", "Meets", "People", "Setup")


@pytest.fixture
def monat(speicher):
    return speicher, beispiel.anlegen(speicher)


def _stoerung(speicher, anzahl=1):
    for i in range(anzahl):
        konto = speicher.konto_anlegen({"kanal": "mail", "kurzname": f"gm{i}", "bezeichnung": f"Geschäftliche E-Mail {i}"})["id"]
        speicher.konto_zustand_setzen(konto, "gestoert", "verbindung")


def test_namen_in_beiden_sprachen():
    for sprache in ("de", "en"):
        erwartet = [("Cases" if n == "Vorgänge" else n) if sprache == "en" else n for n in NAMEN]  # nur dieser Name ist übersetzt
        assert [t("web.nav." + k, sprache) for k in ("heute", "eingang", "vorgaenge", "termine", "personen", "einstellungen")] == erwartet
    assert t("web.nav.suche") == "Suche"


@pytest.mark.parametrize("browser", BROWSER)
async def test_fuenf_namen_und_runder_suchknopf_am_handy(dienst, browser):
    async with seite(dienst, browser, HANDY, angemeldet=True) as s:
        nav = s.get_by_role("navigation")
        await nav.wait_for()
        for name in NAMEN:
            assert await nav.get_by_role("link", name=name, exact=True).is_visible(), name
        kasten = await nav.bounding_box()
        # schwebend: nicht volle Breite, mit Abstand zum unteren Rand, Suchknopf rechts daneben
        assert kasten["width"] < HANDY["width"] - 60 and kasten["x"] >= 10
        assert HANDY["height"] - (kasten["y"] + kasten["height"]) >= 10
        suche = await nav.get_by_role("link", name=t("web.nav.suche"), exact=True).bounding_box()
        assert round(suche["width"]) == round(suche["height"]) == 64
        assert suche["x"] >= kasten["x"] + kasten["width"] and suche["x"] + suche["width"] <= HANDY["width"]
        assert await nav.get_by_role("link").count() == 7


@pytest.mark.parametrize("browser", BROWSER)
@pytest.mark.parametrize("groesse", (HANDY, KLEIN))
async def test_namen_sind_sichtbar_und_nicht_abgeschnitten(dienst, browser, groesse):
    async with seite(dienst, browser, groesse, angemeldet=True) as s:
        await s.get_by_role("navigation").wait_for()
        messung = await s.evaluate("""() => [...document.querySelectorAll('nav a:not(.sk)')].map(a => {
          const n = a.querySelector('span'), r = a.getBoundingClientRect();
          return [a.textContent.trim(), r.width, !!n && n.scrollWidth <= n.clientWidth + 1 && getComputedStyle(n).display !== 'none', n && [n.scrollWidth, n.clientWidth, getComputedStyle(n).display, getComputedStyle(n).fontFamily]];
        })""")
        assert [m[0] for m in messung] == list(NAMEN)
        assert all(breite >= 44 and ok for _, breite, ok, _d in messung), [(m[0], m[1], m[3][0] if m[3] else None) for m in messung]


@pytest.mark.parametrize("browser", BROWSER)
async def test_nur_symbole_wenn_namen_nicht_passen(dienst, browser):
    async with seite(dienst, browser, SCHMAL, angemeldet=True) as s:
        nav = s.get_by_role("navigation")
        await nav.wait_for()
        await s.wait_for_function("() => document.querySelector('nav').classList.contains('nur')")
        for name in NAMEN:
            assert await nav.get_by_role("link", name=name, exact=True).count() == 1, name  # Name bleibt als Beschriftung
        assert await s.evaluate("() => [...document.querySelectorAll('nav a:not(.sk) span')].every(n => n.getBoundingClientRect().width === 0 || getComputedStyle(n).position === 'absolute')")
        assert await s.get_by_role("heading", level=1).inner_text() == "Today"


@pytest.mark.parametrize("browser", BROWSER)
async def test_zahl_an_setup_bei_stoerung(dienst, monat, browser):
    speicher, _ = monat
    _stoerung(speicher, 2)
    async with seite(dienst, browser, HANDY, angemeldet=True) as s:
        zahl = s.locator("nav a b.zahl")
        await zahl.wait_for()
        assert (await zahl.inner_text()).strip() == "2"
        link = s.get_by_role("navigation").get_by_role("link", name=re.compile(r"^Setup\s*, 2 Quellen gestört$"))
        assert await link.count() == 1
        assert await s.locator("nav b.zahl").count() == 1


@pytest.mark.parametrize("browser", BROWSER)
async def test_zahl_einzahl_und_keine_ohne_stoerung(dienst, monat, browser):
    speicher, _ = monat
    async with seite(dienst, browser, HANDY, angemeldet=True) as s:
        await s.get_by_role("heading", level=1).wait_for()
        await s.locator("main .karte, main .hinweiskarte, main .ortzeile").first.wait_for(state="attached")
        assert await s.locator("nav b.zahl").count() == 0
        assert await s.get_by_role("navigation").get_by_role("link", name="Setup", exact=True).count() == 1
    _stoerung(speicher, 1)
    async with seite(dienst, browser, HANDY, angemeldet=True) as s:
        await s.locator("nav a b.zahl").wait_for()
        assert await s.get_by_role("navigation").get_by_role("link", name=re.compile(r"^Setup\s*, 1 Quelle gestört$")).count() == 1


@pytest.mark.parametrize("browser", BROWSER)
async def test_today_ohne_stoerungskarte(dienst, monat, browser):
    speicher, _ = monat
    _stoerung(speicher, 1)
    async with seite(dienst, browser, HANDY, angemeldet=True) as s:
        await s.locator("nav a b.zahl").wait_for()
        assert await s.locator("main .hinweiskarte.achtung").count() == 0
        assert "gestört" not in " ".join(await s.locator("main h2").all_inner_texts())


@pytest.mark.parametrize("browser", BROWSER)
async def test_seitenleiste_am_rechner(dienst, monat, browser):
    speicher, _ = monat
    _stoerung(speicher, 1)
    async with seite(dienst, browser, RECHNER, angemeldet=True) as s:
        nav = s.get_by_role("navigation")
        await nav.wait_for()
        await s.locator("nav a b.zahl").wait_for()
        kasten = await nav.bounding_box()
        assert 8 <= kasten["x"] <= 16 and kasten["width"] < RECHNER["width"] / 3
        namen = [x.strip() for x in await s.locator("nav a").all_inner_texts()]
        erwartet = [*NAMEN[:5], t("web.nav.suche"), "Setup"]
        assert all(n.startswith(e) for n, e in zip(namen, erwartet)) and len(namen) == 7, namen
        zahl = await s.locator("nav a b.zahl").bounding_box()
        setup = await nav.get_by_role("link", name="Setup", exact=False).bounding_box()
        assert zahl["x"] > setup["x"] + setup["width"] / 2 and round(zahl["width"]) == round(zahl["height"])


@pytest.mark.parametrize("browser", BROWSER)
@pytest.mark.parametrize("farben", ("light", "dark"))
@pytest.mark.parametrize("groesse", (HANDY, RECHNER))
async def test_leiste_ohne_barriereverstoss(dienst, monat, browser, farben, groesse):
    speicher, _ = monat
    _stoerung(speicher, 1)
    async with seite(dienst, browser, groesse, angemeldet=True, farben=farben) as s:
        await s.locator("nav a b.zahl").wait_for()
        verstoesse = [(v["id"], v["help"]) for v in (await axe_modul.Axe().run(s)).response["violations"]]
        assert not verstoesse, (farben, verstoesse)
