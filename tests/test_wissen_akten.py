"""Wissensschicht 2/6 (Issue #307, Teil von #295, Epic #287): Akten je Person und Vorgang mit Verweisen und Fassungen.
Alle Daten sind erfunden (tests/beispiel.py).

Sicherheit: Claude schreibt nur mit Beleg (Nachrichten, die Claude sehen darf); „Nicht für Claude“ bleibt unsichtbar, auch
über Namen und Fehlercodes; frühere Fassungen bleiben lesbar.
"""
import pytest

from inbox.regeln import Fehler
from inbox.speicher import SCHEMA, Speicher
from test_wissen_extrakte import _sichtbar, _verborgen


def _person(speicher):
    return speicher.personen(fuer_claude=True)[0]["id"]


def _vorgang(speicher, n):
    return speicher.vorgang_anlegen("Büroumzug", n[:2])["id"]


# ---- Schema ---------------------------------------------------------------------------------------------------------

def test_schema_hat_die_tabellen_fuer_akten(speicher):
    namen = {z[0] for z in speicher.db.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
    assert {"akten", "akte_belege"} <= namen
    assert speicher.db.execute("PRAGMA user_version").fetchone()[0] == len(SCHEMA)


def test_schema_stufe_hebt_eine_aeltere_datenbank_an(tmp_path):
    from inbox import speicher as modul
    datei = str(tmp_path / "alt.sqlite")
    alt = Speicher(datei)
    stufe = modul.SCHEMA.index(next(s for s in modul.SCHEMA if "CREATE TABLE akten" in s))
    alt.db.executescript("DROP TABLE IF EXISTS veranstaltung_abgelehnt; DROP TABLE linkedin_nachschlagen; DROP TABLE linkedin_einladungen; DROP TABLE firma_frage_belege; DROP TABLE firma_fragen; DROP TABLE vorgang_zustand_wahlen; DROP TABLE firma_aenderungen; DROP TABLE firma_personen; DROP TABLE firma_adressen; DROP TABLE firmen; DROP TABLE vorgang_herausnahmen; ALTER TABLE unterhaltungen DROP COLUMN gelesen; ALTER TABLE akte_belege DROP COLUMN satz; DROP TABLE IF EXISTS geraeteprotokoll; DROP TABLE IF EXISTS vorgang_erledigt_frage_belege; DROP TABLE IF EXISTS vorgang_erledigt_fragen; DROP TABLE IF EXISTS vorgang_zustand_belege; DROP TABLE IF EXISTS vorgang_zustaende; DROP TABLE IF EXISTS vorgang_punkt_belege; DROP TABLE IF EXISTS vorgang_punkte; DROP TABLE IF EXISTS vorgang_zuordnung_belege; DROP TABLE IF EXISTS vorgang_zuordnungen; DROP TABLE IF EXISTS bewertung_unterhaltungen; DROP TABLE IF EXISTS akte_vorschlag_belege; DROP TABLE IF EXISTS akte_vorschlaege; DROP TABLE IF EXISTS person_hinweise; DROP TABLE vorgang_vorschlag_belege; DROP TABLE vorgang_vorschlaege; DROP TABLE vorgang_merknamen; ALTER TABLE vorgaenge DROP COLUMN aufgegangen_in; ALTER TABLE bewertungen DROP COLUMN hinweis; ALTER TABLE bewertungen DROP COLUMN abwesend_bis; ALTER TABLE bewertungen DROP COLUMN spaeter_bis; ALTER TABLE bewertungen DROP COLUMN vertretung; DROP TRIGGER IF EXISTS vorgang_beleg_geloescht; ALTER TABLE vorgaenge DROP COLUMN gelesen; ALTER TABLE vorgaenge DROP COLUMN neu; DROP TRIGGER IF EXISTS akte_beleg_geloescht; DROP TABLE akten_neuschreiben; DROP TABLE akte_belege; DROP TABLE akten; ALTER TABLE vorschlaege DROP COLUMN urteil; ALTER TABLE vorschlaege DROP COLUMN urteil_text; ALTER TABLE zusammenfuehrung_gruende DROP COLUMN text; ALTER TABLE konten DROP COLUMN fuer_meets; ALTER TABLE unterhaltungen DROP COLUMN gruppe_angaben; DROP TRIGGER ansprache_kennung; DROP TRIGGER ansprache_beteiligt; DROP TRIGGER ansprache_empfaenger; DROP TRIGGER ansprache_gesendet; DROP TRIGGER ansprache_geaendert; DROP TRIGGER ansprache_geloescht; DROP TRIGGER ansprache_verschoben; DROP TRIGGER ansprache_art; DROP TRIGGER ansprache_nicht_beteiligt; DROP TRIGGER ansprache_kein_empfaenger; DROP TRIGGER ansprache_name; DROP INDEX personen_ansprache_neu; ALTER TABLE personen DROP COLUMN ansprache; ALTER TABLE personen DROP COLUMN ansprache_neu; PRAGMA user_version = %d;" % stufe)
    alt.schliessen()
    neu = Speicher(datei)
    assert neu.db.execute("PRAGMA user_version").fetchone()[0] == len(modul.SCHEMA)
    assert neu.db.execute("SELECT COUNT(*) FROM akten").fetchone()[0] == 0
    neu.schliessen()


# ---- Schreiben und Lesen --------------------------------------------------------------------------------------------

def test_akte_einer_person_schreiben_und_lesen(monat):
    speicher, _ = monat
    n, p = _sichtbar(speicher), _person(speicher)
    text = "# Stand\n\nSie bittet um einen Termin im Januar (Nachricht %d).\n\n## Offen\n- Antwort steht aus" % n[0]
    a = speicher.akte_schreiben("person", p, text, [n[0], n[1]])
    assert (a["art"], a["gegenstand"], a["fassung"], a["stand"], a["wer"]) == ("person", p, 1, "gilt", "claude")
    assert a["text"] == text and a["belege"] == sorted(n[:2]) and a["angelegt"] and a["fassungen"] == []
    assert speicher.akte("person", p, fuer_claude=True) == a == speicher.akte("person", p)


def test_akte_eines_vorgangs(monat):
    speicher, _ = monat
    n = _sichtbar(speicher)
    v = _vorgang(speicher, n)
    a = speicher.akte_schreiben("vorgang", v, "Der Umzug ist für den 1.2. geplant.", [n[0]])
    assert (a["art"], a["gegenstand"], a["name"]) == ("vorgang", v, "Büroumzug")


def test_neue_fassung_ersetzt_die_alte_und_laesst_sie_lesbar(monat):
    speicher, _ = monat
    n, p = _sichtbar(speicher), _person(speicher)
    erste = speicher.akte_schreiben("person", p, "Erste Fassung.", [n[0]])
    zweite = speicher.akte_schreiben("person", p, "Zweite Fassung.", [n[1]])
    assert (zweite["fassung"], zweite["text"], zweite["angelegt"]) == (2, "Zweite Fassung.", erste["angelegt"])
    assert [(f["fassung"], f["stand"], f["text"], f["belege"]) for f in zweite["fassungen"]] == [(1, "ersetzt", "Erste Fassung.", [n[0]])]
    assert [z[0] for z in speicher.db.execute("SELECT stand FROM akten ORDER BY fassung")] == ["ersetzt", "gilt"]
    arten = [z[0] for z in speicher.db.execute("SELECT art FROM verlauf WHERE gegenstand = 'akte' ORDER BY id")]
    assert arten == ["gesetzt", "ersetzt", "gesetzt"]


def test_akte_eingaben_geprueft(monat):
    speicher, _ = monat
    n, p = _sichtbar(speicher), _person(speicher)
    for text in ("", "  ", "x" * 6001, 5, None):
        with pytest.raises(Fehler) as f:
            speicher.akte_schreiben("person", p, text, n[:1])
        assert f.value.code == "eingabe"
    assert speicher.akte_schreiben("person", p, "x" * 6000, n[:1])["fassung"] == 1
    with pytest.raises(Fehler) as f:
        speicher.akte_schreiben("ort", p, "Text.", n[:1])
    assert f.value.code == "eingabe"
    with pytest.raises(Fehler):
        speicher.akte_schreiben("person", p, "Text.", n[:1], wer="ich")
    for gegenstand in (999999, "a", True, None):
        with pytest.raises(Fehler) as f:
            speicher.akte_schreiben("vorgang", gegenstand, "Text.", n[:1])
        assert f.value.code == "unbekannt"


def test_akte_belege_pflicht_und_nur_sichtbare(monat):
    speicher, _ = monat
    n, v, p = _sichtbar(speicher), _verborgen(speicher), _person(speicher)
    for belege, code in (([], "beleg_fehlt"), (None, "beleg_fehlt"), ([n[0], 999999], "beleg_unbekannt"), ([n[0], v[0]], "beleg_unbekannt")):
        with pytest.raises(Fehler) as f:
            speicher.akte_schreiben("person", p, "Text.", belege)
        assert f.value.code == code
    assert speicher.db.execute("SELECT COUNT(*) FROM akten").fetchone()[0] == 0


def test_ohne_akte_unbekannt(monat):
    speicher, _ = monat
    with pytest.raises(Fehler) as f:
        speicher.akte("person", _person(speicher), fuer_claude=True)
    assert f.value.code == "unbekannt"


# ---- Auflisten und Suchen -------------------------------------------------------------------------------------------

def test_akten_auflisten_und_suchen(monat):
    speicher, _ = monat
    n, p = _sichtbar(speicher), _person(speicher)
    v = _vorgang(speicher, n)
    speicher.akte_schreiben("person", p, "Sie wartet auf das Angebot der Umzugsfirma.", n[:1])
    speicher.akte_schreiben("vorgang", v, "Die Heizung ist kaputt.", n[:1])
    alle = speicher.akten(fuer_claude=True)
    assert len(alle) == 2 and all("text" not in a and a["angelegt"] and a["am"] for a in alle)
    assert [a["art"] for a in speicher.akten("vorgang", fuer_claude=True)] == ["vorgang"]
    assert [a["art"] for a in speicher.akten(suche="UMZUGSFIRMA", fuer_claude=True)] == ["person"]
    assert [a["art"] for a in speicher.akten(suche="büro", fuer_claude=True)] == ["vorgang"]  # Name zählt
    assert speicher.akten(suche="gibt es nicht") == []
    with pytest.raises(Fehler):
        speicher.akten("ort")


def test_akten_zeigt_nur_die_geltende_fassung(monat):
    speicher, _ = monat
    n, p = _sichtbar(speicher), _person(speicher)
    speicher.akte_schreiben("person", p, "Alt und veraltet.", n[:1])
    speicher.akte_schreiben("person", p, "Neu.", n[:1])
    assert len(speicher.akten()) == 1 and speicher.akten(suche="veraltet") == []


# ---- Nicht für Claude -----------------------------------------------------------------------------------------------

def test_akte_fuer_claude_fehlt_mit_ausgenommenem_beleg(monat):
    speicher, _ = monat
    n, verborgen, p = _sichtbar(speicher), _verborgen(speicher), _person(speicher)
    a = speicher.akte_schreiben("person", p, "Text.", n[:1])
    speicher.db.execute("INSERT INTO akte_belege (akte_id, nachricht_id) SELECT id, ? FROM akten", (verborgen[0],))
    assert speicher.akte("person", p)["text"] == "Text." and len(speicher.akten()) == 1
    assert speicher.akten(fuer_claude=True) == []
    with pytest.raises(Fehler) as f:
        speicher.akte("person", p, fuer_claude=True)
    assert f.value.code == "unbekannt" and a["fassung"] == 1


def test_fruehere_fassung_mit_ausgenommenem_beleg_fehlt_einzeln(monat):
    speicher, _ = monat
    n, verborgen, p = _sichtbar(speicher), _verborgen(speicher), _person(speicher)
    speicher.akte_schreiben("person", p, "Erste.", n[:1])
    speicher.akte_schreiben("person", p, "Zweite.", n[:1])
    speicher.db.execute("INSERT INTO akte_belege (akte_id, nachricht_id) SELECT id, ? FROM akten WHERE fassung = 1", (verborgen[0],))
    assert len(speicher.akte("person", p)["fassungen"]) == 1
    a = speicher.akte("person", p, fuer_claude=True)
    assert (a["text"], a["fassungen"]) == ("Zweite.", [])


def test_akte_neu_schreiben_nach_ausnahme(monat):
    speicher, _ = monat
    n, verborgen, p = _sichtbar(speicher), _verborgen(speicher), _person(speicher)
    speicher.akte_schreiben("person", p, "Mit ausgenommenem Beleg.", n[:1])
    speicher.db.execute("INSERT INTO akte_belege (akte_id, nachricht_id) SELECT id, ? FROM akten", (verborgen[0],))
    neu = speicher.akte_schreiben("person", p, "Ohne.", n[:1])  # Neuschreiben ohne die ausgenommenen Belege
    assert neu["fassung"] == 1 and speicher.akte("person", p)["fassung"] == 2 and speicher.akte("person", p, fuer_claude=True)["fassungen"] == []


def test_vorgangsakte_fuer_claude_unbekannt_wenn_vorgang_ausgenommen(monat):
    speicher, _ = monat
    n, verborgen = _sichtbar(speicher), _verborgen(speicher)
    v = _vorgang(speicher, n)
    speicher.akte_schreiben("vorgang", v, "Text.", n[:1])
    speicher.db.execute("INSERT INTO vorgang_belege (vorgang_id, nachricht_id) VALUES (?, ?)", (v, verborgen[0]))
    assert speicher.akten(fuer_claude=True) == [] and len(speicher.akten()) == 1
    for aufruf in (lambda: speicher.akte("vorgang", v, fuer_claude=True), lambda: speicher.akte_schreiben("vorgang", v, "Neu.", n[:1])):
        with pytest.raises(Fehler) as f:
            aufruf()
        assert f.value.code == "unbekannt"  # kein anderer Code als bei einem Vorgang, den es nicht gibt


def test_personenakte_fuer_claude_unbekannt_wenn_person_ausgenommen(monat):
    speicher, _ = monat
    n = _sichtbar(speicher)
    sichtbar = {p["id"] for p in speicher.personen(fuer_claude=True)}
    versteckt = next(p["id"] for p in speicher.personen() if p["id"] not in sichtbar)
    speicher.akte_schreiben("person", _person(speicher), "Text.", n[:1])
    speicher.db.execute("INSERT INTO akten (art, person_id, fassung, text, wer, am) VALUES ('person', ?, 1, 'Geheim.', 'claude', '2026-12-26T10:00:00Z')", (versteckt,))
    speicher.db.execute("INSERT INTO akte_belege (akte_id, nachricht_id) SELECT id, ? FROM akten WHERE person_id = ?", (n[0], versteckt))
    assert len(speicher.akten()) == 2 and len(speicher.akten(fuer_claude=True)) == 1
    for aufruf in (lambda: speicher.akte("person", versteckt, fuer_claude=True), lambda: speicher.akte_schreiben("person", versteckt, "Neu.", n[:1])):
        with pytest.raises(Fehler) as f:
            aufruf()
        assert f.value.code == "unbekannt"


def test_anlagedatum_verraet_keine_ausgenommene_fassung(monat):
    speicher, _ = monat
    n, verborgen, p = _sichtbar(speicher), _verborgen(speicher), _person(speicher)
    speicher.akte_schreiben("person", p, "Erste.", n[:1])
    speicher.akte_schreiben("person", p, "Zweite.", n[:1])
    speicher.db.execute("UPDATE akten SET am = '2026-01-01T10:00:00Z' WHERE fassung = 1")
    speicher.db.execute("INSERT INTO akte_belege (akte_id, nachricht_id) SELECT id, ? FROM akten WHERE fassung = 1", (verborgen[0],))
    assert speicher.akte("person", p)["angelegt"] == "2026-01-01T10:00:00Z"
    assert speicher.akte("person", p, fuer_claude=True)["angelegt"] != "2026-01-01T10:00:00Z"
    assert speicher.akten(fuer_claude=True)[0]["angelegt"] != "2026-01-01T10:00:00Z"


# ---- Zusammenführen von Personen (#315) -----------------------------------------------------------------------------

def _zwei(speicher, _nummer=0):
    """Zwei Personen des Beispielmonats, die Claude sehen darf: (aufgehende, bleibende)."""
    sichtbar = speicher.personen(fuer_claude=True)
    assert len(sichtbar) >= 2
    return sichtbar[0]["id"], sichtbar[1]["id"]


def test_nur_die_aufgehende_hat_eine_akte_sie_geht_mit_belegen_auf_die_bleibende_ueber(monat):
    speicher, _ = monat
    n = _sichtbar(speicher)
    a, b = _zwei(speicher, 1)
    speicher.akte_schreiben("person", a, "Erste.", n[:1])
    speicher.akte_schreiben("person", a, "Zweite.", n[:2])
    speicher.personen_zusammenfuehren(b, a)
    akte = speicher.akte("person", b, fuer_claude=True)
    assert (akte["text"], akte["belege"], akte["gegenstand"], akte["name"]) == ("Zweite.", sorted(n[:2]), b, speicher.person(b)["name"])
    assert [f["text"] for f in akte["fassungen"]] == ["Erste."] and akte["fassungen"][0]["belege"] == n[:1]
    assert speicher.akten_neuschreiben() == []  # niemand hat eine zweite Sicht, nichts zum Neuschreiben
    with pytest.raises(Fehler):
        speicher.akte("person", a)


def test_haben_beide_eine_akte_gilt_die_der_bleibenden_die_andere_wird_frueher_und_zum_neuschreiben_vorgemerkt(monat):
    speicher, _ = monat
    n = _sichtbar(speicher)
    a, b = _zwei(speicher, 11)
    speicher.akte_schreiben("person", a, "Aus der aufgehenden.", n[:1])
    speicher.akte_schreiben("person", b, "Aus der bleibenden.", n[1:3])
    speicher.personen_zusammenfuehren(b, a)
    akte = speicher.akte("person", b, fuer_claude=True)
    assert (akte["text"], akte["belege"], akte["stand"]) == ("Aus der bleibenden.", sorted(n[1:3]), "gilt")
    assert [(f["text"], f["stand"], f["belege"]) for f in akte["fassungen"]] == [("Aus der aufgehenden.", "ersetzt", n[:1])]
    assert akte["fassung"] > akte["fassungen"][0]["fassung"]
    assert speicher.akten_neuschreiben() == [{"art": "person", "gegenstand": b, "name": speicher.person(b)["name"], "grund": "zusammenfuehrung",
                                              "seit": speicher.akten_neuschreiben()[0]["seit"]}]
    speicher.akte_schreiben("person", b, "Neu aus beiden.", n[:3])  # Neuschreiben erledigt die Vormerkung
    assert speicher.akten_neuschreiben() == []


def test_zusammenfuehrung_zuruecknehmen_gibt_beide_akten_zurueck(monat):
    speicher, _ = monat
    n = _sichtbar(speicher)
    a, b = _zwei(speicher, 21)
    speicher.akte_schreiben("person", a, "Aufgehende.", n[:1])
    speicher.akte_schreiben("person", a, "Aufgehende 2.", n[:2])
    speicher.akte_schreiben("person", b, "Bleibende.", n[2:4])
    vorher_b = speicher.akte("person", b)
    nummer = speicher.personen_zusammenfuehren(b, a)["zusammenfuehrung"]
    speicher.zusammenfuehrung_zuruecknehmen(nummer)
    assert speicher.akte("person", b) == vorher_b
    zurueck = speicher.akte("person", a)
    assert (zurueck["text"], zurueck["fassung"], zurueck["belege"]) == ("Aufgehende 2.", 2, sorted(n[:2]))
    assert [f["text"] for f in zurueck["fassungen"]] == ["Aufgehende."] and speicher.akten_neuschreiben() == []


def test_zuruecknehmen_nur_aufgehende_mit_akte_nach_neuschreiben_der_bleibenden(monat):
    speicher, _ = monat
    n = _sichtbar(speicher)
    a, b = _zwei(speicher, 31)
    speicher.akte_schreiben("person", a, "Aufgehende.", n[:1])
    nummer = speicher.personen_zusammenfuehren(b, a)["zusammenfuehrung"]
    speicher.akte_schreiben("person", b, "Nun von der bleibenden.", n[:2])  # ersetzt die übernommene Fassung
    speicher.zusammenfuehrung_zuruecknehmen(nummer)
    assert speicher.akte("person", a)["text"] == "Aufgehende."  # nichts geht verloren
    assert speicher.akte("person", b)["text"] == "Nun von der bleibenden."


def test_ohne_akten_aendert_sich_nichts(monat):
    speicher, _ = monat
    a, b = _zwei(speicher, 41)
    speicher.personen_zusammenfuehren(b, a)
    assert speicher.akten() == [] and speicher.akten_neuschreiben() == []


def test_vorgangsakten_bleiben_unberuehrt(monat):
    speicher, _ = monat
    n = _sichtbar(speicher)
    a, b = _zwei(speicher, 51)
    v = _vorgang(speicher, n)
    speicher.akte_schreiben("vorgang", v, "Vorgang.", n[:1])
    speicher.personen_zusammenfuehren(b, a)
    assert speicher.akte("vorgang", v)["text"] == "Vorgang."


def test_vormerkung_laesst_aeltere_datenbank_hochziehen(tmp_path):
    from inbox import speicher as modul
    datei = str(tmp_path / "alt.sqlite")
    alt = Speicher(datei)
    stufe = modul.SCHEMA.index(next(s for s in modul.SCHEMA if "akten_neuschreiben" in s))
    alt.db.executescript("DROP TABLE IF EXISTS veranstaltung_abgelehnt; DROP TABLE linkedin_nachschlagen; DROP TABLE linkedin_einladungen; DROP TABLE firma_frage_belege; DROP TABLE firma_fragen; DROP TABLE vorgang_zustand_wahlen; DROP TABLE firma_aenderungen; DROP TABLE firma_personen; DROP TABLE firma_adressen; DROP TABLE firmen; DROP TABLE vorgang_herausnahmen; ALTER TABLE unterhaltungen DROP COLUMN gelesen; ALTER TABLE akte_belege DROP COLUMN satz; DROP TABLE IF EXISTS geraeteprotokoll; DROP TABLE IF EXISTS vorgang_erledigt_frage_belege; DROP TABLE IF EXISTS vorgang_erledigt_fragen; DROP TABLE IF EXISTS vorgang_zustand_belege; DROP TABLE IF EXISTS vorgang_zustaende; DROP TABLE IF EXISTS vorgang_punkt_belege; DROP TABLE IF EXISTS vorgang_punkte; DROP TABLE IF EXISTS vorgang_zuordnung_belege; DROP TABLE IF EXISTS vorgang_zuordnungen; DROP TABLE IF EXISTS bewertung_unterhaltungen; DROP TABLE IF EXISTS akte_vorschlag_belege; DROP TABLE IF EXISTS akte_vorschlaege; DROP TABLE IF EXISTS person_hinweise; DROP TABLE vorgang_vorschlag_belege; DROP TABLE vorgang_vorschlaege; DROP TABLE vorgang_merknamen; ALTER TABLE vorgaenge DROP COLUMN aufgegangen_in; ALTER TABLE bewertungen DROP COLUMN hinweis; ALTER TABLE bewertungen DROP COLUMN abwesend_bis; ALTER TABLE bewertungen DROP COLUMN spaeter_bis; ALTER TABLE bewertungen DROP COLUMN vertretung; DROP TRIGGER vorgang_beleg_geloescht; ALTER TABLE vorgaenge DROP COLUMN gelesen; ALTER TABLE vorgaenge DROP COLUMN neu; DROP TRIGGER akte_beleg_geloescht; ALTER TABLE akten DROP COLUMN neu; DROP TABLE akten_neuschreiben; ALTER TABLE vorschlaege DROP COLUMN urteil; ALTER TABLE vorschlaege DROP COLUMN urteil_text; ALTER TABLE zusammenfuehrung_gruende DROP COLUMN text; ALTER TABLE konten DROP COLUMN fuer_meets; ALTER TABLE unterhaltungen DROP COLUMN gruppe_angaben; DROP TRIGGER ansprache_kennung; DROP TRIGGER ansprache_beteiligt; DROP TRIGGER ansprache_empfaenger; DROP TRIGGER ansprache_gesendet; DROP TRIGGER ansprache_geaendert; DROP TRIGGER ansprache_geloescht; DROP TRIGGER ansprache_verschoben; DROP TRIGGER ansprache_art; DROP TRIGGER ansprache_nicht_beteiligt; DROP TRIGGER ansprache_kein_empfaenger; DROP TRIGGER ansprache_name; DROP INDEX personen_ansprache_neu; ALTER TABLE personen DROP COLUMN ansprache; ALTER TABLE personen DROP COLUMN ansprache_neu; PRAGMA user_version = %d;" % stufe)
    alt.schliessen()
    neu = Speicher(datei)
    assert neu.db.execute("PRAGMA user_version").fetchone()[0] == len(modul.SCHEMA)
    neu.schliessen()
