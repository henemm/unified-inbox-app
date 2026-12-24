"""Die Seite „Eingang“ im echten Browser (docs/specs/fast/web-app-eingang.md, AC-6 bis AC-12). Alle Daten sind erfunden.

Der Monat liegt relativ zu heute, damit „wartet auf dich“ und die Zeiträume mit der echten Uhr stimmen.
"""
from datetime import date, timedelta

import pytest

import beispiel
from test_oberflaeche import BROWSER, HANDY, RECHNER, axe_modul, dienst, seite, t  # noqa: F401 – dienst ist eine Fixture


@pytest.fixture
def monat(speicher):
    tag = date.today() - timedelta(days=27)
    return speicher, beispiel.anlegen(speicher, (tag - timedelta(days=tag.weekday())).isoformat())


ZEILEN = "ul.eingang > li"


async def eingang(s):
    await s.wait_for_selector(ZEILEN + ", .leer")


async def zaehlen(s) -> int:
    return await s.locator(ZEILEN).count()


async def warten_auf(s, zahl: int):
    await s.wait_for_function("([sel, n]) => document.querySelectorAll(sel).length === n", arg=[ZEILEN, zahl])


def erwartet(speicher, **filter_) -> list[dict]:
    antwort, marke = [], None
    while True:
        a = speicher.eingang(vor=marke, anzahl=200, **filter_)
        antwort += a["unterhaltungen"]
        marke = a["weiter"]
        if not marke:
            return antwort


@pytest.mark.parametrize("browser", BROWSER)
async def test_vorgabe_zeigt_nur_persoenliches(dienst, monat, browser):  # AC-6
    speicher, _ = monat
    direkt = erwartet(speicher, art="direkt")
    async with seite(dienst, browser, angemeldet=True, pfad="/#/eingang") as s:
        await eingang(s)
        assert s.url.endswith("#/eingang")
        assert await s.get_by_role("button", name=t("web.eingang.persoenlich")).get_attribute("aria-pressed") == "true"
        assert await s.get_by_role("button", name=t("web.eingang.wartet")).get_attribute("aria-pressed") == "false"
        assert await zaehlen(s) == len(direkt) < 20
        erste = s.locator(ZEILEN).first
        text = await erste.inner_text()
        assert direkt[0]["letzte"]["auszug"][:40] in text
        assert t("web.kanalzeichen." + direkt[0]["konto"]["kanal"]) in text
        zeiten = [await z.get_attribute("datetime") for z in await s.locator(ZEILEN + " time").all()]
        assert zeiten == sorted(zeiten, reverse=True) and all(zeiten)


@pytest.mark.parametrize("browser", BROWSER)
async def test_wartet_auf_dich_zeichen_und_filter(dienst, monat, browser):  # AC-7
    speicher, _ = monat
    direkt = erwartet(speicher, art="direkt")
    wartend = [u for u in direkt if u["wartet_auf_dich"]]
    assert wartend and len(wartend) < len(direkt)
    async with seite(dienst, browser, angemeldet=True, pfad="/#/eingang") as s:
        await eingang(s)
        assert await s.locator(ZEILEN + " .zeichen").count() == len(wartend)
        assert t("web.eingang.zeichen") in await s.locator(ZEILEN + " .zeichen").first.inner_text()
        await s.get_by_role("button", name=t("web.eingang.wartet")).click()
        await warten_auf(s, len(wartend))
        assert await s.locator(ZEILEN + " .zeichen").count() == len(wartend)
        assert await s.get_by_role("button", name=t("web.eingang.wartet")).get_attribute("aria-pressed") == "true"
        await s.get_by_role("button", name=t("web.eingang.wartet")).click()
        await warten_auf(s, len(direkt))


@pytest.mark.parametrize("browser", BROWSER)
async def test_kanal_und_zeitraum(dienst, monat, browser):  # AC-8
    speicher, _ = monat
    linkedin = erwartet(speicher, art="direkt", kanal="linkedin")
    woche = erwartet(speicher, art="direkt", tage=7)
    beides = erwartet(speicher, art="direkt", kanal="linkedin", tage=7)
    assert linkedin and len(woche) < len(erwartet(speicher, art="direkt")) and not beides
    async with seite(dienst, browser, angemeldet=True, pfad="/#/eingang") as s:
        await eingang(s)
        kanal = s.get_by_label(t("web.eingang.alle_kanaele"))
        await kanal.select_option(label=t("web.kanal.linkedin"))
        await warten_auf(s, len(linkedin))
        zeitraum = s.get_by_label(t("web.eingang.zeitraum"))
        await zeitraum.select_option(label=t("web.eingang.zeitraum_woche"))
        await s.wait_for_selector(".leer")
        assert await s.locator(".leer").inner_text() == t("web.eingang.leer") and await zaehlen(s) == 0
        await kanal.select_option(value="")
        await warten_auf(s, len(woche))
        await zeitraum.select_option(value="")
        await warten_auf(s, len(erwartet(speicher, art="direkt")))


@pytest.mark.parametrize("browser", BROWSER)
async def test_blaettern_und_alle_arten(dienst, monat, browser):  # AC-9
    speicher, _ = monat
    alle = erwartet(speicher)
    assert len(alle) > 20
    async with seite(dienst, browser, angemeldet=True, pfad="/#/eingang") as s:
        await eingang(s)
        mehr = s.get_by_role("button", name=t("web.eingang.mehr"))
        assert await mehr.count() == 0  # persönlich sind weniger als ein Abschnitt
        await s.get_by_role("button", name=t("web.eingang.persoenlich")).click()
        await warten_auf(s, 20)
        await mehr.click()
        await warten_auf(s, len(alle))
        assert await mehr.count() == 0
        texte = [await z.inner_text() for z in await s.locator(ZEILEN).all()]
        assert len(set(texte)) == len(texte)


@pytest.mark.parametrize("browser", BROWSER)
async def test_html_in_titeln_bleibt_text(dienst, monat, browser):  # AC-10
    speicher, _ = monat
    mail = next(u for u in erwartet(speicher, art="direkt") if u["konto"]["kanal"] == "mail" and u["titel"])
    speicher.db.execute("UPDATE unterhaltungen SET titel = ? WHERE id = ?", ("<img src=x onerror=alert(1)> Fett", mail["id"]))
    async with seite(dienst, browser, angemeldet=True, pfad="/#/eingang") as s:
        await eingang(s)
        assert await s.locator("ul.eingang img, ul.eingang script").count() == 0
        assert "<img src=x onerror=alert(1)> Fett" in await s.locator("ul.eingang").inner_text()


@pytest.mark.parametrize("browser", BROWSER)
async def test_masse_im_eingang(dienst, monat, browser):  # AC-11
    for groesse in (HANDY, RECHNER):
        async with seite(dienst, browser, groesse, angemeldet=True, pfad="/#/eingang") as s:
            await eingang(s)
            await s.get_by_role("button", name=t("web.eingang.persoenlich")).click()
            await warten_auf(s, 20)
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


@pytest.mark.parametrize("browser", BROWSER)
@pytest.mark.parametrize("farben", ["light", "dark"])
async def test_barrierefreiheit_im_eingang(dienst, monat, browser, farben):  # AC-11
    async with seite(dienst, browser, angemeldet=True, farben=farben, pfad="/#/eingang") as s:
        await eingang(s)
        await s.get_by_role("button", name=t("web.eingang.persoenlich")).click()
        await warten_auf(s, 20)
        verstoesse = [(v["id"], v["help"]) for v in (await axe_modul.Axe().run(s)).response["violations"]]
        assert not verstoesse, (farben, verstoesse)
