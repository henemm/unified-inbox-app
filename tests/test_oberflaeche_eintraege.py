"""Einträge von Claude an Person und Unterhaltung, eigene Notiz und Zusagen abhaken im echten Browser
(Issue #90, docs/specs/fast/web-app-claude-eintraege.md, AC-1 bis AC-5, AC-7, AC-8). Alle Daten sind erfunden.

Vereinbarte Stellen der Seite: Abschnitte `[data-abschnitt="notiz" | "merkmale" | "zusagen" | "zusammenfassung"]`, jeder
Eintrag von Claude trägt `data-eintrag="<Nummer>"`, die eigene Notiz steht in `.eigene-notiz`. Einträge von Claude legt der
Test über `einordnung_setzen` an, wie es der Konnektor tut.
"""
from datetime import date, timedelta

import pytest

import beispiel
from inbox import texte
from inbox.speicher import ZUSAGEN_HOECHSTENS
from test_konnektor import _sichtbar
from test_oberflaeche import BROWSER, HANDY, RECHNER, axe_modul, dienst, seite, t  # noqa: F401 – dienst ist eine Fixture

VON_CLAUDE, VON_DIR = "web.eintrag.von_claude", "web.eintrag.von_dir"
SKRIPT = '<img src=x onerror="window.__boese=1"><script>window.__boese=2</script>'


def vor(schluessel: str) -> str:
    """Der feste Teil eines Textes vor dem ersten Platzhalter."""
    return texte.KATALOGE["de"][schluessel].split("{")[0].strip()


def abschnitt(s, name):
    return s.locator(f'[data-abschnitt="{name}"]')


def eintrag(s, nummer):
    return s.locator(f'[data-eintrag="{nummer}"]')


def stimmt_nicht(zeile):
    """Der Menüpunkt „Stimmt nicht · …“ hinter dem ⋯ an der Seite der Person (#638)."""
    return zeile.locator("details.mehr button", has_text=t("web.eintrag.stimmt_nicht"))


async def stimmt_nicht_tippen(zeile, tastatur=None):
    """Öffnet das ⋯ und tippt „Stimmt nicht“; mit `tastatur` (die Seite) per Enter statt Klick."""
    summary = zeile.locator("details.mehr > summary")
    if tastatur:
        await summary.focus()
        await tastatur.keyboard.press("Enter")
        await stimmt_nicht(zeile).focus()
        await tastatur.keyboard.press("Enter")
    else:
        await summary.click()
        await stimmt_nicht(zeile).click()


@pytest.fixture
def monat(speicher):
    tag = date.today() - timedelta(days=27)
    nummern = beispiel.anlegen(speicher, (tag - timedelta(days=tag.weekday())).isoformat())
    return speicher, nummern


def _zweite(speicher, u):
    """(Unterhaltung, Nachricht) einer anderen für Claude sichtbaren Unterhaltung als `u`."""
    for v in speicher.unterhaltungen(anzahl=200, fuer_claude=True)["unterhaltungen"]:
        if v["id"] != u and (n := speicher.nachrichten(v["id"], anzahl=1, fuer_claude=True)["nachrichten"]):
            return v["id"], n[0]["id"]
    raise AssertionError("keine zweite Unterhaltung")


@pytest.fixture
def welt(monat):
    """Ida Sommer mit eigener Notiz und eigenem Merkmal, dazu Notiz, Merkmal, Zusage und Zusammenfassung von Claude;
    an einer Unterhaltung eine Zusage mit einer Nachricht daraus und einer aus einer anderen Unterhaltung."""
    speicher, nummern = monat
    ida = nummern["personen"]["Ida Sommer"]
    u, n = _sichtbar(speicher)
    v, fremd = _zweite(speicher, u)
    speicher.person_aendern(ida, {"notiz": "Kennt den Hof seit der Kindheit.", "merkmale": ["Nachbarin"]})
    e = {"notiz": speicher.einordnung_setzen("notiz", {"person": ida}, "", "Plant das Hoffest mit.", n[:1])["id"],
         "merkmal": speicher.einordnung_setzen("merkmal", {"person": ida}, "Familie", "", n[:1])["id"],
         "zusage": speicher.einordnung_setzen("zusage", {"person": ida}, "von_mir", "Angebot schicken", n[:1],
                                              angaben={"bis": "2027-01-15"})["id"],
         "zusammenfassung": speicher.einordnung_setzen("zusammenfassung", {"person": ida}, "", "Organisiert gern.", n[:1])["id"],
         "zusage_u": speicher.einordnung_setzen("zusage", {"unterhaltung": u}, "an_mich", "Rückruf wegen Termin",
                                                [n[0], fremd])["id"]}
    return {"speicher": speicher, "ida": ida, "u": u, "n": n, "v": v, "fremd": fremd, "e": e}


def stand(speicher, nummer):
    return speicher.db.execute("SELECT stand FROM einordnungen WHERE id = ?", (nummer,)).fetchone()[0]


async def durchgestrichen(zeile) -> bool:
    return await zeile.evaluate("(z) => [z, ...z.querySelectorAll('*')].some((e) => getComputedStyle(e).textDecorationLine.includes('line-through'))")


# ---- AC-1: Person zeigt Einträge von Claude und Eigenes unterscheidbar ------------------------------------------------

@pytest.mark.parametrize("browser", BROWSER)
async def test_person_zeigt_eintraege_von_claude_und_eigenes_unterscheidbar(dienst, welt, browser):  # AC-1, AC-7
    w = welt
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad=f"/#/personen/{w['ida']}") as s:
        await eintrag(s, w["e"]["notiz"]).wait_for()
        notiz = abschnitt(s, "notiz")
        assert await notiz.locator("h2").first.inner_text() == t("web.eintrag.notiz")
        assert (await notiz.inner_text()).count(t("web.eintrag.hinweis")) == 1
        await notiz.get_by_role("button", name=t("web.eintrag.notiz_bearbeiten")).wait_for()
        eigene = notiz.locator(".eigene-notiz")
        text = await eigene.inner_text()
        assert "Kennt den Hof seit der Kindheit." in text and t(VON_DIR) in text and t(VON_CLAUDE) not in text
        name = await eigene.get_attribute("aria-label")
        assert t(VON_DIR) in name and t(VON_CLAUDE) not in name
        # Jeder Eintrag von Claude: sichtbar und im Zugänglichkeitsbaum „von Claude“, Nachricht als Verweis zur Unterhaltung
        for art in ("notiz", "merkmal", "zusage", "zusammenfassung"):
            zeile = eintrag(s, w["e"][art])
            assert "✦ Claude · " in await zeile.inner_text(), art
            assert t(VON_CLAUDE) in (await zeile.get_attribute("aria-label") or ""), art
            await zeile.locator("details.mehr > summary").wait_for()
            assert await zeile.get_by_role("link").count() == 0, art  # keine einzelnen Nachricht-Links mehr (#638)
            await zeile.locator("button.stand-belege", has_text=t("web.vorgaenge.belege_eins")).wait_for()
        assert await notiz.locator(f'[data-eintrag="{w["e"]["notiz"]}"]').count() == 1
        assert "Plant das Hoffest mit." in await eintrag(s, w["e"]["notiz"]).inner_text()
        # Merkmale: eigenes als Marke ohne Kennzeichnung, das von Claude mit „von Claude“
        merkmale = abschnitt(s, "merkmale")
        assert await merkmale.locator(f'[data-eintrag="{w["e"]["merkmal"]}"]').count() == 1
        assert "Familie" in await eintrag(s, w["e"]["merkmal"]).inner_text()
        eigen = await merkmale.evaluate("(m) => [...m.querySelectorAll('.marke')].filter((e) => !e.closest('[data-eintrag]')).map((e) => e.textContent)")
        assert eigen == ["Nachbarin"]
        # Zusage: Richtung, Text, Tag, Erledigt
        zusage = eintrag(s, w["e"]["zusage"])
        assert await abschnitt(s, "zusagen").locator(f'[data-eintrag="{w["e"]["zusage"]}"]').count() == 1
        assert await abschnitt(s, "zusagen").locator("h2").first.inner_text() == t("web.eintrag.zusagen")
        text = await zusage.inner_text()
        for teil in (t("web.eintrag.von_mir"), "Angebot schicken", vor("web.eintrag.bis")):
            assert teil in text, teil
        await zusage.get_by_role("button", name=t("web.eintrag.erledigt")).wait_for()
        # Zusammenfassung: Nachrichten als Verweise statt der bloßen Zahl
        zus = eintrag(s, w["e"]["zusammenfassung"])
        assert await abschnitt(s, "zusammenfassung").locator(f'[data-eintrag="{w["e"]["zusammenfassung"]}"]').count() == 1
        assert await zus.locator("button.stand-belege").count() == 1  # „N Belege“ statt der bloßen Zahl (#638)


@pytest.mark.parametrize("browser", BROWSER)
async def test_person_ohne_notiz_zeigt_nur_notiz_bearbeiten_und_keine_zusagen(dienst, monat, browser):  # AC-1
    speicher, nummern = monat
    nr = nummern["personen"]["Wolfgang Sommer"]
    assert speicher.person(nr)["notiz"] == "" and not speicher.person(nr)["eintraege"]
    async with seite(dienst, browser, RECHNER, angemeldet=True, pfad=f"/#/personen/{nr}") as s:
        notiz = abschnitt(s, "notiz")
        await notiz.get_by_role("button", name=t("web.eintrag.notiz_bearbeiten")).wait_for()
        assert await notiz.get_by_role("button").count() == 1
        assert t("web.eintrag.hinweis") not in await notiz.inner_text()
        assert await notiz.locator(".eigene-notiz, [data-eintrag]").count() == 0
        assert await abschnitt(s, "zusagen").count() == 0


# ---- AC-2: Unterhaltung -----------------------------------------------------------------------------------------------

@pytest.mark.parametrize("browser", BROWSER)
async def test_unterhaltung_zeigt_zusagen_und_verweis_springt_zur_nachricht(dienst, welt, browser):  # AC-2
    w = welt
    async with seite(dienst, browser, RECHNER, angemeldet=True, pfad=f"/#/unterhaltung/{w['u']}") as s:
        zeile = eintrag(s, w["e"]["zusage_u"])
        await zeile.wait_for()
        assert await abschnitt(s, "zusagen").locator(f'[data-eintrag="{w["e"]["zusage_u"]}"]').count() == 1
        text = await zeile.inner_text()
        for teil in (t("web.eintrag.an_mich"), "Rückruf wegen Termin", t(VON_CLAUDE)):
            assert teil in text, teil
        assert t(VON_CLAUDE) in (await zeile.get_attribute("aria-label") or "")
        await zeile.get_by_role("button", name=t("web.eintrag.erledigt")).wait_for()
        await zeile.get_by_role("button", name=t("web.eintrag.stimmt_nicht")).wait_for()
        verweise = zeile.locator("a, button").filter(has_text=vor("web.eintrag.nachricht"))
        assert await verweise.count() == 2
        hrefs = [await verweise.nth(i).get_attribute("href") for i in range(2)]
        assert f"#/unterhaltung/{w['v']}" in hrefs  # die Nachricht aus der anderen Unterhaltung führt dorthin
        eigen = verweise.nth(hrefs.index(next(h for h in hrefs if h != f"#/unterhaltung/{w['v']}")))
        await eigen.click()
        await s.wait_for_function(f"() => document.activeElement && document.activeElement.dataset.id === '{w['n'][0]}'")
        assert f"#/unterhaltung/{w['u']}" in s.url


# ---- AC-3: „Stimmt nicht“ ---------------------------------------------------------------------------------------------

@pytest.mark.parametrize("browser", BROWSER)
async def test_stimmt_nicht_entfernt_genau_den_eintrag_dauerhaft(dienst, welt, browser):  # AC-3, AC-8
    w, speicher = welt, welt["speicher"]
    arten = ("zusage", "notiz", "merkmal", "zusammenfassung")
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad=f"/#/personen/{w['ida']}") as s:
        await eintrag(s, w["e"]["notiz"]).wait_for()
        for i, art in enumerate(arten):
            await stimmt_nicht_tippen(eintrag(s, w["e"][art]), s if i % 2 else None)  # ungerade per Tastatur
            await eintrag(s, w["e"][art]).wait_for(state="detached")
            for rest in arten[i + 1:]:
                assert await eintrag(s, w["e"][rest]).count() == 1, (art, rest)
        await s.reload()
        await abschnitt(s, "notiz").wait_for()
        for art in arten:
            assert await eintrag(s, w["e"][art]).count() == 0, art
        text = await s.locator("main").inner_text()
        assert "Kennt den Hof seit der Kindheit." in text and "Nachbarin" in text  # Eigenes bleibt
    assert [stand(speicher, w["e"][a]) for a in arten] == ["verworfen"] * 4
    assert stand(speicher, w["e"]["zusage_u"]) == "gilt"


@pytest.mark.parametrize("browser", BROWSER)
async def test_stimmt_nicht_an_der_unterhaltung(dienst, welt, browser):  # AC-2, AC-3
    w = welt
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad=f"/#/unterhaltung/{w['u']}") as s:
        await eintrag(s, w["e"]["zusage_u"]).get_by_role("button", name=t("web.eintrag.stimmt_nicht")).click()
        await eintrag(s, w["e"]["zusage_u"]).wait_for(state="detached")
        await s.reload()
        await s.locator(".detail .nachricht").first.wait_for()
        assert await eintrag(s, w["e"]["zusage_u"]).count() == 0
    assert stand(w["speicher"], w["e"]["zusage_u"]) == "verworfen"


@pytest.mark.parametrize("browser", BROWSER)
async def test_stimmt_nicht_bei_dienstfehler_bleibt_mit_meldung(dienst, welt, browser):  # AC-3
    w = welt
    async with seite(dienst, browser, RECHNER, angemeldet=True, pfad=f"/#/personen/{w['ida']}", worker=False) as s:
        await s.route("**/api/einordnungen/*/verwerfen", lambda r: r.fulfill(status=500, content_type="application/json", body="{}"))
        await stimmt_nicht_tippen(eintrag(s, w["e"]["notiz"]))
        await s.get_by_role("alert").filter(has_text=t("web.fehler")).first.wait_for()
        assert await eintrag(s, w["e"]["notiz"]).count() == 1
        await eintrag(s, w["e"]["notiz"]).locator("details.mehr > summary").wait_for()
    assert stand(w["speicher"], w["e"]["notiz"]) == "gilt"


async def fokus_in(s, auswahl: str) -> bool:
    return await s.evaluate("(a) => !!document.activeElement && !!document.activeElement.closest(a) && document.activeElement !== document.body", auswahl)


@pytest.mark.parametrize("browser", BROWSER)
async def test_nach_stimmt_nicht_bleibt_kein_leerer_abschnitt_und_der_fokus_sinnvoll(dienst, monat, browser):  # AC-1, AC-3, AC-8
    speicher, nummern = monat
    ida = nummern["personen"]["Ida Sommer"]
    u, n = _sichtbar(speicher)
    speicher.person_aendern(ida, {"notiz": "", "merkmale": []})
    notiz = speicher.einordnung_setzen("notiz", {"person": ida}, "", "Plant das Hoffest mit.", n[:1])["id"]
    merkmal = speicher.einordnung_setzen("merkmal", {"person": ida}, "Familie", "", n[:1])["id"]
    erste = speicher.einordnung_setzen("zusage", {"person": ida}, "von_mir", "Angebot schicken", n[:1])["id"]
    zweite = speicher.einordnung_setzen("zusage", {"person": ida}, "an_mich", "Unterlagen prüfen", n[:1])["id"]
    zusammenfassung = speicher.einordnung_setzen("zusammenfassung", {"person": ida}, "", "Organisiert gern.", n[:1])["id"]

    async def weg(nummer):
        await stimmt_nicht_tippen(eintrag(s, nummer), s)
        await eintrag(s, nummer).wait_for(state="detached")

    async with seite(dienst, browser, RECHNER, angemeldet=True, pfad=f"/#/personen/{ida}") as s:
        await eintrag(s, erste).wait_for()
        # erste Zusage weg: der Fokus geht zur nächsten Zusage
        await weg(erste)
        assert await fokus_in(s, f'[data-eintrag="{zweite}"]')
        # letzte Zusage weg: der Abschnitt „Zusagen“ verschwindet samt Überschrift, der Fokus bleibt auf der Seite
        await weg(zweite)
        assert await abschnitt(s, "zusagen").count() == 0
        assert t("web.eintrag.zusagen") not in await s.locator("main").inner_text()
        assert await fokus_in(s, "main")
        # letzte Notiz von Claude weg: kein Hinweis mehr, nur „Notiz bearbeiten“; Fokus im Abschnitt
        await weg(notiz)
        bereich = abschnitt(s, "notiz")
        assert t("web.eintrag.hinweis") not in await bereich.inner_text()
        assert await bereich.get_by_role("button").count() == 1
        assert await fokus_in(s, '[data-abschnitt="notiz"]')
        # einziges Merkmal und Zusammenfassung weg: keine leeren Abschnitte
        await weg(merkmal)
        assert await abschnitt(s, "merkmale").count() == 0
        assert await fokus_in(s, "main")
        await weg(zusammenfassung)
        assert await abschnitt(s, "zusammenfassung").count() == 0
        assert await fokus_in(s, "main")


@pytest.mark.parametrize("browser", BROWSER)
async def test_letzte_zusage_der_unterhaltung_weg_entfernt_den_abschnitt(dienst, welt, browser):  # AC-2, AC-3
    w = welt
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad=f"/#/unterhaltung/{w['u']}") as s:
        await eintrag(s, w["e"]["zusage_u"]).get_by_role("button", name=t("web.eintrag.stimmt_nicht")).click()
        await eintrag(s, w["e"]["zusage_u"]).wait_for(state="detached")
        assert await abschnitt(s, "zusagen").count() == 0


# ---- AC-4: eigene Notiz bearbeiten ------------------------------------------------------------------------------------

@pytest.mark.parametrize("browser", BROWSER)
async def test_notiz_bearbeiten_schreibt_aendert_und_loescht_nur_die_eigene(dienst, welt, browser):  # AC-4, AC-8
    w, speicher = welt, welt["speicher"]
    speicher.person_aendern(w["ida"], {"notiz": ""})
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad=f"/#/personen/{w['ida']}") as s:
        notiz = abschnitt(s, "notiz")
        await eintrag(s, w["e"]["notiz"]).wait_for()
        assert await notiz.locator(".eigene-notiz").count() == 0
        # schreiben
        await notiz.get_by_role("button", name=t("web.eintrag.notiz_bearbeiten")).click()
        await notiz.get_by_role("textbox").fill("Mag Kaffee lieber als Tee.")
        await notiz.get_by_role("button", name=t("web.eintrag.speichern")).click()
        await notiz.locator(".eigene-notiz").filter(has_text="Mag Kaffee lieber als Tee.").wait_for()
        assert speicher.person(w["ida"])["notiz"] == "Mag Kaffee lieber als Tee."
        # abbrechen ändert nichts
        await notiz.get_by_role("button", name=t("web.eintrag.notiz_bearbeiten")).click()
        feld = notiz.get_by_role("textbox")
        assert await feld.input_value() == "Mag Kaffee lieber als Tee."
        await feld.fill("Verworfener Entwurf.")
        await notiz.get_by_role("button", name=t("web.eintrag.abbrechen")).click()
        await notiz.get_by_role("textbox").wait_for(state="detached")
        assert "Verworfener Entwurf." not in await notiz.inner_text()
        assert speicher.person(w["ida"])["notiz"] == "Mag Kaffee lieber als Tee."
        # ändern, per Tastatur
        await notiz.get_by_role("button", name=t("web.eintrag.notiz_bearbeiten")).focus()
        await s.keyboard.press("Enter")
        await notiz.get_by_role("textbox").focus()
        await s.keyboard.press("ControlOrMeta+a")
        await s.keyboard.type("Trinkt nur Tee.")
        await notiz.get_by_role("button", name=t("web.eintrag.speichern")).focus()
        await s.keyboard.press("Enter")
        await notiz.locator(".eigene-notiz").filter(has_text="Trinkt nur Tee.").wait_for()
        await s.reload()
        await abschnitt(s, "notiz").locator(".eigene-notiz").filter(has_text="Trinkt nur Tee.").wait_for()
        # leer löscht sie
        notiz = abschnitt(s, "notiz")
        await notiz.get_by_role("button", name=t("web.eintrag.notiz_bearbeiten")).click()
        await notiz.get_by_role("textbox").fill("")
        await notiz.get_by_role("button", name=t("web.eintrag.speichern")).click()
        await notiz.locator(".eigene-notiz").wait_for(state="detached")
        assert "Plant das Hoffest mit." in await eintrag(s, w["e"]["notiz"]).inner_text()
    assert speicher.person(w["ida"])["notiz"] == ""
    claude, = [e for e in speicher.person(w["ida"])["eintraege"] if e["art"] == "notiz"]
    assert (claude["id"], claude["text"], stand(speicher, claude["id"])) == (w["e"]["notiz"], "Plant das Hoffest mit.", "gilt")


# ---- AC-5: Zusagen abhaken --------------------------------------------------------------------------------------------

@pytest.mark.parametrize("browser", BROWSER)
async def test_erledigt_und_wieder_oeffnen_ueberleben_neuladen(dienst, welt, browser):  # AC-5, AC-8
    w, speicher = welt, welt["speicher"]
    zweite = speicher.einordnung_setzen("zusage", {"person": w["ida"]}, "an_mich", "Unterlagen prüfen", w["n"][:1])["id"]
    erste = w["e"]["zusage"]

    async def reihe(s):
        return await abschnitt(s, "zusagen").evaluate("(a) => [...a.querySelectorAll('[data-eintrag]')].map((e) => Number(e.dataset.eintrag))")

    async with seite(dienst, browser, RECHNER, angemeldet=True, pfad=f"/#/personen/{w['ida']}") as s:
        await eintrag(s, erste).wait_for()
        assert await reihe(s) == [erste, zweite]
        knopf = eintrag(s, erste).get_by_role("button", name=t("web.eintrag.erledigt"))
        await knopf.focus()
        await s.keyboard.press("Space")  # per Tastatur
        await eintrag(s, erste).get_by_role("button", name=t("web.eintrag.wieder_oeffnen")).wait_for()
        assert await reihe(s) == [zweite, erste]  # abgehakte unten
        assert await durchgestrichen(eintrag(s, erste)) and not await durchgestrichen(eintrag(s, zweite))
        await s.reload()
        await eintrag(s, erste).get_by_role("button", name=t("web.eintrag.wieder_oeffnen")).wait_for()
        assert await reihe(s) == [zweite, erste] and await durchgestrichen(eintrag(s, erste))
        assert stand(speicher, erste) == "erledigt"
        await eintrag(s, erste).get_by_role("button", name=t("web.eintrag.wieder_oeffnen")).click()
        await eintrag(s, erste).get_by_role("button", name=t("web.eintrag.erledigt")).wait_for()
        assert not await durchgestrichen(eintrag(s, erste))
        await s.reload()
        await eintrag(s, erste).get_by_role("button", name=t("web.eintrag.erledigt")).wait_for()
        assert await reihe(s) == [erste, zweite]
    assert stand(speicher, erste) == "gilt"


@pytest.mark.parametrize("browser", BROWSER)
async def test_zusagen_voll_erscheint_als_meldung_an_der_zeile(dienst, welt, browser):  # AC-5
    w, speicher = welt, welt["speicher"]
    u = w["u"]
    offen = 1  # die Zusage aus der Welt
    nummern = [speicher.einordnung_setzen("zusage", {"unterhaltung": u}, "von_mir", f"Erledigung {i}", w["n"][:1])["id"]
               for i in range(ZUSAGEN_HOECHSTENS - offen)]
    alt = nummern[0]
    speicher.zusage_abhaken(alt, True)
    speicher.einordnung_setzen("zusage", {"unterhaltung": u}, "von_mir", "Noch eine Erledigung", w["n"][:1])
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad=f"/#/unterhaltung/{u}") as s:
        zeile = eintrag(s, alt)
        await zeile.get_by_role("button", name=t("web.eintrag.wieder_oeffnen")).click()
        await zeile.get_by_text(texte.text("de", "fehler.zusagen_voll", anzahl=ZUSAGEN_HOECHSTENS)).wait_for()
        await zeile.get_by_role("button", name=t("web.eintrag.wieder_oeffnen")).wait_for()
    assert stand(speicher, alt) == "erledigt"


# ---- AC-7: Texte im Katalog, Text bleibt Text -------------------------------------------------------------------------

def test_texte_stehen_in_beiden_katalogen():  # AC-7
    erwartet = {"von_claude", "von_dir", "stimmt_nicht", "notiz", "notiz_bearbeiten", "nachricht", "hinweis", "zusagen",
                "von_mir", "an_mich", "bis", "erledigt", "wieder_oeffnen", "speichern", "abbrechen",
                "entfernt", *("stimmt_nicht_folge." + a for a in ("woher", "zusammenfassung", "merkmal", "zusage", "notiz"))}  # #638
    de = {k for k in texte.KATALOGE["de"] if k.startswith("web.eintrag.")}
    en = {k for k in texte.KATALOGE["en"] if k.startswith("web.eintrag.")}
    assert de == en == {"web.eintrag." + k for k in erwartet}
    assert all(texte.KATALOGE["en"][k] and texte.KATALOGE["en"][k] != texte.KATALOGE["de"][k] for k in de)
    # Wortlaute aus dem Entwurf
    assert t("web.eintrag.von_claude") == "von Claude" and t("web.eintrag.stimmt_nicht") == "✦ Stimmt nicht"
    assert t("web.eintrag.notiz") == "Notiz" and t("web.eintrag.notiz_bearbeiten") == "Notiz bearbeiten"
    assert texte.KATALOGE["de"]["web.eintrag.nachricht"].startswith("Nachricht")
    assert t("web.eintrag.hinweis") == ("Gilt sofort; „Stimmt nicht“ entfernt den Eintrag. "
                                         "Schreibst du die Notiz selbst, ändert Claude sie nie.")
    for k in ("bis", "nachricht"):
        for sprache in ("de", "en"):
            assert "{" in texte.KATALOGE[sprache]["web.eintrag." + k]


@pytest.mark.parametrize("browser", BROWSER)
async def test_text_aus_eintraegen_bleibt_text(dienst, monat, browser):  # AC-7
    speicher, nummern = monat
    ida = nummern["personen"]["Ida Sommer"]
    u, n = _sichtbar(speicher)
    speicher.person_aendern(ida, {"notiz": "Eigen " + SKRIPT})
    notiz = speicher.einordnung_setzen("notiz", {"person": ida}, "", "Claude " + SKRIPT, n[:1])["id"]
    zusage = speicher.einordnung_setzen("zusage", {"person": ida}, "von_mir", "Zusage " + SKRIPT, n[:1])["id"]
    zusage_u = speicher.einordnung_setzen("zusage", {"unterhaltung": u}, "an_mich", "Rückruf " + SKRIPT, n[:1])["id"]
    async with seite(dienst, browser, RECHNER, angemeldet=True, pfad=f"/#/personen/{ida}") as s:
        await eintrag(s, zusage).wait_for()
        assert SKRIPT in await eintrag(s, notiz).inner_text() and SKRIPT in await eintrag(s, zusage).inner_text()
        assert SKRIPT in await abschnitt(s, "notiz").locator(".eigene-notiz").inner_text()
        assert await s.locator("main img, main script").count() == 0
        assert await s.evaluate("() => window.__boese") is None
        await s.evaluate(f"() => {{ location.hash = '#/unterhaltung/{u}'; }}")
        await eintrag(s, zusage_u).wait_for()
        assert SKRIPT in await eintrag(s, zusage_u).inner_text()
        assert await s.locator("main img, main script").count() == 0
        assert await s.evaluate("() => window.__boese") is None


# ---- AC-8: Kontrast und Maße ------------------------------------------------------------------------------------------

@pytest.mark.parametrize("browser", BROWSER)
@pytest.mark.parametrize("farben", ["light", "dark"])
async def test_eintraege_barrierefrei_hell_und_dunkel(dienst, welt, browser, farben):  # AC-8
    w, speicher = welt, welt["speicher"]
    speicher.zusage_abhaken(w["e"]["zusage_u"], True)  # auch eine abgehakte Zeile prüfen
    for groesse in (HANDY, RECHNER):
        async with seite(dienst, browser, groesse, angemeldet=True, farben=farben, pfad=f"/#/personen/{w['ida']}") as s:
            await eintrag(s, w["e"]["zusage"]).wait_for()
            await abschnitt(s, "notiz").get_by_role("button", name=t("web.eintrag.notiz_bearbeiten")).click()
            await abschnitt(s, "notiz").get_by_role("textbox").wait_for()
            assert not await s.evaluate("() => document.documentElement.scrollWidth > document.documentElement.clientWidth")
            ergebnis = await axe_modul.Axe().run(s)
            assert not [(v["id"], v["help"]) for v in ergebnis.response["violations"]], (browser, farben, groesse, "person")
            await s.evaluate(f"() => {{ location.hash = '#/unterhaltung/{w['u']}'; }}")
            await eintrag(s, w["e"]["zusage_u"]).get_by_role("button", name=t("web.eintrag.wieder_oeffnen")).wait_for()
            assert not await s.evaluate("() => document.documentElement.scrollWidth > document.documentElement.clientWidth")
            ergebnis = await axe_modul.Axe().run(s)
            assert not [(v["id"], v["help"]) for v in ergebnis.response["violations"]], (browser, farben, groesse, "unterhaltung")
