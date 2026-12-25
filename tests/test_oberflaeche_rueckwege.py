"""„‹ Zurück“ führt dorthin, wo man herkam; Verweise im Überblick und im Beleg eines Termins öffnen genau die Nachricht
(docs/specs/fast/web-app-rueckwege.md, AC-1 bis AC-8). Alles im echten Browser, alle Daten sind erfunden."""
import copy
from datetime import date, timedelta
from types import SimpleNamespace

import pytest

import beispiel
from inbox import texte, texte_de
from inbox.regeln import Fehler
from test_heute import wartende
from test_oberflaeche import BROWSER, HANDY, RECHNER, axe_modul, dienst, seite, t  # noqa: F401 – dienst ist eine Fixture
from test_oberflaeche_heute import _abgelegt, _heute, _termine

# Der eine neue Schlüssel (de „Person“); bis er im Katalog steht, gilt die Vorgabe der Spec, AC-8 prüft den Katalog.
NEU = {"web.rueckweg.person": "Person"}


def ort(schluessel: str) -> str:
    """Beschriftung eines Ortes, wie „‹ <Ort>“ sie zeigt."""
    return texte_de.TEXTE.get(schluessel) or NEU[schluessel]


@pytest.fixture
def monat(speicher):
    tag = date.today() - timedelta(days=27)
    return speicher, beispiel.anlegen(speicher, (tag - timedelta(days=tag.weekday())).isoformat())


@pytest.fixture
def welt(monat):
    """Beispielmonat mit Überblick von heute, Terminen von heute (mit Beleg), Wartenden und Ida Sommer."""
    speicher, nummern = monat
    nr = nummern["personen"]["Ida Sommer"]
    _abgelegt(speicher)
    termine = _termine(speicher)
    wartende(speicher, 2)
    ida_u = speicher.unterhaltungen(person=nr, anzahl=1)["unterhaltungen"][0]
    ida_termin = speicher.termine(person=nr)[0]
    return SimpleNamespace(speicher=speicher, nr=nr, termine=termine, ida_u=ida_u, ida_termin=ida_termin)


@pytest.fixture
def lang(monat):
    """Eine Unterhaltung mit 40 älteren Nachrichten; die älteste ist beim Öffnen noch nicht geladen. Der Überblick
    und der Beleg eines Termins verweisen genau auf sie."""
    speicher, _ = monat
    for u in speicher.unterhaltungen(art="direkt", kanal="mail", anzahl=100)["unterhaltungen"]:
        try:
            speicher.unterhaltung(u["id"], fuer_claude=True)
        except Fehler:
            continue
        n = speicher.nachrichten(u["id"])["nachrichten"]
        if {x["richtung"] for x in n} == {"eingehend", "ausgehend"}:
            break
    else:
        raise AssertionError("keine passende Unterhaltung im Beispiel")
    kennung = speicher.db.execute("SELECT quelle_kennung FROM nachrichten WHERE id = ?", (n[0]["id"],)).fetchone()[0]
    roh = copy.deepcopy(next(r for _, r in beispiel.daten()["nachrichten"] if r["kennung"] == kennung))
    konto = speicher.db.execute("SELECT konto_id FROM unterhaltungen WHERE id = ?", (u["id"],)).fetchone()[0]
    for i in range(40):
        neu = copy.deepcopy(roh)
        neu["kennung"] = f"<viele.{i}@beispiel.example>"
        neu["zeit"] = f"2026-01-{1 + i // 2:02d}T{8 + i % 2:02d}:00:00+01:00"
        neu["text"] = f"Zwischenstand {i}"
        speicher.rohnachricht_aufnehmen(konto, neu)
    alt = speicher.db.execute("SELECT id FROM nachrichten WHERE quelle_kennung = ?", ("<viele.0@beispiel.example>",)).fetchone()[0]
    speicher.ueberblick_setzen(_heute(speicher), [{"text": "Der erste Zwischenstand liegt lange zurück.", "belege": [alt]}])
    termine = _termine(speicher)
    speicher.db.execute("INSERT INTO herkunft (termin_id, nachricht_id, stufe, grundlage, wer, am) VALUES (?, ?, 'vermutet', 'einladung', 'dienst', '2026-12-24T07:00:00Z')",
                        (termine[2], alt))
    return SimpleNamespace(speicher=speicher, u=u["id"], alt=alt, termin=termine[2])


# ---- Hilfen -----------------------------------------------------------------------------------------------------

ZURUECK_UNTERHALTUNG = ".detail .unterhaltung > a.zurueck"
ZURUECK_TERMIN = "main.termine-seite > a.zurueck"
ZURUECK_PERSON = "main.personen-seite > a.zurueck"


async def beschriftung(link) -> str:
    return " ".join((await link.text_content()).split())


async def hash_setzen(s, ziel: str):
    """Wie ein Tipp auf einen Link: nur die Adresse in der Seite wechselt."""
    await s.evaluate("(h) => { location.hash = h; }", ziel)
    await s.wait_for_function("(h) => location.hash === h", arg=ziel)


async def folgen(s, link):
    """Dem Link „‹ Zurück“ folgen. Am Rechner ist er in der geteilten Ansicht verborgen; dann gilt seine Adresse."""
    ziel = await link.get_attribute("href")
    if await link.is_visible():
        await link.click()
    else:
        await s.evaluate("(h) => { location.hash = h; }", ziel)
    await s.wait_for_function("(h) => location.hash === h", arg=ziel)


async def unterhaltung_offen(s):
    await s.locator(".detail .nachricht").first.wait_for(state="attached")


async def termin_offen(s):
    await s.locator("main.termine-seite .woher h2").wait_for(state="attached")


async def person_offen(s):
    await s.locator('[data-abschnitt="unterhaltungen"]').wait_for(state="attached")


async def suchen(s, wort):
    await s.get_by_placeholder(t("web.suche.feld")).fill(wort)


async def rueckweg_pruefen(s, auswahl: str, ziel: str, schluessel: str):
    """„‹ <Ort>“ nennt die Herkunft und führt dorthin."""
    link = s.locator(auswahl).first
    await link.wait_for(state="attached")
    assert await link.get_attribute("href") == ziel
    assert await beschriftung(link) == "‹ " + ort(schluessel)
    await folgen(s, link)


async def markiert_und_im_fokus(s, nachricht: int):
    """Die Nachricht ist da, sichtbar im Bild, hat den Fokus und trägt die Hervorhebung, die nach etwa 3 s endet."""
    ziel = s.locator(f'.detail .nachricht[data-id="{nachricht}"]')
    await s.locator(f'.detail .nachricht.markiert[data-id="{nachricht}"]').wait_for()
    assert await s.evaluate("() => document.activeElement?.dataset?.id") == str(nachricht)
    assert await ziel.evaluate("(e) => { const r = e.getBoundingClientRect(); return r.bottom > 0 && r.top < innerHeight; }")
    await s.wait_for_function("() => !document.querySelector('.nachricht.markiert')", timeout=8000)


# ---- AC-1: Rückweg der Unterhaltung je Herkunft -----------------------------------------------------------------

async def unterhaltung_aus_heute(s, w):
    await s.locator("ul.eingang a.zeile").first.click()
    return "#/heute", "web.nav.heute"


async def unterhaltung_aus_ueberblick(s, w):
    await s.locator("a.beleg").first.click()
    return "#/ueberblick", "web.ueberblick.titel"


async def unterhaltung_aus_termin(s, w):
    await s.locator(".beleg-block a.unterhaltung-link").first.click()
    return f"#/termine/{w.termine[0]}", "web.person.zurueck_termin"


async def unterhaltung_aus_suche(s, w):
    await suchen(s, "Angebot")
    await s.locator('section[data-bereich="unterhaltungen"] a.treffer').first.click()
    return "#/suche", "web.nav.suche"


async def unterhaltung_aus_person(s, w):
    await s.locator('[data-abschnitt="unterhaltungen"] a.zeile').first.click()
    return f"#/personen/{w.nr}", "web.rueckweg.person"


async def unterhaltung_aus_eingang(s, w):
    await s.locator(".eingang-seite ul.eingang a.zeile").first.click()
    return "#/eingang", "web.nav.eingang"


UNTERHALTUNG_HERKUENFTE = {
    "heute": (lambda w: "/#/heute", unterhaltung_aus_heute, HANDY),
    "ueberblick": (lambda w: "/#/ueberblick", unterhaltung_aus_ueberblick, RECHNER),
    "termin": (lambda w: f"/#/termine/{w.termine[0]}", unterhaltung_aus_termin, HANDY),
    "suche": (lambda w: "/#/suche", unterhaltung_aus_suche, RECHNER),
    "person": (lambda w: f"/#/personen/{w.nr}", unterhaltung_aus_person, HANDY),
    "eingang": (lambda w: "/#/eingang", unterhaltung_aus_eingang, RECHNER),
}


@pytest.mark.parametrize("browser", BROWSER)
@pytest.mark.parametrize("herkunft", list(UNTERHALTUNG_HERKUENFTE))
async def test_unterhaltung_zurueck_zur_herkunft(dienst, welt, browser, herkunft):  # AC-1, AC-7
    pfad, hin, groesse = UNTERHALTUNG_HERKUENFTE[herkunft]
    async with seite(dienst, browser, groesse, angemeldet=True, pfad=pfad(welt)) as s:
        await s.wait_for_selector("main")
        ziel, schluessel = await hin(s, welt)
        await unterhaltung_offen(s)
        await rueckweg_pruefen(s, ZURUECK_UNTERHALTUNG, ziel, schluessel)


@pytest.mark.parametrize("browser", BROWSER)
async def test_direkt_geoeffnet_und_nach_neuladen_der_standard(dienst, welt, browser):  # AC-1, AC-2
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad="/#/heute") as s:
        await s.locator("ul.eingang a.zeile").first.click()
        await unterhaltung_offen(s)
        await s.reload()
        await unterhaltung_offen(s)
        await rueckweg_pruefen(s, ZURUECK_UNTERHALTUNG, "#/eingang", "web.nav.eingang")
    async with seite(dienst, browser, RECHNER, angemeldet=True, pfad=f"/#/termine/{welt.termine[0]}") as s:
        await termin_offen(s)
        await rueckweg_pruefen(s, ZURUECK_TERMIN, "#/termine", "web.nav.termine")


# ---- AC-2: Rückweg des Termins je Herkunft ----------------------------------------------------------------------

async def termin_aus_heute(s, w):
    await s.locator(".termine a.termin").first.click()
    return "#/heute", "web.nav.heute"


async def termin_aus_suche(s, w):
    await suchen(s, "Ida")
    await s.locator('section[data-bereich="termine"] a.termin').first.click()
    return "#/suche", "web.nav.suche"


async def termin_aus_person(s, w):
    await s.locator('[data-abschnitt="termine"] a.termin').first.click()
    return f"#/personen/{w.nr}", "web.rueckweg.person"


async def termin_aus_unterhaltung(s, w):
    await unterhaltung_offen(s)
    await hash_setzen(s, f"#/termine/{w.ida_termin['id']}")
    return f"#/unterhaltung/{w.ida_u['id']}", "web.person.zurueck_unterhaltung"


async def termin_aus_termine(s, w):
    await s.locator("a.terminkarte").first.click()
    return "#/termine", "web.nav.termine"


TERMIN_HERKUENFTE = {
    "heute": (lambda w: "/#/heute", termin_aus_heute, RECHNER),
    "suche": (lambda w: "/#/suche", termin_aus_suche, HANDY),
    "person": (lambda w: f"/#/personen/{w.nr}", termin_aus_person, RECHNER),
    "unterhaltung": (lambda w: f"/#/unterhaltung/{w.ida_u['id']}", termin_aus_unterhaltung, HANDY),
    "termine": (lambda w: "/#/termine", termin_aus_termine, RECHNER),
}


@pytest.mark.parametrize("browser", BROWSER)
@pytest.mark.parametrize("herkunft", list(TERMIN_HERKUENFTE))
async def test_termin_zurueck_zur_herkunft(dienst, welt, browser, herkunft):  # AC-2, AC-7
    pfad, hin, groesse = TERMIN_HERKUENFTE[herkunft]
    async with seite(dienst, browser, groesse, angemeldet=True, pfad=pfad(welt)) as s:
        await s.wait_for_selector("main")
        ziel, schluessel = await hin(s, welt)
        await termin_offen(s)
        await rueckweg_pruefen(s, ZURUECK_TERMIN, ziel, schluessel)


# ---- AC-3: Person-Seite mit derselben Funktion, ohne Kreis -------------------------------------------------------

async def person_aus_suche(s, w):
    await suchen(s, "Ida")
    await s.locator(f'section[data-bereich="personen"] a[href="#/personen/{w.nr}"]').first.click()
    return "#/suche", "web.nav.suche"


async def person_aus_ueberblick(s, w):
    await s.locator("main h1").wait_for()
    await hash_setzen(s, f"#/personen/{w.nr}")
    return "#/ueberblick", "web.ueberblick.titel"


PERSON_HERKUENFTE = {
    "suche": (lambda w: "/#/suche", person_aus_suche, HANDY),
    "ueberblick": (lambda w: "/#/ueberblick", person_aus_ueberblick, RECHNER),
}


@pytest.mark.parametrize("browser", BROWSER)
@pytest.mark.parametrize("herkunft", list(PERSON_HERKUENFTE))
async def test_person_zurueck_zu_suche_und_ueberblick(dienst, welt, browser, herkunft):  # AC-3, AC-7
    pfad, hin, groesse = PERSON_HERKUENFTE[herkunft]
    async with seite(dienst, browser, groesse, angemeldet=True, pfad=pfad(welt)) as s:
        await s.wait_for_selector("main")
        ziel, schluessel = await hin(s, welt)
        await person_offen(s)
        await rueckweg_pruefen(s, ZURUECK_PERSON, ziel, schluessel)


@pytest.mark.parametrize("browser", BROWSER)
async def test_unterhaltung_person_zurueck_zurueck_ohne_kreis(dienst, welt, browser):  # AC-3
    u = welt.ida_u["id"]
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad="/#/heute") as s:
        await s.wait_for_selector("main h1")
        await hash_setzen(s, f"#/unterhaltung/{u}")
        await unterhaltung_offen(s)
        await s.locator(f'.detail a[href="#/personen/{welt.nr}"]').first.click()
        await person_offen(s)
        await rueckweg_pruefen(s, ZURUECK_PERSON, f"#/unterhaltung/{u}", "web.person.zurueck_unterhaltung")
        await unterhaltung_offen(s)
        await rueckweg_pruefen(s, ZURUECK_UNTERHALTUNG, "#/heute", "web.nav.heute")
        await s.get_by_role("heading", level=1, name=t("web.nav.heute"), exact=True).wait_for()


# ---- AC-4: Suche und Inbox-Filter bleiben -----------------------------------------------------------------------

async def such_stand(s):
    return await s.evaluate("""() => ({
        wort: document.getElementById('suchwort').value,
        summe: document.querySelector('.suche-seite .summe').textContent,
        bereiche: [...document.querySelectorAll('section[data-bereich]')].map((x) => [x.dataset.bereich, x.querySelectorAll('ul > li').length]),
    })""")


@pytest.mark.parametrize("browser", BROWSER)
async def test_suche_zeigt_wort_und_treffer_wieder(dienst, welt, browser):  # AC-4
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad="/#/suche") as s:
        await suchen(s, "Angebot")
        await s.locator('section[data-bereich="unterhaltungen"] a.treffer').first.wait_for()
        vorher = await such_stand(s)
        assert vorher["wort"] == "Angebot" and vorher["bereiche"]
        await s.locator('section[data-bereich="unterhaltungen"] a.treffer').first.click()
        await unterhaltung_offen(s)
        await rueckweg_pruefen(s, ZURUECK_UNTERHALTUNG, "#/suche", "web.nav.suche")
        await s.locator('section[data-bereich="unterhaltungen"] a.treffer').first.wait_for()
        await s.wait_for_function("(n) => document.querySelectorAll('section[data-bereich] ul > li').length === n",
                                  arg=sum(n for _, n in vorher["bereiche"]))
        assert await such_stand(s) == vorher


@pytest.mark.parametrize("browser", BROWSER)
async def test_inbox_filter_bleibt_beim_rueckweg(dienst, welt, browser):  # AC-4
    u = welt.ida_u
    kanal = u["konto"]["kanal"]
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad="/#/eingang") as s:
        await s.locator(".eingang-seite .filter").wait_for(state="attached")
        persoenlich = s.locator(".eingang-seite .filter button.chip", has_text=t("web.eingang.persoenlich"))
        assert await persoenlich.get_attribute("aria-pressed") == "true"
        await persoenlich.click()
        assert await persoenlich.get_attribute("aria-pressed") == "false"
        await s.locator(".eingang-seite .filter select").first.select_option(kanal)
        await hash_setzen(s, f"#/unterhaltung/{u['id']}")  # wie ein Tipp auf die Zeile
        await unterhaltung_offen(s)
        await s.locator(f'.detail a[href="#/personen/{welt.nr}"]').first.click()
        await person_offen(s)
        await rueckweg_pruefen(s, ZURUECK_PERSON, f"#/unterhaltung/{u['id']}", "web.person.zurueck_unterhaltung")
        await unterhaltung_offen(s)
        await rueckweg_pruefen(s, ZURUECK_UNTERHALTUNG, "#/eingang", "web.nav.eingang")
        await s.locator(".eingang-seite .filter").wait_for(state="attached")
        persoenlich = s.locator(".eingang-seite .filter button.chip", has_text=t("web.eingang.persoenlich"))
        assert await persoenlich.get_attribute("aria-pressed") == "false"
        assert await s.locator(".eingang-seite .filter select").first.input_value() == kanal


# ---- AC-5, AC-6: Sprung an die Nachricht ------------------------------------------------------------------------

@pytest.mark.parametrize("browser", BROWSER)
@pytest.mark.parametrize("groesse", [HANDY, RECHNER], ids=["handy", "rechner"])
async def test_verweis_im_ueberblick_springt_an_die_nachricht(dienst, lang, browser, groesse):  # AC-5, AC-7
    async with seite(dienst, browser, groesse, angemeldet=True, pfad="/#/ueberblick") as s:
        verweis = s.locator("a.beleg").first
        await verweis.wait_for()
        assert await verweis.get_attribute("href") == f"#/unterhaltung/{lang.u}/nachricht/{lang.alt}"
        await verweis.click()
        await markiert_und_im_fokus(s, lang.alt)
        assert await s.locator(".detail .nachricht").count() > 30  # ältere Abschnitte wurden nachgeladen
        link = s.locator(ZURUECK_UNTERHALTUNG).first
        assert await link.get_attribute("href") == "#/ueberblick"
        assert await beschriftung(link) == "‹ " + ort("web.ueberblick.titel")


@pytest.mark.parametrize("browser", BROWSER)
async def test_beleg_des_termins_springt_an_die_nachricht(dienst, lang, browser):  # AC-6, AC-7
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad=f"/#/termine/{lang.termin}") as s:
        verweis = s.locator(".beleg-block a.unterhaltung-link").first
        await verweis.wait_for()
        assert await verweis.get_attribute("href") == f"#/unterhaltung/{lang.u}/nachricht/{lang.alt}"
        await verweis.click()
        await markiert_und_im_fokus(s, lang.alt)
        await rueckweg_pruefen(s, ZURUECK_UNTERHALTUNG, f"#/termine/{lang.termin}", "web.person.zurueck_termin")
        await termin_offen(s)


@pytest.mark.parametrize("browser", BROWSER)
async def test_unbekannte_nachricht_oeffnet_die_unterhaltung_ohne_fehler(dienst, lang, browser):  # AC-6
    async with seite(dienst, browser, RECHNER, angemeldet=True, pfad=f"/#/unterhaltung/{lang.u}/nachricht/987654321") as s:
        await unterhaltung_offen(s)
        await s.wait_for_function("() => document.querySelectorAll('.detail .nachricht').length > 0")
        assert await s.locator(".nachricht.markiert").count() == 0
        assert t("web.fehler") not in await s.locator("main").inner_text()
        assert await s.locator(ZURUECK_UNTERHALTUNG).first.get_attribute("href") == "#/eingang"


# ---- AC-7: Kontrast hell und dunkel mit Hervorhebung ------------------------------------------------------------

@pytest.mark.parametrize("browser", BROWSER)
@pytest.mark.parametrize("farben", ["light", "dark"])
async def test_hervorhebung_barrierefrei_und_masse(dienst, lang, browser, farben):  # AC-7
    for groesse in (HANDY, RECHNER):
        async with seite(dienst, browser, groesse, angemeldet=True, farben=farben,
                         pfad=f"/#/unterhaltung/{lang.u}/nachricht/{lang.alt}") as s:
            await s.locator(f'.detail .nachricht.markiert[data-id="{lang.alt}"]').wait_for()
            assert not await s.evaluate("() => document.documentElement.scrollWidth > document.documentElement.clientWidth")
            ergebnis = await axe_modul.Axe().run(s)
            assert not [(v["id"], v["help"]) for v in ergebnis.response["violations"]], (browser, farben, groesse)


# ---- AC-8: Textkatalog ------------------------------------------------------------------------------------------

def test_textkatalog_kennt_den_rueckweg_zur_person():  # AC-8
    assert texte.text("de", "web.rueckweg.person") == "Person"
    assert texte.text("en", "web.rueckweg.person") == "Person"
