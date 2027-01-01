"""Reste aus #336 (Issue #397): Ein übernommener Hinweis, dessen Text der Betreiber mit „Stimmt nicht“ (oder „Verwerfen“) ablehnt, gilt
als nicht umgesetzt; beim Zusammenführen zweier Personen bleibt eine Fassung des Betreibers die geltende oder lesbar, und „Trennen“ stellt
den vorigen Stand vollständig her. Alle Daten sind erfunden."""
import pytest

from test_wissen_akten import _person, _zwei
from test_wissen_extrakte import _sichtbar

JETZT = "2027-01-10T10:00:00Z"


def _uebernommen(speicher, p, art, text, belege):
    """Hinweis geben, Claude schlägt vor, der Betreiber übernimmt."""
    h = speicher.hinweis_geben(p, "Bitte ergänzen.")["id"]
    speicher.hinweis_vorschlagen(h, art, p, text, belege)
    speicher.hinweis_antworten(h, "Vorschlag liegt da.")
    speicher.hinweis_lauf(h, True, JETZT)
    speicher.hinweis_uebernehmen(h)
    return h


def _stand(speicher, p):
    """(Stand der Karte, Stand im Verlauf) des jüngsten Hinweises."""
    person = speicher.person(p)
    return person["hinweis"]["entscheidung"], person["claude_verlauf"][0]["entscheidung"]


@pytest.mark.parametrize("art", ("woher", "zusammenfassung"))
def test_stimmt_nicht_am_text_aus_dem_hinweis_heisst_nicht_umgesetzt(monat, art):
    speicher, _ = monat
    n, p = _sichtbar(speicher), _person(speicher)
    _uebernommen(speicher, p, art, "Vom Nachbarschaftsfest.", n[:1])
    assert _stand(speicher, p) == ("uebernommen", "uebernommen")
    nummer = speicher.db.execute("SELECT id FROM einordnungen WHERE art = ? AND person_id = ? AND stand = 'gilt'", (art, p)).fetchone()[0]
    speicher.einordnung_verwerfen(nummer)
    assert _stand(speicher, p) == ("nicht_umgesetzt", "nicht_umgesetzt")
    speicher.einordnung_wiederherstellen(nummer)  # „Rückgängig“ nach „Stimmt nicht“: alles wie vorher
    assert _stand(speicher, p) == ("uebernommen", "uebernommen")


def test_stimmt_nicht_an_der_akte_aus_dem_hinweis_heisst_nicht_umgesetzt(monat):
    speicher, _ = monat
    n, p = _sichtbar(speicher), _person(speicher)
    speicher.akte_schreiben("person", p, "Vorher.", n[:1])
    _uebernommen(speicher, p, "akte", "Vorher.\nKennt uns vom Fest.", n[:1])
    a = speicher.akte("person", p)
    speicher.akte_zurueck("person", p, a["fassung"])
    assert _stand(speicher, p) == ("nicht_umgesetzt", "nicht_umgesetzt")
    speicher.akte_zurueck_aufheben("person", p, a["fassung"] + 1)
    assert _stand(speicher, p) == ("uebernommen", "uebernommen")


def test_verworfener_vorschlag_zur_eigenen_akte_heisst_nicht_umgesetzt(monat):
    speicher, _ = monat
    n, p = _sichtbar(speicher), _person(speicher)
    speicher.akte_schreiben("person", p, "Von Claude.", n[:1])
    speicher.akte_aendern("person", p, "Meine Fassung.")
    _uebernommen(speicher, p, "akte", "Meine Fassung.\nKennt uns vom Fest.", n[:1])
    assert _stand(speicher, p)[0] == "uebernommen"
    speicher.vorschlag_verwerfen(speicher.person_akte_seite(p)["akte"]["vorschlag"]["id"])
    assert _stand(speicher, p) == ("nicht_umgesetzt", "nicht_umgesetzt")


def test_fassung_des_betreibers_der_aufgehenden_bleibt_die_geltende(monat):
    speicher, _ = monat
    n = _sichtbar(speicher)
    a, b = _zwei(speicher)
    speicher.akte_schreiben("person", a, "Aufgehende von Claude.", n[:1])
    speicher.akte_aendern("person", a, "Meine Fassung zur Aufgehenden.")
    speicher.akte_schreiben("person", b, "Bleibende von Claude.", n[2:3])
    vorher = speicher.akte("person", a), speicher.akte("person", b)
    nummer = speicher.personen_zusammenfuehren(b, a)["zusammenfuehrung"]
    gilt = speicher.akte("person", b)
    assert (gilt["text"], gilt["wer"]) == ("Meine Fassung zur Aufgehenden.", "ich")
    assert "Bleibende von Claude." in [f["text"] for f in gilt["fassungen"]]  # auch Claudes Akte bleibt lesbar
    assert speicher.akten_neuschreiben() == []  # die Fassung des Betreibers schreibt Claude nie neu
    speicher.zusammenfuehrung_zuruecknehmen(nummer)
    assert (speicher.akte("person", a), speicher.akte("person", b)) == vorher


def test_trennen_behaelt_die_nachtraegliche_aenderung_bei_der_bleibenden(monat):
    speicher, _ = monat
    n = _sichtbar(speicher)
    a, b = _zwei(speicher)
    speicher.akte_schreiben("person", a, "Aufgehende von Claude.", n[:1])
    speicher.akte_aendern("person", a, "Meine Fassung zur Aufgehenden.")
    speicher.akte_schreiben("person", b, "Bleibende von Claude.", n[2:3])
    vorher_a = speicher.akte("person", a)
    nummer = speicher.personen_zusammenfuehren(b, a)["zusammenfuehrung"]
    speicher.akte_aendern("person", b, "Nach dem Zusammenführen geschrieben.")
    speicher.zusammenfuehrung_zuruecknehmen(nummer)
    assert speicher.akte("person", a) == vorher_a
    assert speicher.akte("person", b)["text"] == "Nach dem Zusammenführen geschrieben."


def test_zwei_fassungen_des_betreibers_bleiben_beide_lesbar(monat):
    speicher, _ = monat
    n = _sichtbar(speicher)
    a, b = _zwei(speicher)
    for person, text in ((a, "Aufgehende"), (b, "Bleibende")):
        speicher.akte_schreiben("person", person, f"{text} von Claude.", n[:1])
        speicher.akte_aendern("person", person, f"Meine Fassung: {text}.")
    vorher = speicher.akte("person", a), speicher.akte("person", b)
    nummer = speicher.personen_zusammenfuehren(b, a)["zusammenfuehrung"]
    gilt = speicher.akte("person", b)
    assert gilt["text"] == "Meine Fassung: Bleibende."
    assert "Meine Fassung: Aufgehende." in [f["text"] for f in speicher.person_akte_seite(b)["akte"]["fassungen"]]
    speicher.zusammenfuehrung_zuruecknehmen(nummer)
    assert (speicher.akte("person", a), speicher.akte("person", b)) == vorher


def test_trennen_nimmt_keinen_vorschlag_von_nach_dem_zusammenfuehren_mit(monat):
    """Was Claude an die gemeinsame Person vorschlägt, kann aus Nachrichten der bleibenden stammen: Es wandert nicht zur getrennten."""
    speicher, _ = monat
    n = _sichtbar(speicher)
    a, b = _zwei(speicher)
    speicher.akte_schreiben("person", a, "Aufgehende von Claude.", n[:1])
    speicher.akte_aendern("person", a, "Meine Fassung zur Aufgehenden.")
    speicher.akte_schreiben("person", b, "Bleibende von Claude.", n[2:3])
    nummer = speicher.personen_zusammenfuehren(b, a)["zusammenfuehrung"]
    speicher.akte_schreiben("person", b, "Meine Fassung zur Aufgehenden.\nNur über die Bleibende.", n[2:3])
    assert speicher.person_akte_seite(b)["akte"]["vorschlag"]
    speicher.zusammenfuehrung_zuruecknehmen(nummer)
    assert speicher.person_akte_seite(a)["akte"]["vorschlag"] is None


def test_trennen_behaelt_den_vorschlag_von_vor_dem_zusammenfuehren(monat):
    speicher, _ = monat
    n = _sichtbar(speicher)
    a, b = _zwei(speicher)
    speicher.akte_schreiben("person", a, "Von Claude.", n[:1])
    speicher.akte_aendern("person", a, "Meine Fassung.")
    speicher.akte_schreiben("person", a, "Meine Fassung.\nVorschlag von vorher.", n[:1])
    vorher = speicher.person_akte_seite(a)["akte"]["vorschlag"]
    nummer = speicher.personen_zusammenfuehren(b, a)["zusammenfuehrung"]
    speicher.zusammenfuehrung_zuruecknehmen(nummer)
    assert speicher.person_akte_seite(a)["akte"]["vorschlag"] == vorher


def test_derselbe_text_noch_in_kraft_heisst_nicht_abgelehnt(monat):
    speicher, _ = monat
    n, p = _sichtbar(speicher), _person(speicher)
    speicher.akte_schreiben("person", p, "Vorher.", n[:1])
    _uebernommen(speicher, p, "akte", "Vorher.\nNeu.", n[:1])
    speicher.akte_schreiben("person", p, "Vorher.\nNeu.", n[:1])
    speicher.akte_zurueck("person", p, speicher.akte("person", p)["fassung"])
    assert speicher.akte("person", p)["text"] == "Vorher.\nNeu."
    assert _stand(speicher, p)[0] == "uebernommen"
