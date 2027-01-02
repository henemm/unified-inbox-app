"""Nachprüfung der Zusammenführungen nach der Regel „firma“ (#467). Alle Daten sind erfunden.

Die Regel „firma“ führt nicht mehr zusammen (Vater und Sohn gleichen Namens im selben Betrieb). Was sie früher zusammengeführt hat, markiert
eine einmalige Schema-Stufe; der Eingangslauf nimmt es zurück und legt das Paar Claude vor (Abwägen, #388): verschieden bleibt getrennt,
zweifel geht an den Betreiber, dieselbe führt Claude mit Beleg wieder zusammen.
"""
import json

import pytest

from inbox import speicher as speicher_modul
from inbox.speicher import Speicher
from test_beurteilen_eingang import PAARE, belege_beider, einst, urteilt, welt_paare, zugang  # noqa: F401 – Fixtures
from test_eingangslauf import Claude, durchgang
from test_personen import mail, person_von


def firma_zusammenfuehrung(s, nummer_paar=0):
    """Führt ein Paar der Fixture so zusammen, wie es die frühere Regel tat (Grund `firma`, Urheber `dienst`)."""
    x, y = (s.db.execute("SELECT * FROM personen WHERE id = ?", (person_von(s, w)["id"],)).fetchone() for w in PAARE[nummer_paar][:2])
    return s._zusammenfuehren(x, y, "dienst", "firma", belege_beider_personen(s, x["id"], y["id"]))


def belege_beider_personen(s, a, b):
    return [s.db.execute("SELECT n.id FROM nachrichten n JOIN kennungen k ON k.id = n.absender_id WHERE k.person_id = ? ORDER BY n.id",
                         (p,)).fetchone()[0] for p in (a, b)]


def stufe_nachholen(s, pfad):
    """Wie beim Start nach der Auslieferung: Die Stufe 56 läuft über den vorhandenen Bestand."""
    s.schliessen()
    t = Speicher(pfad)
    t.db.execute("DELETE FROM zusammenfuehrung_nachpruefung")
    t.db.execute("PRAGMA user_version = 55")
    t.db.execute("DROP TABLE zusammenfuehrung_nachpruefung")
    t.db.execute("DROP TABLE geraeteprotokoll")  # Stufe 57 (#444) kommt beim Hochziehen wieder
    t.db.execute("ALTER TABLE unterhaltungen DROP COLUMN gruppe_angaben")  # Stufe 59 (#404) ebenso
    t.db.execute("ALTER TABLE akte_belege DROP COLUMN satz")  # Stufe 61 (#597) ebenso
    t.db.execute("ALTER TABLE unterhaltungen DROP COLUMN gelesen")  # Stufe 62 (#591) ebenso
    t.db.executescript("ALTER TABLE person_hinweise DROP COLUMN antwort; ALTER TABLE person_hinweise DROP COLUMN rueckfrage;"
                       " ALTER TABLE person_hinweise DROP COLUMN antwort_am; ALTER TABLE person_hinweise DROP COLUMN vorschlag;"
                       " ALTER TABLE person_hinweise DROP COLUMN entscheidung; ALTER TABLE person_hinweise DROP COLUMN uebernommen;")  # Stufe 68 (#678) ebenso
    t.db.execute("ALTER TABLE bewertungen DROP COLUMN abwesend_bis")  # Stufe 78 (#330) ebenso
    t.db.executescript("DROP TABLE IF EXISTS veranstaltung_abgelehnt; DROP TABLE linkedin_nachschlagen; DROP TABLE linkedin_einladungen; DROP TABLE firma_frage_belege; DROP TABLE firma_fragen; DROP TABLE vorgang_zustand_wahlen; DROP TABLE firma_aenderungen; DROP TABLE firma_personen; DROP TABLE firma_adressen; DROP TABLE firmen; DROP TABLE vorgang_herausnahmen")  # Stufe 63 und 64 ebenso
    t.db.executescript("DROP TRIGGER ansprache_kennung; DROP TRIGGER ansprache_beteiligt; DROP TRIGGER ansprache_empfaenger; DROP TRIGGER ansprache_gesendet; DROP TRIGGER ansprache_geaendert; DROP TRIGGER ansprache_geloescht; DROP TRIGGER ansprache_verschoben; DROP TRIGGER ansprache_art; DROP TRIGGER ansprache_nicht_beteiligt; DROP TRIGGER ansprache_kein_empfaenger; DROP TRIGGER ansprache_name; DROP INDEX personen_ansprache_neu; ALTER TABLE personen DROP COLUMN ansprache; ALTER TABLE personen DROP COLUMN ansprache_neu;")  # Stufe 60 (#534) ebenso
    t.schliessen()
    t = Speicher(pfad)
    t.firma_fragen_suchen()  # die Stufe 66 hat „Eine Firma?“ neu angelegt; wie in der Fixture schon beantwortet (#655)
    t.db.execute("UPDATE firma_fragen SET stand = 'nein'")
    return t


def test_die_stufe_markiert_nur_firma_zusammenfuehrungen_des_dienstes(welt_paare):
    s, pfad, nummern = welt_paare
    firma = firma_zusammenfuehrung(s, 0)
    v = nummern["Jonas Brandt"]
    s.vorschlag_beurteilen(v, "dieselbe", "Gleiches Vorhaben.", belege_beider(s, v))  # von Claude, nicht von der Regel
    s2 = stufe_nachholen(s, pfad)
    try:
        assert s2.nachpruefung_zahlen()["offen"] == 1
        assert [r[0] for r in s2.db.execute("SELECT zusammenfuehrung_id FROM zusammenfuehrung_nachpruefung")] == [firma]
    finally:
        s2.schliessen()


def test_verschieden_bleibt_getrennt_und_wird_nie_wieder_zusammengefuehrt(einst, welt_paare, zugang):
    s, pfad, nummern = welt_paare
    firma_zusammenfuehrung(s, 0)
    s = stufe_nachholen(s, pfad)
    claude = Claude(pfad, urteilt("verschieden"), schluessel=zugang)
    e, _ = durchgang(einst, s, claude)
    assert e["nachpruefung"] == 1
    assert person_von(s, PAARE[0][0])["id"] != person_von(s, PAARE[0][1])["id"]
    z = s.nachpruefung_zahlen()
    assert (z["offen"], z["verschieden"], z["zweifel"], z["dieselbe"], z["ohne_urteil"]) == (0, 1, 0, 0, 0)
    assert s.sichere_zusammenfuehren() == {"zusammengefuehrt": 0}
    s.schliessen()


def test_dieselbe_fuehrt_claude_mit_beleg_wieder_zusammen_zweifel_geht_an_den_betreiber(einst, welt_paare, zugang):
    s, pfad, nummern = welt_paare
    firma_zusammenfuehrung(s, 0)
    s = stufe_nachholen(s, pfad)
    claude = Claude(pfad, urteilt("dieselbe"), schluessel=zugang)
    durchgang(einst, s, claude)
    assert person_von(s, PAARE[0][0])["id"] == person_von(s, PAARE[0][1])["id"]
    assert person_von(s, PAARE[0][0])["zusammengefuehrt"][0]["wer"] == "claude"
    assert s.nachpruefung_zahlen()["dieselbe"] == 1
    s.schliessen()


def test_zweifel_bleibt_als_offener_vorschlag_beim_betreiber(einst, welt_paare, zugang):
    s, pfad, nummern = welt_paare
    firma_zusammenfuehrung(s, 0)
    s = stufe_nachholen(s, pfad)
    claude = Claude(pfad, urteilt("zweifel"), schluessel=zugang)
    durchgang(einst, s, claude)
    assert person_von(s, PAARE[0][0])["id"] != person_von(s, PAARE[0][1])["id"]
    assert s.nachpruefung_zahlen()["zweifel"] == 1
    assert any({PAARE[0][0], PAARE[0][1]} <= {k["wert"] for p in v["personen"] for k in p["kennungen"]} for v in s.vorschlaege())
    s.schliessen()


def test_es_wird_erst_weiter_geoeffnet_wenn_die_geoeffneten_ein_urteil_haben(welt_paare):
    s, pfad, _ = welt_paare
    for i in (0, 1, 2):
        firma_zusammenfuehrung(s, i)
    s = stufe_nachholen(s, pfad)
    assert s.nachpruefung_oeffnen(2) == 2
    assert s.nachpruefung_oeffnen(2) == 0  # zwei warten auf ein Urteil
    assert s.nachpruefung_zahlen()["ohne_urteil"] == 2 and s.nachpruefung_zahlen()["offen"] == 1
    s.schliessen()


def test_nicht_mehr_rueckgaengig_zu_machen_bleibt_bestehen(welt_paare):
    s, pfad, _ = welt_paare
    erste = firma_zusammenfuehrung(s, 0)
    ziel_id = person_von(s, PAARE[0][0])["id"]
    s = stufe_nachholen(s, pfad)
    s.db.execute("UPDATE personen SET aufgegangen_in = ? WHERE id = ?", (person_von(s, "kai@heide.example")["id"], ziel_id))  # das Ziel ging selbst in einer anderen auf
    assert s.nachpruefung_oeffnen(2) == 0
    assert s.nachpruefung_zahlen()["nicht_pruefbar"] == 1 and s.db.execute(
        "SELECT zurueckgenommen_am FROM zusammenfuehrungen WHERE id = ?", (erste,)).fetchone()[0] == ""
    s.schliessen()


def test_zahlen_stehen_im_protokoll_nur_wenn_es_etwas_nachzupruefen_gab(einst, welt_paare, capsys):
    from inbox import eingang
    s, pfad, _ = welt_paare
    assert eingang._nachpruefung_zahlen(einst) == {}
    firma_zusammenfuehrung(s, 0)
    s = stufe_nachholen(s, pfad)
    s.schliessen()
    assert eingang._nachpruefung_zahlen(einst)["offen"] == 1
    assert eingang.kommando(["beurteilung"], einst) == 0
    ausgabe = capsys.readouterr().out
    assert "noch zu prüfen 1" in ausgabe and "@" not in ausgabe and "Svenja" not in ausgabe
