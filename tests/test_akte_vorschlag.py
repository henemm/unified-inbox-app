"""Akte: „Ändern“, „Stimmt nicht“, frühere Fassungen und der Vorschlag von Claude (Issue #336, Teil von #296, Epic #287).
Claude überschreibt die Fassung des Betreibers nie; Ergänzungen liegen als Vorschlag daneben. Alle Daten sind erfunden."""
import pytest

from inbox.regeln import Fehler
from test_wissen_akten import _person
from test_wissen_extrakte import _sichtbar


def _drei(speicher):
    n, p = _sichtbar(speicher), _person(speicher)
    for i in range(3):
        speicher.akte_schreiben("person", p, f"Fassung von Claude {i + 1}.", [n[i]])
    return n, p


def test_aendern_ist_neue_fassung_des_betreibers_mit_den_belegen(monat):
    speicher, _ = monat
    n, p = _drei(speicher)
    a = speicher.akte_aendern("person", p, "Meine Fassung. Duzt mich.")
    assert (a["fassung"], a["wer"], a["text"], a["belege"]) == (4, "ich", "Meine Fassung. Duzt mich.", [n[2]])
    assert [(f["fassung"], f["wer"]) for f in a["fassungen"]] == [(3, "claude"), (2, "claude"), (1, "claude")]
    for falsch in ("", "  ", None, "x" * 7000):
        with pytest.raises(Fehler):
            speicher.akte_aendern("person", p, falsch)
    with pytest.raises(Fehler) as f:
        speicher.akte_aendern("person", 99999, "Text")
    assert f.value.code == "unbekannt"


def test_claude_ueberschreibt_die_fassung_des_betreibers_nie(monat):
    speicher, _ = monat
    n, p = _drei(speicher)
    speicher.akte_aendern("person", p, "Meine Fassung.\nDuzt mich.")
    a = speicher.akte_schreiben("person", p, "Meine Fassung.\nDuzt mich.\nAngebot ist da.", [n[3]])
    assert a["vorschlag"] == "vorgelegt" and a["fassung"] == 4 and speicher.akte("person", p)["text"] == "Meine Fassung.\nDuzt mich."  # geltend bleibt seine
    seite = speicher.person_akte_seite(p)["akte"]
    assert seite["wer"] == "ich" and seite["fassung"] == 4
    assert seite["vorschlag"]["zusatz"] == "Angebot ist da." and seite["vorschlag"]["belege"] == [n[3]]
    assert {v["nachricht"] for v in seite["beleg_verweise"]} == {n[2], n[3]}
    # ein neuer Vorschlag ersetzt den offenen
    speicher.akte_schreiben("person", p, "Meine Fassung.\nDuzt mich.\nTermin steht.", [n[3]])
    assert speicher.person_akte_seite(p)["akte"]["vorschlag"]["zusatz"] == "Termin steht."
    assert speicher.db.execute("SELECT COUNT(*) FROM akte_vorschlaege WHERE stand = 'offen'").fetchone()[0] == 1


def test_uebernehmen_macht_fassung_des_betreibers_mit_beiden_belegen(monat):
    speicher, _ = monat
    n, p = _drei(speicher)
    speicher.akte_aendern("person", p, "Meine Fassung.")
    speicher.akte_schreiben("person", p, "Meine Fassung.\nAngebot ist da.", [n[3]])
    v = speicher.person_akte_seite(p)["akte"]["vorschlag"]["id"]
    a = speicher.vorschlag_uebernehmen(v)
    assert (a["fassung"], a["wer"], a["text"], a["belege"]) == (5, "ich", "Meine Fassung.\nAngebot ist da.", sorted([n[2], n[3]]))
    assert speicher.person_akte_seite(p)["akte"]["vorschlag"] is None
    with pytest.raises(Fehler):
        speicher.vorschlag_uebernehmen(v)  # nur einmal


def test_verwerfen_laesst_die_fassung_und_derselbe_text_kommt_nicht_wieder(monat):
    speicher, _ = monat
    n, p = _drei(speicher)
    speicher.akte_aendern("person", p, "Meine Fassung.")
    text = "Meine Fassung.\nAngebot ist da."
    speicher.akte_schreiben("person", p, text, [n[3]])
    speicher.vorschlag_verwerfen(speicher.person_akte_seite(p)["akte"]["vorschlag"]["id"])
    seite = speicher.person_akte_seite(p)["akte"]
    assert seite["fassung"] == 4 and seite["text"] == "Meine Fassung." and seite["vorschlag"] is None
    assert speicher.akte_schreiben("person", p, text, [n[3]])["vorschlag"] == "abgelehnt"
    assert speicher.person_akte_seite(p)["akte"]["vorschlag"] is None
    assert speicher.akte_schreiben("person", p, "Meine Fassung.", [n[0]])["vorschlag"] == "abgelehnt"  # gleich der Fassung des Betreibers
    assert speicher.akte_schreiben("person", p, text + "\nNeu.", [n[3]])["vorschlag"] == "vorgelegt"  # anderer Text, neuer Vorschlag
    with pytest.raises(Fehler):
        speicher.vorschlag_verwerfen(999)


def test_aendern_laesst_den_offenen_vorschlag_entfallen(monat):
    speicher, _ = monat
    n, p = _drei(speicher)
    speicher.akte_aendern("person", p, "Meine Fassung.")
    speicher.akte_schreiben("person", p, "Meine Fassung.\nMehr.", [n[3]])
    speicher.akte_aendern("person", p, "Meine neue Fassung.")
    assert speicher.person_akte_seite(p)["akte"]["vorschlag"] is None


def test_stimmt_nicht_geht_auf_die_vorige_fassung_zurueck(monat):
    speicher, _ = monat
    n, p = _drei(speicher)
    a = speicher.akte_zurueck("person", p)
    assert (a["fassung"], a["wer"], a["text"], a["belege"]) == (4, "claude", "Fassung von Claude 2.", [n[1]])
    assert [f["fassung"] for f in a["fassungen"]] == [3, 2, 1]  # lückenlos, die abgelehnte bleibt lesbar
    # derselbe Text kommt nicht noch einmal, ein neuer schon
    assert speicher.akte_schreiben("person", p, "Fassung von Claude 3.", [n[2]])["vorschlag"] == "abgelehnt"
    assert speicher.akte_schreiben("person", p, "Etwas Neues.", [n[3]])["fassung"] == 5


def test_stimmt_nicht_nur_bei_claudes_akte_mit_voriger_fassung(monat):
    speicher, _ = monat
    n, p = _sichtbar(speicher), _person(speicher)
    speicher.akte_schreiben("person", p, "Erste.", [n[0]])
    with pytest.raises(Fehler):
        speicher.akte_zurueck("person", p)  # keine vorige Fassung
    speicher.akte_aendern("person", p, "Meine.")
    with pytest.raises(Fehler):
        speicher.akte_zurueck("person", p)  # seine Fassung
    with pytest.raises(Fehler) as f:
        speicher.akte_zurueck("person", 99999)
    assert f.value.code == "unbekannt"


# ---- Befunde der unabhängigen Prüfung ---------------------------------------------------------------------------------

def test_uebernehmen_haengt_nur_den_gezeigten_zusatz_an(monat):
    speicher, _ = monat
    n, p = _drei(speicher)
    speicher.akte_aendern("person", p, "A\nB")
    assert speicher.akte_schreiben("person", p, "A", [n[3]])["vorschlag"] == "abgelehnt"  # nichts Neues, nichts vorzuschlagen
    speicher.akte_schreiben("person", p, "A\nNeu", [n[3]])
    v = speicher.person_akte_seite(p)["akte"]["vorschlag"]
    assert v["zusatz"] == "Neu"
    assert speicher.vorschlag_uebernehmen(v["id"])["text"] == "A\nB\nNeu"  # Zeile B bleibt


def test_vorschlagsnummer_wird_nie_wiederverwendet(monat):
    speicher, _ = monat
    n, p = _drei(speicher)
    speicher.akte_aendern("person", p, "A")
    speicher.akte_schreiben("person", p, "A\nErster.", [n[3]])
    erste = speicher.person_akte_seite(p)["akte"]["vorschlag"]["id"]
    speicher.akte_schreiben("person", p, "A\nZweiter.", [n[3]])
    assert speicher.person_akte_seite(p)["akte"]["vorschlag"]["id"] != erste
    with pytest.raises(Fehler):
        speicher.vorschlag_uebernehmen(erste)  # den hat der Betreiber nie gesehen


def test_zweites_stimmt_nicht_holt_den_abgelehnten_text_nicht_zurueck(monat):
    speicher, _ = monat
    n, p = _drei(speicher)
    assert speicher.person_akte_seite(p)["akte"]["zurueck_moeglich"] is True
    speicher.akte_zurueck("person", p)
    assert speicher.person_akte_seite(p)["akte"]["zurueck_moeglich"] is False
    with pytest.raises(Fehler):
        speicher.akte_zurueck("person", p)


def test_abgelehnter_text_bleibt_abgelehnt_auch_nach_neuer_fassung(monat):
    speicher, _ = monat
    n, p = _drei(speicher)
    speicher.akte_zurueck("person", p)  # lehnt „Fassung von Claude 3.“ ab
    speicher.akte_schreiben("person", p, "Etwas Neues.", [n[3]])
    assert speicher.akte_schreiben("person", p, "Fassung von Claude 3.", [n[2]])["vorschlag"] == "abgelehnt"


def test_veraltete_seite_aendert_nichts(monat):
    speicher, _ = monat
    n, p = _drei(speicher)
    gesehen = speicher.person_akte_seite(p)["akte"]["fassung"]
    speicher.akte_schreiben("person", p, "Inzwischen neu.", [n[3]])
    for aufruf in (lambda: speicher.akte_aendern("person", p, "Mein Text", gesehen), lambda: speicher.akte_zurueck("person", p, gesehen)):
        with pytest.raises(Fehler) as f:
            aufruf()
        assert f.value.code == "konflikt"
    assert speicher.akte("person", p)["text"] == "Inzwischen neu."


def test_fassung_des_betreibers_wird_nie_neu_geschrieben_oder_geleert(monat):
    speicher, _ = monat
    n, p = _drei(speicher)
    speicher.akte_aendern("person", p, "Meine Fassung.")
    assert speicher.akten_neu_zu_schreiben(True) == []
    with pytest.raises(Fehler):
        speicher.akte_leeren("person", p)
    assert speicher.akte("person", p)["text"] == "Meine Fassung."
