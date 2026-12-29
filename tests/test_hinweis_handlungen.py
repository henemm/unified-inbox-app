"""Weitere Handlungen in Claudes Vorschlag zu einem Hinweis (Issue #679, Teil 2 von #673): Merkmal setzen, der Firma zuordnen, mit einer
anderen Person zusammenführen. Claude ändert nichts; erst „Übernehmen“ führt aus, über dieselben Methoden wie die Web-App, und
„Rückgängig“ stellt den Stand davor vollständig her. Alle Daten sind erfunden."""
import json

import pytest

from inbox import eingang
from inbox.regeln import Fehler
from test_eingangslauf import (JETZT, SCHLUESSEL, Claude, durchgang, einst, welt_datei, zeit, zugang)  # noqa: F401
from test_hinweise import welt  # noqa: F401
from test_hinweis_verlauf import antwortet

FRAGE = "Sie ist Kundin, arbeitet im Einkauf der Beispiel GmbH und ist dieselbe wie die zweite Adresse."


def fertig(speicher, h, p):
    """Der Lauf ist vorbei: Claude hat geantwortet, der Vorschlag wartet auf den Betreiber."""
    speicher.hinweis_antworten(h, "Ich schlage es vor.")
    assert speicher.hinweis_lauf(h, True, zeit(0), p) == "erledigt"


def merkmale(speicher, p):
    return [e["wert"] for e in speicher.person(p)["eintraege"] if e["art"] == "merkmal"]


def firma_von(speicher, f):
    return [(x["id"], x["rolle"]) for x in speicher.firma(f)["personen"]]


def andere(speicher, p):
    return next(x["id"] for x in speicher.personen(fuer_claude=True) if x["id"] != p)


def aufgegangen_in(speicher, q):
    return speicher.db.execute("SELECT aufgegangen_in FROM personen WHERE id = ?", (q,)).fetchone()[0]


def stand(speicher, p, q, f):
    """Was eine Handlung ändern kann: Merkmale, Firma, ob die andere Person noch für sich steht, und ihre Kennungen."""
    return (merkmale(speicher, p), firma_von(speicher, f), aufgegangen_in(speicher, q) is None,
            sorted(k["wert"] for k in speicher.person(p)["kennungen"]))


@pytest.fixture
def drei(welt):
    """Ein Hinweis mit allen drei neuen Handlungen; der Lauf ist vorbei."""
    speicher, _, p, n = welt
    q = andere(speicher, p)
    f = speicher.firma_anlegen({"name": "Beispiel GmbH"})["firma"]["id"]
    h = speicher.hinweis_geben(p, FRAGE)["id"]
    speicher.hinweis_vorschlagen(h, "merkmal", p, "", [], merkmal="Kunde")
    speicher.hinweis_vorschlagen(h, "firma", p, "", [], firma=f, rolle="Einkauf")
    speicher.hinweis_vorschlagen(h, "zusammenfuehren", p, "", [], andere=q)
    fertig(speicher, h, p)
    return speicher, p, q, f, h


def test_die_karte_zeigt_jede_handlung_als_zeile(drei):
    speicher, p, q, _, _ = drei
    name = speicher.person(q)["name"]
    assert speicher.person(p)["hinweis"]["vorschlag"] == [
        {"art": "merkmal", "text": "Kunde"}, {"art": "firma", "text": "Beispiel GmbH · Einkauf"}, {"art": "zusammenfuehren", "text": name}]


def test_nichts_aendert_sich_bis_zum_uebernehmen(drei):
    speicher, p, q, f, _ = drei
    assert stand(speicher, p, q, f)[:3] == ([], [], True)


def test_uebernehmen_fuehrt_alles_aus_und_rueckgaengig_stellt_den_stand_davor_her(drei):
    speicher, p, q, f, h = drei
    vorher = stand(speicher, p, q, f)
    kennungen_q = sorted(k["wert"] for k in speicher.person(q)["kennungen"])
    speicher.hinweis_uebernehmen(h)
    assert merkmale(speicher, p) == ["Kunde"]
    assert firma_von(speicher, f) == [(p, "Einkauf")]
    assert aufgegangen_in(speicher, q) == p  # aufgegangen in der Person des Hinweises
    assert set(kennungen_q) <= {k["wert"] for k in speicher.person(p)["kennungen"]}
    speicher.hinweis_rueckgaengig(h)
    assert stand(speicher, p, q, f) == vorher
    assert sorted(k["wert"] for k in speicher.person(q)["kennungen"]) == kennungen_q
    assert speicher.person(p)["hinweis"]["entscheidung"] == ""
    speicher.hinweis_uebernehmen(h)  # der Vorschlag wartet wieder
    assert merkmale(speicher, p) == ["Kunde"] and firma_von(speicher, f) == [(p, "Einkauf")]


def test_merkmal_allein_und_ein_frueheres_gleiches_kommt_zurueck(welt):
    speicher, _, p, n = welt
    speicher.einordnung_setzen("merkmal", {"person": p}, "Kunde", "", [n])
    alt = [e["id"] for e in speicher.person(p)["eintraege"] if e["art"] == "merkmal"]
    h = speicher.hinweis_geben(p, "Sie ist Kundin.")["id"]
    speicher.hinweis_vorschlagen(h, "merkmal", p, "", [], merkmal="kunde")
    fertig(speicher, h, p)
    speicher.hinweis_uebernehmen(h)
    assert len(merkmale(speicher, p)) == 1 and [e["id"] for e in speicher.person(p)["eintraege"] if e["art"] == "merkmal"] != alt
    speicher.hinweis_rueckgaengig(h)
    assert [e["id"] for e in speicher.person(p)["eintraege"] if e["art"] == "merkmal"] == alt


def test_zwei_merkmale_stehen_nebeneinander_ein_gleiches_ersetzt(welt):
    speicher, _, p, _ = welt
    h = speicher.hinweis_geben(p, "Kundin und Lieferantin.")["id"]
    for m in ("Kunde", "Lieferant", "kunde"):
        speicher.hinweis_vorschlagen(h, "merkmal", p, "", [], merkmal=m)
    assert [v["text"] for v in speicher.person(p)["hinweis"]["vorschlag"]] == ["Lieferant", "kunde"]


def test_firma_grenzen(welt):
    speicher, _, p, _ = welt
    f = speicher.firma_anlegen({"name": "Beispiel GmbH", "personen": [{"person": p, "rolle": "Einkauf"}]})["firma"]["id"]
    h = speicher.hinweis_geben(p, FRAGE)["id"]
    with pytest.raises(Fehler, match="firma_person_schon"):
        speicher.hinweis_vorschlagen(h, "firma", p, "", [], firma=f)  # der Dienst prüft wie beim Ausführen
    with pytest.raises(Fehler, match="unbekannt"):
        speicher.hinweis_vorschlagen(h, "firma", p, "", [], firma=99999)  # Firmen legt Claude nicht an
    with pytest.raises(Fehler):
        speicher.hinweis_vorschlagen(h, "firma", p, "", [], firma=f, rolle="x" * 121)
    assert speicher.person(p)["hinweis"]["vorschlag"] == []


def test_zusammenfuehren_nie_mit_einer_person_nicht_fuer_claude_und_nie_mit_sich_selbst(welt):
    speicher, _, p, _ = welt
    q = andere(speicher, p)
    h = speicher.hinweis_geben(p, FRAGE)["id"]
    with pytest.raises(Fehler):
        speicher.hinweis_vorschlagen(h, "zusammenfuehren", p, "", [], andere=p)
    speicher.person_aendern(q, {"nicht_fuer_claude": True})
    with pytest.raises(Fehler, match="unbekannt"):
        speicher.hinweis_vorschlagen(h, "zusammenfuehren", p, "", [], andere=q)
    assert speicher.person(p)["hinweis"]["vorschlag"] == []


def test_wird_die_andere_person_nachher_nicht_fuer_claude_lehnt_uebernehmen_ab(drei):
    speicher, p, q, f, h = drei
    speicher.person_aendern(q, {"nicht_fuer_claude": True})
    with pytest.raises(Fehler, match="unbekannt"):
        speicher.hinweis_uebernehmen(h)
    assert stand(speicher, p, q, f)[:3] == ([], [], True)  # alles oder nichts


def test_rueckgaengig_geht_nicht_mehr_wenn_sich_an_der_firma_etwas_geaendert_hat(drei):
    speicher, p, q, f, h = drei
    speicher.hinweis_uebernehmen(h)
    speicher.firma_rolle_setzen(f, p, "Leitung")
    with pytest.raises(Fehler, match="hinweis_geaendert"):
        speicher.hinweis_rueckgaengig(h)
    assert merkmale(speicher, p) == ["Kunde"] and aufgegangen_in(speicher, q) == p  # nichts halb zurückgenommen
    assert speicher.person(p)["hinweis"]["entscheidung"] == "uebernommen"


def test_unbekannte_angaben_lehnt_der_dienst_ab(welt):
    speicher, _, p, _ = welt
    h = speicher.hinweis_geben(p, FRAGE)["id"]
    for art, mehr in (("merkmal", {}), ("merkmal", {"firma": 1}), ("woher", {"merkmal": "Kunde"}), ("loeschen", {}), ("notiz", {})):
        with pytest.raises(Fehler):
            speicher.hinweis_vorschlagen(h, art, p, "Text.", [], **mehr)


def test_der_lauf_hat_die_werkzeuge_und_legt_nur_vorschlaege_ab(einst, welt, zugang):
    speicher, pfad, p, _ = welt
    q = andere(speicher, p)
    f = speicher.firma_anlegen({"name": "Beispiel GmbH"})["firma"]["id"]
    assert {"merkmal_setzen", "firma_lesen", "firma_zuordnen_vorschlagen", "zusammenfuehren_vorschlagen", "personen_suchen"} <= set(
        eingang.WERKZEUGE_HINWEIS)
    claude = Claude(pfad, antwortet([("merkmal_setzen", {"merkmal": "Kunde", "belege": []}),
                                     ("firma_zuordnen_vorschlagen", {"firma": f, "rolle": "Einkauf"}),
                                     ("zusammenfuehren_vorschlagen", {"person_a": p, "person_b": q, "text": "Laut dir dieselbe.", "belege": []}),
                                     ("hinweis_antworten", {"text": "Drei Änderungen vorgeschlagen."})]), schluessel=zugang)
    speicher.hinweis_geben(p, FRAGE)
    durchgang(einst, speicher, claude, hoechstens=0)
    assert [v["art"] for v in speicher.person(p)["hinweis"]["vorschlag"]] == ["merkmal", "firma", "zusammenfuehren"]
    assert merkmale(speicher, p) == [] and firma_von(speicher, f) == [] and aufgegangen_in(speicher, q) is None
    a, b = sorted((p, q))  # mit Hinweis kein Paar „Dieselbe Person?“, sondern eine Zeile in der Karte
    assert not speicher.db.execute("SELECT 1 FROM vorschlaege WHERE person_a = ? AND person_b = ? AND wer = 'claude'", (a, b)).fetchone()


def test_wird_die_person_des_hinweises_waehrend_des_laufs_gesperrt_schlaegt_claude_nichts_vor(welt):
    speicher, _, p, _ = welt
    q = andere(speicher, p)
    f = speicher.firma_anlegen({"name": "Beispiel GmbH"})["firma"]["id"]
    h = speicher.hinweis_geben(p, FRAGE)["id"]
    speicher.person_aendern(p, {"nicht_fuer_claude": True})
    for art, mehr in (("merkmal", {"merkmal": "Kunde"}), ("firma", {"firma": f}), ("zusammenfuehren", {"andere": q})):
        with pytest.raises(Fehler, match="unbekannt"):
            speicher.hinweis_vorschlagen(h, art, p, "", [], **mehr)
    assert json.loads(speicher.db.execute("SELECT vorschlag FROM person_hinweise WHERE id = ?", (h,)).fetchone()[0]) == []


def test_rueckgaengig_stellt_eine_offene_frage_dieselbe_person_wieder_her(drei):
    speicher, p, q, f, h = drei
    a, b = sorted((p, q))
    speicher._vorschlag(a, b, "gleicher_name")
    vorher = [tuple(z) for z in speicher.db.execute("SELECT id, grund, stand, urteil FROM vorschlaege WHERE person_a = ? AND person_b = ?", (a, b))]
    assert [z[2] for z in vorher] == ["offen"]
    speicher.hinweis_uebernehmen(h)
    speicher.hinweis_rueckgaengig(h)
    assert [tuple(z) for z in speicher.db.execute("SELECT id, grund, stand, urteil FROM vorschlaege WHERE person_a = ? AND person_b = ?", (a, b))] == vorher
