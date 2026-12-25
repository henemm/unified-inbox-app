"""Die Seite „Eingang“ im echten Browser (docs/specs/fast/web-app-eingang.md, AC-6 bis AC-12; „Persönlich“ und
Ausgeblendete: docs/specs/fast/web-app-inbox-persoenlich.md, AC-1 bis AC-6 und AC-10). Alle Daten sind erfunden.

Der Monat liegt relativ zu heute, damit „wartet auf dich“ und die Zeiträume mit der echten Uhr stimmen.
"""
from collections import Counter
from datetime import date, timedelta

import pytest

import beispiel
from inbox import texte
from test_oberflaeche import BROWSER, HANDY, RECHNER, axe_modul, dienst, seite, t  # noqa: F401 – dienst ist eine Fixture


@pytest.fixture
def monat(speicher):
    tag = date.today() - timedelta(days=27)
    return speicher, beispiel.anlegen(speicher, (tag - timedelta(days=tag.weekday())).isoformat())


ZEILEN = "ul.eingang > li"
VERSTECKT = "ul.ausgeblendet > li"


async def eingang(s):
    await s.wait_for_selector(ZEILEN + ", .leer")


async def zaehlen(s) -> int:
    return await s.locator(ZEILEN).count()


async def warten_auf(s, zahl: int, sel: str = ZEILEN):
    await s.wait_for_function("([sel, n]) => document.querySelectorAll(sel).length === n", arg=[sel, zahl])


def zahl_text(n: int) -> str:
    return texte.text("de", "web.eingang.ausgeblendet", n=n)


async def zahl_ist(s, n: int):
    """Der Knopf „{n} ausgeblendet“ zeigt n; bei 0 ist er nicht zu sehen."""
    await s.wait_for_function("""(text) => {
      const k = document.querySelector('button.zahl');
      return text ? !!k && !k.hidden && k.textContent === text : !k || k.hidden;
    }""", arg=zahl_text(n) if n else "")


def von(u) -> tuple:
    b = next(b for b in u["beteiligte"] if not b["eigen"])
    return b["art"], b["wert"]


def name(u) -> str:
    b = next(b for b in u["beteiligte"] if not b["eigen"])
    return (b["person"] or {}).get("name") or b["name"] or b["wert"]


async def hrefs(s, sel: str) -> list[str]:
    return [await a.get_attribute("href") for a in await s.locator(sel + " a.zeile").all()]


def erwartet(speicher, **filter_) -> list[dict]:
    antwort, marke = [], None
    while True:
        a = speicher.eingang(vor=marke, anzahl=200, **filter_)
        antwort += a["unterhaltungen"]
        marke = a["weiter"]
        if not marke:
            return antwort


@pytest.mark.parametrize("browser", BROWSER)
async def test_vorgabe_zeigt_nur_persoenliches(dienst, monat, browser):  # AC-6; #87 AC-1
    speicher, _ = monat
    direkt = erwartet(speicher, persoenlich=True)
    arten = {u["art"] for u in erwartet(speicher)}
    assert {"rundschreiben", "automatisch", "gruppe"} <= arten and "gruppe" in {u["art"] for u in direkt}
    anfragen = []
    async with seite(dienst, browser, angemeldet=True, pfad="/#/eingang") as s:
        s.on("request", lambda r: anfragen.append(r.url))
        await s.reload()
        await eingang(s)
        assert await hrefs(s, "ul.eingang") == [f"#/unterhaltung/{u['id']}" for u in direkt]
        liste = [a for a in anfragen if "/api/eingang?" in a]
        assert liste and all("persoenlich=1" in a and "art=" not in a for a in liste), liste
        assert s.url.endswith("#/eingang")
        assert await s.get_by_role("button", name=t("web.eingang.persoenlich"), exact=True).get_attribute("aria-pressed") == "true"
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
    direkt = erwartet(speicher, persoenlich=True)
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
    linkedin = erwartet(speicher, persoenlich=True, kanal="linkedin")
    woche = erwartet(speicher, persoenlich=True, tage=7)
    beides = erwartet(speicher, persoenlich=True, kanal="linkedin", tage=7)
    assert linkedin and len(woche) < len(erwartet(speicher, persoenlich=True)) and not beides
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
        await warten_auf(s, len(erwartet(speicher, persoenlich=True)))


@pytest.mark.parametrize("browser", BROWSER)
async def test_blaettern_und_alle_arten(dienst, monat, browser):  # AC-9
    speicher, _ = monat
    alle = erwartet(speicher)
    assert len(alle) > 20
    async with seite(dienst, browser, angemeldet=True, pfad="/#/eingang") as s:
        await eingang(s)
        mehr = s.get_by_role("button", name=t("web.eingang.mehr"))
        assert await mehr.count() == 0  # persönlich sind weniger als ein Abschnitt
        await s.get_by_role("button", name=t("web.eingang.persoenlich"), exact=True).click()
        await warten_auf(s, 20)
        await mehr.click()
        await warten_auf(s, len(alle))
        assert await mehr.count() == 0
        texte = [await z.inner_text() for z in await s.locator(ZEILEN).all()]
        assert len(set(texte)) == len(texte)


@pytest.mark.parametrize("browser", BROWSER)
async def test_html_in_titeln_bleibt_text(dienst, monat, browser):  # AC-10
    speicher, _ = monat
    mail = next(u for u in erwartet(speicher, persoenlich=True) if u["konto"]["kanal"] == "mail" and u["titel"])
    speicher.db.execute("UPDATE unterhaltungen SET titel = ? WHERE id = ?", ("<img src=x onerror=alert(1)> Fett", mail["id"]))
    async with seite(dienst, browser, angemeldet=True, pfad="/#/eingang") as s:
        await eingang(s)
        assert await s.locator("ul.eingang img, ul.eingang script").count() == 0
        assert "<img src=x onerror=alert(1)> Fett" in await s.locator("ul.eingang").inner_text()


MASSE = """() => {
  const f = [], de = document.documentElement;
  if (de.scrollWidth > de.clientWidth) f.push('seitwärts rollbar');
  for (const e of document.querySelectorAll('a, button, input, select')) {
    const r = e.getBoundingClientRect();
    if (!r.width) continue;
    if (r.height < 44) f.push('zu niedrig: ' + (e.textContent || e.id).trim() + ' ' + r.height);
    if (/INPUT|SELECT/.test(e.tagName) && parseFloat(getComputedStyle(e).fontSize) < 16) f.push('Schrift unter 16 px');
  }
  return f;
}"""


async def ausgeblendete_oeffnen(s, speicher):
    n = speicher.ausgeblendet()["ausgeblendet"]
    await s.get_by_role("button", name=zahl_text(n)).click()
    await warten_auf(s, n, VERSTECKT)


@pytest.mark.parametrize("browser", BROWSER)
async def test_masse_im_eingang(dienst, monat, browser):  # AC-11; #87 AC-10
    speicher, _ = monat
    for groesse in (HANDY, RECHNER):
        async with seite(dienst, browser, groesse, angemeldet=True, pfad="/#/eingang") as s:
            await eingang(s)
            await ausgeblendete_oeffnen(s, speicher)
            assert not (fehler := await s.evaluate(MASSE)), (groesse, "ausgeblendete offen", fehler)
            await s.get_by_role("button", name=t("web.eingang.persoenlich"), exact=True).click()
            await warten_auf(s, 20)
            assert not (fehler := await s.evaluate(MASSE)), (groesse, fehler)


@pytest.mark.parametrize("browser", BROWSER)
@pytest.mark.parametrize("farben", ["light", "dark"])
@pytest.mark.parametrize("groesse", [HANDY, RECHNER])
async def test_barrierefreiheit_im_eingang(dienst, monat, browser, farben, groesse):  # AC-11; #87 AC-10
    speicher, _ = monat
    async with seite(dienst, browser, groesse, angemeldet=True, farben=farben, pfad="/#/eingang") as s:
        await eingang(s)
        await ausgeblendete_oeffnen(s, speicher)
        verstoesse = [(v["id"], v["help"]) for v in (await axe_modul.Axe().run(s)).response["violations"]]
        assert not verstoesse, (farben, "ausgeblendete offen", verstoesse)
        await s.get_by_role("button", name=t("web.eingang.persoenlich"), exact=True).click()
        await warten_auf(s, 20)
        verstoesse = [(v["id"], v["help"]) for v in (await axe_modul.Axe().run(s)).response["violations"]]
        assert not verstoesse, (farben, verstoesse)


# ---- „Persönlich“, Ausgeblendete, „Doch persönlich“ (#87) ------------------------------------------------------------

@pytest.mark.parametrize("browser", BROWSER)
async def test_zahl_der_ausgeblendeten_mit_filtern(dienst, monat, browser):  # #87 AC-2
    speicher, _ = monat
    alle, mail, woche = speicher.ausgeblendet(), speicher.ausgeblendet(kanal="mail"), speicher.ausgeblendet(kanal="mail", tage=7)
    assert alle["ausgeblendet"] > mail["ausgeblendet"] > 0 and not speicher.ausgeblendet(kanal="mail", tage=7, wartet=True)["ausgeblendet"]
    async with seite(dienst, browser, angemeldet=True, pfad="/#/eingang") as s:
        await eingang(s)
        await zahl_ist(s, alle["ausgeblendet"])
        knopf = s.locator("button.zahl")
        assert await knopf.get_attribute("aria-expanded") == "false"
        await s.get_by_label(t("web.eingang.alle_kanaele")).select_option(label=t("web.kanal.mail"))
        await zahl_ist(s, mail["ausgeblendet"])
        await s.get_by_label(t("web.eingang.zeitraum")).select_option(label=t("web.eingang.zeitraum_woche"))
        await zahl_ist(s, woche["ausgeblendet"])
        await s.get_by_role("button", name=t("web.eingang.wartet")).click()
        await zahl_ist(s, 0)  # ohne Ausgeblendete kein Knopf
        assert not await knopf.is_visible()
        await s.get_by_role("button", name=t("web.eingang.wartet")).click()
        await s.get_by_label(t("web.eingang.alle_kanaele")).select_option(value="")
        await s.get_by_label(t("web.eingang.zeitraum")).select_option(value="")
        await zahl_ist(s, alle["ausgeblendet"])
        await s.get_by_role("button", name=t("web.eingang.persoenlich"), exact=True).click()
        await warten_auf(s, 20)
        await zahl_ist(s, 0)  # bei „Persönlich“ aus gibt es nichts auszublenden
        assert not await knopf.is_visible()


@pytest.mark.parametrize("browser", BROWSER)
async def test_ausgeblendete_zeigen_mit_mehr_anzeigen(dienst, monat, browser):  # #87 AC-3
    speicher, _ = monat
    speicher.db.execute("UPDATE unterhaltungen SET art = 'automatisch' WHERE art = 'direkt'")
    versteckt = erwartet(speicher, persoenlich=False)
    assert len(versteckt) > 20
    async with seite(dienst, browser, angemeldet=True, pfad="/#/eingang") as s:
        await eingang(s)
        knopf = s.get_by_role("button", name=zahl_text(len(versteckt)))
        await knopf.click()
        assert await knopf.get_attribute("aria-expanded") == "true"
        await warten_auf(s, 20, VERSTECKT)
        karte = s.locator(".ausgeblendete")
        assert t("web.eingang.doch_erklaerung") in await karte.inner_text()
        await karte.get_by_role("button", name=t("web.eingang.mehr")).click()
        await warten_auf(s, len(versteckt), VERSTECKT)
        assert await hrefs(s, "ul.ausgeblendet") == [f"#/unterhaltung/{u['id']}" for u in versteckt]
        assert await karte.get_by_role("button", name=t("web.eingang.mehr")).count() == 0
        await knopf.click()
        assert await knopf.get_attribute("aria-expanded") == "false"
        assert not await karte.is_visible() and await s.locator(VERSTECKT).count() == 0


@pytest.mark.parametrize("browser", BROWSER)
async def test_doch_persoenlich_und_zuruecknehmen(dienst, monat, browser):  # #87 AC-4, AC-5
    speicher, _ = monat
    versteckt = erwartet(speicher, persoenlich=False)
    kennung, anzahl = Counter(von(u) for u in versteckt).most_common(1)[0]
    assert anzahl > 1
    ziel = next(u for u in versteckt if von(u) == kennung)
    n, vorher = len(versteckt), len(erwartet(speicher, persoenlich=True))
    async with seite(dienst, browser, angemeldet=True, pfad="/#/eingang") as s:
        await eingang(s)
        await s.get_by_role("button", name=zahl_text(n)).click()
        await warten_auf(s, n, VERSTECKT)
        zeile = s.locator(VERSTECKT).filter(has=s.locator(f'a[href="#/unterhaltung/{ziel["id"]}"]'))
        await zeile.get_by_role("button", name=t("web.eingang.doch")).click()
        await zahl_ist(s, n - anzahl)
        await warten_auf(s, n - anzahl, "ul.ausgeblendet > li:has(a.zeile)")
        hinweis = texte.text("de", "web.eingang.doch_hinweis", name=name(ziel))
        assert hinweis in await s.locator(".ausgeblendete").inner_text()
        assert {"art": kennung[0], "wert": kennung[1]} in speicher.absender_persoenlich_liste()
        await warten_auf(s, vorher + anzahl)  # die Hauptliste lädt neu, der Absender steht dort
        assert f"#/unterhaltung/{ziel['id']}" in await hrefs(s, "ul.eingang")
        # Zurücknehmen: wieder ausgeblendet, die Zahl stimmt wieder, die Festlegung ist aufgehoben.
        await s.get_by_role("button", name=t("web.eingang.zuruecknehmen")).click()
        await zahl_ist(s, n)
        await warten_auf(s, vorher)
        await warten_auf(s, n, VERSTECKT)
        assert speicher.absender_persoenlich_liste() == []
        # Der ganze Weg: öffnen, „Doch persönlich“, Seite neu laden, der Absender steht in der Inbox.
        await zeile.get_by_role("button", name=t("web.eingang.doch")).click()
        await zahl_ist(s, n - anzahl)
        await s.reload()
        await eingang(s)
        await zahl_ist(s, n - anzahl)
        assert f"#/unterhaltung/{ziel['id']}" in await hrefs(s, "ul.eingang")


@pytest.mark.parametrize("browser", BROWSER)
async def test_letzter_absender_doch_persoenlich_und_zuruecknehmen(dienst, monat, browser):  # #87 AC-4, AC-5
    speicher, _ = monat
    versteckt = erwartet(speicher, persoenlich=False)
    kennung, anzahl = Counter(von(u) for u in versteckt).most_common(1)[0]
    assert anzahl == 2
    for art, wert in {von(u) for u in versteckt} - {kennung}:
        speicher.absender_persoenlich({"art": art, "wert": wert}, True)
    assert speicher.ausgeblendet()["ausgeblendet"] == anzahl
    ziel = next(u for u in erwartet(speicher, persoenlich=False) if von(u) == kennung)
    async with seite(dienst, browser, angemeldet=True, pfad="/#/eingang") as s:
        await eingang(s)
        await s.get_by_role("button", name=zahl_text(anzahl)).click()
        await warten_auf(s, anzahl, VERSTECKT)
        zeile = s.locator(VERSTECKT).filter(has=s.locator(f'a[href="#/unterhaltung/{ziel["id"]}"]'))
        await zeile.get_by_role("button", name=t("web.eingang.doch")).click()
        await zahl_ist(s, 0)  # nichts mehr ausgeblendet: kein Knopf, aber der Hinweis mit „Zurücknehmen“ bleibt
        zurueck = s.get_by_role("button", name=t("web.eingang.zuruecknehmen"))
        await zurueck.wait_for()
        assert texte.text("de", "web.eingang.doch_hinweis", name=name(ziel)) in await s.locator(".ausgeblendete").inner_text()
        assert {"art": kennung[0], "wert": kennung[1]} in speicher.absender_persoenlich_liste()
        await zurueck.click()
        await zahl_ist(s, anzahl)
        await warten_auf(s, anzahl, VERSTECKT + ":has(a.zeile)")
        assert {"art": kennung[0], "wert": kennung[1]} not in speicher.absender_persoenlich_liste()
        assert await s.locator("button.zahl").get_attribute("aria-expanded") == "true"


@pytest.mark.parametrize("browser", BROWSER)
async def test_ausgeblendete_gruppe_ohne_doch_persoenlich(dienst, monat, browser):  # #87 AC-6
    speicher, _ = monat
    gruppe = next(u for u in erwartet(speicher, persoenlich=True) if u["art"] == "gruppe")
    speicher.db.execute("UPDATE unterhaltungen SET gruppe_ausgewaehlt = 0, titel = ? WHERE id = ?",
                        ("<img src=x onerror=alert(1)> Runde", gruppe["id"]))
    versteckt = erwartet(speicher, persoenlich=False)
    assert gruppe["id"] in {u["id"] for u in versteckt}
    async with seite(dienst, browser, angemeldet=True, pfad="/#/eingang") as s:
        await eingang(s)
        await s.get_by_role("button", name=zahl_text(len(versteckt))).click()
        await warten_auf(s, len(versteckt), VERSTECKT)
        zeile = s.locator(VERSTECKT).filter(has=s.locator(f'a[href="#/unterhaltung/{gruppe["id"]}"]'))
        assert await zeile.get_by_role("button", name=t("web.eingang.doch")).count() == 0
        assert "<img src=x onerror=alert(1)> Runde" in await zeile.inner_text()
        assert await s.locator(".ausgeblendete img, .ausgeblendete script").count() == 0
        doch = s.locator(".ausgeblendete").get_by_role("button", name=t("web.eingang.doch"))
        assert await doch.count() == len(versteckt) - 1
