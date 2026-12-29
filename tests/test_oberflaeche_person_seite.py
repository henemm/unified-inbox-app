"""Die Seite der Person mit Unterhaltungen, Terminen, Merkmalen, Zusammenfassung und verlinkten Namen im echten Browser
(docs/specs/fast/web-app-person-seite.md, AC-3 bis AC-8). Alle Daten sind erfunden."""
from datetime import date, timedelta

import pytest

import beispiel
from inbox import texte
from test_oberflaeche import BROWSER, HANDY, RECHNER, axe_modul, dienst, seite, t  # noqa: F401 – dienst ist eine Fixture

ABSCHNITTE = ["woher", "zusammenfassung", "unterhaltungen", "termine", "merkmale"]


def abschnitt(s, name):
    return s.locator(f'[data-abschnitt="{name}"]')


@pytest.fixture
def monat(speicher):
    tag = date.today() - timedelta(days=27)
    nummern = beispiel.anlegen(speicher, (tag - timedelta(days=tag.weekday())).isoformat())
    return speicher, nummern


@pytest.fixture
def ida(monat):
    """Ida Sommer mit einer Zusammenfassung von Claude, die Claude sehen darf, und mindestens einem Termin."""
    speicher, nummern = monat
    nr = nummern["personen"]["Ida Sommer"]
    belege = [n["id"] for u in speicher.unterhaltungen(anzahl=200, fuer_claude=True)["unterhaltungen"]
              for n in speicher.nachrichten(u["id"], anzahl=200, fuer_claude=True)["nachrichten"]][:2]
    speicher.einordnung_setzen("zusammenfassung", {"person": nr}, "", "Plant das Hoffest mit.", belege)
    assert speicher.termine(person=nr)
    return speicher, nr


@pytest.mark.parametrize("browser", BROWSER)
async def test_abschnitte_in_der_reihenfolge_des_entwurfs(dienst, ida, browser):  # AC-3
    speicher, nr = ida
    insgesamt = speicher.person(nr)["kontakt"]["unterhaltungen"]
    async with seite(dienst, browser, RECHNER, angemeldet=True, pfad=f"/#/personen/{nr}") as s:
        await abschnitt(s, "unterhaltungen").wait_for()
        namen = await s.evaluate("() => [...document.querySelectorAll('[data-abschnitt]')].map((e) => e.dataset.abschnitt)")
        assert [n for n in ABSCHNITTE if n in namen] == [n for n in namen if n in ABSCHNITTE]
        assert namen.index("woher") < namen.index("zusammenfassung") < namen.index("unterhaltungen") < namen.index("termine") < namen.index("wer")
        kopf = await abschnitt(s, "unterhaltungen").locator("h2").inner_text()
        assert kopf == texte.text("de", "web.person.unterhaltungen", n=insgesamt)
        zeilen = abschnitt(s, "unterhaltungen").locator("ul > li")
        assert await zeilen.count() == min(3, insgesamt)
        if insgesamt > 3:
            await abschnitt(s, "unterhaltungen").get_by_role("button", name=t("web.person.alle_anzeigen")).click()
            await s.wait_for_function(f"() => document.querySelectorAll('[data-abschnitt=unterhaltungen] ul > li').length === {insgesamt}")
        assert await abschnitt(s, "woher").locator("h2").inner_text() == t("web.person.woher")
        assert t("web.person.woher_leer") in await abschnitt(s, "woher").inner_text()
        zus = abschnitt(s, "zusammenfassung")
        assert "Plant das Hoffest mit." in await zus.inner_text() and "✦ Claude · " in await zus.inner_text()


@pytest.mark.parametrize("akte", [True, False])
@pytest.mark.parametrize("zusammenfassung", [True, False])
@pytest.mark.parametrize("browser", ("chromium",))
async def test_claudes_zusammenfassung_steht_ganz_oben(dienst, monat, browser, akte, zusammenfassung):  # #352, Variante A
    speicher, nummern = monat
    nr = nummern["personen"]["Ida Sommer"]
    beleg = speicher.person(nr)["woher"]["erster"]["nachricht"]
    if zusammenfassung:
        speicher.einordnung_setzen("zusammenfassung", {"person": nr}, "", "Plant das Hoffest mit.", [beleg])
    if akte:
        speicher.akte_schreiben("person", nr, f"## Wer ist das\nNachbarin [{beleg}].", [beleg])
    oben = ["hinweis", "woher", *(["zusammenfassung"] if zusammenfassung else []), *(["akte"] if akte else []), "unterhaltungen", "termine", "wer"]
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad=f"/#/personen/{nr}") as s:
        await abschnitt(s, "unterhaltungen").wait_for()
        namen = await s.evaluate("() => [...document.querySelectorAll('.person-inhalt > [data-abschnitt]')].map((e) => e.dataset.abschnitt)")
        assert namen[:len(oben)] == oben


@pytest.mark.parametrize("browser", BROWSER)
async def test_termine_kommende_und_vergangene(dienst, ida, browser):  # AC-3
    speicher, nr = ida
    heute = date.today().isoformat()
    gestern = (date.today() - timedelta(days=1)).isoformat()
    kommende = [x["titel"] for x in speicher.termine(person=nr, von=heute, anzahl=5)]
    vergangene = [x["titel"] for x in speicher.termine(person=nr, bis=gestern, anzahl=5, absteigend=True)]
    assert kommende or vergangene
    async with seite(dienst, browser, RECHNER, angemeldet=True, pfad=f"/#/personen/{nr}") as s:
        await abschnitt(s, "termine").wait_for()
        await s.wait_for_function("() => document.querySelectorAll('[data-abschnitt=termine] li').length > 0")
        text = await abschnitt(s, "termine").inner_text()
        assert t("web.person.termine") in text
        for titel in kommende + vergangene:
            assert titel in text
        zeile = abschnitt(s, "termine").locator("a").first
        assert (await zeile.get_attribute("href")).startswith("#/termine/")


@pytest.mark.parametrize("browser", BROWSER)
async def test_von_der_unterhaltung_zur_person_und_zurueck(dienst, ida, browser):  # AC-4, AC-5
    speicher, nr = ida
    u = speicher.unterhaltungen(person=nr, anzahl=1)["unterhaltungen"][0]
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad=f"/#/unterhaltung/{u['id']}") as s:
        await s.locator(".detail .nachricht").first.wait_for()
        link = s.locator(f'a[href="#/personen/{nr}"]').first
        await link.click()
        await abschnitt(s, "unterhaltungen").wait_for()
        zurueck = s.locator("a.zurueck").first
        assert await zurueck.get_attribute("href") == f"#/unterhaltung/{u['id']}"
        assert t("web.person.zurueck_unterhaltung") in await zurueck.inner_text()
        await zurueck.click()
        await s.wait_for_url(f"**#/unterhaltung/{u['id']}")


@pytest.mark.parametrize("browser", BROWSER)
async def test_vom_termin_zur_person_und_zurueck(dienst, ida, browser):  # AC-4, AC-5
    speicher, nr = ida
    termin = speicher.termine(person=nr)[0]
    async with seite(dienst, browser, RECHNER, angemeldet=True, pfad=f"/#/termine/{termin['id']}") as s:
        await s.locator(".bisher .karte").first.wait_for()
        await s.locator(f'.bisher a[href="#/personen/{nr}"]').first.click()
        await abschnitt(s, "unterhaltungen").wait_for()
        zurueck = s.locator("a.zurueck").first
        assert await zurueck.get_attribute("href") == f"#/termine/{termin['id']}"
        assert t("web.person.zurueck_termin") in await zurueck.inner_text()
        await zurueck.click()
        await s.wait_for_url(f"**#/termine/{termin['id']}")


@pytest.mark.parametrize("browser", BROWSER)
@pytest.mark.parametrize("start,beschriftung", [("eingang", "web.nav.eingang"), ("personen", "web.nav.personen")])
async def test_rueckweg_nach_herkunft(dienst, ida, browser, start, beschriftung):  # AC-5
    _, nr = ida
    async with seite(dienst, browser, RECHNER, angemeldet=True, pfad=f"/#/{start}") as s:
        await s.wait_for_selector("main")
        await s.evaluate(f"() => {{ location.hash = '#/personen/{nr}'; }}")
        await abschnitt(s, "unterhaltungen").wait_for()
        zurueck = s.locator("a.zurueck").first
        assert await zurueck.get_attribute("href") == f"#/{start}"
        assert t(beschriftung) in await zurueck.inner_text()


@pytest.mark.parametrize("browser", BROWSER)
async def test_nach_neuladen_fuehrt_zurueck_zu_people(dienst, ida, browser):  # AC-5
    _, nr = ida
    async with seite(dienst, browser, RECHNER, angemeldet=True, pfad=f"/#/personen/{nr}") as s:
        await abschnitt(s, "unterhaltungen").wait_for()
        assert await s.locator("a.zurueck").first.get_attribute("href") == "#/personen"


@pytest.mark.parametrize("browser", BROWSER)
async def test_vorschlag_zeigt_grund_und_namen_als_link(dienst, monat, browser):  # AC-4, AC-6
    speicher, nummern = monat
    erste, zweite = nummern["personen"]["Ida Sommer"], nummern["personen"]["Wolfgang Sommer"]
    for e in nummern["ergebnisse"]:
        try:
            speicher.zusammenfuehren_vorschlagen(erste, zweite, {"belege": [e["nachricht"]]})
            break
        except Exception:  # noqa: BLE001
            continue
    for v in speicher.vorschlaege(fuer_claude=True):  # #388: die Seite zeigt nur, was Claude beurteilt hat und im Zweifel ist
        speicher.vorschlag_beurteilen(v["id"], "zweifel", "Es fehlt ein Beleg.", [])
    vorschlaege = speicher.vorschlaege()
    assert vorschlaege
    async with seite(dienst, browser, RECHNER, angemeldet=True, pfad="/#/personen/zuordnungen") as s:
        await s.wait_for_selector(".vorschlaege .karte")
        karte = s.locator(".vorschlaege .karte").first
        assert (await karte.inner_text()).count(t("web.personen.warum").split("{")[0].strip()) >= 1
        assert await karte.locator('a[href^="#/personen/"]').count() >= 1


@pytest.mark.parametrize("browser", BROWSER)
@pytest.mark.parametrize("farben", ["light", "dark"])
async def test_person_seite_barrierefrei_und_masse(dienst, ida, browser, farben):  # AC-8
    _, nr = ida
    for groesse in (HANDY, RECHNER):
        async with seite(dienst, browser, groesse, angemeldet=True, farben=farben, pfad=f"/#/personen/{nr}") as s:
            await abschnitt(s, "unterhaltungen").wait_for()
            assert not await s.evaluate("() => document.documentElement.scrollWidth > document.documentElement.clientWidth")
            ergebnis = await axe_modul.Axe().run(s)
            assert not [(v["id"], v["help"]) for v in ergebnis.response["violations"]], (browser, farben)


# ---- #69: „Woher du sie kennst“ (docs/specs/fast/woher-du-sie-kennst.md, Entwurf A) ----------------------------------

def _fakt_ende(speicher, nr):
    """Der Satzteil nach dem Kanal, wie ihn die Seite für den ersten Kontakt zeigt."""
    erster = speicher.person(nr)["woher"]["erster"]
    vorlage = t("web.person.woher_erster_ich" if erster["wer"] == "ich" else "web.person.woher_erster_person")
    return erster, vorlage.split("{kanal}")[1].replace("{name}", speicher.person(nr)["name"])


async def _knoepfe(bereich):
    return [x.strip() for x in await bereich.locator("button").all_inner_texts()]


@pytest.mark.parametrize("browser", BROWSER)
async def test_ac9_woher_in_drei_zustaenden_und_beim_aendern(dienst, ida, browser):
    """AC-9: Zeile „Erster Kontakt …“, darunter leer mit „Selbst schreiben“, Karte „von Claude“ mit Beleg, „Stimmt nicht“
    und „Ändern“ oder „von dir“ mit „Ändern“; Ändern zeigt Textfeld, Hinweis, „Speichern“, „Abbrechen“."""
    speicher, nr = ida
    erster, ende = _fakt_ende(speicher, nr)
    pfad = f"/#/personen/{nr}"
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad=pfad) as s:
        w = abschnitt(s, "woher")
        await w.locator(".fakt").wait_for()
        fakt = await w.locator(".fakt").inner_text()
        assert fakt.startswith(t("web.person.woher_erster_ich").split("{datum}")[0]) and fakt.endswith(ende)
        assert (await w.locator(".fakt b").inner_text()).endswith(t("web.kanal." + erster["kanal"]))
        # leer
        assert t("web.person.woher_leer") in await w.inner_text()
        assert await _knoepfe(w) == [t("web.person.woher_selbst")]

    # von Claude
    speicher.woher_schreiben(nr, "Ihr kennt euch vom Hoffest.", [erster["nachricht"]])
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad=pfad) as s:
        w = abschnitt(s, "woher")
        await w.locator(".einordnung").wait_for()
        text = await w.inner_text()
        assert "Ihr kennt euch vom Hoffest." in text and "✦ Claude · " in text
        assert await w.locator(".einordnung a").count() == 0  # keine einzelnen Nachricht-Links mehr (#638)
        assert await w.locator("button.stand-belege").inner_text() == t("web.vorgaenge.belege_eins")
        # Ändern liegt hinter ⋯ und zeigt Textfeld, Hinweis, Speichern, Abbrechen; Speichern macht daraus den eigenen Text.
        await w.locator("details.mehr > summary").click()
        assert [await b.inner_text() for b in await w.locator("details.mehr button").all()] == [t("web.person.woher_aendern"), t("web.eintrag.stimmt_nicht_folge.woher")]
        await w.get_by_role("button", name=t("web.person.woher_aendern")).click()
        assert await w.locator("textarea").input_value() == "Ihr kennt euch vom Hoffest."
        assert t("web.person.woher_hinweis") in await w.inner_text()
        assert await _knoepfe(w) == [t("web.person.woher_speichern"), t("web.person.woher_abbrechen")]
        await w.locator("textarea").fill("Nachbarin vom Hof.")
        await w.get_by_role("button", name=t("web.person.woher_speichern")).click()
        # eigen
        await w.locator(".eigen").wait_for()
        assert "Nachbarin vom Hof." in await w.inner_text() and t("web.person.woher_von_dir") in await w.inner_text()
        assert await _knoepfe(w) == [t("web.person.woher_aendern")]
        assert speicher.person(nr)["woher"]["herkunft"] == "ich"
        # Abbrechen lässt alles, wie es war; leer speichern gibt das Feld frei.
        await w.get_by_role("button", name=t("web.person.woher_aendern")).click()
        await w.get_by_role("button", name=t("web.person.woher_abbrechen")).click()
        assert await _knoepfe(w) == [t("web.person.woher_aendern")]
        await w.get_by_role("button", name=t("web.person.woher_aendern")).click()
        await w.locator("textarea").fill("")
        await w.get_by_role("button", name=t("web.person.woher_speichern")).click()
        await w.get_by_role("button", name=t("web.person.woher_selbst")).wait_for()
        assert speicher.person(nr)["woher"]["text"] is None


@pytest.mark.parametrize("browser", BROWSER)
async def test_ac9_stimmt_nicht_nimmt_claudes_text_zurueck(dienst, ida, browser):
    """AC-9: „Stimmt nicht“ an der Karte von Claude verwirft den Text; danach steht wieder der Leer-Hinweis."""
    speicher, nr = ida
    erster = speicher.person(nr)["woher"]["erster"]
    speicher.woher_schreiben(nr, "Ihr kennt euch vom Hoffest.", [erster["nachricht"]])
    async with seite(dienst, browser, RECHNER, angemeldet=True, pfad=f"/#/personen/{nr}") as s:
        w = abschnitt(s, "woher")
        await w.locator("details.mehr > summary").click()
        await w.get_by_role("button", name=t("web.eintrag.stimmt_nicht_folge.woher")).click()
        await w.get_by_role("button", name=t("web.person.woher_selbst")).wait_for()
        assert speicher.person(nr)["woher"]["text"] is None
        assert speicher.db.execute("SELECT stand FROM einordnungen WHERE art = 'woher'").fetchone()[0] == "verworfen"
        # #638: der Hinweis bietet „Rückgängig“; danach gilt der Text von Claude wieder, unverändert.
        await s.locator(".handgriff-hinweis").get_by_role("button", name=t("web.handgriff.rueckgaengig")).click()
        await w.locator(".einordnung").wait_for()
        assert "Ihr kennt euch vom Hoffest." in await w.inner_text()
        assert speicher.db.execute("SELECT stand FROM einordnungen WHERE art = 'woher'").fetchone()[0] == "gilt"


# ---- #638: Belege und „Stimmt nicht“ aufgeräumt wie im Vorgang ------------------------------------------------------------

@pytest.mark.parametrize("browser", ["chromium"])
async def test_zusammenfassung_hat_fusszeile_blatt_und_rueckgaengig(dienst, ida, browser):  # #638
    speicher, nr = ida
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad=f"/#/personen/{nr}") as s:
        z = abschnitt(s, "zusammenfassung")
        await z.wait_for()
        fuss = z.locator(".stand-fuss")
        assert (await fuss.locator(".leise").inner_text()).startswith("✦ Claude · ")
        assert await z.get_by_role("link").count() == 0  # keine Reihe einzelner „Nachricht · …“-Links
        assert await fuss.locator("button.stand-belege").inner_text() == t("web.vorgaenge.belege_viele").replace("{n}", "2")
        # „N Belege“ öffnet das vorhandene Blatt mit den Belegen
        await fuss.locator("button.stand-belege").click()
        blatt = s.locator("dialog.belege-blatt")
        await blatt.wait_for()
        assert await blatt.locator("li.beleg-zeile").count() == 2
        await blatt.get_by_role("button", name=t("web.protokoll.schliessen")).click()
        await blatt.wait_for(state="detached")
        # hinter ⋯ steht der Menüpunkt mit der Folge
        await fuss.locator("details.mehr > summary").click()
        punkte = [await b.inner_text() for b in await fuss.locator("details.mehr button").all()]
        assert punkte == [t("web.eintrag.stimmt_nicht_folge.zusammenfassung")]
        await fuss.locator("details.mehr button").click()
        await z.wait_for(state="detached")
        assert speicher.db.execute("SELECT stand FROM einordnungen WHERE art = 'zusammenfassung'").fetchone()[0] == "verworfen"
        # Rückgängig stellt den vorigen Stand ganz her
        await s.locator(".handgriff-hinweis").get_by_role("button", name=t("web.handgriff.rueckgaengig")).click()
        await abschnitt(s, "zusammenfassung").wait_for()
        assert "Plant das Hoffest mit." in await abschnitt(s, "zusammenfassung").inner_text()
        assert speicher.db.execute("SELECT stand FROM einordnungen WHERE art = 'zusammenfassung'").fetchone()[0] == "gilt"


@pytest.mark.parametrize("browser", ["chromium"])
async def test_akte_der_person_fusszeile_stimmt_nicht_nennt_fassung_und_rueckgaengig(dienst, ida, browser):  # #638
    speicher, nr = ida
    beleg = speicher.einordnungen(person=nr)[0]["belege"][0]
    speicher.akte_schreiben("person", nr, f"## Wer ist das\nNachbarin [{beleg}].", [beleg])
    speicher.akte_schreiben("person", nr, f"## Wer ist das\nNachbarin und Imkerin [{beleg}].", [beleg])
    async with seite(dienst, browser, RECHNER, angemeldet=True, pfad=f"/#/personen/{nr}") as s:
        akte = abschnitt(s, "akte")
        await akte.wait_for()
        fuss = akte.locator(".stand-fuss")
        assert await akte.locator(".akte-text a").count() == 0  # weder im Text noch im Fuß einzelne Beleg-Links
        assert "[" not in await akte.locator(".akte-text").inner_text()
        assert (await fuss.locator("button.stand-belege").inner_text()) == t("web.vorgaenge.belege_eins")
        assert await akte.get_by_role("button", name=t("web.akte.stimmt_nicht")).count() == 0  # nicht frei im Text
        await fuss.locator("details.mehr > summary").click()
        punkte = [await b.inner_text() for b in await fuss.locator("details.mehr button").all()]
        assert punkte[:2] == [t("web.akte.aendern"), t("web.akte.stimmt_nicht_zurueck").replace("{n}", "1")]
        await fuss.locator("details.mehr button", has_text="zurück zu Fassung").click()
        await s.wait_for_function("() => document.querySelector('[data-abschnitt=akte]').innerText.includes('Nachbarin.') && !document.querySelector('[data-abschnitt=akte]').innerText.includes('Imkerin')")
        assert speicher.akte("person", nr)["fassung"] == 3
        # Rückgängig: der abgelehnte Text gilt wieder (als neue Fassung)
        await s.locator(".handgriff-hinweis").get_by_role("button", name=t("web.handgriff.rueckgaengig")).click()
        await s.wait_for_function("() => document.querySelector('[data-abschnitt=akte]').innerText.includes('Imkerin')")
        stand = speicher.akte("person", nr)
        assert stand["fassung"] == 4 and "Imkerin" in stand["text"] and stand["wer"] == "claude" and stand["belege"] == [beleg]
