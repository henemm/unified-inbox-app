"""Alle Listen nach derselben Regel wie die Marke „Braucht dich“ (Issue #754): Dienst und Oberfläche prüfen dieselben Fälle
(FAELLE aus test_oberflaeche_braucht_dich). Alle Daten sind erfunden (tests/beispiel.py).
"""
from datetime import datetime, timezone

import pytest

from test_oberflaeche_braucht_dich import FAELLE, vorbereiten
from test_oberflaeche_ordnung import bewerten


def jetzt() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def wartet_ueberall(speicher, nummer) -> dict:
    """Wo die Unterhaltung als „wartet auf dich“ steht, je Liste wahr oder falsch."""
    person = next(b["person"]["id"] for b in speicher.unterhaltung(nummer)["beteiligte"] if not b["eigen"] and b["person"])
    ordnung = speicher.bereiche(anzahl=200)["ordnung"]
    ids = lambda liste: nummer in {u["id"] for u in liste}  # noqa: E731
    return {"eingang": ids(speicher.eingang(wartet=True, anzahl=200)["unterhaltungen"]),
            "offen": ids(speicher.wartet_auf_mich(anzahl=200)["unterhaltungen"]),
            "person": ids(speicher.wartet_auf_mich(anzahl=200, person=person)["unterhaltungen"]),
            "nummern": nummer in speicher.nummern_der_person(person)["offen"]["wartet_auf_mich"],
            "claude": ids(speicher.wartet_auf_mich(anzahl=200, fuer_claude=True)["unterhaltungen"]),
            "heute": speicher.heute()["wartet_auf_mich"]["anzahl"],
            "dringlichkeit": ids(ordnung["braucht_dich"]["unterhaltungen"])}


@pytest.mark.parametrize("fall,einschaetzung,am_zug,veraltet,braucht", FAELLE, ids=[f[0] for f in FAELLE])
def test_jede_liste_folgt_der_marke(monat, fall, einschaetzung, am_zug, veraltet, braucht):
    speicher, _ = monat
    nummer = vorbereiten(speicher, einschaetzung, am_zug, veraltet)
    wo = wartet_ueberall(speicher, nummer)
    assert wo.pop("heute") == len(speicher.wartet_auf_mich(anzahl=200)["unterhaltungen"])
    assert wo == dict.fromkeys(wo, braucht), fall
    assert any(u["id"] == nummer for u in speicher.bereiche(anzahl=200)["ordnung"]["neueste"]["unterhaltungen"])  # bleibt sichtbar


def test_abgehakt_und_spaeter_warten_nicht(monat):
    speicher, _ = monat
    nummer = vorbereiten(speicher, "wartet_auf_dich", None, False)
    speicher.handgriff("erledigt", nummer)
    assert not any(v for k, v in wartet_ueberall(speicher, nummer).items() if k != "heute")


def test_am_zug_du_zaehlt_auch_wenn_du_zuletzt_geschrieben_hast(monat):
    """Die Marke sieht auf die Bewertung, nicht auf die Richtung der letzten Nachricht: Die Listen ebenso."""
    speicher, _ = monat
    ausgehend = {u["id"] for u in speicher.unterhaltungen(anzahl=200, art="direkt")["unterhaltungen"]
                 if u["letzte"]["richtung"] == "ausgehend" and u["gegenueber"] and u["gegenueber"]["person"]}
    ausgehend &= {u["id"] for u in speicher.unterhaltungen(anzahl=200, fuer_claude=True)["unterhaltungen"]}
    nummer = next(u["id"] for u in speicher.bereiche(anzahl=200)["ordnung"]["neueste"]["unterhaltungen"] if u["id"] in ausgehend)
    bewerten(speicher, nummer, "wartet_auf_dich")
    assert nummer in {u["id"] for u in speicher.wartet_auf_mich(anzahl=200)["unterhaltungen"]}


def test_direktnachricht_auf_linkedin_bleibt_ruhig(monat):
    """#749: Hält Claude sie für eine Meldung, steht sie in keiner Liste, auch wenn sie nach fester Regel wartet."""
    speicher, _ = monat
    nummer = vorbereiten(speicher, None, None, False)
    speicher.db.execute("UPDATE konten SET kanal = 'linkedin' WHERE id = (SELECT konto_id FROM unterhaltungen WHERE id = ?)", (nummer,))
    bewerten(speicher, nummer, "meldung_braucht_dich")
    wo = wartet_ueberall(speicher, nummer)
    wo.pop("heute")
    assert not any(wo.values())
