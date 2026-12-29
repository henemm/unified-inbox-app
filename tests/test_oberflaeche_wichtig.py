"""Handgriff „Wichtig“ im Eingang (docs/specs/fast/handgriff-wichtig-eingang.md, #207, AC-5 bis AC-10) im echten
Browser, in Rechner- und Handybreite: Leiste, Taste W, Marke und grüne Kante, Rückgängig, Fehlerfall, Texte und
Bedienung per Tastatur. Alle Daten sind erfunden."""
import json
import re
import time
from pathlib import Path

import pytest

from inbox import texte
from leistenknopf import knopf_texte as texte_der_knoepfe, leistenknopf
from test_oberflaeche import BROWSER, HANDY, RECHNER, axe_modul, dienst, seite, t  # noqa: F401 – dienst ist eine Fixture
from test_oberflaeche_eingang import eingang, hrefs, monat, name, von, warten_auf_hrefs  # noqa: F401 – monat ist eine Fixture
from test_oberflaeche_handgriffe import HINWEIS, arten, meldung_mit_einem, mitschnitt, oeffnen, rueckgaengig, zeile

NEUE_TEXTE = {
    "web.handgriff.wichtig": ("Wichtig", "Important"),
    "web.handgriff.nicht_mehr_wichtig": ("Nicht mehr wichtig", "No longer important"),
    "web.handgriff.hinweis_wichtig": ("Wichtig · {name} steht künftig oben", "Important · {name} stays at the top"),
    "web.handgriff.taste_w": ("W – Wichtig", "W – Important"),
    "web.eingang.marke_wichtig": ("wichtig", "important"),
}
LISTEN = ".bereiche > ul.eingang"
WARTET = LISTEN + ":nth-of-type(1)"  # der erste Bereich der Übersicht: „Wartet auf dich“

KANTE = """(id) => {
  const a = document.querySelector('.bereiche li[data-unterhaltung="' + id + '"] a.zeile');
  const probe = document.createElement('span');
  probe.style.color = 'var(--ac)';
  document.body.append(probe);
  const ac = getComputedStyle(probe).color;
  probe.remove();
  const st = getComputedStyle(a);
  return { farbe: st.borderLeftColor, breite: parseFloat(st.borderLeftWidth), ac };
}"""


def ziel(speicher) -> dict:
    """Eine wartende Direktunterhaltung, nicht die oberste, deren Absender sonst nirgends schreibt."""
    alle = speicher.unterhaltungen(anzahl=200)["unterhaltungen"]
    for u in speicher.bereiche(anzahl=20)["wartet"]["unterhaltungen"][1:]:
        andere = [b for b in u["beteiligte"] if not b["eigen"]]
        if u["art"] != "direkt" or len(andere) != 1:
            continue
        if sum(1 for x in alle if any((b["art"], b["wert"]) == von(u) for b in x["beteiligte"] if not b["eigen"])) == 1:
            return u
    pytest.fail("Der Beispielmonat hat keine passende wartende Unterhaltung")


def hinweis_wichtig(u) -> str:
    return texte.text("de", "web.handgriff.hinweis_wichtig", name=name(u))


def marke(s, u):
    """Seit #550 ohne Wort: eine wichtige Person trägt die grüne Kante (Klasse `wichtig` an der Zeile)."""
    return s.locator(f'.bereiche li.wichtig[data-unterhaltung="{u["id"]}"]')


async def oben(s, u):
    """Wartet, bis die Zeile die erste ihres Bereichs ist."""
    await s.wait_for_function("([sel, id]) => document.querySelector(sel + ' > li')?.dataset.unterhaltung === id",
                              arg=[WARTET, str(u["id"])])


def leiste(s):
    return s.locator(".detail .handgriffe")


def knopf(s, schluessel):
    return leistenknopf(leiste(s), t(schluessel))


async def knopf_texte(s) -> list[str]:
    offen = {t(k) for k in ("web.unterhaltung.abhaken", "web.unterhaltung.wieder_offen", "web.unterhaltung.warten", "web.unterhaltung.nicht_mehr_warten")}
    return [x for x in await texte_der_knoepfe(leiste(s)) if x not in offen]  # diese vier gehören nicht zu den Handgriffen


def geltend(speicher) -> list[dict]:
    return speicher.handgriffe(art="wichtig")["handgriffe"]


# ---- AC-5: Leiste ---------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("browser", BROWSER)
@pytest.mark.parametrize("groesse", [HANDY, RECHNER])
async def test_leiste_mit_wichtig_und_nicht_mehr_wichtig(dienst, monat, browser, groesse):  # AC-5, AC-9
    speicher, _ = monat
    u, meldung = ziel(speicher), meldung_mit_einem(speicher)
    async with seite(dienst, browser, groesse, angemeldet=True, pfad="/#/eingang") as s:
        anfragen = mitschnitt(s)
        await oeffnen(s, meldung["id"])
        await knopf(s, "web.handgriff.erledigt").wait_for()
        assert await knopf_texte(s) == [t("web.handgriff.erledigt"), t("web.handgriff.spaeter"), t("web.handgriff.wichtig"),
                                        t("web.handgriff.doch_persoenlich")]
        await oeffnen(s, u["id"])
        await knopf(s, "web.handgriff.erledigt").wait_for()
        assert await knopf_texte(s) == [t("web.handgriff.erledigt"), t("web.handgriff.spaeter"), t("web.handgriff.wichtig"),
                                        t("web.handgriff.nicht_persoenlich")]
        await knopf(s, "web.handgriff.wichtig").click()
        await s.locator(HINWEIS).get_by_text(hinweis_wichtig(u)).wait_for()
        assert await rueckgaengig(s).is_visible()
        assert arten(anfragen) == ["wichtig"] and anfragen[0][0] == f"/api/unterhaltungen/{u['id']}/handgriff"
        assert speicher.unterhaltung(u["id"])["wichtig"] is True
        await knopf(s, "web.handgriff.nicht_mehr_wichtig").wait_for()  # die Person ist jetzt wichtig
        assert await knopf_texte(s) == [t("web.handgriff.erledigt"), t("web.handgriff.spaeter"), t("web.handgriff.nicht_mehr_wichtig"),
                                        t("web.handgriff.nicht_persoenlich")]
        await rueckgaengig(s).click()
        await knopf(s, "web.handgriff.wichtig").wait_for()
        assert speicher.unterhaltung(u["id"])["wichtig"] is False and geltend(speicher) == []
        # „Nicht mehr wichtig“ wirkt über Rückgängig des geltenden Eintrags.
        await knopf(s, "web.handgriff.wichtig").click()
        await knopf(s, "web.handgriff.nicht_mehr_wichtig").click()
        await knopf(s, "web.handgriff.wichtig").wait_for()
        assert speicher.unterhaltung(u["id"])["wichtig"] is False and geltend(speicher) == []
        letzter = speicher.handgriffe(art="wichtig", zurueckgenommene=True)["handgriffe"][0]
        assert anfragen[-1][0] == f"/api/handgriffe/{letzter['id']}/zurueck"


@pytest.mark.parametrize("browser", ["chromium"])
async def test_hinweis_wichtig_verschwindet_nach_acht_sekunden(dienst, monat, browser):  # AC-5
    speicher, _ = monat
    u = ziel(speicher)
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad="/#/eingang") as s:
        anfragen = mitschnitt(s)
        await oeffnen(s, u["id"])
        await knopf(s, "web.handgriff.wichtig").click()
        await rueckgaengig(s).wait_for()
        beginn = time.monotonic()
        await s.wait_for_function("(sel) => !document.querySelector(sel).textContent.trim()", arg=HINWEIS, timeout=12000)
        assert 7.0 < time.monotonic() - beginn < 11
        await s.keyboard.press("z")  # nach Ablauf wirkt auch Z nicht mehr
        await s.wait_for_timeout(300)
        assert [p for p, _ in anfragen if p.endswith("/zurueck")] == []
        assert speicher.unterhaltung(u["id"])["wichtig"] is True


# ---- AC-6, AC-7: Taste W, Marke, Kante, Sprung nach oben und zurück -----------------------------------------------

@pytest.mark.parametrize("browser", BROWSER)
async def test_taste_w_in_der_liste(dienst, monat, browser):  # AC-6, AC-7, AC-9
    speicher, _ = monat
    u = ziel(speicher)
    async with seite(dienst, browser, RECHNER, angemeldet=True, pfad="/#/eingang") as s:
        anfragen = mitschnitt(s)
        await eingang(s)
        vorher = await hrefs(s, LISTEN)
        assert vorher.index(f"#/unterhaltung/{u['id']}") > 0 and await marke(s, u).count() == 0
        await s.evaluate("window.ohneNeuladen = 1")
        await zeile(s, u).locator("a.zeile").focus()
        await s.keyboard.press("w")
        await s.locator(HINWEIS).get_by_text(hinweis_wichtig(u)).wait_for()
        await oben(s, u)
        await marke(s, u).wait_for()
        assert arten(anfragen) == ["wichtig"] and speicher.unterhaltung(u["id"])["wichtig"] is True
        assert await s.evaluate("window.ohneNeuladen") == 1  # ohne Neuladen der Seite
        await s.keyboard.press("z")
        await warten_auf_hrefs(s, vorher)  # zurück an ihren Platz
        assert await marke(s, u).count() == 0 and speicher.unterhaltung(u["id"])["wichtig"] is False
        # S öffnet das Blatt „Später“ (#213), Esc schließt es ohne Aufruf; W nicht in Eingabefeldern.
        vorher_anfragen = len(anfragen)
        await zeile(s, u).locator("a.zeile").focus()
        await s.keyboard.press("s")
        blatt = s.get_by_role("dialog", name=texte.text("de", "web.spaeter.titel", name=name(u)))
        await blatt.wait_for()
        await s.keyboard.press("Escape")
        await blatt.wait_for(state="hidden")
        await s.evaluate("() => { document.querySelector('.eingang-seite .filter').hidden = false; }")  # #550: der Filter steht hinter dem Knopf
        await s.get_by_label(t("web.eingang.alle_kanaele")).focus()
        await s.keyboard.press("w")
        await s.wait_for_timeout(300)
        assert len(anfragen) == vorher_anfragen and speicher.unterhaltung(u["id"])["wichtig"] is False
        # Die Hilfe nennt die Taste W.
        await s.locator(".bereiche a.zeile").first.focus()
        await s.keyboard.press("?")
        hilfe = s.get_by_role("dialog", name=t("web.handgriff.tasten"))
        await hilfe.wait_for()
        assert t("web.handgriff.taste_w") in await hilfe.inner_text()
        await s.keyboard.press("Escape")
        await hilfe.wait_for(state="hidden")
        assert arten(anfragen) == ["wichtig"]


@pytest.mark.parametrize("browser", BROWSER)
async def test_blatt_schliessen_holt_den_fokus_nicht_aus_einem_feld(dienst, monat, browser):  # #276
    speicher, _ = monat
    u = ziel(speicher)
    async with seite(dienst, browser, RECHNER, angemeldet=True, pfad="/#/eingang") as s:
        anfragen = mitschnitt(s)
        await eingang(s)
        await zeile(s, u).locator("a.zeile").focus()
        await s.keyboard.press("s")
        await s.get_by_role("dialog", name=texte.text("de", "web.spaeter.titel", name=name(u))).wait_for()
        # „close“ kommt erst nach dem Schließen: wer dazwischen ein Feld fokussiert, behält den Fokus (und W bleibt wirkungslos).
        geblieben = await s.evaluate("""async (label) => {
            document.querySelector('.eingang-seite .filter').hidden = false;  // #550: der Filter steht hinter dem Knopf
            document.querySelector('dialog[open]').close();
            const feld = [...document.querySelectorAll('select')].find((x) => x.labels?.[0]?.textContent.includes(label)
              || x.getAttribute('aria-label') === label);
            feld.focus();
            await new Promise((r) => setTimeout(r, 50));
            return document.activeElement === feld;
        }""", t("web.eingang.alle_kanaele"))
        assert geblieben
        await s.keyboard.press("w")
        await s.wait_for_timeout(200)
        assert arten(anfragen) == [] and speicher.unterhaltung(u["id"])["wichtig"] is False


@pytest.mark.parametrize("browser", BROWSER)
async def test_taste_w_auf_die_offene_unterhaltung(dienst, monat, browser):  # AC-6 (am Handy ohne Liste)
    speicher, _ = monat
    u = ziel(speicher)
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad="/#/eingang") as s:
        anfragen = mitschnitt(s)
        await oeffnen(s, u["id"])
        await s.keyboard.press("w")
        await s.locator(HINWEIS).get_by_text(hinweis_wichtig(u)).wait_for()
        assert anfragen[0][0] == f"/api/unterhaltungen/{u['id']}/handgriff" and arten(anfragen) == ["wichtig"]
        await knopf(s, "web.handgriff.nicht_mehr_wichtig").wait_for()
        await s.keyboard.press("z")
        await knopf(s, "web.handgriff.wichtig").wait_for()
        assert speicher.unterhaltung(u["id"])["wichtig"] is False


@pytest.mark.parametrize("browser", BROWSER)
async def test_leiste_ohne_maus(dienst, monat, browser):  # AC-9, AC-10 (Fokus auf Knöpfen)
    speicher, _ = monat
    u = ziel(speicher)
    async with seite(dienst, browser, RECHNER, angemeldet=True, pfad="/#/eingang") as s:
        await oeffnen(s, u["id"])
        await knopf(s, "web.handgriff.wichtig").focus()
        await s.keyboard.press("Enter")
        await s.locator(HINWEIS).get_by_text(hinweis_wichtig(u)).wait_for()
        await knopf(s, "web.handgriff.nicht_mehr_wichtig").wait_for()
        # Hinter ⋯ schließt das Menü nach dem Tipp und der Fokus geht zurück auf ⋯ (Design Schritt 5, #527).
        fokus_auf_mehr = "() => document.activeElement?.matches('.detail .handgriffe details.mehr > summary')"
        await s.wait_for_function(fokus_auf_mehr)
        assert speicher.unterhaltung(u["id"])["wichtig"] is True
        await knopf(s, "web.handgriff.nicht_mehr_wichtig").focus()
        await s.keyboard.press("Enter")
        await knopf(s, "web.handgriff.wichtig").wait_for()
        await s.wait_for_function(fokus_auf_mehr)
        assert speicher.unterhaltung(u["id"])["wichtig"] is False


@pytest.mark.parametrize("browser", BROWSER)
@pytest.mark.parametrize("groesse", [HANDY, RECHNER])
@pytest.mark.parametrize("farben", ["light", "dark"])
async def test_marke_und_gruene_kante(dienst, monat, browser, groesse, farben):  # AC-7
    speicher, _ = monat
    u = ziel(speicher)
    erste = speicher.bereiche(anzahl=20)["wartet"]["unterhaltungen"][0]
    speicher.handgriff("wichtig", u["id"])  # künftige Abrufe zeigen sie oben
    async with seite(dienst, browser, groesse, angemeldet=True, farben=farben, pfad="/#/eingang") as s:
        await eingang(s)
        await oben(s, u)
        await marke(s, u).wait_for()
        assert await marke(s, u).is_visible()  # die Zeile trägt die Kante (#550: ohne Wort)
        kante = await s.evaluate(KANTE, u["id"])
        assert kante["farbe"] == kante["ac"] and kante["breite"] >= 3, kante  # grüne Kante in der App-Farbe
        sonst = await s.evaluate(KANTE, erste["id"])
        assert await marke(s, erste).count() == 0
        assert not (sonst["farbe"] == sonst["ac"] and sonst["breite"] >= 3), sonst
        verstoesse = [(v["id"], v["help"]) for v in (await axe_modul.Axe().run(s)).response["violations"]]
        assert not verstoesse, verstoesse


# ---- AC-8: Fehler am Ort, kein Hinweis ------------------------------------------------------------------------------

@pytest.mark.parametrize("browser", BROWSER)
@pytest.mark.parametrize("groesse", [HANDY, RECHNER])
async def test_fehler_bei_wichtig_bleibt_am_ort(dienst, monat, browser, groesse):  # AC-8
    speicher, _ = monat
    u = ziel(speicher)
    meldung = texte.text("de", "fehler.handgriff_ohne_absender")
    async with seite(dienst, browser, groesse, angemeldet=True, pfad="/#/eingang", worker=False) as s:
        await eingang(s)
        vorher = await hrefs(s, LISTEN)
        # 4xx: der Dienst nennt den Grund aus dem Katalog; die Zeile bleibt, wo sie war.
        await s.route("**/api/unterhaltungen/*/handgriff", lambda r: r.fulfill(
            status=400, content_type="application/json",
            body=json.dumps({"fehler": "handgriff_ohne_absender", "meldung": meldung})))
        await zeile(s, u).locator("a.zeile").focus()
        await s.keyboard.press("w")
        await zeile(s, u).locator(".ortzeile.fehler").wait_for()
        assert meldung in await zeile(s, u).locator(".ortzeile").inner_text()
        assert await hrefs(s, LISTEN) == vorher and await marke(s, u).count() == 0
        assert await rueckgaengig(s).count() == 0
        # Netz weg: in der Leiste die allgemeine Fehlermeldung, kein Rückgängig, „Wichtig“ bleibt.
        await s.unroute("**/api/unterhaltungen/*/handgriff")
        await s.route("**/api/unterhaltungen/*/handgriff", lambda r: r.abort())
        await oeffnen(s, u["id"])
        await knopf(s, "web.handgriff.wichtig").click()
        await s.locator(".detail .handgriffe .ortzeile.fehler").wait_for()
        assert t("web.fehler") in await s.locator(".detail .handgriffe .ortzeile.fehler").inner_text()
        assert await rueckgaengig(s).count() == 0 and await knopf(s, "web.handgriff.wichtig").count() == 1
        assert await knopf(s, "web.handgriff.nicht_mehr_wichtig").count() == 0
        assert speicher.unterhaltung(u["id"])["wichtig"] is False and geltend(speicher) == []


# ---- AC-9: Texte nur im Katalog, Deutsch und Englisch ---------------------------------------------------------------

def test_texte_wichtig_in_deutsch_und_englisch():  # AC-9, AC-10
    app = re.sub(r"^\s*//.*$", "", (Path(texte.__file__).parent / "oberflaeche" / "app.js").read_text(encoding="utf-8"), flags=re.M)
    for schluessel, (de, en) in NEUE_TEXTE.items():
        assert (texte.KATALOGE["de"].get(schluessel), texte.KATALOGE["en"].get(schluessel)) == (de, en), schluessel
        assert sorted(re.findall(r"\{(\w+)\}", de)) == sorted(re.findall(r"\{(\w+)\}", en)), schluessel
        assert en not in app, schluessel
        if de != "wichtig":  # „wichtig“ ist zugleich der Name des Handgriffs im Code
            assert de not in app, schluessel
    assert texte.text("en", "web.handgriff.hinweis_wichtig", name="Ida Sommer") == "Important · Ida Sommer stays at the top"
    assert texte.text("de", "web.handgriff.hinweis_wichtig", name="Ida Sommer") == "Wichtig · Ida Sommer steht künftig oben"
