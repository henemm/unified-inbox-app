"""Die Seite „Suche“ im echten Browser (Paket 4d-2, Issue #39). Alle Daten sind erfunden."""
import pytest

import beispiel
from inbox import texte
from test_oberflaeche import BROWSER, HANDY, RECHNER, axe_modul, dienst, seite, t  # noqa: F401 – dienst ist eine Fixture

KARTEN = 'section[data-bereich="unterhaltungen"] ul > li'
BEREICHE = ("unterhaltungen", "personen", "termine")


def zaehlzeile(n_u, n_p, n_t):
    """Die erwartete Zählzeile (Bereiche ohne Treffer fehlen), aus dem Textkatalog."""
    teile = []
    for art, n, eins in (("unterhaltungen", n_u, "unterhaltung"), ("personen", n_p, "person"), ("termine", n_t, "termin")):
        if n:
            teile.append(texte.text("de", f"web.suche.zaehl.{eins}" if n == 1 else f"web.suche.zaehl.{art}", n=n))
    return " · ".join(teile)


async def bereiche(s):
    return await s.evaluate("() => [...document.querySelectorAll('section[data-bereich]')].map((x) => x.dataset.bereich)")


async def suchen(s, wort):
    await s.get_by_placeholder(t("web.suche.feld")).fill(wort)


@pytest.mark.parametrize("browser", BROWSER)
async def test_treffer_gebuendelt_und_oeffnen_die_unterhaltung(dienst, monat, browser):
    speicher, _ = monat
    treffer = speicher.suche("angebot", anzahl=200)["treffer"]
    alles = speicher.suche_alles("angebot", anzahl=50)
    unterhaltungen = {x["unterhaltung"]["id"] for x in treffer}
    assert len(treffer) > len(unterhaltungen) > 1
    anfragen = []
    async with seite(dienst, browser, angemeldet=True, pfad="/#/suche") as s:
        s.on("request", lambda r: anfragen.append(r.url))
        await suchen(s, "Angebot")
        await s.wait_for_function("(n) => document.querySelectorAll('section[data-bereich=unterhaltungen] ul > li').length === n", arg=len(unterhaltungen))
        assert await s.locator(".summe").inner_text() == zaehlzeile(len(unterhaltungen), len(alles["personen"]["treffer"]), len(alles["termine"]["treffer"]))
        assert await s.locator('section[data-bereich="unterhaltungen"] mark').count() == len(treffer)
        assert {(await m.inner_text()).lower() for m in await s.locator("mark").all()} == {"angebot"}
        # Das Suchwort steht nie in einer Adresse (weder der Schnittstelle noch der Seite).
        assert not [a for a in anfragen if "angebot" in a.lower()] and "angebot" not in s.url.lower()
        assert any(a.endswith("/api/suche/alles") for a in anfragen)  # #92: ein Aufruf für alle Bereiche
        ziel = unterhaltungen.pop()
        await s.locator(f'a.treffer[href="#/unterhaltung/{ziel}"]').click()
        await s.wait_for_function("(n) => location.hash === '#/unterhaltung/' + n", arg=ziel)
        await s.get_by_role("heading", level=1).first.wait_for()
        assert "angebot" not in s.url.lower()


@pytest.mark.parametrize("browser", BROWSER)
async def test_eine_unterhaltung_leer_und_zurueck(dienst, monat, browser):
    speicher, _ = monat
    async with seite(dienst, browser, angemeldet=True, pfad="/#/suche") as s:
        await suchen(s, "Baubesprechung")
        await s.wait_for_function("() => document.querySelectorAll('section[data-bereich=unterhaltungen] ul > li').length === 2")
        await suchen(s, "Raumplan-gibt-es-nicht")
        await s.wait_for_selector(".leer:not([hidden])")
        assert await s.locator(KARTEN).count() == 0
        await suchen(s, "Dachstuhl")
        await s.wait_for_selector(KARTEN)
        karte = s.locator(KARTEN).first
        await karte.locator("a").click()
        await s.go_back()
        await s.wait_for_selector(KARTEN)  # die Suche kommt zurück
        assert await s.get_by_placeholder(t("web.suche.feld")).input_value() == "Dachstuhl"


@pytest.mark.parametrize("browser", BROWSER)
async def test_weitere_treffer_laden(dienst, monat, browser):
    speicher, _ = monat
    for i in range(60):  # mehr als ein Abschnitt von 50 Fundstellen
        speicher.rohnachricht_aufnehmen(monat[1]["konten"]["whatsapp"], {
            "kennung": f"masse:{i}", "unterhaltung": {"kennung": "masse", "titel": "Masse", "art": "direkt", "beteiligte": []},
            "zeit": f"2026-12-01T10:{i:02d}:00+00:00", "richtung": "eingehend",
            "von": {"art": "telefon", "wert": "+491713920017", "name": "Ida Sommer"}, "an": [], "text": f"Massenwort {i}"})
    async with seite(dienst, browser, angemeldet=True, pfad="/#/suche") as s:
        await suchen(s, "massenwort")
        await s.get_by_role("button", name=t("web.suche.mehr")).wait_for()
        assert await s.locator("mark").count() == 50
        await s.get_by_role("button", name=t("web.suche.mehr")).click()
        await s.wait_for_function("() => document.querySelectorAll('mark').length === 60")
        assert await s.get_by_role("button", name=t("web.suche.mehr")).count() == 0 or not await s.get_by_role("button", name=t("web.suche.mehr")).is_visible()
        assert await s.locator(".summe").inner_text() == texte.text("de", "web.suche.zaehl.unterhaltung")


@pytest.mark.parametrize("browser", BROWSER)
async def test_text_bleibt_text(dienst, monat, browser):
    speicher, nummern = monat
    speicher.rohnachricht_aufnehmen(nummern["konten"]["whatsapp"], {
        "kennung": "html:1", "unterhaltung": {"kennung": "html", "titel": "<img src=x onerror=alert(1)>", "art": "direkt", "beteiligte": []},
        "zeit": "2026-12-01T10:00:00+00:00", "richtung": "eingehend", "von": {"art": "telefon", "wert": "+491713920017", "name": "Ida"},
        "an": [], "text": "<b>fett</b> Zielwort <script>alert(1)</script>"})
    async with seite(dienst, browser, angemeldet=True, pfad="/#/suche") as s:
        await suchen(s, "zielwort")
        await s.wait_for_selector(KARTEN)
        assert await s.locator("main img, main b:has-text('fett'), main script").count() == 0
        assert "<b>fett</b>" in await s.locator(".auszug").inner_text()


@pytest.mark.parametrize("browser", BROWSER)
async def test_masse_und_barrierefreiheit(dienst, monat, browser):
    for groesse, farben in ((HANDY, "light"), (RECHNER, "light"), (HANDY, "dark")):
        async with seite(dienst, browser, groesse, angemeldet=True, farben=farben, pfad="/#/suche") as s:
            await suchen(s, "Angebot")
            await s.wait_for_selector(KARTEN)
            fehler = await s.evaluate("""() => {
              const f = [], de = document.documentElement;
              if (de.scrollWidth > de.clientWidth) f.push('seitwärts rollbar');
              for (const e of document.querySelectorAll('a, button, input, select')) {
                const r = e.getBoundingClientRect();
                if (!r.width) continue;
                if (r.height < 44) f.push('zu niedrig: ' + (e.textContent || e.id).trim() + ' ' + r.height);
                if (/INPUT|SELECT/.test(e.tagName) && parseFloat(getComputedStyle(e).fontSize) < 16) f.push('Schrift unter 16 px');
              }
              return f;
            }""")
            assert not fehler, (groesse, fehler)
            verstoesse = [(v["id"], v["help"]) for v in (await axe_modul.Axe().run(s)).response["violations"]]
            assert not verstoesse, (farben, verstoesse)


@pytest.mark.parametrize("browser", BROWSER)
async def test_keine_treffer_nennt_das_wort_und_gibt_einen_tipp(dienst, monat, browser):  # #130
    async with seite(dienst, browser, angemeldet=True, pfad="/#/suche") as s:
        await suchen(s, "Raumplan-gibt-es-nicht")
        await s.wait_for_selector(".leer:not([hidden])")
        text = await s.locator(".leer").inner_text()
        assert texte.KATALOGE["de"]["web.hinweis.suche.keine"].replace("{wort}", "Raumplan-gibt-es-nicht") in text and t("web.hinweis.suche.keine_tipp") in text


# --- Suche über alles (#92): Bereiche Unterhaltungen, Personen, Termine ---


@pytest.mark.parametrize("browser", BROWSER)
async def test_bereiche_in_fester_reihenfolge_mit_zahl_und_zaehlzeile(dienst, monat, browser):  # AC-1
    speicher, _ = monat
    alles = speicher.suche_alles("ida", anzahl=50)
    n_p, n_t = len(alles["personen"]["treffer"]), len(alles["termine"]["treffer"])
    assert alles["nachrichten"]["treffer"] and n_p and n_t
    async with seite(dienst, browser, angemeldet=True, pfad="/#/suche") as s:
        await suchen(s, "Ida")
        await s.wait_for_selector('section[data-bereich="termine"]')
        assert await bereiche(s) == list(BEREICHE)
        assert await s.locator('section[data-bereich="personen"] h2 .zahl').inner_text() == str(n_p)
        assert await s.locator('section[data-bereich="termine"] h2 .zahl').inner_text() == str(n_t)
        assert await s.locator('section[data-bereich="personen"] > ul > li').count() == n_p
        assert await s.locator('section[data-bereich="termine"] > ul > li').count() == n_t


@pytest.mark.parametrize("browser", BROWSER)
async def test_bereich_ohne_treffer_fehlt_auch_in_der_zaehlzeile(dienst, monat, browser):  # AC-2
    speicher, _ = monat
    alles = speicher.suche_alles("zahnarztpraxis", anzahl=50)
    assert not alles["nachrichten"]["treffer"] and not alles["personen"]["treffer"] and len(alles["termine"]["treffer"]) == 1
    async with seite(dienst, browser, angemeldet=True, pfad="/#/suche") as s:
        await suchen(s, "Zahnarztpraxis")
        await s.wait_for_selector('section[data-bereich="termine"]')
        assert await bereiche(s) == ["termine"]
        assert await s.locator(".summe").inner_text() == zaehlzeile(0, 0, 1)


@pytest.mark.parametrize("browser", BROWSER)
async def test_tipp_oeffnet_person_und_termin_ohne_suchwort_in_adresse(dienst, monat, browser):  # AC-3
    speicher, _ = monat
    alles = speicher.suche_alles("ida", anzahl=50)
    person, termin = alles["personen"]["treffer"][0]["id"], alles["termine"]["treffer"][0]["id"]
    async with seite(dienst, browser, angemeldet=True, pfad="/#/suche") as s:
        await suchen(s, "Ida")
        await s.wait_for_selector('section[data-bereich="termine"]')
        await s.locator(f'a[href="#/personen/{person}"]').first.click()
        await s.wait_for_function("(n) => location.hash === '#/personen/' + n", arg=person)
        await s.go_back()
        await s.wait_for_selector('section[data-bereich="termine"]')
        await s.locator(f'a[href="#/termine/{termin}"]').first.click()
        await s.wait_for_function("(n) => location.hash === '#/termine/' + n", arg=termin)
        assert "ida" not in s.url.lower().split("//", 1)[1].split("/", 1)[1]
        assert await s.evaluate("() => JSON.stringify([localStorage, sessionStorage]).toLowerCase().includes('\"ida\"')") is False


@pytest.mark.parametrize("browser", BROWSER)
async def test_person_nennt_wo_der_treffer_lag(dienst, monat, browser):  # AC-4
    async with seite(dienst, browser, angemeldet=True, pfad="/#/suche") as s:
        await suchen(s, "Ida Sommer")
        await s.wait_for_selector('section[data-bereich="personen"]')
        assert t("web.suche.gefunden.name") in await s.locator('section[data-bereich="personen"]').inner_text()
        await suchen(s, beispiel.IDA_MAIL)
        await s.wait_for_function("(x) => document.querySelector('section[data-bereich=personen]')?.innerText.includes(x)", arg=t("web.suche.gefunden.kennung"))


@pytest.mark.parametrize("browser", BROWSER)
async def test_weitere_personen_laden(dienst, monat, browser):  # AC-5
    speicher, _ = monat
    for i in range(60):
        speicher.person_anlegen({"name": f"Prüfperson {i:02d}"})
    async with seite(dienst, browser, angemeldet=True, pfad="/#/suche") as s:
        await suchen(s, "Prüfperson")
        bereich = s.locator('section[data-bereich="personen"]')
        await bereich.get_by_role("button", name=t("web.suche.mehr")).wait_for()
        assert await bereich.locator("> ul > li").count() == 50
        await bereich.get_by_role("button", name=t("web.suche.mehr")).click()
        await s.wait_for_function("() => document.querySelectorAll('section[data-bereich=personen] > ul > li').length === 60")
        assert await bereich.get_by_role("button", name=t("web.suche.mehr")).count() == 0
        assert await bereich.locator("h2 .zahl").inner_text() == "60"


@pytest.mark.parametrize("browser", BROWSER)
async def test_weitere_termine_laden(dienst, monat, browser):  # AC-5
    speicher, nummern = monat
    for i in range(60):
        speicher.termin_aufnehmen(nummern["konten"]["kalender-privat"], {
            "kennung": f"serie-{i}@kalender.example", "titel": f"Serientermin {i:02d}", "beginn": f"2027-03-{1 + i % 28:02d}T10:00:00+00:00"})
    async with seite(dienst, browser, angemeldet=True, pfad="/#/suche") as s:
        await suchen(s, "Serientermin")
        bereich = s.locator('section[data-bereich="termine"]')
        await bereich.get_by_role("button", name=t("web.suche.mehr")).wait_for()
        assert await bereich.locator("> ul > li").count() == 50
        await bereich.get_by_role("button", name=t("web.suche.mehr")).click()
        await s.wait_for_function("() => document.querySelectorAll('section[data-bereich=termine] > ul > li').length === 60")


@pytest.mark.parametrize("browser", BROWSER)
async def test_personen_und_termine_text_bleibt_text(dienst, monat, browser):  # AC-4
    speicher, nummern = monat
    speicher.person_anlegen({"name": "<img src=x onerror=alert(1)> Zorbwort"})
    speicher.termin_aufnehmen(nummern["konten"]["kalender-privat"], {
        "kennung": "html@kalender.example", "titel": "<b>fett</b> Zorbwort", "beginn": "2027-03-01T10:00:00+00:00"})
    async with seite(dienst, browser, angemeldet=True, pfad="/#/suche") as s:
        await suchen(s, "zorbwort")
        await s.wait_for_selector('section[data-bereich="termine"]')
        assert await s.locator("main img, main b:has-text('fett'), main script").count() == 0
        assert "<b>fett</b>" in await s.locator('section[data-bereich="termine"]').inner_text()


@pytest.mark.parametrize("browser", BROWSER)
async def test_masse_und_barrierefreiheit_ueber_alle_bereiche(dienst, monat, browser):  # AC-6
    for groesse, farben in ((HANDY, "light"), (RECHNER, "dark")):
        async with seite(dienst, browser, groesse, angemeldet=True, farben=farben, pfad="/#/suche") as s:
            await suchen(s, "Ida")
            await s.wait_for_selector('section[data-bereich="termine"]')
            fehler = await s.evaluate("""() => {
              const f = [], de = document.documentElement;
              if (de.scrollWidth > de.clientWidth) f.push('seitwärts rollbar');
              for (const e of document.querySelectorAll('main a, main button, main input')) {
                const r = e.getBoundingClientRect();
                if (r.width && r.height < 44) f.push('zu niedrig: ' + (e.textContent || e.id).trim() + ' ' + r.height);
              }
              return f;
            }""")
            assert not fehler, (groesse, fehler)
            verstoesse = [(v["id"], v["help"]) for v in (await axe_modul.Axe().run(s)).response["violations"]]
            assert not verstoesse, (farben, verstoesse)
