"""Nummern werden nie neu vergeben (#784): Was sich irgendwo die Nummer einer Person, einer Zusammenführung oder von etwas merkt, das mit
einer Person geht, trifft nach „Person vergessen“ niemand anderen. Alle Daten sind erfunden."""
import json
import re
from pathlib import Path

import pytest

from inbox import speicher as speicher_modul
from inbox.speicher import NUMMERN_EINMALIG, Fehler
from test_firma_hinweis import fertig
from test_firmen_zusammenlegen import fehler
from test_hinweis_vergessen import alles
from test_personen import mail, person_von, welt  # noqa: F401 – Fixture


def nummern_frei(s):
    """Wie vor Stufe 77: SQLite vergibt die höchste Nummer nach dem Löschen wieder."""
    s._nummern = False


@pytest.fixture
def leute(welt):
    """`neu(name)` legt eine Person mit Adresse an und gibt ihre Nummer."""
    s, konten = welt

    def neu(name):
        adresse = name.lower() + "@fremd.example"
        mail(s, konten["mail"], adresse, "Hallo", name=name)
        return person_von(s, adresse)["id"]
    return s, neu


def zusammengefuehrt_per_hinweis(s, mira, zoe):
    h = s.hinweis_geben(mira, "Das ist dieselbe.")["id"]
    s.hinweis_vorschlagen(h, "zusammenfuehren", mira, "", [], andere=zoe)
    fertig(s, h)
    s.hinweis_uebernehmen(h)
    return h, s.db.execute("SELECT MAX(id) FROM zusammenfuehrungen").fetchone()[0]


@pytest.mark.parametrize("frueher", [False, True], ids=["neu", "altbestand"])
@pytest.mark.parametrize("mit_mira", [False, True], ids=["zwei andere", "mit der Person des Hinweises"])
def test_rueckgaengig_am_hinweis_trennt_nach_vergessen_niemand_anderen(leute, frueher, mit_mira):
    """Der Ablauf aus dem Ticket; im Altbestand trägt die neue Zusammenführung schon die alte Nummer."""
    s, neu = leute
    mira, zoe = neu("Mira"), neu("Zoe")
    h, erste = zusammengefuehrt_per_hinweis(s, mira, zoe)
    s.zusammenfuehrung_zuruecknehmen(erste)
    s.person_vergessen(zoe)
    if frueher:
        nummern_frei(s)
    anna, bert = mira if mit_mira else neu("Anna"), neu("Bert")
    zweite = s.personen_zusammenfuehren(anna, bert)["zusammenfuehrung"]
    assert (zweite == erste) == frueher
    vorher = alles(s)
    with fehler("firma_zurueck_unmoeglich"):
        s.hinweis_rueckgaengig(h)
    assert alles(s) == vorher
    assert s.db.execute("SELECT aufgegangen_in FROM personen WHERE id = ?", (bert,)).fetchone()[0] == anna


def test_rueckgaengig_am_hinweis_geht_sonst_weiter(leute):
    s, neu = leute
    mira, zoe = neu("Mira"), neu("Zoe")
    h, _ = zusammengefuehrt_per_hinweis(s, mira, zoe)
    s.person_vergessen(neu("Egon"))  # jemand Unbeteiligtes
    s.hinweis_rueckgaengig(h)
    assert s.person(zoe)["name"] == "Zoe"


def test_schon_getrennt_heisst_weiter_geaendert(leute):
    s, neu = leute
    h, nummer = zusammengefuehrt_per_hinweis(s, neu("Mira"), neu("Zoe"))
    s.zusammenfuehrung_zuruecknehmen(nummer)
    with fehler("hinweis_geaendert"):
        s.hinweis_rueckgaengig(h)


def test_nummer_einer_vergessenen_person_bekommt_niemand(leute):
    s, neu = leute
    mira, zoe, bert = neu("Mira"), neu("Zoe"), neu("Bert")
    s.personen_zusammenfuehren(zoe, bert)  # Bert geht mit Zoe
    s.person_vergessen(zoe)
    assert neu("Anna") == bert + 1
    assert s.person_anlegen({"name": "Carl"})["id"] == bert + 2
    assert mira < zoe


@pytest.mark.parametrize("tabelle", NUMMERN_EINMALIG)
def test_geloeschte_nummer_gilt_als_vergeben(leute, tabelle):
    """Auch wenn die Zeile nur über ihre Person mitgeht (ON DELETE CASCADE)."""
    s, neu = leute
    a, b = sorted((neu("Mira"), neu("Zoe")))
    spalten = {"personen": "name, erstellt, geaendert", "zusammenfuehrungen": "ziel_id, quelle_id, am, wer, abbild",
               "vorschlaege": "person_a, person_b, grund, wer, am", "einordnungen": "art, person_id, wer, am",
               "akten": "art, person_id, fassung, text, wer, am", "person_hinweise": "person_id, text, am",
               "firma_aenderungen": "firma_id, art, vorher, nachher, wer, am", "nachschlagen": "person_id, am, name, firma, stand, wer",
               "linkedin_nachschlagen": "profil, am, name, firma, stand, wer"}[tabelle]
    werte = {"personen": ("x", "x", "x"), "zusammenfuehrungen": (b, a, "x", "ich", "{}"), "vorschlaege": (a, b, "probe", "ich", "x"),
             "einordnungen": ("notiz", b, "ich", "x"), "akten": ("person", b, 1, "x", "ich", "x"), "person_hinweise": (b, "x", "x"),
             "firma_aenderungen": (1, "bezug", "{}", "{}", "ich", "x"), "nachschlagen": (b, "x", "x", "", "laeuft", "ich"),
             "linkedin_nachschlagen": ("zoe-alt", "x", "x", "", "laeuft", "ich")}[tabelle]
    s.db.execute(f"INSERT INTO {tabelle} (id, {spalten}) VALUES (900, {', '.join('?' * len(werte))})", werte)
    assert s._nummer_neu(tabelle) == 901
    if tabelle in ("personen", "firma_aenderungen", "linkedin_nachschlagen"):
        s.db.execute(f"DELETE FROM {tabelle} WHERE id = 900")
    else:
        s.person_vergessen(b)
    assert not s.db.execute(f"SELECT 1 FROM {tabelle} WHERE id = 900").fetchone()
    assert s._nummer_neu(tabelle) == 901


def test_jedes_einfuegen_vergibt_die_nummer_selbst():
    """Wer in eine dieser Tabellen schreibt, ohne die Nummer zu nennen, bekäme von SQLite eine gelöschte zurück."""
    for datei in Path(speicher_modul.__file__).parent.glob("*.py"):
        text = datei.read_text(encoding="utf-8")
        for t in re.finditer(r"INTO (" + "|".join(NUMMERN_EINMALIG) + r")\b\s*(\([^)]*\)?)", text):
            assert t[2].startswith("(id,"), f"{datei.name}: {t[0]}"


def test_umstellung_sperrt_auch_was_frueher_geloescht_wurde(tmp_path, monkeypatch):
    """Stufe 77 kennt die Nummern, auf die der Bestand noch verweist, auch wenn es die Zeile nicht mehr gibt."""
    schema = speicher_modul.SCHEMA
    monkeypatch.setattr(speicher_modul, "SCHEMA", schema[:76])
    alt = speicher_modul.Speicher(str(tmp_path / "s.sqlite"))
    db = alt.db
    db.execute("INSERT INTO personen (id, name, erstellt, geaendert, ansprache_neu) VALUES (3, 'Mira', 'x', 'x', 0)")
    db.execute("INSERT INTO verlauf (am, wer, gegenstand, gegenstand_id, art) VALUES ('x', 'ich', 'vergessen', 7, 'vergessen')")
    db.execute("INSERT INTO verlauf (am, wer, gegenstand, gegenstand_id, art, angaben) VALUES ('x', 'ich', 'person', 3, 'umbenannt', ?)",
               (json.dumps({"alt": "A", "neu": "99"}),))
    db.execute("INSERT INTO person_hinweise (person_id, text, am, vorschlag, uebernommen) VALUES (3, 'x', 'x', '[]', ?)", (json.dumps(
        {"zusammenfuehrungen": [5], "firma": [11], "einordnungen": {"21": [20]}, "akten": {"31": None}, "paare": [[3, 7, [{"id": 41}]]], "seit_namen": [43, 6]}),))
    zeilen = [[tuple(z) for z in db.execute(f"SELECT * FROM {t}")] for t in NUMMERN_EINMALIG]
    alt.schliessen()
    monkeypatch.setattr(speicher_modul, "SCHEMA", schema)
    neu = speicher_modul.Speicher(str(tmp_path / "s.sqlite"))
    assert [[tuple(z) for z in neu.db.execute(f"SELECT * FROM {t}")] for t in NUMMERN_EINMALIG] == zeilen  # am Bestand ändert sich nichts
    assert {t: neu._nummer_neu(t) for t in NUMMERN_EINMALIG} == {
        "personen": 8, "zusammenfuehrungen": 7, "vorschlaege": 44, "einordnungen": 22, "akten": 32, "person_hinweise": 2, "firma_aenderungen": 12, "nachschlagen": 1, "linkedin_nachschlagen": 1}
    assert neu.db.execute("PRAGMA foreign_key_check").fetchall() == [] and neu.db.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    neu.schliessen()


@pytest.mark.parametrize("scheitert", [False, True])
def test_laufende_suche_trifft_nach_vergessen_niemand_anderen(leute, scheitert):
    """„Wer ist das?“ läuft noch, als die Person vergessen und jemand anderes nachgeschlagen wird: Dessen Zeile bleibt, wie sie ist."""
    s, neu = leute
    zoe, anna = neu("Zoe"), neu("Anna")
    quelle = "https://beispiel.example/zoe"

    def suche_anna(name, firma):
        raise Fehler("ohne_quelle")

    def suche_zoe(name, firma):
        s.person_vergessen(zoe)
        s._nachschlag_beginnen("nachschlagen", "person_id", anna, "Anna", "", "ich")
        return ({"firma": {"text": "Firma von Zoe", "quelle": quelle}}, [quelle]) if not scheitert else suche_anna(name, firma)
    with pytest.raises(Fehler):
        s.nachschlagen(zoe, "Zoe", "", suche_zoe)
    assert [tuple(z) for z in s.db.execute("SELECT person_id, stand, ergebnis FROM nachschlagen")] == [(anna, "laeuft", "")]
