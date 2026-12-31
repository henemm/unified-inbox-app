"""Personen, Person, Termine, Termin und Suche ohne Netz aus dem Vorrat (Issue #58, Paket 4f-4;
docs/specs/feature/web-app-vorrat-lesen.md, AC-1 bis AC-8 und AC-10). Echter Dienst, echter Browser, alle Daten erfunden.
Offline mit `context.set_offline`. AC-9 (Schnappschuss) steht in tests/test_vorrat.py."""
import json
import re
from datetime import date, timedelta
from pathlib import Path

import pytest

import beispiel
from inbox import texte
from test_oberflaeche import BROWSER, HANDY, axe_modul, seite, t  # noqa: F401
from test_oberflaeche_vorrat import (LESEN, OHNE_SPERRTEXT, dienst, huelle_bereit, text, ueberschrift_da,  # noqa: F401 – dienst ist eine Fixture
                                     vorrat_gefuellt, warten)

BETREFF = "Angebot Werkstatt, kurz durchgehen?"
WORT = "Kiefernholz"  # kommt in 60 Nachrichten vor: mehr als eine Seite der Suche (50)
NEU = ("Ludwig Fichtner", "ludwig.fichtner@holz-fichtner.example")
IM_VORRAT = "web.suche.im_vorrat"
WEBAPP = Path(__file__).resolve().parent.parent / "inbox" / "oberflaeche"
FREI = "e => e.hasAttribute('data-ohne-netz') || e.closest('[data-ohne-netz]') !== null"


def wann(tage, uhr):
    return f"{(date.today() + timedelta(days=tage)).isoformat()}T{uhr}:00+00:00"


def mail(nr, betreff, text_, tage_zurueck=3, von=NEU, kennung=""):
    minute = nr % 60
    zeit = f"{(date.today() - timedelta(days=tage_zurueck)).isoformat()}T{8 + nr // 60:02d}:{minute:02d}:00+01:00"
    return {"kennung": f"<v{nr}@{von[1].split('@')[1]}>", "unterhaltung": {"kennung": f"v{nr}", "titel": betreff, "art": "direkt"},
            "zeit": zeit, "von": {"art": "mail", "wert": von[1], "name": von[0]}, "an": [{"art": "mail", "wert": beispiel.ICH_ARBEIT}],
            "betreff": betreff, "text": text_, "termin_kennung": kennung}


@pytest.fixture
def monat(speicher):
    """Beispielmonat (ganz in den letzten 30 Tagen), dazu Termine mit und ohne Beteiligte, eine Serie, ein vermuteter Termin,
    60 Nachrichten mit demselben Wort, eine Nachricht mit Akzent, eine Person und ein Termin außerhalb des Vorrats."""
    ab = date.today() - timedelta(days=29)
    nummern = beispiel.anlegen(speicher, (ab + timedelta(days=(7 - ab.weekday()) % 7)).isoformat())
    kalender, post = nummern["konten"]["kalender-arbeit"], nummern["konten"]["mail-arbeit"]
    jonas = {"art": "mail", "wert": beispiel.JONAS_MAIL, "name": "Jonas Albrecht"}
    ida = {"art": "mail", "wert": beispiel.IDA_MAIL, "name": "Ida Sommer"}
    mehmet = {"art": "mail", "wert": beispiel.MEHMET_MAIL, "name": "Mehmet Yilmaz"}
    helene = {"art": "mail", "wert": beispiel.HELENE_MAIL, "name": "Dr. Helene Voss"}
    wolfgang = {"art": "telefon", "wert": beispiel.WOLFGANG_TELEFON, "name": "Wolfgang Sommer"}
    aufnehmen = lambda **angaben: speicher.termin_aufnehmen(kalender, angaben)["termin"]  # noqa: E731
    termine = {
        "dachstuhl": aufnehmen(kennung="dachstuhl@kalender.example", titel="Baugespräch Dachstuhl", beginn=wann(2, "10:00"), ende=wann(2, "11:00"),
                               teilnehmer=[jonas, ida]),
        "planung": aufnehmen(kennung="planung@kalender.example", titel="Planungsrunde Jahresende", beginn=wann(4, "09:00"), ende=wann(4, "10:00"),
                             teilnehmer=[jonas, ida, mehmet, helene, wolfgang]),
        "werkstatt": aufnehmen(kennung="werkstatt-1@kalender.example", titel="Angebot Werkstatt", beginn=wann(5, "09:30"), ende=wann(5, "10:30"), teilnehmer=[jonas]),
        "rueckblick": aufnehmen(kennung="rueckblick@kalender.example", titel="Rückblick Aufmaß", beginn=wann(-5, "10:00"), ende=wann(-5, "11:00"), teilnehmer=[jonas]),
        "fern": aufnehmen(kennung="fern@kalender.example", titel="Fernes Treffen", beginn=wann(40, "10:00"), ende=wann(40, "11:00"), teilnehmer=[jonas]),
    }
    for i in range(1, 8):  # mehr als 5 kommende Termine mit Jonas: die Seite Person zeigt nur 5
        aufnehmen(kennung=f"aufmass-{i}@kalender.example", titel=f"Aufmaß Baustelle {i}", beginn=wann(i, "13:00"), ende=wann(i, "14:00"), teilnehmer=[jonas])
    for folge in ("1", "2"):  # Folgetermine einer Serie ohne Beteiligte fehlen auf der Seite Termine (extern=1)
        aufnehmen(kennung="serie@kalender.example", folge=folge, titel="Wochenplanung Serie", beginn=wann(3 + 7 * int(folge) - 7, "08:00"), ende=wann(3 + 7 * int(folge) - 7, "08:30"))
    aufnehmen(kennung="zahnarzt-2@kalender.example", titel="Zahnarzt Kontrolle", beginn=wann(3, "14:00"), ende=wann(3, "15:00"))
    beleg = speicher.rohnachricht_aufnehmen(post, mail(900, BETREFF, "Können wir das am Montag durchgehen?", von=("Jonas Albrecht", beispiel.JONAS_MAIL)))
    speicher.herkunft_vorschlagen(termine["werkstatt"], [beleg["nachricht"]])
    for i in range(60):
        speicher.rohnachricht_aufnehmen(post, mail(i, f"Lieferung {i}", f"Die Lieferung {WORT} Nummer {i} kommt am Freitag."))
    speicher.rohnachricht_aufnehmen(post, mail(901, "Übergabeprotokoll", "Wir treffen uns im Café am Park, Übergabe um neun Uhr.", tage_zurueck=2))
    draussen = speicher.person_anlegen({"name": "Gerda Ausserhalb", "nicht_fuer_claude": False,
                                        "kennungen": [{"art": "mail", "wert": "gerda.ausserhalb@beispiel-hof.example"}]})["id"]
    return speicher, {**nummern, "termine": termine, "draussen": draussen}


async def gehe(s, ziel, h1=True):
    if ziel.count("/") >= 2:  # Einzelseiten immer von derselben Seite aus öffnen: der Zurück-Link („‹ Heute“) steht im sichtbaren Text
        await s.evaluate("() => { location.hash = '#/ueberblick'; }")
        await s.wait_for_timeout(300)
    await s.evaluate("(z) => { location.hash = z; }", ziel)
    await s.wait_for_timeout(600)
    if h1:
        await s.wait_for_function("() => document.querySelector('#app h1')?.textContent.trim()")


async def offline(s):
    """Netz weg, danach neu laden: die Hülle kommt aus dem Cache, die Daten aus dem Vorrat."""
    await huelle_bereit(s)
    await s.evaluate("() => { location.hash = '#/ueberblick'; }")  # neutrale Seite: die Seiten dieser Datei öffnet der Test selbst
    await s.context.set_offline(True)
    await s.reload()
    await ueberschrift_da(s)
    # Die Leiste setzt die App erst, nachdem sie den Stand aus dem Vorrat gelesen hat (`netzLeisteSetzen`, asynchron): auf ihren Text warten, nicht auf die Überschrift (#613).
    await s.wait_for_function("() => (document.querySelector('#leiste')?.innerText || '').startsWith('Ohne Netz · Stand von ')", timeout=20000)


async def ohne_stil(s):
    """Der Abschnitt „Stil“ gibt es nur mit Netz: Vergleichstext ohne ihn."""
    await s.evaluate("() => document.querySelectorAll('[data-abschnitt=stil]').forEach((e) => { e.style.display = 'none'; })")


async def meta(s):
    return await s.evaluate("""async () => { const db = await new Promise((ok) => { const r = indexedDB.open('vorrat'); r.onsuccess = () => ok(r.result); });
      try { return await new Promise((ok) => { const r = db.transaction('meta').objectStore('meta').get('stand'); r.onsuccess = () => ok(r.result); }); } finally { db.close(); } }""")


async def namen(s):
    return [await b.inner_text() for b in await s.locator("#app ul.personenliste li a b").all()]


def fehler_sammeln(s):
    fehler = []
    s.on("pageerror", lambda f: fehler.append(str(f)))
    return fehler


# ---- AC-1: Personen --------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("browser", BROWSER)
async def test_personen_ohne_netz_wie_mit_netz_filtern_ohne_vorschlaege(dienst, monat, browser):  # AC-1
    suchen = ("sommer", "IDA.SOMMER@sommer", "+49171392", "ludwig f")
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad="/#/personen") as s:
        await vorrat_gefuellt(s)
        await gehe(s, "#/personen")
        mit = await namen(s)
        gefiltert = {}
        for q in suchen:
            await s.locator("#personen-suche").fill(q)
            await s.wait_for_timeout(700)
            gefiltert[q] = await namen(s)
            assert gefiltert[q] == [p["name"] for p in monat[0].personen_liste(q)]  # der Dienst filtert Name und Kennung
        await offline(s)
        fehler = fehler_sammeln(s)
        await gehe(s, "#/personen")
        # Die Zeilen kommen asynchron aus dem Vorrat, die Überschrift steht schon vorher da: auf die Liste warten, nicht auf die Zeit (#692).
        await s.wait_for_function("() => document.querySelectorAll('#app ul.personenliste li a b').length >= 5", timeout=20000)
        ohne = await namen(s)
        assert len(ohne) >= 5 and {"Jonas Albrecht", "Ida Sommer", NEU[0]} <= set(ohne)
        assert ohne == [n for n in mit if n in ohne]  # dieselbe Reihenfolge wie die Antwort des Dienstes, soweit im Vorrat
        assert t("web.fehler") not in await text(s)  # kein Fehler ...
        assert await s.locator("section.vorschlaege:visible").count() == 0  # ... und der Abschnitt „Vorschläge“ fehlt
        for q in suchen:
            await s.locator("#personen-suche").fill(q)
            erwartet = [n for n in gefiltert[q] if n in ohne]
            try:  # auf die gefilterte Liste warten (sie kommt asynchron aus dem Vorrat); stimmt sie nie, zeigt die Prüfung unten den Unterschied
                await s.wait_for_function("(e) => JSON.stringify([...document.querySelectorAll('#app ul.personenliste li a b')].map((b) => b.textContent)) === JSON.stringify(e)",
                                          arg=erwartet, timeout=20000)
            except Exception:  # noqa: BLE001
                pass
            assert await namen(s) == erwartet, q
            assert t("web.fehler") not in await text(s)
        assert await namen(s) and fehler == []


# ---- AC-2: Person ----------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("browser", BROWSER)
async def test_person_ohne_netz_gleicher_text_wie_mit_netz_ohne_stil(dienst, monat, browser):  # AC-2
    _, nummern = monat
    ziele = [f"#/personen/{nummern['personen'][n]}" for n in ("Jonas Albrecht", "Ida Sommer", "Wolfgang Sommer")]
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad="/#/personen") as s:
        await vorrat_gefuellt(s)
        mit = {}
        for ziel in ziele:
            await gehe(s, ziel)
            await ohne_stil(s)
            mit[ziel] = await text(s)
        assert "Jonas Albrecht" in mit[ziele[0]] and t("web.person.offen") in mit[ziele[0]]
        await offline(s)
        fehler = fehler_sammeln(s)
        for ziel in ziele:
            await gehe(s, ziel)
            sichtbar, gesperrt = await s.evaluate(OHNE_SPERRTEXT)
            assert sichtbar == mit[ziel], ziel
            assert all(g == t("web.hinweis.nur_mit_netz") for g in gesperrt)
            assert await s.locator("[data-abschnitt=stil]").count() == 0  # „Stil“ gibt es ohne Netz nicht
            assert t("web.fehler") not in sichtbar
        await gehe(s, ziele[0])
        assert await s.locator("a.termin").count() <= 10  # kommende und vergangene je höchstens 5
        assert fehler == []


# ---- AC-3: Termine ---------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("browser", BROWSER)
async def test_termine_ohne_netz_gleiche_tagesgruppen_wie_der_dienst(dienst, monat, browser):  # AC-3
    speicher, _ = monat
    erwartet = [x["titel"] for x in speicher.termine(date.today().isoformat(), (date.today() + timedelta(days=14)).isoformat(), extern=True)]
    assert "Baugespräch Dachstuhl" in erwartet and len(erwartet) > 5
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad="/#/termine") as s:
        await vorrat_gefuellt(s)
        await s.wait_for_selector("a.terminkarte")
        mit = await text(s)
        titel_mit = [await k.locator("b").inner_text() for k in await s.locator("a.terminkarte").all()]
        assert titel_mit == erwartet and t("web.termine.vermutung_eine") in mit
        await offline(s)
        fehler = fehler_sammeln(s)
        await gehe(s, "#/termine")
        await s.wait_for_selector("a.terminkarte")
        sichtbar, _ = await s.evaluate(OHNE_SPERRTEXT)
        assert [await k.locator("b").inner_text() for k in await s.locator("a.terminkarte").all()] == erwartet
        assert sichtbar == mit  # Tagesgruppen, Hinweis zu vermuteten Terminen, alles wie mit Netz
        assert fehler == []


# ---- AC-4: Termin ----------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("browser", BROWSER)
async def test_termin_ohne_netz_mit_kontakt_und_marken_wie_mit_netz(dienst, monat, browser):  # AC-4
    _, nummern = monat
    ziele = [f"#/termine/{nummern['termine'][n]}" for n in ("dachstuhl", "werkstatt")]
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad="/#/termine") as s:
        await vorrat_gefuellt(s)
        mit = {}
        for ziel in ziele:
            await gehe(s, ziel)
            mit[ziel] = await text(s)
        assert t("web.termin.wartet") in mit[ziele[0]] and await s.locator(".karte").count() >= 1
        await offline(s)
        fehler = fehler_sammeln(s)
        for ziel in ziele:
            await gehe(s, ziel)
            sichtbar, _ = await s.evaluate(OHNE_SPERRTEXT)
            assert sichtbar == mit[ziel], ziel
        await gehe(s, ziele[0])
        assert await s.locator(".karte .marke").count() >= 1 and await s.locator(".karte .nebenzeile").count() >= 4  # Kontakt, Kanäle
        assert t("web.fehler") not in await text(s) and fehler == []


# ---- AC-5: Knöpfe ohne Netz gesperrt, lesende Knöpfe frei ---------------------------------------------------------------

async def knoepfe_gesperrt(s, anfragen):
    """Alle ändernden Knöpfe der Seite sind gesperrt und lösen beim Antippen nichts aus. Gibt ihre Zahl zurück."""
    knoepfe = s.locator("#app button.knapp:not(.zahl), #app button.knopf, #app button.schalter")
    n = 0
    for i in range(await knoepfe.count()):
        k = knoepfe.nth(i)
        if await k.evaluate(FREI) or not await k.is_visible():
            continue
        assert await k.is_disabled() or await k.get_attribute("aria-disabled") == "true", await k.inner_text()
        await k.dispatch_event("click")
        n += 1
    assert await s.get_by_role("alertdialog").count() == 0
    assert not [a for a in anfragen if a.startswith("POST") and "/api/geraeteprotokoll" not in a]  # der Fahrtenschreiber (#444) darf hochladen
    return n


@pytest.mark.parametrize("browser", BROWSER)
async def test_aendern_gesperrt_lesende_knoepfe_frei_mit_netz_wieder_frei(dienst, monat, browser):  # AC-5
    _, nummern = monat
    jonas, planung, werkstatt = nummern["personen"]["Jonas Albrecht"], nummern["termine"]["planung"], nummern["termine"]["werkstatt"]
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad="/#/personen") as s:
        await vorrat_gefuellt(s)
        await offline(s)
        anfragen = []
        s.on("request", lambda r: anfragen.append(r.method + " " + r.url))
        gesperrt = {}
        for ziel in ("#/personen", f"#/personen/{jonas}", "#/termine", f"#/termine/{werkstatt}", f"#/termine/{planung}"):
            await gehe(s, ziel)
            gesperrt[ziel] = await knoepfe_gesperrt(s, anfragen)
            if ziel.startswith("#/personen/"):  # „Alle anzeigen“ funktioniert und holt die weiteren Unterhaltungen
                vorher = await s.locator("ul.eingang > li").count()
                await s.get_by_role("button", name=t("web.person.alle_anzeigen")).click()
                await s.wait_for_function("(n) => document.querySelectorAll('ul.eingang > li').length > n", arg=vorher)
                assert t("web.fehler") not in await text(s)
            if ziel.endswith(str(planung)):  # „weitere Teilnehmer“ funktioniert
                await s.get_by_role("button", name=texte.text("de", "web.termin.mehr", n=2)).click()
                assert await s.locator(".karte[hidden]").count() == 0
        assert gesperrt[f"#/personen/{jonas}"] >= 3 and gesperrt[f"#/termine/{werkstatt}"] >= 2  # Person: Nachschlagen u. a.; Termin: Herkunft
        await gehe(s, "#/suche")
        await s.get_by_placeholder(t("web.suche.feld")).fill(WORT)
        await s.get_by_role("button", name=t("web.suche.mehr")).wait_for()
        assert await s.get_by_role("button", name=t("web.suche.mehr")).is_enabled()  # lesend: ohne Netz frei
        await gehe(s, f"#/personen/{jonas}")
        await s.context.set_offline(False)
        await s.evaluate("() => window.dispatchEvent(new Event('online'))")
        await s.wait_for_function("() => document.querySelector('#leiste')?.hidden !== false || !document.querySelector('#leiste').innerText.includes('Ohne Netz')")
        assert await s.locator("#app button.knopf:disabled, #app button.knapp:disabled, #app button.schalter:disabled").count() == 0
        assert not [a for a in anfragen if a.startswith("POST") and "/api/geraeteprotokoll" not in a]  # der Fahrtenschreiber (#444) darf hochladen


# ---- AC-6 und AC-7: Suche im Vorrat ----------------------------------------------------------------------------------

async def suchen(s, wort):
    await s.get_by_placeholder(t("web.suche.feld")).fill(wort)
    await s.wait_for_timeout(700)


async def bereiche(s):
    return await s.evaluate("() => [...document.querySelectorAll('section[data-bereich]')].map((x) => x.dataset.bereich)")


async def zeilen(s, bereich):
    return [(await li.inner_text()).strip() for li in await s.locator(f'section[data-bereich="{bereich}"] ul > li').all()]


@pytest.mark.parametrize("browser", BROWSER)
async def test_suche_im_vorrat_findet_wortanfaenge_markiert_gebuendelt(dienst, monat, browser):  # AC-6
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad="/#/suche") as s:
        await vorrat_gefuellt(s)
        mit = {}
        for wort in ("sommer", "baugespräch"):  # Personen und Termine
            await suchen(s, wort)
            mit[wort] = (await bereiche(s), await zeilen(s, "personen") if "personen" in await bereiche(s) else [],
                         await zeilen(s, "termine") if "termine" in await bereiche(s) else [], await s.locator(".summe").inner_text())
            assert t(IM_VORRAT) not in await text(s)  # mit Netz nie
        await offline(s)
        fehler = fehler_sammeln(s)
        await gehe(s, "#/suche")
        await suchen(s, "CAFE")  # andere Groß/Kleinschreibung, ohne Akzent
        assert await bereiche(s) == ["unterhaltungen"] and await s.locator('section[data-bereich="unterhaltungen"] ul > li').count() == 1
        assert [(await m.inner_text()).lower() for m in await s.locator("mark").all()] == ["café"]  # die Fundstelle ist markiert
        assert "Café am Park" in (await zeilen(s, "unterhaltungen"))[0]  # Auszug um die Fundstelle
        assert t(IM_VORRAT) in await text(s)  # die leise Zeile steht über den Treffern
        assert (await s.locator("main").inner_text()).index(t(IM_VORRAT)) < (await s.locator("main").inner_text()).index("Übergabeprotokoll")
        for wort, erwartet in mit.items():
            await suchen(s, wort)
            assert (await bereiche(s), await zeilen(s, "personen") if "personen" in await bereiche(s) else [],
                    await zeilen(s, "termine") if "termine" in await bereiche(s) else [], await s.locator(".summe").inner_text())[1:] == erwartet[1:], wort
            assert "personen" in await bereiche(s) or "termine" in await bereiche(s)  # eigene Bereiche
        await suchen(s, "fernholz")  # nur in der Mitte eines Wortes
        assert "unterhaltungen" not in await bereiche(s)
        assert texte.text("de", "web.hinweis.suche.keine", wort="fernholz") in await text(s)
        assert fehler == []


@pytest.mark.parametrize("browser", BROWSER)
async def test_weitere_treffer_in_der_reihenfolge_des_dienstes_suchwort_nie_in_der_adresse(dienst, monat, browser):  # AC-7
    speicher, _ = monat
    erwartet = [x["unterhaltung"]["id"] for x in speicher.suche(WORT, anzahl=200)["treffer"]]
    assert len(erwartet) == 60 and len(set(erwartet)) == 60
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad="/#/suche") as s:
        await vorrat_gefuellt(s)
        anfragen = []
        s.on("request", lambda r: anfragen.append((r.method, r.url)))
        await suchen(s, WORT)  # mit Netz: Antwort vom Dienst, nie die Zeile „Suche im Vorrat“
        assert ("POST", dienst[0] + "/api/suche/alles") in anfragen and t(IM_VORRAT) not in await text(s)
        await offline(s)
        await gehe(s, "#/suche")
        await suchen(s, WORT)
        liste = 'section[data-bereich="unterhaltungen"] ul > li'
        assert await s.locator(liste).count() == 50 and t(IM_VORRAT) in await text(s)
        await s.get_by_role("button", name=t("web.suche.mehr")).click()
        await s.wait_for_function("() => document.querySelectorAll('section[data-bereich=unterhaltungen] ul > li').length === 60")
        ids = [int((await a.get_attribute("href")).rsplit("/", 1)[1]) for a in await s.locator("a.treffer").all()]
        assert ids == erwartet  # neueste zuerst, ohne doppelte
        assert not [u for _, u in anfragen if WORT.lower() in u.lower()] and WORT.lower() not in s.url.lower()


# ---- AC-8: Fehlerzeile statt leerer Seite, Format 2 ---------------------------------------------------------------------

ALTES_FORMAT = """async () => { const db = await new Promise((ok) => { const r = indexedDB.open('vorrat'); r.onsuccess = () => ok(r.result); });
  const st = db.transaction('meta', 'readwrite'); const o = st.objectStore('meta');
  const m = await new Promise((ok) => { const r = o.get('stand'); r.onsuccess = () => ok(r.result); });
  delete m.format; o.put(m); await new Promise((ok) => { st.oncomplete = ok; }); db.close(); }"""


@pytest.mark.parametrize("browser", BROWSER)
async def test_nicht_im_vorrat_und_altes_format_zeigen_die_fehlerzeile(dienst, monat, browser):  # AC-8
    _, nummern = monat
    draussen = [f"#/personen/{nummern['draussen']}", f"#/termine/{nummern['termine']['fern']}", "#/personen/999999", "#/termine/999999"]
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad="/#/personen") as s:
        await vorrat_gefuellt(s)
        assert (await meta(s)).get("format") == 7  # der Vorrat trägt das Format des neuen Schnappschusses
        await offline(s)
        fehler = fehler_sammeln(s)
        for ziel in draussen:
            await gehe(s, ziel, h1=False)
            assert t("web.fehler") in await text(s), ziel
        await s.evaluate(ALTES_FORMAT)  # ein Vorrat aus 4f-3: ohne `format`
        await s.evaluate("() => { location.hash = '#/ueberblick'; }")  # neutrale Seite wie in offline()
        await s.reload()
        await ueberschrift_da(s)
        for ziel in ("#/personen", "#/termine", f"#/personen/{nummern['personen']['Jonas Albrecht']}", f"#/termine/{nummern['termine']['dachstuhl']}"):
            await gehe(s, ziel, h1=False)
            assert t("web.fehler") in await text(s) and await s.locator("#app").inner_text(), ziel
        assert fehler == []


@pytest.mark.parametrize("browser", BROWSER)
async def test_abgleich_mit_netz_laedt_alten_vorrat_neu_danach_antwortet_der_vorrat(dienst, monat, browser):  # AC-8
    _, nummern = monat
    jonas = nummern["personen"]["Jonas Albrecht"]
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad="/#/personen") as s:
        await vorrat_gefuellt(s)
        await s.evaluate(ALTES_FORMAT)
        anfragen = []
        s.on("request", lambda r: anfragen.append(r.url) if "/api/vorrat" in r.url else None)
        await s.reload()
        await ueberschrift_da(s)
        await warten(s, "async () => (await new Promise((ok) => { const r = indexedDB.open('vorrat'); r.onsuccess = () => { const q = r.result.transaction('meta').objectStore('meta').get('stand'); q.onsuccess = () => { r.result.close(); ok(q.result); }; }; })).format === 7")
        assert anfragen and all("stand=" not in u for u in anfragen)  # anderes Format: ohne `stand`, also der ganze Schnappschuss
        await gehe(s, f"#/personen/{jonas}")
        mit = await text(s)
        await ohne_stil(s)
        mit = await text(s)
        await offline(s)
        await gehe(s, f"#/personen/{jonas}")
        sichtbar, _ = await s.evaluate(OHNE_SPERRTEXT)
        assert sichtbar == mit and t("web.fehler") not in sichtbar


# ---- AC-10: Texte, Kontrast, Größen ------------------------------------------------------------------------------------

def test_neuer_text_in_beiden_sprachen_und_nicht_im_code():  # AC-10
    assert texte.KATALOGE["de"][IM_VORRAT] and texte.KATALOGE["en"][IM_VORRAT]
    assert t(IM_VORRAT) == "Suche im Vorrat: Es zählen Wortanfänge der letzten 30 Tage. Mit Netz kann die Suche mehr oder anderes finden."
    assert t(IM_VORRAT, "en").startswith("Search in the stored copy") and t(IM_VORRAT, "en") != t(IM_VORRAT)
    assert "Dienst" not in t(IM_VORRAT)
    quellen = [(WEBAPP / n).read_text(encoding="utf-8") for n in ("app.js", "vorrat.js")]
    assert all("Wortanfänge" not in q and "Suche im Vorrat" not in q for q in quellen)  # sichtbare Texte stehen im Katalog
    assert IM_VORRAT in quellen[0]  # und die Seite Suche benutzt den Schlüssel


@pytest.mark.parametrize("farben", ("light", "dark"))
@pytest.mark.parametrize("browser", BROWSER)
async def test_zeile_im_vorrat_kontrast_und_tippflaechen(dienst, monat, browser, farben):  # AC-10
    async with seite(dienst, browser, HANDY, angemeldet=True, farben=farben, pfad="/#/suche") as s:
        await vorrat_gefuellt(s)
        await offline(s)
        await gehe(s, "#/suche")
        await suchen(s, WORT)
        zeile = s.get_by_text(t(IM_VORRAT))
        await zeile.wait_for()
        verstoesse = [(v["id"], v["help"]) for v in (await axe_modul.Axe().run(s)).response["violations"]]
        assert verstoesse == []  # Kontrast der neuen Zeile hell und dunkel
        schrift = await s.locator("#suchwort").evaluate("e => parseFloat(getComputedStyle(e).fontSize)")
        assert schrift >= 16
        for ziel in (s.locator("#suchwort"), s.get_by_role("button", name=t("web.suche.mehr"))):
            assert (await ziel.bounding_box())["height"] >= 44
