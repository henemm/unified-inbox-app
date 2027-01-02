"""Claude-Verlauf auf der Firmenseite im echten Browser (Issue #680): derselbe Baustein wie an der Person (#678). Alle Daten sind erfunden."""
import os

import pytest

from test_oberflaeche import BROWSER, HANDY, dienst, seite, t  # noqa: F401
from test_personen import mail, person_von

TEXT = "Die heißen jetzt Beispiel Werke AG und sind Kunde."


def zeile(s):
    return s.locator('[data-abschnitt="hinweis"]')


def firma_anlegen(speicher):
    p = speicher.personen(fuer_claude=True)[0]["id"]
    return speicher.firma_anlegen({"name": "Beispiel GmbH", "personen": [{"person": p, "rolle": "Vertrieb"}]})["firma"]["id"]


@pytest.mark.parametrize("browser", BROWSER)
async def test_hinweis_an_der_firma_vorschlag_uebernehmen_und_rueckgaengig(dienst, monat, browser):
    """Oben auf der Firmenseite die Eingabe; Claudes Vorschlag steht als Karte da, erst „Übernehmen“ ändert die Firma."""
    speicher, _ = monat
    f = firma_anlegen(speicher)
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad=f"/#/personen/firmen/{f}") as s:
        feld = zeile(s).get_by_role("textbox")
        await feld.wait_for()
        assert await feld.get_attribute("placeholder") == t("web.claude_hinweis.platzhalter")
        assert await s.locator(".person-inhalt > *").first.get_attribute("data-abschnitt") == "hinweis"  # ohne „Was gerade läuft“ ganz oben
        await feld.fill(TEXT)
        await zeile(s).get_by_role("button", name=t("web.claude_hinweis.senden")).click()
        await zeile(s).locator(".cv-du").get_by_text(TEXT).wait_for()
        await zeile(s).locator(".cv-arbeitet").wait_for()
        h = speicher.firma_ansicht(f)["claude_verlauf"][0]["id"]
        speicher.firma_hinweis_vorschlagen(h, "name", name="Beispiel Werke AG")
        speicher.firma_hinweis_vorschlagen(h, "bezug", bezug="kunde")
        speicher.hinweis_antworten(h, "Ich schlage Namen und Bezug vor.")
        speicher.hinweis_lauf(h, True, "2027-01-10T10:00:00Z")
        karte = zeile(s).locator(".cv-karte")
        await karte.wait_for(timeout=20000)  # die offene Seite sieht selbst nach
        zeilen = [(await z.locator("small").inner_text(), await z.locator("p").inner_text()) for z in await karte.locator(".cv-vorschlag").all()]
        assert zeilen == [(t("web.claude_hinweis.stelle.name"), "Beispiel Werke AG"),
                          (t("web.claude_hinweis.stelle.bezug"), t("web.firmen.bezug.kunde"))]
        assert await s.locator("h1").inner_text() == "Beispiel GmbH"  # nichts ändert sich vor dem Übernehmen
        assert await s.evaluate("() => document.documentElement.scrollWidth <= innerWidth")
        if os.environ.get("BELEG_ORDNER") and browser == "chromium":
            await s.screenshot(path=os.path.join(os.environ["BELEG_ORDNER"], "firma-vorschlag.png"))
        await karte.get_by_role("button", name=t("web.claude_hinweis.uebernehmen")).click()
        await s.locator("h1", has_text="Beispiel Werke AG").wait_for()
        await zeile(s).get_by_text(t("web.claude_hinweis.uebernommen")).wait_for()
        assert speicher.firma(f)["bezug"] == "kunde"
        if os.environ.get("BELEG_ORDNER") and browser == "chromium":
            await s.screenshot(path=os.path.join(os.environ["BELEG_ORDNER"], "firma-uebernommen.png"))
        await zeile(s).get_by_role("button", name=t("web.claude_hinweis.rueckgaengig")).click()
        await s.locator("h1", has_text="Beispiel GmbH").wait_for()
        await zeile(s).get_by_role("button", name=t("web.claude_hinweis.uebernehmen")).wait_for()
        assert (speicher.firma(f)["name"], speicher.firma(f)["bezug"]) == ("Beispiel GmbH", "sonstiges")


@pytest.mark.parametrize("browser", ("chromium",))
async def test_rueckfrage_an_der_firma_bleibt_im_chat(dienst, monat, browser):
    speicher, _ = monat
    f = firma_anlegen(speicher)
    h = speicher.firma_hinweis_geben(f, TEXT)["id"]
    speicher.hinweis_antworten(h, "Ab wann gilt der neue Name?", True)
    speicher.hinweis_lauf(h, True, "2027-01-10T10:00:00Z")
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad=f"/#/personen/firmen/{f}") as s:
        await zeile(s).locator(".cv-claude").get_by_text("Ab wann gilt der neue Name?").wait_for()
        feld = zeile(s).get_by_role("textbox")
        assert await feld.get_attribute("placeholder") == t("web.claude_hinweis.antworten")
        await feld.fill("Seit Januar.")
        await feld.press("Enter")
        await zeile(s).locator(".cv-du").first.get_by_text("Seit Januar.").wait_for()
        assert [v["text"] for v in speicher.firma_ansicht(f)["claude_verlauf"]] == ["Seit Januar.", TEXT]


@pytest.mark.parametrize("browser", ("chromium",))
async def test_die_zeile_steht_gleich_unter_was_gerade_laeuft(dienst, monat, browser):
    speicher, _ = monat
    f = firma_anlegen(speicher)
    p = speicher.firma(f)["personen"][0]["id"]
    u = speicher.unterhaltungen(anzahl=50, person=p, fuer_claude=True)["unterhaltungen"][0]
    speicher.firma_lauf_setzen(f, [{"text": "Angebot liegt vor.", "belege": [u["letzte"]["id"]]}])
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad=f"/#/personen/firmen/{f}") as s:
        await zeile(s).wait_for()
        kinder = await s.locator(".person-inhalt > *").evaluate_all("(e) => e.slice(0, 2).map((x) => x.dataset.abschnitt || x.className)")
        assert kinder == ["karte firma-lauf", "hinweis"]


@pytest.mark.parametrize("browser", BROWSER)
async def test_zusammenlegen_vorschlag_uebernehmen_rueckgaengig_und_alter_link(dienst, monat, browser):
    """#741: Zwei Firmen sind dieselbe. Claudes Vorschlag steht in derselben Karte, „Übernehmen“ macht eine daraus, der alte Link führt hin."""
    speicher, _ = monat
    p1, p2 = [p["id"] for p in speicher.personen(fuer_claude=True)[:2]]
    a = speicher.firma_anlegen({"name": "Nordwind", "adressen": ["nordwind.example"], "personen": [{"person": p1, "rolle": "Leitung"}]})["firma"]["id"]
    b = speicher.firma_anlegen({"name": "Nordwind", "bezug": "kunde", "adressen": ["nordwind-technik.example"],
                                "personen": [{"person": p2, "rolle": "Technik"}]})["firma"]["id"]
    h = speicher.firma_hinweis_geben(a, f"Die gibt es doppelt: #/personen/firmen/{b}")["id"]
    speicher.firma_hinweis_vorschlagen(h, "zusammenlegen", firma=b)
    speicher.hinweis_antworten(h, "Das ist dieselbe Firma mit einer zweiten Adresse. Ich schlage vor, beide zusammenzulegen.")
    speicher.hinweis_lauf(h, True, "2027-01-10T10:00:00Z")

    async def bild(s, name):
        if os.environ.get("BELEG_ORDNER") and browser == "chromium":
            await s.screenshot(path=os.path.join(os.environ["BELEG_ORDNER"], name))
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad=f"/#/personen/firmen/{a}") as s:
        karte = zeile(s).locator(".cv-karte")
        await karte.wait_for()
        zeilen = [(await z.locator("small").inner_text(), await z.locator("p").inner_text()) for z in await karte.locator(".cv-vorschlag").all()]
        assert zeilen == [(t("web.claude_hinweis.stelle.zusammenlegen"), "Nordwind · nordwind-technik.example")]
        assert await s.evaluate("() => document.documentElement.scrollWidth <= innerWidth")
        await bild(s, "zusammenlegen-vorschlag.png")
        await karte.get_by_role("button", name=t("web.claude_hinweis.uebernehmen")).click()
        await zeile(s).get_by_text(t("web.claude_hinweis.uebernommen")).wait_for()
        await s.locator(".leise-satz", has_text="nordwind-technik.example · nordwind.example").wait_for()
        assert await s.locator(".firma-person").count() == 2
        await bild(s, "zusammenlegen-uebernommen.png")
        await s.evaluate(f"() => {{ location.hash = '#/personen/firmen/{b}'; }}")  # der alte Link
        await s.wait_for_function(f"() => location.hash === '#/personen/firmen/{a}'")
        await s.locator('a.zurueck[href="#/personen/firmen"]').wait_for()  # die Seite steht neu da, „Zurück“ führt nicht auf sie selbst
        await zeile(s).get_by_role("button", name=t("web.claude_hinweis.rueckgaengig")).click()
        await zeile(s).get_by_role("button", name=t("web.claude_hinweis.uebernehmen")).wait_for()
        assert await s.locator(".firma-person").count() == 1 and s.url.endswith(f"/{a}")
        assert (speicher.firma(a)["adressen"], speicher.firma(b)["id"], speicher.firma(b)["bezug"]) == (["nordwind.example"], b, "kunde")


@pytest.mark.parametrize("browser", BROWSER)
async def test_namen_der_ansprechpartner_uebernehmen_und_rueckgaengig(dienst, monat, browser):
    """#747: Der Betreiber bittet um saubere Namen; die Karte zeigt alt → neu, erst „Übernehmen“ ändert die Zeilen der Ansprechpartner."""
    speicher, _ = monat
    alt, neu = ("Mira Beispiel Team Nord", "Tom Muster Team Nord"), ("Mira Beispiel", "Tom Muster")
    p = [x["id"] for x in speicher.personen(fuer_claude=True)[:2]]
    for nummer, name in zip(p, alt):
        speicher.person_aendern(nummer, {"name": name})
    f = speicher.firma_anlegen({"name": "Nordwind", "personen": [{"person": p[0], "rolle": "Leitung"}, {"person": p[1], "rolle": "Technik"}]})["firma"]["id"]
    h = speicher.firma_hinweis_geben(f, "Hinter den Namen steht noch das Team, entferne das bitte.")["id"]
    for nummer, name in zip(p, neu):
        speicher.firma_hinweis_vorschlagen(h, "person_name", person=nummer, name=name)
    speicher.hinweis_antworten(h, "Ich schlage die Namen ohne den Zusatz vor.")
    speicher.hinweis_lauf(h, True, "2027-01-10T10:00:00Z")

    async def bild(s, name):
        if os.environ.get("BELEG_ORDNER") and browser == "chromium":
            await s.screenshot(path=os.path.join(os.environ["BELEG_ORDNER"], name))
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad=f"/#/personen/firmen/{f}") as s:
        karte = zeile(s).locator(".cv-karte")
        await karte.wait_for()
        zeilen = [(await z.locator("small").inner_text(), await z.locator("p").inner_text()) for z in await karte.locator(".cv-vorschlag").all()]
        assert zeilen == [(t("web.claude_hinweis.stelle.person_name"), f"{a} → {n}") for a, n in zip(alt, neu)]
        assert await s.evaluate("() => document.documentElement.scrollWidth <= innerWidth")
        zeilen_firma = s.locator(".firma-person")
        assert await zeilen_firma.filter(has_text="Team Nord").count() == 2  # nichts ändert sich vor dem Übernehmen
        await bild(s, "namen-vorschlag.png")
        await karte.get_by_role("button", name=t("web.claude_hinweis.uebernehmen")).click()
        await zeile(s).get_by_text(t("web.claude_hinweis.uebernommen")).wait_for()
        await zeilen_firma.filter(has_text="Team Nord").first.wait_for(state="detached")
        assert await zeilen_firma.filter(has_text="Mira Beispiel").count() == 1
        await bild(s, "namen-uebernommen.png")
        await zeile(s).get_by_role("button", name=t("web.claude_hinweis.rueckgaengig")).click()
        await zeilen_firma.filter(has_text="Tom Muster Team Nord").wait_for()
        assert [speicher.person(x)["name"] for x in p] == list(alt)


@pytest.mark.parametrize("browser", BROWSER)
async def test_nach_vergessen_sagen_uebernehmen_und_rueckgaengig_dass_es_die_person_nicht_mehr_gibt(dienst, monat, browser):
    """#777: Der Vorschlag steht offen da, auf einem anderen Gerät wird die Person vergessen, ihre Nummer trägt jetzt jemand anderes."""
    speicher, _ = monat
    speicher._nummern = False  # wie vor Stufe 77 (#784): SQLite vergibt freie Nummern neu
    f = firma_anlegen(speicher)
    konto = speicher.db.execute("SELECT id FROM konten WHERE kanal = 'mail'").fetchone()[0]
    bisher = [p["name"] for p in speicher.firma(f)["personen"]]

    async def bild(s, name):
        if os.environ.get("BELEG_ORDNER") and browser == "chromium":
            await s.screenshot(path=os.path.join(os.environ["BELEG_ORDNER"], name))
    for uebernehmen, knopf, code in ((False, "uebernehmen", "hinweis_person_weg"), (True, "rueckgaengig", "firma_zurueck_unmoeglich")):
        adresse = f"zoe-{knopf}@alt.example"
        mail(speicher, konto, adresse, "Hallo", name="Zoe Beispiel")
        zoe = person_von(speicher, adresse)["id"]
        if uebernehmen:
            speicher.firma_person_zuordnen(f, zoe, "Chefin")
        h = speicher.firma_hinweis_geben(f, "Zoe ist dort Chefin.")["id"]
        if uebernehmen:
            speicher.firma_hinweis_vorschlagen(h, "person_name", person=zoe, name="Max Muster")
        else:
            speicher.firma_hinweis_vorschlagen(h, "person", person=zoe, rolle="Chefin")
        speicher.hinweis_antworten(h, "Ich schlage es vor.")
        speicher.hinweis_lauf(h, True, "2027-01-10T10:00:00Z")
        if uebernehmen:
            speicher.hinweis_uebernehmen(h)
        async with seite(dienst, browser, HANDY, angemeldet=True, pfad=f"/#/personen/firmen/{f}") as s:
            karte = zeile(s).locator(".cv-karte")
            await karte.get_by_text("Zoe Beispiel").wait_for()
            speicher.person_vergessen(zoe)
            assert speicher.person_anlegen({"name": "Max Muster"})["id"] == zoe
            await karte.get_by_role("button", name=t("web.claude_hinweis." + knopf)).click()
            await s.get_by_text(t("fehler." + code)).first.wait_for()
            await bild(s, knopf + ".png")
            assert [p["name"] for p in speicher.firma(f)["personen"]] == bisher and speicher.person(zoe)["name"] == "Max Muster"
            await s.reload()
            await karte.wait_for()
            assert await karte.get_by_text("Zoe Beispiel").count() == 0
            await bild(s, knopf + "-danach.png")
        speicher.person_vergessen(zoe)
