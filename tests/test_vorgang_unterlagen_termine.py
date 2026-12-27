"""Vorgang, Schritt 8 (Issue #424, Epic #426): „Unterlagen“ (Anhänge der Nachrichten des Vorgangs, mit Absender) und „Termine“
(Termine, deren Herkunft auf eine Nachricht des Vorgangs zeigt). Nur lesend aus Vorhandenem. Alle Daten sind erfunden."""
import pytest

from test_vorgaenge_web import JETZT


def _mit_anhang(speicher):
    """Nachrichten mit Anhang (Nummer, Unterhaltung, Namen), älteste zuerst."""
    zeilen = speicher.db.execute(
        "SELECT n.id, n.unterhaltung_id, n.zeit FROM nachrichten n WHERE EXISTS (SELECT 1 FROM anhaenge a WHERE a.nachricht_id = n.id) ORDER BY n.zeit, n.id").fetchall()
    assert len(zeilen) >= 3
    return zeilen


def _namen(speicher, nachricht):
    return sorted(a[0] for a in speicher.db.execute("SELECT name FROM anhaenge WHERE nachricht_id = ?", (nachricht,)))


def test_unterlagen_sind_die_anhaenge_der_nachrichten_des_vorgangs_mit_absender(monat):
    speicher, _ = monat
    a, b, fremd = _mit_anhang(speicher)[:3]
    v = speicher.vorgang_anlegen("Baustelle", [a["id"], b["id"]])["id"]
    u = speicher.vorgang_seite(v, jetzt=JETZT)["unterlagen"]
    erwartet = _namen(speicher, a["id"]) + _namen(speicher, b["id"])
    assert sorted(x["name"] for x in u) == sorted(erwartet)
    assert fremd["id"] not in {x["nachricht"] for x in u} or fremd["id"] in (a["id"], b["id"])
    erste = u[0]
    assert {"name", "art", "groesse", "nachricht", "unterhaltung", "zeit", "kanal", "von"} <= set(erste)
    assert erste["von"] is not None and erste["von"]["wert"]
    assert [x["zeit"] for x in u] == sorted((x["zeit"] for x in u), reverse=True)  # neueste zuerst


def test_zurueckgenommene_nachricht_bringt_keine_unterlagen(monat):
    speicher, _ = monat
    a, b = _mit_anhang(speicher)[:2]
    v = speicher.vorgang_anlegen("Baustelle", [a["id"], b["id"]])["id"]
    if not speicher._zuordnung:
        pytest.skip("Zuordnung nicht eingeschaltet")
    speicher.vorgang_zuordnung_zurueck(v, b["id"])
    assert {x["nachricht"] for x in speicher.vorgang_seite(v, jetzt=JETZT)["unterlagen"]} == {a["id"]}


def test_vorgang_ohne_anhaenge_und_termine_hat_leere_listen(monat):
    speicher, _ = monat
    ohne = [r[0] for r in speicher.db.execute(
        "SELECT n.id FROM nachrichten n WHERE NOT EXISTS (SELECT 1 FROM anhaenge a WHERE a.nachricht_id = n.id) AND NOT EXISTS"
        " (SELECT 1 FROM herkunft h WHERE h.nachricht_id = n.id) ORDER BY n.id LIMIT 2")]
    v = speicher.vorgang_anlegen("Leer", ohne)["id"]
    s = speicher.vorgang_seite(v, jetzt=JETZT)
    assert s["unterlagen"] == [] and s["termine"] == []


def test_termine_sind_die_mit_herkunft_in_einer_nachricht_des_vorgangs(monat):
    speicher, _ = monat
    a, b, fremd = _mit_anhang(speicher)[:3]
    v = speicher.vorgang_anlegen("Baustelle", [a["id"], b["id"]])["id"]
    kal = speicher.konto_anlegen({"kanal": "kalender", "kurzname": "kal-vorgang", "bezeichnung": "Kalender V"})["id"]
    mit = speicher.termin_aufnehmen(kal, {"kennung": "begehung-1", "titel": "Begehung", "beginn": "2027-02-03T09:00:00Z", "ort": "Hafenstraße"})["termin"]
    verworfen = speicher.termin_aufnehmen(kal, {"kennung": "x-2", "titel": "Verworfen", "beginn": "2027-02-04T09:00:00Z"})["termin"]
    ohne = speicher.termin_aufnehmen(kal, {"kennung": "y-3", "titel": "Anderswo", "beginn": "2027-02-05T09:00:00Z"})["termin"]
    for termin, nachricht, stufe in ((mit, a["id"], "vermutet"), (verworfen, b["id"], "verworfen"), (ohne, fremd["id"], "sicher")):
        speicher.db.execute("INSERT INTO herkunft (termin_id, nachricht_id, stufe, grundlage, wer, am) VALUES (?, ?, ?, 'test', 'dienst', ?)",
                            (termin, nachricht, stufe, JETZT))
    t = speicher.vorgang_seite(v, jetzt=JETZT)["termine"]
    ids = [x["id"] for x in t]  # die Einladung im Beispielmonat kann dazugehören; Verworfenes und Fremdes nie
    assert mit in ids and verworfen not in ids and ohne not in ids
    x = next(x for x in t if x["id"] == mit)
    assert (x["titel"], x["beginn"], x["ort"], x["nachricht"], x["unterhaltung"]) == ("Begehung", "2027-02-03T09:00:00Z", "Hafenstraße", a["id"], a["unterhaltung_id"])
    assert x["stufe"] == "vermutet"
    assert [y["beginn"] for y in t] == sorted(y["beginn"] for y in t)
