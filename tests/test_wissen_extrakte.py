"""Wissensschicht 1/6 (Issue #306, Teil von #295, Epic #287): Extrakte je Nachricht und Vorgänge. Alle Daten sind erfunden
(tests/beispiel.py).

Sicherheit: Claude schreibt nur mit Beleg (Nachrichten, die Claude sehen darf); ein neuer Vorgang braucht zwei verschiedene
Nachrichten oder einen ausdrücklichen Anlass; „Nicht für Claude“ bleibt unsichtbar.
"""
import pytest

from inbox.regeln import Fehler
from inbox.speicher import SCHEMA, Speicher


def _sichtbar(speicher, anzahl=4):
    """Nachrichten, die Claude sehen darf (Nummern, aus mehreren Unterhaltungen)."""
    ergebnis = []
    for u in speicher.unterhaltungen(anzahl=200, fuer_claude=True)["unterhaltungen"]:
        ergebnis += [m["id"] for m in speicher.nachrichten(u["id"], anzahl=200, fuer_claude=True)["nachrichten"]]
        if len(ergebnis) >= anzahl:
            break
    return ergebnis


def _verborgen(speicher):
    sichtbar = {u["id"] for u in speicher.unterhaltungen(anzahl=200, fuer_claude=True)["unterhaltungen"]}
    u = next(x["id"] for x in speicher.unterhaltungen(anzahl=200)["unterhaltungen"] if x["id"] not in sichtbar)
    return [m["id"] for m in speicher.nachrichten(u, anzahl=200)["nachrichten"]]


# ---- Schema ---------------------------------------------------------------------------------------------------------

def test_schema_hat_die_tabellen_fuer_extrakte_und_vorgaenge(speicher):
    namen = {z[0] for z in speicher.db.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
    assert {"vorgaenge", "vorgang_belege", "extrakte"} <= namen
    assert speicher.db.execute("PRAGMA user_version").fetchone()[0] == len(SCHEMA)


def test_schema_stufe_hebt_eine_aeltere_datenbank_an(tmp_path):
    from inbox import speicher as modul
    datei = str(tmp_path / "alt.sqlite")
    alt = Speicher(datei)
    stufe = modul.SCHEMA.index(next(s for s in modul.SCHEMA if "CREATE TABLE vorgaenge" in s))
    alt.db.executescript("DROP TABLE IF EXISTS veranstaltung_abgelehnt; DROP TABLE linkedin_nachschlagen; DROP TABLE linkedin_einladungen; DROP TABLE firma_frage_belege; DROP TABLE firma_fragen; DROP TABLE vorgang_zustand_wahlen; DROP TABLE firma_aenderungen; DROP TABLE firma_personen; DROP TABLE firma_adressen; DROP TABLE firmen; DROP TABLE vorgang_herausnahmen; ALTER TABLE unterhaltungen DROP COLUMN gelesen; ALTER TABLE akte_belege DROP COLUMN satz; DROP TABLE IF EXISTS geraeteprotokoll; DROP TABLE IF EXISTS vorgang_erledigt_frage_belege; DROP TABLE IF EXISTS vorgang_erledigt_fragen; DROP TABLE IF EXISTS vorgang_zustand_belege; DROP TABLE IF EXISTS vorgang_zustaende; DROP TABLE IF EXISTS vorgang_punkt_belege; DROP TABLE IF EXISTS vorgang_punkte; DROP TABLE IF EXISTS vorgang_zuordnung_belege; DROP TABLE IF EXISTS vorgang_zuordnungen; DROP TABLE IF EXISTS bewertung_unterhaltungen; DROP TABLE IF EXISTS akte_vorschlag_belege; DROP TABLE IF EXISTS akte_vorschlaege; DROP TABLE IF EXISTS person_hinweise; DROP TABLE vorgang_vorschlag_belege; DROP TABLE vorgang_vorschlaege; DROP TABLE vorgang_merknamen; ALTER TABLE bewertungen DROP COLUMN hinweis; ALTER TABLE bewertungen DROP COLUMN abwesend_bis; ALTER TABLE bewertungen DROP COLUMN spaeter_bis; ALTER TABLE bewertungen DROP COLUMN vertretung; DROP TRIGGER IF EXISTS vorgang_beleg_geloescht; DROP TRIGGER IF EXISTS akte_beleg_geloescht; DROP TABLE akten_neuschreiben; DROP TABLE akte_belege; DROP TABLE akten; DROP TABLE extrakte; DROP TABLE vorgang_belege; DROP TABLE vorgaenge; ALTER TABLE vorschlaege DROP COLUMN urteil; ALTER TABLE vorschlaege DROP COLUMN urteil_text; ALTER TABLE zusammenfuehrung_gruende DROP COLUMN text; ALTER TABLE konten DROP COLUMN fuer_meets; ALTER TABLE unterhaltungen DROP COLUMN gruppe_angaben; DROP TRIGGER ansprache_kennung; DROP TRIGGER ansprache_beteiligt; DROP TRIGGER ansprache_empfaenger; DROP TRIGGER ansprache_gesendet; DROP TRIGGER ansprache_geaendert; DROP TRIGGER ansprache_geloescht; DROP TRIGGER ansprache_verschoben; DROP TRIGGER ansprache_art; DROP TRIGGER ansprache_nicht_beteiligt; DROP TRIGGER ansprache_kein_empfaenger; DROP TRIGGER ansprache_name; DROP INDEX personen_ansprache_neu; ALTER TABLE personen DROP COLUMN ansprache; ALTER TABLE personen DROP COLUMN ansprache_neu; PRAGMA user_version = %d;" % stufe)
    alt.schliessen()
    neu = Speicher(datei)
    assert neu.db.execute("PRAGMA user_version").fetchone()[0] == len(modul.SCHEMA)
    assert neu.db.execute("SELECT COUNT(*) FROM extrakte").fetchone()[0] == 0
    neu.schliessen()


# ---- Vorgänge -------------------------------------------------------------------------------------------------------

def test_vorgang_braucht_zwei_nachrichten(monat):
    speicher, _ = monat
    n = _sichtbar(speicher)
    v = speicher.vorgang_anlegen("Büroumzug", n[:2])
    assert (v["name"], v["stand"], v["belege"], v["wer"]) == ("Büroumzug", "offen", sorted(n[:2]), "claude")
    assert v["angelegt"] and speicher.vorgang(v["id"], fuer_claude=True) == v


def test_vorgang_mit_einer_nachricht_nur_mit_anlass(monat):
    speicher, _ = monat
    n = _sichtbar(speicher)
    with pytest.raises(Fehler) as f:
        speicher.vorgang_anlegen("Büroumzug", n[:1])
    assert f.value.code == "vorgang_anlass"
    v = speicher.vorgang_anlegen("Büroumzug", n[:1], anlass="Der Betreiber hat ausdrücklich nach einem Vorgang gefragt")
    assert v["anlass"].startswith("Der Betreiber")
    with pytest.raises(Fehler) as f:  # derselbe Beleg zweimal ist eine Nachricht
        speicher.vorgang_anlegen("Weihnachtsfeier", [n[0], n[0]])
    assert f.value.code == "vorgang_anlass"


def test_vorgang_name_einmalig_und_begrenzt(monat):
    speicher, _ = monat
    n = _sichtbar(speicher)
    speicher.vorgang_anlegen("Büroumzug", n[:2])
    with pytest.raises(Fehler) as f:
        speicher.vorgang_anlegen("büroumzug", n[:2])
    assert f.value.code == "vorgang_vorhanden"
    for name in ("", "  ", "x" * 81, 5, None):
        with pytest.raises(Fehler) as f:
            speicher.vorgang_anlegen(name, n[:2])
        assert f.value.code == "eingabe"


def test_vorgang_belege_pflicht_und_nur_sichtbare(monat):
    speicher, _ = monat
    n, v = _sichtbar(speicher), _verborgen(speicher)
    for belege, code in (([], "beleg_fehlt"), ([n[0], 999999], "beleg_unbekannt"), ([n[0], v[0]], "beleg_unbekannt")):
        with pytest.raises(Fehler) as f:
            speicher.vorgang_anlegen("Büroumzug", belege)
        assert f.value.code == code
    assert speicher.vorgaenge() == []


def test_vorgang_fuer_claude_fehlt_mit_ausgenommenem_beleg(monat):
    speicher, _ = monat
    n, verborgen = _sichtbar(speicher), _verborgen(speicher)
    # Ein Beleg wird nachträglich ausgenommen: Der Betreiber sieht den Vorgang weiter, Claude nicht.
    v = speicher.vorgang_anlegen("Büroumzug", n[:2])
    speicher.db.execute("INSERT INTO vorgang_belege (vorgang_id, nachricht_id) VALUES (?, ?)", (v["id"], verborgen[0]))
    assert [x["id"] for x in speicher.vorgaenge()] == [v["id"]] and speicher.vorgaenge(fuer_claude=True) == []
    assert speicher.vorgang(v["id"])["id"] == v["id"]
    with pytest.raises(Fehler):
        speicher.vorgang(v["id"], fuer_claude=True)


# ---- Extrakte -------------------------------------------------------------------------------------------------------

def test_extrakt_setzen_und_lesen(monat):
    speicher, _ = monat
    n = _sichtbar(speicher)
    v = speicher.vorgang_anlegen("Büroumzug", n[:2])
    e = speicher.extrakt_setzen(n[0], "Die Umzugsfirma bietet den 1.2. an und bittet um Antwort bis Mittwoch.", vorgang=v["id"])
    assert (e["nachricht"], e["vorgang"], e["wer"], e["stand"]) == (n[0], {"id": v["id"], "name": "Büroumzug"}, "claude", "gilt")
    assert e["text"].startswith("Die Umzugsfirma") and e["am"]
    assert speicher.extrakt(n[0], fuer_claude=True) == e == speicher.extrakt(n[0])
    assert speicher.extrakt(n[1]) is None


def test_neuer_extrakt_ersetzt_den_alten_und_laesst_ihn_als_fassung(monat):
    speicher, _ = monat
    n = _sichtbar(speicher)
    speicher.extrakt_setzen(n[0], "Erste Fassung.")
    zweite = speicher.extrakt_setzen(n[0], "Zweite Fassung.")
    assert speicher.extrakt(n[0])["text"] == "Zweite Fassung."
    stand = [z[0] for z in speicher.db.execute("SELECT stand FROM extrakte WHERE nachricht_id = ? ORDER BY id", (n[0],))]
    assert stand == ["ersetzt", "gilt"] and zweite["id"] > 0
    arten = [z[0] for z in speicher.db.execute("SELECT art FROM verlauf WHERE gegenstand = 'extrakt' ORDER BY id")]
    assert arten == ["gesetzt", "ersetzt", "gesetzt"]


def test_extrakt_mit_person(monat):
    speicher, _ = monat
    n = _sichtbar(speicher)
    person = speicher.personen(fuer_claude=True)[0]["id"]
    assert speicher.extrakt_setzen(n[0], "Eine Zusage.", person=person)["person"]["id"] == person
    with pytest.raises(Fehler):
        speicher.extrakt_setzen(n[1], "Eine Zusage.", person=999999)


def test_extrakt_eingaben_geprueft(monat):
    speicher, _ = monat
    n, verborgen = _sichtbar(speicher), _verborgen(speicher)
    for text in ("", "   ", "x" * 301, 5, None):
        with pytest.raises(Fehler) as f:
            speicher.extrakt_setzen(n[0], text)
        assert f.value.code == "eingabe"
    for nachricht in (verborgen[0], 999999, "a", True):
        with pytest.raises(Fehler) as f:
            speicher.extrakt_setzen(nachricht, "Text.")
        assert f.value.code == "beleg_unbekannt"
    with pytest.raises(Fehler):
        speicher.extrakt_setzen(n[0], "Text.", vorgang=999999)
    with pytest.raises(Fehler):
        speicher.extrakt_setzen(n[0], "Text.", wer="ich")


def test_extrakt_fuer_claude_fehlt_bei_ausgenommener_nachricht(monat):
    speicher, _ = monat
    verborgen = _verborgen(speicher)
    speicher.db.execute("INSERT INTO extrakte (nachricht_id, text, stand, wer, am) VALUES (?, 'Geheim.', 'gilt', 'claude', '2026-12-26T10:00:00Z')",
                        (verborgen[0],))
    assert speicher.extrakt(verborgen[0])["text"] == "Geheim."
    assert speicher.extrakt(verborgen[0], fuer_claude=True) is None


def test_extrakt_ohne_vorgang_fuer_claude_wenn_vorgang_ausgenommen(monat):
    speicher, _ = monat
    n, verborgen = _sichtbar(speicher), _verborgen(speicher)
    v = speicher.vorgang_anlegen("Büroumzug", n[:2])
    speicher.extrakt_setzen(n[0], "Text.", vorgang=v["id"])
    speicher.db.execute("INSERT INTO vorgang_belege (vorgang_id, nachricht_id) VALUES (?, ?)", (v["id"], verborgen[0]))
    assert speicher.extrakt(n[0])["vorgang"]["name"] == "Büroumzug"
    assert speicher.extrakt(n[0], fuer_claude=True)["vorgang"] is None


def test_vorgang_name_verraet_keinen_ausgenommenen_vorgang(monat):
    speicher, _ = monat
    n, verborgen = _sichtbar(speicher), _verborgen(speicher)
    v = speicher.vorgang_anlegen("Büroumzug", n[:2])
    speicher.db.execute("INSERT INTO vorgang_belege (vorgang_id, nachricht_id) VALUES (?, ?)", (v["id"], verborgen[0]))
    zweiter = speicher.vorgang_anlegen("büroumzug", n[:2])  # für Claude gibt es den ersten nicht: kein „vorhanden“
    assert zweiter["id"] != v["id"]


def test_vorgang_bleibt_fuer_claude_unsichtbar_wenn_ein_beleg_geloescht_wird(monat):
    speicher, _ = monat
    n = _sichtbar(speicher)
    v = speicher.vorgang_anlegen("Büroumzug", n[:3])
    assert speicher.vorgang(v["id"], fuer_claude=True)["id"] == v["id"]
    speicher.db.execute("DELETE FROM nachrichten WHERE id = ?", (n[0],))  # etwa nach der Frist einer abgewählten Gruppe
    assert speicher.db.execute("SELECT COUNT(*) FROM vorgang_belege WHERE vorgang_id = ?", (v["id"],)).fetchone()[0] == 2
    assert speicher.vorgaenge(fuer_claude=True) == []
    with pytest.raises(Fehler):
        speicher.vorgang(v["id"], fuer_claude=True)
    assert [x["id"] for x in speicher.vorgaenge()] == [v["id"]]  # der Betreiber sieht ihn weiter
    # der Name ist für Claude wieder frei: ein neuer Vorgang beginnt unbeanstandet
    neu = speicher.vorgang_anlegen("Büroumzug", n[1:3])
    assert speicher.vorgang(neu["id"], fuer_claude=True)["id"] == neu["id"]


def test_vorgang_vormerkung_laesst_aeltere_datenbank_hochziehen(tmp_path):
    from inbox import speicher as modul
    datei = str(tmp_path / "alt.sqlite")
    alt = Speicher(datei)
    stufe = modul.SCHEMA.index(next(s for s in modul.SCHEMA if "vorgang_beleg_geloescht" in s))
    alt.db.executescript("DROP TABLE IF EXISTS veranstaltung_abgelehnt; DROP TABLE linkedin_nachschlagen; DROP TABLE linkedin_einladungen; DROP TABLE firma_frage_belege; DROP TABLE firma_fragen; DROP TABLE vorgang_zustand_wahlen; DROP TABLE firma_aenderungen; DROP TABLE firma_personen; DROP TABLE firma_adressen; DROP TABLE firmen; DROP TABLE vorgang_herausnahmen; ALTER TABLE unterhaltungen DROP COLUMN gelesen; ALTER TABLE akte_belege DROP COLUMN satz; DROP TABLE IF EXISTS geraeteprotokoll; DROP TABLE IF EXISTS vorgang_erledigt_frage_belege; DROP TABLE IF EXISTS vorgang_erledigt_fragen; DROP TABLE IF EXISTS vorgang_zustand_belege; DROP TABLE IF EXISTS vorgang_zustaende; DROP TABLE IF EXISTS vorgang_punkt_belege; DROP TABLE IF EXISTS vorgang_punkte; DROP TABLE IF EXISTS vorgang_zuordnung_belege; DROP TABLE IF EXISTS vorgang_zuordnungen; DROP TABLE IF EXISTS bewertung_unterhaltungen; DROP TABLE IF EXISTS akte_vorschlag_belege; DROP TABLE IF EXISTS akte_vorschlaege; DROP TABLE IF EXISTS person_hinweise; DROP TABLE vorgang_vorschlag_belege; DROP TABLE vorgang_vorschlaege; DROP TABLE vorgang_merknamen; ALTER TABLE vorgaenge DROP COLUMN aufgegangen_in; DROP TRIGGER vorgang_beleg_geloescht; ALTER TABLE vorgaenge DROP COLUMN gelesen; ALTER TABLE vorgaenge DROP COLUMN neu; ALTER TABLE bewertungen DROP COLUMN abwesend_bis; ALTER TABLE bewertungen DROP COLUMN spaeter_bis; ALTER TABLE bewertungen DROP COLUMN vertretung; ALTER TABLE vorschlaege DROP COLUMN urteil; ALTER TABLE vorschlaege DROP COLUMN urteil_text; ALTER TABLE zusammenfuehrung_gruende DROP COLUMN text; ALTER TABLE konten DROP COLUMN fuer_meets; ALTER TABLE unterhaltungen DROP COLUMN gruppe_angaben; DROP TRIGGER ansprache_kennung; DROP TRIGGER ansprache_beteiligt; DROP TRIGGER ansprache_empfaenger; DROP TRIGGER ansprache_gesendet; DROP TRIGGER ansprache_geaendert; DROP TRIGGER ansprache_geloescht; DROP TRIGGER ansprache_verschoben; DROP TRIGGER ansprache_art; DROP TRIGGER ansprache_nicht_beteiligt; DROP TRIGGER ansprache_kein_empfaenger; DROP TRIGGER ansprache_name; DROP INDEX personen_ansprache_neu; ALTER TABLE personen DROP COLUMN ansprache; ALTER TABLE personen DROP COLUMN ansprache_neu; PRAGMA user_version = %d;" % stufe)
    alt.schliessen()
    neu = Speicher(datei)
    assert neu.db.execute("PRAGMA user_version").fetchone()[0] == len(modul.SCHEMA)
    neu.schliessen()
