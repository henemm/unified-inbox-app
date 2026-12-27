"""Die Seite „Gelernt“ unter Setup (#246, Variante B): Regeln mit Beleg und Beispielen, Zurücknehmen mit Rückfrage, Messung.
Alle Daten sind erfunden."""
import pytest

from inbox import texte, texte_de, texte_en
from test_lernen_regeln import BRANDT, KRUMM, mit_regel, bereich
from test_oberflaeche import BROWSER, HANDY, RECHNER, dienst, seite, t  # noqa: F401 – dienst ist eine Fixture
from test_oberflaeche_eingang import monat  # noqa: F401 – monat ist eine Fixture


def mit_regeln(speicher):
    konto = next(k["id"] for k in speicher.konten() if k["kanal"] == "mail")
    speicher.eigene_kennung_anlegen({"art": "mail", "wert": "robin@keller.example", "name": "Robin Keller"})
    brandt = mit_regel(speicher, konto, BRANDT, anzahl=5)
    krumm = mit_regel(speicher, konto, KRUMM, anzahl=1)
    return brandt, krumm


def test_texte_in_beiden_sprachen():
    for schluessel in [k for k in texte_de.TEXTE if k.startswith("web.gelernt.")]:
        assert schluessel in texte_en.TEXTE and texte_en.TEXTE[schluessel]


@pytest.mark.parametrize("browser", BROWSER)
@pytest.mark.parametrize("groesse", (HANDY, RECHNER))
async def test_gelernt_zeigt_regeln_beleg_und_messung(dienst, monat, browser, groesse):
    speicher, _ = monat
    (brandt, _, _), _ = mit_regeln(speicher)
    async with seite(dienst, browser, groesse=groesse, angemeldet=True, pfad="/#/einstellungen/gelernt") as s:
        await s.get_by_role("heading", level=1, name=t("web.gelernt.titel")).wait_for()
        await s.locator("[data-regel]").first.wait_for()
        assert await s.locator("[data-regel]").count() == 2
        assert await s.get_by_role("heading", level=2, name=texte.text("de", "web.gelernt.regeln", n=2)).count() == 1
        erste = s.locator("[data-regel]", has_text=BRANDT[0]).first
        text = await erste.inner_text()
        assert BRANDT[1] in text and "betrifft 5 Unterhaltungen" in text and "Nicht persönlich" in text
        # Beispiele: höchstens drei, dann „und 2 weitere“; erst nach dem Tipp sichtbar.
        bsp = erste.locator("ul.beispiele")
        assert not await bsp.is_visible()
        await erste.get_by_role("button", name=t("web.gelernt.beispiele_an")).click()
        assert await bsp.locator("li").count() == 4 and "und 2 weitere" in await bsp.inner_text()
        assert await s.locator("[data-messung]").count() == 1
        assert "%" in await s.locator("[data-messung]").inner_text()
        assert "Geheimer" not in await s.inner_text("body")


@pytest.mark.parametrize("browser", BROWSER)
async def test_zuruecknehmen_fragt_erst_nach_und_wirkt_dann(dienst, monat, browser):
    speicher, _ = monat
    (brandt, _, regel), _ = mit_regeln(speicher)
    assert bereich(speicher, brandt[1]) == "rundschreiben"
    async with seite(dienst, browser, angemeldet=True, pfad="/#/einstellungen/gelernt") as s:
        karte = s.locator("[data-regel]", has_text=BRANDT[0]).first
        await karte.wait_for()
        await karte.get_by_role("button", name=t("web.gelernt.zuruecknehmen")).click()
        frage = karte.get_by_role("alertdialog")
        assert await frage.locator("p").inner_text() == texte.text("de", "web.gelernt.frage", name=BRANDT[0], n=5)
        # Abbrechen ändert nichts.
        await frage.get_by_role("button", name=t("web.gelernt.abbrechen")).click()
        assert len(speicher.regeln()) == 2 and bereich(speicher, brandt[1]) == "rundschreiben"
        await karte.get_by_role("button", name=t("web.gelernt.zuruecknehmen")).click()
        await karte.get_by_role("alertdialog").get_by_role("button", name=t("web.gelernt.zuruecknehmen")).click()
        await s.wait_for_function("() => document.querySelectorAll('[data-regel]').length === 1")
        assert [r["absender"]["wert"] for r in speicher.regeln()] == [KRUMM[1]]
        # Der Handgriff „Nicht persönlich“ galt für den ganzen Verlauf (#382) und bleibt: die Regel ist weg, die Zeile nicht.
        assert bereich(speicher, brandt[1]) == "rundschreiben"


@pytest.mark.parametrize("browser", BROWSER)
async def test_leerer_zustand_und_einstieg_in_setup(dienst, monat, browser):
    async with seite(dienst, browser, angemeldet=True, pfad="/#/einstellungen") as s:
        abschnitt = s.locator('[data-abschnitt="gelernt"]')
        await abschnitt.wait_for()
        assert t("web.gelernt.einstieg_leer") in await abschnitt.inner_text()
        await abschnitt.get_by_role("link", name=t("web.gelernt.ansehen")).click()
        await s.get_by_role("heading", level=1, name=t("web.gelernt.titel")).wait_for()
        await s.get_by_text(t("web.gelernt.leer"), exact=True).wait_for()
        await s.get_by_role("link", name="‹ " + t("web.nav.einstellungen")).click()
        await s.get_by_role("heading", level=1, name=t("web.nav.einstellungen")).wait_for()


@pytest.mark.parametrize("browser", BROWSER)
async def test_einstieg_zaehlt_regeln(dienst, monat, browser):
    speicher, _ = monat
    mit_regeln(speicher)
    async with seite(dienst, browser, angemeldet=True, pfad="/#/einstellungen") as s:
        abschnitt = s.locator('[data-abschnitt="gelernt"]')
        await abschnitt.wait_for()
        assert "2 Regeln wirken" in await abschnitt.inner_text()
