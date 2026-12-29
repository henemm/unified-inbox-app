"""„Rückgängig“ nach „Stimmt nicht“ (#638): ein verworfener Eintrag von Claude und eine zurückgenommene Akte gelten wieder. Erfundene Daten."""
from datetime import date, timedelta

import pytest

import beispiel
from inbox.speicher import Fehler
from test_konnektor import _sichtbar


@pytest.fixture
def welt(speicher):
    tag = date.today() - timedelta(days=27)
    nummern = beispiel.anlegen(speicher, (tag - timedelta(days=tag.weekday())).isoformat())
    ida = nummern["personen"]["Ida Sommer"]
    _, n = _sichtbar(speicher)
    return speicher, ida, n[:1], n[1:2]


def test_verworfener_eintrag_gilt_wieder_und_taucht_mit_belegen_auf(welt):
    speicher, ida, n, *_ = welt
    nr = speicher.einordnung_setzen("zusammenfassung", {"person": ida}, "", "Plant das Hoffest mit.", n)["id"]
    speicher.einordnung_verwerfen(nr)
    assert not speicher.person(ida)["zusammenfassungen"]
    speicher.einordnung_wiederherstellen(nr)
    z = speicher.person(ida)["zusammenfassungen"]
    assert [x["id"] for x in z] == [nr] and z[0]["beleg_verweise"][0]["nachricht"] == n[0]


def test_wiederherstellen_nur_verworfene_und_nicht_neben_einem_neuen_text(welt):
    speicher, ida, n, andere = welt
    nr = speicher.einordnung_setzen("zusammenfassung", {"person": ida}, "", "Plant das Hoffest mit.", n)["id"]
    with pytest.raises(Fehler):  # gilt noch: nichts wiederherzustellen
        speicher.einordnung_wiederherstellen(nr)
    speicher.einordnung_verwerfen(nr)
    neu = speicher.einordnung_setzen("zusammenfassung", {"person": ida}, "", "Ganz anderer Text.", andere)["id"]
    with pytest.raises(Fehler) as f:  # sonst gälten zwei Zusammenfassungen
        speicher.einordnung_wiederherstellen(nr)
    assert f.value.code == "konflikt"
    assert [x["id"] for x in speicher.person(ida)["zusammenfassungen"]] == [neu]


def test_akte_zurueck_aufheben_stellt_den_abgelehnten_text_wieder_her(welt):
    speicher, ida, n, *_ = welt
    speicher.akte_schreiben("person", ida, "## Wer\nNachbarin.", n)
    speicher.akte_schreiben("person", ida, "## Wer\nNachbarin und Imkerin.", n)
    speicher.akte_zurueck("person", ida)
    assert speicher.akte("person", ida)["text"].endswith("Nachbarin.")
    a = speicher.akte_zurueck_aufheben("person", ida)
    assert a["text"].endswith("Imkerin.") and a["fassung"] == 4 and a["wer"] == "claude" and a["belege"] == n
    with pytest.raises(Fehler):  # die Rücknahme ist weg; ein zweites Mal gibt es nichts aufzuheben
        speicher.akte_zurueck_aufheben("person", ida)


def test_akte_zurueck_aufheben_nicht_nach_neuer_fassung(welt):
    speicher, ida, n, *_ = welt
    speicher.akte_schreiben("person", ida, "## Wer\nNachbarin.", n)
    speicher.akte_schreiben("person", ida, "## Wer\nNachbarin und Imkerin.", n)
    speicher.akte_zurueck("person", ida)
    speicher.akte_aendern("person", ida, "Eigener Text.")
    with pytest.raises(Fehler):
        speicher.akte_zurueck_aufheben("person", ida)
