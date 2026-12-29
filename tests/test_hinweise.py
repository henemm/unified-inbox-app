"""Hinweis an Claude auf der Seite der Person (Issue #353, Teil 1: Woher und Zusammenfassung). Alle Daten sind erfunden."""
import json

import pytest

from inbox import eingang
from inbox.konnektor import person_lesen
from inbox.regeln import Fehler
from test_eingangslauf import (JETZT, Claude, durchgang, einst, verbrauch, welt_datei, zeit, zugang)  # noqa: F401

TEXT = "Ergänze: Wir kennen uns auch vom Nachbarschaftsfest 2025."


@pytest.fixture
def welt(welt_datei):
    speicher, _, pfad = welt_datei
    # ohne fällige Post: so läuft im Durchgang nur, was der Test braucht
    speicher.db.execute("UPDATE nachrichten SET aufgenommen = ?", (zeit(60 * 24 * 30),))
    p = speicher.personen(fuer_claude=True)[0]["id"]
    n = speicher._kontakt_nachricht(p, True)["nachricht"]
    return speicher, pfad, p, n


def hinweis(speicher, p):
    return speicher.person(p)["hinweis"]


def nur_hinweis(claude):
    return [a for a in claude.aufrufe if '"hinweis"' in a["eingabe"]]


def schreibt(*aufrufe):
    def verhalten(claude, eingabe):
        h = eingabe.get("hinweis")
        if not h:
            return
        for werkzeug, angaben in aufrufe:
            text, fehler = claude.werkzeug(werkzeug, {"person": h["person"], "hinweis": h["nummer"], **angaben})
            assert not fehler, text
    return verhalten


def test_geben_ersetzt_den_offenen_und_zuruecknehmen_loescht_die_zeile(welt):
    speicher, _, p, _ = welt
    assert hinweis(speicher, p) is None
    speicher.hinweis_geben(p, "alt")
    h = speicher.hinweis_geben(p, TEXT)
    assert (h["text"], h["stand"], h["versuche"], h["geaendert"]) == (TEXT, "offen", 0, [])
    assert len(speicher.hinweise_faellig(zeit(0), 10)) == 1
    speicher.hinweis_zuruecknehmen(h["id"])
    assert hinweis(speicher, p) is None and speicher.hinweise_faellig(zeit(0), 10) == []


@pytest.mark.parametrize("text", ["", "   ", "x" * 501, None])
def test_leer_oder_zu_lang_wird_abgelehnt(welt, text):
    speicher, _, p, _ = welt
    with pytest.raises(Fehler):
        speicher.hinweis_geben(p, text)


def test_nur_der_betreiber_und_nur_personen_die_claude_sehen_darf(welt):
    speicher, _, p, _ = welt
    with pytest.raises(Fehler):
        speicher.hinweis_geben(p, TEXT, wer="claude")
    speicher.person_aendern(p, {"nicht_fuer_claude": True})
    with pytest.raises(Fehler):
        speicher.hinweis_geben(p, TEXT)
    assert hinweis(speicher, p) is None


def test_claude_sieht_den_hinweis_nicht_in_der_person(welt):
    speicher, _, p, _ = welt
    speicher.hinweis_geben(p, TEXT)
    assert "hinweis" not in speicher.person(p, fuer_claude=True)


def test_ein_lauf_arbeitet_den_hinweis_in_woher_und_zusammenfassung_ein(einst, welt, zugang):
    speicher, pfad, p, n = welt
    speicher.woher_schreiben(p, "Ihr plant den Büroumzug.", [n])
    h = speicher.hinweis_geben(p, TEXT)
    claude = Claude(pfad, schreibt(("woher_schreiben", {"text": "Ihr kennt euch vom Nachbarschaftsfest 2025.", "belege": []}),
                                   ("zusammenfassung_schreiben", {"text": "Nachbarschaftsfest und Umzug.", "belege": [n]})),
                    schluessel=zugang)
    durchgang(einst, speicher, claude, hoechstens=0)
    (aufruf,) = nur_hinweis(claude)
    a = aufruf["argv"]
    erlaubt = a[a.index("--allowedTools") + 1].split(",")
    assert set(erlaubt) == {"mcp__inbox__" + w for w in eingang.WERKZEUGE_HINWEIS}
    assert json.loads(aufruf["eingabe"]) == {"hinweis": {"nummer": h["id"], "person": p, "text": TEXT}}
    person = speicher.person(p)  # der Lauf schlägt nur vor (#678): nichts gilt, bis der Betreiber übernimmt
    assert person["woher"]["text"] == "Ihr plant den Büroumzug." and not person["zusammenfassungen"]
    assert person["hinweis"]["stand"] == "erledigt" and person["hinweis"]["geaendert"] == []
    assert person["hinweis"]["vorschlag"] == [{"art": "woher", "text": "Ihr kennt euch vom Nachbarschaftsfest 2025."},
                                              {"art": "zusammenfassung", "text": "Nachbarschaftsfest und Umzug."}]
    speicher.hinweis_uebernehmen(h["id"])
    person = speicher.person(p)
    assert person["woher"]["text"] == "Ihr kennt euch vom Nachbarschaftsfest 2025."
    assert [b["id"] for b in person["woher"]["belege"]] == [n]  # die Belege der ersetzten Fassung bleiben
    assert [z["text"] for z in person["zusammenfassungen"]] == ["Nachbarschaftsfest und Umzug."]
    assert person["hinweis"]["entscheidung"] == "uebernommen" and person["hinweis"]["geaendert"] == ["woher", "zusammenfassung"]
    assert verbrauch(einst)[-1]["art"] == "hinweis" and verbrauch(einst)[-1]["ok"]
    durchgang(einst, speicher, claude, hoechstens=0)
    assert len(nur_hinweis(claude)) == 1  # erledigt läuft nicht noch einmal


def test_lauf_ohne_aenderung_heisst_nicht_eingearbeitet(einst, welt, zugang):
    speicher, pfad, p, _ = welt
    speicher.hinweis_geben(p, TEXT)
    durchgang(einst, speicher, Claude(pfad, schluessel=zugang), hoechstens=0)
    assert hinweis(speicher, p)["stand"] == "nicht_eingearbeitet"


def test_gescheiterter_lauf_wird_mit_abstand_wiederholt(einst, welt, zugang):
    speicher, pfad, p, _ = welt
    speicher.hinweis_geben(p, TEXT)
    claude = Claude(pfad, code=1, schluessel=zugang)
    e, _ = durchgang(einst, speicher, claude, hoechstens=0)
    assert e["gescheitert"] == 0  # zählt nicht als Misserfolg der Bewertungen
    assert (hinweis(speicher, p)["stand"], hinweis(speicher, p)["versuche"]) == ("offen", 1)
    durchgang(einst, speicher, claude, hoechstens=0)
    assert len(nur_hinweis(claude)) == 1
    assert speicher.hinweise_faellig((JETZT.replace(year=JETZT.year + 1)).strftime("%Y-%m-%dT%H:%M:%SZ"), 10) != []


def test_eigener_woher_text_bleibt(welt):
    speicher, _, p, n = welt
    speicher.woher_setzen(p, "Mein eigener Text.")
    h = speicher.hinweis_geben(p, TEXT)
    with pytest.raises(Fehler) as f:
        speicher.einordnung_setzen("woher", {"person": p}, "", "neu", [n], hinweis=h["id"])
    assert f.value.code == "schon_da" and speicher.person(p)["woher"]["text"] == "Mein eigener Text."


def test_hinweis_darf_auch_nach_stimmt_nicht_neu_schreiben(welt):
    speicher, _, p, n = welt
    speicher.einordnung_verwerfen(speicher.woher_schreiben(p, "falsch", [n])["id"])
    h = speicher.hinweis_geben(p, TEXT)
    speicher.einordnung_setzen("woher", {"person": p}, "", "richtig", [n], hinweis=h["id"])
    assert speicher.person(p)["woher"]["text"] == "richtig"


def test_ohne_offenen_hinweis_dieser_person_bleibt_der_beleg_pflicht(welt):
    speicher, _, p, n = welt
    andere = speicher.personen(fuer_claude=True)[1]["id"]
    h = speicher.hinweis_geben(andere, TEXT)
    for angaben, code in (({}, "beleg_fehlt"), ({"hinweis": h["id"]}, "eingabe"), ({"hinweis": 999}, "eingabe")):
        with pytest.raises(Fehler) as f:
            speicher.einordnung_setzen("zusammenfassung", {"person": p}, "", "x", [], **angaben)
        assert f.value.code == code
    with pytest.raises(Fehler):  # nur an der Person, nicht an einer Unterhaltung
        speicher.einordnung_setzen("zusammenfassung", {"unterhaltung": 1}, "", "x", [], hinweis=h["id"])


def test_zusammenfuehren_nimmt_den_offenen_hinweis_mit(welt):
    speicher, _, p, _ = welt
    andere = speicher.personen(fuer_claude=True)[1]["id"]
    speicher.hinweis_geben(andere, TEXT)
    speicher.personen_zusammenfuehren(p, andere)
    assert hinweis(speicher, p)["text"] == TEXT and speicher.hinweise_faellig(zeit(0), 10)[0]["person"] == p


def test_trennen_gibt_den_offenen_hinweis_zurueck(welt):
    speicher, _, p, _ = welt
    andere = speicher.personen(fuer_claude=True)[1]["id"]
    speicher.hinweis_geben(andere, TEXT)
    m = speicher.personen_zusammenfuehren(p, andere)["zusammenfuehrung"]
    speicher.zusammenfuehrung_zuruecknehmen(m)
    assert hinweis(speicher, p) is None and hinweis(speicher, andere)["text"] == TEXT


def test_zuruecknehmen_nach_dem_schreiben_laesst_die_kennzeichnung(welt):
    speicher, _, p, _ = welt
    h = speicher.hinweis_geben(p, TEXT)
    speicher.einordnung_setzen("zusammenfassung", {"person": p}, "", "neu", [], hinweis=h["id"])
    assert speicher.hinweis_zuruecknehmen(h["id"]) == {"zurueckgenommen": False}
    assert hinweis(speicher, p)["stand"] == "erledigt"


def test_abgelehnte_aufrufe_werden_wiederholt_und_enden_nach_sechs_versuchen(einst, welt, zugang):
    speicher, pfad, p, _ = welt

    def zu_lang(claude, eingabe):
        if h := eingabe.get("hinweis"):
            claude.werkzeug("zusammenfassung_schreiben", {"person": h["person"], "hinweis": h["nummer"], "text": "x" * 501, "belege": []})

    h = speicher.hinweis_geben(p, TEXT)
    durchgang(einst, speicher, Claude(pfad, zu_lang, schluessel=zugang), hoechstens=0)
    assert (hinweis(speicher, p)["stand"], hinweis(speicher, p)["versuche"]) == ("offen", 1)
    for _ in range(5):
        speicher.hinweis_lauf(h["id"], False, zeit(0), p)
    assert hinweis(speicher, p)["stand"] == "nicht_eingearbeitet"


def test_hinweis_aendert_die_akte_und_die_belege_bleiben(einst, welt, zugang):
    speicher, pfad, p, n = welt
    speicher.akte_schreiben("person", p, "## Wer ist das\nAlt.", [n])
    speicher.hinweis_geben(p, TEXT)
    claude = Claude(pfad, schreibt_akte("## Wer ist das\nNachbarschaftsfest 2025 (von dir)."), schluessel=zugang)
    durchgang(einst, speicher, claude, hoechstens=0)
    assert speicher.person_akte_seite(p)["akte"]["fassung"] == 1  # erst der Vorschlag (#678)
    speicher.hinweis_uebernehmen(hinweis(speicher, p)["id"])
    akte = speicher.person_akte_seite(p)["akte"]
    assert akte["text"].endswith("(von dir).") and akte["fassung"] == 2 and akte["belege"] == [n]
    assert hinweis(speicher, p)["stand"] == "erledigt" and hinweis(speicher, p)["geaendert"] == ["akte"]


def test_neue_akte_braucht_auch_mit_hinweis_eine_nachricht(welt):
    speicher, _, p, n = welt
    h = speicher.hinweis_geben(p, TEXT)
    with pytest.raises(Fehler) as f:
        speicher.akte_schreiben("person", p, "x", [], hinweis=h["id"])
    assert f.value.code == "beleg_fehlt"
    assert speicher.akte_schreiben("person", p, "x", [n], hinweis=h["id"])["fassung"] == 1


def test_hinweis_gilt_nur_fuer_die_akte_dieser_person(welt):
    speicher, _, p, n = welt
    andere = speicher.personen(fuer_claude=True)[1]["id"]
    h = speicher.hinweis_geben(andere, TEXT)
    with pytest.raises(Fehler):
        speicher.akte_schreiben("person", p, "x", [n], hinweis=h["id"])
    v = speicher.vorgang_anlegen("Büroumzug", [n], anlass="Umzug")
    with pytest.raises(Fehler):
        speicher.akte_schreiben("vorgang", v["id"], "x", [n], hinweis=h["id"])


def schreibt_akte(text):
    def verhalten(claude, eingabe):
        if h := eingabe.get("hinweis"):
            antwort, fehler = claude.werkzeug("akte_schreiben", {"art": "person", "gegenstand": h["person"], "text": text,
                                                                 "belege": [], "hinweis": h["nummer"]})
            assert not fehler, antwort
    return verhalten


# ---- Herkunft aus dem Hinweis: eine Stelle, sichtbar als Aussage des Betreibers (#640) ----------------------------------

HERKUNFT = "Ich kenne sie über das Startup Blaukraut, in dem sie mal Mitgründerin war."
WOHER = "Über das Startup Blaukraut, bei dem sie Mitgründerin war."


def test_woher_aus_dem_hinweis_nennt_den_hinweis_als_herkunft(welt):
    speicher, _, p, n = welt
    speicher.woher_schreiben(p, "Ihr plant den Büroumzug.", [n])
    assert speicher.person(p)["woher"]["hinweis_am"] is None  # ohne Hinweis bleibt es eine Aussage von Claude
    h = speicher.hinweis_geben(p, HERKUNFT)
    speicher.einordnung_setzen("woher", {"person": p}, "", WOHER, [n], hinweis=h["id"])
    woher = speicher.person(p)["woher"]
    am = speicher.db.execute("SELECT am FROM person_hinweise WHERE id = ?", (h["id"],)).fetchone()[0]
    assert (woher["text"], woher["hinweis_am"]) == (WOHER, am)
    assert [b["id"] for b in woher["belege"]] == [n]  # sie steuern weiter, was Claude sehen darf
    speicher.woher_setzen(p, "Mein eigener Text.")
    assert speicher.person(p)["woher"]["hinweis_am"] is None


def test_claude_liest_dass_der_woher_text_vom_betreiber_stammt(welt):
    speicher, _, p, _ = welt
    h = speicher.hinweis_geben(p, HERKUNFT)
    speicher.einordnung_setzen("woher", {"person": p}, "", WOHER, [], hinweis=h["id"])
    text, _ = person_lesen(speicher, {"person": p}, "de")
    assert "aus einem Hinweis des Betreibers" in text and WOHER in text


@pytest.mark.parametrize("satz", [
    "Bekannt über das Startup Blaukraut, bei dem sie Mitgründerin war.",
    "Bekannt über das Startup Blaukraut, dessen Mitgründerin sie war (von dir).",
    "- **Herkunft:** Startup Blaukraut, Mitgründerin"])
def test_akte_wiederholt_den_woher_text_nicht(welt, satz):
    speicher, _, p, n = welt
    speicher.akte_schreiben("person", p, "## Stand\nPlant den Büroumzug.", [n])
    h = speicher.hinweis_geben(p, HERKUNFT)
    speicher.einordnung_setzen("woher", {"person": p}, "", WOHER, [], hinweis=h["id"])
    with pytest.raises(Fehler) as f:
        speicher.akte_schreiben("person", p, f"## Stand\n{satz} Plant den Büroumzug.", [], hinweis=h["id"])
    assert f.value.code == "woher_doppelt"
    assert speicher.person_akte_seite(p)["akte"]["fassung"] == 1 and hinweis(speicher, p)["geaendert"] == ["woher"]


def test_akte_darf_anderes_aus_dem_hinweis_aufnehmen(welt):
    speicher, _, p, n = welt
    speicher.akte_schreiben("person", p, "## Stand\nPlant den Büroumzug.", [n])
    h = speicher.hinweis_geben(p, HERKUNFT + " Sie schuldet mir noch die Unterlagen.")
    speicher.einordnung_setzen("woher", {"person": p}, "", WOHER, [], hinweis=h["id"])
    neu = "## Stand\nPlant den Büroumzug.\n## Offen\nUnterlagen aus der Zeit bei Blaukraut fehlen noch (von dir)."
    assert speicher.akte_schreiben("person", p, neu, [], hinweis=h["id"])["fassung"] == 2
    assert hinweis(speicher, p)["geaendert"] == ["woher", "akte"]


def test_auch_in_umgekehrter_reihenfolge_steht_die_aussage_nur_einmal(welt):
    speicher, _, p, n = welt
    h = speicher.hinweis_geben(p, HERKUNFT)
    speicher.akte_schreiben("person", p, "Bekannt über das Startup Blaukraut, bei dem sie Mitgründerin war.", [n], hinweis=h["id"])
    with pytest.raises(Fehler) as f:
        speicher.einordnung_setzen("woher", {"person": p}, "", WOHER, [], hinweis=h["id"])
    assert f.value.code == "woher_doppelt"
    speicher.akte_schreiben("person", p, "Plant den Büroumzug.", [n], hinweis=h["id"])
    speicher.einordnung_setzen("woher", {"person": p}, "", WOHER, [], hinweis=h["id"])
    assert speicher.person(p)["woher"]["text"] == WOHER


def test_ein_lauf_der_doppelt_schreibt_endet_mit_einer_stelle(einst, welt, zugang):
    speicher, pfad, p, n = welt
    speicher.akte_schreiben("person", p, "Plant den Büroumzug.", [n])
    meldungen = []

    def doppelt(claude, eingabe):
        if h := eingabe.get("hinweis"):
            claude.werkzeug("woher_schreiben", {"person": h["person"], "hinweis": h["nummer"], "text": WOHER, "belege": []})
            meldungen.append(claude.werkzeug("akte_schreiben", {"art": "person", "gegenstand": h["person"], "hinweis": h["nummer"], "belege": [],
                                                                "text": "Bekannt über das Startup Blaukraut, bei dem sie Mitgründerin war. Plant den Büroumzug."}))

    speicher.hinweis_geben(p, HERKUNFT)
    durchgang(einst, speicher, Claude(pfad, doppelt, schluessel=zugang), hoechstens=0)
    ((text, fehler),) = meldungen
    assert fehler and "Woher" in text  # sagt Claude, was zu tun ist; der Vorschlag prüft wie das Schreiben (#678)
    assert [v["art"] for v in hinweis(speicher, p)["vorschlag"]] == ["woher"]
    speicher.hinweis_uebernehmen(hinweis(speicher, p)["id"])
    assert speicher.person(p)["woher"]["text"] == WOHER and speicher.person_akte_seite(p)["akte"]["text"] == "Plant den Büroumzug."
    assert (hinweis(speicher, p)["stand"], hinweis(speicher, p)["geaendert"]) == ("erledigt", ["woher"])


def test_auftraege_verlangen_eine_stelle_je_aussage():
    assert "genau an eine Stelle" in eingang.ANWEISUNG_HINWEIS and "oder in mehrere davon" not in eingang.ANWEISUNG_HINWEIS
    for auftrag in (eingang.ANWEISUNG, eingang.ANWEISUNG_PFLEGE, eingang.ANWEISUNG_HINWEIS):
        assert "Woher der Betreiber die Person kennt, steht nie in der Akte" in auftrag


def test_uebernehmen_nach_nicht_fuer_claude_wird_abgelehnt_mit_eigenem_grund_und_verwerfen_geht(welt):
    """#702: Der Vorschlag stand schon da, dann kam „Nicht für Claude“: Übernehmen bleibt verboten, aber mit eigener Meldung, nicht „unbekannt“."""
    speicher, _, p, _ = welt
    h = speicher.hinweis_geben(p, TEXT)["id"]
    speicher.hinweis_vorschlagen(h, "woher", p, "Vom Nachbarschaftsfest 2025.", [])
    speicher.hinweis_antworten(h, "Ich schlage vor, das ins Woher zu schreiben.")
    speicher.hinweis_lauf(h, True, "2027-01-10T10:00:00Z")
    vorher = speicher.person(p)["woher"]
    speicher.person_aendern(p, {"nicht_fuer_claude": True})
    with pytest.raises(Fehler) as e:
        speicher.hinweis_uebernehmen(h)
    assert e.value.code == "hinweis_nicht_fuer_claude"
    assert speicher.person(p)["woher"] == vorher
    speicher.hinweis_verwerfen(h)
    assert speicher.person(p)["hinweis"]["entscheidung"] == "verworfen"
