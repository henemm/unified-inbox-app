"""#700: „Vom Gründerabend am 17. Nov.?“ an der Person (Entwurf C, Regel b vom 29.12.2026). Alle Daten erfunden.

Vorschlag nur, wenn nach einer Veranstaltung des gewählten Kalenders auffällig viele LinkedIn-Verbindungen kamen (mindestens 5 in
0–3 Tagen, mindestens das Dreifache der Erwartung) und die Anfrage dieser Person am Tag der Veranstaltung oder danach kam.
"""
import socket
from datetime import date, timedelta

import pytest
from aiohttp import web

from inbox.dienst import ANMELDUNG, app_bauen
from inbox.einstellungen import Einstellungen

from inbox.regeln import Fehler
from inbox.speicher import Speicher
from test_dienst import SCHLUESSEL
from test_linkedin_abgleich import kontakte, li_chat, person_von
from test_oberflaeche import BROWSER, HANDY, seite, sitzung_aus_kopf, t

TAG = "2026-11-17"
SVENJA = ("Svenja Thal", "svenja-thal-erfunden")
VORHER = ("Bruno Vorab", "bruno-vorab-erfunden")
ALT = ("Olga Ohnetag", "olga-ohnetag-erfunden")
FUELLER = [(f"Füll Person {i}", f"fuell-{i}-erfunden", "2026-11-1" + "8899"[i % 4]) for i in range(4)]


def neu(woerter=("gründerabend", "pitch"), ausschluss=("call",), kalender=("dienst",)) -> Speicher:
    return Speicher(":memory:", veranstaltung_woerter=woerter, veranstaltung_ausschluss=ausschluss, veranstaltung_kalender=kalender)


def welt(s: Speicher, titel="Gründerabend", kalender="dienst", folge="", abgesagt=False, fueller=FUELLER, anfrage="2026-11-18"):
    """Ein Kalender mit einer Veranstaltung am 17.11., LinkedIn mit Svenja (Anfrage danach), Bruno (Anfrage vorher), Olga (ohne Tag)
    und Füllkontakten. Antwort: (Speicher, Termin, {Name: Person})."""
    k = s.konto_anlegen({"kanal": "kalender", "kurzname": kalender, "bezeichnung": "Kalender"})["id"]
    termin = s.termin_aufnehmen(k, {"kennung": "ga", "folge": folge, "titel": titel, "beginn": TAG + "T18:00:00Z",
                                    "ende": TAG + "T21:00:00Z", "abgesagt": abgesagt})["termin"]
    li = s.konto_anlegen({"kanal": "linkedin", "kurzname": "linkedin", "bezeichnung": "LinkedIn"})["id"]
    for name, profil in (SVENJA, VORHER, ALT):
        li_chat(s, li, profil, name, zeit="2026-11-20T10:00:00Z")
    kontakte(s, li, (*SVENJA, "2026-11-19"), (*VORHER, "2026-11-18"), (*ALT, "2026-11-18"), *fueller)
    s.linkedin_einladungen_aufnehmen(li, {SVENJA[1]: ("person", anfrage, ""), VORHER[1]: ("person", "2026-11-09", "")})
    return termin, {n: person_von(s, p)["id"] for n, p in (SVENJA, VORHER, ALT)}


def frage(s, pid):
    return s.person(pid)["veranstaltung"]


def test_frage_nur_bei_anfrage_nach_der_veranstaltung():
    s = neu()
    termin, p = welt(s)
    assert frage(s, p["Svenja Thal"]) == {"termin": termin, "titel": "Gründerabend", "tag": TAG, "abstand": 1}
    assert frage(s, p["Bruno Vorab"]) is None  # hatte schon vorher angefragt
    assert frage(s, p["Olga Ohnetag"]) is None  # Tag der Anfrage unbekannt
    assert "veranstaltung" not in s.person(p["Svenja Thal"], fuer_claude=True)


def test_anfrage_am_selben_tag_zaehlt():
    s = neu()
    termin, p = welt(s, anfrage=TAG)
    assert frage(s, p["Svenja Thal"])["abstand"] == 0


def test_ohne_haeufung_keine_frage():
    s = neu()
    _, p = welt(s, fueller=FUELLER[:1])  # nur 4 Verbindungen in den Tagen danach
    assert frage(s, p["Svenja Thal"]) is None


def test_haeufung_muss_dreimal_ueber_der_erwartung_liegen():
    s = neu()
    umfeld = [(f"Umfeld {i}", f"umfeld-{i}-erfunden", f"2026-10-{10 + i:02d}") for i in range(15)]  # 15 in 60 Tagen: 1 je 4 Tage
    _, p = welt(s, fueller=FUELLER + umfeld)
    assert frage(s, p["Svenja Thal"]) is not None  # 7 Verbindungen, erwartet 1
    s2 = neu()
    # 40 in den 60 Tagen um die Veranstaltung (ohne 17.–20.11.): erwartet 2,7 in vier Tagen, 7 sind weniger als das Dreifache
    tage = [date(2026, 10, 18) + timedelta(days=i) for i in range(30)] + [date(2026, 11, 21) + timedelta(days=i) for i in range(10)]
    umfeld = [(f"Umfeld {i}", f"umfeld-{i}-erfunden", t.isoformat()) for i, t in enumerate(tage)]
    _, p = welt(s2, fueller=FUELLER + umfeld)
    assert frage(s2, p["Svenja Thal"]) is None


@pytest.mark.parametrize("abweichung", [{"titel": "Gründerabend Call"}, {"titel": "Teamrunde"}, {"kalender": "privat"},
                                        {"folge": "2026-11-17T18:00:00Z"}, {"abgesagt": True}])
def test_nur_passende_veranstaltungen(abweichung):
    s = neu()
    _, p = welt(s, **abweichung)
    assert frage(s, p["Svenja Thal"]) is None


def test_ohne_stichwoerter_zaehlt_jeder_titel():
    """PO 30.12.2026: Die Wörterliste war nur ein Beispiel; ohne Liste zählt jeder Termin, Ausschlusswörter gelten weiter."""
    s = neu(woerter=())
    _, p = welt(s, titel="Teamrunde")
    assert frage(s, p["Svenja Thal"]) is not None
    s2 = neu(woerter=())
    _, p = welt(s2, titel="Teamrunde Call")
    assert frage(s2, p["Svenja Thal"]) is None


def test_ohne_kalenderwahl_abgeschaltet():
    s = neu(kalender=())
    _, p = welt(s)
    assert frage(s, p["Svenja Thal"]) is None


def test_nein_kommt_nicht_wieder_und_rueckgaengig_stellt_her():
    s = neu()
    termin, p = welt(s)
    pid = p["Svenja Thal"]
    vorher = s.person(pid)
    s.veranstaltung_ablehnen(pid, termin)
    assert frage(s, pid) is None
    s.veranstaltung_ablehnen_zuruecknehmen(pid, termin)
    assert s.person(pid) == vorher
    with pytest.raises(Fehler):
        s.veranstaltung_ablehnen(pid, termin + 99)
    with pytest.raises(Fehler):
        s.veranstaltung_ablehnen(pid, termin, wer="claude")


def test_ja_traegt_woher_ein_und_rueckgaengig_stellt_den_vorigen_stand_her():
    s = neu()
    _, p = welt(s)
    pid = p["Svenja Thal"]
    vorher = s.person(pid)
    s.woher_setzen(pid, "Gründerabend, 17.11.2026")
    nachher = s.person(pid)
    assert nachher["woher"]["text"] == "Gründerabend, 17.11.2026" and nachher["veranstaltung"] is None
    s.woher_setzen(pid, "")
    assert s.person(pid) == vorher


# ---- In der Web-App (Entwurf C): die Frage im leeren Abschnitt „Woher du sie kennst“ ---------------------------------------

@pytest.fixture
def speicher():
    s = neu()
    yield s
    s.schliessen()


@pytest.fixture
async def dienst(speicher):
    with socket.socket() as so:
        so.bind(("127.0.0.1", 0))
        port = so.getsockname()[1]
    adresse = f"http://localhost:{port}"
    app = app_bauen(Einstellungen(daten=":memory:", schluessel=SCHLUESSEL, adresse=adresse), speicher)
    app.middlewares.insert(0, sitzung_aus_kopf)
    runner = web.AppRunner(app)
    await runner.setup()
    await web.TCPSite(runner, "127.0.0.1", port).start()
    yield adresse, app[ANMELDUNG]
    await runner.cleanup()


def woher(s):
    return s.locator('[data-abschnitt="woher"]')


@pytest.mark.parametrize("browser", BROWSER)
async def test_ja_von_dort_traegt_ein_und_rueckgaengig_stellt_her(dienst, speicher, browser):
    _, p = welt(speicher)
    pid = p["Svenja Thal"]
    vorher = speicher.person(pid)
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad=f"/#/personen/{pid}") as s:
        await woher(s).get_by_text("Vom Gründerabend am 17. Nov.?").wait_for()
        text = await woher(s).inner_text()
        assert "⚙︎ Die LinkedIn-Anfrage kam am Tag danach." in text and t("web.person.woher_leer") not in text
        assert t("web.person.woher_selbst") not in text
        await woher(s).get_by_role("button", name="Ja, von dort").click()
        await woher(s).get_by_text("Gründerabend, 17.11.2026").wait_for()
        assert await woher(s).locator("[data-veranstaltung]").count() == 0
        await s.locator(".handgriff-hinweis").get_by_text(t("web.person.veranstaltung_eingetragen")).wait_for()
        await s.locator(".handgriff-hinweis").get_by_role("button", name=t("web.handgriff.rueckgaengig")).click()
        await woher(s).get_by_text("Vom Gründerabend am 17. Nov.?").wait_for()
    assert speicher.person(pid) == vorher


@pytest.mark.parametrize("browser", BROWSER)
async def test_nein_blendet_aus_und_rueckgaengig_holt_die_frage_zurueck(dienst, speicher, browser):
    _, p = welt(speicher)
    pid = p["Svenja Thal"]
    vorher = speicher.person(pid)
    async with seite(dienst, browser, HANDY, angemeldet=True, pfad=f"/#/personen/{pid}") as s:
        await woher(s).get_by_text("Vom Gründerabend am 17. Nov.?").wait_for()
        await woher(s).get_by_role("button", name="Nein", exact=True).click()
        await woher(s).get_by_text(t("web.person.woher_leer")).wait_for()
        assert speicher.person(pid)["veranstaltung"] is None
        await s.locator(".handgriff-hinweis").get_by_role("button", name=t("web.handgriff.rueckgaengig")).click()
        await woher(s).get_by_text("Vom Gründerabend am 17. Nov.?").wait_for()
    assert speicher.person(pid) == vorher
