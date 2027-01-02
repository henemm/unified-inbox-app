"""Abschnitt „Vorschläge“ auf der Seite „Gelernt“ (#272, Variante A). Alle Daten sind erfunden."""
import pytest

from inbox import texte
from test_lernen_regeln import mail
from test_oberflaeche import BROWSER, HANDY, RECHNER, dienst, seite, t  # noqa: F401 – dienst ist eine Fixture
from test_oberflaeche_eingang import monat  # noqa: F401 – monat ist eine Fixture
from test_vorschlaege import DOMAIN, WARE, ware, wochen

PFAD = "/#/einstellungen/gelernt"


def konto(speicher) -> int:
    speicher.eigene_kennung_anlegen({"art": "mail", "wert": "robin@keller.example", "name": "Robin Keller"})
    return next(k["id"] for k in speicher.konten() if k["kanal"] == "mail")


def beantwortet(speicher, k, faden="antwort"):
    mail(speicher, k, WARE[0], faden=faden, betreff="Reklamation Nr. 1")
    mail(speicher, k, WARE[0], faden=faden, betreff="Re: Reklamation Nr. 1", ausgehend=True)


def ermitteln(speicher) -> dict:
    return {v["art"]: v for v in speicher.regel_vorschlaege_ermitteln()}


def karte(s, vorschlag):
    return s.locator(f'[data-vorschlag="{vorschlag["id"]}"]')


def satz(schluessel, **werte) -> str:
    return texte.text("de", "web.gelernt." + schluessel, **werte)


@pytest.mark.parametrize("browser", BROWSER)
@pytest.mark.parametrize("groesse", (HANDY, RECHNER))
async def test_karten_zeigen_herkunft_beleg_und_betroffene_vor_dem_uebernehmen(dienst, monat, browser, groesse):
    speicher, _ = monat
    k = konto(speicher)
    ware(speicher, k)
    wochen(speicher, k, 3)
    beantwortet(speicher, k)
    v = ermitteln(speicher)
    async with seite(dienst, browser, groesse=groesse, angemeldet=True, pfad=PFAD) as s:
        await karte(s, v["domain"]).wait_for()
        assert await s.get_by_role("heading", level=2, name=satz("vorschlaege", n=len(v))).count() == 1
        domain = await karte(s, v["domain"]).inner_text()
        assert satz("marke_regeln") in domain and satz("titel_domain", muster=DOMAIN) in domain
        assert satz("ziel_domain") in domain and "betrifft 3 Unterhaltungen" in domain
        assert satz("beantwortet_eine") in domain and "auf keine hast du geantwortet" not in domain
        betreff = await karte(s, v["betreff"]).inner_text()
        assert satz("titel_betreff", muster=v["betreff"]["muster"]) in betreff and "auf keine hast du geantwortet" in betreff
        # Belege sind sofort sichtbar und lassen sich ausblenden.
        belege = karte(s, v["betreff"]).locator("ul.beispiele")
        assert await belege.is_visible(), await belege.count()
        assert await belege.locator("li").count() == 3, await belege.inner_text()
        await karte(s, v["betreff"]).get_by_role("button", name=satz("belege_aus")).click()
        assert not await belege.is_visible()
        assert await s.locator(".vorschlag-warnung", has_text="auf einmal").count() == 0
        assert "Geheimer" not in await s.inner_text("body")
        assert await s.evaluate("document.documentElement.scrollWidth <= innerWidth")


@pytest.mark.parametrize("browser", BROWSER)
async def test_uebernehmen_macht_eine_regel_und_nein_laesst_den_vorschlag_verschwinden(dienst, monat, browser):
    speicher, _ = monat
    k = konto(speicher)
    ware(speicher, k)
    wochen(speicher, k, 3)
    v = ermitteln(speicher)
    async with seite(dienst, browser, angemeldet=True, pfad=PFAD) as s:
        await karte(s, v["domain"]).get_by_role("button", name=satz("uebernehmen")).click()
        regel = s.locator("[data-regel]")
        await regel.wait_for()
        text = await regel.inner_text()
        assert satz("titel_domain", muster=DOMAIN) in text and satz("ziel_domain") in text
        assert "Vorschlag aus deinen Korrekturen, von dir übernommen" in text and "betrifft 3 Unterhaltungen" in text
        await karte(s, v["betreff"]).get_by_role("button", name=satz("nein")).click()
        await karte(s, v["betreff"]).wait_for(state="detached")
        assert await s.locator("[data-vorschlag]").count() == 0
        assert [x["zustand"] for x in speicher.regel_vorschlaege("abgelehnt")] == ["abgelehnt"]
        # Zurücknehmen einer Muster-Regel fragt mit dem Muster als Namen.
        await regel.get_by_role("button", name=t("web.gelernt.zuruecknehmen")).click()
        assert await regel.get_by_role("alertdialog").locator("p").inner_text() == satz("frage", name=DOMAIN, n=3)


@pytest.mark.parametrize("browser", BROWSER)
async def test_ab_50_betroffenen_warnt_die_karte(dienst, monat, browser):
    speicher, _ = monat
    k = konto(speicher)
    for i in range(50):
        mail(speicher, k, WARE[i % 3], betreff=f"{i} Angebot")
    v = ermitteln(speicher)
    async with seite(dienst, browser, angemeldet=True, pfad=PFAD) as s:
        await karte(s, v["domain"]).wait_for()
        assert await karte(s, v["domain"]).locator(".vorschlag-warnung").inner_text() == satz("viele", n=50)


@pytest.mark.parametrize("browser", BROWSER)
async def test_schon_entschiedener_vorschlag_meldet_den_fehler_und_laedt_neu(dienst, monat, browser):
    speicher, _ = monat
    ware(speicher, konto(speicher))
    v = ermitteln(speicher)
    async with seite(dienst, browser, angemeldet=True, pfad=PFAD) as s:
        await karte(s, v["domain"]).wait_for()
        speicher.regel_vorschlag_ablehnen(v["domain"]["id"])
        await karte(s, v["domain"]).get_by_role("button", name=satz("uebernehmen")).click()
        await karte(s, v["domain"]).wait_for(state="detached")
        await s.get_by_role("alert").filter(has_text=t("web.fehler")).wait_for()
