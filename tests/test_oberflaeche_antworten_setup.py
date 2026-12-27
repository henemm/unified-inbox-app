"""Setup-Abschnitt „Antworten“ im echten Browser (Issue #182, Teil von #9; docs/specs/fast/antworten-setup-abschnitt.md).

Chromium, Rechner und Handy, gegen den Testdienst mit dem Beispielmonat (tests/beispiel.py). Alle Daten sind erfunden.

Vertrag mit der Oberfläche, auf den sich diese Tests stützen:
- In `.einstellungen-inhalt` eine Überschrift h2 „Antworten“ direkt nach der Überschrift „Gruppen“ (vor „Geräte“);
  der Abschnitt selbst steht in `[data-abschnitt="antworten"]`.
- Darin der Schalter `role="switch"` mit dem Namen „Claude bereitet Antworten vor“ und `aria-checked`.
- Je Mail-Konto eine Zeile `[data-konto="<kurzname>"]` mit dem Namen des Kontos und „Senden eingerichtet“ oder „nur lesen“;
  bei „nur lesen“ ein Link „Senden einrichten“ auf `docs/betrieb.md#senden-einrichten`.
- Stilzeilen wie an der Person (`stilZeile`): `[data-merkmal="du_sie"]` mit dem Titel „Für neue Kontakte“ und
  `[data-merkmal="unterschrift"]` mit „Unterschrift“, beide mit „Ändern“; der Block ist eine Gruppe (`role="group"`).
"""
import socket
from datetime import date

import pytest
from aiohttp import web

import beispiel
from inbox import texte
from inbox.dienst import ANMELDUNG, app_bauen
from inbox.einstellungen import Einstellungen, Postfach, SmtpZugang
from test_dienst import SCHLUESSEL
from test_oberflaeche import HANDY, RECHNER, axe_modul, seite, sitzung_aus_kopf, t
from test_oberflaeche_stil import Gesendet

BROWSER = "chromium"
GROESSEN = pytest.mark.parametrize("groesse", [HANDY, RECHNER], ids=["handy", "rechner"])


def keine_verbindung(zugang):
    """Statt IMAP: Der Abruf scheitert sofort und liest nichts ein (der Stil bleibt, wie der Test ihn anlegt)."""
    raise OSError("im Test keine Verbindung")


def postfach(kurzname: str, bezeichnung: str, mit_smtp: bool) -> Postfach:
    smtp = SmtpZugang(host="smtp.keller-versand.example", benutzer="robin-erfunden", passwort="passwort-erfunden") if mit_smtp else None
    return Postfach(kurzname=kurzname, host="imap.keller-versand.example", benutzer="robin-erfunden",
                    passwort="passwort-erfunden", bezeichnung=bezeichnung, smtp=smtp)


@pytest.fixture
async def dienst(monat):
    """(Adresse, Anmeldung) eines echten Dienstes; „Mail privat“ hat SMTP in den Einstellungen, „Mail Büro“ nicht."""
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    adresse = f"http://localhost:{port}"
    speicher, _ = monat
    app = app_bauen(Einstellungen(daten=":memory:", schluessel=SCHLUESSEL, adresse=adresse, mail_takt=3600,
                                  postfaecher=(postfach("mail-privat", "Mail privat", True), postfach("mail-arbeit", "Mail Büro", False))),
                    speicher, verbinden=keine_verbindung)
    app.middlewares.insert(0, sitzung_aus_kopf)
    runner = web.AppRunner(app)
    await runner.setup()
    await web.TCPSite(runner, "127.0.0.1", port).start()
    yield adresse, app[ANMELDUNG]
    await runner.cleanup()


def abschnitt(s):
    return s.locator('[data-abschnitt="antworten"]')


def schalter(s):
    return abschnitt(s).get_by_role("switch", name=t("web.antworten.vorbereiten"))


def stilzeile(s, merkmal):
    return abschnitt(s).locator(f'[data-merkmal="{merkmal}"]')


def heute_kurz() -> str:
    d = date.today()
    return f"{d.day}.{d.month}."


def stil_posts(s) -> list:
    gesendet = []
    s.on("request", lambda r: gesendet.append((r.url.split("/api/", 1)[1], r.post_data_json))
         if r.method == "POST" and "/api/stil/" in r.url else None)
    return gesendet


async def oeffnen(s, merkmal):
    z = stilzeile(s, merkmal)
    await z.get_by_role("button", name=t("web.stil.aendern")).click()
    gruppe = z.get_by_role("group")
    await gruppe.wait_for()
    return gruppe


@pytest.fixture
def mit_stil(monat):
    """Robin schreibt Jonas drei Mails; danach hat der allgemeine Stil ermittelte Werte (du, „Hallo“, „Viele Grüße“)."""
    speicher, nummern = monat
    post = Gesendet(speicher, nummern)
    for vor in (3, 2, 1):
        post.an("Jonas Albrecht", beispiel.JONAS_MAIL, vor=vor)
    allgemein = speicher.stil(None)["merkmale"]
    assert allgemein["du_sie"]["wert"] == "du" and allgemein["du_sie"]["herkunft"] == "ermittelt"
    return speicher


# ---- AC-9: Lage, Texte, Schalter -------------------------------------------------------------------------------------

@GROESSEN
async def test_abschnitt_direkt_nach_gruppen_mit_den_texten(dienst, monat, groesse):  # AC-9, AC-10
    async with seite(dienst, BROWSER, groesse, angemeldet=True, pfad="/#/einstellungen") as s:
        await abschnitt(s).wait_for()
        ueberschriften = [u.strip() for u in await s.locator(".einstellungen-inhalt h2").all_inner_texts()]
        gruppen = next(i for i, u in enumerate(ueberschriften) if u.startswith(t("web.einstellungen.gruppen")))
        assert ueberschriften[gruppen + 1] == t("web.antworten.titel"), ueberschriften
        assert ueberschriften[gruppen + 2] == t("web.gelernt.einstieg"), ueberschriften  # #246
        assert ueberschriften[gruppen + 3] == t("web.einstellungen.geraete"), ueberschriften  # der Rest bleibt in Reihenfolge
        text = await abschnitt(s).inner_text()
        for schluessel in ("web.antworten.vorbereiten", "web.antworten.vorbereiten_satz", "web.antworten.stil_allgemein",
                           "web.antworten.neue_kontakte", "web.stil.unterschrift", "web.stil.allgemein"):
            assert t(schluessel) in text, schluessel
        assert await schalter(s).get_attribute("aria-checked") == "true"  # AC-1: Vorgabe an


@GROESSEN
async def test_schalter_umschalten_bleibt_nach_neuladen(dienst, monat, groesse):  # AC-2, AC-9
    speicher, _ = monat
    async with seite(dienst, BROWSER, groesse, angemeldet=True, pfad="/#/einstellungen") as s:
        await schalter(s).wait_for()
        await schalter(s).click()
        await s.wait_for_selector('[data-abschnitt="antworten"] [role="switch"][aria-checked="false"]')
        assert speicher.antworten_lesen(wer="ich") == {"vorbereiten": False}
        await s.reload()
        await schalter(s).wait_for()
        assert await schalter(s).get_attribute("aria-checked") == "false"
        # Per Tastatur wieder an: fokussieren und Leertaste.
        await schalter(s).focus()
        assert await schalter(s).evaluate("(e) => e === document.activeElement")
        await s.keyboard.press("Space")
        await s.wait_for_selector('[data-abschnitt="antworten"] [role="switch"][aria-checked="true"]')
        assert speicher.antworten_lesen(wer="ich") == {"vorbereiten": True}
        await s.reload()
        await schalter(s).wait_for()
        assert await schalter(s).get_attribute("aria-checked") == "true"


async def test_schalter_springt_bei_fehler_zurueck(dienst, monat):  # AC-2 (Fehlerfall laut Spec)
    speicher, _ = monat
    async with seite(dienst, BROWSER, RECHNER, angemeldet=True, pfad="/#/einstellungen", worker=False) as s:
        await s.route("**/api/antworten/aendern", lambda r: r.fulfill(status=500, content_type="application/json", body="{}"))
        await schalter(s).wait_for()
        await schalter(s).click()
        await s.get_by_role("alert").filter(has_text=t("web.fehler")).first.wait_for()
        await s.wait_for_selector('[data-abschnitt="antworten"] [role="switch"][aria-checked="true"]')
    assert speicher.antworten_lesen(wer="ich") == {"vorbereiten": True}


# ---- AC-5: Senden je Mail-Konto --------------------------------------------------------------------------------------

@GROESSEN
async def test_konten_zeilen_senden_oder_nur_lesen(dienst, monat, groesse):  # AC-5
    speicher, _ = monat
    mail = [k for k in speicher.konten() if k["kanal"] == "mail"]
    async with seite(dienst, BROWSER, groesse, angemeldet=True, pfad="/#/einstellungen") as s:
        await abschnitt(s).wait_for()
        zeilen = abschnitt(s).locator("[data-konto]")
        assert sorted(await zeilen.evaluate_all("(z) => z.map((e) => e.dataset.konto)")) == sorted(k["kurzname"] for k in mail)
        text = await abschnitt(s).inner_text()
        for k in speicher.konten():
            if k["kanal"] != "mail":
                assert k["bezeichnung"] not in text, k["bezeichnung"]  # nur Mail-Konten
        privat = abschnitt(s).locator('[data-konto="mail-privat"]')
        assert "Mail privat" in await privat.inner_text()
        assert t("web.antworten.senden_eingerichtet") in await privat.inner_text()
        assert t("web.antworten.nur_lesen") not in await privat.inner_text()
        assert await privat.get_by_role("link", name=t("web.antworten.senden_einrichten")).count() == 0
        for kurzname, name in (("mail-arbeit", "Mail Büro"), ("mail-beirat", "Mail Beirat")):  # ohne SMTP bzw. ohne Postfach
            zeile = abschnitt(s).locator(f'[data-konto="{kurzname}"]')
            inhalt = await zeile.inner_text()
            assert name in inhalt and t("web.antworten.nur_lesen") in inhalt
            assert t("web.antworten.senden_eingerichtet") not in inhalt
            link = zeile.get_by_role("link", name=t("web.antworten.senden_einrichten"))
            assert await link.count() == 1
            ziel = await link.get_attribute("href")
            assert "docs/betrieb.md" in ziel and ziel.endswith("#senden-einrichten"), ziel


# ---- AC-6, AC-7: Stil allgemein und Unterschrift ---------------------------------------------------------------------

async def test_fuer_neue_kontakte_aendern(dienst, mit_stil):  # AC-6
    speicher = mit_stil
    async with seite(dienst, BROWSER, RECHNER, angemeldet=True, pfad="/#/einstellungen") as s:
        gesendet = stil_posts(s)
        zeile = stilzeile(s, "du_sie")
        await zeile.wait_for()
        vorher = await zeile.inner_text()
        assert t("web.antworten.neue_kontakte") in vorher and t("web.stil.wert.du") in vorher
        assert t("web.stil.geaendert").split("{")[0].strip() not in vorher
        gruppe = await oeffnen(s, "du_sie")
        await gruppe.get_by_label(t("web.stil.du_sie"), exact=True).select_option("sie")
        await gruppe.get_by_role("button", name=t("web.stil.sichern")).click()
        erwartet = texte.text("de", "web.stil.geaendert", tag=heute_kurz())
        await s.wait_for_function("(z) => (document.querySelector('[data-abschnitt=antworten] [data-merkmal=du_sie]')?.innerText ?? '').includes(z)",
                                  arg=erwartet)
        text = await stilzeile(s, "du_sie").inner_text()
        assert t("web.stil.wert.sie") in text and t("web.antworten.neue_kontakte") in text
    assert gesendet == [("stil/aendern", {"merkmal": "du_sie", "wert": "sie"})]
    du_sie = speicher.stil(None)["merkmale"]["du_sie"]
    assert du_sie["wert"] == "sie" and du_sie["herkunft"] == "geaendert"


@GROESSEN
async def test_unterschrift_ohne_wert_steht_da_und_wird_gespeichert(dienst, monat, groesse):  # AC-7
    speicher, _ = monat  # der Beispielmonat allein rechnet keine Stilprofile: keine Unterschrift ermittelt
    assert speicher.stil(None)["merkmale"]["unterschrift"]["wert"] is None
    async with seite(dienst, BROWSER, groesse, angemeldet=True, pfad="/#/einstellungen") as s:
        gesendet = stil_posts(s)
        zeile = stilzeile(s, "unterschrift")
        await zeile.wait_for()
        assert t("web.stil.unterschrift") in await zeile.inner_text()
        assert await zeile.get_by_role("button", name=t("web.stil.aendern")).count() == 1
        assert await stilzeile(s, "du_sie").get_by_role("button", name=t("web.stil.aendern")).count() == 1  # auch ohne Werte
        gruppe = await oeffnen(s, "unterschrift")
        await gruppe.get_by_label(t("web.stil.unterschrift"), exact=True).fill("Robin K.")
        await gruppe.get_by_role("button", name=t("web.stil.sichern")).click()
        await s.wait_for_function("(z) => (document.querySelector('[data-abschnitt=antworten] [data-merkmal=unterschrift]')?.innerText ?? '').includes(z)",
                                  arg="Robin K.")
    assert gesendet == [("stil/aendern", {"merkmal": "unterschrift", "wert": "Robin K."})]
    assert speicher.stil(None)["merkmale"]["unterschrift"]["wert"] == "Robin K."


# ---- AC-8: Personenseite wie vorher ----------------------------------------------------------------------------------

async def test_an_der_person_entfallen_zeilen_ohne_wert(dienst, monat):  # AC-8
    speicher, nummern = monat
    jonas = nummern["personen"]["Jonas Albrecht"]
    speicher.stil_aendern(jonas, "anrede", "Moin Jonas", wer="ich")  # nur ein Merkmal hat einen Wert
    async with seite(dienst, BROWSER, RECHNER, angemeldet=True, pfad=f"/#/personen/{jonas}") as s:
        stil = s.locator('[data-abschnitt="stil"]')
        await stil.locator("summary").click()  # der Abschnitt ist beim Öffnen zu (#359)
        merkmale = await stil.locator("[data-merkmal]").evaluate_all("(z) => z.map((e) => e.dataset.merkmal)")
        assert merkmale == ["anrede"]
        assert t("web.stil.anrede") in await stil.locator('[data-merkmal="anrede"]').inner_text()  # Titel je Merkmal
        assert t("web.antworten.neue_kontakte") not in await stil.inner_text()


# ---- AC-9: Barrierefreiheit und Maße ---------------------------------------------------------------------------------

@pytest.mark.parametrize("groesse,farben", [(HANDY, "light"), (RECHNER, "light"), (HANDY, "dark")], ids=["handy", "rechner", "handy-dunkel"])
async def test_barrierefrei_und_ohne_waagerechtes_scrollen(dienst, mit_stil, groesse, farben):  # AC-9
    async with seite(dienst, BROWSER, groesse, angemeldet=True, farben=farben, pfad="/#/einstellungen") as s:
        await abschnitt(s).wait_for()
        for schritt in ("zu", "offen"):
            if schritt == "offen":
                await oeffnen(s, "du_sie")
            fehler = await s.evaluate("""() => {
              const f = [], de = document.documentElement;
              if (de.scrollWidth > de.clientWidth) f.push('seitwärts rollbar');
              for (const e of document.querySelectorAll('[data-abschnitt="antworten"] :is(a, button, input, select)')) {
                const r = e.getBoundingClientRect();
                if (r.width && r.height < 44) f.push('zu niedrig: ' + (e.textContent || e.id).trim() + ' ' + r.height);
              }
              return f;
            }""")
            assert not fehler, (schritt, fehler)
            verstoesse = [(v["id"], v["help"]) for v in (await axe_modul.Axe().run(s)).response["violations"]]
            assert not verstoesse, (schritt, farben, verstoesse)


# ---- Folge aus #182 (#219): Randfälle beim Laden und Teilerfolg --------------------------------------------------------

@pytest.mark.parametrize("pfad", ["/api/stil", "/api/antworten"])
async def test_scheitert_der_abschnitt_beim_laden_bleibt_der_rest_der_seite(dienst, monat, pfad):  # #219 Punkt 1
    async with seite(dienst, BROWSER, RECHNER, angemeldet=True, pfad="/#/einstellungen", worker=False) as s:
        await s.route("**" + pfad, lambda r: r.fulfill(status=500, content_type="application/json", body="{}")
                      if r.request.method == "GET" else r.continue_())
        await abschnitt(s).wait_for()
        ueberschriften = [u.strip() for u in await s.locator(".einstellungen-inhalt h2").all_inner_texts()]
        assert t("web.einstellungen.quellen") in ueberschriften and t("web.einstellungen.geraete") in ueberschriften, ueberschriften
        assert t("web.antworten.titel") in ueberschriften, ueberschriften
        await abschnitt(s).get_by_role("alert").filter(has_text=t("web.fehler")).wait_for()
        assert await schalter(s).count() == 0


async def test_teilerfolg_beim_allgemeinen_stil_zeigt_den_gespeicherten_stand(dienst, mit_stil):  # #219 Punkt 2
    speicher = mit_stil
    async with seite(dienst, BROWSER, RECHNER, angemeldet=True, pfad="/#/einstellungen", worker=False) as s:
        async def zweiter_scheitert(route):
            if (route.request.post_data_json or {}).get("merkmal") == "gruss":
                await route.fulfill(status=500, content_type="application/json", body="{}")
            else:
                await route.continue_()
        await s.route("**/api/stil/*", zweiter_scheitert)
        await stilzeile(s, "du_sie").wait_for()
        gruppe = await oeffnen(s, "du_sie")
        await gruppe.get_by_label(t("web.stil.du_sie"), exact=True).select_option("sie")
        await gruppe.get_by_label(t("web.stil.gruss"), exact=True).fill("Bis bald")
        await gruppe.get_by_role("button", name=t("web.stil.sichern")).click()
        await s.wait_for_function("(z) => (document.querySelector('[data-abschnitt=antworten] [data-merkmal=du_sie] .stil-kopf')?.innerText ?? '').includes(z)",
                                  arg=t("web.stil.wert.sie"))
        await stilzeile(s, "du_sie").get_by_role("alert").filter(has_text=t("web.fehler")).wait_for()
        assert await stilzeile(s, "du_sie").get_by_role("group").is_visible()  # der Block bleibt offen
    merkmale = speicher.stil(None)["merkmale"]
    assert merkmale["du_sie"]["wert"] == "sie" and merkmale["gruss"]["herkunft"] == "ermittelt"
