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


def viele(speicher, k, anzahl) -> list[dict]:
    """`anzahl` Domain-Vorschläge; Domain i betrifft i + 3 Unterhaltungen (die ersten zwei Buchstaben halten die Betreffs verschieden)."""
    for i in range(anzahl):
        for n in range(i + 3):
            mail(speicher, k, (f"Post {n}", f"post{n % 3}@laden{i:02}.example"), betreff=f"{chr(97 + i % 26)}{i:02}{n:02} Neues")
    return sorted((v for v in speicher.regel_vorschlaege_ermitteln() if v["art"] == "domain"), key=lambda v: -v["betrifft"])


@pytest.mark.parametrize("browser", BROWSER)
@pytest.mark.parametrize("groesse", (HANDY, RECHNER))
async def test_viele_vorschlaege_zeigen_die_drei_groessten_dann_je_zehn_weitere(dienst, monat, browser, groesse):
    speicher, _ = monat
    v = viele(speicher, konto(speicher), 16)
    async with seite(dienst, browser, groesse=groesse, angemeldet=True, pfad=PFAD) as s:
        karten = s.locator("[data-vorschlag]")

        async def nummern():
            return [int(await k.get_attribute("data-vorschlag")) for k in await karten.all()]

        await karte(s, v[0]).wait_for()
        assert await nummern() == [x["id"] for x in v[:3]]
        assert await s.get_by_role("heading", level=2, name=satz("vorschlaege", n=16)).count() == 1
        knopf = s.get_by_role("button", name=satz("vorschlaege_mehr", n=13))
        unten = await karten.nth(2).bounding_box()
        assert (await knopf.bounding_box())["y"] - (unten["y"] + unten["height"]) >= 8, "Knopf klebt an der Karte"
        await knopf.click()
        assert await nummern() == [x["id"] for x in v[:13]]
        # Entschieden: der nächste rückt nach, der Stand „13 gezeigt“ bleibt.
        await karte(s, v[0]).get_by_role("button", name=satz("nein")).click()
        await karte(s, v[0]).wait_for(state="detached")
        await karte(s, v[13]).wait_for()
        assert await nummern() == [x["id"] for x in v[1:14]]
        await s.get_by_role("button", name=satz("vorschlaege_mehr", n=2)).click()
        assert len(await nummern()) == 15
        assert await s.locator(".vorschlaege-mehr").count() == 0


def messung_ablegen(speicher, regeln=(2, 1), claude=(1, 2)):
    with speicher._schreiben() as db:
        db.execute("INSERT INTO vorschlag_messungen (zeit, tage, korrekturen, regeln_entfallen, regeln_falsch, claude_entfallen,"
                   " claude_falsch, claude_besser, claude_muster) VALUES ('2027-01-01T06:00:00+00:00', 30, 3, ?, ?, ?, ?, 0, '[]')",
                   (*regeln, *claude))


def prozent(m, spalte) -> str:
    wert = 1 - (m["korrigiert"] - m["vorschlaege"][spalte]["entfallen"] + m["vorschlaege"][spalte]["falsch"]) / m["unterhaltungen"]
    return f"{int(max(0, min(1, wert)) * 100 + 0.5)} %"


@pytest.mark.parametrize("browser", BROWSER)
@pytest.mark.parametrize("falsch", (0, 1, 2))
async def test_messkachel_zeigt_beide_spalten_und_nennt_zurueckgehaltene(dienst, monat, browser, falsch):
    speicher, _ = monat
    messung_ablegen(speicher, claude=(1, falsch))
    m = speicher.lernen_messung()
    async with seite(dienst, browser, angemeldet=True, pfad=PFAD) as s:
        kachel = s.locator("[data-messung]")
        await kachel.wait_for()
        text = await kachel.inner_text()
        assert await kachel.locator(".gross").all_inner_texts() == [prozent(m, "regeln"), prozent(m, "claude")]
        assert satz("mit_regeln") in text and satz("mit_claude") in text
        assert "wären 2 Korrekturen entfallen und 1 Unterhaltung fälschlich weggeräumt worden" in text
        assert "erscheint hier" not in text
        if not falsch:
            assert "siehst du nicht" not in text
        else:
            assert satz("zurueckgehalten_eine" if falsch == 1 else "zurueckgehalten_viele", n=falsch) in text
        assert await s.evaluate("document.documentElement.scrollWidth <= innerWidth")


@pytest.mark.parametrize("browser", BROWSER)
async def test_messkachel_ohne_messung_hat_eine_zahl_ohne_ankuendigung(dienst, monat, browser):
    async with seite(dienst, browser, angemeldet=True, pfad=PFAD) as s:
        kachel = s.locator("[data-messung]")
        await kachel.wait_for()
        assert await kachel.locator(".gross").count() == 1
        assert "erscheint hier" not in await kachel.inner_text()
