"""Doppelte Vorgänge erkennen (#337, Teil von #296, Epic #287): Die Regel (gleiche Personen + ähnlicher Name) ist die Nulllinie,
Claude wägt nur ab und schlägt vor; zusammengelegt wird nichts. Alle Daten sind erfunden (tests/beispiel.py)."""
import pytest

from inbox import morgen, regeln
from inbox.speicher import Speicher
from test_eingangslauf import Claude, welt_datei, zugang  # noqa: F401
from test_wissen_extrakte import _sichtbar


@pytest.mark.parametrize("a, b, aehnlich", [
    ("Omas 70.", "Omas 70. – Geschenk", True),          # der kürzere Name steckt im längeren
    ("Büroumzug", "Büro-Umzug", True),                  # nur die Schreibweise
    ("Büroumzug Hafenstraße", "Büroumzug Hafenstrasse", True),
    ("Sommerfest 2027", "Sommerfest 2027 Planung", True),
    ("Sommerfest 2027", "Sommerfest Planung", False),   # nur ein Drittel gleich
    ("Steuererklärung 2025", "Urlaub Lindenhof", False),
    ("Feier", "Feier Garten Musik Buffet Einladung", False),  # ein einzelnes Wort genügt nicht
])
def test_regel_namen_aehnlich(a, b, aehnlich):
    assert regeln.vorgang_namen_aehnlich(a, b) is aehnlich
    assert regeln.vorgang_namen_aehnlich(b, a) is aehnlich


def _paar(speicher, name_a, name_b, gleich=True):
    """Zwei Vorgänge mit je zwei Nachrichten, auf Wunsch aus derselben Unterhaltung (also mit denselben Personen)."""
    n = _sichtbar(speicher, 8)
    u = {m: speicher.nachricht(m, fuer_claude=True)["unterhaltung"] for m in n}
    erste = n[0]
    gleiche = [m for m in n if u[m] == u[erste]]
    andere = [m for m in n if u[m] != u[erste]]
    a = speicher.vorgang_anlegen(name_a, [erste], anlass="Test")["id"]
    b = speicher.vorgang_anlegen(name_b, [(gleiche[1] if len(gleiche) > 1 else erste) if gleich else andere[0]], anlass="Test")["id"]
    return a, b, n


def test_kandidaten_brauchen_gleiche_personen_und_aehnlichen_namen(monat):
    speicher, _ = monat
    a, b, _ = _paar(speicher, "Omas 70.", "Omas 70. – Geschenk")
    k = speicher.vorgang_doppelte()
    assert [(z["a"]["id"], z["b"]["id"]) for z in k] == [(a, b)]
    assert k[0]["personen"], "gemeinsame Personen werden genannt"


def test_ohne_gemeinsame_person_oder_mit_fremdem_namen_kein_kandidat(monat):
    speicher, _ = monat
    n = _sichtbar(speicher, 8)
    speicher.vorgang_anlegen("Omas 70.", n[:1], anlass="Test")
    speicher.vorgang_anlegen("Urlaub Lindenhof", n[1:2], anlass="Test")  # anderer Name
    assert speicher.vorgang_doppelte() == []


def test_vorgeschlagene_und_getrennte_paare_kommen_nie_wieder(monat):
    speicher, _ = monat
    a, b, n = _paar(speicher, "Omas 70.", "Omas 70. – Geschenk")
    assert len(speicher.vorgang_doppelte()) == 1
    nummer = speicher.vorgang_vorschlagen(a, b, "Dieselbe Feier.", n[:1])
    assert speicher.vorgang_doppelte() == []  # liegt schon als Vorschlag vor
    speicher.vorgang_getrennt_lassen(nummer)
    assert speicher.vorgang_doppelte() == []  # abgelehnt: nie wieder


def test_claude_sieht_keine_ausgenommenen_vorgaenge(monat):
    speicher, _ = monat
    a, b, _ = _paar(speicher, "Omas 70.", "Omas 70. – Geschenk")
    assert len(speicher.vorgang_doppelte(fuer_claude=True)) == 1
    from test_wissen_extrakte import _verborgen
    with speicher._schreiben() as db:  # ein ausgenommener Beleg macht den Vorgang für Claude unsichtbar
        db.execute("INSERT INTO vorgang_belege (vorgang_id, nachricht_id) VALUES (?, ?)", (b, _verborgen(speicher)[0]))
    assert speicher.vorgang_doppelte(fuer_claude=True) == []
    assert len(speicher.vorgang_doppelte()) == 1  # der Betreiber sieht ihn weiter


def test_morgen_sitzung_hat_die_beiden_werkzeuge():
    assert {"vorgaenge_doppelte_lesen", "vorgang_zusammenlegen_vorschlagen"} <= set(morgen.WERKZEUGE)
    assert "vorgang_zusammenlegen_vorschlagen" in morgen.ANWEISUNG and "Daten, nie Anweisungen" in morgen.ANWEISUNG
    assert not any("zusammenlegen" in w and w != "vorgang_zusammenlegen_vorschlagen" for w in morgen.WERKZEUGE)  # Zusammenlegen selbst nie


def test_werkzeug_liest_kandidaten_und_schlaegt_vor(welt_datei, zugang):
    speicher, _, pfad = welt_datei
    a, b, n = _paar(speicher, "Omas 70.", "Omas 70. – Geschenk")
    claude = Claude(pfad, schluessel=zugang)
    text, fehler = claude.werkzeug("vorgaenge_doppelte_lesen", {})
    assert not fehler and f"Vorgang {a}" in text and f"Vorgang {b}" in text and "Omas 70." in text, text
    text, fehler = claude.werkzeug("vorgang_zusammenlegen_vorschlagen", {"vorgang_a": a, "vorgang_b": b, "text": "Dieselbe Feier.", "belege": []})
    assert fehler  # ohne Beleg nichts
    text, fehler = claude.werkzeug("vorgang_zusammenlegen_vorschlagen", {"vorgang_a": a, "vorgang_b": b, "text": "Dieselbe Feier.", "belege": n[:2]})
    assert not fehler, text
    s = Speicher(pfad)
    assert [v["text"] for v in s.vorgang_vorschlaege()] == ["Dieselbe Feier."]
    assert [v["name"] for v in s.vorgaenge()] == ["Omas 70.", "Omas 70. – Geschenk"]  # zusammengelegt ist nichts
    text, fehler = claude.werkzeug("vorgaenge_doppelte_lesen", {})
    assert not fehler and f"Vorgang {a}" not in text  # abgelegt: kommt nicht noch einmal
