"""Eingang, Heute und Zählungen je Verlauf (#382, Teil 4 von #356): eine Zeile je Person statt je Unterhaltung, der Kanal der
neuesten Nachricht gibt die Kachel, „Wartet auf dich“ entscheidet die neueste zählende Nachricht des ganzen Verlaufs, und die
Handgriffe an der Zeile gelten für jede Unterhaltung des Verlaufs.

Alle Daten sind erfunden (Beispielmonat, tests/beispiel.py): Jonas Albrecht schreibt dort erst auf LinkedIn, dann per E-Mail
(Mehmet Yilmaz in Kopie), dann per WhatsApp; das Protokoll geht danach per Mail an ihn.
"""
from datetime import datetime, timedelta, timezone

import pytest

from inbox.regeln import Fehler

from test_eingangslauf import JETZT_S, neue_nachricht, zeit
from test_personenverlauf import _faeden

BEREICHE = ("wartet", "persoenlich_neu", "rundschreiben", "spaeter", "erledigt")


@pytest.fixture
def jonas(monat):
    speicher, nummern = monat
    speicher.db.execute("UPDATE nachrichten SET aufgenommen = ?", (zeit(10),))
    return speicher, nummern, _faeden(speicher)


def _zeilen(speicher, **filter_) -> list[int]:
    """Alle Unterhaltungen, die der Eingang in Bereichen und in der Ordnung als Zeile zeigt."""
    b = speicher.bereiche(anzahl=200, jetzt=JETZT_S, **filter_)
    zeilen = [u["id"] for name in BEREICHE for u in b[name]["unterhaltungen"]]
    zeilen += [u["id"] for u in b["meldungen"]["braucht_dich"] + b["meldungen"]["nichts_zu_tun"]]
    return zeilen


def _wartet(speicher, **filter_) -> list[int]:
    return [u["id"] for u in speicher.wartet_auf_mich(anzahl=200, jetzt=JETZT_S, **filter_)["unterhaltungen"]]


# ---- Eine Zeile je Verlauf --------------------------------------------------------------------------------------------

def test_der_eingang_zeigt_einen_verlauf_als_eine_zeile_mit_dem_kanal_der_neuesten_nachricht(jonas):
    speicher, _, f = jonas
    neueste = max(speicher.personenverlauf_nachrichten(f["whatsapp"], anzahl=200)["nachrichten"], key=lambda n: (n["zeit"], n["id"]))
    zeile = speicher.verlauf_vertreter(f["linkedin"])
    assert zeile == neueste["unterhaltung"] == f["protokoll"]
    assert {speicher.verlauf_vertreter(u) for u in f.values()} == {zeile}
    liste = _zeilen(speicher)
    assert [u for u in liste if u in f.values()] == [zeile]
    assert len(liste) == len(set(liste))
    eingang = speicher.eingang(anzahl=200, jetzt=JETZT_S)["unterhaltungen"]
    assert [u["id"] for u in eingang if u["id"] in f.values()] == [zeile]
    kachel = next(u for u in eingang if u["id"] == zeile)
    assert kachel["konto"]["kanal"] == "mail" and kachel["konto"]["bezeichnung"] == "Mail Büro"  # Kanal der neuesten Nachricht
    # Die Ordnung und „Neueste zuerst“ führen sie ebenfalls einmal.
    ordnung = speicher.bereiche(anzahl=200, jetzt=JETZT_S)["ordnung"]
    nummern = [u["id"] for name in ordnung for u in ordnung[name]["unterhaltungen"]]
    assert [u for u in nummern if u in f.values()] == [zeile, zeile]  # einmal in der Gruppe, einmal in „neueste“


def test_gruppen_und_unterhaltungen_ohne_person_bleiben_eigene_zeilen(jonas):
    speicher, nummern, _ = jonas
    eigene = [u["id"] for u in speicher.unterhaltungen(anzahl=200)["unterhaltungen"] if u["art"] != "direkt"]
    assert eigene and all(speicher.verlauf_vertreter(u) == u for u in eigene)
    zeilen = set(_zeilen(speicher))
    assert set(eigene) <= zeilen


def test_blaettern_im_eingang_verliert_keine_zeile_und_zeigt_keine_doppelt(jonas):
    speicher, _, _ = jonas
    alle = [u["id"] for u in speicher.eingang(anzahl=200, jetzt=JETZT_S)["unterhaltungen"]]
    gesammelt, marke = [], None
    while True:
        abschnitt = speicher.eingang(vor=marke, anzahl=3, jetzt=JETZT_S)
        assert len(abschnitt["unterhaltungen"]) <= 3
        gesammelt += [u["id"] for u in abschnitt["unterhaltungen"]]
        marke = abschnitt["weiter"]
        if marke is None:
            break
    assert gesammelt == alle and len(set(alle)) == len(alle)
    # Jede Unterhaltung ist entweder Zeile oder gehört zu einer Zeile.
    for u in speicher.unterhaltungen(anzahl=200)["unterhaltungen"]:
        assert speicher.verlauf_vertreter(u["id"]) in alle


# ---- Wartet auf dich: der ganze Verlauf entscheidet ----------------------------------------------------------------------

def test_zusage_per_whatsapp_erfuellt_per_mail_wartet_nicht_mehr(jonas):
    """Im Beispielmonat steht im WhatsApp-Chat „Protokoll per Mail schicken“; es ging am 13. Nov. per Mail raus."""
    speicher, _, f = jonas
    for liste in (_wartet(speicher), _wartet(speicher, fuer_claude=True)):
        assert not set(f.values()) & set(liste)
    assert not set(f.values()) & {u["id"] for u in speicher.heute(jetzt=JETZT_S)["wartet_auf_mich"]["unterhaltungen"]}
    zeile = speicher.verlauf_vertreter(f["whatsapp"])
    assert next(u for u in speicher.eingang(anzahl=200, jetzt=JETZT_S)["unterhaltungen"] if u["id"] == zeile)["wartet_auf_dich"] is False


def test_eine_neue_nachricht_in_einem_kanal_macht_den_verlauf_zu_einer_wartenden_zeile(jonas):
    speicher, nummern, f = jonas
    neue_nachricht(speicher, nummern, f["linkedin"], zeit(5))
    zeile = speicher.verlauf_vertreter(f["whatsapp"])
    assert zeile == f["linkedin"]  # die Unterhaltung mit der neuesten Nachricht vertritt den Verlauf
    for liste in (_wartet(speicher), _wartet(speicher, fuer_claude=True)):
        assert [u for u in liste if u in f.values()] == [zeile]
    heute = speicher.heute(jetzt=JETZT_S)["wartet_auf_mich"]
    assert [u["id"] for u in heute["unterhaltungen"] if u["id"] in f.values()] == [zeile]
    b = speicher.bereiche(anzahl=200, jetzt=JETZT_S)
    assert [u["id"] for u in b["wartet"]["unterhaltungen"] if u["id"] in f.values()] == [zeile]
    assert b["wartet"]["zahl"] == len(b["wartet"]["unterhaltungen"]) and heute["anzahl"] == len(_wartet(speicher))


def test_zaehlungen_zaehlen_den_verlauf_einmal(jonas):
    """Zwei wartende Nachrichten in zwei Unterhaltungen derselben Person sind ein Verlauf und zählen einmal."""
    speicher, nummern, f = jonas
    vorher = speicher.bereiche(anzahl=200, jetzt=JETZT_S)["wartet"]["zahl"]
    heute_vorher = speicher.heute(jetzt=JETZT_S)["wartet_auf_mich"]["anzahl"]
    neue_nachricht(speicher, nummern, f["linkedin"], zeit(5))
    neue_nachricht(speicher, nummern, f["whatsapp"], zeit(4))
    assert speicher.bereiche(anzahl=200, jetzt=JETZT_S)["wartet"]["zahl"] == vorher + 1
    assert speicher.heute(jetzt=JETZT_S)["wartet_auf_mich"]["anzahl"] == heute_vorher + 1
    person = nummern["personen"]["Jonas Albrecht"]
    assert speicher.person(person)["offen"]["wartet_auf_mich"] == 1


# ---- Handgriffe gelten für den ganzen Verlauf -----------------------------------------------------------------------------

def _wartend_machen(speicher, nummern, f):
    neue_nachricht(speicher, nummern, f["linkedin"], zeit(5))
    return speicher.verlauf_vertreter(f["linkedin"])


def test_erledigt_an_der_zeile_gilt_fuer_den_verlauf_und_rueckgaengig_holt_es_zurueck(jonas):
    speicher, nummern, f = jonas
    zeile = _wartend_machen(speicher, nummern, f)
    h = speicher.handgriff("erledigt", zeile)
    assert h["unterhaltung"] == zeile and zeile not in _wartet(speicher)
    # Auch von einer anderen Unterhaltung des Verlaufs aus gesetzt, wirkt es auf die Zeile.
    speicher.handgriff_zuruecknehmen(h["id"])
    assert zeile in _wartet(speicher)
    speicher.handgriff("erledigt", f["whatsapp"])  # die WhatsApp-Unterhaltung wartet selbst nicht; die Zeile schon
    assert zeile not in _wartet(speicher)
    # Eine neue eingehende Nachricht hebt das Abhaken auf, wie bisher.
    neue_nachricht(speicher, nummern, f["linkedin"], zeit(3))
    assert zeile in _wartet(speicher)


def test_erledigt_geht_auch_ohne_wartende_nachricht(jonas):  # #448: jede Unterhaltung lässt sich abhaken
    speicher, _, f = jonas
    speicher.handgriff("erledigt", f["protokoll"])  # die neueste Nachricht des Verlaufs ist meine
    zeile = speicher.verlauf_vertreter(f["protokoll"])
    b = speicher.bereiche(anzahl=200, jetzt=JETZT_S)
    assert zeile in [u["id"] for u in b["erledigt"]["unterhaltungen"]]
    assert all(zeile not in [u["id"] for u in b[name]["unterhaltungen"]] for name in BEREICHE[:-1])  # nicht mehr oben


def test_spaeter_an_der_zeile_stellt_den_verlauf_zurueck_bis_etwas_neues_kommt(jonas):
    speicher, nummern, f = jonas
    zeile = _wartend_machen(speicher, nummern, f)
    h = speicher.handgriff("spaeter", zeile, bis="2026-12-30T08:00:00Z")
    b = speicher.bereiche(anzahl=200, jetzt=JETZT_S)
    assert [u["id"] for u in b["spaeter"]["unterhaltungen"] if u["id"] in f.values()] == [zeile] and zeile not in _wartet(speicher)
    assert not set(f.values()) & {u["id"] for u in b["wartet"]["unterhaltungen"]}
    speicher.handgriff_zuruecknehmen(h["id"])
    assert zeile in _wartet(speicher)
    assert speicher.handgriff("spaeter", f["whatsapp"], bis="2026-12-30T08:00:00Z")["art"] == "spaeter"
    assert zeile not in _wartet(speicher)
    neue_nachricht(speicher, nummern, f["whatsapp"], (datetime.now(timezone.utc) + timedelta(minutes=1)).strftime("%Y-%m-%dT%H:%M:%SZ"), "2026-12-23T09:00:00Z")  # etwas Neues im Verlauf: er ist wieder da
    assert speicher.verlauf_vertreter(f["linkedin"]) == f["whatsapp"] and f["whatsapp"] in _wartet(speicher)


def test_nicht_persoenlich_gilt_fuer_alle_unterhaltungen_und_ein_zug_nimmt_es_zurueck(jonas):
    speicher, _, f = jonas
    zeile = speicher.verlauf_vertreter(f["linkedin"])
    ausgeblendet = speicher.ausgeblendet(jetzt=JETZT_S)["ausgeblendet"]
    h = speicher.handgriff("nicht_persoenlich", f["linkedin"])  # an einer älteren Unterhaltung des Verlaufs gesetzt
    assert all(speicher.unterhaltung(u)["persoenlich"] is None for u in f.values())
    assert zeile in [u["id"] for u in speicher.bereiche(anzahl=200, jetzt=JETZT_S)["rundschreiben"]["unterhaltungen"]]
    assert speicher.ausgeblendet(jetzt=JETZT_S)["ausgeblendet"] == ausgeblendet + 1  # ein Verlauf zählt einmal
    assert len([e for e in speicher.handgriffe(art="nicht_persoenlich")["handgriffe"] if e["unterhaltung"] in f.values()]) == len(f)
    speicher.handgriff_zuruecknehmen(h["id"])
    assert all(speicher.unterhaltung(u)["persoenlich"] == "direkt" for u in f.values())
    assert speicher.ausgeblendet(jetzt=JETZT_S)["ausgeblendet"] == ausgeblendet
    assert not [e for e in speicher.handgriffe(art="nicht_persoenlich")["handgriffe"] if not e["zurueckgenommen"]]


def test_wichtig_an_der_zeile_gilt_fuer_den_absender_jeder_unterhaltung(jonas):
    speicher, _, f = jonas
    h = speicher.handgriff("wichtig", speicher.verlauf_vertreter(f["linkedin"]))
    b = speicher.bereiche(anzahl=200, jetzt=JETZT_S)
    zeile = next(u for name in BEREICHE for u in b[name]["unterhaltungen"] if u["id"] in f.values())
    assert zeile["wichtig"] is True
    speicher.handgriff_zuruecknehmen(h["id"])
    assert all(not speicher.unterhaltung(u)["wichtig"] for u in f.values())
