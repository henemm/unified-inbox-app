"""Die Seiten „Personen“ und „Person“ im echten Browser (Paket 4d, Issue #14). Alle Daten sind erfunden."""
from datetime import date, timedelta

import pytest

import beispiel
from inbox import texte
from test_oberflaeche import BROWSER, HANDY, RECHNER, axe_modul, dienst, seite, t  # noqa: F401 – dienst ist eine Fixture


@pytest.fixture
def monat(speicher):
    tag = date.today() - timedelta(days=27)
    nummern = beispiel.anlegen(speicher, (tag - timedelta(days=tag.weekday())).isoformat())
    erste, zweite = nummern["personen"]["Ida Sommer"], nummern["personen"]["Wolfgang Sommer"]
    for e in nummern["ergebnisse"]:  # ein offener Vorschlag mit einem Beleg, den Claude sehen darf
        try:
            speicher.zusammenfuehren_vorschlagen(erste, zweite, {"belege": [e["nachricht"]]})
            break
        except Exception:  # noqa: BLE001
            continue
    assert speicher.vorschlaege()
    for v in speicher.vorschlaege(fuer_claude=True):  # #388: die Seite zeigt nur, was Claude beurteilt hat und im Zweifel ist
        speicher.vorschlag_beurteilen(v["id"], "zweifel", "Es fehlt ein Beleg.", [])
    return speicher, nummern


ZEILEN = "ul.personenliste > li"
ZUORDNUNGEN = "/#/personen/zuordnungen"  # #636: Fragen, Zusammengeführtes und „verschieden“ in eigener Ansicht


def paare(speicher) -> int:
    """Offene Vorschläge je Paar von Personen: Entschieden wird je Paar, die Seite zeigt je Paar eine Karte."""
    return len({tuple(sorted(p["id"] for p in v["personen"])) for v in speicher.vorschlaege(nur_beurteilte=True)})


async def personen(s):
    await s.wait_for_selector(ZEILEN)


@pytest.mark.parametrize("browser", BROWSER)
async def test_liste_vorschlag_und_suche(dienst, monat, browser):
    speicher, _ = monat
    erwartet = [p["name"] for p in speicher.personen_liste()]
    async with seite(dienst, browser, angemeldet=True, pfad="/#/personen") as s:
        await personen(s)
        assert [await z.locator("b").inner_text() for z in await s.locator(ZEILEN).all()] == erwartet
        offen = paare(speicher)
        assert offen >= 1 and await s.locator(".karte").count() == 0  # #636: keine Fragekarte mehr auf People
        await s.get_by_placeholder(t("web.personen.suchen")).fill("falkner-gibt-es-nicht")
        await s.wait_for_selector(".leer:not([hidden])")
        await s.get_by_placeholder(t("web.personen.suchen")).fill("albrecht")
        await s.wait_for_function("() => document.querySelectorAll('ul.personenliste > li').length === 1")
        assert "Jonas Albrecht" in await s.locator(ZEILEN).inner_text()


@pytest.mark.parametrize("browser", BROWSER)
@pytest.mark.parametrize("entscheidung,stand", [("ja", "angenommen"), ("nein", "verworfen")])
async def test_vorschlag_entscheiden(dienst, monat, browser, entscheidung, stand):
    speicher, _ = monat
    vorher, offen = len(speicher.personen_liste()), paare(speicher)
    async with seite(dienst, browser, angemeldet=True, pfad=ZUORDNUNGEN) as s:
        await s.wait_for_selector(".vorschlaege .karte")
        knopf = s.locator(".vorschlaege .knopf.haupt") if entscheidung == "ja" else s.get_by_role("button", name=t("web.personen.nein"))
        await knopf.first.click()  # „Ja“ heißt seit #415 „N Adressen zusammenführen“
        await s.wait_for_function("(n) => document.querySelectorAll('.vorschlaege .karte').length < n", arg=offen)
        assert paare(speicher) < offen
        assert len(speicher.personen_liste()) == (vorher - 1 if stand == "angenommen" else vorher)
        await s.get_by_role("link", name="‹ " + t("web.nav.personen")).click()  # zurück zu People: die Liste zeigt den neuen Stand
        await s.wait_for_function("(n) => document.querySelectorAll('ul.personenliste > li').length === n", arg=len(speicher.personen_liste()))


@pytest.mark.parametrize("browser", BROWSER)
async def test_person_zeigt_alles_und_schaltet_nicht_fuer_claude(dienst, monat, browser):
    speicher, nummern = monat
    pid = nummern["personen"]["Jonas Albrecht"]
    async with seite(dienst, browser, angemeldet=True, pfad="/#/personen") as s:
        await personen(s)
        await s.get_by_role("link", name="Jonas Albrecht").click()
        await s.get_by_role("heading", level=1, name="Jonas Albrecht").wait_for()
        assert s.url.endswith(f"#/personen/{pid}")
        text = await s.locator("main").inner_text()
        for k in speicher.person(pid)["kennungen"]:
            assert k["wert"] in text
        assert t("web.person.kontakt") in text and "Zuletzt" in text
        schalter = s.get_by_role("switch", name=t("web.person.nicht_fuer_claude"))
        assert await schalter.get_attribute("aria-checked") == "false"
        await schalter.click()
        await s.wait_for_selector('[role="switch"][aria-checked="true"]')
        assert speicher.person(pid)["nicht_fuer_claude"] is True
        await s.get_by_role("link", name="‹ " + t("web.person.zurueck")).click()
        await personen(s)


@pytest.mark.parametrize("browser", BROWSER)
async def test_abtrennen_und_rueckgaengig(dienst, monat, browser):  # #415, Entwurf B
    speicher, nummern = monat
    pid = nummern["personen"]["Jonas Albrecht"]
    vorher = speicher.person(pid)
    async with seite(dienst, browser, angemeldet=True, pfad=f"/#/personen/{pid}") as s:
        await s.get_by_role("heading", level=1, name="Jonas Albrecht").wait_for()
        await s.get_by_text(t("web.person.abtrennen_satz")).wait_for()
        await s.get_by_role("button", name=t("web.person.abtrennen") + ": LinkedIn " + beispiel.JONAS_LINKEDIN).click()
        hinweis = s.locator(".handgriff-hinweis")
        await hinweis.get_by_text(texte.text("de", "web.person.abgetrennt", adresse=beispiel.JONAS_LINKEDIN)).wait_for()
        assert await s.locator(".kennung").count() == len(vorher["kennungen"]) - 1
        assert len(speicher.person(pid)["kennungen"]) == len(vorher["kennungen"]) - 1
        await hinweis.get_by_role("button", name=t("web.handgriff.rueckgaengig")).click()
        await s.wait_for_function("(n) => document.querySelectorAll('.kennung').length === n", arg=len(vorher["kennungen"]))
        await s.wait_for_function("() => !document.querySelector('.handgriff-hinweis').textContent")
        assert speicher.person(pid)["kennungen"] == vorher["kennungen"]


@pytest.mark.parametrize("browser", BROWSER)
async def test_vergessen_abbrechen_aendert_nichts_dann_endgueltig(dienst, monat, browser):
    speicher, nummern = monat
    pid = nummern["personen"]["Ida Sommer"]
    nachrichten = speicher.db.execute("SELECT COUNT(*) FROM nachrichten").fetchone()[0]
    async with seite(dienst, browser, angemeldet=True, pfad=f"/#/personen/{pid}") as s:
        await s.get_by_role("heading", level=1, name="Ida Sommer").wait_for()
        await s.get_by_role("button", name=t("web.person.vergessen")).click()
        frage = s.get_by_role("alertdialog")
        assert (await frage.inner_text()).startswith(texte.text("de", "web.person.vergessen_frage", name="Ida Sommer"))
        await frage.get_by_role("button", name=t("web.person.vergessen_nein")).click()
        await s.get_by_role("button", name=t("web.person.vergessen")).wait_for()
        assert speicher.person(pid)["name"] == "Ida Sommer"
        await s.get_by_role("button", name=t("web.person.vergessen")).click()
        await s.get_by_role("button", name=t("web.person.vergessen_ja")).click()
        await personen(s)
        assert pid not in {p["id"] for p in speicher.personen()}
        assert speicher.db.execute("SELECT COUNT(*) FROM nachrichten").fetchone()[0] == nachrichten


@pytest.mark.parametrize("browser", BROWSER)
async def test_text_aus_namen_bleibt_text(dienst, monat, browser):
    speicher, nummern = monat
    pid = nummern["personen"]["Ida Sommer"]
    speicher.person_aendern(pid, {"name": "<img src=x onerror=alert(1)> Ida", "notiz": "<b>fett</b>"})
    async with seite(dienst, browser, angemeldet=True, pfad=f"/#/personen/{pid}") as s:
        await s.get_by_role("heading", level=1).wait_for()
        assert await s.locator("main img, main b:has-text('fett')").count() == 0
        assert "<b>fett</b>" in await s.locator("main").inner_text()


SEITEN = ("/#/personen", ZUORDNUNGEN, "/#/personen/{id}")


@pytest.mark.parametrize("browser", BROWSER)
@pytest.mark.parametrize("seite_", SEITEN)
async def test_masse_und_barrierefreiheit(dienst, monat, browser, seite_):
    _, nummern = monat
    pfad = seite_.format(id=nummern["personen"]["Jonas Albrecht"])
    for groesse, farben in ((HANDY, "light"), (RECHNER, "light"), (HANDY, "dark")):
        async with seite(dienst, browser, groesse, angemeldet=True, farben=farben, pfad=pfad) as s:
            await s.wait_for_selector(ZEILEN + ", .karte")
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
async def test_trennen_nimmt_eine_zusammenfuehrung_zurueck(dienst, monat, browser):  # #361, Teil 1; Kasten nach Entwurf A
    speicher, _ = monat
    paar = next(v for v in speicher.vorschlaege() if {p["name"] for p in v["personen"]} == {"Mehmet Yilmaz"})
    pid = speicher.vorschlag_entscheiden(paar["id"], True)["person"]["id"]
    m = speicher.person(pid)["zusammengefuehrt"][0]
    async with seite(dienst, browser, angemeldet=True, pfad=f"/#/personen/{pid}") as s:
        await s.get_by_role("heading", level=1, name="Mehmet Yilmaz").wait_for()
        kasten = s.locator(".zusammen")
        tag = await s.evaluate("(iso) => new Date(iso).toLocaleDateString('de', { day: 'numeric', month: 'short' })", m["am"])
        await kasten.get_by_text(texte.text("de", "web.person.zusammen.ich", tag=tag)).wait_for()
        assert await kasten.locator(".grund").count() == 0  # der Betreiber selbst: kein „Warum“
        await kasten.get_by_role("button", name=t("web.person.trennen")).click()
        meldung = texte.text("de", "web.person.getrennt", a="Mehmet Yilmaz", b="Mehmet Yilmaz")
        await s.get_by_text(meldung).wait_for()
        await s.wait_for_function("(n) => document.querySelectorAll('.kennung').length === n", arg=len(speicher.person(pid)["kennungen"]))
        assert await s.locator(".zusammen").count() == 0
    assert speicher.person(pid)["zusammengefuehrt"] == []
    assert speicher.person(m["person"]["id"])["kennungen"]
    assert not [v for v in speicher.vorschlaege() if {p["id"] for p in v["personen"]} == {pid, m["person"]["id"]}]


@pytest.mark.parametrize("browser", BROWSER)
async def test_vom_dienst_zusammengefuehrt_liste_und_kasten(dienst, monat, browser):  # #361, Entwurf A
    speicher, _ = monat
    assert speicher.sichere_zusammenfuehren() == {"zusammengefuehrt": 1}  # Mehmet Yilmaz: die Signatur nennt die Nummer
    (z,) = speicher.zusammenfuehrungen()
    async with seite(dienst, browser, angemeldet=True, pfad=ZUORDNUNGEN) as s:
        liste = s.locator("section.zusammengefuehrt")
        await liste.get_by_role("heading", name=texte.text("de", "web.personen.zusammengefuehrt", n=1)).wait_for()
        zeile = liste.get_by_role("link", name="Mehmet Yilmaz")
        await zeile.get_by_text(t("web.personen.feste_regel")).wait_for()
        await zeile.click()
        await s.get_by_role("heading", level=1, name="Mehmet Yilmaz").wait_for()
        kasten = s.locator(".zusammen")
        tag = await s.evaluate("(iso) => new Date(iso).toLocaleDateString('de', { day: 'numeric', month: 'short' })", z["am"])
        await kasten.get_by_text(texte.text("de", "web.person.zusammen.dienst", tag=tag)).wait_for()
        await kasten.get_by_text(t("web.personen.warum") + " " + t("web.person.zusammen.grund.nennt")).wait_for()
        beleg = speicher.person(z["person"]["id"])["zusammengefuehrt"][0]["belege"][0]
        assert await kasten.locator(f'a[href="#/unterhaltung/{beleg["unterhaltung"]}"]').count() == 1
        await kasten.get_by_text(t("web.person.zusammen.satz")).wait_for()
        # Der Knopf im Kasten nennt die Kennungen, die mit der Zusammenführung kamen; jede lässt sich auch einzeln abtrennen (#415).
        dazu = speicher.person(z["person"]["id"])["zusammengefuehrt"][0]["kennungen"]
        namen = {"telefon": "Telefon", "mail": "E-Mail"}
        for k in dazu:
            assert await kasten.get_by_role("button", name=namen[k["art"]] + " " + k["wert"]).count() == 1
        assert await s.locator(".kennung button").count() == len(speicher.person(z["person"]["id"])["kennungen"])
        k = dazu[0]
        await s.locator(".kennung").get_by_role("button", name=t("web.person.abtrennen") + ": " + namen[k["art"]] + " " + k["wert"]).click()
        await s.locator(".handgriff-hinweis").get_by_text(texte.text("de", "web.person.abgetrennt", adresse=k["wert"])).wait_for()
        assert {"art": k["art"], "wert": k["wert"]} not in [{"art": x["art"], "wert": x["wert"]} for x in speicher.person(z["person"]["id"])["kennungen"]]


@pytest.mark.parametrize("browser", BROWSER)
async def test_zwei_zusammenfuehrungen_erst_die_neuere_trennen(dienst, monat, browser):  # #361: Prüfung durch Teilagenten
    speicher, _ = monat
    assert speicher.sichere_zusammenfuehren() == {"zusammengefuehrt": 1}  # Mehmet Yilmaz, automatisch
    pid = speicher.zusammenfuehrungen()[0]["person"]["id"]
    ida = next(p for p in speicher.personen_liste() if p["name"] == "Ida Sommer")["id"]
    speicher.personen_zusammenfuehren(pid, ida)  # danach eine zweite, vom Betreiber
    async with seite(dienst, browser, angemeldet=True, pfad=f"/#/personen/{pid}") as s:
        await s.get_by_role("heading", level=1, name="Mehmet Yilmaz").wait_for()
        kaesten = s.locator(".zusammen")
        await kaesten.nth(1).get_by_text(t("web.person.zusammen.erst_neuere")).wait_for()
        assert await kaesten.count() == 2
        assert await kaesten.nth(0).locator(".kopf").inner_text() != await kaesten.nth(1).locator(".kopf").inner_text()  # die neuere (von dir) oben
        assert await kaesten.nth(1).get_by_role("button").is_disabled()
        await kaesten.nth(0).get_by_role("button", name=t("web.person.trennen") + ": ").click()
        await s.wait_for_function("() => document.querySelectorAll('.zusammen').length === 1")
        assert await s.locator(".zusammen").get_by_role("button").is_enabled()


def _beleg_von(speicher, person: int) -> int:
    """Eine Nachricht, die die Person selbst geschrieben hat (Beleg für „dieselbe“)."""
    return speicher.db.execute("SELECT n.id FROM nachrichten n JOIN kennungen k ON k.id = n.absender_id WHERE k.person_id = ? ORDER BY n.id", (person,)).fetchone()[0]


@pytest.mark.parametrize("browser", BROWSER)
async def test_zweifel_karte_zeigt_claudes_grund_und_belege(dienst, monat, browser):  # #389, Entwurf A
    speicher, _ = monat
    mehmet = next(v for v in speicher.vorschlaege(nur_beurteilte=True) if v["belege"])
    speicher.vorschlag_beurteilen(mehmet["id"], "zweifel", "Gleicher Name, aber nichts Hartes.", mehmet["belege"])
    async with seite(dienst, browser, angemeldet=True, pfad=ZUORDNUNGEN) as s:
        await s.wait_for_selector(".vorschlaege .karte")
        karte = s.locator(".vorschlaege .karte", has_text="Gleicher Name, aber nichts Hartes.")
        await karte.get_by_text(texte.text("de", "web.personen.unsicher", grund="Gleicher Name, aber nichts Hartes.")).wait_for()
        assert await karte.locator(".belege a.verweis").count() == len(mehmet["belege"])
        for b in mehmet["belege_verweise"]:
            assert await karte.locator(f'.belege a[href="#/unterhaltung/{b["unterhaltung"]}"]').count() >= 1
        await karte.locator(".knopf.haupt").wait_for()  # die Entscheidung bleibt beim Betreiber


@pytest.mark.parametrize("browser", BROWSER)
async def test_verschieden_liste_zugeklappt_und_doch_dieselbe(dienst, monat, browser):  # #389
    speicher, _ = monat
    ida = next(v for v in speicher.vorschlaege(nur_beurteilte=True) if {p["name"] for p in v["personen"]} == {"Ida Sommer", "Wolfgang Sommer"})
    speicher.vorschlag_beurteilen(ida["id"], "verschieden", "Zwei Menschen, nur der Familienname gleicht sich.", [])
    assert speicher.vorschlaege(stand="verschieden")
    async with seite(dienst, browser, angemeldet=True, pfad=ZUORDNUNGEN) as s:
        # Spur für den seltenen Ausfall (#611): Schlägt ein Schritt fehl, zeigt der Fehler Zustand, Änderungen und Antworten der Seite.
        await s.evaluate("""() => {
            const z0 = performance.now(); window.__spur = [];
            new MutationObserver((ms) => { for (const m of ms) window.__spur.push(Math.round(performance.now() - z0) + ' dom ' + (m.target.className || m.target.tagName) + ' +' + m.addedNodes.length + ' -' + m.removedNodes.length); })
              .observe(document.getElementById('app'), { childList: true, subtree: true });
            document.addEventListener('click', (e) => window.__spur.push(Math.round(performance.now() - z0) + ' klick ' + (e.target.textContent || '').slice(0, 20)), true);
        }""")
        s.on("response", lambda r: s.diagnose.append(f"{r.status} {r.request.method} {r.url}") if "/api/" in r.url else None)
        try:
            liste = s.locator("section.verschieden")
            zu = liste.get_by_role("button", name=texte.text("de", "web.personen.verschieden", n=1) + " " + t("web.personen.anzeigen"))
            await zu.wait_for()
            assert await liste.locator(".karte").count() == 0  # zugeklappt: keine Karte, und der Betreiber wird nicht gefragt
            assert await s.locator(".vorschlaege .karte", has_text="Ida Sommer").count() == 0
            await zu.click()
            karte = liste.locator(".karte")
            await karte.get_by_text("Zwei Menschen, nur der Familienname gleicht sich.").wait_for()
            assert await karte.get_by_role("button", name=t("web.personen.nein")).count() == 0
            verstoesse = [(v["id"], v["help"]) for v in (await axe_modul.Axe().run(s)).response["violations"]]
            assert not verstoesse, verstoesse
            await karte.get_by_role("button", name=t("web.personen.doch")).click()
            await s.wait_for_function("() => !document.querySelector('section.verschieden .karte')")
        except Exception as fehler:
            spur = await s.evaluate("() => ({ spur: window.__spur, hash: location.hash, liste: (document.querySelector('section.verschieden') || {}).outerHTML, vorschlaege: document.querySelectorAll('.vorschlaege .karte').length })")
            raise AssertionError(f"{type(fehler).__name__}: {fehler} (#611); Spur:\n" + "\n".join(spur["spur"]) + f"\nHash {spur['hash']}\nKarten oben {spur['vorschlaege']}\nListe {spur['liste']}\nAntworten:\n" + "\n".join(s.diagnose)) from fehler
    assert not speicher.vorschlaege(stand="verschieden")
    assert len({p["id"] for p in speicher.personen_liste() if p["name"] in ("Ida Sommer", "Wolfgang Sommer")}) == 1


@pytest.mark.parametrize("browser", BROWSER)
async def test_kasten_zeigt_claudes_grundtext(dienst, monat, browser):  # #389: „Warum“ bei wer=claude
    speicher, _ = monat
    paar = next(v for v in speicher.vorschlaege(nur_beurteilte=True) if v["belege"])
    a, b = (p["id"] for p in paar["personen"])
    text = "Beide schreiben über dieselbe Lieferung."
    speicher.vorschlag_beurteilen(paar["id"], "dieselbe", text, [_beleg_von(speicher, a), _beleg_von(speicher, b)])
    (z,) = speicher.zusammenfuehrungen()
    assert z["wer"] == "claude"
    async with seite(dienst, browser, angemeldet=True, pfad=f"/#/personen/{z['person']['id']}") as s:
        kasten = s.locator(".zusammen")
        await kasten.get_by_text(t("web.personen.warum") + " " + text).wait_for()
        assert await kasten.locator(".belege a").count() == 2


LANG = "ida.sommer.sehr.lange.adresse.fuer.den.test@sehr-langer-erfundener-domainname-ohne-umbruch.beispiel.example"
BREITE = """() => ({fenster: innerWidth, dokument: document.documentElement.scrollWidth, koerper: document.body.scrollWidth,
  zu_breit: [...document.querySelectorAll('body *')].filter((e) => e.getBoundingClientRect().right > innerWidth + 1
    && !e.closest('[hidden]')).slice(0, 5).map((e) => e.tagName + '.' + e.className)})"""


@pytest.mark.parametrize("pfad", [ZUORDNUNGEN, "/#/", "/#/personen/{ida}"])
async def test_seite_wird_am_handy_nie_breiter_als_das_fenster(dienst, monat, pfad):  # #586
    """Lange Adressen in den Vorschlägen dürfen die Seite nicht verbreitern (sonst lässt sie sich seitlich verschieben)."""
    speicher, nummern = monat
    for name in ("Ida Sommer", "Wolfgang Sommer"):
        speicher.kennung_zuordnen(nummern["personen"][name], {"art": "mail", "wert": name.split()[0].lower() + "." + LANG})
    pfad = pfad.format(ida=nummern["personen"]["Ida Sommer"])
    async with seite(dienst, "chromium", HANDY, angemeldet=True, pfad=pfad) as s:
        await s.wait_for_selector("ul.eingang, ul.personenliste, .vorschlaege .karte, [data-abschnitt=unterhaltungen]")
        if pfad == ZUORDNUNGEN:
            await s.wait_for_selector(".vorschlaege .karte")
        m = await s.evaluate(BREITE)
        assert m["dokument"] <= m["fenster"] and m["koerper"] <= m["fenster"] and not m["zu_breit"], m


def _niko(speicher, von, text, faden, zeit, ausgehend=False) -> int:
    """Eine erfundene Mail von oder an Niko Berger im Beispielmonat."""
    konto = speicher.db.execute("SELECT id FROM konten WHERE kanal = 'mail' ORDER BY id").fetchone()[0]
    ich, niko = {"art": "mail", "wert": beispiel.ICH_ARBEIT, "name": beispiel.ICH}, {"art": "mail", "wert": von, "name": "Niko Berger"}
    return speicher.rohnachricht_aufnehmen(konto, {
        "kennung": f"<{faden}-{zeit}@berger-design.example>", "unterhaltung": {"kennung": faden, "titel": "Logo", "art": "direkt"}, "zeit": zeit,
        "von": ich if ausgehend else niko, "an": [niko if ausgehend else ich], "betreff": "Logo", "text": text})["nachricht"]


@pytest.mark.parametrize("browser", BROWSER)
async def test_gleicher_name_einmal_und_ein_beleg_je_unterhaltung_und_tag(dienst, monat, browser):  # #588
    speicher, _ = monat
    tag = (date.today() - timedelta(days=3)).isoformat()
    a = _niko(speicher, "niko@berger-design.example", "Anbei die Entwürfe.", "niko-logo", tag + "T09:12:00+01:00")
    b1 = _niko(speicher, "niko.berger@mailpost.example", "Hier noch einmal privat.", "niko-privat", tag + "T10:30:00+01:00")
    b2 = _niko(speicher, "niko.berger@mailpost.example", "Weitergeleitet: Entwürfe", "niko-privat", tag + "T10:41:00+01:00", ausgehend=True)
    (v,) = [v for v in speicher.vorschlaege(fuer_claude=True) if v["personen"][0]["name"] == "Niko Berger"]
    speicher.vorschlag_beurteilen(v["id"], "zweifel", "Gleicher Name, aber nichts Hartes.", [a, b1, b2])
    async with seite(dienst, browser, angemeldet=True, pfad=ZUORDNUNGEN) as s:
        karte = s.locator(".vorschlaege .karte", has_text="Gleicher Name, aber nichts Hartes.")
        await karte.wait_for()
        titel = karte.locator("b").first
        assert await titel.inner_text() == "Niko Berger"  # nicht „Niko Berger · Niko Berger“
        assert await titel.locator("a").count() == 1
        verweise = karte.locator(".belege a.verweis")
        assert await verweise.count() == 2  # zwei Mails derselben Unterhaltung am selben Tag sind ein Beleg
        assert len({await x.get_attribute("href") for x in await verweise.all()}) == 2


@pytest.mark.parametrize("browser", BROWSER)
async def test_zusammenfuehren_gesperrt_nennt_den_grund_und_zaehlt_ehrlich(dienst, monat, browser):  # #635
    """Der gemeldete Fall: A mit vier Adressen, B mit einer, B abgewählt: kein stummer grauer Knopf, sondern ein Hinweis mit der Adresse."""
    speicher, _ = monat
    tag = (date.today() - timedelta(days=3)).isoformat()
    a_adressen = [f"niko{i}@berger-design.example" for i in range(4)]
    privat = "niko.privat@mailpost.example"
    for nummer, adresse in enumerate([*a_adressen, privat]):
        _niko(speicher, adresse, "Anbei die Entwürfe.", f"niko-{nummer}", f"{tag}T09:1{nummer}:00+01:00")
    von = {a: next(p["id"] for p in speicher.personen() if any(k["wert"] == a for k in p["kennungen"])) for a in [*a_adressen, privat]}
    for weitere in a_adressen[1:]:
        speicher.personen_zusammenfuehren(von[a_adressen[0]], von[weitere])
    (v,) = [v for v in speicher.vorschlaege(fuer_claude=True) if von[privat] in {p["id"] for p in v["personen"]}]
    speicher.vorschlag_beurteilen(v["id"], "zweifel", "Gleicher Name, zwei Postfächer.", [])
    async with seite(dienst, browser, angemeldet=True, pfad="/#/personen") as s:
        karte = s.locator(".vorschlaege .karte", has_text="zwei Postfächer")
        await karte.wait_for()
        hinweis = karte.locator(".zusammen-hinweis")
        assert await karte.get_by_role("button", name=texte.text("de", "web.personen.adressen_zusammen", n=5)).is_enabled()
        assert await hinweis.is_hidden()
        await karte.get_by_role("checkbox", name=privat).uncheck()  # der gemeldete Fall
        gesperrt = karte.get_by_role("button", name=texte.text("de", "web.personen.zusammen_gesperrt"), exact=True)
        assert await gesperrt.is_disabled()  # der Knopf behauptet keine Zahl mehr
        assert await hinweis.is_visible()
        assert await hinweis.inner_text() == texte.text("de", "web.personen.zusammen_nichts", wert=privat)  # Adresse, nicht der gleiche Name
        assert await gesperrt.get_attribute("aria-describedby") == await hinweis.get_attribute("id")
        await karte.get_by_role("checkbox", name=privat).check()
        await karte.get_by_role("checkbox", name=a_adressen[3]).uncheck()  # Teilauswahl: aktiv, richtige Zahl
        assert await karte.get_by_role("button", name=texte.text("de", "web.personen.adressen_zusammen", n=4)).is_enabled()
        assert await hinweis.is_hidden()
        for a in a_adressen:  # von A bliebe nichts: der Hinweis nennt eine Adresse von A
            await karte.get_by_role("checkbox", name=a).uncheck()
        assert await karte.get_by_role("button", name=texte.text("de", "web.personen.zusammen_gesperrt"), exact=True).is_disabled()
        assert await hinweis.inner_text() == texte.text("de", "web.personen.zusammen_nichts", wert=a_adressen[0])


@pytest.mark.parametrize("browser", BROWSER)
async def test_adressen_einzeln_waehlen_sammeladresse_bleibt_eigen(dienst, monat, browser):  # #415, Entwurf A
    speicher, _ = monat
    tag = (date.today() - timedelta(days=3)).isoformat()
    persoenlich, support, portal = "niko@berger-design.example", "support@berger-design.example", "berger-design@hilfe-portal.example"
    for nummer, (adresse, text) in enumerate(((persoenlich, "Anbei die Entwürfe."), (support, "Ihr Ticket ist eingegangen."), (portal, "Neue Antwort."))):
        _niko(speicher, adresse, text, "niko-" + str(nummer), f"{tag}T09:1{nummer}:00+01:00")
    von = {a: next(p["id"] for p in speicher.personen() if any(k["wert"] == a for k in p["kennungen"])) for a in (persoenlich, support, portal)}
    speicher.personen_zusammenfuehren(von[support], von[portal])
    (v,) = [v for v in speicher.vorschlaege(fuer_claude=True) if {p["id"] for p in v["personen"]} == {von[persoenlich], von[support]}]
    speicher.vorschlag_beurteilen(v["id"], "zweifel", "Gleicher Name, aber support@ ist eine Sammeladresse.", [])
    async with seite(dienst, browser, angemeldet=True, pfad=ZUORDNUNGEN) as s:
        karte = s.locator(".vorschlaege .karte", has_text="support@ ist eine Sammeladresse")
        await karte.wait_for()
        assert await karte.get_by_text(texte.text("de", "web.personen.adressen_von", name="Niko Berger")).count() == 1
        kasten = {a: karte.get_by_role("checkbox", name=a) for a in (persoenlich, support, portal)}
        assert [await kasten[a].is_checked() for a in (persoenlich, portal, support)] == [True, True, False]  # die Sammeladresse nicht
        zeile_support = await karte.locator("li", has_text=support).inner_text()
        assert t("web.personen.sammeladresse") in zeile_support and t("web.personen.bleibt_eigen") in zeile_support
        assert t("web.personen.unterhaltungen_eins") in await karte.locator("li", has_text=persoenlich).inner_text()
        haupt = karte.get_by_role("button", name=texte.text("de", "web.personen.adressen_zusammen", n=2))
        assert await haupt.is_enabled()
        await kasten[persoenlich].uncheck()  # von Niko persönlich bliebe nichts: nicht zusammenführbar
        assert await karte.get_by_role("button", name=texte.text("de", "web.personen.zusammen_gesperrt"), exact=True).is_disabled()
        await kasten[persoenlich].check()
        assert t("web.personen.adressen_satz").split("{")[0] in await karte.inner_text()
        await haupt.click()
        await karte.wait_for(state="detached")
    niko = next(p for p in speicher.personen() if any(k["wert"] == persoenlich for k in p["kennungen"]))
    assert sorted(k["wert"] for k in niko["kennungen"]) == sorted([persoenlich, portal])
    eigen = next(p for p in speicher.personen() if any(k["wert"] == support for k in p["kennungen"]))
    assert eigen["id"] != niko["id"] and not [v for v in speicher.vorschlaege() if {p["id"] for p in v["personen"]} == {niko["id"], eigen["id"]}]


@pytest.mark.parametrize("browser", BROWSER)
async def test_people_zuerst_zuordnungen_in_eigener_ansicht(dienst, monat, browser):  # #636, Entwurf A
    """People zeigt unter der Suche nur eine Zeile „Zuordnungen prüfen“ und sofort die Personen; die Zeile führt in die
    Ansicht „Zuordnungen“ mit Fragen und Zusammengeführtem, und von dort geht es mit ‹ People zurück."""
    speicher, _ = monat
    assert speicher.sichere_zusammenfuehren() == {"zusammengefuehrt": 1}  # Mehmet Yilmaz, nach fester Regel (nicht „von Claude“)
    offen = paare(speicher)
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad="/#/personen") as s:
        await personen(s)
        zeile = s.get_by_role("link", name=t("web.personen.zuordnungen"))
        await zeile.wait_for()
        text = await zeile.inner_text()
        frage = t("web.personen.offene_fragen_eins") if offen == 1 else texte.text("de", "web.personen.offene_fragen_mehr", n=offen)
        assert frage in text and str(offen) in await zeile.locator("b.zahl").inner_text()
        assert "von Claude" not in text  # die eine Zusammenführung kam nach fester Regel
        # Reihenfolge: Suche, Zeile, Personen; keine Karten, kein Abschnitt und keine Überschrift „Alle“ mehr
        folge = await s.evaluate("""() => [...document.querySelector('.personen-seite').children].filter((e) => !e.hidden)
            .map((e) => e.id || e.className || e.tagName)""")
        assert folge.index("personen-suche") < folge.index("zuordnungen-zeile") < folge.index("personenliste"), folge
        assert await s.locator(".personen-seite h2:visible, .karte:visible, section:visible").count() == 0
        oben = await s.locator(ZEILEN).first.bounding_box()
        assert oben["y"] + oben["height"] < HANDY["height"] - 100  # die erste Person steht auf dem ersten Bildschirm
        await zeile.click()
        await s.get_by_role("heading", level=1, name=t("web.personen.zuordnungen_titel")).wait_for()
        assert s.url.endswith("#/personen/zuordnungen")
        await s.get_by_text(t("web.personen.zuordnungen_satz")).wait_for()
        assert await s.locator(".vorschlaege .karte").count() == offen
        await s.locator("section.zusammengefuehrt").get_by_role("link", name="Mehmet Yilmaz").wait_for()
        assert await s.locator("#personen-suche").count() == 0 and await s.locator(ZEILEN + ":visible").count() == 1  # nur Zusammengeführtes
        # Eine Person aus den Zuordnungen öffnen und wieder zurück in die Zuordnungen
        await s.locator("section.zusammengefuehrt").get_by_role("link", name="Mehmet Yilmaz").click()
        await s.get_by_role("heading", level=1, name="Mehmet Yilmaz").wait_for()
        zurueck = s.locator("a.zurueck").first
        assert await zurueck.get_attribute("href") == "#/personen/zuordnungen"
        assert t("web.personen.zuordnungen_titel") in await zurueck.inner_text()
        await zurueck.click()
        await s.get_by_role("heading", level=1, name=t("web.personen.zuordnungen_titel")).wait_for()
        zurueck = s.get_by_role("link", name="‹ " + t("web.nav.personen"))
        assert await zurueck.get_attribute("href") == "#/personen"
        await zurueck.click()
        await personen(s)
        await s.get_by_role("link", name=t("web.personen.zuordnungen")).wait_for()


def _alle_fragen_verwerfen(speicher):
    while offen := speicher.vorschlaege():  # „Nein“ gilt je Paar: weitere Gründe desselben Paars sind danach mit entschieden
        speicher.vorschlag_entscheiden(offen[0]["id"], annehmen=False)
    assert not speicher.vorschlaege(nur_beurteilte=True)


async def test_zeile_zuordnungen_ohne_fragen_ohne_zahl_mit_claude(dienst, monat):  # #636
    """Ohne offene Fragen trägt die Zeile keine grüne Zahl; Claudes Zusammenführungen stehen als Zahl in der Unterzeile."""
    speicher, _ = monat
    _alle_fragen_verwerfen(speicher)
    for n, name in enumerate(("Anna Brandt", "Benedikt Ohm")):
        a = speicher.person_anlegen({"name": name, "kennungen": [{"art": "mail", "wert": f"p{n}@post.example"}]})["id"]
        b = speicher.person_anlegen({"name": name, "kennungen": [{"art": "telefon", "wert": f"+4917139203{n:02d}"}]})["id"]
        with speicher._schreiben():
            speicher._zusammenfuehren(speicher._person_zeile(a), speicher._person_zeile(b), "claude", text="Gleicher Name.")
    async with seite(dienst, "chromium", HANDY, angemeldet=True, pfad="/#/personen") as s:
        zeile = s.get_by_role("link", name=t("web.personen.zuordnungen"))
        await zeile.get_by_text(texte.text("de", "web.personen.von_claude_zusammen", n=2)).wait_for()
        assert await zeile.locator("b.zahl").count() == 0
        assert t("web.personen.offene_fragen_eins") not in await zeile.inner_text()


async def test_ohne_zuordnungen_keine_zeile_und_leere_ansicht(dienst, monat):  # #636
    speicher, _ = monat
    _alle_fragen_verwerfen(speicher)
    assert not speicher.zusammenfuehrungen() and not speicher.vorschlaege(stand="verschieden")
    async with seite(dienst, "chromium", HANDY, angemeldet=True, pfad="/#/personen") as s:
        await personen(s)
        await s.wait_for_timeout(300)
        assert await s.locator(".zuordnungen-zeile:visible").count() == 0
        await s.evaluate("() => { location.hash = '#/personen/zuordnungen'; }")
        await s.get_by_text(t("web.personen.zuordnungen_leer")).wait_for()
