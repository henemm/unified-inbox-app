"""Die Seite „Eingang“ im echten Browser: Bereiche untereinander (docs/specs/fast/eingang-bereiche.md, #191, AC-4),
Filter, Maße und Barrierefreiheit (docs/specs/fast/web-app-eingang.md, AC-8 bis AC-11) und „Doch persönlich“
(docs/specs/fast/web-app-inbox-persoenlich.md, AC-4 und AC-5). Alle Daten sind erfunden.

Der Monat liegt relativ zu heute, damit „wartet auf dich“ und die Zeiträume mit der echten Uhr stimmen.
"""
import os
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


ZEILEN = ".bereiche ul.eingang > li"
SAMMEL = ".bereiche button.sammel"


async def eingang(s):
    try:
        await s.wait_for_selector(ZEILEN + ", .bereiche .leer")
    except Exception as f:
        if "Timeout" not in str(f):
            raise
        stand = await s.evaluate("() => ({url: location.href, bereit: document.readyState, sw: !!navigator.serviceWorker?.controller, html: document.body.innerText.slice(0, 400)})")
        raise AssertionError(f"Eingang nicht aufgebaut: {stand}; Seite meldete: {getattr(s, 'diagnose', [])[-25:]}") from f


def von(u) -> tuple:
    b = next(b for b in u["beteiligte"] if not b["eigen"])
    return b["art"], b["wert"]


def name(u) -> str:
    b = next(b for b in u["beteiligte"] if not b["eigen"])
    return (b["person"] or {}).get("name") or b["name"] or b["wert"]


async def hrefs(s, sel: str) -> list[str]:
    return [await a.get_attribute("href") for a in await s.locator(sel + " a.zeile").all()]


def verweise(liste) -> list[str]:
    return [f"#/unterhaltung/{u['id']}" for u in liste]


async def bereich_hrefs(s, nummer: int) -> list[str]:
    """Die Zeilen des n-ten Bereichs der Übersicht (0: „Wartet auf dich“, 1: „Neu und persönlich“)."""
    return await hrefs(s, f".bereiche > ul.eingang:nth-of-type({nummer + 1})")


async def warten_auf_hrefs(s, erwartet: list[str]):
    await s.wait_for_function("""(soll) => {
      const ist = [...document.querySelectorAll('.bereiche > ul.eingang a.zeile')].map((a) => a.getAttribute('href'));
      return ist.length === soll.length && ist.every((h, i) => h === soll[i]);
    }""", arg=erwartet)


def meldung_mit_fehler(speicher, titel="Sicherung Heimserver fehlgeschlagen") -> dict:
    """Gibt einer Meldung mit eigenem Absender (nicht gebündelt) einen Betreff mit Fehlerwort."""
    nichts = speicher.bereiche(anzahl=200)["meldungen"]["nichts_zu_tun"]
    zahl = Counter(von(u) for u in nichts)
    u = next(u for u in reversed(nichts) if zahl[von(u)] == 1)
    speicher.db.execute("UPDATE unterhaltungen SET titel = ? WHERE id = ?", (titel, u["id"]))
    return u


@pytest.mark.parametrize("browser", BROWSER)
async def test_bereiche_untereinander(dienst, monat, browser):  # #191 AC-4
    speicher, _ = monat
    fehler = meldung_mit_fehler(speicher)
    b = speicher.bereiche(anzahl=20)
    assert b["wartet"]["zahl"] and b["persoenlich_neu"]["zahl"] and b["meldungen"]["zahl"] and b["rundschreiben"]["zahl"]
    anfragen = []
    async with seite(dienst, browser, angemeldet=True, pfad="/#/eingang") as s:
        s.on("request", lambda r: anfragen.append(r.url))
        await s.reload()
        await eingang(s)
        # Ganz oben die Fehlerzeile, dann die Bereiche in fester Reihenfolge, ohne Reiter.
        erstes = s.locator(".bereiche > *").first
        assert await erstes.get_attribute("class") == "alarm"
        assert await erstes.inner_text() == texte.text("de", "web.eingang.fehler_meldung", betreff="Sicherung Heimserver fehlgeschlagen")
        assert await erstes.get_attribute("href") == f"#/unterhaltung/{fehler['id']}"
        ueberschriften = [await h.inner_text() for h in await s.locator(".bereiche > h2.abschnitt > span:first-child").all()]
        # Entwurf A (#293): ohne Bewertung von Claude folgen die Gruppen den festen Regeln.
        assert ueberschriften == [t("web.eingang.gruppe_braucht_dich"), t("web.eingang.gruppe_uebrige"), t("web.eingang.gesammelt")]  # Sammelzeile ganz am Ende (#448)
        assert await bereich_hrefs(s, 0) == verweise(b["wartet"]["unterhaltungen"])
        assert await bereich_hrefs(s, 1) == verweise(b["persoenlich_neu"]["unterhaltungen"])
        assert await s.locator(".filter button.chip").count() == 0  # „Persönlich“ und „Wartet auf dich“ entfallen
        # Meldungen und Rundschreiben zusammen als eine Sammelzeile mit Zahl und ersten Absendern (ohne Bewertung keine Aussage).
        assert [await k.get_attribute("data-bereich") for k in await s.locator(SAMMEL).all()] == ["sammel"]
        sammel = s.locator(SAMMEL + '[data-bereich="sammel"]')
        gesammelt = b["rundschreiben"]["zahl"] + len(b["meldungen"]["nichts_zu_tun"])
        assert await sammel.locator("b").inner_text() == t("web.eingang.gruppe_sammel")
        assert await sammel.locator(".anzahl").inner_text() == str(gesammelt)
        assert name(b["rundschreiben"]["unterhaltungen"][0]) in await sammel.locator(".namen").inner_text()
        assert (await s.locator(".bereiche > *").last.get_attribute("data-bereich")) == "sammel"  # ganz unten
        # Zeilen ohne Bewertung tragen den Rückfall-Hinweis.
        assert t("web.kurz.aus_regeln") in await s.locator(".bereiche > ul.eingang > li").first.inner_text()
        assert any("/api/eingang/bereiche?" in a for a in anfragen) and not any("/api/eingang?" in a for a in anfragen), anfragen


@pytest.mark.parametrize("browser", BROWSER)
async def test_wartet_auf_dich_zeichen(dienst, monat, browser):  # #191 AC-4; früher AC-7
    speicher, _ = monat
    b = speicher.bereiche(anzahl=20)
    async with seite(dienst, browser, angemeldet=True, pfad="/#/eingang") as s:
        await eingang(s)
        wartet = s.locator(".bereiche > ul.eingang:nth-of-type(1) > li")
        assert await wartet.count() == len(b["wartet"]["unterhaltungen"])
        assert await wartet.locator(".zeichen").count() == await wartet.count()
        assert await s.locator(".bereiche > ul.eingang:nth-of-type(2) .zeichen").count() == 0
        assert t("web.eingang.zeichen") in await wartet.locator(".zeichen").first.inner_text()


@pytest.mark.parametrize("browser", BROWSER)
async def test_sammelzeile_oeffnen_und_zurueck(dienst, monat, browser):  # #191 AC-4; #293 (Entwurf A)
    speicher, _ = monat
    meldung_mit_fehler(speicher)
    b = speicher.bereiche(anzahl=200)
    alle = b["meldungen"]["nichts_zu_tun"] + b["rundschreiben"]["unterhaltungen"]
    buendel = Counter(von(u) for u in alle)
    assert max(buendel.values()) > 1  # gleichartige vom selben Absender gibt es
    for groesse in (HANDY, RECHNER):
        async with seite(dienst, browser, groesse, angemeldet=True, pfad="/#/eingang") as s:
            await eingang(s)
            await s.locator(SAMMEL + '[data-bereich="sammel"]').click()
            titel = s.locator(".bereiche h2.bereich-titel")
            await titel.wait_for()
            assert await titel.inner_text() == t("web.eingang.gruppe_sammel")
            assert await s.evaluate("document.activeElement.classList.contains('bereich-titel')")
            # Gebündelt je Absender, zusammen alle Meldungen und Rundschreiben ohne die Fehlerzeilen (die stehen oben als Band).
            liste = ".bereiche > ul.eingang"
            assert await s.locator(liste + " > li").count() == len(buendel)
            assert sorted(await hrefs(s, liste)) == sorted(verweise(alle))
            gebuendelt = s.locator(liste + " details.buendel > summary").first
            assert await gebuendelt.inner_text() == texte.text("de", "web.eingang.gebuendelt", n=max(buendel.values()) - 1)
            await s.get_by_role("button", name="‹ " + t("web.eingang.zurueck")).click()
            await s.locator(SAMMEL).first.wait_for()
            assert await s.evaluate("document.activeElement.dataset.bereich") == "sammel"


@pytest.mark.parametrize("browser", BROWSER)
async def test_kanal_und_zeitraum(dienst, monat, browser):  # früher AC-8; #191 AC-1
    speicher, _ = monat

    def persoenlich(**f):
        b = speicher.bereiche(anzahl=20, **f)
        return verweise(b["wartet"]["unterhaltungen"] + b["persoenlich_neu"]["unterhaltungen"])

    linkedin, woche, beides = persoenlich(kanal="linkedin"), persoenlich(tage=7), persoenlich(kanal="linkedin", tage=7)
    assert linkedin and len(woche) < len(persoenlich()) and not beides
    async with seite(dienst, browser, angemeldet=True, pfad="/#/eingang") as s:
        await eingang(s)
        kanal = s.get_by_label(t("web.eingang.alle_kanaele"))
        await kanal.select_option(label=t("web.kanal.linkedin"))
        await warten_auf_hrefs(s, linkedin)
        zeitraum = s.get_by_label(t("web.eingang.zeitraum"))
        await zeitraum.select_option(label=t("web.eingang.zeitraum_woche"))
        await s.wait_for_selector(".bereiche .leer")
        assert await s.locator(".bereiche .leer").inner_text() == t("web.eingang.leer")
        await kanal.select_option(value="")
        await warten_auf_hrefs(s, woche)
        await zeitraum.select_option(value="")
        await warten_auf_hrefs(s, persoenlich())


@pytest.mark.parametrize("browser", BROWSER)
async def test_nicht_ausgewaehlte_gruppe_bleibt_sichtbar(dienst, monat, browser):  # #191 AC-3 (#168)
    speicher, _ = monat
    gruppe = next(u for u in speicher.bereiche(anzahl=200)["persoenlich_neu"]["unterhaltungen"] if u["art"] == "gruppe")
    speicher.db.execute("UPDATE unterhaltungen SET gruppe_ausgewaehlt = 0 WHERE id = ?", (gruppe["id"],))
    assert gruppe["id"] in {u["id"] for u in speicher.bereiche(anzahl=200)["persoenlich_neu"]["unterhaltungen"]}
    async with seite(dienst, browser, angemeldet=True, pfad="/#/eingang") as s:
        await eingang(s)
        assert f"#/unterhaltung/{gruppe['id']}" in await bereich_hrefs(s, 1)


@pytest.mark.parametrize("browser", BROWSER)
async def test_html_in_titeln_bleibt_text(dienst, monat, browser):  # früher AC-10
    speicher, _ = monat
    meldung_mit_fehler(speicher, "<img src=x onerror=alert(1)> Fehler")
    b = speicher.bereiche(anzahl=20)
    mail = next(u for u in b["wartet"]["unterhaltungen"] + b["persoenlich_neu"]["unterhaltungen"]
                if u["konto"]["kanal"] == "mail" and u["titel"])
    speicher.db.execute("UPDATE unterhaltungen SET titel = ? WHERE id = ?", ("<img src=x onerror=alert(1)> Fett", mail["id"]))
    async with seite(dienst, browser, angemeldet=True, pfad="/#/eingang") as s:
        await eingang(s)
        assert await s.locator(".bereiche img, .bereiche script").count() == 0
        text = await s.locator(".bereiche").inner_text()
        assert "<img src=x onerror=alert(1)> Fett" in text and "<img src=x onerror=alert(1)> Fehler" in text


MASSE = """() => {
  const f = [], de = document.documentElement;
  if (de.scrollWidth > de.clientWidth) f.push('seitwärts rollbar');
  for (const e of document.querySelectorAll('a, button, input, select, summary')) {
    const r = e.getBoundingClientRect();
    if (!r.width) continue;
    if (r.height < 44) f.push('zu niedrig: ' + (e.textContent || e.id).trim() + ' ' + r.height);
    if (/INPUT|SELECT/.test(e.tagName) && parseFloat(getComputedStyle(e).fontSize) < 16) f.push('Schrift unter 16 px');
  }
  return f;
}"""


async def meldungen_oeffnen(s):
    await s.locator(SAMMEL + '[data-bereich="sammel"]').click()
    await s.locator(".bereiche h2.bereich-titel").wait_for()


@pytest.mark.parametrize("browser", BROWSER)
async def test_masse_im_eingang(dienst, monat, browser):  # früher AC-11; #191 AC-4; #170 AC-9
    speicher, _ = monat
    meldung_mit_fehler(speicher)
    adressen_setzen(speicher)
    for groesse in (HANDY, RECHNER):
        async with seite(dienst, browser, groesse, angemeldet=True, pfad="/#/eingang") as s:
            await eingang(s)
            assert not (fehler := await s.evaluate(MASSE)), (groesse, fehler)
            await meldungen_oeffnen(s)
            assert not (fehler := await s.evaluate(MASSE)), (groesse, "Meldungen offen", fehler)


@pytest.mark.parametrize("browser", BROWSER)
@pytest.mark.parametrize("farben", ["light", "dark"])
@pytest.mark.parametrize("groesse", [HANDY, RECHNER])
async def test_barrierefreiheit_im_eingang(dienst, monat, browser, farben, groesse):  # früher AC-11; #191 AC-4; #170 AC-9
    speicher, _ = monat
    meldung_mit_fehler(speicher)
    adressen_setzen(speicher)
    async with seite(dienst, browser, groesse, angemeldet=True, farben=farben, pfad="/#/eingang") as s:
        await eingang(s)
        verstoesse = [(v["id"], v["help"]) for v in (await axe_modul.Axe().run(s)).response["violations"]]
        assert not verstoesse, (farben, verstoesse)
        await meldungen_oeffnen(s)
        verstoesse = [(v["id"], v["help"]) for v in (await axe_modul.Axe().run(s)).response["violations"]]
        assert not verstoesse, (farben, "Meldungen offen", verstoesse)


# ---- „Doch persönlich“ in Meldungen und Rundschreiben (#87) -------------------------------------------------------

@pytest.mark.parametrize("browser", BROWSER)
async def test_doch_persoenlich_und_zuruecknehmen(dienst, monat, browser):  # #87 AC-4, AC-5
    speicher, _ = monat
    rund = speicher.bereiche(anzahl=200)["rundschreiben"]["unterhaltungen"]
    kennung, anzahl = Counter(von(u) for u in rund).most_common(1)[0]
    assert anzahl > 1
    ziel = next(u for u in rund if von(u) == kennung)
    async with seite(dienst, browser, angemeldet=True, pfad="/#/eingang") as s:
        await eingang(s)
        await s.locator(SAMMEL + '[data-bereich="sammel"]').click()
        await s.locator(".bereiche h2.bereich-titel").wait_for()
        zeile = s.locator(".bereiche > ul.eingang > li").filter(has=s.locator(f'a[href="#/unterhaltung/{ziel["id"]}"]'))
        await zeile.get_by_role("button", name=t("web.eingang.doch")).click()
        hinweis = texte.text("de", "web.eingang.doch_hinweis", name=name(ziel))
        await s.get_by_text(hinweis).wait_for()
        assert {"art": kennung[0], "wert": kennung[1]} in speicher.absender_persoenlich_liste()
        # Zurücknehmen: die Festlegung ist aufgehoben, der Bereich lädt neu und zeigt den Absender wieder.
        await s.get_by_role("button", name=t("web.eingang.zuruecknehmen")).click()
        await zeile.get_by_role("button", name=t("web.eingang.doch")).wait_for()
        assert speicher.absender_persoenlich_liste() == []
        # Der ganze Weg: „Doch persönlich“, zurück zur Übersicht, der Absender steht bei „Neu und persönlich“.
        await zeile.get_by_role("button", name=t("web.eingang.doch")).click()
        await s.get_by_text(hinweis).wait_for()
        await s.get_by_role("button", name="‹ " + t("web.eingang.zurueck")).click()
        await s.locator(SAMMEL).first.wait_for()
        neu = verweise(u for u in rund if von(u) == kennung)
        assert set(neu) <= set(await bereich_hrefs(s, 1))


# ---- Kurzfassung in der Zeile (#175, docs/specs/fast/eingang-kurzfassung.md, AC-6) -------------------------------

def mit_claude(speicher) -> dict:
    """Gibt der ersten persönlichen Unterhaltung, die Claude sehen darf, eine Zusammenfassung von Claude."""
    b = speicher.bereiche(anzahl=10)
    for u in b["wartet"]["unterhaltungen"] + b["persoenlich_neu"]["unterhaltungen"]:
        try:
            e = speicher.einordnung_setzen("zusammenfassung", {"unterhaltung": u["id"]}, "", "Fragt nach dem Termin am Dienstag.",
                                           [u["letzte"]["id"]])
        except Exception:  # noqa: BLE001 – für Claude ausgenommen, die nächste nehmen
            continue
        return {**u, "einordnung": e}
    raise AssertionError("keine Unterhaltung für Claude sichtbar")

# ---- Kanal und Verweis ins Original (#170) ---------------------------------------------------------------------------

BEKANNT = ["message://%3Cabc%40beispiel.example%3E", "https://mail.beispiel.example/nachricht/1",
           "whatsapp://send?phone=4917100000001", "sgnl://signal.me/#p/+4917100000002",
           "imessage://ida%40sommer-familie.example", "linkedin://messaging/thread/1"]
UNBEKANNT = ["", "javascript:alert(1)", "data:text/html,x", "ftp://beispiel.example/x"]

# Je Zeile: Dienst-Zeichen (Dienst, Name, Größe), Konto-Zeile und Pfeil (Ziel, Name, Tippfläche, nicht verschachtelt).
ZEILEN_LESEN = """(auswahl) => [...document.querySelectorAll(auswahl)].map((li) => {
  const a = li.querySelector(':scope > a.zeile');
  const z = a.querySelector(':scope > .karte-zeichen > .dienst');
  const pfeile = li.querySelectorAll(':scope > a.original');
  const p = li.querySelector(':scope > a.original');
  const r = p?.getBoundingClientRect();
  return { href: a.getAttribute('href'), dienst: z?.dataset.dienst ?? null,
    name: z?.getAttribute('aria-label') ?? null, rolle: z?.getAttribute('role') ?? null, breite: z ? z.getBoundingClientRect().width : 0,
    konto: a.querySelector('.konto')?.textContent ?? null, pfeile: pfeile.length, verschachtelt: a.querySelectorAll('a').length,
    pfeil: p ? { ziel: p.getAttribute('href'), name: p.getAttribute('aria-label'), titel: p.title, rel: p.rel,
                 fenster: p.target, breite: r.width, hoehe: r.height } : null };
})"""


def adressen_setzen(speicher) -> dict[int, str]:
    """Gibt den letzten Nachrichten der persönlichen Unterhaltungen der Reihe nach bekannte und unbekannte Adressen."""
    b = speicher.bereiche(anzahl=20)
    werte = BEKANNT + UNBEKANNT
    gesetzt = {}
    for i, u in enumerate(b["wartet"]["unterhaltungen"] + b["persoenlich_neu"]["unterhaltungen"]):
        gesetzt[u["id"]] = werte[i % len(werte)]
        speicher.db.execute("UPDATE nachrichten SET adresse = ? WHERE id = ?", (gesetzt[u["id"]], u["letzte"]["id"]))
    return gesetzt


def zeilen_pruefen(zeilen, unterhaltungen, gesetzt):
    """Prüft die gelesenen Zeilen gegen die Unterhaltungen (AC-3 bis AC-6)."""
    nach_verweis = {f"#/unterhaltung/{u['id']}": u for u in unterhaltungen}
    for z in zeilen:
        u = nach_verweis[z["href"]]
        kanal = u["konto"]["kanal"]
        assert (z["dienst"], z["name"], z["rolle"]) == (kanal, t("web.kanal." + kanal), "img"), z  # AC-3, #548: Zeichen mit Namen
        assert z["breite"] == 20, z
        konto = texte.text("de", "web.eingang.konto", name=u["konto"]["bezeichnung"]) if kanal == "mail" else None
        assert z["konto"] == konto, z  # AC-4
        assert z["verschachtelt"] == 0, z
        adresse = gesetzt.get(u["id"], "")
        if adresse in BEKANNT:  # AC-5
            p = z["pfeil"]
            assert z["pfeile"] == 1 and p["ziel"] == adresse and p["name"] == p["titel"] == t("web.eingang.original"), z
            assert set(p["rel"].split()) >= {"noopener", "noreferrer"} and p["fenster"] in ("", "_self"), z
            assert p["breite"] >= 44 and p["hoehe"] >= 44, z
        else:  # AC-6
            assert z["pfeile"] == 0 and z["pfeil"] is None, z


@pytest.mark.parametrize("browser", BROWSER)
@pytest.mark.parametrize("groesse", [HANDY, RECHNER])
async def test_kurzfassung_in_der_zeile(dienst, monat, browser, groesse):  # #175 AC-6
    speicher, _ = monat
    ziel = mit_claude(speicher)
    b = speicher.bereiche(anzahl=20)
    alle = {u["id"]: u for u in b["wartet"]["unterhaltungen"] + b["persoenlich_neu"]["unterhaltungen"]}
    async with seite(dienst, browser, groesse, angemeldet=True, farben="light", pfad="/#/eingang") as s:
        await eingang(s)
        zeilen = s.locator(".bereiche > ul.eingang > li[data-unterhaltung]")
        assert await zeilen.count()
        assert await s.locator(".bereiche .anriss, .bereiche .betreff").count() == 0  # kein Rohauszug, kein Betreff
        for li in await zeilen.all():
            u = alle[int(await li.get_attribute("data-unterhaltung"))]
            text = await li.inner_text()
            if u["titel"]:
                assert text.count(u["titel"]) <= 1, (u["titel"], text)  # kein doppelter Betreff
            if u["letzte"]["auszug"] and len(u["letzte"]["auszug"]) > 140:
                assert u["letzte"]["auszug"] not in text  # Kurzfassung statt Rohtext
            assert await li.locator(".kurz-fuss .zeichen, .kurz-fuss .marke-frage").count() <= 1  # höchstens eine Marke
        zeile = zeilen.filter(has=s.locator(f'a[href="#/unterhaltung/{ziel["id"]}"]'))
        assert "✦" in await zeile.locator(".kurz").inner_text()
        assert "Fragt nach dem Termin am Dienstag." in await zeile.locator(".kurz").inner_text()
        assert t("web.kurz.von_claude") in await zeile.locator(".kurz-fuss").inner_text()
        if os.environ.get("KURZFASSUNG_BILDER") and browser == BROWSER[0]:
            await s.screenshot(path=os.path.join(os.environ["KURZFASSUNG_BILDER"], f"eingang-hell-{groesse['width']}.png"), full_page=True)
        # „Stimmt nicht“: Zusammenfassung verworfen, Handgriff eingetragen, die Zeile fällt auf die Regel-Fassung zurück.
        await zeile.get_by_role("button", name=t("web.kurz.stimmt_nicht")).click()
        await zeile.locator(".kurz-fuss").get_by_text(t("web.kurz.aus_regeln")).wait_for()
        assert await zeile.get_by_role("button", name=t("web.kurz.stimmt_nicht")).count() == 0
        assert "✦" not in await zeile.inner_text()
        for _ in range(40):  # der Handgriff folgt dem Verwerfen
            if handgriffe := speicher.handgriffe(art="stimmt_nicht")["handgriffe"]:
                break
            await s.wait_for_timeout(50)
        assert [h["unterhaltung"] for h in handgriffe] == [ziel["id"]]
        assert next(x for x in speicher.unterhaltungen(anzahl=200)["unterhaltungen"] if x["id"] == ziel["id"])["kurzfassung"]["claude"] is None

@pytest.mark.parametrize("browser", BROWSER)
@pytest.mark.parametrize("groesse", [HANDY, RECHNER])
async def test_kachel_konto_und_pfeil_im_eingang(dienst, monat, browser, groesse):  # #170 AC-3 bis AC-6
    speicher, _ = monat
    gesetzt = adressen_setzen(speicher)
    b = speicher.bereiche(anzahl=20)
    persoenlich = b["wartet"]["unterhaltungen"] + b["persoenlich_neu"]["unterhaltungen"]
    assert {u["konto"]["kanal"] for u in persoenlich} >= {"mail", "whatsapp", "signal", "linkedin"}
    assert set(BEKANNT) | {"", "javascript:alert(1)"} <= set(gesetzt.values())
    async with seite(dienst, browser, groesse, angemeldet=True, pfad="/#/eingang") as s:
        await eingang(s)
        zeilen = await s.evaluate(ZEILEN_LESEN, ".bereiche > ul.eingang > li")
        assert len(zeilen) == len(persoenlich)
        zeilen_pruefen(zeilen, persoenlich, gesetzt)
        pfeile = s.get_by_role("link", name=t("web.eingang.original"), exact=True)
        assert await pfeile.count() == sum(1 for a in gesetzt.values() if a in BEKANNT)
        # Auch die Zeilen in Meldungen und Rundschreiben tragen die Kachel (ohne Adresse: ohne Pfeil).
        await meldungen_oeffnen(s)
        alle = speicher.bereiche(anzahl=200)  # Entwurf A (#293): Fehlerzeilen stehen oben als Band, die Sammelzeile hält den Rest
        meldungen = alle["meldungen"]["nichts_zu_tun"] + alle["rundschreiben"]["unterhaltungen"]
        zeilen_pruefen(await s.evaluate(ZEILEN_LESEN, ".bereiche ul.eingang > li:has(> a.zeile)"), meldungen, gesetzt)


@pytest.mark.parametrize("browser", BROWSER)
async def test_pfeil_oeffnet_nicht_die_unterhaltung(dienst, monat, browser):  # #170 AC-7
    speicher, _ = monat
    gesetzt = adressen_setzen(speicher)
    ziel = next(nummer for nummer, adresse in gesetzt.items() if adresse == BEKANNT[0])
    async with seite(dienst, browser, angemeldet=True, pfad="/#/eingang") as s:
        await eingang(s)
        zeile = s.locator(ZEILEN).filter(has=s.locator(f'a.zeile[href="#/unterhaltung/{ziel}"]')).first
        # Der Test hält nur das Verlassen der Seite an (die Mail-App gibt es im Testbrowser nicht) und zählt Tipps an der Zeile.
        await zeile.evaluate("""(li) => {
          window.zeileGetippt = 0;
          li.addEventListener('click', () => { window.zeileGetippt += 1; });
          li.querySelector('a.original').addEventListener('click', (e) => e.preventDefault());
        }""")
        await zeile.get_by_role("link", name=t("web.eingang.original"), exact=True).click()
        await s.wait_for_timeout(300)
        assert await s.evaluate("location.hash") == "#/eingang"
        assert await s.evaluate("window.zeileGetippt") == 0
        await zeile.locator("a.zeile").click()
        await s.wait_for_function("(h) => location.hash === h", arg=f"#/unterhaltung/{ziel}")


@pytest.mark.parametrize("browser", BROWSER)
@pytest.mark.parametrize("groesse", [HANDY, RECHNER])
async def test_pfeil_sitzt_an_der_vorgesehenen_stelle(dienst, monat, browser, groesse):  # #218
    """Der Pfeil liegt 38 px unter dem oberen Rand der Zeile; die Regel der Seite Unterhaltung darf ihn nicht verschieben."""
    speicher, _ = monat
    adressen_setzen(speicher)
    async with seite(dienst, browser, groesse, angemeldet=True, pfad="/#/eingang") as s:
        await eingang(s)
        lagen = await s.evaluate("""() => [...document.querySelectorAll('.bereiche > ul.eingang > li > a.original')].map((p) => {
          const li = p.parentElement.getBoundingClientRect(), r = p.getBoundingClientRect();
          return {oben: Math.round(r.top - li.top), rechts: Math.round(li.right - r.right), hoehe: Math.round(r.height)};
        })""")
        assert lagen and all(l["oben"] == 38 and l["hoehe"] == 44 for l in lagen), lagen
