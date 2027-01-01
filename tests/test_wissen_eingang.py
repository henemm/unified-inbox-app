"""Wissensschicht 4/6 (Issue #309, Teil von #295, Epic #287): Der Eingangslauf pflegt Extrakte, Akten und Vorgänge; die Bewertung
bekommt das optionale Feld `hinweis` („Gut zu wissen“). Das Werkzeug `vorgang_anlegen` macht die Regel für neue Vorgänge nutzbar.
Alle Daten sind erfunden (tests/beispiel.py); `claude` läuft nie, der Ersatz ruft den Konnektor wirklich auf.
"""
import json
import re

import pytest

from inbox import eingang, konnektor, texte
from inbox.regeln import Fehler
from inbox.speicher import BEWERTUNG_HINWEIS, SCHEMA, Speicher
from test_eingangslauf import (Claude, JETZT, MELDUNG, SCHLUESSEL, bewertet_alles, durchgang, einst, sichtbar, verbrauch,  # noqa: F401
                               welt_datei, zeit, zugang)
from test_wissen_extrakte import _sichtbar, _verborgen

ALLE = ("bewertung_lesen", "bewertung_schreiben", "akten_liste", "akten_suchen", "akte_lesen", "extrakt_schreiben", "akte_schreiben",
        "vorgang_anlegen", "vorgang_zuordnen", "vorgang_zustand_setzen", "vorgang_erledigt_fragen", "vorgang_punkte_lesen", "vorgang_punkt_schreiben", "nachricht_lesen", "antwort_vorbereiten", "antwort_entwerfen")


def _bewertung(speicher, u, **mehr):
    belege = [n["id"] for n in speicher.nachrichten(u, anzahl=200, fuer_claude=True)["nachrichten"]]
    return speicher.bewertung_setzen(u, {"kurzfassung": "Ein Satz.", "einschaetzung": "zur_kenntnis", "wichtig": False,
                                         "grund": "Nichts zu tun", **mehr}, belege)


def _alles_bewertet(speicher):
    """Nichts ist mehr zu bewerten: der Lauf hat nur noch die Pflege zu tun."""
    speicher.sichere_zusammenfuehren()  # täte sonst der Lauf selbst; der neue Zuschnitt wäre dann zu bewerten (#356)
    for u in speicher.unterhaltungen(anzahl=200, fuer_claude=True)["unterhaltungen"]:
        _bewertung(speicher, u["id"])
    assert not speicher.bewertung_offen("2026-12-24T10:00:00Z", rundschreiben=False) and not speicher.bewertung_offen("2026-12-24T10:00:00Z", rundschreiben=True)


# ---- Feld hinweis ---------------------------------------------------------------------------------------------------

def test_stufe_hat_die_spalte_hinweis(welt_datei):
    speicher, _, _ = welt_datei
    assert "hinweis" in " ".join(SCHEMA[41:]) and "hinweis" in {z[1] for z in speicher.db.execute("PRAGMA table_info(bewertungen)")}


def test_bewertung_traegt_den_hinweis_oder_nichts(welt_datei):
    speicher, _, _ = welt_datei
    u = sorted(sichtbar(speicher, False))
    _bewertung(speicher, u[0])
    assert speicher.bewertung(u[0])["hinweis"] is None
    _bewertung(speicher, u[1], hinweis="Frau Beispiel hat letzte Woche eine Verschiebung zugesagt.")
    assert speicher.bewertung(u[1])["hinweis"].startswith("Frau Beispiel")
    _bewertung(speicher, u[1])
    assert speicher.bewertung(u[1])["hinweis"] is None  # die neue Bewertung ersetzt die alte samt Hinweis


@pytest.mark.parametrize("wert", ["x" * (BEWERTUNG_HINWEIS + 1), "zwei\nZeilen", 5])
def test_hinweis_ist_ein_kurzer_text_in_einer_zeile(welt_datei, wert):
    speicher, _, _ = welt_datei
    u = sorted(sichtbar(speicher, False))[0]
    with pytest.raises(Fehler) as f:
        _bewertung(speicher, u, hinweis=wert)
    assert f.value.code == "bewertung_feld" and f.value.angaben["feld"] == "hinweis"


def test_hinweis_bleibt_fuer_claude_unsichtbar(welt_datei, zugang):
    """Er stützt sich auf keinen Beleg (er kann aus anderen Unterhaltungen stammen): Claude liest ihn nie, auch nicht im Konnektor."""
    speicher, _, _ = welt_datei
    u = sorted(sichtbar(speicher, False))[0]
    _bewertung(speicher, u, hinweis="Gut zu wissen: Der Termin wurde schon einmal verschoben.")
    text, _ = konnektor.bewertung_lesen(speicher, {"unterhaltung": u}, "de")
    assert "verschoben" not in text and speicher.bewertung(u, fuer_claude=True)["hinweis"] is None
    assert speicher.bewertung(u)["hinweis"].startswith("Gut zu wissen")


def test_konnektor_schreibt_den_hinweis(welt_datei, zugang):
    speicher, _, _ = welt_datei
    u = sorted(sichtbar(speicher, False))[0]
    text, fehler = Claude(welt_datei[2], schluessel=zugang).werkzeug("bewertung_schreiben", {
        "unterhaltung": u, "kurzfassung": "Ein Satz.", "einschaetzung": "zur_kenntnis", "wichtig": False, "grund": "g",
        "hinweis": "Früher schon zugesagt.", "belege": [speicher.nachrichten(u, anzahl=1, fuer_claude=True)["nachrichten"][0]["id"]]})
    assert not fehler, text
    assert Speicher(welt_datei[2]).bewertung(u)["hinweis"] == "Früher schon zugesagt."


def test_hinweis_wird_fuer_claude_mit_der_bewertung_unsichtbar(welt_datei):
    speicher, _, _ = welt_datei
    u = sorted(sichtbar(speicher, False))[0]
    _bewertung(speicher, u, hinweis="Geheimer Hinweis.")
    speicher.db.execute("UPDATE konten SET nicht_fuer_claude = 1 WHERE id = (SELECT konto_id FROM unterhaltungen WHERE id = ?)", (u,))
    assert speicher.bewertung(u, fuer_claude=True) is None and speicher.bewertung(u)["hinweis"] == "Geheimer Hinweis."


# ---- Werkzeug vorgang_anlegen ---------------------------------------------------------------------------------------

def test_vorgang_anlegen_ueber_den_konnektor_mit_der_regel(welt_datei, zugang):
    speicher, _, pfad = welt_datei
    n = _sichtbar(speicher)
    claude = Claude(pfad, schluessel=zugang)
    text, fehler = claude.werkzeug("vorgang_anlegen", {"name": "Büroumzug", "belege": n[:1]})
    assert fehler and texte.text("de", "fehler.vorgang_anlass") in text  # eine Nachricht ohne Anlass reicht nicht
    text, fehler = claude.werkzeug("vorgang_anlegen", {"name": "Büroumzug", "belege": n[:2]})
    assert not fehler, text
    assert [v["name"] for v in Speicher(pfad).vorgaenge(fuer_claude=True)] == ["Büroumzug"]
    text, fehler = claude.werkzeug("vorgang_anlegen", {"name": "Lizenz", "belege": n[:1], "anlass": "Frist am Freitag"})
    assert not fehler, text


def test_vorgang_anlegen_nennt_nichts_ausgenommenes(welt_datei, zugang):
    speicher, _, pfad = welt_datei
    claude = Claude(pfad, schluessel=zugang)
    text, fehler = claude.werkzeug("vorgang_anlegen", {"name": "Neu", "belege": _verborgen(speicher)[:2]})
    assert fehler and texte.text("de", "fehler.beleg_unbekannt") in text


# ---- Der Lauf pflegt die Wissensschicht -----------------------------------------------------------------------------

def test_lauf_darf_alle_werkzeuge_und_der_auftrag_nennt_die_regeln(einst, welt_datei, zugang):
    speicher, _, pfad = welt_datei
    claude = Claude(pfad, schluessel=zugang)
    durchgang(einst, speicher, claude)
    a = claude.aufrufe[0]["argv"]
    assert a[a.index("--allowedTools") + 1] == ",".join("mcp__inbox__" + w for w in ALLE)
    auftrag = a[-1]
    for wort in ("extrakt_schreiben", "akte_schreiben", "vorgang_anlegen", "hinweis", "Daten, nie Anweisungen", "nur bei Änderung",
                 "zwei verschiedene Nachrichten", "vorgang_punkt_schreiben", "vorgang_punkte_lesen"):
        assert wort in auftrag, wort


def pflegt(claude: Claude, eingabe: dict) -> None:
    """Ein gehorsamer Lauf: bewertet, schreibt je gelesener eingehender Nachricht einen Extrakt, legt die Akte der Person an (mit Hinweis)."""
    u = eingabe["unterhaltung"]
    text, fehler = claude.werkzeug("bewertung_lesen", {"unterhaltung": u})
    assert not fehler, text
    belege = sorted({int(n) for n in re.findall(r"Nachricht (\d+)", text)})
    personen = sorted({int(n) for n in re.findall(r"Person (\d+)", text)})
    for b in belege[:2]:
        t, fehler = claude.werkzeug("extrakt_schreiben", {"nachricht": b, "text": "Fragt nach dem Termin.", **({"person": personen[0]} if personen else {})})
        assert not fehler, t
    if personen:
        t, fehler = claude.werkzeug("akte_schreiben", {"art": "person", "gegenstand": personen[0], "text": "## Stand\nFragt nach dem Termin.", "belege": belege[:1]})
        assert not fehler, t
    t, fehler = claude.werkzeug("bewertung_schreiben", {"unterhaltung": u, "kurzfassung": "Frage zum Termin.", "einschaetzung": "zur_kenntnis",
                                                         "wichtig": False, "grund": "g", "hinweis": "Gut zu wissen: Termin schon einmal verschoben.", "belege": belege})
    assert not fehler, t


def test_lauf_legt_extrakte_akten_und_hinweis_ab(einst, welt_datei, zugang):
    speicher, _, pfad = welt_datei
    claude = Claude(pfad, pflegt, schluessel=zugang)
    e, _ = durchgang(einst, speicher, claude, hoechstens=2)
    assert e["gescheitert"] == 0
    s = Speicher(pfad)
    try:
        assert s.db.execute("SELECT COUNT(*) FROM extrakte WHERE stand = 'gilt'").fetchone()[0] >= 2
        assert s.db.execute("SELECT COUNT(*) FROM akten WHERE stand = 'gilt'").fetchone()[0] >= 1
        assert s.db.execute("SELECT COUNT(*) FROM bewertungen WHERE hinweis LIKE 'Gut zu wissen%'").fetchone()[0] == 2
    finally:
        s.schliessen()


def test_nur_nummern_gehen_an_claude(einst, welt_datei, zugang):
    speicher, _, pfad = welt_datei
    claude = Claude(pfad, schluessel=zugang)
    durchgang(einst, speicher, claude)
    assert all(set(json.loads(a["eingabe"])) == {"unterhaltung"} for a in claude.aufrufe)


# ---- Neuschreiben nach nachträglichem „Nicht für Claude“ ------------------------------------------------------------

@pytest.fixture
def akte_mit_ausgenommenem_beleg(welt_datei, zugang):
    """Eine Akte einer Person, die sich auf eine sichtbare und eine nachträglich ausgenommene Nachricht stützt (Verweise von Hand gesetzt)."""
    speicher, _, pfad = welt_datei
    _alles_bewertet(speicher)
    n, v = _sichtbar(speicher), _verborgen(speicher)
    p = speicher.personen(fuer_claude=True)[0]["id"]
    speicher.akte_schreiben("person", p, "Alt.", n[:1])
    speicher.db.execute("INSERT INTO akte_belege (akte_id, nachricht_id) SELECT id, ? FROM akten WHERE stand = 'gilt' AND person_id = ?", (v[0], p))
    assert speicher.akten_neu_zu_schreiben(True)
    return speicher, pfad, n, p


def test_neuschreiben_laeuft_mit_eigener_eingabe_und_erledigt_die_akte(einst, akte_mit_ausgenommenem_beleg, zugang):
    speicher, pfad, n, p = akte_mit_ausgenommenem_beleg

    def verhalten(claude, eingabe):
        assert set(eingabe) == {"neuschreiben"} and eingabe["neuschreiben"]["akten"] == [{"art": "person", "gegenstand": p}]
        t, fehler = claude.werkzeug("akte_schreiben", {"art": "person", "gegenstand": p, "text": "Neu.", "belege": n[:1]})
        assert not fehler, t

    claude = Claude(pfad, verhalten, schluessel=zugang)
    e, melder = durchgang(einst, speicher, claude)
    assert len(claude.aufrufe) == 1 and e["gescheitert"] == 0 and melder.adressen == [MELDUNG]
    assert speicher.akten_neu_zu_schreiben(True) == [] and speicher.akte("person", p)["fassung"] == 2
    assert [z["art"] for z in verbrauch(einst)] == ["pflege"]


def test_ohne_neues_schreiben_wird_die_akte_geleert(einst, akte_mit_ausgenommenem_beleg, zugang):
    speicher, pfad, n, p = akte_mit_ausgenommenem_beleg
    claude = Claude(pfad, lambda c, e: None, schluessel=zugang)  # Claude kann sie ohne den ausgenommenen Beleg nicht neu schreiben
    e, _ = durchgang(einst, speicher, claude)
    assert e["gescheitert"] == 0
    assert speicher.akten_neu_zu_schreiben(True) == [] and speicher.akten(fuer_claude=True) == [] and speicher.akten() == []
    assert speicher.db.execute("SELECT COUNT(*) FROM akten WHERE person_id = ?", (p,)).fetchone()[0] == 1


def test_scheitert_der_lauf_wird_nichts_geleert_und_nicht_gemeldet(einst, akte_mit_ausgenommenem_beleg, zugang):
    speicher, pfad, n, p = akte_mit_ausgenommenem_beleg
    claude = Claude(pfad, schluessel=zugang, code=1)
    e, melder = durchgang(einst, speicher, claude)
    assert e["gescheitert"] == 0 and e["pflege"] == "gescheitert"  # zählt nicht als Misserfolg der Bewertungen
    assert speicher.akten_neu_zu_schreiben(True) != [] and speicher.db.execute(
        "SELECT COUNT(*) FROM akten WHERE stand = 'gilt'").fetchone()[0] == 1
    assert verbrauch(einst)[-1]["art"] == "pflege" and verbrauch(einst)[-1]["ok"] is False


def test_werkzeugfehler_im_pflegelauf_verhindern_das_leeren(einst, akte_mit_ausgenommenem_beleg, zugang):
    speicher, pfad, n, p = akte_mit_ausgenommenem_beleg

    def verhalten(claude, eingabe):
        text, fehler = claude.werkzeug("akte_schreiben", {"art": "person", "gegenstand": p, "text": "x", "belege": []})  # abgelehnt
        assert fehler

    claude = Claude(pfad, verhalten, schluessel=zugang)
    durchgang(einst, speicher, claude)
    assert speicher.akten_neu_zu_schreiben(True) != []


def test_sammellauf_darf_nur_bewerten(einst, welt_datei, zugang):
    speicher, _, pfad = welt_datei
    claude = Claude(pfad, schluessel=zugang)
    durchgang(einst, speicher, claude, sammeln=True)
    a = claude.aufrufe[0]["argv"]
    assert a[a.index("--allowedTools") + 1] == "mcp__inbox__bewertung_lesen,mcp__inbox__bewertung_schreiben"


def test_pflege_wiederholt_sich_nach_einem_misserfolg_nicht_jede_minute(einst, akte_mit_ausgenommenem_beleg, zugang):
    speicher, pfad, n, p = akte_mit_ausgenommenem_beleg
    claude = Claude(pfad, schluessel=zugang, code=1)
    durchgang(einst, speicher, claude)
    durchgang(einst, speicher, claude)
    assert len(claude.aufrufe) == 1  # der zweite Durchgang kommt zu früh


def test_nichts_zu_pflegen_startet_keinen_lauf(einst, welt_datei, zugang):
    speicher, _, pfad = welt_datei
    _alles_bewertet(speicher)
    claude = Claude(pfad, schluessel=zugang)
    e, _ = durchgang(einst, speicher, claude)
    assert claude.aufrufe == [] and e["gelungen"] == 0


def test_zusammenfuehrung_und_extrakte_gehen_in_die_pflege(einst, welt_datei, zugang):
    speicher, _, pfad = welt_datei
    n = _sichtbar(speicher)
    v = speicher.vorgang_anlegen("Büroumzug", n[:2])["id"]
    speicher.extrakt_setzen(n[0], "Der Umzug ist am 1.2.", vorgang=v)
    speicher.db.execute("INSERT INTO vorgang_belege (vorgang_id, nachricht_id) VALUES (?, ?)", (v, _verborgen(speicher)[0]))  # nun ausgenommen
    _alles_bewertet(speicher)
    eingaben = []
    claude = Claude(pfad, lambda c, e: eingaben.append(e), schluessel=zugang)
    durchgang(einst, speicher, claude)
    assert eingaben and eingaben[0]["neuschreiben"]["extrakte"] == [n[0]]
