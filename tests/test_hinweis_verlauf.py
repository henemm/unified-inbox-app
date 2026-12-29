"""Claude-Verlauf an der Person (Issue #678, Teil 1 von #673): Claude antwortet kurz auf einen Hinweis, kann zurückfragen, der Betreiber
antwortet im selben Verlauf, und der Lauf startet sofort nach der Eingabe. Alle Daten sind erfunden."""
import json

import pytest

from inbox import eingang
from inbox.regeln import Fehler
from test_eingangslauf import (JETZT, SCHLUESSEL, Claude, durchgang, einst, welt_datei, zeit, zugang)  # noqa: F401
from test_hinweise import nur_hinweis, welt  # noqa: F401

FRAGE = "Ergänze, dass wir zusammen im Chor singen."
RUECKFRAGE = "In welchem Chor seid ihr? Dann trage ich es ins Woher ein."
ANTWORT = "Im Kammerchor Musterstadt."


def antwortet(*schritte):
    """Je Lauf ein Schritt: Liste von (werkzeug, angaben); `hinweis` und `person` setzt die Attrappe selbst ein."""
    schritte = list(schritte)

    def verhalten(claude, eingabe):
        h = eingabe.get("hinweis")
        if not h or not schritte:
            return
        for werkzeug, angaben in schritte.pop(0):
            extra = {"hinweis": h["nummer"], **({"person": h["person"]} if werkzeug != "hinweis_antworten" else {})}
            text, fehler = claude.werkzeug(werkzeug, {**extra, **angaben})
            assert not fehler, text
    return verhalten


def test_antwort_mit_rueckfrage_und_folgeantwort_im_selben_verlauf(einst, welt, zugang):
    speicher, pfad, p, _ = welt
    claude = Claude(pfad, antwortet([("hinweis_antworten", {"text": RUECKFRAGE, "rueckfrage": True})],
                                    [("woher_schreiben", {"text": "Ihr singt zusammen im Kammerchor Musterstadt.", "belege": []}),
                                     ("hinweis_antworten", {"text": "Im Woher eingetragen."})]), schluessel=zugang)
    erster = speicher.hinweis_geben(p, FRAGE)
    durchgang(einst, speicher, claude, hoechstens=0)
    (v,) = speicher.person(p)["claude_verlauf"]
    assert (v["id"], v["text"], v["antwort"], v["rueckfrage"], v["stand"]) == (erster["id"], FRAGE, RUECKFRAGE, True, "erledigt")
    assert v["antwort_am"] and v["geaendert"] == []

    zweiter = speicher.hinweis_geben(p, ANTWORT)
    durchgang(einst, speicher, claude, hoechstens=0)
    eingabe = json.loads(nur_hinweis(claude)[-1]["eingabe"])
    assert eingabe["vorher"] == [{"text": FRAGE, "antwort": RUECKFRAGE, "rueckfrage": True}]  # Claude versteht die Antwort
    neu, alt = speicher.person(p)["claude_verlauf"]  # neueste zuerst, die Rückfrage bleibt stehen
    assert (neu["id"], neu["antwort"], neu["rueckfrage"], neu["geaendert"]) == (zweiter["id"], "Im Woher eingetragen.", False, ["woher"])
    assert alt["id"] == erster["id"]
    assert speicher.person(p)["woher"]["text"] == "Ihr singt zusammen im Kammerchor Musterstadt."


def test_antwort_ohne_aenderung_ist_erledigt_nicht_nicht_eingearbeitet(einst, welt, zugang):
    speicher, pfad, p, _ = welt
    speicher.hinweis_geben(p, "Ordne sie der Firma Beispiel GmbH zu.")
    claude = Claude(pfad, antwortet([("hinweis_antworten", {"text": "Firmen zuordnen kann ich noch nicht."})]), schluessel=zugang)
    durchgang(einst, speicher, claude, hoechstens=0)
    (v,) = speicher.person(p)["claude_verlauf"]
    assert (v["stand"], v["antwort"], v["rueckfrage"]) == ("erledigt", "Firmen zuordnen kann ich noch nicht.", False)
    assert speicher.person(p, fuer_claude=True).get("claude_verlauf") is None  # Claude sieht den Verlauf nur über den Lauf


def test_ohne_antwort_bleibt_es_bei_nicht_eingearbeitet(einst, welt, zugang):
    speicher, pfad, p, _ = welt
    speicher.hinweis_geben(p, FRAGE)
    durchgang(einst, speicher, Claude(pfad, schluessel=zugang), hoechstens=0)
    assert speicher.person(p)["claude_verlauf"][0]["stand"] == "nicht_eingearbeitet"


def test_antwort_nur_einmal_nur_auf_offene_und_nur_mit_text(welt):
    speicher, _, p, _ = welt
    h = speicher.hinweis_geben(p, FRAGE)["id"]
    for text, rueckfrage in (("", False), ("x" * 501, False), ("Gut.", "ja")):
        with pytest.raises(Fehler):
            speicher.hinweis_antworten(h, text, rueckfrage)
    speicher.hinweis_antworten(h, "Gut.")
    with pytest.raises(Fehler, match="antwort_schon"):
        speicher.hinweis_antworten(h, "Noch einmal.")
    andere = speicher.hinweis_geben(p, "neu")["id"]
    speicher.hinweis_lauf(andere, True, zeit(0))  # lief durch, ohne zu antworten: nicht mehr offen
    with pytest.raises(Fehler, match="eingabe"):
        speicher.hinweis_antworten(andere, "Zu spät.")


def test_beantworteter_hinweis_faellt_bei_neuer_eingabe_nicht_weg(welt):
    speicher, _, p, _ = welt
    h = speicher.hinweis_geben(p, FRAGE)["id"]
    speicher.hinweis_antworten(h, RUECKFRAGE, True)  # mitten im Lauf: noch offen, aber schon beantwortet
    speicher.hinweis_geben(p, ANTWORT)
    assert [v["text"] for v in speicher.person(p)["claude_verlauf"]] == [ANTWORT, FRAGE]
    assert speicher.hinweis_zuruecknehmen(h) == {"zurueckgenommen": False}


def test_ein_hinweis_laeuft_nur_einmal_auch_bei_zwei_laeufen(welt):
    speicher, _, p, _ = welt
    h = speicher.hinweis_geben(p, FRAGE)["id"]
    assert speicher.hinweis_vormerken(h, zeit(0)) is True
    assert speicher.hinweis_vormerken(h, zeit(0)) is False  # der andere Lauf hat ihn schon


def test_eingabe_ueber_die_seite_stoesst_den_lauf_sofort_an(einst, welt, zugang):
    speicher, pfad, p, _ = welt
    marke = eingang.anstossdatei(einst)
    assert not marke.exists()
    eingang.anstossen(einst)
    assert marke.exists()
    speicher.hinweis_geben(p, FRAGE)
    claude = Claude(pfad, antwortet([("hinweis_antworten", {"text": "Im Woher fehlt der Chor noch, ich frage nach."})]), schluessel=zugang)
    eingang.hinweise_sofort(einst, SCHLUESSEL, speicher, ausfuehren=claude, jetzt=JETZT)
    assert not marke.exists() and len(nur_hinweis(claude)) == 1
    assert speicher.person(p)["claude_verlauf"][0]["stand"] == "erledigt"
    eingang.hinweise_sofort(einst, SCHLUESSEL, speicher, ausfuehren=claude, jetzt=JETZT)  # nichts mehr offen: kein Lauf
    assert len(nur_hinweis(claude)) == 1


def test_anstossen_nur_mit_datenbankdatei(tmp_path):
    from inbox.einstellungen import Einstellungen
    einst_ = Einstellungen(daten=str(tmp_path / "inbox.sqlite"))
    eingang.anstossen(einst_)
    assert (tmp_path / "hinweis.anstoss").exists()
    eingang.anstossen(Einstellungen(daten=":memory:"))  # ohne Datei: nichts


def test_auftrag_verlangt_eine_antwort_und_sagt_was_noch_nicht_geht():
    assert "hinweis_antworten" in eingang.WERKZEUGE_HINWEIS
    assert "hinweis_antworten" in eingang.ANWEISUNG_HINWEIS and "noch nicht kannst" in eingang.ANWEISUNG_HINWEIS
    assert "rueckfrage" in eingang.ANWEISUNG_HINWEIS and "„vorher“" in eingang.ANWEISUNG_HINWEIS


def test_frueheres_geht_nicht_an_claude_wenn_die_person_nicht_fuer_claude_ist(welt):
    speicher, _, p, _ = welt
    h = speicher.hinweis_geben(p, FRAGE)["id"]
    speicher.hinweis_antworten(h, RUECKFRAGE, True)
    zweiter = speicher.hinweis_geben(p, ANTWORT)["id"]
    assert speicher.hinweis_vorher(zweiter) != []
    speicher.person_aendern(p, {"nicht_fuer_claude": True})
    assert speicher.hinweis_vorher(zweiter) == []
