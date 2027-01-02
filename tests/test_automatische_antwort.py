"""Eine automatische Antwort zählt nicht als Antwort (#286, Bauschritt 1 von #282; docs/specs/feature/automatische-antworten.md,
Einstufung wie AC-17 in docs/specs/feature/email.md). Alle Daten sind erfunden."""
from datetime import datetime, timedelta, timezone

import pytest

from inbox import mail

ICH = ("Robin Keller", "robin@keller.example")
MIRA = ("Mira Lorenz", "mira@lorenz-beispiel.example")
LENA = ("Lena Frei", "lena@frei-beispiel.example")
JETZT = datetime(2026, 12, 29, 12, 0, tzinfo=timezone.utc)


def _aufnehmen(speicher, konto, daten, zeit, gesendet=False):
    roh = mail.rohnachricht(daten, zeit, gesendet=gesendet, eigene=(ICH[1],))
    return speicher.rohnachricht_aufnehmen(konto, roh)["unterhaltung"]


def _text(von, an, betreff, kennung, zeit, antwort_auf=None, kopf=(), text="Hallo."):
    from email.message import EmailMessage
    from email.utils import format_datetime
    m = EmailMessage()
    m["From"], m["To"], m["Subject"], m["Message-ID"], m["Date"] = f"{von[0]} <{von[1]}>", f"{an[0]} <{an[1]}>", betreff, kennung, format_datetime(zeit)
    if antwort_auf:
        m["In-Reply-To"] = antwort_auf
    for name, wert in kopf:
        m[name] = wert
    m.set_content(text)
    return m.as_bytes()


@pytest.fixture
def faden(speicher):
    """Ich schreibe Mira am Samstag eine Frage; eine Abwesenheitsnotiz kommt zurück."""
    konto = speicher.konto_anlegen({"kanal": "mail", "kurzname": "mail-test", "bezeichnung": "Mail Test"})["id"]
    speicher.eigene_kennung_anlegen({"art": "mail", "wert": ICH[1], "name": ICH[0]})
    t = JETZT - timedelta(days=3)
    u = _aufnehmen(speicher, konto, _text(ICH, MIRA, "Sommerfest 2027", "<frage-1@keller.example>", t, text="Hast du Zeit für das Sommerfest?"),
                   t, gesendet=True)
    t2 = t + timedelta(minutes=1)
    u2 = _aufnehmen(speicher, konto, _text(MIRA, ICH, "Automatische Antwort: Sommerfest 2027", "<abw-1@lorenz-beispiel.example>", t2,
                                           antwort_auf="<frage-1@keller.example>", kopf=[("Auto-Submitted", "auto-replied")],
                                           text="Ich bin bis zum 4. Januar nicht im Büro."), t2)
    assert u == u2  # dieselbe Unterhaltung
    return speicher, u


def _ids(antwort):
    return [x["id"] for x in antwort["unterhaltungen"]]


def test_automatische_antwort_steht_nicht_unter_wartet_auf_dich(faden):
    speicher, u = faden
    assert u not in _ids(speicher.wartet_auf_mich(jetzt=JETZT.isoformat()))
    assert u not in _ids(speicher.eingang(wartet=True, jetzt=JETZT.isoformat()))
    assert u not in [x["id"] for x in speicher.bereiche(jetzt=JETZT.isoformat())["wartet"]["unterhaltungen"]]


def test_unterhaltung_bleibt_unter_du_wartest(faden):
    speicher, u = faden
    assert u in _ids(speicher.ich_warte(jetzt=JETZT.isoformat()))


def test_echte_antwort_nach_der_automatischen_zaehlt_wieder(faden):
    speicher, u = faden
    konto = speicher.konten()[0]["id"]
    t = JETZT - timedelta(days=2)
    _aufnehmen(speicher, konto, _text(MIRA, ICH, "Re: Sommerfest 2027", "<antw-1@lorenz-beispiel.example>", t,
                                      antwort_auf="<frage-1@keller.example>", text="Gern, melde dich."), t)
    assert u in _ids(speicher.wartet_auf_mich(jetzt=JETZT.isoformat()))
    assert u not in _ids(speicher.ich_warte(jetzt=JETZT.isoformat()))


def test_ein_mensch_der_vom_urlaub_schreibt_bleibt_eine_antwort(speicher):
    konto = speicher.konto_anlegen({"kanal": "mail", "kurzname": "mail-test", "bezeichnung": "Mail Test"})["id"]
    speicher.eigene_kennung_anlegen({"art": "mail", "wert": ICH[1], "name": ICH[0]})
    t = JETZT - timedelta(days=3)
    _aufnehmen(speicher, konto, _text(ICH, MIRA, "Termin", "<f@keller.example>", t, text="Passt Montag?"), t, gesendet=True)
    t2 = t + timedelta(hours=1)
    u = _aufnehmen(speicher, konto, _text(MIRA, ICH, "Re: Termin", "<a@lorenz-beispiel.example>", t2, antwort_auf="<f@keller.example>",
                                          text="Ich bin bis 6.1. im Urlaub."), t2)
    assert u in _ids(speicher.wartet_auf_mich(jetzt=JETZT.isoformat()))


def test_einstufung_wird_an_der_nachricht_gespeichert(faden):
    speicher, u = faden
    n = speicher.nachrichten(u)["nachrichten"]
    assert [x["automatisch"] for x in n] == [False, True]


# ---- #301: Betreff-Vorsatz ohne Kopfzeile, Bestand, Name der Zeile -------------------------------------------------------

def _ohne_kopf(speicher, betreff="Automatische Antwort: Sommerfest 2027"):
    """Wie `faden`, aber die Abwesenheitsnotiz trägt keine Kopfzeile, die sie als automatisch ausweist."""
    konto = speicher.konto_anlegen({"kanal": "mail", "kurzname": "mail-test", "bezeichnung": "Mail Test"})["id"]
    speicher.eigene_kennung_anlegen({"art": "mail", "wert": ICH[1], "name": ICH[0]})
    t = JETZT - timedelta(days=3)
    _aufnehmen(speicher, konto, _text(ICH, MIRA, "Sommerfest 2027", "<frage-1@keller.example>", t, text="Hast du Zeit?"), t, gesendet=True)
    t2 = t + timedelta(minutes=1)
    return _aufnehmen(speicher, konto, _text(MIRA, ICH, betreff, "<abw-1@lorenz-beispiel.example>", t2,
                                             antwort_auf="<frage-1@keller.example>", text="Ich bin bis zum 4. Januar nicht im Büro."), t2)


def test_abwesenheitsnotiz_ohne_kopfzeile_zaehlt_nicht_als_antwort(speicher):
    u = _ohne_kopf(speicher)
    assert [x["automatisch"] for x in speicher.nachrichten(u)["nachrichten"]] == [False, True]
    assert u not in _ids(speicher.wartet_auf_mich(jetzt=JETZT.isoformat()))
    assert u in _ids(speicher.ich_warte(jetzt=JETZT.isoformat()))


def test_betreff_nach_re_ist_ein_mensch(speicher):
    u = _ohne_kopf(speicher, "Re: Automatische Antwort: Sommerfest 2027")
    assert [x["automatisch"] for x in speicher.nachrichten(u)["nachrichten"]] == [False, False]


@pytest.mark.parametrize("betreff", ["Automatische Antwort: Sommerfest", "AUTOMATISCHE ANTWORT: x", "Automatic reply: x", "Out of Office: x",
                                     "Out-of-Office AutoReply: x", "Autoreply: x", "Abwesenheitsnotiz: x", "Abwesend: x"])
def test_betreff_vorsatz_einer_automatischen_antwort(betreff):
    from inbox import regeln
    assert regeln.mail_einstufen({}, "mira@lorenz-beispiel.example", True, betreff=betreff) == "automatisch"


@pytest.mark.parametrize("betreff", ["Urlaub im Juli?", "Re: Abwesend: Planung", "Antwort: Sommerfest", "Wir sind abwesend", "", None])
def test_betreff_ohne_vorsatz_bleibt_persoenlich(betreff):
    from inbox import regeln
    assert regeln.mail_einstufen({}, "mira@lorenz-beispiel.example", True, betreff=betreff) == "direkt"


def test_bestand_wird_nachtraeglich_eingestuft(tmp_path):
    """Schon gespeicherte Nachrichten (Stufe 34 setzte sie auf 0, die Kopfzeilen sind weg) stuft Stufe 36 nach dem Betreff ein."""
    from inbox import speicher as modul
    datei = str(tmp_path / "alt.sqlite")
    alt = modul.Speicher(datei)
    u = _ohne_kopf(alt)
    mensch = _aufnehmen(alt, alt.konten()[0]["id"], _text(MIRA, ICH, "Urlaub im Juli?", "<m-1@lorenz-beispiel.example>", JETZT - timedelta(days=5)),
                        JETZT - timedelta(days=5))
    alt.db.execute("UPDATE nachrichten SET automatisch = 0")
    alt.db.executescript("DROP TABLE IF EXISTS veranstaltung_abgelehnt; DROP TABLE linkedin_nachschlagen; DROP TABLE linkedin_einladungen; DROP TABLE firma_frage_belege; DROP TABLE firma_fragen; DROP TABLE vorgang_zustand_wahlen; DROP TABLE firma_aenderungen; DROP TABLE firma_personen; DROP TABLE firma_adressen; DROP TABLE firmen; DROP TABLE vorgang_herausnahmen; ALTER TABLE unterhaltungen DROP COLUMN gelesen; ALTER TABLE akte_belege DROP COLUMN satz; DROP TABLE IF EXISTS geraeteprotokoll; DROP TABLE IF EXISTS vorgang_erledigt_frage_belege; DROP TABLE IF EXISTS vorgang_erledigt_fragen; DROP TABLE IF EXISTS vorgang_zustand_belege; DROP TABLE IF EXISTS vorgang_zustaende; DROP TABLE IF EXISTS vorgang_punkt_belege; DROP TABLE IF EXISTS vorgang_punkte; DROP TABLE IF EXISTS vorgang_zuordnung_belege; DROP TABLE IF EXISTS vorgang_zuordnungen; DROP TABLE IF EXISTS bewertung_unterhaltungen; DROP TABLE IF EXISTS akte_vorschlag_belege; DROP TABLE IF EXISTS akte_vorschlaege; DROP TABLE IF EXISTS person_hinweise; DROP TABLE vorgang_vorschlag_belege; DROP TABLE vorgang_vorschlaege; DROP TABLE vorgang_merknamen; ALTER TABLE bewertungen DROP COLUMN hinweis; ALTER TABLE bewertungen DROP COLUMN abwesend_bis; ALTER TABLE bewertungen DROP COLUMN spaeter_bis; ALTER TABLE bewertungen DROP COLUMN vertretung; DROP TRIGGER IF EXISTS vorgang_beleg_geloescht; DROP TRIGGER IF EXISTS akte_beleg_geloescht; DROP TABLE akten_neuschreiben; DROP TABLE akte_belege; DROP TABLE akten; DROP TABLE extrakte; DROP TABLE vorgang_belege; DROP TABLE vorgaenge; ALTER TABLE vorschlaege DROP COLUMN urteil; ALTER TABLE vorschlaege DROP COLUMN urteil_text; ALTER TABLE zusammenfuehrung_gruende DROP COLUMN text; ALTER TABLE konten DROP COLUMN fuer_meets; ALTER TABLE unterhaltungen DROP COLUMN gruppe_angaben; DROP TRIGGER ansprache_kennung; DROP TRIGGER ansprache_beteiligt; DROP TRIGGER ansprache_empfaenger; DROP TRIGGER ansprache_gesendet; DROP TRIGGER ansprache_geaendert; DROP TRIGGER ansprache_geloescht; DROP TRIGGER ansprache_verschoben; DROP TRIGGER ansprache_art; DROP TRIGGER ansprache_nicht_beteiligt; DROP TRIGGER ansprache_kein_empfaenger; DROP TRIGGER ansprache_name; DROP INDEX personen_ansprache_neu; ALTER TABLE personen DROP COLUMN ansprache; ALTER TABLE personen DROP COLUMN ansprache_neu;")  # spätere Stufen laufen noch einmal
    stufe = next(i for i, s in enumerate(modul.SCHEMA) if "automatischer_betreff" in s)
    alt.db.execute(f"PRAGMA user_version = {stufe}")
    alt.schliessen()
    neu = modul.Speicher(datei)
    assert [x["automatisch"] for x in neu.nachrichten(u)["nachrichten"]] == [False, True]  # die eigene ausgehende bleibt unberührt
    assert [x["automatisch"] for x in neu.nachrichten(mensch)["nachrichten"]] == [False]
    assert u not in _ids(neu.wartet_auf_mich(jetzt=JETZT.isoformat()))
    neu.schliessen()


def test_zeile_nennt_den_absender_der_letzten_eingehenden_nachricht_nicht_eine_kopie(speicher):
    """Ich schreibe Mira, mit drei Personen in Kopie (ältere Kennungen); Mira antwortet. Die Zeile zeigt Mira."""
    konto = speicher.konto_anlegen({"kanal": "mail", "kurzname": "mail-test", "bezeichnung": "Mail Test"})["id"]
    speicher.eigene_kennung_anlegen({"art": "mail", "wert": ICH[1], "name": ICH[0]})
    kopien = [("Anna Beispiel", "anna@beispiel.example"), ("Bert Muster", "bert@muster.example")]
    t0 = JETZT - timedelta(days=9)
    for i, k in enumerate(kopien):  # die Kopie-Personen kennt der Speicher zuerst: kleinere Kennungsnummern als Mira
        _aufnehmen(speicher, konto, _text(k, ICH, f"Vorher {i}", f"<v{i}@beispiel.example>", t0), t0)
    t = JETZT - timedelta(days=3)
    from email.message import EmailMessage
    from email.utils import format_datetime
    m = EmailMessage()
    m["From"], m["To"], m["Cc"] = f"{ICH[0]} <{ICH[1]}>", f"{MIRA[0]} <{MIRA[1]}>", ", ".join(f"{n} <{a}>" for n, a in kopien)
    m["Subject"], m["Message-ID"], m["Date"] = "Sommerfest 2027", "<frage-k@keller.example>", format_datetime(t)
    m.set_content("Hast du Zeit?")
    _aufnehmen(speicher, konto, m.as_bytes(), t, gesendet=True)
    t2 = t + timedelta(hours=2)
    u = _aufnehmen(speicher, konto, _text(MIRA, ICH, "Re: Sommerfest 2027", "<antw-k@lorenz-beispiel.example>", t2,
                                          antwort_auf="<frage-k@keller.example>", text="Gern."), t2)
    z = next(x for x in speicher.eingang(jetzt=JETZT.isoformat())["unterhaltungen"] if x["id"] == u)
    assert z["beteiligte"][0]["wert"] != MIRA[1]  # so ging es schief: die erste Beteiligte ist eine Kopie
    assert z["gegenueber"]["wert"] == MIRA[1]


# ---- Im echten Browser: Heute zeigt die Unterhaltung unter „Du wartest“ -------------------------------------------------

from datetime import date  # noqa: E402

from test_oberflaeche import HANDY, dienst, seite  # noqa: E402,F401 – dienst ist eine Fixture


@pytest.fixture
def monat(speicher):
    """Keine Beispieldaten; die Unterhaltung mit der Abwesenheitsnotiz relativ zur echten Uhr (die Fristen laufen mit ihr)."""
    konto = speicher.konto_anlegen({"kanal": "mail", "kurzname": "mail-test", "bezeichnung": "Mail Test"})["id"]
    speicher.eigene_kennung_anlegen({"art": "mail", "wert": ICH[1], "name": ICH[0]})
    jetzt = datetime.now(timezone.utc)
    t = jetzt - timedelta(days=3)
    _aufnehmen(speicher, konto, _text(ICH, MIRA, "Sommerfest 2027", "<frage-b@keller.example>", t, text="Hast du Zeit für das Sommerfest?"),
               t, gesendet=True)
    t2 = t + timedelta(minutes=1)
    _aufnehmen(speicher, konto, _text(MIRA, ICH, "Automatische Antwort: Sommerfest 2027", "<abw-b@lorenz-beispiel.example>", t2,
                                      antwort_auf="<frage-b@keller.example>", kopf=[("Auto-Submitted", "auto-replied")],
                                      text="Ich bin bis zum 4. Januar nicht im Büro."), t2)
    return speicher, {}


async def test_unterhaltung_zaehlt_als_du_wartest(dienst, monat):
    """Die Seite Heute gibt es nicht mehr (#421); die Regel „Du wartest“ gilt im Speicher weiter (Konnektor `heute_lesen`)."""
    speicher, _ = monat
    h = speicher.heute()
    assert h["ich_warte"]["anzahl"] == 1 and h["wartet_auf_mich"]["anzahl"] == 0
    assert "Sommerfest 2027" in h["ich_warte"]["unterhaltungen"][0]["titel"]


async def test_eingang_zeile_zeigt_den_namen_der_antwortenden(dienst, monat):  # #301
    """Ich schreibe Mira mit Anna in Kopie (Anna ist älter bekannt); Mira antwortet. Die Zeile nennt Mira, nicht Anna."""
    from email.message import EmailMessage
    from email.utils import format_datetime
    speicher, _ = monat
    konto = speicher.konten()[0]["id"]
    jetzt = datetime.now(timezone.utc)
    anna = ("Anna Beispiel", "anna@beispiel.example")
    t0 = jetzt - timedelta(days=9)
    _aufnehmen(speicher, konto, _text(anna, ICH, "Vorher", "<v@beispiel.example>", t0), t0)
    t = jetzt - timedelta(days=3)
    m = EmailMessage()
    m["From"], m["To"], m["Cc"] = f"{ICH[0]} <{ICH[1]}>", f"{LENA[0]} <{LENA[1]}>", f"{anna[0]} <{anna[1]}>"
    m["Subject"], m["Message-ID"], m["Date"] = "Gartenfest 2027", "<frage-w@keller.example>", format_datetime(t)
    m.set_content("Hast du Zeit?")
    _aufnehmen(speicher, konto, m.as_bytes(), t, gesendet=True)
    t2 = t + timedelta(hours=2)
    _aufnehmen(speicher, konto, _text(LENA, ICH, "Re: Gartenfest 2027", "<antw-w@lorenz-beispiel.example>", t2,
                                      antwort_auf="<frage-w@keller.example>", text="Gern."), t2)
    async with seite(dienst, "chromium", HANDY, angemeldet=True, pfad="/#/eingang") as s:
        zeile = s.locator("ul.eingang > li", has_text="Gartenfest").first
        await zeile.wait_for()
        assert await zeile.locator("p.kopf b").inner_text() == LENA[0].split()[0]  # #534: geduzt, also Vorname
