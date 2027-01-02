"""Firmen unter People im echten Browser (#654, Teil 3 von #639): Umschalter, Liste von A bis Z, Seite einer Firma, Firmen an der Person.
Alle Daten sind erfunden."""
import os
from datetime import date, timedelta

import pytest
from playwright.async_api import expect

import beispiel
from test_oberflaeche import BROWSER, HANDY, RECHNER, dienst, seite, t  # noqa: F401 – dienst ist eine Fixture


@pytest.fixture
def monat(speicher):
    tag = date.today() - timedelta(days=27)
    nummern = beispiel.anlegen(speicher, (tag - timedelta(days=tag.weekday())).isoformat())
    return speicher, nummern


@pytest.fixture
def firmen(monat):
    speicher, nummern = monat
    p = nummern["personen"]
    leer = speicher.firma_anlegen({"name": "Zimmerei Nord", "bezug": "kunde", "adressen": ["zimmerei-nord.example"]})["firma"]["id"]
    albrecht = speicher.firma_anlegen({"name": "Albrecht Holzbau", "bezug": "dienstleister", "adressen": ["albrecht-holzbau.example"],
                                       "personen": [{"person": p["Jonas Albrecht"], "rolle": "Geschäftsführer"}]})["firma"]["id"]
    return speicher, p, albrecht, leer


async def handgriff(s, zeile, punkt):
    """„⋯“ an einer Zeile der Firmenseite öffnen und den Punkt wählen (#746)."""
    ziel = s.locator(f"[data-zeile='{zeile}']")
    await ziel.locator("summary").click()
    await ziel.get_by_role("button", name=punkt, exact=True).click()


async def namen(s, auswahl="ul.personenliste > li > a > b"):
    return await s.locator(auswahl).all_inner_texts()


@pytest.mark.parametrize("browser", BROWSER)
async def test_umschalter_und_firmenliste_von_a_bis_z(dienst, firmen, browser):
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad="/#/personen") as s:
        schalter = s.locator(".personen-schalter button")
        await schalter.first.wait_for()
        assert await schalter.all_inner_texts() == [t("web.personen.ansicht_personen"), t("web.personen.ansicht_firmen")]
        assert await schalter.nth(0).get_attribute("aria-pressed") == "true"
        await schalter.nth(1).click()
        await s.wait_for_url("**/#/personen/firmen")
        await expect(s.locator("ul.personenliste > li")).to_have_count(2)
        assert await namen(s) == ["Albrecht Holzbau", "Zimmerei Nord"]
        assert await s.locator(".personen-schalter button").nth(1).get_attribute("aria-pressed") == "true"
        unter = await s.locator("ul.personenliste > li small").all_inner_texts()
        assert unter[0].startswith(f"{t('web.firmen.bezug.dienstleister')} · Jonas Albrecht · ")
        assert unter[1] == t("web.firmen.bezug.kunde")
        assert await s.evaluate("() => document.documentElement.scrollWidth <= document.documentElement.clientWidth")
        await s.get_by_placeholder(t("web.firmen.suchen")).fill("nord")
        await expect(s.locator("ul.personenliste > li")).to_have_count(1)
        assert await namen(s) == ["Zimmerei Nord"]


@pytest.mark.parametrize("browser", BROWSER)
async def test_firma_von_hand_anlegen(dienst, firmen, browser):
    speicher = firmen[0]
    async with seite(dienst, browser, RECHNER, angemeldet=True, pfad="/#/personen/firmen") as s:
        await s.get_by_role("button", name=t("web.firmen.neu")).click()
        await s.get_by_label(t("web.firmen.name")).fill("Berger Elektro")
        await s.get_by_role("button", name=t("web.firmen.anlegen"), exact=True).click()
        await expect(s.locator("ul.personenliste b", has_text="Berger Elektro")).to_have_count(1)
        assert [f["name"] for f in speicher.firmen()] == ["Albrecht Holzbau", "Berger Elektro", "Zimmerei Nord"]
        assert await namen(s) == ["Albrecht Holzbau", "Berger Elektro", "Zimmerei Nord"]


@pytest.mark.parametrize("browser", BROWSER)
async def test_seite_einer_firma_und_firmen_an_der_person(dienst, firmen, browser):
    speicher, p, albrecht, _ = firmen
    ida = p["Ida Sommer"]
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad=f"/#/personen/firmen/{albrecht}") as s:
        await s.locator("h1").filter(has_text="Albrecht Holzbau").wait_for()
        ueberschriften = await s.locator("h2").all_inner_texts()
        assert ueberschriften[0] == t("web.firma.ansprechpartner") and ueberschriften[-3:] == [t("web.firma.dein_bezug"), t("web.firma.name"), t("web.firma.adressen")]
        assert await s.get_by_text("albrecht-holzbau.example").count() >= 1
        zeile = s.locator(".firma-person", has_text="Jonas Albrecht")
        assert await zeile.locator("small").inner_text() == "Geschäftsführer"
        assert await s.evaluate("() => document.documentElement.scrollWidth <= document.documentElement.clientWidth")
        # Bezug umstellen, mit Rückgängig
        await s.get_by_role("button", name=t("web.firmen.bezug.kunde")).click()
        await s.get_by_role("button", name=t("web.firmen.bezug.kunde")).and_(s.locator("[aria-pressed=true]")).wait_for()
        assert speicher.firma(albrecht)["bezug"] == "kunde"
        await s.get_by_role("button", name=t("web.firma.rueckgaengig")).click()
        await s.get_by_role("button", name=t("web.firmen.bezug.dienstleister")).and_(s.locator("[aria-pressed=true]")).wait_for()
        assert speicher.firma(albrecht)["bezug"] == "dienstleister"
        # Person hinzufügen
        await s.get_by_role("button", name=t("web.firma.person_hinzufuegen")).click()
        await s.get_by_label(t("web.firma.person_waehlen")).select_option(label="Ida Sommer")
        await s.get_by_label(t("web.firma.rolle"), exact=True).fill("Buchhaltung")
        await s.get_by_role("button", name=t("web.firma.hinzufuegen"), exact=True).click()
        await s.locator(".firma-person", has_text="Ida Sommer").locator("small", has_text="Buchhaltung").wait_for()
        assert {(x["id"], x["rolle"]) for x in speicher.firma(albrecht)["personen"]} >= {(ida, "Buchhaltung")}
        # Adressen
        await handgriff(s, "adressen", t("web.firma.adressen_aendern"))
        feld = s.get_by_label(t("web.firma.adressen"))
        await feld.fill("albrecht-holzbau.example, werkstatt-albrecht.example")
        await s.get_by_role("button", name=t("web.firma.speichern")).click()
        await expect(s.locator("main")).to_contain_text("werkstatt-albrecht.example")
        assert speicher.firma(albrecht)["adressen"] == ["albrecht-holzbau.example", "werkstatt-albrecht.example"]
    # an der Person: ihre Firmen ganz oben, ein Tipp öffnet die Firma
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad=f"/#/personen/{ida}") as s:
        abschnitt = s.locator("[data-abschnitt='firmen']")
        await abschnitt.wait_for()
        assert await s.evaluate("() => document.querySelector('.person-inhalt').firstElementChild.dataset.abschnitt") == "firmen"
        assert "Albrecht Holzbau" in await abschnitt.inner_text() and "Buchhaltung" in await abschnitt.inner_text()
        await abschnitt.get_by_role("link", name="Albrecht Holzbau").click()
        await s.wait_for_url(f"**/#/personen/firmen/{albrecht}")


@pytest.mark.parametrize("browser", BROWSER)
async def test_firma_umbenennen_mit_rueckgaengig(dienst, firmen, browser):
    speicher, _, albrecht, _ = firmen
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad=f"/#/personen/firmen/{albrecht}") as s:
        await handgriff(s, "name", t("web.firma.name_speichern"))
        feld = s.get_by_label(t("web.firma.name"), exact=True)
        assert await feld.input_value() == "Albrecht Holzbau"
        await feld.fill("Albrecht Holzbau GmbH")
        await s.get_by_role("button", name=t("web.firma.speichern")).click()
        await s.locator("h1").filter(has_text="Albrecht Holzbau GmbH").wait_for()
        assert speicher.firma(albrecht)["name"] == "Albrecht Holzbau GmbH"
        await s.get_by_role("button", name=t("web.firma.rueckgaengig")).click()
        await s.locator("h1").filter(has_text="Albrecht Holzbau").and_(s.locator(":not(:has-text('GmbH'))")).wait_for()
        assert speicher.firma(albrecht)["name"] == "Albrecht Holzbau"
        await expect(s.locator("[data-zeile=name] .angabe-inhalt")).to_have_text("Albrecht Holzbau")
        # leerer Name wird abgelehnt, die Firma behält ihren Namen
        await handgriff(s, "name", t("web.firma.name_speichern"))
        await s.get_by_label(t("web.firma.name"), exact=True).fill("  ")
        await s.get_by_role("button", name=t("web.firma.speichern")).click()
        await s.locator("[data-zeile=name] form [role=alert]").wait_for()
        assert speicher.firma(albrecht)["name"] == "Albrecht Holzbau"


@pytest.mark.parametrize("browser", BROWSER)
async def test_firmenseite_chats_wie_in_der_inbox_benannt(dienst, firmen, browser):
    speicher, p, albrecht, _ = firmen
    speicher.firma_person_zuordnen(albrecht, p["Ida Sommer"], "Buchhaltung")
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad=f"/#/personen/firmen/{albrecht}") as s:
        await s.get_by_role("heading", name=t("web.firma.unterhaltungen")).wait_for()
        texte = await s.locator("a.person-link[href^='#/unterhaltung/']").all_inner_texts()
        assert texte, "keine Unterhaltungen gezeigt"
        assert not any(x == t("web.eingang.ohne_titel") for x in texte)
        chat = [x for x in texte if t("web.kanal.whatsapp") in x or t("web.kanal.signal") in x or t("web.kanal.imessage") in x]
        assert chat and all(" · " in x and " – " in x for x in chat), texte
        if bild := os.environ.get("FIRMA_BILD"):  # Nachweisbild fürs Issue
            await s.screenshot(path=bild, full_page=True)


@pytest.mark.parametrize("browser", BROWSER)
async def test_was_gerade_laeuft_mit_belegen_und_wer_fehlt(dienst, firmen, browser):
    """#656: Karte „✦ Was gerade läuft“ direkt unter dem Kopf, je Punkt der Verweis auf die Nachricht, darunter leise, wer fehlt."""
    speicher, p, albrecht, leer = firmen
    speicher.firma_person_zuordnen(albrecht, p["Dr. Helene Voss"], "Steuerberaterin")
    u = speicher.unterhaltungen(anzahl=50, person=p["Jonas Albrecht"], fuer_claude=True)["unterhaltungen"][0]
    speicher.firma_lauf_setzen(albrecht, [{"text": "Dachstuhl: Angebot liegt vor, Antwort bis Mittwoch.", "belege": [u["letzte"]["id"]]}])
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad=f"/#/personen/firmen/{albrecht}") as s:
        karte = s.locator(".firma-lauf")
        await karte.wait_for()
        assert await s.locator("h2").first.inner_text() == t("web.firma.lauf.titel")
        assert await s.evaluate("() => document.querySelector('.person-inhalt').firstElementChild.classList.contains('firma-lauf')")
        assert "Dachstuhl: Angebot liegt vor, Antwort bis Mittwoch." in await karte.inner_text()
        assert t("web.firma.lauf.ohne_eine").format(namen="Dr. Helene Voss") in await karte.inner_text()
        assert await s.evaluate("() => document.documentElement.scrollWidth <= document.documentElement.clientWidth")
        await karte.locator("a.verweis").first.click()
        await s.wait_for_url(f"**/#/unterhaltung/{u['id']}")
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad=f"/#/personen/firmen/{leer}") as s:
        await s.locator("h1").filter(has_text="Zimmerei Nord").wait_for()
        await s.locator("h2").first.wait_for()
        assert await s.locator(".firma-lauf").count() == 0


@pytest.mark.parametrize("breite", [HANDY, RECHNER])
@pytest.mark.parametrize("browser", BROWSER)
async def test_ansprechpartner_als_text_und_aendern_hinter_mehr(dienst, firmen, browser, breite):
    """#746: Die Rolle ist Text; ändern, ergänzen und entfernen liegen hinter „⋯“ der Zeile."""
    speicher, p, albrecht, _ = firmen
    jonas, ida = p["Jonas Albrecht"], p["Ida Sommer"]
    speicher.firma_person_zuordnen(albrecht, ida, "")
    rollen = lambda: {x["id"]: x["rolle"] for x in speicher.firma(albrecht)["personen"]}
    async with seite(dienst, browser, breite, angemeldet=True, pfad=f"/#/personen/firmen/{albrecht}") as s:
        zeile = s.locator(f"[data-zeile='person-{jonas}']")
        ohne = s.locator(f"[data-zeile='person-{ida}']")
        await zeile.wait_for()
        assert await s.locator(".person-inhalt input:visible:not(.firma-neu input, .claude-hinweis input)").count() == 0
        assert await zeile.locator("small").inner_text() == "Geschäftsführer" and await ohne.locator("small").count() == 0
        assert not await s.get_by_role("button", name=t("web.firma.entfernen")).count()
        link = zeile.locator("a")
        assert (await link.bounding_box())["height"] >= 44
        assert "underline" not in await link.evaluate("a => getComputedStyle(a.querySelector('b')).textDecorationLine + getComputedStyle(a).textDecorationLine")
        feld = s.get_by_label(t("web.firma.rolle_von").format(name="Jonas Albrecht"))
        mehr = zeile.locator("summary")
        # Abbrechen und Esc lassen alles, wie es war; der Fokus kehrt zum „⋯“ zurück
        for abbruch in ("knopf", "esc"):
            await handgriff(s, f"person-{jonas}", t("web.firma.rolle_aendern"))
            assert await feld.input_value() == "Geschäftsführer" and await s.locator(".firma-angabe").count() == 1
            await feld.fill("Verworfen")
            await (zeile.get_by_role("button", name=t("web.firmen.abbrechen")).click() if abbruch == "knopf" else feld.press("Escape"))
            await expect(feld).to_have_count(0)
            await expect(mehr).to_be_focused()
        assert rollen()[jonas] == "Geschäftsführer"
        # Ändern mit Enter
        await handgriff(s, f"person-{jonas}", t("web.firma.rolle_aendern"))
        await feld.fill("Inhaber und Meister für Dachstühle, Holzrahmenbau und alles, was sonst noch anfällt")
        await feld.press("Enter")
        await expect(zeile.locator("small")).to_contain_text("Inhaber und Meister")
        await expect(mehr).to_be_focused()
        assert rollen()[jonas].startswith("Inhaber")
        assert await s.evaluate("() => document.documentElement.scrollWidth <= document.documentElement.clientWidth")
        # Ergänzen
        await handgriff(s, f"person-{ida}", t("web.firma.rolle_ergaenzen"))
        await s.get_by_label(t("web.firma.rolle_von").format(name="Ida Sommer")).fill("Buchhaltung")
        await ohne.get_by_role("button", name=t("web.firma.speichern")).click()
        await expect(ohne.locator("small")).to_have_text("Buchhaltung")
        assert rollen()[ida] == "Buchhaltung"
        # das Menü der letzten Zeile ist ganz zu sehen
        letzte = s.locator(".firma-person").last
        await letzte.locator("summary").click()
        entfernen = letzte.get_by_role("button", name=t("web.firma.entfernen"))
        await expect(entfernen).to_be_in_viewport(ratio=1)
        await entfernen.click(trial=True)
        await s.keyboard.press("Escape")
        # Entfernen und Rückgängig
        await handgriff(s, f"person-{jonas}", t("web.firma.entfernen"))
        await expect(zeile).to_have_count(0)
        assert jonas not in rollen()
        await s.get_by_role("button", name=t("web.firma.rueckgaengig")).click()
        await zeile.wait_for()
        assert rollen()[jonas].startswith("Inhaber")
        if bild := os.environ.get("ROLLEN_BILD"):
            await s.screenshot(path=f"{bild}-{breite['width']}.png", full_page=True)
        await zeile.locator("a").click()
        await s.wait_for_url(f"**/#/personen/{jonas}")


@pytest.mark.parametrize("browser", BROWSER)
async def test_rueckgaengig_nach_vergessen_sagt_dass_es_nicht_mehr_geht(dienst, firmen, browser):
    """#773: Entfernt, auf einem anderen Gerät vergessen, die Nummer trägt jetzt jemand anderes: „Rückgängig“ trägt niemanden ein."""
    speicher, _, albrecht, _ = firmen
    speicher._nummern = False  # wie vor Stufe 77 (#784): SQLite vergibt freie Nummern neu
    zoe = speicher.person_anlegen({"name": "Zoe Beispiel"})["id"]
    speicher.firma_person_zuordnen(albrecht, zoe, "Chefin")
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad=f"/#/personen/firmen/{albrecht}") as s:
        await handgriff(s, f"person-{zoe}", t("web.firma.entfernen"))
        hinweis = s.locator(".firma-hinweis")
        await hinweis.get_by_text(t("web.firma.hinweis_entfernt").format(name="Zoe Beispiel")).wait_for()
        speicher.person_vergessen(zoe)
        assert speicher.person_anlegen({"name": "Max Muster"})["id"] == zoe
        await hinweis.get_by_role("button", name=t("web.firma.rueckgaengig")).click()
        await expect(hinweis.get_by_role("button")).to_have_count(0)
        if bild := os.environ.get("FIRMA_773_BILD"):  # Nachweisbild fürs Issue
            await s.screenshot(path=bild)
        await expect(hinweis).to_have_text(t("fehler.firma_zurueck_unmoeglich"))
        assert [x["name"] for x in speicher.firma(albrecht)["personen"]] == ["Jonas Albrecht"]
        await s.reload()
        await s.locator(".firma-person").first.wait_for()
        assert await s.locator(".firma-person", has_text="Max Muster").count() == 0
