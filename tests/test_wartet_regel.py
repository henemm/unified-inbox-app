"""Alle Listen nach derselben Regel wie die Marke „Braucht dich“ (Issue #754): Dienst und Oberfläche prüfen dieselben Fälle
(FAELLE aus test_oberflaeche_braucht_dich). Alle Daten sind erfunden (tests/beispiel.py).
"""
from datetime import datetime, timedelta, timezone

import pytest

from test_oberflaeche_braucht_dich import ALTER, FAELLE, vorbereiten, wartende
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


# ---- Altersgrenze der Frage-Regel (#754): dieselbe wie bei „wartet auf dich“ (`offen_tage`) ----------------------

def frage_vorbereiten(speicher, art, tage, einschaetzung) -> int:
    """Eine Unterhaltung, deren neueste Nachricht eine Frage an dich ist, `tage` Tage alt; `offen_tage` steht auf 10."""
    nummer = wartende(speicher)
    speicher.offen_tage = 10  # erst danach: die Beispielpost ist älter
    zeit = (datetime.now(timezone.utc) - timedelta(days=tage)).strftime("%Y-%m-%dT%H:%M:%SZ")
    neueste = speicher.db.execute("SELECT id FROM nachrichten WHERE unterhaltung_id = ? ORDER BY zeit DESC, id DESC LIMIT 1", (nummer,)).fetchone()[0]
    speicher.db.execute("UPDATE nachrichten SET zeit = ?, richtung = 'eingehend', text = ? WHERE id = ?", (zeit, "Kommst du am Freitag?", neueste))
    speicher.db.execute("UPDATE nachrichten SET zeit = '2000-01-01T00:00:00Z' WHERE unterhaltung_id = ? AND id <> ?", (nummer, neueste))
    speicher.db.execute("UPDATE unterhaltungen SET letzte_zeit = ?, art = ?, gruppe_ausgewaehlt = ? WHERE id = ?",
                        (zeit, art, 1 if art == "gruppe" else None, nummer))
    if einschaetzung:
        bewerten(speicher, nummer, einschaetzung)
    return nummer


@pytest.mark.parametrize("art", ["direkt", "gruppe"])
@pytest.mark.parametrize("fall,tage,einschaetzung,braucht", ALTER, ids=[f[0] for f in ALTER])
def test_alte_frage_ohne_bewertung_zaehlt_nicht(monat, art, fall, tage, einschaetzung, braucht):
    speicher, _ = monat
    nummer = frage_vorbereiten(speicher, art, tage, einschaetzung)
    ordnung = speicher.bereiche(anzahl=200)["ordnung"]
    ids = lambda liste: {u["id"] for u in liste}  # noqa: E731
    wo = {"eingang": nummer in ids(speicher.eingang(wartet=True, anzahl=200)["unterhaltungen"]),
          "offen": nummer in ids(speicher.wartet_auf_mich(anzahl=200)["unterhaltungen"]),
          "claude": nummer in ids(speicher.wartet_auf_mich(anzahl=200, fuer_claude=True)["unterhaltungen"]),
          "dringlichkeit": nummer in ids(ordnung["braucht_dich"]["unterhaltungen"])}
    if einschaetzung:
        wo.pop("claude")  # Claude sieht die eigene Bewertung in seinen Listen nicht anders als du: nur die übrigen prüfen
    assert wo == dict.fromkeys(wo, braucht), fall
    assert nummer in ids(ordnung["neueste"]["unterhaltungen"])  # bleibt in der Inbox sichtbar
    kurz = speicher.unterhaltung(nummer)["kurzfassung"]["regel"]  # daraus rechnet die Oberfläche, auch ohne Netz
    assert (kurz["marke"] == "frage") == (tage < 10), fall
