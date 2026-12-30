"""„Wer ist das?“ auf der Seite der Person im echten Browser (Issue #89, docs/specs/fast/web-app-wer-ist-das.md).

LinkedIn-Treffer bestätigen oder ablehnen, auf Tipp nachschlagen und das Nachgeschlagene mit Quellen prüfen. Alle Namen,
Profile und Quellen sind erfunden; die Suche ist ein Ersatz, nichts geht nach außen.
"""
import json
import socket
import threading
from datetime import date, timedelta

import pytest
from aiohttp import web

import beispiel
from inbox import texte
from inbox.dienst import ANMELDUNG, app_bauen
from inbox.einstellungen import Einstellungen
from test_dienst import SCHLUESSEL
from test_linkedin_abgleich import ERIKA, ERIKA_MAIL, ERIKA_PROFIL, kontakte, mail, person_von
from test_nachschlagen import QUELLE_1, QUELLE_2, ErsatzSuche
from test_oberflaeche import BROWSER, HANDY, RECHNER, axe_modul, seite, sitzung_aus_kopf, t

FIRMA = "musterfrau-holzbau"  # aus der Mailadresse
ANDERE = ("Erika Anna Musterfrau", "erika-anna-musterfrau", "2021-07-01")
MONAT = "Mai 2024"  # Tag der Verbindung 2024-05-03, deutsch als Monat und Jahr


def vor(schluessel: str) -> str:
    """Der feste Teil eines Textes vor dem ersten Platzhalter."""
    return texte.KATALOGE["de"][schluessel].split("{")[0].strip()


@pytest.fixture
def suche():
    return ErsatzSuche()


@pytest.fixture
async def dienst(speicher, suche):
    """(Adresse, Anmeldung) eines echten Dienstes mit Ersatz-Suche auf einem freien lokalen Port."""
    with socket.socket() as so:
        so.bind(("127.0.0.1", 0))
        port = so.getsockname()[1]
    adresse = f"http://localhost:{port}"
    app = app_bauen(Einstellungen(daten=":memory:", schluessel=SCHLUESSEL, adresse=adresse), speicher, internetsuche=suche)
    app.middlewares.insert(0, sitzung_aus_kopf)
    runner = web.AppRunner(app)
    await runner.setup()
    await web.TCPSite(runner, "127.0.0.1", port).start()
    yield adresse, app[ANMELDUNG]
    await runner.cleanup()


def welt(speicher, *treffer):
    """Ein Postfach mit einer Mail von Erika und LinkedIn-Kontakten (erfunden). Antwort: Nummer der Person."""
    post = speicher.konto_anlegen({"kanal": "mail", "kurzname": "mail", "bezeichnung": "Mail"})["id"]
    konto = speicher.konto_anlegen({"kanal": "linkedin", "kurzname": "linkedin", "bezeichnung": "LinkedIn"})["id"]
    speicher.eigene_kennung_anlegen({"art": "mail", "wert": "robin@keller.example"})
    mail(speicher, post, ERIKA_MAIL, ERIKA, "Vertraulich: Angebot, Telefon 0171 3920055.")
    kontakte(speicher, konto, *(treffer or [(ERIKA, ERIKA_PROFIL, "2024-05-03")]))
    return person_von(speicher, ERIKA_MAIL)["id"]


@pytest.fixture
def erika(speicher):
    return speicher, welt(speicher)


def wer(s):
    return s.locator('[data-abschnitt="wer"]')


async def oeffnen(s):
    await wer(s).wait_for()
    await wer(s).locator(".wer-nachschlagen").wait_for()


# ---- AC-1: Stelle auf der Seite ---------------------------------------------------------------------------------------

@pytest.mark.parametrize("browser", BROWSER)
async def test_bereich_steht_nach_den_terminen(dienst, speicher, browser):  # AC-1
    tag = date.today() - timedelta(days=27)
    nummern = beispiel.anlegen(speicher, (tag - timedelta(days=tag.weekday())).isoformat())
    nr = nummern["personen"]["Ida Sommer"]
    assert speicher.termine(person=nr)
    async with seite(dienst, browser, RECHNER, angemeldet=True, pfad=f"/#/personen/{nr}") as s:
        await wer(s).wait_for()
        await s.locator('[data-abschnitt="termine"]').wait_for()
        namen = await s.evaluate("() => [...document.querySelectorAll('[data-abschnitt]')].map((e) => e.dataset.abschnitt)")
        assert namen[:2] == ["hinweis", "woher"] and namen.index("termine") + 1 == namen.index("wer")
        assert await wer(s).locator("h2").first.inner_text() == t("web.person.wer.titel")


# ---- AC-2, AC-3: LinkedIn-Treffer -------------------------------------------------------------------------------------

@pytest.mark.parametrize("browser", BROWSER)
async def test_vermuteter_treffer_und_passt(dienst, erika, browser):  # AC-2, AC-3, AC-9
    speicher, pid = erika
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad=f"/#/personen/{pid}") as s:
        await oeffnen(s)
        karte = wer(s).locator(".wer-treffer")
        assert await karte.count() == 1
        text = await karte.inner_text()
        for teil in (t("web.person.wer.marke"), ERIKA, t("web.person.wer.vermutet"),
                     texte.text("de", "web.person.wer.verbunden", monat=MONAT), t("web.person.wer.warum_genau")):
            assert teil in text
        assert t("web.person.wer.mehrdeutig") not in await wer(s).inner_text()
        await karte.get_by_role("button", name=t("web.person.wer.falsch")).wait_for()
        await karte.get_by_role("button", name=t("web.person.wer.passt")).click()
        await wer(s).get_by_text(t("web.person.wer.verknuepft")).wait_for()
        text = await wer(s).locator(".wer-treffer").inner_text()
        assert ERIKA in text and t("web.person.wer.bestaetigt") in text and t("web.person.wer.vermutet") not in text
        assert texte.text("de", "web.person.wer.verbunden", monat=MONAT) in text
        assert await wer(s).locator(".wer-treffer button").count() == 0
        await s.get_by_text(ERIKA_PROFIL).first.wait_for()  # das Profil steht unter den Kennungen
    assert ("linkedin", ERIKA_PROFIL) in {(k["art"], k["wert"]) for k in speicher.person(pid)["kennungen"]}


@pytest.mark.parametrize("browser", BROWSER)
async def test_falsche_person_laesst_den_treffer_verschwinden(dienst, erika, browser):  # AC-3, AC-9
    speicher, pid = erika
    async with seite(dienst, browser, RECHNER, angemeldet=True, pfad=f"/#/personen/{pid}") as s:
        await oeffnen(s)
        await wer(s).locator(".wer-treffer").get_by_role("button", name=t("web.person.wer.falsch")).click()
        await s.wait_for_function("() => !document.querySelector('[data-abschnitt=wer] .wer-treffer')")
        await s.reload()
        await oeffnen(s)
        assert await wer(s).locator(".wer-treffer").count() == 0
        assert t("web.person.wer.vermutet") not in await wer(s).inner_text()
    assert [x["stand"] for x in speicher.person(pid)["linkedin"]] == ["abgelehnt"]


@pytest.mark.parametrize("browser", BROWSER)
async def test_mehrere_treffer_mit_hinweis_und_keiner_vorgewaehlt(dienst, speicher, browser):  # AC-2
    pid = welt(speicher, (ERIKA, ERIKA_PROFIL, "2024-05-03"), ANDERE)
    async with seite(dienst, browser, RECHNER, angemeldet=True, pfad=f"/#/personen/{pid}") as s:
        await oeffnen(s)
        assert t("web.person.wer.mehrdeutig") in await wer(s).inner_text()
        karten = wer(s).locator(".wer-treffer")
        assert await karten.count() == 2
        texte_karten = [await karten.nth(i).inner_text() for i in range(2)]
        assert any(t("web.person.wer.warum_aehnlich") in x for x in texte_karten)
        assert any(t("web.person.wer.warum_genau") in x for x in texte_karten)
        for i in range(2):
            assert t("web.person.wer.vermutet") in texte_karten[i] and t("web.person.wer.verknuepft") not in texte_karten[i]
            assert await karten.nth(i).get_by_role("button", name=t("web.person.wer.passt")).count() == 1
        assert await wer(s).locator("[aria-pressed=true], [aria-checked=true], [aria-selected=true], :checked").count() == 0


# ---- AC-4, AC-5: Nachschlagen auf Tipp --------------------------------------------------------------------------------

@pytest.mark.parametrize("browser", BROWSER)
async def test_nachschlagen_mit_geaenderten_suchwoertern_und_entscheiden(dienst, erika, suche, browser):  # AC-4, AC-5, AC-9
    speicher, pid = erika
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad=f"/#/personen/{pid}") as s:
        await oeffnen(s)
        teil = wer(s).locator(".wer-nachschlagen")
        text = await teil.inner_text()
        for stueck in (t("web.person.wer.leer"), t("web.person.wer.gesucht"), ERIKA, FIRMA, t("web.person.wer.hinweis")):
            assert stueck in text
        assert suche.aufrufe == []  # nichts geht vor dem Tipp hinaus
        await teil.get_by_role("button", name=t("web.person.wer.aendern")).click()
        await teil.get_by_label(t("web.person.wer.name")).fill("Erika M.")
        await teil.get_by_label(t("web.person.wer.firma")).fill("Holzbau Nord")
        assert suche.aufrufe == []
        await teil.get_by_role("button", name=t("web.person.wer.los")).click()
        kasten = wer(s).locator(".wer-ergebnis")
        await kasten.wait_for()
        assert suche.aufrufe == [(("Erika M.", "Holzbau Nord"), {})]
        text = await kasten.inner_text()
        for stueck in (t("web.person.wer.nachgeschlagen"), t("web.person.von_claude"), t("web.person.wer.ungeprueft"),
                       "Geschäftsführerin", "Beispiel Holzbau GmbH", "Gewann 2026 einen Preis für Holzbau.",
                       texte.text("de", "web.person.wer.quelle", quelle=QUELLE_1), texte.text("de", "web.person.wer.quelle", quelle=QUELLE_2),
                       "Ob sie auch die Musterfrau aus dem Vereinsregister ist.", vor("web.person.wer.am")):
            assert stueck in text, stueck
        await kasten.get_by_role("button", name=t("web.person.wer.falsch")).wait_for()
        await kasten.get_by_role("button", name=t("web.person.wer.passt")).click()
        await kasten.get_by_role("button", name=t("web.person.wer.stimmt_nicht")).wait_for()
        assert t("web.person.wer.bestaetigt") in await kasten.inner_text()
        assert t("web.person.wer.ungeprueft") not in await kasten.inner_text()
        await kasten.get_by_role("button", name=t("web.person.wer.stimmt_nicht")).click()
        await teil.get_by_text(t("web.person.wer.leer")).wait_for()
        assert await wer(s).locator(".wer-ergebnis").count() == 0
        await teil.get_by_role("button", name=t("web.person.wer.los")).wait_for()  # neues Nachschlagen ist möglich
    assert speicher.person(pid)["nachgeschlagen"] is None


@pytest.mark.parametrize("browser", BROWSER)
async def test_falsche_person_beim_nachgeschlagenen_fuehrt_zurueck(dienst, erika, browser):  # AC-5, AC-9
    speicher, pid = erika
    speicher.nachschlagen(pid, ERIKA, FIRMA, ErsatzSuche())
    async with seite(dienst, browser, RECHNER, angemeldet=True, pfad=f"/#/personen/{pid}") as s:
        await wer(s).locator(".wer-ergebnis").wait_for()
        await wer(s).locator(".wer-ergebnis").get_by_role("button", name=t("web.person.wer.falsch")).click()
        await wer(s).get_by_text(t("web.person.wer.leer")).wait_for()
        await s.reload()
        await oeffnen(s)
        assert await wer(s).locator(".wer-ergebnis").count() == 0
        await wer(s).get_by_role("button", name=t("web.person.wer.los")).wait_for()
    assert speicher.person(pid)["nachgeschlagen"] is None


# ---- AC-7: Sperre, Fehler, LinkedIn-Verweis ---------------------------------------------------------------------------

@pytest.mark.parametrize("browser", BROWSER)
async def test_gesperrte_person_hat_keinen_knopf(dienst, erika, suche, browser):  # AC-7
    speicher, pid = erika
    speicher.person_aendern(pid, {"nicht_fuer_claude": True})
    async with seite(dienst, browser, RECHNER, angemeldet=True, pfad=f"/#/personen/{pid}") as s:
        await wer(s).get_by_text(t("web.person.wer.gesperrt")).wait_for()
        assert await wer(s).get_by_role("button", name=t("web.person.wer.los")).count() == 0
    assert suche.aufrufe == []


@pytest.mark.parametrize("browser", BROWSER)
async def test_fehler_der_suche_erscheint_im_bereich_und_aendert_nichts(dienst, erika, suche, browser):  # AC-4, AC-7
    speicher, pid = erika
    frei = threading.Event()
    suche.waehrenddessen = lambda: frei.wait(10)
    suche.urls = []  # ohne gefundene Quelle wird das Ergebnis abgelehnt
    try:
        async with seite(dienst, browser, RECHNER, angemeldet=True, pfad=f"/#/personen/{pid}") as s:
            await oeffnen(s)
            knopf = wer(s).get_by_role("button", name=t("web.person.wer.los"))
            await knopf.click()
            gesperrt = wer(s).get_by_role("button", name=t("web.person.wer.laeuft"))
            await gesperrt.wait_for()
            assert await gesperrt.is_disabled()
            frei.set()
            await wer(s).get_by_text(texte.text("de", "fehler.ohne_quelle")).wait_for()
            text = await wer(s).inner_text()
            assert t("web.person.wer.leer") in text and ERIKA in text
            assert await wer(s).locator(".wer-ergebnis").count() == 0
            await wer(s).get_by_role("button", name=t("web.person.wer.los")).wait_for()
            assert not await wer(s).get_by_role("button", name=t("web.person.wer.los")).is_disabled()
    finally:
        frei.set()
    assert speicher.person(pid)["nachgeschlagen"] is None and len(suche.aufrufe) == 1


@pytest.mark.parametrize("browser", BROWSER)
async def test_linkedin_verweis_oeffnet_nur_in_neuem_tab(dienst, erika, browser):  # AC-7
    speicher, pid = erika
    verweis = speicher.person(pid)["linkedin_suche"]
    async with seite(dienst, browser, RECHNER, angemeldet=True, pfad=f"/#/personen/{pid}") as s:
        fremd = []
        s.on("request", lambda r: fremd.append(r.url) if not r.url.startswith(dienst[0]) else None)
        await oeffnen(s)
        link = wer(s).get_by_role("link", name=t("web.person.wer.linkedin"))
        assert await link.get_attribute("href") == verweis
        assert await link.get_attribute("target") == "_blank"
        assert set((await link.get_attribute("rel")).split()) >= {"noopener", "noreferrer"}
        assert fremd == []


# ---- AC-8: Texte, Skripte und Quellen ---------------------------------------------------------------------------------

SKRIPT = '<img src=x onerror="window.__boese=1"><script>window.__boese=2</script>'


@pytest.mark.parametrize("browser", BROWSER)
async def test_skript_im_ergebnis_laeuft_nicht_und_fremde_quelle_ist_kein_link(dienst, erika, browser):  # AC-8
    speicher, pid = erika
    ergebnis = {"rolle": {"text": "Leitung " + SKRIPT, "quelle": QUELLE_1},
                "firma": {"text": "Beispiel GmbH", "quelle": "javascript:window.__boese=3"},
                "hintergrund": None, "unklar": [{"text": SKRIPT, "quelle": "data:text/html,boese"}]}
    speicher.db.execute("INSERT INTO nachschlagen (person_id, am, name, firma, stand, ergebnis, wer) VALUES (?, ?, ?, ?, 'ungeprueft', ?, 'ich')",
                        (pid, "2026-12-01T10:00:00Z", ERIKA + " " + SKRIPT, FIRMA, json.dumps(ergebnis)))
    speicher.db.commit()
    async with seite(dienst, browser, RECHNER, angemeldet=True, pfad=f"/#/personen/{pid}") as s:
        kasten = wer(s).locator(".wer-ergebnis")
        await kasten.wait_for()
        text = await kasten.inner_text()
        assert SKRIPT in text and "javascript:window.__boese=3" in text and "data:text/html,boese" in text
        assert await s.evaluate("() => window.__boese") is None
        assert await wer(s).locator("img, script").count() == 0
        assert await wer(s).locator('a[href^="javascript"], a[href^="data"]').count() == 0
        quelle = kasten.locator(f'a[href="{QUELLE_1}"]')
        assert await quelle.count() == 1 and await quelle.inner_text() == QUELLE_1
        assert set((await quelle.get_attribute("rel")).split()) >= {"noopener", "noreferrer"}


def test_alle_texte_stehen_in_beiden_katalogen():  # AC-8
    de = {k for k in texte.KATALOGE["de"] if k.startswith("web.person.wer.")}
    en = {k for k in texte.KATALOGE["en"] if k.startswith("web.person.wer.")}
    erwartet = {"titel", "marke", "vermutet", "verbunden", "anfrage_ich", "anfrage_ich_am", "anfrage_person", "anfrage_person_am", "warum_genau", "warum_aehnlich", "mehrdeutig", "passt", "falsch",
                "verknuepft", "bestaetigt", "leer", "gesucht", "nur_name", "hinweis", "los", "aendern", "laeuft", "name",
                "firma", "abbrechen", "linkedin", "gesperrt", "nachgeschlagen", "ungeprueft", "quelle", "unklar", "am",
                "stimmt_nicht"}
    assert de == en == {"web.person.wer." + k for k in erwartet}
    assert all(texte.KATALOGE["en"][k] and texte.KATALOGE["en"][k] != texte.KATALOGE["de"][k] or k.endswith(".name") for k in de)
    # Wortlaute aus dem Entwurf und die schon vorhandenen Texte zum Nachschlagen
    assert t("web.person.wer.titel") == "Wer ist das?" and t("web.person.wer.leer") == "Noch nichts nachgeschlagen."
    assert t("web.person.wer.nur_name") == "Es geht nur der Name hinaus." and t("web.person.wer.stimmt_nicht") == "✦ Stimmt nicht"
    for alt in ("gesucht", "hinweis", "los", "aendern", "ungeprueft", "quelle", "unklar", "am", "passt", "falsch", "linkedin"):
        for sprache in ("de", "en"):
            katalog = texte.KATALOGE[sprache]
            assert katalog["web.person.wer." + alt] == katalog["nachschlagen." + alt]
            assert katalog["web.person.wer.gesperrt"] == katalog["fehler.gesperrt"]


# ---- AC-9: Kontrast und Maße --------------------------------------------------------------------------------------------

@pytest.mark.parametrize("browser", BROWSER)
@pytest.mark.parametrize("farben", ["light", "dark"])
async def test_bereich_barrierefrei_hell_und_dunkel(dienst, speicher, browser, farben):  # AC-9
    pid = welt(speicher, (ERIKA, ERIKA_PROFIL, "2024-05-03"), ANDERE)
    speicher.nachschlagen(pid, ERIKA, FIRMA, ErsatzSuche())
    for groesse in (HANDY, RECHNER):
        async with seite(dienst, browser, groesse, angemeldet=True, farben=farben, pfad=f"/#/personen/{pid}") as s:
            await wer(s).locator(".wer-ergebnis").wait_for()
            await wer(s).locator(".wer-treffer").first.wait_for()
            assert not await s.evaluate("() => document.documentElement.scrollWidth > document.documentElement.clientWidth")
            ergebnis = await axe_modul.Axe().run(s)
            assert not [(v["id"], v["help"]) for v in ergebnis.response["violations"]], (browser, farben, groesse)


# ---- #687: wer die Verbindung angefragt hat ----------------------------------------------------------------------------

@pytest.mark.parametrize("browser", BROWSER[:1])
async def test_anfrage_steht_an_der_person_und_die_notiz_unter_woher(dienst, erika, browser):  # #687
    speicher, pid = erika
    konto = next(k["id"] for k in speicher.konten() if k["kanal"] == "linkedin")
    speicher.linkedin_einladungen_aufnehmen(konto, {ERIKA_PROFIL: ("person", "2024-04-28", "Wir kennen uns vom Holzbau-Treffen.")})
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad=f"/#/personen/{pid}") as s:
        await oeffnen(s)
        karte = wer(s).locator(".wer-treffer")
        assert texte.text("de", "web.person.wer.anfrage_person_am", name=ERIKA, datum="28. Apr. 2024") in await karte.inner_text()
        assert await s.locator('[data-abschnitt="woher"] [data-linkedin-notiz]').count() == 0  # erst nach „Passt“
        await karte.get_by_role("button", name=t("web.person.wer.passt")).click()
        notiz = s.locator('[data-abschnitt="woher"] [data-linkedin-notiz]')
        await notiz.wait_for()
        assert await notiz.inner_text() == texte.text("de", "web.person.woher_linkedin_notiz_person", name=ERIKA) + " „Wir kennen uns vom Holzbau-Treffen.“"
        assert texte.text("de", "web.person.wer.verbunden", monat=MONAT) in await wer(s).locator(".wer-treffer").inner_text()
