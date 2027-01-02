"""Inbox-Zeile nach dem gültigen Design (Issue #550, Umbau Design Schritt 3).

Maßgeblich ist die Seite „Inbox und Vorgänge: gültiges Design“ (Kommentar in #566, 28.12.2026), Abschnitt „Inbox-Liste“: zwei Zeilen
Text je Karte, höchstens ein Hinweis im Titel (Fehler, Braucht dich, Frist, Termin, Vorgang, Entwurf liegt bereit), der Vorgang als
Link, die Ausnahme (Vorgang und braucht dich: Vorgang im Titel, oranges Ausrufezeichen unter dem Dienst-Zeichen), Neues mit grünem
Punkt am Datum, ✦ grün, ✦ grau und ⚙ statt Worten, Konto und „Stimmt nicht“ nur im geöffneten Eintrag, die Filterzeile hinter dem
Filter-Knopf oben rechts. Alle Daten sind erfunden (tests/beispiel.py).
"""
import json
from datetime import datetime, timedelta, timezone

import pytest
from playwright.async_api import Error

from inbox import texte
from test_bewertung import _antwort_unterhaltung
from test_lesemarke_unterhaltung import _nachricht
from test_oberflaeche import BROWSER, HANDY, RECHNER, dienst, seite, t  # noqa: F401 – dienst ist eine Fixture
from test_oberflaeche_eingang import eingang, monat  # noqa: F401 – monat ist eine Fixture
from test_oberflaeche_ordnung import ANTWORT, KERN, ZEILEN, bewerten
from test_oberflaeche_vorgang_marke import NAME, _mit_vorgang

LESEN = """(li) => { const a = li.querySelector(':scope > a.zeile'), kopf = a.querySelector('.karte-kopf');
  const hinweise = [...kopf.querySelectorAll('.hinweis')];
  const z = a.querySelector('.karte-zeichen');
  const kurz = a.querySelector('.kurz');
  return { hinweise: hinweise.map((h) => ({ text: h.innerText, art: h.dataset.hinweis, tag: h.tagName, href: h.getAttribute('href') })),
           bereich: z.querySelector('.bereich')?.dataset.bereich ?? '', neu: !!kopf.querySelector('.neu-punkt'),
           herkunft: kurz.querySelector('.herkunft-zeichen')?.dataset.herkunft ?? '', kurzText: kurz.innerText,
           klemme: getComputedStyle(kurz).webkitLineClamp || getComputedStyle(kurz).lineClamp, fuss: !!li.querySelector('.kurz-fuss'), konto: !!li.querySelector('.konto'),
           stimmtNicht: !!li.querySelector('.stimmt-nicht'), marken: li.querySelectorAll('.marke, .marke-wichtig, .marke-einordnung').length }; }"""


async def filter_oeffnen(s):
    """Die Reihenfolge liegt hinter dem Filter-Knopf (#622)."""
    knopf = s.get_by_role("button", name=t("web.eingang.filter"))
    if await knopf.get_attribute("aria-expanded") != "true":
        await knopf.click()


async def liste(s):
    """Der Eingang in der Ansicht „Neueste zuerst“: alle Zeilen stehen einzeln da, nichts ist zu einer Sammelzeile zusammengefasst."""
    await eingang(s)
    await filter_oeffnen(s)
    knopf = s.locator('.ansicht button[data-ansicht="neueste"]')
    if await knopf.get_attribute("aria-pressed") != "true":
        await knopf.click()
        await s.wait_for_selector(f'.ansicht button[data-ansicht="neueste"][aria-pressed="true"]')
        await eingang(s)


def zeile_zu(s, nummer):
    return s.locator(ZEILEN).filter(has=s.locator(f'a[href="#/unterhaltung/{nummer}"]'))


def freie(speicher, anzahl):
    """Unterhaltungen aus „Neu“, die Claude sehen darf, je Verlauf eine (eine Bewertung gilt für den ganzen Verlauf)."""
    sichtbar = {u["id"] for u in speicher.unterhaltungen(anzahl=200, fuer_claude=True)["unterhaltungen"]}
    benutzt, frei = set(), []
    for u in speicher.bereiche(anzahl=200)["persoenlich_neu"]["unterhaltungen"]:
        wurzel = min(speicher._verlauf_ids(u["id"]))
        if u["id"] in sichtbar and wurzel not in benutzt:
            frei.append(u["id"])
            benutzt.add(wurzel)
    return frei[:anzahl]


@pytest.mark.parametrize("browser", BROWSER)
@pytest.mark.parametrize("groesse", [HANDY, RECHNER])
async def test_hoechstens_ein_hinweis_in_der_reihenfolge_des_designs(dienst, monat, browser, groesse):
    speicher, _ = monat
    braucht, kenntnis, termin = freie(speicher, 3)
    bewerten(speicher, braucht, "wartet_auf_dich", kernpunkte=KERN)  # Braucht dich schlägt Frist, Termin und Anhang
    bewerten(speicher, kenntnis, "zur_kenntnis", kurz="Sam hat eine Karte besorgt.", kernpunkte=KERN)  # Frist schlägt Termin
    bewerten(speicher, termin, "zur_kenntnis", kurz="Sam schlägt einen Termin vor.",
             kernpunkte=[{"art": "termin", "text": "Do 08:30", "stand": "vorgeschlagen"}, {"art": "anhang", "text": "Statik"}])
    async with seite(dienst, browser, groesse, angemeldet=True, pfad="/#/eingang") as s:
        await liste(s)
        b = await zeile_zu(s, braucht).evaluate(LESEN)
        k = await zeile_zu(s, kenntnis).evaluate(LESEN)
        te = await zeile_zu(s, termin).evaluate(LESEN)
        alle = await s.locator(ZEILEN).evaluate_all(f"(a) => a.map({LESEN})")
    assert [h["text"] for h in b["hinweise"]] == [t("web.eingang.marke_braucht_dich")], b
    assert [h["art"] for h in k["hinweise"]] == ["frist"] and k["hinweise"][0]["text"].startswith("bis "), k
    assert [(h["art"], h["text"]) for h in te["hinweise"]] == [("termin", texte.text("de", "web.marke.termin_vorgeschlagen", text="Do 08:30"))], te
    assert k["bereich"] == "zur_kenntnis" and te["bereich"] == "zur_kenntnis", (k, te)  # das Zeichen steht unter dem Dienst-Zeichen
    for z in alle:
        assert len(z["hinweise"]) <= 1, z
        assert not (z["fuss"] or z["konto"] or z["stimmtNicht"] or z["marken"]), z  # nichts unter der Karte, keine Wort-Marken


@pytest.mark.parametrize("browser", BROWSER)
async def test_fehler_schlaegt_braucht_dich(dienst, monat, browser):
    speicher, _ = monat
    alarm = freie(speicher, 1)[0]
    bewerten(speicher, alarm, "meldung_braucht_dich", kurz="Zahlung fehlgeschlagen, bis Freitag sonst Sperre.")
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad="/#/eingang") as s:
        await liste(s)
        alle = await s.locator(ZEILEN).evaluate_all(f"(a) => a.map({LESEN})")
    assert all(len(z["hinweise"]) <= 1 for z in alle)
    fehler = [z for z in alle if any(h["art"] == "fehler" for h in z["hinweise"])]
    for z in fehler:
        assert z["hinweise"][0]["text"] == t("web.kurz.marke_fehler"), z  # Fehler vor Braucht dich


@pytest.mark.parametrize("browser", BROWSER)
@pytest.mark.parametrize("groesse", [HANDY, RECHNER])
async def test_vorgang_ist_ein_link_und_mit_braucht_dich_die_ausnahme(dienst, monat, browser, groesse):
    speicher, _ = monat
    ziel, _ = _antwort_unterhaltung(speicher)
    bewerten(speicher, ziel, "antwort_auf_dich", kurz="Antwort mit zwei Rückfragen.", antwort=ANTWORT)  # du bist dran
    andere = freie(speicher, 2)
    bewerten(speicher, andere[0], "zur_kenntnis", kurz="Sam hat eine Karte besorgt.")  # gehört zu einem Vorgang, braucht dich nicht
    nachricht = speicher.nachrichten(ziel, anzahl=1)["nachrichten"][0]["id"]
    vorgang = speicher.vorgang_anlegen(NAME, [nachricht], anlass="Beispiel")["id"]

    async def bereiche(route):
        try:
            antwort = await route.fetch()
            daten = await antwort.json()
        except Error:  # die Seite wurde schon geschlossen
            return
        for nummer in (ziel, andere[0]):
            _mit_vorgang(daten, nummer, {"id": vorgang, "name": NAME})
        await route.fulfill(response=antwort, body=json.dumps(daten))

    async with seite(dienst, browser, groesse, angemeldet=True, pfad="/", worker=False) as s:
        await s.route("**/api/eingang/bereiche*", bereiche)
        await s.goto(s.url.split("#")[0] + "#/eingang")
        await liste(s)
        await zeile_zu(s, ziel).locator(".hinweis[data-hinweis='vorgang']").wait_for()  # die erste Antwort kam vor der Umleitung
        braucht = await zeile_zu(s, ziel).evaluate(LESEN)
        ruhig = await zeile_zu(s, andere[0]).evaluate(LESEN)
    wort = texte.text("de", "web.marke.vorgang", name=NAME)
    # Ausnahme: Vorgang im Titel (als Link) und das orange Ausrufezeichen unter dem Dienst-Zeichen, kein Wort „Braucht dich“.
    assert [(h["art"], h["text"], h["tag"], h["href"]) for h in braucht["hinweise"]] == [("vorgang", wort, "A", f"#/vorgaenge/{vorgang}")], braucht
    assert braucht["bereich"] == "braucht_dich", braucht
    assert [(h["art"], h["tag"]) for h in ruhig["hinweise"]] == [("vorgang", "A")] and ruhig["bereich"] == "zur_kenntnis", ruhig


@pytest.mark.parametrize("browser", BROWSER)
async def test_text_zwei_zeilen_und_herkunft_als_zeichen(dienst, monat, browser):
    speicher, _ = monat
    claude, regel_allein = freie(speicher, 2)
    bewerten(speicher, claude, "zur_kenntnis", kurz="Sam hat eine Karte für Oma besorgt, sie liegt im Flur und wartet.")
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad="/#/eingang") as s:
        await liste(s)
        c = await zeile_zu(s, claude).evaluate(LESEN)
        alle = await s.locator(ZEILEN).evaluate_all(f"(a) => a.map({LESEN})")
        grau = await s.locator(ZEILEN + " .herkunft-zeichen[data-herkunft='ungelesen']").first.get_attribute("aria-label")
    assert c["herkunft"] == "claude" and c["klemme"].split()[0] == "2", c  # ✦ grün: von Claude; höchstens zwei Zeilen
    assert {z["herkunft"] for z in alle} <= {"claude", "ungelesen", "regel", ""}, alle
    assert "ungelesen" in {z["herkunft"] for z in alle}  # ✦ grau: Claude hat noch nicht gelesen
    assert grau == t("web.kurz.aus_regeln")
    for z in alle:
        assert "Einschätzung von Claude" not in z["kurzText"] and "aus festen Regeln" not in z["kurzText"], z  # Zeichen statt Worten


@pytest.mark.parametrize("browser", BROWSER)
async def test_zahnrad_wenn_claude_nicht_hinsieht(dienst, monat, browser):
    speicher, _ = monat
    sichtbar = {u["id"] for u in speicher.unterhaltungen(anzahl=200, fuer_claude=True)["unterhaltungen"]}
    versteckt = [u for u in speicher.bereiche(anzahl=200)["persoenlich_neu"]["unterhaltungen"] if u["id"] not in sichtbar]
    if not versteckt:
        pytest.skip("im Beispiel ist alles für Claude sichtbar")
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad="/#/eingang") as s:
        await liste(s)
        z = await zeile_zu(s, versteckt[0]["id"]).evaluate(LESEN)
        zeichen = await zeile_zu(s, versteckt[0]["id"]).locator(".herkunft-zeichen").get_attribute("aria-label")
    assert z["herkunft"] == "regel" and zeichen == t("web.kurz.aus_regeln_allein"), z  # ⚙: feste Regel, Claude schaut nicht hin


@pytest.mark.parametrize("browser", BROWSER)
async def test_neues_hat_den_gruenen_punkt_am_datum(dienst, monat, browser):
    """#591: Der Punkt ist die Lesemarke je Unterhaltung (neue eingehende Nachricht seit dem letzten Öffnen), nicht der Bereich."""
    speicher, _ = monat
    b = speicher.bereiche(anzahl=200)
    neu = {u["id"] for u in b["ordnung"]["neueste"]["unterhaltungen"] if u["neu"]}
    assert neu, "im Beispiel gibt es ungesehene Nachrichten"
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad="/#/eingang") as s:
        await liste(s)
        alle = await s.locator(ZEILEN).evaluate_all(
            f"(a) => a.map((li) => ({{ id: Number(li.dataset.unterhaltung), ...({LESEN})(li) }}))")
        punkt = s.locator(ZEILEN + " .neu-punkt").first
        assert await punkt.get_attribute("aria-label") == t("web.zeichen.neu")
        gleiche_zeile = await punkt.evaluate("(p) => p.nextElementSibling?.tagName")
    assert gleiche_zeile == "TIME"  # der Punkt steht am Datum
    for z in alle:
        assert z["neu"] == (z["id"] in neu), z


@pytest.mark.parametrize("browser", BROWSER)
async def test_oeffnen_nimmt_den_punkt_und_die_marke_bleibt_im_dienst(dienst, monat, browser):
    speicher, _ = monat
    neu = [u["id"] for u in speicher.bereiche(anzahl=200)["ordnung"]["neueste"]["unterhaltungen"] if u["neu"]]
    ziel = neu[0]
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad="/#/eingang") as s:
        await liste(s)
        zeile = s.locator(f'{ZEILEN}[data-unterhaltung="{ziel}"]')
        assert await zeile.locator(".neu-punkt").count() == 1
        await zeile.locator("a.zeile").first.click()
        await s.wait_for_selector(".unterhaltung .nachrichten > *")
        await s.wait_for_function("(id) => !document.querySelector(`li[data-unterhaltung=\"${id}\"] .neu-punkt`)", arg=str(ziel))
    letzte = max(m["zeit"] for m in speicher.nachrichten(ziel, anzahl=200)["nachrichten"] if m["richtung"] == "eingehend")
    assert speicher.db.execute("SELECT gelesen FROM unterhaltungen WHERE id = ?", (ziel,)).fetchone()[0]  # die Marke steht im Dienst
    assert not next(u for u in speicher.bereiche(anzahl=200)["ordnung"]["neueste"]["unterhaltungen"] if u["id"] == ziel)["neu"], letzte


@pytest.mark.parametrize("browser", BROWSER)
@pytest.mark.parametrize("groesse", [HANDY, RECHNER])
async def test_filter_steht_hinter_dem_knopf_oben_rechts(dienst, monat, browser, groesse):
    async with seite(dienst, browser, groesse, angemeldet=True, pfad="/#/eingang") as s:
        await eingang(s)  # Vorgabe: Reihenfolge „Neueste zuerst“, Filter zu
        knopf = s.get_by_role("button", name=t("web.eingang.filter"))
        panel = s.locator(".eingang-seite .filter")
        assert await knopf.count() == 1 and await knopf.get_attribute("aria-expanded") == "false"
        assert not await panel.is_visible()  # keine Filterzeile über der Liste
        kopf = await s.locator(".eingang-seite h1").evaluate("(h) => h.getBoundingClientRect().toJSON()")
        k = await knopf.evaluate("(e) => e.getBoundingClientRect().toJSON()")
        seite_breit = await s.evaluate("() => document.querySelector('.eingang-seite').getBoundingClientRect().toJSON()")
        assert k["top"] < kopf["bottom"] + 4 and k["left"] > kopf["left"] and k["right"] <= seite_breit["right"] + 1  # oben rechts neben der Überschrift
        assert k["width"] >= 44 and k["height"] >= 44
        await knopf.click()
        assert await knopf.get_attribute("aria-expanded") == "true" and await panel.is_visible()
        await panel.locator("select").first.select_option("mail")
        await s.wait_for_function(
            "() => [...document.querySelectorAll('ul.eingang a.zeile .dienst')].every((d) => d.dataset.dienst === 'mail')")
        await s.wait_for_function("() => !!document.querySelector('ul.eingang a.zeile')")
        assert await knopf.get_attribute("data-aktiv") == "1"  # ein gesetzter Filter bleibt am Knopf sichtbar
        await knopf.click()
        assert not await panel.is_visible()


@pytest.mark.parametrize("browser", BROWSER)
async def test_kopf_am_handy_knoepfe_auf_einer_linie_und_knapp(dienst, monat, browser):
    """#622: Titel, Filter-Knopf und Einstellungs-Knopf stehen auf einer Linie, sind gleich groß und gleich gestaltet; die
    Reihenfolge-Umschaltung liegt hinter dem Filter-Knopf, und zwischen Titel und erster Karte bleibt wenig Platz."""
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad="/#/eingang") as s:
        await eingang(s)
        rechteck = "(e) => { const r = e.getBoundingClientRect(); return { mitte: r.top + r.height / 2, breit: r.width, hoch: r.height, links: r.left, rechts: r.right, unten: r.bottom, oben: r.top }; }"
        titel = await s.locator(".eingang-seite h1").evaluate(rechteck)
        filter = await s.get_by_role("button", name=t("web.eingang.filter")).evaluate(rechteck)
        setup = await s.locator("a.kopf-setup").evaluate(rechteck)
        for knopf in (filter, setup):
            assert abs(knopf["mitte"] - titel["mitte"]) <= 3, (knopf, titel)
        assert abs(filter["breit"] - setup["breit"]) <= 1 and abs(filter["hoch"] - setup["hoch"]) <= 1
        assert filter["rechts"] <= setup["links"] and setup["links"] - filter["rechts"] <= 16  # nebeneinander, kein Loch
        gestalt = "(e) => { const c = getComputedStyle(e); return [c.borderTopWidth, c.borderRadius, c.boxShadow === 'none']; }"
        assert await s.get_by_role("button", name=t("web.eingang.filter")).evaluate(gestalt) == await s.locator("a.kopf-setup").evaluate(gestalt)
        assert not await s.locator(".eingang-seite .ansicht").is_visible()  # keine Umschaltung über der Liste
        erste = await s.locator(ZEILEN).first.evaluate(rechteck)
        assert erste["oben"] - titel["unten"] <= 90, (erste, titel)  # kein leerer Platz zwischen Titel und Liste


@pytest.mark.parametrize("browser", BROWSER)
async def test_kopf_am_handy_bleibt_auf_einer_linie_wenn_die_reihenfolge_offen_ist(dienst, monat, browser):
    """#659: Auch mit aufgeklapptem Filter (Reihenfolge sichtbar) bleibt der Filter-Knopf auf der Linie der Überschrift."""
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad="/#/eingang") as s:
        await eingang(s)
        rechteck = "(e) => { const r = e.getBoundingClientRect(); return { mitte: r.top + r.height / 2, oben: r.top, unten: r.bottom }; }"
        knopf = s.get_by_role("button", name=t("web.eingang.filter"))
        vorher = await knopf.evaluate(rechteck)
        await knopf.click()
        assert await s.locator(".eingang-seite .ansicht").is_visible()
        titel = await s.locator(".eingang-seite h1").evaluate(rechteck)
        filter = await knopf.evaluate(rechteck)
        setup = await s.locator("a.kopf-setup").evaluate(rechteck)
        assert abs(filter["mitte"] - titel["mitte"]) <= 3, (filter, titel)
        assert abs(filter["mitte"] - setup["mitte"]) <= 3, (filter, setup)
        assert abs(filter["mitte"] - vorher["mitte"]) <= 1  # der Knopf springt beim Aufklappen nicht


@pytest.mark.parametrize("browser", BROWSER)
async def test_konto_steht_im_geoeffneten_eintrag(dienst, monat, browser):
    speicher, _ = monat
    mail = next(u for u in speicher.bereiche(anzahl=200)["persoenlich_neu"]["unterhaltungen"] if u["konto"]["kanal"] == "mail")
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad=f"/#/unterhaltung/{mail['id']}") as s:
        kopf = s.locator(".eintrag-konto")
        await kopf.wait_for()
        assert await kopf.inner_text() == texte.text("de", "web.eingang.konto", name=mail["konto"]["bezeichnung"])


# Alle Zeilen in einem Zug aus dem aktuellen Stand der Seite, sobald jede dasteht (#596): Die Liste wird nach dem ersten Aufbau
# noch einmal neu gezeichnet (erst Vorrat, dann Dienst). Eine vorher gefasste Zeile hängt dann nicht mehr auf der Seite, und
# Chromium liefert für sie leere Werte (Farbe '', Breite NaN).
KANTEN_LESEN = """([zeilen, nummern]) => {
  const finden = (n) => [...document.querySelectorAll(zeilen)].find((li) => li.querySelector(`a[href="#/unterhaltung/${n}"]`));
  const gefunden = nummern.map(finden);
  if (gefunden.some((li) => !li)) return null;
  const probe = document.createElement('span'); probe.style.color = 'var(--ac)'; document.body.append(probe);
  const ac = getComputedStyle(probe).color; probe.remove();
  return gefunden.map((li) => { const a = li.querySelector(':scope > a.zeile'), st = getComputedStyle(a);
    return { breite: parseFloat(st.borderLeftWidth), farbe: st.borderLeftColor, ac,
             claude: !!a.querySelector('.karte-kopf .claude'), kopf: a.querySelector('.karte-kopf').innerText }; }); }"""


async def kanten(s, *nummern):
    return await (await s.wait_for_function(KANTEN_LESEN, arg=[ZEILEN, list(nummern)])).json_value()


@pytest.mark.parametrize("browser", BROWSER)
@pytest.mark.parametrize("groesse", [HANDY, RECHNER])
async def test_wichtig_nur_als_gruene_kante(dienst, monat, browser, groesse):
    """#570 (Schritt 4): von dir markiert nur die Kante, von Claude eingeschätzt Kante und ✦ vor dem Namen, nie das Wort „wichtig“."""
    speicher, _ = monat
    alle_frei = {u["id"]: u for u in speicher.bereiche(anzahl=200)["persoenlich_neu"]["unterhaltungen"]}
    je_person = {}
    for nummer in (n for n in freie(speicher, 50) if alle_frei[n]["art"] == "direkt"):  # drei verschiedene Gegenüber: „wichtig“ von dir gilt für die Person, nicht für die Zeile
        je_person.setdefault(tuple(b["wert"] for b in alle_frei[nummer]["beteiligte"] if not b["eigen"]), nummer)
    eigene, claude, nichts = list(je_person.values())[:3]
    speicher.handgriff("wichtig", eigene)
    bewerten(speicher, claude, "zur_kenntnis", kurz="Sam hat eine Karte besorgt.", wichtig=True)
    async with seite(dienst, browser, groesse, angemeldet=True, pfad="/#/eingang") as s:
        await liste(s)
        e, c, n = await kanten(s, eigene, claude, nichts)
        alle = await s.locator(ZEILEN).evaluate_all("(a) => a.map((x) => x.querySelector('.karte-kopf').innerText)")  # nur der Kopf: Nachrichtentext darf das Wort enthalten
    for gruen in (e, c):
        assert gruen["farbe"] == gruen["ac"] and gruen["breite"] >= 3, gruen  # grüne Kante in der App-Farbe
        assert "wichtig" not in gruen["kopf"].lower(), gruen  # ohne Wort
    assert not e["claude"], e  # von dir markiert: nur die Kante
    assert c["claude"] and c["kopf"].lstrip().startswith("✦"), c  # von Claude eingeschätzt: ✦ vor dem Namen
    assert n["breite"] < 3 and not n["claude"], n
    assert not any("wichtig" in z.lower() for z in alle), alle


@pytest.mark.parametrize("browser", BROWSER)
async def test_kein_punkt_und_kleinere_zahl_nach_eigener_antwort_am_handy(dienst, monat, browser):  # #782
    speicher, _ = monat
    jetzt = datetime.now(timezone.utc).replace(microsecond=0)
    zeit = lambda minuten: (jetzt - timedelta(minutes=minuten)).strftime("%Y-%m-%dT%H:%M:%SZ")  # noqa: E731
    u = _nachricht(speicher, zeit(30), "gruppe")
    zahl = speicher.bereiche(anzahl=1)["ordnung"]["neueste"]["neu_zahl"]

    async def zeigt(punkte, n):
        async with seite(dienst, browser, HANDY, angemeldet=True, pfad="/#/eingang") as s:
            await liste(s)
            zeile = s.locator(f'{ZEILEN}[data-unterhaltung="{u}"]')
            assert await zeile.count() == 1 and await zeile.locator(".neu-punkt").count() == punkte
            if n:
                await s.wait_for_function("(n) => document.querySelector('nav a[href=\"#/eingang\"] b.neu')?.textContent === n", arg=str(n))

    await zeigt(1, zahl)
    _nachricht(speicher, zeit(20), "gruppe", richtung="ausgehend", text="Ja, mache ich.")
    await zeigt(0, zahl - 1)
    _nachricht(speicher, zeit(10), "gruppe", text="Danke dir!")
    await zeigt(1, zahl)


def test_wort_wichtig_ist_aus_dem_textkatalog_entfallen():
    for sprache in ("de", "en"):
        for schluessel in ("web.eingang.marke_wichtig", "web.eingang.marke_wichtig_claude"):
            assert schluessel not in texte.KATALOGE[sprache], (sprache, schluessel)


@pytest.mark.parametrize("browser", BROWSER)
async def test_zahl_an_inbox_sinkt_nach_dem_oeffnen(dienst, monat, browser):
    speicher, _ = monat
    erwartet = speicher.bereiche(anzahl=1)["ordnung"]["neueste"]["neu_zahl"]
    assert erwartet >= 1
    ziel = [u["id"] for u in speicher.bereiche(anzahl=200)["ordnung"]["neueste"]["unterhaltungen"] if u["neu"]][0]
    zahl = 'nav a[href="#/eingang"] b.neu'
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad="/#/eingang") as s:
        await liste(s)
        await s.wait_for_selector(zahl)
        assert await s.locator(zahl).inner_text() == str(erwartet)
        assert await s.locator('nav a[href="#/eingang"] span.nur-sr[data-zahl]').count() == 1
        await s.locator(f'{ZEILEN}[data-unterhaltung="{ziel}"] a.zeile').first.click()
        await s.wait_for_selector(".unterhaltung .nachrichten > *")
        if erwartet == 1:
            await s.wait_for_function("() => !document.querySelector('nav a[href=\"#/eingang\"] b.neu')")
        else:
            await s.wait_for_function("(n) => document.querySelector('nav a[href=\"#/eingang\"] b.neu')?.textContent === n", arg=str(erwartet - 1))
