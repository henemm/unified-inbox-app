"""„Braucht dich“ nach einer Regel für Liste und Unterhaltung (Issue #750): Eine geltende Bewertung, die die neueste Nachricht kannte,
entscheidet (mit `antwort` nur `am_zug = du`, sonst die Einschätzung); die feste Regel „wartet auf dich“ gilt nur ohne sie.
Alle Daten sind erfunden (tests/beispiel.py).
"""
import json

import pytest

from test_oberflaeche import BROWSER, HANDY, dienst, seite, t  # noqa: F401 – dienst ist eine Fixture
from test_oberflaeche_eingang import eingang, monat  # noqa: F401 – monat ist eine Fixture
from test_oberflaeche_inbox_zeile import liste, zeile_zu
from test_oberflaeche_ordnung import ANTWORT, bewerten
from test_oberflaeche_vorrat import huelle_bereit, ueberschrift_da, vorrat_gefuellt

# (Name, Einschätzung oder None, am_zug oder None, veraltet, braucht dich)
FAELLE = [("niemand", "antwort_auf_dich", "niemand", False, False), ("andere", "wartet_auf_dich", "andere", False, False),
          ("du", "antwort_auf_dich", "du", False, True), ("kenntnis", "zur_kenntnis", None, False, False),
          ("bitte", "wartet_auf_dich", None, False, True), ("ohne", None, None, False, True),
          ("veraltet", "antwort_auf_dich", "niemand", True, True)]
# (Name, Tage alt bei offen_tage = 10, Einschätzung oder None, braucht dich): Altersgrenze der Frage-Regel (#754)
ALTER = [("knapp_darunter", 9, None, True), ("knapp_darueber", 11, None, False),
         ("darueber_bewertet", 11, "wartet_auf_dich", True), ("darunter_bewertet", 9, "zur_kenntnis", False)]
MARKE = "#inhalt .marke-braucht, .marke-braucht"
HINWEIS = ".hinweis[data-hinweis='braucht_dich'], .karte-zeichen .bereich[data-bereich='braucht_dich']"


def wartende(speicher) -> int:
    """Eine Unterhaltung, die nach fester Regel auf dich wartet und die Claude sehen darf."""
    sichtbar = {u["id"] for u in speicher.unterhaltungen(anzahl=200, fuer_claude=True)["unterhaltungen"]}
    return next(u["id"] for u in speicher.bereiche(anzahl=200)["wartet"]["unterhaltungen"] if u["id"] in sichtbar)


def vorbereiten(speicher, einschaetzung, am_zug, veraltet) -> int:
    nummer = wartende(speicher)
    if einschaetzung:
        b = bewerten(speicher, nummer, einschaetzung)
        if am_zug:  # die Beispielpost hat nicht überall eine eigene Mail davor, also direkt gesetzt
            speicher.db.execute("UPDATE bewertungen SET antwort = ? WHERE id = ?", (json.dumps({**ANTWORT, "am_zug": am_zug}), b["id"]))
        if veraltet:
            speicher.db.execute("UPDATE bewertungen SET bis_nachricht = 0 WHERE id = ?", (b["id"],))
    return nummer


async def kopf_braucht(s, nummer) -> bool:
    await s.evaluate("(z) => { location.hash = z; }", f"#/unterhaltung/{nummer}")
    await s.wait_for_selector(".kopf-zeile h1")
    await s.wait_for_timeout(300)
    return await s.locator(".marke-braucht").count() > 0


async def in_wartet_liste(s, nummer) -> bool:
    await s.evaluate("() => { location.hash = '#/eingang/wartet'; }")
    await s.wait_for_selector(".geteilt[data-vorfilter='wartet'] ul.eingang")
    await s.wait_for_timeout(800)
    return await s.locator(f".geteilt[data-vorfilter='wartet'] ul.eingang a[href='#/unterhaltung/{nummer}']").count() > 0


@pytest.mark.parametrize("browser", BROWSER)
@pytest.mark.parametrize("fall,einschaetzung,am_zug,veraltet,braucht", FAELLE, ids=[f[0] for f in FAELLE])
async def test_liste_und_kopf_sind_einig(dienst, monat, browser, fall, einschaetzung, am_zug, veraltet, braucht):
    speicher, _ = monat
    nummer = vorbereiten(speicher, einschaetzung, am_zug, veraltet)
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad="/#/eingang") as s:
        await liste(s)
        assert (await zeile_zu(s, nummer).locator(HINWEIS).count() > 0) == braucht, fall
        assert await kopf_braucht(s, nummer) == braucht, fall
        assert await in_wartet_liste(s, nummer) == braucht, fall  # #754: die Liste der Wartenden nach derselben Regel


@pytest.mark.parametrize("browser", BROWSER)
@pytest.mark.parametrize("fall,einschaetzung,am_zug,braucht", [("ohne", None, None, True), ("niemand", "antwort_auf_dich", "niemand", False)],
                         ids=["ohne", "niemand"])
async def test_ohne_netz_dieselbe_regel(dienst, monat, browser, fall, einschaetzung, am_zug, braucht):
    speicher, _ = monat
    nummer = vorbereiten(speicher, einschaetzung, am_zug, False)
    async with seite(dienst, browser, HANDY, angemeldet=True) as s:
        await vorrat_gefuellt(s)
        await huelle_bereit(s)
        await s.context.set_offline(True)
        await s.reload()
        await ueberschrift_da(s)
        await s.evaluate("() => { location.hash = '#/eingang'; }")
        await liste(s)
        assert (await zeile_zu(s, nummer).locator(HINWEIS).count() > 0) == braucht, fall
        assert await kopf_braucht(s, nummer) == braucht, fall
        assert await in_wartet_liste(s, nummer) == braucht, fall


def test_kopf_und_vorrat_tragen_die_regel_des_eingangs(monat):
    from inbox import vorrat
    speicher, _ = monat
    b = speicher.bereiche(anzahl=200)
    wartet = {u["id"] for u in b["wartet"]["unterhaltungen"]}
    andere = {u["id"] for u in b["persoenlich_neu"]["unterhaltungen"]}
    assert wartet and andere
    assert all(speicher.unterhaltung(n)["wartet_auf_dich"] for n in wartet)
    assert not any(speicher.unterhaltung(n)["wartet_auf_dich"] for n in andere)
    assert "wartet_auf_dich" not in speicher.unterhaltung(next(iter(wartet)), fuer_claude=True)
    for u in vorrat.schnappschuss(speicher)["unterhaltungen"]:  # auch die nur zum Öffnen mitgeführten eines Verlaufs
        assert u["wartet_auf_dich"] == speicher.unterhaltung(u["id"])["wartet_auf_dich"] or not u.get("im_verlauf")


@pytest.mark.parametrize("browser", BROWSER)
@pytest.mark.parametrize("fall,tage,einschaetzung,braucht", ALTER, ids=[f[0] for f in ALTER])
async def test_alte_frage_online_und_ohne_netz(dienst, monat, browser, fall, tage, einschaetzung, braucht):
    """#754: Die Altersgrenze (`offen_tage` des Dienstes) gilt in der Oberfläche auch ohne Netz, ohne eigene Zahl dort."""
    from test_wartet_regel import frage_vorbereiten
    speicher, _ = monat
    nummer = frage_vorbereiten(speicher, "gruppe", tage, einschaetzung)
    async with seite(dienst, browser, HANDY, angemeldet=True) as s:
        await vorrat_gefuellt(s)
        await huelle_bereit(s)
        for offline in (False, True):
            await s.context.set_offline(offline)
            await s.reload()
            await ueberschrift_da(s)
            await s.evaluate("() => { location.hash = '#/eingang'; }")
            await liste(s)
            assert (await zeile_zu(s, nummer).locator(HINWEIS).count() > 0) == braucht, (fall, offline)
            assert await kopf_braucht(s, nummer) == braucht, (fall, offline)
            assert await in_wartet_liste(s, nummer) == braucht, (fall, offline)
