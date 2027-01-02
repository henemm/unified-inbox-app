"""Hinweis an Terminen mit Abwesenden (#330): `abwesend_bis` in der Bewertung und die Zuordnung zum Teilnehmer. Nur erfundene Daten."""
from datetime import date, timedelta

import pytest

import beispiel
from inbox.regeln import Fehler

GUT = {"kurzfassung": "Automatische Antwort: abwesend.", "einschaetzung": "meldung", "wichtig": False, "grund": "Abwesenheitsnotiz"}
BRANDT = "brandt@umzug.example"
HEUTE = date.today()


def tag(n):
    return (HEUTE + timedelta(days=n)).isoformat()


def mail(nr, von=BRANDT, automatisch=True, tage=0):
    return {"kennung": f"<a{nr}@umzug.example>", "unterhaltung": {"kennung": f"a{nr}", "titel": "Re: Angebot", "art": "direkt"},
            "zeit": f"{tag(tage)}T08:03:00+00:00", "von": {"art": "mail", "wert": von, "name": "Herr Brandt"},
            "an": [{"art": "mail", "wert": beispiel.ICH_ARBEIT}], "betreff": "Automatische Antwort: Angebot",
            "text": "Ich bin nicht im Haus.", "automatisch": automatisch}


@pytest.fixture
def welt(speicher):
    nummern = beispiel.anlegen(speicher)
    post, kalender = nummern["konten"]["mail-arbeit"], nummern["konten"]["kalender-arbeit"]

    def termin(tage, wer=BRANDT, nr=1):
        return speicher.termin_aufnehmen(kalender, {"kennung": f"b{nr}-{tage}@kalender.example", "titel": "Begehung",
            "beginn": f"{tag(tage)}T15:00:00+00:00", "ende": f"{tag(tage)}T16:00:00+00:00",
            "teilnehmer": [{"art": "mail", "wert": wer, "name": "Herr Brandt"}]})["termin"]

    def bewerten(bis, **angaben):
        n = speicher.rohnachricht_aufnehmen(post, mail(**({"nr": 1} | angaben)))
        speicher.bewertung_setzen(n["unterhaltung"], {**GUT, "abwesend_bis": bis}, [n["nachricht"]])
        return n

    return speicher, post, termin, bewerten


def abwesend(speicher, termin):
    return speicher.termin(termin)["abwesend"]


def test_termin_bis_zum_letzten_abwesenheitstag_traegt_den_hinweis_mit_beleg(welt):
    speicher, _, termin, bewerten = welt
    davor, letzter, danach = termin(2), termin(5), termin(6)
    n = bewerten(tag(5))
    [h] = abwesend(speicher, davor)
    assert (h["bis"], h["vom"], h["unterhaltung"], h["nachricht"]) == (tag(5), tag(0), n["unterhaltung"], n["nachricht"])
    assert h["wer"]["wert"] == BRANDT
    assert abwesend(speicher, letzter) and not abwesend(speicher, danach)
    assert [x["abwesend"] != [] for x in speicher.termine(tag(0), tag(10))].count(True) == 2


def test_ohne_datum_oder_mit_anderer_person_kein_hinweis(welt):
    speicher, _, termin, bewerten = welt
    fremd, eigener = termin(2, "anders@umzug.example", 2), termin(2)
    bewerten(None)
    assert abwesend(speicher, eigener) == []
    bewerten(tag(5), nr=2)
    assert abwesend(speicher, fremd) == [] and abwesend(speicher, eigener)


def test_ohne_automatische_antwort_oder_bei_sammeladresse_kein_hinweis(welt):
    speicher, _, termin, bewerten = welt
    persoenlich, team = termin(2), termin(2, "info@umzug.example", 2)
    bewerten(tag(5), automatisch=False)
    bewerten(tag(5), nr=2, von="info@umzug.example")
    assert abwesend(speicher, persoenlich) == [] and abwesend(speicher, team) == []


def test_persoenliche_nachricht_danach_oder_stimmt_nicht_nimmt_den_hinweis_weg(welt):
    speicher, post, termin, bewerten = welt
    eigener = termin(2)
    n = bewerten(tag(5), tage=-1)
    assert abwesend(speicher, eigener)
    speicher.bewertung_verwerfen(speicher.bewertung(n["unterhaltung"])["id"])
    assert abwesend(speicher, eigener) == []
    bewerten(tag(5), nr=2, tage=-1)
    speicher.rohnachricht_aufnehmen(post, mail(3, automatisch=False))
    assert abwesend(speicher, eigener) == []


def test_abgelaufene_abwesenheit_wird_angenommen_aber_nicht_gezeigt(welt):
    speicher, _, termin, bewerten = welt
    eigener = termin(2)
    bewerten(tag(-1), tage=-3)
    assert abwesend(speicher, eigener) == []


@pytest.mark.parametrize("falsch", ["bald", "2027-13-01", tag(500), 5])
def test_ungueltiges_datum_wird_abgelehnt(welt, falsch):
    with pytest.raises(Fehler):
        welt[3](falsch)


def test_claude_bekommt_den_hinweis_am_termin_nicht(welt):
    speicher, _, termin, bewerten = welt
    eigener = termin(2)
    bewerten(tag(5))
    assert speicher.termin(eigener, fuer_claude=True)["abwesend"] == []


# ---- Seiten „Meets“ und „Termin“ im Browser -------------------------------------------------------------------------

from test_oberflaeche import BROWSER, HANDY, RECHNER, axe_modul, dienst, seite, t  # noqa: E402,F401 – dienst ist eine Fixture


@pytest.fixture
def monat(welt):
    speicher, _, termin, bewerten = welt
    eigener = termin(2)
    n = bewerten(tag(5))
    return speicher, {"termin": eigener, **n}


def satz(speicher, termin):
    [h] = speicher.termin(termin)["abwesend"]
    return t("web.termin.abwesend").split("{name}")[0], h


@pytest.mark.parametrize("browser", BROWSER)
async def test_hinweis_in_der_liste_und_am_termin_mit_beleg(dienst, monat, browser):
    speicher, x = monat
    anfang, _ = satz(speicher, x["termin"])
    for pfad in ("/#/termine", f"/#/termine/{x['termin']}"):
        for groesse in (HANDY, RECHNER):
            async with seite(dienst, browser, angemeldet=True, pfad=pfad, groesse=groesse) as s:
                feld = s.locator(".abwesend-hinweis")
                await feld.wait_for()
                text = await feld.inner_text()
                assert text.startswith(anfang) and "Herr Brandt" in text and "abwesend, laut automatischer Antwort vom" in text
                assert await s.locator("a a").count() == 0  # der Beleg steckt nicht in der Karte, die selbst ein Link ist
                assert await s.evaluate("document.documentElement.scrollWidth <= innerWidth")
                assert [(v["id"], v["help"]) for v in (await axe_modul.Axe().run(s)).response["violations"]] == []
                await feld.get_by_role("link", name=t("web.termin.abwesend_beleg")).click()
                await s.wait_for_url(f"**/#/unterhaltung/{x['unterhaltung']}/nachricht/{x['nachricht']}")


@pytest.mark.parametrize("browser", BROWSER)
async def test_ohne_abwesenheit_kein_feld(dienst, monat, browser):
    speicher, x = monat  # `dienst` hängt an `monat`: die Bewertung zurücknehmen statt keine anlegen
    speicher.bewertung_verwerfen(speicher.bewertung(x["unterhaltung"])["id"])
    async with seite(dienst, browser, angemeldet=True, pfad="/#/termine") as s:
        await s.wait_for_selector("a.terminkarte")
        assert await s.locator(".abwesend-hinweis").count() == 0
