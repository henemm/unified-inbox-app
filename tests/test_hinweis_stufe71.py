"""Schema-Stufe 71 (#681, gemeinsam mit #682): Hinweise an Claude hängen auch an einem Vorgang oder an einer Unterhaltung, im selben
Nummernraum wie die zu einer Person oder Firma. Bestehende Hinweise bleiben beim Neubau der Tabelle unverändert. Alle Daten sind erfunden."""
import sqlite3

import pytest

from inbox import speicher as speicher_modul
from inbox.speicher import Speicher



def _vorgang(speicher):
    n = speicher.db.execute("SELECT id FROM nachrichten ORDER BY id LIMIT 1").fetchone()[0]
    return speicher.vorgang_anlegen("Büroumbau Beispiel", [n], anlass="Beispiel")["id"]


def test_stufe_71_legt_vorgang_und_unterhaltung_an(monat):
    speicher = monat[0]
    assert len(speicher_modul.SCHEMA) >= 71 and "vorgang_id" in speicher_modul.SCHEMA[70] and "unterhaltung_id" in speicher_modul.SCHEMA[70]
    spalten = {z[1] for z in speicher.db.execute("PRAGMA table_info(person_hinweise)")}
    assert {"person_id", "firma_id", "vorgang_id", "unterhaltung_id"} <= spalten
    indizes = {z[1] for z in speicher.db.execute("PRAGMA index_list(person_hinweise)")}
    assert {"person_hinweise_person", "person_hinweise_firma", "person_hinweise_vorgang", "person_hinweise_unterhaltung"} <= indizes


def test_genau_eine_stelle_je_hinweis(monat):
    speicher = monat[0]
    v = _vorgang(speicher)
    u = speicher.db.execute("SELECT id FROM unterhaltungen LIMIT 1").fetchone()[0]
    p = speicher.personen(fuer_claude=True)[0]["id"]
    for werte in ((None, None, None, None), (p, None, v, None), (None, None, v, u)):
        with pytest.raises(sqlite3.IntegrityError):
            speicher.db.execute("INSERT INTO person_hinweise (person_id, firma_id, vorgang_id, unterhaltung_id, text, am) VALUES (?, ?, ?, ?, 'x', 'jetzt')", werte)
    speicher.db.execute("INSERT INTO person_hinweise (vorgang_id, text, am) VALUES (?, 'x', 'jetzt')", (v,))
    speicher.db.execute("INSERT INTO person_hinweise (unterhaltung_id, text, am) VALUES (?, 'y', 'jetzt')", (u,))
    assert speicher._hinweis_ort(speicher.db.execute("SELECT * FROM person_hinweise WHERE text = 'x'").fetchone()) == ("vorgang_id", v)
    assert speicher._hinweis_ort(speicher.db.execute("SELECT * FROM person_hinweise WHERE text = 'y'").fetchone()) == ("unterhaltung_id", u)


def test_mit_dem_vorgang_geht_sein_verlauf(monat):
    speicher = monat[0]
    v = _vorgang(speicher)
    speicher.db.execute("INSERT INTO person_hinweise (vorgang_id, text, am) VALUES (?, 'x', 'jetzt')", (v,))
    speicher.db.execute("DELETE FROM vorgaenge WHERE id = ?", (v,))
    assert speicher.db.execute("SELECT COUNT(*) FROM person_hinweise WHERE vorgang_id IS NOT NULL").fetchone()[0] == 0


def test_bestehende_hinweise_der_stufe_70_bleiben_erhalten(tmp_path, monkeypatch):
    pfad = str(tmp_path / "inbox.sqlite")
    with monkeypatch.context() as m:
        m.setattr(speicher_modul, "SCHEMA", speicher_modul.SCHEMA[:70])
        alt = Speicher(pfad)
        # Direkt angelegt: `person_anlegen` liest die Person zurück und braucht dafür Tabellen neuerer Stufen (#770).
        p = alt.db.execute("INSERT INTO personen (name, erstellt, geaendert) VALUES ('Erika Beispiel', 'jetzt', 'jetzt')").lastrowid
        f = alt.firma_anlegen({"name": "Beispiel GmbH"})["firma"]["id"]
        hp = alt.db.execute("INSERT INTO person_hinweise (person_id, text, am) VALUES (?, 'Kennt man vom Sommerfest.', 'jetzt')", (p,)).lastrowid
        alt.db.commit()
        hf = alt.firma_hinweis_geben(f, "Sind jetzt Kunde.")["id"]
        alt.hinweis_antworten(hf, "Ich schlage es vor.")
        alt.schliessen()
    s = Speicher(pfad)
    try:
        assert s.db.execute("PRAGMA user_version").fetchone()[0] == len(speicher_modul.SCHEMA) >= 71
        zeilen = {z["id"]: (z["person_id"], z["firma_id"], z["vorgang_id"], z["unterhaltung_id"], z["text"], z["antwort"])
                  for z in s.db.execute("SELECT * FROM person_hinweise")}
        assert zeilen == {hp: (p, None, None, None, "Kennt man vom Sommerfest.", ""), hf: (None, f, None, None, "Sind jetzt Kunde.", "Ich schlage es vor.")}
        assert [h["id"] for h in s.firma_ansicht(f)["claude_verlauf"]] == [hf]
    finally:
        s.schliessen()
