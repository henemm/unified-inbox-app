"""Leiste der Web-App nach Gestaltung A (#85): fünf Punkte, runder Suchknopf, Störungszahl an Setup. Alle Daten sind erfunden."""
import re

import pytest

import beispiel
from test_oberflaeche import BROWSER, HANDY, RECHNER, axe_modul, dienst, seite, t  # noqa: F401 – dienst ist eine Fixture

SCHMAL = {"width": 270, "height": 700}
KLEIN = {"width": 375, "height": 700}
ENG = {"width": 320, "height": 700}
NAMEN = ("Inbox", "Vorgänge", "Meets", "Contacts", "Setup")
NAMEN_LEISTE = ("Inbox", "Vorgänge", "Meets", "Contacts", "Suche")  # am Handy; Setup sitzt dort oben rechts
GROSS = {"width": 430, "height": 800}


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
        assert [t("web.nav." + k, sprache) for k in ("eingang", "vorgaenge", "termine", "personen", "einstellungen")] == erwartet
    assert t("web.nav.suche") == "Suche"
    for sprache in ("de", "en"):  # der Rückweg heißt wie der Menüpunkt (#740)
        assert t("web.person.zurueck", sprache) == "Contacts"


@pytest.mark.parametrize("browser", BROWSER)
async def test_sechs_namen_ueber_die_ganze_breite_und_setup_oben_rechts(dienst, browser):  # #351
    async with seite(dienst, browser, HANDY, angemeldet=True) as s:
        nav = s.get_by_role("navigation")
        await nav.wait_for()
        for name in NAMEN_LEISTE:
            assert await nav.get_by_role("link", name=name, exact=True).is_visible(), name
        assert await nav.get_by_role("link").count() == 5  # Setup bleibt für den Rechner im Dokument, ist am Handy aber verborgen
        kasten = await nav.bounding_box()
        # schwebend über die ganze Breite, mit Abstand zum unteren Rand, kein runder Extra-Knopf mehr
        assert kasten["x"] >= 10 and HANDY["width"] - (kasten["x"] + kasten["width"]) >= 10 and kasten["width"] > HANDY["width"] - 30
        assert HANDY["height"] - (kasten["y"] + kasten["height"]) >= 10
        setup = s.locator(".kopf-setup")
        assert await setup.is_visible() and not await nav.get_by_role("link", name="Setup", exact=True).is_visible()
        k = await setup.bounding_box()
        assert round(k["width"]) == round(k["height"]) == 44  # Tippfläche wie die Lupe im Entwurf C
        assert k["y"] < 80 and k["x"] + k["width"] <= HANDY["width"] - 10 and k["x"] > HANDY["width"] / 2
        assert await setup.get_attribute("href") == "#/einstellungen"


@pytest.mark.parametrize("browser", BROWSER)
@pytest.mark.parametrize("groesse", (ENG, KLEIN, HANDY, GROSS))
async def test_beschriftung_mindestens_11_px_ohne_ueberlauf(dienst, browser, groesse):  # #351
    async with seite(dienst, browser, groesse, angemeldet=True) as s:
        await s.get_by_role("navigation").wait_for()
        messung = await s.evaluate("""() => [...document.querySelectorAll('nav a')].filter(a => a.getClientRects().length).map(a => {
          const n = a.querySelector('span'), r = a.getBoundingClientRect(), f = parseFloat(getComputedStyle(n).fontSize);
          return [n.textContent.trim(), r.width, f, n.scrollWidth <= n.clientWidth, getComputedStyle(n).display !== 'none' && n.getBoundingClientRect().width > 0];
        })""")
        assert [m[0] for m in messung] == list(NAMEN_LEISTE)
        assert all(f >= 11 and ueberlauf and sichtbar and breite >= 44 for _, breite, f, ueberlauf, sichtbar in messung), messung
        assert not await s.evaluate("() => document.querySelector('nav').classList.contains('nur')")
        assert await s.evaluate("() => document.documentElement.scrollWidth <= innerWidth")


@pytest.mark.parametrize("browser", BROWSER)
async def test_nur_symbole_wenn_namen_nicht_passen(dienst, browser):
    async with seite(dienst, browser, SCHMAL, angemeldet=True) as s:
        nav = s.get_by_role("navigation")
        await nav.wait_for()
        await s.wait_for_function("() => document.querySelector('nav').classList.contains('nur')")
        for name in NAMEN_LEISTE:
            assert await nav.get_by_role("link", name=name, exact=True).count() == 1, name  # Name bleibt als Beschriftung
        assert await s.get_by_role("link", name="Setup", exact=True).count() == 1  # Setup oben rechts, nur als Symbol mit Namen
        assert await s.evaluate("() => [...document.querySelectorAll('nav a span')].every(n => n.getBoundingClientRect().width === 0 || getComputedStyle(n).position === 'absolute')")
        assert await s.get_by_role("heading", level=1).inner_text() == "Inbox"


@pytest.mark.parametrize("browser", BROWSER)
async def test_zahl_an_setup_bei_stoerung(dienst, monat, browser):
    speicher, _ = monat
    _stoerung(speicher, 2)
    async with seite(dienst, browser, HANDY, angemeldet=True) as s:
        zahl = s.locator(".kopf-setup b.zahl")  # am Handy sitzt Setup oben rechts (#351)
        await zahl.wait_for()
        assert (await zahl.inner_text()).strip() == "2"
        link = s.get_by_role("link", name=re.compile(r"^Setup\s*, 2 Quellen gestört$"))
        assert await link.count() == 1
        assert await s.locator("b.zahl:visible").count() == 1


@pytest.mark.parametrize("browser", BROWSER)
async def test_zahl_einzahl_und_keine_ohne_stoerung(dienst, monat, browser):
    speicher, _ = monat
    async with seite(dienst, browser, HANDY, angemeldet=True) as s:
        await s.get_by_role("heading", level=1).wait_for()
        await s.locator("main .karte, main .hinweiskarte, main .ortzeile").first.wait_for(state="attached")
        assert await s.locator("b.zahl").count() == 0
        assert await s.get_by_role("link", name="Setup", exact=True).count() == 1
    _stoerung(speicher, 1)
    async with seite(dienst, browser, HANDY, angemeldet=True) as s:
        await s.locator(".kopf-setup b.zahl").wait_for()
        assert await s.get_by_role("link", name=re.compile(r"^Setup\s*, 1 Quelle gestört$")).count() == 1


@pytest.mark.parametrize("browser", BROWSER)
async def test_today_ohne_stoerungskarte(dienst, monat, browser):
    speicher, _ = monat
    _stoerung(speicher, 1)
    async with seite(dienst, browser, HANDY, angemeldet=True) as s:
        await s.locator(".kopf-setup b.zahl").wait_for()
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
        erwartet = [*NAMEN[:4], t("web.nav.suche"), "Setup"]
        assert all(n.startswith(e) for n, e in zip(namen, erwartet)) and len(namen) == 6, namen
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
        await s.locator("b.zahl:visible").first.wait_for()
        verstoesse = [(v["id"], v["help"]) for v in (await axe_modul.Axe().run(s)).response["violations"]]
        assert not verstoesse, (farben, verstoesse)
