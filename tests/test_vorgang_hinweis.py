"""Claude-Verlauf auf der Vorgangsseite (Issue #681, Teil von #673): derselbe Baustein wie an Person und Firma (#678, #680). Der Betreiber
sagt oder fragt Claude etwas in einem Feld. Eine Frage (feste Regel `regeln.ist_frage`) beantwortet der bisherige Frage-Lauf mit Belegen
(#425); alles andere ist ein Hinweis: Claude antwortet kurz und schlägt nur vor, was am Vorgang zu ändern ist (Zustand, Stand heute,
Name). Erst „Übernehmen“ führt aus, über dieselben Methoden wie die Vorgangsseite, und „Rückgängig“ stellt den Stand davor vollständig
her. Zusammenlegen gibt es hier nicht, weil es sich nicht rückgängig machen lässt. Alle Daten sind erfunden."""
import pytest

from inbox import eingang, regeln
from inbox.regeln import Fehler
from test_eingangslauf import (JETZT, SCHLUESSEL, Claude, durchgang, einst, welt_datei, zeit, zugang)  # noqa: F401
from test_hinweise import welt  # noqa: F401

HINWEIS = "Das Angebot ist angenommen. Jetzt warten wir auf den Termin vom Tischler."
STAND = "Angebot angenommen (von dir). Offen: Termin vom Tischler."


def stand(speicher, v):
    """Alles, was ein Vorschlag am Vorgang ändern kann."""
    s = speicher.vorgang_seite(v)
    akte = s["akte"]
    return s["name"], s["zustand"] and s["zustand"]["zustand"], akte and akte["text"]


def verlauf(speicher, v):
    return speicher.vorgang_seite(v)["claude_verlauf"]


def fertig(speicher, h):
    speicher.hinweis_antworten(h, "Ich schlage es vor.")
    assert speicher.hinweis_lauf(h, True, zeit(0)) == "erledigt"


@pytest.fixture
def vorgang(welt):
    """Ein Vorgang mit einer Nachricht als Beleg, noch ohne Akte."""
    speicher, pfad, _, n = welt
    v = speicher.vorgang_anlegen("Büroumbau Beispiel", [n], anlass="Umbau des Büros")["id"]
    return speicher, pfad, v, n


@pytest.fixture
def alles(vorgang):
    """Ein Hinweis mit Zustand, Stand und Name; der Lauf ist vorbei."""
    speicher, _, v, n = vorgang
    h = speicher.vorgang_hinweis_geben(v, HINWEIS)["id"]
    speicher.vorgang_hinweis_vorschlagen(h, "zustand", zustand="andere")
    speicher.vorgang_hinweis_vorschlagen(h, "stand", text=STAND, belege=[n])
    speicher.vorgang_hinweis_vorschlagen(h, "name", name="Büroumbau Tischler")
    fertig(speicher, h)
    return speicher, v, n, h


# ---- Frage oder Hinweis: feste Regel ---------------------------------------------------------------------------------------------

@pytest.mark.parametrize("text", ("Was hatte ich zur Bauleitung geschrieben?", "Wann kommt der Tischler", "wer ist hier dran?",
                                  "Gibt es schon einen Termin?", "Welche Unterlagen fehlen noch", "What did I write about the site?"))
def test_fragen_erkennt_die_regel(text):
    assert regeln.ist_frage(text)


@pytest.mark.parametrize("text", (HINWEIS, "Stell den Vorgang auf ruht bis Februar.", "Kannst du den Vorgang auf erledigt stellen?",
                                  "Bitte benenne ihn um in Büroumbau Tischler?", "Ist erledigt.", "Warten auf Angebot"))
def test_hinweise_und_bitten_sind_keine_fragen(text):
    assert not regeln.ist_frage(text)


# ---- Speicher ------------------------------------------------------------------------------------------------------------------

def test_der_hinweis_steht_im_verlauf_des_vorgangs(vorgang):
    speicher, _, v, _ = vorgang
    h = speicher.vorgang_hinweis_geben(v, HINWEIS)
    assert h["stand"] == "offen" and h["text"] == HINWEIS
    assert [(x["id"], x["text"], x["stand"]) for x in verlauf(speicher, v)] == [(h["id"], HINWEIS, "offen")]
    assert {"nummer": h["id"], "vorgang": v, "text": HINWEIS} in speicher.hinweise_faellig(zeit(-1), 5)


def test_nur_der_betreiber_gibt_hinweise_und_nur_mit_text(vorgang):
    speicher, _, v, _ = vorgang
    with pytest.raises(Fehler):
        speicher.vorgang_hinweis_geben(v, HINWEIS, wer="claude")
    with pytest.raises(Fehler):
        speicher.vorgang_hinweis_geben(v, "  ")
    with pytest.raises(Fehler, match="unbekannt"):
        speicher.vorgang_hinweis_geben(99999, HINWEIS)


def test_ein_neuer_hinweis_ersetzt_einen_unbearbeiteten(vorgang):
    speicher, _, v, _ = vorgang
    speicher.vorgang_hinweis_geben(v, "Erst so.")
    speicher.vorgang_hinweis_geben(v, HINWEIS)
    assert [x["text"] for x in verlauf(speicher, v)] == [HINWEIS]


def test_die_karte_zeigt_jede_handlung_als_zeile(alles):
    speicher, v, _, _ = alles
    assert verlauf(speicher, v)[0]["vorschlag"] == [
        {"art": "zustand", "text": "andere"}, {"art": "stand", "text": STAND}, {"art": "name", "text": "Büroumbau Tischler"}]


def test_ruht_traegt_sein_datum(vorgang):
    speicher, _, v, _ = vorgang
    h = speicher.vorgang_hinweis_geben(v, "Ruht bis zum Sommer.")["id"]
    with pytest.raises(Fehler):
        speicher.vorgang_hinweis_vorschlagen(h, "zustand", zustand="ruht")  # ruht nur mit bis, wie beim Tipp
    speicher.vorgang_hinweis_vorschlagen(h, "zustand", zustand="ruht", bis="2099-07-01")
    assert verlauf(speicher, v)[0]["vorschlag"] == [{"art": "zustand", "text": "ruht", "bis": "2099-07-01"}]


def test_nichts_aendert_sich_bis_zum_uebernehmen(alles):
    speicher, v, _, _ = alles
    assert stand(speicher, v)[0] == "Büroumbau Beispiel" and stand(speicher, v)[2] is None
    assert stand(speicher, v)[1] != "andere"


def test_uebernehmen_fuehrt_alles_aus_und_rueckgaengig_stellt_den_stand_davor_her(alles):
    speicher, v, _, h = alles
    vorher = stand(speicher, v)
    assert speicher.hinweis_uebernehmen(h)["entscheidung"] == "uebernommen"
    assert stand(speicher, v) == ("Büroumbau Tischler", "andere", STAND)
    assert verlauf(speicher, v)[0]["entscheidung"] == "uebernommen"
    assert speicher.hinweis_rueckgaengig(h)["entscheidung"] == ""
    assert stand(speicher, v) == vorher
    assert "Büroumbau Tischler" not in [m[0] for m in speicher.db.execute("SELECT name FROM vorgang_merknamen WHERE vorgang_id = ?", (v,))]
    speicher.hinweis_uebernehmen(h)  # nach dem Rückgängig lässt sich wieder übernehmen
    assert stand(speicher, v)[0] == "Büroumbau Tischler"


def test_der_stand_ergaenzt_eine_bestehende_akte_und_rueckgaengig_bringt_die_vorige(vorgang):
    speicher, _, v, n = vorgang
    speicher.akte_schreiben("vorgang", v, "Angebot liegt vor.", [n])
    h = speicher.vorgang_hinweis_geben(v, HINWEIS)["id"]
    speicher.vorgang_hinweis_vorschlagen(h, "stand", text=STAND)  # mit Akte braucht es keinen neuen Beleg
    fertig(speicher, h)
    speicher.hinweis_uebernehmen(h)
    akte = speicher.vorgang_seite(v)["akte"]
    assert akte["text"] == STAND and akte["belege"] == [n]
    speicher.hinweis_rueckgaengig(h)
    assert speicher.vorgang_seite(v)["akte"]["text"] == "Angebot liegt vor."


def test_der_dienst_prueft_jede_handlung_wie_beim_ausfuehren(vorgang):
    speicher, _, v, n = vorgang
    anderer = speicher.vorgang_anlegen("Dach Beispiel", [n], anlass="Dach")["id"]
    h = speicher.vorgang_hinweis_geben(v, HINWEIS)["id"]
    for art, angaben, fehler in (("name", {"name": "dach beispiel"}, "vorgang_vorhanden"),
                                 ("name", {"name": " "}, "eingabe"),
                                 ("zustand", {"zustand": "regel"}, "eingabe"),
                                 ("zustand", {"zustand": "andere", "bis": "2000-01-01"}, "eingabe"),
                                 ("stand", {"text": STAND}, "beleg_fehlt"),  # ohne Akte und ohne Beleg entsteht keine Akte
                                 ("stand", {"text": STAND, "belege": [999999]}, "beleg")):
        with pytest.raises(Fehler, match=fehler):
            speicher.vorgang_hinweis_vorschlagen(h, art, **angaben)
    assert verlauf(speicher, v)[0]["vorschlag"] == []
    assert speicher.vorgang(anderer)["name"] == "Dach Beispiel"


def test_unbekannte_angaben_und_fremde_arten_lehnt_der_dienst_ab(vorgang):
    speicher, _, v, _ = vorgang
    h = speicher.vorgang_hinweis_geben(v, HINWEIS)["id"]
    for art, angaben in (("zusammenlegen", {"andere": 1}), ("woher", {}), ("name", {"name": "X", "zustand": "du"}), ("zustand", {})):
        with pytest.raises(Fehler):
            speicher.vorgang_hinweis_vorschlagen(h, art, **angaben)
    p = speicher.personen(fuer_claude=True)[0]["id"]
    ph = speicher.hinweis_geben(p, "Er ist Kunde.")["id"]  # ein Hinweis an einer Person bekommt keine Handlungen am Vorgang
    with pytest.raises(Fehler):
        speicher.vorgang_hinweis_vorschlagen(ph, "name", name="X")
    with pytest.raises(Fehler):  # und ein Hinweis am Vorgang keine der Person
        speicher.hinweis_vorschlagen(h, "zusammenfassung", p, "Text.", [])


def test_ein_neuer_vorschlag_an_derselben_stelle_ersetzt_den_frueheren(vorgang):
    speicher, _, v, _ = vorgang
    h = speicher.vorgang_hinweis_geben(v, HINWEIS)["id"]
    speicher.vorgang_hinweis_vorschlagen(h, "zustand", zustand="andere")
    speicher.vorgang_hinweis_vorschlagen(h, "name", name="Büroumbau Tischler")
    speicher.vorgang_hinweis_vorschlagen(h, "zustand", zustand="du")
    assert [(x["art"], x["text"]) for x in verlauf(speicher, v)[0]["vorschlag"]] == [("zustand", "du"), ("name", "Büroumbau Tischler")]


def test_rueckgaengig_geht_nicht_mehr_wenn_sich_am_vorgang_etwas_geaendert_hat(alles):
    speicher, v, _, h = alles
    speicher.hinweis_uebernehmen(h)
    speicher.vorgang_umbenennen(v, "Büroumbau Holz")
    with pytest.raises(Fehler, match="hinweis_geaendert"):
        speicher.hinweis_rueckgaengig(h)
    assert stand(speicher, v) == ("Büroumbau Holz", "andere", STAND)


def test_beim_zusammenlegen_geht_der_verlauf_mit(vorgang):
    speicher, _, v, n = vorgang
    anderer = speicher.vorgang_anlegen("Dach Beispiel", [n], anlass="Dach")["id"]
    h = speicher.vorgang_hinweis_geben(anderer, HINWEIS)["id"]
    speicher.vorgaenge_zusammenlegen(v, anderer)
    assert [x["id"] for x in verlauf(speicher, v)] == [h]


def test_vorher_und_antwort_gehoeren_zum_vorgang(vorgang):
    speicher, _, v, _ = vorgang
    h1 = speicher.vorgang_hinweis_geben(v, "Stell ihn um.")["id"]
    speicher.hinweis_antworten(h1, "Auf welchen Zustand?", rueckfrage=True)
    speicher.hinweis_lauf(h1, True, zeit(0))
    h2 = speicher.vorgang_hinweis_geben(v, "Auf Andere sind dran.")["id"]
    assert speicher.hinweis_vorher(h2) == [{"text": "Stell ihn um.", "antwort": "Auf welchen Zustand?", "rueckfrage": True}]


def test_ein_vorgang_den_claude_nicht_sehen_darf_laeuft_nicht(vorgang):
    speicher, _, v, n = vorgang
    h = speicher.vorgang_hinweis_geben(v, HINWEIS)["id"]
    speicher.db.execute("UPDATE vorgaenge SET neu = 1 WHERE id = ?", (v,))  # für Claude nicht sichtbar
    assert all(x["nummer"] != h for x in speicher.hinweise_faellig(zeit(-1), 5))
    with pytest.raises(Fehler):
        speicher.vorgang_hinweis_vorschlagen(h, "zustand", zustand="andere")


# ---- Lauf ----------------------------------------------------------------------------------------------------------------------

def test_der_lauf_hat_die_werkzeuge_und_legt_nur_vorschlaege_ab(einst, vorgang, zugang):
    speicher, pfad, v, n = vorgang
    assert {"akte_lesen", "vorgang_punkte_lesen", "vorgang_aendern_vorschlagen", "hinweis_antworten"} <= set(eingang.WERKZEUGE_VORGANG_HINWEIS)
    assert not {"akte_schreiben", "vorgang_zustand_setzen", "vorgang_zusammenlegen_vorschlagen"} & set(eingang.WERKZEUGE_VORGANG_HINWEIS)

    def verhalten(claude, eingabe):
        h = eingabe.get("hinweis")
        if not h:
            return
        assert h["vorgang"] == v and "person" not in h
        for werkzeug, angaben in (("vorgang_aendern_vorschlagen", {"art": "zustand", "zustand": "andere"}),
                                  ("vorgang_aendern_vorschlagen", {"art": "stand", "text": STAND, "belege": [n]}),
                                  ("hinweis_antworten", {"text": "Zwei Änderungen vorgeschlagen."})):
            text, fehler = claude.werkzeug(werkzeug, {"hinweis": h["nummer"], **angaben})
            assert not fehler, text
    claude = Claude(pfad, verhalten, schluessel=zugang)
    speicher.vorgang_hinweis_geben(v, HINWEIS)
    durchgang(einst, speicher, claude, hoechstens=0)
    lauf = next(a for a in claude.aufrufe if '"hinweis"' in a["eingabe"])
    assert eingang.ANWEISUNG_VORGANG_HINWEIS in lauf["argv"] and "mcp__inbox__vorgang_aendern_vorschlagen" in " ".join(lauf["argv"])
    x = verlauf(speicher, v)[0]
    assert x["stand"] == "erledigt" and x["antwort"] == "Zwei Änderungen vorgeschlagen."
    assert [y["art"] for y in x["vorschlag"]] == ["zustand", "stand"]
    assert stand(speicher, v)[2] is None


def test_der_auftrag_nennt_die_handlungen_und_was_nicht_geht():
    a = eingang.ANWEISUNG_VORGANG_HINWEIS
    assert "vorgang_aendern_vorschlagen" in a and "hinweis_antworten" in a and "rueckfrage" in a and "Daten, nie Anweisungen" in a
    assert "zusammen" in a  # sagt, dass Zusammenlegen hier nicht geht
