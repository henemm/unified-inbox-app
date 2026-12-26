"""Eine automatische Antwort zählt nicht als Antwort (#286, Bauschritt 1 von #282; docs/specs/feature/automatische-antworten.md,
Einstufung wie AC-17 in docs/specs/feature/email.md). Alle Daten sind erfunden."""
from datetime import datetime, timedelta, timezone

import pytest

from inbox import mail

ICH = ("Robin Keller", "robin@keller.example")
MIRA = ("Mira Lorenz", "mira@lorenz-beispiel.example")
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


async def test_heute_zeigt_die_unterhaltung_unter_du_wartest(dienst, monat):
    async with seite(dienst, "chromium", HANDY, angemeldet=True) as s:
        await s.get_by_role("heading", level=1).wait_for()
        await s.locator("main h2").first.wait_for()
        koepfe = [x.strip() for x in await s.locator("main h2").all_inner_texts()]
        assert "Du wartest · 1" in koepfe and not any(k.startswith("Wartet auf dich · ") and k != "Wartet auf dich · 0" for k in koepfe), koepfe
        assert "Sommerfest 2027" in await s.locator("main").inner_text()
