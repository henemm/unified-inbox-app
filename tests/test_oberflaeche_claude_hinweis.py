"""Hinweis an Claude auf der Seite der Person im echten Browser (Issue #353, als Chat #678). Alle Daten sind erfunden."""
import pytest

from test_oberflaeche import BROWSER, HANDY, dienst, seite, t  # noqa: F401
from test_personen import mail, person_von

TEXT = "Ergänze: Wir kennen uns auch vom Nachbarschaftsfest 2025."


def zeile(s):
    return s.locator('[data-abschnitt="hinweis"]')


@pytest.mark.parametrize("browser", BROWSER)
async def test_senden_zeigt_den_chat_und_laesst_sich_zuruecknehmen(dienst, monat, browser):
    """#678, Entwurf A: oben die Eingabe wie „Frage an Claude“, darunter Claude („arbeitet“) und deine Blase, Neuestes oben."""
    speicher, _ = monat
    p = speicher.personen(fuer_claude=True)[0]["id"]
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad=f"/#/personen/{p}") as s:
        feld = zeile(s).get_by_role("textbox")
        await feld.wait_for()
        assert (await zeile(s).bounding_box())["height"] <= 48  # im Ruhezustand eine Zeile
        assert await feld.get_attribute("placeholder") == t("web.claude_hinweis.platzhalter")
        assert await s.locator(".person-inhalt > *").first.get_attribute("data-abschnitt") == "hinweis"
        await feld.fill(TEXT)
        await zeile(s).get_by_role("button", name=t("web.claude_hinweis.senden")).click()
        await zeile(s).locator(".cv-du").get_by_text(TEXT).wait_for()
        assert speicher.person(p)["hinweis"]["stand"] == "offen"
        klassen = await zeile(s).locator(".cv-blase").evaluate_all("(e) => e.map((x) => x.className)")
        assert klassen == ["cv-blase cv-claude", "cv-blase cv-du"]  # Claude oben, deine Blase darunter
        assert await zeile(s).locator(".cv-arbeitet").inner_text() == t("web.claude_hinweis.arbeitet")
        du, claude = [await zeile(s).locator(k).bounding_box() for k in (".cv-du", ".cv-claude")]
        assert du["x"] + du["width"] > claude["x"] + claude["width"]  # du rechts, Claude links
        assert await s.evaluate("() => document.documentElement.scrollWidth <= innerWidth")
        await zeile(s).get_by_role("button", name=t("web.claude_hinweis.zuruecknehmen")).click()
        await zeile(s).locator(".cv-blase").first.wait_for(state="detached")
        assert speicher.person(p)["hinweis"] is None


@pytest.mark.parametrize("browser", ("chromium",))
async def test_rueckfrage_bleibt_im_chat_und_du_antwortest_im_selben_feld(dienst, monat, browser):
    speicher, _ = monat
    p = speicher.personen(fuer_claude=True)[0]["id"]
    h = speicher.hinweis_geben(p, TEXT)["id"]
    speicher.hinweis_antworten(h, "Welches Fest meinst du?", True)
    speicher.hinweis_lauf(h, True, "2027-01-10T10:00:00Z")
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad=f"/#/personen/{p}") as s:
        await zeile(s).locator(".cv-claude").get_by_text("Welches Fest meinst du?").wait_for()
        assert await zeile(s).locator(".cv-du").get_by_text(TEXT).count() == 1
        feld = zeile(s).get_by_role("textbox")
        assert await feld.get_attribute("placeholder") == t("web.claude_hinweis.antworten")
        await feld.fill("Das Sommerfest im Hof.")
        await feld.press("Enter")
        await zeile(s).locator(".cv-du").first.get_by_text("Das Sommerfest im Hof.").wait_for()
        assert await zeile(s).locator(".cv-blase").count() == 4  # die Rückfrage bleibt darunter stehen
        assert [v["text"] for v in speicher.person(p)["claude_verlauf"]] == ["Das Sommerfest im Hof.", TEXT]


@pytest.mark.parametrize("browser", BROWSER)
async def test_am_ende_bleibt_nur_der_vorschlag_und_erst_uebernehmen_aendert(dienst, monat, browser):
    speicher, _ = monat
    p = speicher.personen(fuer_claude=True)[0]["id"]
    h = speicher.hinweis_geben(p, TEXT)["id"]
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad=f"/#/personen/{p}") as s:
        await zeile(s).locator(".cv-arbeitet").wait_for()
        speicher.hinweis_vorschlagen(h, "woher", p, "Vom Nachbarschaftsfest 2025.", [])
        speicher.hinweis_antworten(h, "Ich schlage vor, das ins Woher zu schreiben.")
        speicher.hinweis_lauf(h, True, "2027-01-10T10:00:00Z")
        karte = zeile(s).locator(".cv-karte")
        await karte.wait_for(timeout=20000)  # die offene Seite sieht selbst nach
        assert await zeile(s).locator(".cv-blase").count() == 0  # die Blasen verschwinden
        assert await karte.get_by_text("Ich schlage vor, das ins Woher zu schreiben.").count() == 1
        vorschlag = karte.locator('.cv-vorschlag[data-art="woher"]')
        assert (await vorschlag.locator("small").inner_text(), await vorschlag.locator("p").inner_text()) == (
            t("web.claude_hinweis.stelle.woher"), "Vom Nachbarschaftsfest 2025.")
        assert speicher.person(p)["woher"]["text"] != "Vom Nachbarschaftsfest 2025."
        await karte.get_by_role("button", name=t("web.claude_hinweis.uebernehmen")).click()
        await s.locator('[data-abschnitt="woher"]').get_by_text("Vom Nachbarschaftsfest 2025.").wait_for()
        await zeile(s).get_by_text(t("web.claude_hinweis.uebernommen")).wait_for()
        assert await s.evaluate("() => document.documentElement.scrollWidth <= innerWidth")
        await zeile(s).get_by_role("button", name=t("web.claude_hinweis.rueckgaengig")).click()
        await zeile(s).get_by_role("button", name=t("web.claude_hinweis.verwerfen")).click()
        await zeile(s).get_by_text(t("web.claude_hinweis.verworfen")).wait_for()
        assert speicher.person(p)["woher"]["text"] != "Vom Nachbarschaftsfest 2025."
        await zeile(s).get_by_role("button", name=t("web.claude_hinweis.verlauf")).click()  # der Chat steht unter „Verlauf“
        await zeile(s).locator(".cv-du").get_by_text(TEXT).wait_for()
        assert await zeile(s).locator(".cv-claude").count() == 0  # Claudes Antwort steht schon in der Karte, nicht doppelt
        await zeile(s).get_by_role("button", name=t("web.claude_hinweis.verlauf_zu")).click()
        assert await zeile(s).locator(".cv-blase").count() == 0


@pytest.mark.parametrize("browser", ("chromium",))
async def test_antwort_ohne_vorschlag_zeigt_nur_claudes_antwort(dienst, monat, browser):
    # Antwortet Claude nur (etwa „kann ich noch nicht“), steht seine Antwort in der Karte, ohne Knöpfe
    speicher, _ = monat
    p = speicher.personen(fuer_claude=True)[0]["id"]
    h = speicher.hinweis_geben(p, TEXT)
    speicher.hinweis_antworten(h["id"], "Firmen zuordnen kann ich noch nicht.")
    speicher.hinweis_lauf(h["id"], True, "2027-01-10T10:00:00Z")
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad=f"/#/personen/{p}") as s:
        await zeile(s).locator(".cv-karte").get_by_text("Firmen zuordnen kann ich noch nicht.").wait_for()
        assert await zeile(s).get_by_role("button", name=t("web.claude_hinweis.uebernehmen")).count() == 0


@pytest.mark.parametrize("browser", ("chromium",))
async def test_person_nicht_fuer_claude_hat_keine_zeile(dienst, monat, browser):
    speicher, _ = monat
    p = speicher.personen(fuer_claude=True)[0]["id"]
    speicher.person_aendern(p, {"nicht_fuer_claude": True})
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad=f"/#/personen/{p}") as s:
        await s.locator('[data-abschnitt="woher"]').wait_for()
        assert await zeile(s).count() == 0


@pytest.mark.parametrize("browser", BROWSER)
async def test_woher_aus_dem_hinweis_steht_als_von_dir(dienst, monat, browser):
    """#640: Was aus dem Hinweis des Betreibers stammt, trägt „von dir“ mit dem Tag des Hinweises, nicht „Claude“."""
    speicher, _ = monat
    p, andere = [x["id"] for x in speicher.personen(fuer_claude=True)[:2]]
    n = speicher._kontakt_nachricht(p, True)["nachricht"]
    h = speicher.hinweis_geben(p, TEXT)
    e = speicher.einordnung_setzen("woher", {"person": p}, "", "Vom Nachbarschaftsfest.", [n], hinweis=h["id"])
    speicher.hinweis_lauf(h["id"], True, "2027-01-10T10:00:00Z")
    speicher.woher_schreiben(andere, "Aus dem Umzug.", [speicher._kontakt_nachricht(andere, True)["nachricht"]])
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad=f"/#/personen/{p}") as s:
        karte = s.locator('[data-abschnitt="woher"]')
        await karte.get_by_text("Vom Nachbarschaftsfest.").wait_for()
        fuss = await karte.locator(".stand-fuss").inner_text()
        assert fuss.startswith(t("web.person.woher_aus_hinweis").split("{")[0]) and "Claude" not in fuss
        assert await karte.get_by_role("button", name=t("web.vorgaenge.belege_eins")).count() == 1
        assert await s.evaluate("() => document.documentElement.scrollWidth <= innerWidth")
        await karte.locator("details.mehr summary").click()
        await karte.get_by_role("button", name=t("web.person.woher_hinweis_stimmt_nicht")).click()
        await s.get_by_text(t("web.person.woher_entfernt")).wait_for()
        assert speicher.person(p)["woher"]["text"] is None
        await s.locator(".handgriff-hinweis").get_by_role("button", name=t("web.handgriff.rueckgaengig")).click()
        await karte.get_by_text("Vom Nachbarschaftsfest.").wait_for()
        assert speicher.person(p)["woher"]["id"] == e["id"] and speicher.person(p)["woher"]["hinweis_am"]
        await s.evaluate(f"() => {{ location.hash = '#/personen/{andere}'; }}")
        await karte.get_by_text("Aus dem Umzug.").wait_for()
        assert "✦ Claude" in await karte.locator(".stand-fuss").inner_text()  # ohne Hinweis bleibt es Claudes Aussage


@pytest.mark.parametrize("browser", BROWSER)
async def test_uebernehmen_nach_nicht_fuer_claude_zeigt_den_satz_und_verwerfen_geht(dienst, monat, browser):
    """#702: Die Seite stand offen, dann wurde die Person auf „Nicht für Claude“ gesetzt: ein verständlicher Satz statt „unbekannt“, Verwerfen geht."""
    speicher, _ = monat
    p = speicher.personen(fuer_claude=True)[0]["id"]
    h = speicher.hinweis_geben(p, TEXT)["id"]
    speicher.hinweis_vorschlagen(h, "woher", p, "Vom Nachbarschaftsfest 2025.", [])
    speicher.hinweis_antworten(h, "Ich schlage vor, das ins Woher zu schreiben.")
    speicher.hinweis_lauf(h, True, "2027-01-10T10:00:00Z")
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad=f"/#/personen/{p}") as s:
        karte = zeile(s).locator(".cv-karte")
        await karte.wait_for()
        speicher.person_aendern(p, {"nicht_fuer_claude": True})
        await karte.get_by_role("button", name=t("web.claude_hinweis.uebernehmen")).click()
        satz = zeile(s).get_by_text(t("fehler.hinweis_nicht_fuer_claude"))
        await satz.wait_for()
        assert "unbekannt" not in (await zeile(s).inner_text()).lower()
        assert speicher.person(p)["woher"]["text"] != "Vom Nachbarschaftsfest 2025."
        await karte.get_by_role("button", name=t("web.claude_hinweis.verwerfen")).click()
        await zeile(s).wait_for(state="detached")  # bei dieser Person gibt es keine Zeile mehr
        assert speicher.person(p)["hinweis"]["entscheidung"] == "verworfen"


@pytest.mark.parametrize("browser", BROWSER)
async def test_handlungen_stehen_als_zeilen_und_erst_uebernehmen_fuehrt_sie_aus(dienst, monat, browser):
    """#679: Merkmal, Firma und Zusammenführen stehen als eigene Zeilen in der Karte; „Übernehmen“ führt alles aus, „Rückgängig“ holt den
    Stand davor zurück, auch die andere Person."""
    import os
    speicher, _ = monat
    p, q = [x["id"] for x in speicher.personen(fuer_claude=True)[:2]]
    name_q = speicher.person(q)["name"]
    f = speicher.firma_anlegen({"name": "Beispiel GmbH"})["firma"]["id"]
    h = speicher.hinweis_geben(p, "Kundin, im Einkauf der Beispiel GmbH, dieselbe wie die zweite Adresse.")["id"]
    speicher.hinweis_vorschlagen(h, "merkmal", p, "", [], merkmal="Kunde")
    speicher.hinweis_vorschlagen(h, "firma", p, "", [], firma=f, rolle="Einkauf")
    speicher.hinweis_vorschlagen(h, "zusammenfuehren", p, "", [], andere=q)
    speicher.hinweis_antworten(h, "Ich schlage drei Änderungen vor.")
    speicher.hinweis_lauf(h, True, "2027-01-10T10:00:00Z")
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad=f"/#/personen/{p}") as s:
        karte = zeile(s).locator(".cv-karte")
        await karte.wait_for()
        zeilen = [(await v.get_attribute("data-art"), await v.locator("small").inner_text(), await v.locator("p").inner_text())
                  for v in await karte.locator(".cv-vorschlag").all()]
        assert zeilen == [("merkmal", t("web.claude_hinweis.stelle.merkmal"), "Kunde"),
                          ("firma", t("web.claude_hinweis.stelle.firma"), "Beispiel GmbH · Einkauf"),
                          ("zusammenfuehren", t("web.claude_hinweis.stelle.zusammenfuehren"), name_q)]
        assert await s.evaluate("() => document.documentElement.scrollWidth <= innerWidth")
        if os.environ.get("NACHWEIS_679") and browser == "chromium":
            await karte.screenshot(path=os.environ["NACHWEIS_679"])
        assert speicher.firma(f)["personen"] == []
        await karte.get_by_role("button", name=t("web.claude_hinweis.uebernehmen")).click()
        await zeile(s).get_by_text(t("web.claude_hinweis.uebernommen")).wait_for()
        assert [x["rolle"] for x in speicher.firma(f)["personen"]] == ["Einkauf"]
        assert speicher.db.execute("SELECT aufgegangen_in FROM personen WHERE id = ?", (q,)).fetchone()[0] == p
        await zeile(s).get_by_role("button", name=t("web.claude_hinweis.rueckgaengig")).click()
        await karte.get_by_role("button", name=t("web.claude_hinweis.uebernehmen")).wait_for()
        assert speicher.firma(f)["personen"] == [] and speicher.person(q)["id"] == q
        assert [e for e in speicher.person(p)["eintraege"] if e["art"] == "merkmal"] == []


@pytest.mark.parametrize("browser", BROWSER)
async def test_stimmt_nicht_am_uebernommenen_text_zeigt_nicht_umgesetzt(dienst, monat, browser):
    """#397: Lehnt der Betreiber den übernommenen Text ab, steht an der Karte nicht mehr „Übernommen“; „Rückgängig“ bringt beides zurück."""
    import os
    speicher, _ = monat
    p = speicher.personen(fuer_claude=True)[0]["id"]
    n = speicher._kontakt_nachricht(p, True)["nachricht"]
    h = speicher.hinweis_geben(p, TEXT)["id"]
    speicher.hinweis_vorschlagen(h, "woher", p, "Vom Nachbarschaftsfest 2025.", [n])
    speicher.hinweis_antworten(h, "Ich schlage vor, das ins Woher zu schreiben.")
    speicher.hinweis_lauf(h, True, "2027-01-10T10:00:00Z")
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad=f"/#/personen/{p}") as s:
        await zeile(s).get_by_role("button", name=t("web.claude_hinweis.uebernehmen")).click()
        woher = s.locator('[data-abschnitt="woher"]')
        await woher.get_by_text("Vom Nachbarschaftsfest 2025.").wait_for()
        await woher.locator("details.mehr summary").click()
        await woher.get_by_role("button", name=t("web.person.woher_hinweis_stimmt_nicht")).click()
        await zeile(s).get_by_text(t("web.claude_hinweis.nicht_umgesetzt")).wait_for(timeout=20000)
        assert await zeile(s).get_by_text(t("web.claude_hinweis.uebernommen")).count() == 0
        assert await zeile(s).get_by_role("button", name=t("web.claude_hinweis.rueckgaengig")).count() == 0
        assert await s.evaluate("() => document.documentElement.scrollWidth <= innerWidth")
        if os.environ.get("BILD") and browser == "chromium":
            await s.screenshot(path=os.environ["BILD"])
        await s.locator(".handgriff-hinweis").get_by_role("button", name=t("web.handgriff.rueckgaengig")).click()
        await zeile(s).get_by_text(t("web.claude_hinweis.uebernommen")).wait_for(timeout=20000)


@pytest.mark.parametrize("browser", BROWSER)
@pytest.mark.parametrize("altbestand", [False, True], ids=["neu", "altbestand"])
async def test_rueckgaengig_trennt_nach_vergessen_keine_zwei_anderen(dienst, monat, browser, altbestand):
    """#784: Zusammenführen aus dem Hinweis auf der Personenseite getrennt, die andere Person vergessen, zwei andere zusammengeführt (im
    Altbestand unter derselben Nummer): „Rückgängig“ sagt, dass es nicht mehr geht, und die beiden bleiben zusammen."""
    import os
    speicher, _ = monat
    speicher._nummern = not altbestand
    konto = speicher.db.execute("SELECT id FROM konten WHERE kanal = 'mail'").fetchone()[0]
    for name in ("Mira Beispiel", "Zoe Beispiel", "Anna Muster", "Bert Muster"):
        mail(speicher, konto, name.split()[0].lower() + "@muster.example", "Hallo", name=name)
    mira, zoe, anna, bert = (person_von(speicher, n + "@muster.example")["id"] for n in ("mira", "zoe", "anna", "bert"))
    h = speicher.hinweis_geben(mira, "Zoe ist dieselbe Person.")["id"]
    speicher.hinweis_vorschlagen(h, "zusammenfuehren", mira, "", [], andere=zoe)
    speicher.hinweis_antworten(h, "Ich schlage vor, die beiden zusammenzuführen.")
    speicher.hinweis_lauf(h, True, "2027-01-10T10:00:00Z")
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad=f"/#/personen/{mira}") as s:
        await zeile(s).get_by_role("button", name=t("web.claude_hinweis.uebernehmen")).click()
        rueck = zeile(s).get_by_role("button", name=t("web.claude_hinweis.rueckgaengig"))
        await rueck.wait_for()
        erste = speicher.db.execute("SELECT MAX(id) FROM zusammenfuehrungen").fetchone()[0]
        speicher.zusammenfuehrung_zuruecknehmen(erste)
        speicher.person_vergessen(zoe)
        zweite = speicher.personen_zusammenfuehren(anna, bert)["zusammenfuehrung"]
        assert (zweite == erste) == altbestand
        await rueck.click()
        await s.get_by_text(t("fehler.firma_zurueck_unmoeglich")).first.wait_for()
        if os.environ.get("BELEG_ORDNER") and browser == "chromium" and not altbestand:
            await s.screenshot(path=os.path.join(os.environ["BELEG_ORDNER"], "rueckgaengig.png"))
        assert speicher.db.execute("SELECT aufgegangen_in FROM personen WHERE id = ?", (bert,)).fetchone()[0] == anna
        await s.goto(s.url.split("#")[0] + f"#/personen/{anna}")
        await s.get_by_text("bert@muster.example").first.wait_for()
        if os.environ.get("BELEG_ORDNER") and browser == "chromium" and not altbestand:
            await s.screenshot(path=os.path.join(os.environ["BELEG_ORDNER"], "anna-und-bert.png"))
