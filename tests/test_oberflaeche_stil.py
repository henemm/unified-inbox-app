"""Dein Stil an der Person in der Web-App (Issue #121, Teil von Epic #9; docs/specs/fast/antworten-web-stil-setup.md).

Browser-Tests (Chromium, Rechner und Handy) gegen den Testdienst. Alle Daten sind erfunden: Robin Keller schreibt aus dem
Beispielmonat (tests/beispiel.py) an ausgedachte Leute unter Adressen der reservierten Endung `.example`.

Vertrag mit der Oberfläche, auf den sich diese Tests stützen:
- Abschnitt `[data-abschnitt="stil"]` direkt vor `[data-abschnitt="notiz"]`, Überschrift „Dein Stil mit {name}“.
- Je Merkmal eine Zeile `[data-merkmal="du_sie|anrede|gruss|laenge|sprache"]` mit Beschriftung, Wert und „Ändern“;
  die Zeile „gruss“ zeigt Gruß und Unterschrift.
- „Ändern“ öffnet einen Block als Gruppe (`role="group"`) mit dem Namen „{Merkmal} ändern“; die Felder tragen die
  Beschriftung des Merkmals (bei Gruß: „Gruß“ und „Unterschrift“), dazu „Sichern“ und „Wie ermittelt“.
- Fehler erscheinen als `role="alert"` mit „web.fehler“.
"""
import re
from datetime import date, datetime, timedelta
from pathlib import Path

import pytest

import beispiel
from inbox import stil, texte
from test_oberflaeche import HANDY, RECHNER, axe_modul, dienst, seite, t  # noqa: F401 – dienst ist eine Fixture

BROWSER = "chromium"
APP_JS = Path(texte.__file__).parent / "oberflaeche" / "app.js"
IDA_MAIL = "Ida.Sommer@Sommer-Familie.example"
ZEILEN = ("du_sie", "anrede", "gruss", "laenge", "sprache")
BESCHRIFTUNG = {"du_sie": "web.stil.du_sie", "anrede": "web.stil.anrede", "gruss": "web.stil.gruss",
                "laenge": "web.stil.laenge", "sprache": "web.stil.sprache"}

# Wortlaut aus der Freigabe vom 24.12.2026 (Issue #9) und den Festlegungen der Spec.
FREIGABE = {
    "web.stil.kurz": "Dein Stil: {werte}",
    "web.stil.kurzwert.kurz": "kurz",
    "web.stil.kurzwert.mittel": "mittel",
    "web.stil.kurzwert.lang": "lang",
    "web.stil.du_sie": "Du oder Sie",
    "web.stil.anrede": "Anrede",
    "web.stil.gruss": "Gruß",
    "web.stil.unterschrift": "Unterschrift",
    "web.stil.laenge": "Länge",
    "web.stil.sprache": "Sprache",
    "web.stil.wert.du": "du",
    "web.stil.wert.sie": "Sie",
    "web.stil.wert.kurz": "kurz, meist 2 bis 4 Sätze",
    "web.stil.wert.mittel": "mittel, meist 4 bis 8 Sätze",
    "web.stil.wert.lang": "lang, meist mehr als 8 Sätze",
    "web.stil.wert.de": "Deutsch",
    "web.stil.wert.en": "Englisch",
    "web.stil.zitat": "„{wert}“",
    "web.stil.aendern": "Ändern",
    "web.stil.aendern_titel": "{merkmal} ändern",
    "web.stil.sichern": "Sichern",
    "web.stil.wie_ermittelt": "Wie ermittelt",
    "web.stil.geaendert": "von dir geändert am {tag}",
    "web.stil.ermittelt": ("Ermittelt aus {n} Mails, die du {name} geschrieben hast, zuletzt {wann}. "
                           "Was du änderst, gilt und wird nie überschrieben."),
    "web.stil.ermittelt_ohne_zuletzt": ("Ermittelt aus {n} Mails, die du {name} geschrieben hast. "
                                        "Was du änderst, gilt und wird nie überschrieben."),
    "web.stil.allgemein": "Gilt, bis du einer Person zweimal geschrieben hast.",
    "web.stil.nicht_fuer_claude": "Claude sieht diese Person nicht und entwirft ihr keine Antworten.",
}

DU = "Hallo {vorname},\n\nkannst du mir bis Freitag dein Angebot schicken? Danke dir.\n\nViele Grüße\nRobin"


def zitat(wert: str) -> str:
    return texte.text("de", "web.stil.zitat", wert=wert)


def heute_kurz() -> str:
    """Wie die Seite ein Datum kurz zeigt (de-DE, Tag und Monat als Zahl): „25.12.“."""
    d = date.today()
    return f"{d.day}.{d.month}."


def abschnitt(s, name):
    return s.locator(f'[data-abschnitt="{name}"]')


def zeile(s, merkmal):
    return abschnitt(s, "stil").locator(f'[data-merkmal="{merkmal}"]')


def block(s, merkmal):
    titel = texte.text("de", "web.stil.aendern_titel", merkmal=t(BESCHRIFTUNG[merkmal]))
    return s.get_by_role("group", name=titel)


async def aufklappen(s):
    """Der Abschnitt ist beim Öffnen zu (#359); ein Tipp auf die Zeile zeigt die Werte mit „Ändern“."""
    karte = abschnitt(s, "stil").locator("details")
    await karte.wait_for()
    if await karte.get_attribute("open") is None:
        await karte.locator("summary").click()


async def oeffnen(s, merkmal):
    await zeile(s, merkmal).get_by_role("button", name=t("web.stil.aendern")).click()
    await block(s, merkmal).wait_for()
    return block(s, merkmal)


class Gesendet:
    """Mails aus „Gesendet“ im Konto „mail-privat“ des Beispielmonats; `vor` zählt Tage vor heute, 12 Uhr Ortszeit."""

    def __init__(self, speicher, nummern):
        self.speicher, self.konto, self.nummer = speicher, nummern["konten"]["mail-privat"], 0

    def an(self, name, adresse, vor=1):
        self.nummer += 1
        zeit = (datetime.now().astimezone() - timedelta(days=vor)).replace(hour=12, minute=0, second=0, microsecond=0)
        self.speicher.rohnachricht_aufnehmen(self.konto, {
            "kennung": f"<stil-web-{self.nummer}@keller.example>", "verweise": [],
            "unterhaltung": {"titel": f"Angebot {self.nummer}", "art": "direkt"},
            "zeit": zeit.isoformat(timespec="seconds"), "richtung": "ausgehend",
            "von": {"art": "mail", "wert": beispiel.ICH_PRIVAT, "name": beispiel.ICH},
            "an": [{"art": "mail", "wert": adresse, "name": name}], "betreff": f"Angebot {self.nummer}",
            "text": DU.format(vorname=name.split()[0]), "original": f"Gesendet/{self.nummer}"})
        self.speicher.stil_alle()


@pytest.fixture
def welt(monat):
    """Zu den Mails des Beispielmonats bekommt Jonas Albrecht drei weitere von Robin (die letzte gestern); Ida Sommer hat
    aus dem Beispielmonat nur eine, für sie gilt also das allgemeine Profil."""
    speicher, nummern = monat
    post = Gesendet(speicher, nummern)
    for vor in (3, 2, 1):
        post.an("Jonas Albrecht", beispiel.JONAS_MAIL, vor=vor)
    jonas, ida = nummern["personen"]["Jonas Albrecht"], nummern["personen"]["Ida Sommer"]
    assert speicher.stil(jonas)["gilt"] == "person" and speicher.stil(jonas)["mails"] >= 3
    assert speicher.stil(ida)["gilt"] == "allgemein" and speicher.stil(ida)["mails"] == 1
    return {"speicher": speicher, "post": post, "jonas": jonas, "ida": ida, "n": speicher.stil(jonas)["mails"]}


def ermittelt(n: int, name: str, wann: str = "gestern") -> str:
    return texte.text("de", "web.stil.ermittelt", n=n, name=name, wann=wann)


def geaendert_vorsilbe() -> str:
    return t("web.stil.geaendert").split("{")[0].strip()


# ---- AC-1: Werte und Herkunft ----------------------------------------------------------------------------------------

async def test_stil_zeigt_werte_und_herkunft(dienst, welt):  # AC-1
    async with seite(dienst, BROWSER, RECHNER, angemeldet=True, pfad=f"/#/personen/{welt['jonas']}") as s:
        await aufklappen(s)
        namen = await s.evaluate("() => [...document.querySelectorAll('[data-abschnitt]')].map((e) => e.dataset.abschnitt)")
        assert namen[namen.index("notiz") - 1] == "stil"
        assert await abschnitt(s, "stil").locator("h2").count() == 0  # die Zeile nennt sich selbst (#359)
        erwartet = {"du_sie": [t("web.stil.wert.du")], "anrede": [zitat("Hallo Jonas")],
                    "gruss": [zitat("Viele Grüße"), "Robin"], "laenge": [t("web.stil.wert.kurz")],
                    "sprache": [t("web.stil.wert.de")]}
        for merkmal in ZEILEN:
            text = await zeile(s, merkmal).inner_text()
            assert t(BESCHRIFTUNG[merkmal]) in text, merkmal
            for teil in erwartet[merkmal]:
                assert teil in text, (merkmal, teil, text)
            assert await zeile(s, merkmal).get_by_role("button", name=t("web.stil.aendern")).count() == 1
        gesamt = await abschnitt(s, "stil").inner_text()
        assert geaendert_vorsilbe() not in gesamt
        assert ermittelt(welt["n"], "Jonas Albrecht") in gesamt
        assert t("web.stil.allgemein") not in gesamt


async def test_ohne_mails_und_ohne_aenderung_kein_abschnitt(dienst, monat):  # AC-1
    speicher, nummern = monat  # der Beispielmonat allein rechnet keine Stilprofile: nichts ermittelt, nichts geändert
    nr = nummern["personen"]["Jonas Albrecht"]
    assert all(e["wert"] is None for e in speicher.stil(nr)["merkmale"].values())
    async with seite(dienst, BROWSER, RECHNER, angemeldet=True, pfad=f"/#/personen/{nr}") as s:
        await abschnitt(s, "notiz").wait_for()
        assert await abschnitt(s, "stil").count() == 0


# ---- #359: zugeklappt ------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("groesse", [HANDY, RECHNER])
async def test_stil_ist_beim_oeffnen_zu_und_bleibt_beim_aendern_offen(dienst, welt, groesse):
    async with seite(dienst, BROWSER, groesse, angemeldet=True, pfad=f"/#/personen/{welt['jonas']}") as s:
        karte = abschnitt(s, "stil").locator("details")
        await karte.wait_for()
        werte = [t("web.stil.wert.du"), zitat("Hallo Jonas"), zitat("Viele Grüße"), t("web.stil.kurzwert.kurz"), t("web.stil.wert.de")]
        assert await karte.locator("summary").inner_text() == texte.text("de", "web.stil.kurz", werte=" · ".join(werte))
        assert not await zeile(s, "anrede").is_visible()
        await karte.locator("summary").click()
        b = await oeffnen(s, "anrede")
        await b.get_by_label(t("web.stil.anrede"), exact=True).fill("Moin Jonas")
        await b.get_by_role("button", name=t("web.stil.sichern")).click()
        await s.wait_for_function("(z) => (document.querySelector('[data-abschnitt=stil] summary')?.textContent ?? '').includes(z)",
                                  arg=zitat("Moin Jonas"))
        assert await zeile(s, "anrede").is_visible()  # nach dem Sichern bleibt der Abschnitt offen
        await karte.locator("summary").click()
        assert not await zeile(s, "anrede").is_visible()
        await karte.locator("summary").click()
        await s.reload()
        await karte.wait_for()
        assert await karte.get_attribute("open") is None


async def test_trennen_bricht_nicht_um(dienst, welt):
    speicher, jonas = welt["speicher"], welt["jonas"]
    speicher.db.execute("UPDATE kennungen SET wert = ? WHERE person_id = ? AND art = 'mail'", ("jonas.albrecht.mit.sehr.langer.adresse@familie-albrecht.example", jonas))
    speicher.db.execute("INSERT INTO kennungen (art, wert, person_id, erstellt) VALUES ('telefon', '+491700000000', ?, '2026-01-01T00:00:00Z')", (jonas,))
    async with seite(dienst, BROWSER, HANDY, angemeldet=True, pfad=f"/#/personen/{jonas}") as s:
        knopf = s.locator(".kennung .knopf").first
        await knopf.wait_for()
        assert await knopf.evaluate("(e) => { const r = document.createRange(); r.selectNodeContents(e); return r.getClientRects().length; }") == 1


# ---- AC-2: Ändern und Sichern ----------------------------------------------------------------------------------------

async def test_anrede_aendern_gilt_sofort_und_nach_neuladen(dienst, welt):  # AC-2
    speicher, jonas = welt["speicher"], welt["jonas"]
    async with seite(dienst, BROWSER, RECHNER, angemeldet=True, pfad=f"/#/personen/{jonas}") as s:
        await aufklappen(s)
        b = await oeffnen(s, "anrede")
        await b.get_by_label(t("web.stil.anrede"), exact=True).fill("Moin Jonas")
        await b.get_by_role("button", name=t("web.stil.sichern")).click()
        await s.wait_for_function("(z) => (document.querySelector('[data-abschnitt=stil] [data-merkmal=anrede]')?.innerText ?? '').includes(z)",
                                  arg=zitat("Moin Jonas"))
        erwartet = texte.text("de", "web.stil.geaendert", tag=heute_kurz())
        assert erwartet in await zeile(s, "anrede").inner_text()
        await s.reload()
        await aufklappen(s)
        await zeile(s, "anrede").wait_for()
        text = await zeile(s, "anrede").inner_text()
        assert zitat("Moin Jonas") in text and erwartet in text
        assert geaendert_vorsilbe() not in await zeile(s, "gruss").inner_text()
    anrede = speicher.stil(jonas)["merkmale"]["anrede"]
    assert anrede["wert"] == "Moin Jonas" and anrede["herkunft"] == "geaendert"


async def test_gruss_und_unterschrift_gemeinsam(dienst, welt):  # AC-2
    speicher, jonas = welt["speicher"], welt["jonas"]
    async with seite(dienst, BROWSER, RECHNER, angemeldet=True, pfad=f"/#/personen/{jonas}") as s:
        await aufklappen(s)
        b = await oeffnen(s, "gruss")
        await b.get_by_label(t("web.stil.gruss"), exact=True).fill("Bis bald")
        await b.get_by_label(t("web.stil.unterschrift"), exact=True).fill("R. Keller")
        await b.get_by_role("button", name=t("web.stil.sichern")).click()
        await s.wait_for_function("(z) => (document.querySelector('[data-abschnitt=stil] [data-merkmal=gruss]')?.innerText ?? '').includes(z)",
                                  arg=zitat("Bis bald"))
        await s.reload()
        await aufklappen(s)
        await zeile(s, "gruss").wait_for()
        text = await zeile(s, "gruss").inner_text()
        assert zitat("Bis bald") in text and "R. Keller" in text and geaendert_vorsilbe() in text
    merkmale = speicher.stil(jonas)["merkmale"]
    assert merkmale["gruss"]["wert"] == "Bis bald" and merkmale["gruss"]["herkunft"] == "geaendert"
    assert merkmale["unterschrift"]["wert"] == "R. Keller" and merkmale["unterschrift"]["herkunft"] == "geaendert"


@pytest.mark.parametrize("merkmal,wert,anzeige", [("du_sie", "sie", "web.stil.wert.sie"), ("laenge", "lang", "web.stil.wert.lang"),
                                                  ("sprache", "en", "web.stil.wert.en")])
async def test_auswahl_aendern(dienst, welt, merkmal, wert, anzeige):  # AC-2
    speicher, jonas = welt["speicher"], welt["jonas"]
    async with seite(dienst, BROWSER, HANDY, angemeldet=True, pfad=f"/#/personen/{jonas}") as s:
        await aufklappen(s)
        b = await oeffnen(s, merkmal)
        feld = b.get_by_label(t(BESCHRIFTUNG[merkmal]), exact=True)
        werte = await feld.evaluate("(e) => [...e.options].map((o) => o.value).filter((v) => v)")
        assert werte == list(stil.WERTE[merkmal])
        await feld.select_option(wert)
        await b.get_by_role("button", name=t("web.stil.sichern")).click()
        await s.wait_for_function("([m, g]) => (document.querySelector('[data-abschnitt=stil] [data-merkmal=' + m + ']')?.innerText ?? '').includes(g)",
                                  arg=[merkmal, geaendert_vorsilbe()])
        assert t(anzeige) in await zeile(s, merkmal).inner_text()
    assert speicher.stil(jonas)["merkmale"][merkmal]["wert"] == wert


# ---- AC-3: Wie ermittelt ---------------------------------------------------------------------------------------------

async def test_wie_ermittelt_entfernt_die_aenderung(dienst, welt):  # AC-3
    speicher, jonas = welt["speicher"], welt["jonas"]
    speicher.stil_aendern(jonas, "anrede", "Moin Jonas", wer="ich")
    async with seite(dienst, BROWSER, RECHNER, angemeldet=True, pfad=f"/#/personen/{jonas}") as s:
        await aufklappen(s)
        assert geaendert_vorsilbe() in await zeile(s, "anrede").inner_text()
        b = await oeffnen(s, "anrede")
        await b.get_by_role("button", name=t("web.stil.wie_ermittelt")).click()
        await s.wait_for_function("(z) => (document.querySelector('[data-abschnitt=stil] [data-merkmal=anrede]')?.innerText ?? '').includes(z)",
                                  arg=zitat("Hallo Jonas"))
        assert geaendert_vorsilbe() not in await zeile(s, "anrede").inner_text()
        assert ermittelt(welt["n"], "Jonas Albrecht") in await abschnitt(s, "stil").inner_text()
        await s.reload()
        await aufklappen(s)
        await zeile(s, "anrede").wait_for()
        assert zitat("Hallo Jonas") in await zeile(s, "anrede").inner_text()
    assert speicher.stil(jonas)["merkmale"]["anrede"]["herkunft"] == "ermittelt"


# ---- AC-4: Fehler lassen den Block offen -----------------------------------------------------------------------------

async def wert_setzen(feld, wert: str) -> None:
    """Setzt den Wert am Feld vorbei an Längengrenze und Auswahl, wie es eine manipulierte Seite täte."""
    await feld.evaluate("""(e, wert) => {
        if (e.tagName === 'SELECT' && ![...e.options].some((o) => o.value === wert)) e.append(new Option(wert, wert));
        e.removeAttribute('maxlength');
        e.value = wert;
        e.dispatchEvent(new Event('input', { bubbles: true }));
        e.dispatchEvent(new Event('change', { bubbles: true }));
    }""", wert)


@pytest.mark.parametrize("merkmal,feld,wert", [("anrede", "web.stil.anrede", "x" * (stil.TEXT_HOECHSTENS + 1)),
                                               ("anrede", "web.stil.anrede", ""),
                                               ("gruss", "web.stil.unterschrift", ""),
                                               ("gruss", "web.stil.gruss", "y" * (stil.TEXT_HOECHSTENS + 1)),
                                               ("du_sie", "web.stil.du_sie", "ihr")],
                         ids=["zu-lang", "leer", "unterschrift-leer", "gruss-zu-lang", "ausserhalb-der-auswahl"])
async def test_ungueltige_eingabe_bleibt_offen_mit_meldung(dienst, welt, merkmal, feld, wert):  # AC-4
    speicher, jonas = welt["speicher"], welt["jonas"]
    vorher = speicher.stil(jonas)
    async with seite(dienst, BROWSER, RECHNER, angemeldet=True, pfad=f"/#/personen/{jonas}") as s:
        await aufklappen(s)
        b = await oeffnen(s, merkmal)
        if merkmal == "gruss":  # das andere Feld gültig: gesichert wird trotzdem nichts
            andere = "web.stil.gruss" if feld == "web.stil.unterschrift" else "web.stil.unterschrift"
            await b.get_by_label(t(andere), exact=True).fill("Bis bald")
        await wert_setzen(b.get_by_label(t(feld), exact=True), wert)
        await b.get_by_role("button", name=t("web.stil.sichern")).click()
        await s.get_by_role("alert").filter(has_text=t("web.fehler")).first.wait_for()
        assert await block(s, merkmal).is_visible()
    assert speicher.stil(jonas) == vorher


async def test_dienstfehler_bleibt_offen_mit_meldung(dienst, welt):  # AC-4
    speicher, jonas = welt["speicher"], welt["jonas"]
    vorher = speicher.stil(jonas)
    async with seite(dienst, BROWSER, RECHNER, angemeldet=True, pfad=f"/#/personen/{jonas}", worker=False) as s:
        await s.route("**/api/personen/*/stil/*", lambda r: r.fulfill(status=500, content_type="application/json", body="{}"))
        await aufklappen(s)
        b = await oeffnen(s, "anrede")
        await b.get_by_label(t("web.stil.anrede"), exact=True).fill("Moin Jonas")
        await b.get_by_role("button", name=t("web.stil.sichern")).click()
        await s.get_by_role("alert").filter(has_text=t("web.fehler")).first.wait_for()
        assert await block(s, "anrede").is_visible()
        await b.get_by_role("button", name=t("web.stil.wie_ermittelt")).click()
        await s.wait_for_timeout(300)
        assert await block(s, "anrede").is_visible()
    assert speicher.stil(jonas) == vorher


# ---- Nachträge aus der Prüfung (F001, F002): nur Geändertes senden, nach Teilerfolg die Wahrheit zeigen -------------

def stil_posts(s) -> list:
    """Sammelt die Körper aller POST-Aufrufe an …/stil/… der Seite."""
    gesendet = []
    s.on("request", lambda r: gesendet.append(r.post_data_json) if r.method == "POST" and "/stil/" in r.url else None)
    return gesendet


def zeile_enthaelt(merkmal: str) -> str:
    return ("(z) => (document.querySelector('[data-abschnitt=stil] [data-merkmal=" + merkmal + "]')?.innerText ?? '').includes(z)")


async def test_gruss_ohne_unterschrift_sendet_nur_den_gruss(dienst, welt):  # AC-2, F002
    speicher, jonas = welt["speicher"], welt["jonas"]
    async with seite(dienst, BROWSER, RECHNER, angemeldet=True, pfad=f"/#/personen/{jonas}", worker=False) as s:
        async def ohne_unterschrift(route):
            antwort = await route.fetch()
            daten = await antwort.json()
            daten["stil"]["merkmale"]["unterschrift"] = {"wert": None, "herkunft": "ermittelt", "mails": 0, "zuletzt": None,
                                                         "geaendert": None}
            await route.fulfill(response=antwort, json=daten)
        await s.route("**/api/personen/*/stil", ohne_unterschrift)
        await s.reload()  # die Seite lud schon vor der Umleitung
        gesendet = stil_posts(s)
        await aufklappen(s)
        b = await oeffnen(s, "gruss")
        assert await b.get_by_label(t("web.stil.unterschrift"), exact=True).input_value() == ""
        await b.get_by_label(t("web.stil.gruss"), exact=True).fill("Bis bald")
        await b.get_by_role("button", name=t("web.stil.sichern")).click()
        await s.wait_for_function(zeile_enthaelt("gruss"), arg=zitat("Bis bald"))
        assert await s.get_by_role("alert").filter(has_text=t("web.fehler")).count() == 0
    assert gesendet == [{"merkmal": "gruss", "wert": "Bis bald"}]
    merkmale = speicher.stil(jonas)["merkmale"]
    assert merkmale["gruss"]["herkunft"] == "geaendert" and merkmale["unterschrift"]["herkunft"] == "ermittelt"


@pytest.mark.parametrize("merkmal", ["anrede", "gruss", "du_sie"])
async def test_sichern_ohne_aenderung_ruft_nichts_auf(dienst, welt, merkmal):  # F002
    speicher, jonas = welt["speicher"], welt["jonas"]
    vorher = speicher.stil(jonas)
    async with seite(dienst, BROWSER, RECHNER, angemeldet=True, pfad=f"/#/personen/{jonas}", worker=False) as s:
        gesendet = stil_posts(s)
        await aufklappen(s)
        b = await oeffnen(s, merkmal)
        await b.get_by_role("button", name=t("web.stil.sichern")).click()
        await s.wait_for_timeout(500)
        assert await s.get_by_role("alert").filter(has_text=t("web.fehler")).count() == 0
    assert gesendet == []
    assert speicher.stil(jonas) == vorher


async def test_teilerfolg_beim_gruss_zeigt_den_gespeicherten_stand(dienst, welt):  # AC-4, F001
    speicher, jonas = welt["speicher"], welt["jonas"]
    async with seite(dienst, BROWSER, RECHNER, angemeldet=True, pfad=f"/#/personen/{jonas}", worker=False) as s:
        async def zweiter_scheitert(route):
            if (route.request.post_data_json or {}).get("merkmal") == "unterschrift":
                await route.fulfill(status=500, content_type="application/json", body="{}")
            else:
                await route.continue_()
        await s.route("**/api/personen/*/stil/*", zweiter_scheitert)
        await aufklappen(s)
        b = await oeffnen(s, "gruss")
        await b.get_by_label(t("web.stil.gruss"), exact=True).fill("Bis bald")
        await b.get_by_label(t("web.stil.unterschrift"), exact=True).fill("R. Keller")
        await b.get_by_role("button", name=t("web.stil.sichern")).click()
        await s.wait_for_function(zeile_enthaelt("gruss"), arg=zitat("Bis bald"))
        await s.get_by_role("alert").filter(has_text=t("web.fehler")).first.wait_for()
        assert await block(s, "gruss").is_visible()
        text = await zeile(s, "gruss").inner_text()
        assert "R. Keller" not in text and geaendert_vorsilbe() in text
    merkmale = speicher.stil(jonas)["merkmale"]
    assert merkmale["gruss"]["wert"] == "Bis bald" and merkmale["gruss"]["herkunft"] == "geaendert"
    assert merkmale["unterschrift"]["herkunft"] == "ermittelt"


async def test_teilerfolg_bei_wie_ermittelt_zeigt_den_gespeicherten_stand(dienst, welt):  # AC-3, AC-4, F001
    speicher, jonas = welt["speicher"], welt["jonas"]
    speicher.stil_aendern(jonas, "gruss", "Bis bald", wer="ich")
    speicher.stil_aendern(jonas, "unterschrift", "R. Keller", wer="ich")
    async with seite(dienst, BROWSER, RECHNER, angemeldet=True, pfad=f"/#/personen/{jonas}", worker=False) as s:
        async def zweiter_scheitert(route):
            if (route.request.post_data_json or {}).get("merkmal") == "unterschrift":
                await route.fulfill(status=500, content_type="application/json", body="{}")
            else:
                await route.continue_()
        await s.route("**/api/personen/*/stil/*", zweiter_scheitert)
        await aufklappen(s)
        b = await oeffnen(s, "gruss")
        await b.get_by_role("button", name=t("web.stil.wie_ermittelt")).click()
        await s.wait_for_function(zeile_enthaelt("gruss"), arg=zitat("Viele Grüße"))
        await s.get_by_role("alert").filter(has_text=t("web.fehler")).first.wait_for()
        assert await block(s, "gruss").is_visible()
        text = await zeile(s, "gruss").inner_text()
        assert "R. Keller" in text and geaendert_vorsilbe() in text
    merkmale = speicher.stil(jonas)["merkmale"]
    assert merkmale["gruss"]["herkunft"] == "ermittelt" and merkmale["unterschrift"]["herkunft"] == "geaendert"


# ---- AC-5: Allgemeines Profil bis zur zweiten Mail -------------------------------------------------------------------

async def test_allgemein_bis_zur_zweiten_mail(dienst, welt):  # AC-5
    speicher, ida = welt["speicher"], welt["ida"]
    vorsilbe = t("web.stil.ermittelt").split("{")[0].strip()
    async with seite(dienst, BROWSER, RECHNER, angemeldet=True, pfad=f"/#/personen/{ida}") as s:
        await aufklappen(s)
        gesamt = await abschnitt(s, "stil").inner_text()
        assert t("web.stil.allgemein") in gesamt and vorsilbe not in gesamt
        assert zitat("Hallo") in await zeile(s, "anrede").inner_text()  # allgemein nur das Anredewort
        assert zitat("Hallo Ida") not in await zeile(s, "anrede").inner_text()
        welt["post"].an("Ida Sommer", IDA_MAIL, vor=1)
        assert speicher.stil(ida)["gilt"] == "person"
        await s.reload()
        await aufklappen(s)
        gesamt = await abschnitt(s, "stil").inner_text()
        assert ermittelt(2, "Ida Sommer") in gesamt and t("web.stil.allgemein") not in gesamt
        assert zitat("Hallo Ida") in await zeile(s, "anrede").inner_text()


# ---- AC-6: Satz bei „Nicht für Claude“ -------------------------------------------------------------------------------

@pytest.mark.parametrize("person", ["Jonas Albrecht", "Dr. Helene Voss"])
async def test_satz_unter_nicht_fuer_claude(dienst, monat, person):  # AC-6
    _, nummern = monat
    satz = t("web.stil.nicht_fuer_claude")
    async with seite(dienst, BROWSER, HANDY, angemeldet=True, pfad=f"/#/personen/{nummern['personen'][person]}") as s:
        schalter = s.get_by_role("switch", name=t("web.person.nicht_fuer_claude"))
        await schalter.wait_for()
        erklaerung = s.get_by_text(satz, exact=True)
        await erklaerung.wait_for()
        danach = await schalter.evaluate("(b, satz) => { const e = [...document.querySelectorAll('main *')].find((x) => x.textContent === satz);"
                                         " return !!e && !!(b.compareDocumentPosition(e) & Node.DOCUMENT_POSITION_FOLLOWING); }", satz)
        assert danach
    englisch = texte.text("en", "web.stil.nicht_fuer_claude")
    assert englisch.strip() and englisch != satz


# ---- AC-7: Katalog, Maße, Zugänglichkeit -----------------------------------------------------------------------------

def test_texte_im_katalog_wortlich_und_englisch():  # AC-7
    de, en = texte.KATALOGE["de"], texte.KATALOGE["en"]
    for schluessel, wortlaut in FREIGABE.items():
        assert de.get(schluessel) == wortlaut, schluessel
        assert en.get(schluessel, "").strip(), schluessel
    code = APP_JS.read_text(encoding="utf-8")
    for schluessel in ("web.stil.kurz", "web.stil.ermittelt", "web.stil.allgemein", "web.stil.wie_ermittelt",
                       "web.stil.nicht_fuer_claude", "web.stil.wert.kurz"):
        assert FREIGABE[schluessel].split("{")[0].strip() not in code, schluessel  # sichtbare Texte nie im Code
    assert "web.stil." in code


@pytest.mark.parametrize("farben", ["light", "dark"])
@pytest.mark.parametrize("groesse", [HANDY, RECHNER], ids=["handy", "rechner"])
async def test_stil_barrierefrei_und_ohne_waagerechtes_scrollen(dienst, welt, farben, groesse):  # AC-7
    async with seite(dienst, BROWSER, groesse, angemeldet=True, farben=farben, pfad=f"/#/personen/{welt['jonas']}") as s:
        await aufklappen(s)
        for schritt in ("zu", "offen"):
            if schritt == "offen":
                await oeffnen(s, "gruss")
            assert not await s.evaluate("() => document.documentElement.scrollWidth > document.documentElement.clientWidth"), schritt
            ergebnis = await axe_modul.Axe().run(s)
            assert not [(v["id"], v["help"]) for v in ergebnis.response["violations"]], (schritt, farben)


# ---- AC-8: nur erfundene Daten ---------------------------------------------------------------------------------------

def test_nur_erfundene_adressen():  # AC-8
    quelltext = Path(__file__).read_text(encoding="utf-8")
    adressen = re.findall(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+", quelltext) + [beispiel.JONAS_MAIL, beispiel.ICH_PRIVAT, IDA_MAIL]
    assert adressen and all(a.lower().endswith(".example") for a in adressen), adressen
