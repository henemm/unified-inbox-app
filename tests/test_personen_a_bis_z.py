"""Die Personenliste steht von A bis Z (#652, Teil von #639). Alle Daten sind erfunden."""
from inbox import regeln


def _namen(speicher):
    return [p["name"] for p in speicher.personen_liste()]


def test_personen_von_a_bis_z_deutsche_ordnung(speicher):
    for name in ["Zora Lindt", "Ärztin Berta Nord", "Dr. Helene Voss", "Anna Wind", "ödön Falk", "Charlie Rau", "Straße Ost", "Sven Ost"]:
        speicher.person_anlegen({"name": name})
    # Ä wie A, Ö wie O, ß wie ss, Titel zählen mit („Dr.“ unter D), Groß und Klein egal.
    assert _namen(speicher) == ["Anna Wind", "Ärztin Berta Nord", "Charlie Rau", "Dr. Helene Voss", "ödön Falk",
                                "Straße Ost", "Sven Ost", "Zora Lindt"]


def test_letzter_kontakt_aendert_die_ordnung_nicht(monat):
    speicher, _ = monat
    liste = speicher.personen_liste()
    assert any(p["letzter"] for p in liste) and any(not p["letzter"] for p in liste) or len(liste) > 3
    assert [p["name"] for p in liste] == sorted((p["name"] for p in liste), key=regeln.name_ordnung)


def test_gleiche_namen_stehen_stabil(speicher):
    for name in ["Eva Gleich", "eva gleich", "Eva Gleich"]:
        speicher.person_anlegen({"name": name})
    erste = [p["id"] for p in speicher.personen_liste()]
    assert len(set(erste)) == 3 and erste == [p["id"] for p in speicher.personen_liste()]
