"""Später-Liste: Knopf „Zurückholen“ je Unterhaltung (#222), Entwurf A. Browser-Tests auf Handy- und Rechnerbreite, erfundene Daten."""
from datetime import timedelta

import pytest

from inbox import texte
from test_oberflaeche import BROWSER, HANDY, RECHNER, dienst, seite, t  # noqa: F401 – dienst ist eine Fixture
from test_oberflaeche_eingang import SAMMEL, eingang, monat, name  # noqa: F401 – monat ist eine Fixture
from test_oberflaeche_handgriffe import HINWEIS, rueckgaengig, zeile
from test_oberflaeche_spaeter import MI, frueher_aufgenommen, hinweis_leer, iso, naechster, um, utc  # noqa: F401
from test_oberflaeche_wichtig import ziel

KNOPF = "button.zurueckholen"


def hinweis_zurueckgeholt(u, sprache: str = "de") -> str:
    return texte.text(sprache, "web.handgriff.hinweis_zurueckgeholt", name=name(u))


async def spaeter_bereich(s):
    await s.locator(SAMMEL + '[data-bereich="spaeter"]').click()
    await s.locator(".bereiche h2.bereich-titel").wait_for()


@pytest.mark.parametrize("browser", BROWSER)
@pytest.mark.parametrize("groesse", [HANDY, RECHNER])
async def test_zurueckholen_mit_hinweis_und_rueckgaengig(dienst, monat, browser, groesse):
    speicher, _ = monat
    a = ziel(speicher)
    b = next(x for x in speicher.bereiche(anzahl=20)["wartet"]["unterhaltungen"] if x["id"] != a["id"] and name(x) != name(a))
    bis_a, bis_b = um(naechster(MI), 8), um(naechster(MI) + timedelta(days=1), 8)
    speicher.handgriff("spaeter", a["id"], bis=iso(bis_a))
    speicher.handgriff("spaeter", b["id"], bis=iso(bis_b))
    async with seite(dienst, browser, groesse, angemeldet=True, pfad="/#/eingang") as s:
        anfragen = []
        s.on("request", lambda r: anfragen.append((r.method, r.url)) if "/zurueck" in r.url else None)
        await eingang(s)
        await spaeter_bereich(s)
        # Jede Zeile trägt den beschrifteten Knopf, kein Symbol allein.
        for u in (a, b):
            k = zeile(s, u).locator(KNOPF)
            assert (await k.inner_text()).strip() == t("web.handgriff.zurueckholen")
            assert (await k.bounding_box())["height"] >= 44
        nummer = speicher.unterhaltung(a["id"])["spaeter"]["handgriff"]
        await zeile(s, a).locator(KNOPF).click()
        await s.locator(HINWEIS).get_by_text(hinweis_zurueckgeholt(a)).wait_for()
        await zeile(s, a).wait_for(state="hidden")
        assert await zeile(s, b).is_visible()
        assert [(m, u.split("/", 3)[3]) for m, u in anfragen] == [("POST", f"api/handgriffe/{nummer}/zurueck")]
        assert speicher.unterhaltung(a["id"])["spaeter"] is None
        assert speicher.unterhaltung(b["id"])["spaeter"] is not None  # die andere bleibt zurückgestellt
        # Rückgängig stellt dieselbe Zeit wieder her.
        await rueckgaengig(s).click()
        await hinweis_leer(s)
        await zeile(s, a).wait_for()
        assert speicher.unterhaltung(a["id"])["spaeter"]["bis"] == utc(bis_a)
        # Zurückholen ohne Rückgängig: die Unterhaltung steht wieder im Eingang.
        await zeile(s, a).locator(KNOPF).click()
        await s.locator(HINWEIS).get_by_text(hinweis_zurueckgeholt(a)).wait_for()
        await s.locator(".bereiche button.bereich-zurueck").click()
        await s.locator(f'.bereiche li[data-unterhaltung="{a["id"]}"]').wait_for()  # wieder in ihrem Bereich des Eingangs
        await s.locator(SAMMEL + '[data-bereich="spaeter"]').wait_for()  # b ist weiter zurückgestellt


@pytest.mark.parametrize("browser", BROWSER)
@pytest.mark.parametrize("groesse", [HANDY, RECHNER])
async def test_fehler_beim_zurueckholen_bleibt_an_der_zeile(dienst, monat, browser, groesse):
    speicher, _ = monat
    a = ziel(speicher)
    speicher.handgriff("spaeter", a["id"], bis=iso(um(naechster(MI), 8)))
    async with seite(dienst, browser, groesse, angemeldet=True, pfad="/#/eingang", worker=False) as s:
        await eingang(s)
        await spaeter_bereich(s)
        await s.route("**/api/handgriffe/*/zurueck", lambda r: r.abort())
        await zeile(s, a).locator(KNOPF).click()
        await zeile(s, a).get_by_text(t("web.fehler")).wait_for()
        assert await zeile(s, a).is_visible()
        assert await rueckgaengig(s).count() == 0
        assert speicher.unterhaltung(a["id"])["spaeter"] is not None


def test_texte_zurueckholen_in_deutsch_und_englisch():
    assert t("web.handgriff.zurueckholen") == "Zurückholen"
    assert t("web.handgriff.zurueckholen", "en") == "Bring back"
    assert texte.text("de", "web.handgriff.hinweis_zurueckgeholt", name="Ida Sommer") == "Zurückgeholt · Ida Sommer"
    assert texte.text("en", "web.handgriff.hinweis_zurueckgeholt", name="Ida Sommer") == "Brought back · Ida Sommer"
