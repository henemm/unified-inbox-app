"""Abhaken für jede Unterhaltung (Issue #448): Rundschreiben, Werbung, eigene Antworten und Gruppen lassen sich abhaken; die
Unterhaltung steht danach im Bereich „Erledigt“ statt oben, bis eine neue Nachricht kommt. Alle Daten erfunden (tests/beispiel.py)."""
from test_eingangslauf import neue_nachricht, zeit
from test_personenverlauf import _faeden


def _ids(gruppe) -> list[int]:
    return [u["id"] for u in gruppe["unterhaltungen"]]


def test_ein_rundschreiben_laesst_sich_abhaken_und_steht_dann_unter_erledigt(monat):
    speicher, _ = monat
    r = _ids(speicher.bereiche(anzahl=200)["rundschreiben"])[0]
    h = speicher.handgriff("erledigt", r)
    b = speicher.bereiche(anzahl=200)
    assert r in _ids(b["erledigt"]) and r not in _ids(b["rundschreiben"]) and r not in _ids(b["ordnung"]["sammel"])
    assert r not in _ids(b["ordnung"]["neueste"])
    speicher.handgriff_zuruecknehmen(h["id"])  # Zurückholen
    b = speicher.bereiche(anzahl=200)
    assert r in _ids(b["rundschreiben"]) and r not in _ids(b["erledigt"])


def test_eine_neue_nachricht_holt_das_abgehakte_wieder_nach_oben(monat):
    speicher, nummern = monat
    f = _faeden(speicher)
    speicher.db.execute("UPDATE nachrichten SET aufgenommen = ?", (zeit(10),))
    zeile = speicher.verlauf_vertreter(f["linkedin"])
    speicher.handgriff("erledigt", zeile)
    assert zeile in _ids(speicher.bereiche(anzahl=200)["erledigt"])
    neue_nachricht(speicher, nummern, f["linkedin"], zeit(3))
    b = speicher.bereiche(anzahl=200)
    assert speicher.verlauf_vertreter(f["linkedin"]) not in _ids(b["erledigt"])


def test_claude_sieht_keine_trennung_nach_erledigt(monat):
    speicher, _ = monat
    r = _ids(speicher.bereiche(anzahl=200)["rundschreiben"])[0]
    speicher.handgriff("erledigt", r)
    assert speicher.bereiche(anzahl=200, fuer_claude=True)["erledigt"]["zahl"] == 0


def test_die_zahl_der_erledigten_zaehlt_alle(monat):
    speicher, _ = monat
    alle = _ids(speicher.bereiche(anzahl=200)["rundschreiben"])[:3]
    for r in alle:
        speicher.handgriff("erledigt", r)
    b = speicher.bereiche(anzahl=1)
    assert b["erledigt"]["zahl"] == len(alle) and len(b["erledigt"]["unterhaltungen"]) == 1
