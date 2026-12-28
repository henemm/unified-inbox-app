"""Eingang und Unterhaltung nach Entwurf A im echten Browser (Issue #293, Bauschritt 4 von #287): Gruppen nach Dringlichkeit,
Zeile mit Kurzfassung von Claude und höchstens drei Marken, Karte mit der Bewertung, Verlauf als Auszüge, „Stimmt nicht“,
Rückfall-Hinweis. Alle Daten sind erfunden (tests/beispiel.py)."""
import json

import pytest

from inbox import texte
from test_bewertung import _antwort_unterhaltung
from test_eingang_ordnung import _fremd
from test_oberflaeche import BROWSER, HANDY, RECHNER, dienst, seite, t  # noqa: F401 – dienst ist eine Fixture
from test_oberflaeche_eingang import eingang, monat, name  # noqa: F401 – monat ist eine Fixture

ZEILEN = ".bereiche > ul.eingang > li"
SAMMEL = ".bereiche button.sammel"
KURZ = "Sagt den Termin am Donnerstag um 8:30 zu und bittet bis Mittwoch um den Grundriss."


def bewerten(speicher, nummer, einschaetzung, kurz=KURZ, wichtig=False, **mehr):
    belege = [n["id"] for n in speicher.nachrichten(nummer, anzahl=200)["nachrichten"]]
    return speicher.bewertung_setzen(nummer, {"kurzfassung": kurz, "einschaetzung": einschaetzung, "wichtig": wichtig,
                                              "grund": "Frist am Mittwoch", **mehr}, belege)


KERN = [{"art": "frist", "text": "Grundriss schicken", "datum": "2027-01-13"}, {"art": "frist", "text": "später", "datum": "2027-01-20"},
        {"art": "termin", "text": "Do 08:30", "stand": "vorgeschlagen"}, {"art": "anhang", "text": "Statik"}, {"art": "bitte", "text": "Grundriss"}]
ANTWORT = {"beantwortet": "teilweise", "reaktion": "rueckfrage", "am_zug": "du", "offen": "Ist die Bauleitung enthalten?",
           "naechster_schritt": "Beide Fragen beantworten."}


@pytest.mark.parametrize("browser", BROWSER)
@pytest.mark.parametrize("groesse", [HANDY, RECHNER])
async def test_eingang_nach_dringlichkeit_mit_bewertung(dienst, monat, browser, groesse):
    speicher, _ = monat
    alt = speicher.bereiche(anzahl=200)
    sichtbar = {u["id"] for u in speicher.unterhaltungen(anzahl=200, fuer_claude=True)["unterhaltungen"]}
    nummer_antwort, _ = _antwort_unterhaltung(speicher)
    benutzt, frei = {min(speicher._verlauf_ids(nummer_antwort))}, []
    for u in alt["persoenlich_neu"]["unterhaltungen"]:  # je Verlauf eine (#381): Eine Bewertung gilt für den ganzen Verlauf
        if u["id"] in sichtbar and min(speicher._verlauf_ids(u["id"])) not in benutzt:
            frei.append(u)
            benutzt.add(min(speicher._verlauf_ids(u["id"])))
    frei.sort(key=lambda u: len(speicher._verlauf_ids(u["id"])))  # kleine Verläufe zuerst: In einem Verlauf zeigt jede Unterhaltung dieselbe Bewertung
    kenntnis, alarm, braucht = [u["id"] for u in frei[:3]]
    rund = _fremd(speicher)
    bewerten(speicher, braucht, "wartet_auf_dich", kernpunkte=KERN)
    bewerten(speicher, nummer_antwort, "antwort_auf_dich", kurz="Antwort mit zwei Rückfragen.", antwort=ANTWORT)
    bewerten(speicher, kenntnis, "zur_kenntnis", kurz="Sam hat eine Karte für Oma besorgt.")
    bewerten(speicher, alarm, "meldung_braucht_dich", kurz="Zahlung fehlgeschlagen, bis Freitag sonst Sperre.")
    bewerten(speicher, rund, "rundschreiben", kurz="Newsletter der Bücherei.")
    ohne = frei[3]  # ein weiterer Verlauf ohne Bewertung
    async with seite(dienst, browser, groesse, angemeldet=True, pfad="/#/eingang") as s:
        await eingang(s)
        gruppen = [await h.inner_text() for h in await s.locator(".bereiche > h2.abschnitt > span:first-child").all()]
        assert gruppen[:2] == [t("web.eingang.gruppe_braucht_dich"), t("web.eingang.gruppe_antworten")]
        # Band: Betreff, dann die Kurzfassung von Claude mit ✦.
        band = s.locator(".bereiche a.alarm").filter(has_text="Zahlung fehlgeschlagen, bis Freitag")
        assert await band.count() == 1 and "✦" in await band.inner_text()
        zeile = s.locator(ZEILEN).filter(has=s.locator(f'a[href="#/unterhaltung/{braucht}"]'))
        text = await zeile.inner_text()
        assert KURZ in text and "✦" in await zeile.locator(".kurz").inner_text()
        marken = [await m.inner_text() for m in await zeile.locator(".kurz-fuss .marke").all()]
        assert len(marken) == 3 and marken[0].startswith("bis ") and "13.01." in marken[0]  # früheste Frist, höchstens drei
        assert marken[1] == texte.text("de", "web.marke.termin_vorgeschlagen", text="Do 08:30")  # Vorgang fehlt ohne Daten, dann Anhang
        assert marken[2] == texte.text("de", "web.marke.anhang", text="Statik")
        assert t("web.kurz.von_claude") in await zeile.locator(".kurz-fuss").inner_text()
        # Antwort: Marke „du bist dran“.
        z2 = s.locator(ZEILEN).filter(has=s.locator(f'a[href="#/unterhaltung/{nummer_antwort}"]'))
        assert texte.text("de", "web.marke.du_dran", reaktion=t("web.reaktion.rueckfrage")) in await z2.locator(".kurz-fuss").inner_text()
        # Sammelzeilen mit einem Satz von Claude; Rundschreiben nicht beteuert, solange Zeilen unbewertet sind.
        zk = s.locator(SAMMEL + '[data-bereich="zur_kenntnis"]')
        assert t("web.eingang.gruppe_zur_kenntnis") + " · 1" in await zk.inner_text()
        assert texte.text("de", "web.eingang.zur_kenntnis_satz", texte="Sam hat eine Karte für Oma besorgt.") in await zk.inner_text()
        assert t("web.eingang.sammel_nichts") not in await s.locator(SAMMEL + '[data-bereich="sammel"]').inner_text()
        # Zeile ohne Bewertung: Regel-Fassung mit Hinweis.
        z3 = s.locator(ZEILEN).filter(has=s.locator(f'a[href="#/unterhaltung/{ohne["id"]}"]'))
        assert t("web.kurz.aus_regeln") in await z3.locator(".kurz-fuss").inner_text()
        assert await z3.locator(".kurz-fuss .marke").count() == 0
        # Eine für Claude ausgenommene Unterhaltung verspricht nichts.
        versteckt = next((u for u in alt["persoenlich_neu"]["unterhaltungen"] if u["id"] not in sichtbar), None)
        if versteckt:
            z4 = s.locator(ZEILEN).filter(has=s.locator(f'a[href="#/unterhaltung/{versteckt["id"]}"]'))
            herkunft = await z4.locator(".kurz-fuss").inner_text()
            assert t("web.kurz.aus_regeln_allein") in herkunft and "Claude kommt" not in herkunft
        # Kein Seitwärtsrollen.
        assert not await s.evaluate("document.documentElement.scrollWidth > document.documentElement.clientWidth")


@pytest.mark.parametrize("browser", BROWSER)
async def test_sammelzeile_steht_auch_wenn_alles_bewertet_ist(dienst, monat, browser):
    speicher, _ = monat
    sichtbar = {u["id"] for u in speicher.unterhaltungen(anzahl=200, fuer_claude=True)["unterhaltungen"]}
    b = speicher.bereiche(anzahl=200)
    sammel = b["rundschreiben"]["unterhaltungen"] + b["meldungen"]["nichts_zu_tun"]
    if any(u["id"] not in sichtbar for u in sammel):
        pytest.skip("im Beispiel sind nicht alle Rundschreiben für Claude sichtbar")  # nur bewertbar, was Claude sehen darf
    for u in sammel:
        bewerten(speicher, u["id"], "rundschreiben", kurz="Rundschreiben.")
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad="/#/eingang") as s:
        await eingang(s)
        assert await s.locator(SAMMEL + '[data-bereich="sammel"]').count() == 1  # Sammelzeile ganz unten (#448), ohne Zusicherung


@pytest.mark.parametrize("browser", BROWSER)
async def test_stimmt_nicht_in_der_zeile_nimmt_die_bewertung_zurueck(dienst, monat, browser):
    speicher, _ = monat
    sichtbar = {u["id"] for u in speicher.unterhaltungen(anzahl=200, fuer_claude=True)["unterhaltungen"]}
    ziel = next(u["id"] for u in speicher.bereiche(anzahl=200)["persoenlich_neu"]["unterhaltungen"]  # Rundschreiben bleiben Rundschreiben
                if u["id"] in sichtbar)
    bewertung = bewerten(speicher, ziel, "zur_kenntnis")
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad="/#/eingang") as s:
        await eingang(s)
        await s.locator(SAMMEL + '[data-bereich="zur_kenntnis"]').click()
        zeile = s.locator(".bereiche > ul.eingang > li").filter(has=s.locator(f'a[href="#/unterhaltung/{ziel}"]'))
        assert KURZ in await zeile.inner_text()
        await zeile.get_by_role("button", name=t("web.kurz.stimmt_nicht")).click()
        await zeile.locator(".kurz-fuss").get_by_text(t("web.kurz.aus_regeln")).wait_for()
        assert KURZ not in await zeile.inner_text() and "✦" not in await zeile.inner_text()
    stand = speicher.db.execute("SELECT stand FROM bewertungen WHERE id = ?", (bewertung["id"],)).fetchone()[0]
    assert stand == "verworfen" and speicher.bewertung(ziel) is None


@pytest.mark.parametrize("browser", BROWSER)
@pytest.mark.parametrize("groesse", [HANDY, RECHNER])
async def test_unterhaltung_mit_karte_und_auszuegen(dienst, monat, browser, groesse):
    speicher, _ = monat
    ziel, belege = _antwort_unterhaltung(speicher)
    bewerten(speicher, ziel, "antwort_auf_dich", kurz="Antwort mit zwei Rückfragen.", antwort=ANTWORT)
    nachrichten = speicher.nachrichten(ziel, anzahl=50)["nachrichten"]
    async with seite(dienst, browser, groesse, angemeldet=True, pfad=f"/#/unterhaltung/{ziel}") as s:
        karte = s.locator("section.bewertung")
        await karte.wait_for()
        text = await karte.inner_text()
        for erwartet in (t("web.bewertung.beantwortet"), t("web.bewertung.beantwortet_teilweise"), ANTWORT["offen"], t("web.bewertung.am_zug"),
                         t("web.bewertung.am_zug_du"), t("web.bewertung.naechster"), ANTWORT["naechster_schritt"], "Frist am Mittwoch"):
            assert erwartet in text, erwartet
        assert text.startswith("✦ Claude: ") and "✦" in text
        assert await karte.get_by_role("button", name=t("web.unterhaltung.stimmt_nicht")).is_visible()
        assert await karte.get_by_role("button", name=t("web.handgriff.spaeter")).is_visible()
        assert await karte.locator(".belege button.beleg").count() == len(belege)  # jeder Beleg ein Verweis
        # Verlauf als Auszüge; das Original erscheint auf Tipp (Tipp auf die Blase, dann „Original zeigen“, #546).
        langer = next((n for n in nachrichten if len((n["text"] or "").strip()) > len(n["auszug"]) + 5), None)
        if langer:
            artikel = s.locator(f'article[data-id="{langer["id"]}"]')
            assert await artikel.locator(".original-text").is_hidden()
            await artikel.locator(".auszug").click()
            await artikel.get_by_role("button", name=t("web.unterhaltung.original_zeigen")).click()
            assert await artikel.locator(".original-text").is_visible()
            await artikel.get_by_role("button", name=t("web.unterhaltung.original_verbergen")).click()
            assert await artikel.locator(".original-text").is_hidden()
        assert not await s.evaluate("document.documentElement.scrollWidth > document.documentElement.clientWidth")
        # Beleg springt zur Nachricht.
        await karte.locator(".belege button.beleg").first.click()
        await s.locator("article.markiert").wait_for()
        # „Stimmt nicht“: Karte weg, Verlauf wieder vollständig.
        await karte.get_by_role("button", name=t("web.unterhaltung.stimmt_nicht")).click()
        await karte.wait_for(state="detached")
        await s.wait_for_function("() => document.querySelectorAll('.original-text').length === 0")
        if groesse == RECHNER:  # die Zeile in der Liste daneben zeigt wieder die Fassung aus festen Regeln
            zeile = s.locator(f'.bereiche li[data-unterhaltung="{ziel}"] .kurz-fuss')
            await zeile.get_by_text(t("web.kurz.aus_regeln")).wait_for()
            assert "✦" not in await zeile.inner_text()
        for _ in range(40):  # der Handgriff „Stimmt nicht“ folgt dem Verwerfen
            if speicher.handgriffe(art="stimmt_nicht")["handgriffe"]:
                break
            await s.wait_for_timeout(50)
        assert [h["unterhaltung"] for h in speicher.handgriffe(art="stimmt_nicht")["handgriffe"]] == [ziel]
    assert speicher.bewertung(ziel) is None


@pytest.mark.parametrize("browser", BROWSER)
async def test_ohne_bewertung_bleibt_die_unterhaltung_wie_bisher(dienst, monat, browser):
    speicher, _ = monat
    ziel, _ = _antwort_unterhaltung(speicher)
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad=f"/#/unterhaltung/{ziel}") as s:
        await s.locator("article.nachricht").first.wait_for()
        assert await s.locator("section.bewertung").count() == 0 and await s.locator(".original-text").count() == 0


@pytest.mark.parametrize("browser", BROWSER)
async def test_vorgang_und_extrakt_erscheinen_ohne_umbau_sobald_der_dienst_sie_liefert(dienst, monat, browser):
    """Die Daten dazu kommen mit #295/#296; die Seite blendet ein, was der Dienst liefert, und lässt es sonst weg."""
    speicher, _ = monat
    ziel, _ = _antwort_unterhaltung(speicher)
    bewerten(speicher, ziel, "antwort_auf_dich", antwort=ANTWORT, kernpunkte=[{"art": "frist", "text": "x", "datum": "2027-01-13"}])

    async def unterhaltung(route):
        antwort = await route.fetch()
        daten = await antwort.json()
        daten["unterhaltung"]["vorgang"] = {"name": "Nordlicht"}
        daten["unterhaltung"]["bewertung"]["hinweis"] = "Hinweis von Claude, erfunden."
        await route.fulfill(response=antwort, body=json.dumps(daten))

    async def nachrichten(route):
        antwort = await route.fetch()
        daten = await antwort.json()
        daten["nachrichten"][0]["extrakt"] = {"text": "Extrakt von Claude, erfunden."}
        await route.fulfill(response=antwort, body=json.dumps(daten))

    async with seite(dienst, browser, HANDY, angemeldet=True, pfad="/", worker=False) as s:
        await s.route(f"**/api/unterhaltungen/{ziel}", unterhaltung)
        await s.route(f"**/api/unterhaltungen/{ziel}/verlauf/nachrichten*", nachrichten)
        await s.goto(s.url.split("#")[0] + f"#/unterhaltung/{ziel}")
        await s.locator("section.bewertung").wait_for()
        assert texte.text("de", "web.marke.vorgang", name="Nordlicht") in await s.locator(".detail").inner_text()
        karte = await s.locator("section.bewertung").inner_text()
        assert texte.text("de", "web.bewertung.hinweis") + ": Hinweis von Claude, erfunden." in karte
        assert "✦ Extrakt von Claude, erfunden." in await s.locator("article.nachricht .auszug").first.inner_text()


def _detail_unten(s):
    """Unterkante des untersten sichtbaren Inhalts der Unterhaltung nach dem Scrollen ganz nach unten, Oberkante der Leiste."""
    return s.evaluate("""() => {
      window.scrollTo(0, document.documentElement.scrollHeight);
      const unten = Math.max(...[...document.querySelectorAll('.detail *')].filter((e) => e.getBoundingClientRect().height > 0)
        .map((e) => e.getBoundingClientRect().bottom));
      return [unten, document.querySelector('nav').getBoundingClientRect().top];
    }""")


@pytest.mark.parametrize("browser", BROWSER)
@pytest.mark.parametrize("groesse", [HANDY, RECHNER])
async def test_bewertete_unterhaltung_hat_nur_eine_leiste_in_der_karte(dienst, monat, browser, groesse):
    speicher, _ = monat
    ziel, _ = _antwort_unterhaltung(speicher)
    bewerten(speicher, ziel, "antwort_auf_dich", kurz="Antwort mit zwei Rückfragen.", antwort=ANTWORT)
    async with seite(dienst, browser, groesse, angemeldet=True, pfad=f"/#/unterhaltung/{ziel}") as s:
        karte = s.locator("section.bewertung")
        await karte.wait_for()
        # Wie im Entwurf A: keine zweite Leiste über der Karte, „Später“ steht nur einmal da.
        assert await s.locator(".unterhaltung > .handgriffe").count() == 0
        assert await s.locator(".unterhaltung").get_by_role("button", name=t("web.handgriff.spaeter")).count() == 1
        # Die Handgriffe gehen nicht verloren: sie stehen in der Karte, bei „Stimmt nicht“.
        for art in ("erledigt", "spaeter", "wichtig"):
            assert await karte.locator(f'button[data-art="{art}"]').count() == 1, art
        assert await karte.locator('button[data-art$="persoenlich"]').count() == 1  # Nicht persönlich oder Doch persönlich
        assert await karte.get_by_role("button", name=t("web.unterhaltung.stimmt_nicht")).is_visible()
        # Ohne Bewertung (nach „Stimmt nicht“) steht die Leiste wieder über dem Verlauf.
        await karte.get_by_role("button", name=t("web.unterhaltung.stimmt_nicht")).click()
        await karte.wait_for(state="detached")
        await s.locator(".unterhaltung > .handgriffe button[data-art=\"erledigt\"]").wait_for()


@pytest.mark.parametrize("browser", BROWSER)
async def test_am_handy_verdeckt_die_leiste_nicht_das_ende_der_unterhaltung(dienst, monat, browser):
    speicher, _ = monat
    ziel, _ = _antwort_unterhaltung(speicher)
    bewerten(speicher, ziel, "antwort_auf_dich", kurz="Antwort mit zwei Rückfragen.", antwort=ANTWORT)
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad=f"/#/unterhaltung/{ziel}") as s:
        await s.locator("section.bewertung").wait_for()
        await s.locator("article").last.wait_for()
        unten, leiste = await _detail_unten(s)
        assert unten + 16 <= leiste, (unten, leiste)  # mit Luft zur schwebenden Leiste


@pytest.mark.parametrize("browser", BROWSER)
async def test_am_rechner_zeigt_die_rechte_spalte_die_erste_unterhaltung_wie_im_entwurf(dienst, monat, browser):
    speicher, _ = monat
    async with seite(dienst, browser, RECHNER, angemeldet=True, pfad="/#/eingang") as s:
        await eingang(s)
        erste = s.locator(".bereiche li[data-unterhaltung]").first
        nummer = await erste.get_attribute("data-unterhaltung")
        await s.locator(".detail .unterhaltung h1").wait_for()
        assert await s.locator(f'.detail .kopf-unterhaltung').count() == 1
        assert await erste.locator("a.zeile").get_attribute("aria-current") == "true"
        assert await s.evaluate("location.hash") == "#/eingang"  # die Vorschau ändert die Adresse nicht
        # Eine andere Zeile öffnet wie bisher ihre Unterhaltung.
        zweite = s.locator(".bereiche li[data-unterhaltung]").nth(1)
        await zweite.locator("a.zeile").click()
        await s.wait_for_function("(n) => location.hash === '#/unterhaltung/' + n", arg=await zweite.get_attribute("data-unterhaltung"))
        assert nummer != await zweite.get_attribute("data-unterhaltung")


@pytest.mark.parametrize("browser", BROWSER)
async def test_am_handy_bleibt_die_rechte_spalte_weg_ohne_wahl(dienst, monat, browser):
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad="/#/eingang") as s:
        await eingang(s)
        assert await s.locator(".detail .unterhaltung").count() == 0


@pytest.mark.parametrize("browser", BROWSER)
async def test_eingang_neueste_zuerst_ist_vorgabe_umschalter_merkt_die_wahl(dienst, monat, browser):  # #357
    speicher, _ = monat
    alt = speicher.bereiche(anzahl=200)
    sichtbar = {u["id"] for u in speicher.unterhaltungen(anzahl=200, fuer_claude=True)["unterhaltungen"]}
    direkt = next(u["id"] for u in alt["persoenlich_neu"]["unterhaltungen"] if u["id"] in sichtbar and u["art"] == "direkt")
    bewerten(speicher, direkt, "rundschreiben", kurz="Bietet eine Schulung an.", wichtig=True)
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad="/#/eingang", ansicht="neueste") as s:
        await eingang(s)
        # Vorgabe: eine Liste nach Zeit, keine Gruppen; Rundschreiben und Werbung stehen unten in der Sammelzeile (#448).
        assert await s.locator(".bereiche > h2.abschnitt").count() == 1  # nur „Gesammelt“
        zeiten = await s.locator(ZEILEN + " time").evaluate_all("els => els.map((e) => e.dateTime)")
        assert zeiten == sorted(zeiten, reverse=True)
        assert await s.locator(f'.bereiche a.zeile[href="#/unterhaltung/{direkt}"]').count() == 0
        knopf = s.locator(".ansicht button")
        assert [await k.inner_text() for k in await knopf.all()] == [t("web.eingang.ansicht_neueste"), t("web.eingang.ansicht_dringlichkeit")]
        assert await s.locator('.ansicht button[data-ansicht="neueste"]').get_attribute("aria-pressed") == "true"
        # Umschalten zeigt die Gruppen; die Werbung steht in der geöffneten Sammelzeile, mit Marke.
        await s.locator('.ansicht button[data-ansicht="dringlichkeit"]').click()
        await s.wait_for_selector(".bereiche > h2.abschnitt")
        await s.locator('.bereiche button.sammel[data-bereich="sammel"]').click()
        assert t("web.eingang.marke_sammel_claude") in await s.locator(f'li:has(a[href="#/unterhaltung/{direkt}"])').first.inner_text()
        await s.locator(".bereich-zurueck").click()
        # Die Wahl bleibt nach dem Neuladen.
        await s.reload()
        await s.wait_for_selector(".bereiche > h2.abschnitt")
        assert await s.locator('.ansicht button[data-ansicht="dringlichkeit"]').get_attribute("aria-pressed") == "true"
