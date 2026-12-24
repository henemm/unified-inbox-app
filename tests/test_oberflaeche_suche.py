"""Die Seite „Suche“ im echten Browser (Paket 4d-2, Issue #39). Alle Daten sind erfunden."""
import pytest

from inbox import texte
from test_oberflaeche import BROWSER, HANDY, RECHNER, axe_modul, dienst, seite, t  # noqa: F401 – dienst ist eine Fixture

KARTEN = "ul.trefferliste > li"


async def suchen(s, wort):
    await s.get_by_placeholder(t("web.suche.feld")).fill(wort)


@pytest.mark.parametrize("browser", BROWSER)
async def test_treffer_gebuendelt_und_oeffnen_die_unterhaltung(dienst, monat, browser):
    speicher, _ = monat
    treffer = speicher.suche("angebot", anzahl=200)["treffer"]
    unterhaltungen = {x["unterhaltung"]["id"] for x in treffer}
    assert len(treffer) > len(unterhaltungen) > 1
    anfragen = []
    async with seite(dienst, browser, angemeldet=True, pfad="/#/suche") as s:
        s.on("request", lambda r: anfragen.append(r.url))
        await suchen(s, "Angebot")
        await s.wait_for_function("(n) => document.querySelectorAll('ul.trefferliste > li').length === n", arg=len(unterhaltungen))
        assert await s.locator(".summe").inner_text() == texte.text("de", "web.suche.treffer", n=len(treffer), m=len(unterhaltungen))
        assert await s.locator("mark").count() == len(treffer)
        assert {(await m.inner_text()).lower() for m in await s.locator("mark").all()} == {"angebot"}
        # Das Suchwort steht nie in einer Adresse (weder der Schnittstelle noch der Seite).
        assert not [a for a in anfragen if "angebot" in a.lower()] and "angebot" not in s.url.lower()
        assert any(a.endswith("/api/suche") for a in anfragen)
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
        await s.wait_for_function("() => document.querySelectorAll('ul.trefferliste > li').length === 2")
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
        assert await s.locator(".summe").inner_text() == texte.text("de", "web.suche.treffer_eine", n=60)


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
