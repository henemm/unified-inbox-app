"""Ausgang in der Web-App im echten Browser: Abschnitt in Setup, Liste, Eintrag und „Ausgang ansehen“ nach dem Senden
(Issue #181, Antworten 5b, Teil von #9).

Die Kennungen AC-… verweisen auf docs/specs/fast/ausgang-web.md. Der Dienst läuft auf einem lokalen Port mit „Mail
Privat“, das an den Test-SMTP-Server (tests/smtp_server.py) sendet und im nachgestellten Postfach (tests/postfach.py)
ablegt. Einträge im Ausgang legt der Test wie das Senden über den Speicher an (tests/test_ausgang_web.eintrag), mit
Zeiten relativ zu heute in der Ortszeit des Rechners, die auch der Browser benutzt. Alle Namen und Adressen sind erfunden.

Vertrag mit der Oberfläche, auf den sich diese Tests stützen:
- Setup: in `[data-abschnitt="antworten"]` eine Überschrift h2 „Ausgang“ nach „Dein Stil allgemein“; je Eintrag ein Link
  `[data-ausgang="<Nummer>"]` auf `#/einstellungen/ausgang/<Nummer>`, darunter der Link „Ganzen Ausgang ansehen“.
- Liste `#/einstellungen/ausgang`: h1 „Ausgang“, Zeilen `[data-ausgang="<Nummer>"]` wie in Setup, Link „‹ Antworten“.
- Eintrag `#/einstellungen/ausgang/<Nummer>`: h1 = Betreff, Zeilen `[data-feld="an|von|entwurf|geaendert|gesendet|ergebnis"]`
  (Bezeichnung, dann Wert), der Text in `.ausgang-text`, die Links „Zur Unterhaltung“ und „‹ Ausgang“.
"""
import os
import socket
from datetime import date, datetime, time, timedelta, timezone

import pytest
from aiohttp import web

from inbox import abruf_mail, texte_de
from inbox.dienst import ANMELDUNG, app_bauen
from inbox.einstellungen import Einstellungen
from test_ausgang_web import BEZEICHNUNG, ERIKA, ERIKA_NAME, TEXT, eintrag, erika_mail, postfach
from test_dienst import SCHLUESSEL
from test_oberflaeche import HANDY, RECHNER, axe_modul, seite, sitzung_aus_kopf
from test_senden_schnittstelle import imap, smtp  # noqa: F401 (Fixtures)

BROWSER = "chromium"
ALLE_BROWSER = ("chromium", "firefox", "webkit")
GROESSEN = pytest.mark.parametrize("groesse", [HANDY, RECHNER], ids=["handy", "rechner"])

BETREFF = "Re: Termin am Donnerstag"
ZEILEN = "[data-ausgang]"
KARTE = ".detail .entwurf"
RUECKFRAGE = "dialog.senden-fenster[open]"  # #626
GESENDET = ".detail .gesendet"

# Freigegebene Texte (PO, 24.12.2026) und die vom Tech Lead ergänzten, wörtlich aus der Spec.
AUSGANG = "Ausgang"
GANZER_AUSGANG = "Ganzen Ausgang ansehen"
NOCH_NICHTS = "Noch nichts gesendet."
LETZTE_200 = "Es werden die letzten 200 Sendungen gezeigt."
UNVERAENDERT = "Entwurf von Claude, unverändert gesendet"
GEAENDERT = "Entwurf von Claude, von dir geändert"
VON_DIR = "von dir geschrieben"
ANGENOMMEN = "vom Mail-Server angenommen"
ABGELEGT = "vom Mail-Server angenommen · Kopie in „Gesendet“"


def t(schluessel: str, **angaben) -> str:
    """Der deutsche Text des Katalogs, Platzhalter ersetzt (wie die Seite sie füllt)."""
    text = texte_de.TEXTE[schluessel]
    for name, wert in angaben.items():
        text = text.replace("{" + name + "}", str(wert))
    return text


def lokal(stunde: int, minute: int, tage_zurueck: int = 0) -> str:
    """Uhrzeit in der Ortszeit des Rechners (heute oder `tage_zurueck` Tage davor) als UTC-Zeitpunkt des Speichers."""
    tag = date.today() - timedelta(days=tage_zurueck)
    return datetime.combine(tag, time(stunde, minute)).astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def eng(text: str) -> str:
    """Leerraum und Zeilenumbrüche zusammengezogen, wie man den Text liest."""
    return " ".join(text.split())


# ---- Daten und Dienst ------------------------------------------------------------------------------------------------

@pytest.fixture
def erika(speicher):
    """„Mail Privat“ mit einer Mail von Erika; liefert (Speicher, Konto, Nummer der Mail, Unterhaltung)."""
    konto = abruf_mail.konto_einrichten(speicher, postfach())
    nummer = erika_mail(speicher, konto)
    return speicher, konto, nummer, speicher.nachricht(nummer)["unterhaltung"]


@pytest.fixture
def vier(erika):
    """Vier Einträge: Claude unverändert (heute 09:44), Claude geändert (09:30), vom Betreiber (08:15), gestern 18:05."""
    speicher, _, nummer, _ = erika
    claude = {"art": "claude", "zeit": lokal(7, 5), "belege": [nummer]}
    return [eintrag(speicher, lokal(9, 44), nummer, text=TEXT, herkunft=claude),
            eintrag(speicher, lokal(9, 30), nummer, geaendert=True, betreff="Re: Kuchen fürs Gartenfest", an_name="Jonas Muster",
                    an_adresse="jonas@example.org"),
            eintrag(speicher, lokal(8, 15), von="ich", betreff="Re: Fahrrad", an_name="Bo Beispiel", an_adresse="bo@example.org"),
            eintrag(speicher, lokal(18, 5, tage_zurueck=1), betreff="Re: Lesekreis", an_name="Ida Muster", an_adresse="ida@example.org")]


@pytest.fixture
async def dienst(speicher, smtp, imap):  # noqa: F811
    """(Adresse, Anmeldung) eines echten Dienstes auf einem freien lokalen Port, mit „Mail Privat“ und Test-SMTP."""
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    adresse = f"http://localhost:{port}"
    app = app_bauen(Einstellungen(daten=":memory:", schluessel=SCHLUESSEL, adresse=adresse, postfaecher=(postfach(),), mail_takt=3600),
                    speicher, verbinden=imap.verbinden, smtp_verbinden=smtp.verbinden)
    app.middlewares.insert(0, sitzung_aus_kopf)
    runner = web.AppRunner(app)
    await runner.setup()
    await web.TCPSite(runner, "127.0.0.1", port).start()
    yield adresse, app[ANMELDUNG]
    await runner.cleanup()


def abschnitt(s):
    return s.locator('[data-abschnitt="antworten"]')


async def ueberschrift(s) -> str:
    h1 = s.locator(".detail h1")  # am Rechner steht links die Übersicht mit „Setup“ (#521)
    await h1.first.wait_for()
    return (await h1.first.inner_text()).strip()


async def zeilen(stelle) -> list[int]:
    return [int(n) for n in await stelle.locator(ZEILEN).evaluate_all("(z) => z.map((e) => e.dataset.ausgang)")]


async def gehen(s, hash_: str):
    await s.goto(s.url.split("#")[0] + hash_)
    await s.reload()


async def feld(s, name: str) -> str:
    z = s.locator(f'[data-feld="{name}"]')
    await z.wait_for()
    return eng(await z.inner_text())


async def eintrag_oeffnen(s, nummer: int):
    await gehen(s, f"#/einstellungen/ausgang/{nummer}")
    await s.locator('[data-feld="ergebnis"]').wait_for()


async def wartet_auf_hash(s, erwartet: str):
    await s.wait_for_function("(h) => location.hash === h", arg=erwartet)


# ---- AC-6: Abschnitt in Setup ----------------------------------------------------------------------------------------

@GROESSEN
async def test_setup_zeigt_die_letzten_drei(dienst, vier, groesse):  # AC-6
    erster, zweiter, dritter, vierter = vier
    async with seite(dienst, BROWSER, groesse, angemeldet=True, pfad="/#/einstellungen/antworten") as s:
        teil = abschnitt(s)
        await teil.locator(ZEILEN).first.wait_for()
        ueber = [eng(u) for u in await teil.locator("h2").all_inner_texts()]
        assert AUSGANG in ueber, ueber
        assert ueber.index(AUSGANG) > ueber.index(t("web.antworten.stil_allgemein")), ueber
        assert await zeilen(teil) == [erster["nummer"], zweiter["nummer"], dritter["nummer"]]
        erwartet = {erster["nummer"]: (f"{ERIKA_NAME} · {BETREFF}", UNVERAENDERT),
                    zweiter["nummer"]: ("Jonas Muster · Re: Kuchen fürs Gartenfest", GEAENDERT),
                    dritter["nummer"]: ("Bo Beispiel · Re: Fahrrad", VON_DIR)}
        zeiten = {erster["nummer"]: "heute 09:44", zweiter["nummer"]: "heute 09:30", dritter["nummer"]: "heute 08:15"}
        for nummer, (kopf, herkunft) in erwartet.items():
            zeile = teil.locator(f'[data-ausgang="{nummer}"]')
            text = eng(await zeile.inner_text())
            assert kopf in text, text
            assert f"{zeiten[nummer]} · {BEZEICHNUNG}" in text, text
            assert herkunft in text, text
            assert await zeile.evaluate("(e) => e.closest('a')?.getAttribute('href')") == f"#/einstellungen/ausgang/{nummer}"
        link = teil.get_by_role("link", name=GANZER_AUSGANG, exact=True)
        assert await link.count() == 1
        assert await link.get_attribute("href") == "#/einstellungen/ausgang"
        assert NOCH_NICHTS not in await teil.inner_text()


async def test_setup_ohne_eintraege(dienst, erika):  # AC-6
    async with seite(dienst, BROWSER, HANDY, angemeldet=True, pfad="/#/einstellungen/antworten") as s:
        teil = abschnitt(s)
        await teil.get_by_text(NOCH_NICHTS, exact=True).wait_for()
        assert AUSGANG in [eng(u) for u in await teil.locator("h2").all_inner_texts()]
        assert await teil.get_by_role("link", name=GANZER_AUSGANG).count() == 0
        assert await teil.locator(ZEILEN).count() == 0


# ---- AC-7: Liste -----------------------------------------------------------------------------------------------------

@GROESSEN
async def test_ganzer_ausgang_und_zurueck(dienst, vier, groesse):  # AC-7
    nummern = [e["nummer"] for e in vier]
    async with seite(dienst, BROWSER, groesse, angemeldet=True, pfad="/#/einstellungen/antworten") as s:
        link = abschnitt(s).get_by_role("link", name=GANZER_AUSGANG, exact=True)
        await link.click()
        await wartet_auf_hash(s, "#/einstellungen/ausgang")
        assert await ueberschrift(s) == AUSGANG
        await s.locator(ZEILEN).nth(3).wait_for()
        assert await zeilen(s) == nummern
        text = eng(await s.locator(f'[data-ausgang="{nummern[3]}"]').inner_text())
        assert f"gestern 18:05 · {BEZEICHNUNG}" in text, text
        assert LETZTE_200 not in await s.locator("body").inner_text()
        setup = s.locator('nav a[href="#/einstellungen"]')
        assert await setup.first.get_attribute("aria-current") == "page"
        zurueck = s.get_by_role("link", name="‹ Antworten", exact=True)
        assert await zurueck.count() == 1
        # Ein Tipp auf eine Zeile öffnet den Eintrag.
        await s.locator(f'[data-ausgang="{nummern[1]}"]').click()
        await wartet_auf_hash(s, f"#/einstellungen/ausgang/{nummern[1]}")
        assert await ueberschrift(s) == "Re: Kuchen fürs Gartenfest"
        assert await s.locator('nav a[href="#/einstellungen"]').first.get_attribute("aria-current") == "page"
        await gehen(s, "#/einstellungen/ausgang")
        await s.get_by_role("link", name="‹ Antworten", exact=True).click()
        await wartet_auf_hash(s, "#/einstellungen/antworten")
        await abschnitt(s).wait_for()


async def test_liste_zeigt_hoechstens_200(dienst, erika):  # AC-7
    speicher, _, _, _ = erika
    for i in range(201):
        eintrag(speicher, lokal(8, 0, tage_zurueck=2), betreff=f"Re: Rundbrief {i}")
    async with seite(dienst, BROWSER, RECHNER, angemeldet=True, pfad="/#/einstellungen/ausgang") as s:
        await s.get_by_text(LETZTE_200, exact=True).wait_for()
        assert await s.locator(ZEILEN).count() == 200


# ---- AC-8: Eintrag ---------------------------------------------------------------------------------------------------

@GROESSEN
async def test_eintrag_aus_unveraendertem_entwurf(dienst, erika, vier, groesse):  # AC-8
    _, _, nachricht, unterhaltung = erika
    nummer = vier[0]["nummer"]
    async with seite(dienst, BROWSER, groesse, angemeldet=True, pfad=f"/#/einstellungen/ausgang/{nummer}") as s:
        await s.locator('[data-feld="ergebnis"]').wait_for()
        assert await ueberschrift(s) == BETREFF
        assert "Gesendet heute 09:44" in eng(await s.locator("body").inner_text())
        assert await feld(s, "an") == f"{t('web.antwort.an')} {ERIKA_NAME} · {ERIKA}"
        assert await feld(s, "von") == f"{t('web.antwort.von')} {BEZEICHNUNG}"
        assert await feld(s, "entwurf") == "Entwurf von Claude, heute 07:05, gestützt auf 1 Nachricht"
        assert await feld(s, "geaendert") == "Vor dem Senden geändert nein"
        assert await feld(s, "gesendet") == "Gesendet von dir, auf iPhone, heute 09:44"
        assert await feld(s, "ergebnis") == f"Ergebnis {ABGELEGT}"
        text = s.locator(".ausgang-text")
        assert await text.evaluate("(e) => e.textContent") == TEXT
        assert await text.evaluate("(e) => getComputedStyle(e).whiteSpace") == "pre-wrap"
        if os.environ.get("AUSGANG_BILD") and groesse is HANDY:
            await s.screenshot(path=os.environ["AUSGANG_BILD"], full_page=True)  # Nachweisbild für das Qualitätstor
        hin = s.get_by_role("link", name="Zur Unterhaltung", exact=True)
        assert await hin.get_attribute("href") == f"#/unterhaltung/{unterhaltung}/nachricht/{nachricht}"
        await hin.click()
        await wartet_auf_hash(s, f"#/unterhaltung/{unterhaltung}/nachricht/{nachricht}")
        await s.locator(f'.detail .nachricht[data-id="{nachricht}"]').wait_for()
        await gehen(s, f"#/einstellungen/ausgang/{nummer}")
        await s.get_by_role("link", name="‹ Ausgang", exact=True).click()
        await wartet_auf_hash(s, "#/einstellungen/ausgang")
        assert await ueberschrift(s) == AUSGANG


# ---- AC-9: Ergebnisse, Betreiber, ohne Text, ohne Unterhaltung -------------------------------------------------------

ERGEBNISSE = [  # (Ergebnis, Grund, Ablage, Grund der Ablage, Text in „Ergebnis“)
    ("abgelehnt", "Postfach unbekannt", "offen", "", "vom Mail-Server abgelehnt: Postfach unbekannt"),
    ("teilweise", "Postfach unbekannt", "offen", "", "nur an einen Teil der Empfänger: Postfach unbekannt"),
    ("fehler", "Verbindung abgebrochen", "offen", "", "nicht gesendet: Verbindung abgebrochen"),
    ("fehler", "", "offen", "", "nicht gesendet"),
    ("offen", "", "offen", "", "wird gesendet oder brach ab"),
    ("gesendet", "", "fehler", "Ordner voll", "vom Mail-Server angenommen · Kopie in „Gesendet“ fehlt: Ordner voll"),
    ("gesendet", "", "keine", "", ANGENOMMEN),
    ("gesendet", "", "offen", "", "vom Mail-Server angenommen · Kopie in „Gesendet“ nicht bestätigt"),
]


async def test_ergebnis_texte(dienst, erika):  # AC-9
    speicher, _, nachricht, _ = erika
    faelle = [(eintrag(speicher, lokal(9, 44), nachricht, ergebnis=e, fehlertext=g, ablage=a, ablage_text=ag)["nummer"], e, text)
              for e, g, a, ag, text in ERGEBNISSE]
    async with seite(dienst, BROWSER, HANDY, angemeldet=True, pfad="/#/einstellungen/ausgang") as s:
        for nummer, ergebnis, erwartet in faelle:
            await eintrag_oeffnen(s, nummer)
            assert await feld(s, "ergebnis") == f"Ergebnis {erwartet}", (ergebnis, erwartet)
            unterzeile = "Begonnen heute 09:44" if ergebnis == "offen" else "Gesendet heute 09:44"
            assert unterzeile in eng(await s.locator("body").inner_text()), (ergebnis, unterzeile)


async def test_eintrag_vom_betreiber_ohne_text_und_unterhaltung(dienst, erika):  # AC-9
    speicher, _, nachricht, _ = erika
    eigen = eintrag(speicher, lokal(8, 15), von="ich", betreff="Re: Fahrrad", an_name="Bo Beispiel", an_adresse="bo@example.org")
    geaendert = eintrag(speicher, lokal(9, 30), nachricht, geaendert=True, betreff="Re: Kuchen")
    async with seite(dienst, BROWSER, HANDY, angemeldet=True, pfad="/#/einstellungen/ausgang") as s:
        await eintrag_oeffnen(s, eigen["nummer"])
        assert await feld(s, "entwurf") == f"Entwurf {VON_DIR}"
        assert await s.locator('[data-feld="geaendert"]').count() == 0
        assert await s.locator(".ausgang-text").count() == 0  # ohne Text keine Textkarte
        assert await s.get_by_role("link", name="Zur Unterhaltung").count() == 0  # ohne Unterhaltung kein Weg dorthin
        assert TEXT not in await s.locator("body").inner_text()
        await eintrag_oeffnen(s, geaendert["nummer"])
        assert await feld(s, "geaendert") == "Vor dem Senden geändert ja"
        assert await s.locator(".ausgang-text").count() == 0  # ohne Entwurf kein Text
        assert await s.get_by_role("link", name="Zur Unterhaltung", exact=True).count() == 1


async def test_geloeschte_unterhaltung_ohne_weg(dienst, erika, vier):  # AC-9 (mit AC-4)
    speicher, _, _, unterhaltung = erika
    speicher.db.execute("DELETE FROM unterhaltungen WHERE id = ?", (unterhaltung,))
    async with seite(dienst, BROWSER, HANDY, angemeldet=True, pfad=f"/#/einstellungen/ausgang/{vier[0]['nummer']}") as s:
        await s.locator('[data-feld="ergebnis"]').wait_for()
        assert await ueberschrift(s) == BETREFF
        assert await s.get_by_role("link", name="Zur Unterhaltung").count() == 0


# ---- AC-10: reiner Text ----------------------------------------------------------------------------------------------

BOESE_NAME = '<img src=x onerror="window.boese=1">Erika'
BOESER_BETREFF = "<i>Fett</i> & <script>window.boese=1</script>"
BOESER_TEXT = '<b>nicht fett</b>\n<img src=x onerror="window.boese=1">'

ELEMENTE = """() => [...document.body.querySelectorAll('img, script:not([src]), i, b')]
  .filter((e) => e.tagName !== 'B' || /fett/.test(e.textContent)).map((e) => e.outerHTML)
  .concat(window.boese ? ['window.boese'] : [])"""


async def test_html_bleibt_text(dienst, erika):  # AC-10
    speicher, _, nachricht, _ = erika
    e = eintrag(speicher, lokal(9, 44), nachricht, text=BOESER_TEXT, von="ich", betreff=BOESER_BETREFF, an_name=BOESE_NAME)
    async with seite(dienst, BROWSER, HANDY, angemeldet=True, pfad="/#/einstellungen/antworten") as s:
        zeile = abschnitt(s).locator(f'[data-ausgang="{e["nummer"]}"]')
        await zeile.wait_for()
        text = await zeile.inner_text()
        assert BOESE_NAME in text and BOESER_BETREFF in text, text
        assert await s.evaluate(ELEMENTE) == []
        await gehen(s, "#/einstellungen/ausgang")
        await s.locator(f'[data-ausgang="{e["nummer"]}"]').wait_for()
        assert await s.evaluate(ELEMENTE) == []
        await eintrag_oeffnen(s, e["nummer"])
        assert await ueberschrift(s) == BOESER_BETREFF
        assert BOESE_NAME in await feld(s, "an")
        assert await s.locator(".ausgang-text").evaluate("(e) => e.textContent") == BOESER_TEXT
        assert await s.evaluate(ELEMENTE) == []


# ---- AC-11: „Ausgang ansehen“ nach dem Senden ------------------------------------------------------------------------

async def test_ausgang_ansehen_nach_dem_senden(dienst, erika, smtp):  # AC-11  # noqa: F811
    speicher, _, nachricht, unterhaltung = erika
    e = speicher.entwurf_anlegen(nachricht, TEXT, "claude", [], [nachricht])
    async with seite(dienst, BROWSER, HANDY, angemeldet=True, pfad=f"/#/unterhaltung/{unterhaltung}") as s:
        karte = s.locator(KARTE)
        await karte.wait_for()
        await karte.get_by_role("button", name=t("web.antwort.senden"), exact=True).click()
        frage = s.locator(RUECKFRAGE)
        await frage.get_by_role("button", name=t("web.antwort.senden_jetzt"), exact=True).click()
        zeile = s.locator(GESENDET)
        await zeile.wait_for()
        assert t("web.antwort.gesendet", adresse=ERIKA) in eng(await zeile.inner_text())
        assert len(smtp.mails) == 1 and smtp.mails[0]["an"] == [ERIKA]
        nummer = speicher.entwurf(e["id"])["ausgang_id"]
        assert nummer
        link = s.locator(".detail").get_by_role("link", name="Ausgang ansehen", exact=True)
        await link.wait_for()
        assert await link.get_attribute("href") == f"#/einstellungen/ausgang/{nummer}"
        await link.click()
        await wartet_auf_hash(s, f"#/einstellungen/ausgang/{nummer}")
        assert await ueberschrift(s) == BETREFF
        assert (await feld(s, "ergebnis")).startswith(f"Ergebnis {ANGENOMMEN}")
        assert await s.locator(".ausgang-text").evaluate("(e) => e.textContent") == TEXT


# ---- AC-12: Maße und Barrierefreiheit --------------------------------------------------------------------------------

MASSE = """(auswahl) => {
  const f = [], de = document.documentElement;
  if (de.scrollWidth > de.clientWidth) f.push('seitwärts rollbar');
  for (const e of document.querySelectorAll(auswahl)) {
    const r = e.getBoundingClientRect();
    if (!r.width) continue;
    if (r.height < 44) f.push('zu niedrig: ' + (e.textContent || e.id).trim() + ' ' + r.height);
  }
  return f;
}"""
SEITE = "a, button, input, select, textarea, [role=button]"
SETUP = '[data-abschnitt="antworten"] :is(a, button, input, select, textarea)'


async def pruefen(s, was: str, browser, groesse, farben, auswahl: str = SEITE, axe: bool = True) -> None:
    fehler = await s.evaluate(MASSE, auswahl)
    assert not fehler, (was, browser, groesse, farben, fehler)
    if axe:
        verstoesse = [(v["id"], v["help"]) for v in (await axe_modul.Axe().run(s)).response["violations"]]
        assert not verstoesse, (was, browser, groesse, farben, verstoesse)


@pytest.mark.parametrize("browser", ALLE_BROWSER)
@pytest.mark.parametrize("farben", ["light", "dark"])
async def test_liste_und_eintrag_zugaenglich(dienst, vier, browser, farben):  # AC-12
    for groesse in (HANDY, RECHNER):
        async with seite(dienst, browser, groesse, angemeldet=True, farben=farben, pfad="/#/einstellungen/ausgang") as s:
            await s.locator(ZEILEN).nth(3).wait_for()
            await pruefen(s, "Liste", browser, groesse, farben)
            await eintrag_oeffnen(s, vier[0]["nummer"])
            await s.locator(".ausgang-text").wait_for()
            await pruefen(s, "Eintrag", browser, groesse, farben)
            await gehen(s, "#/einstellungen/antworten")
            await abschnitt(s).locator(ZEILEN).first.wait_for()
            await pruefen(s, "Setup", browser, groesse, farben, auswahl=SETUP, axe=False)  # axe für Setup: test_oberflaeche_antworten_setup
