"""Ein Verlauf je Person über alle Kanäle (#379, Teil 1 von #356): Zuordnung, Nachrichten, Web-Schnittstelle.

Alle Daten sind erfunden (Beispielmonat, tests/beispiel.py). Jonas Albrecht schreibt dort erst auf LinkedIn, dann per
E-Mail (Mehmet Yilmaz in Kopie), dann per WhatsApp; das Protokoll geht danach per Mail an ihn, Mehmet in Kopie.
"""
import pytest

from inbox.dienst import app_bauen
from inbox.einstellungen import Einstellungen
from inbox.regeln import Fehler

import beispiel


def _jonas(speicher, nummern):
    return nummern["personen"]["Jonas Albrecht"]


def _unterhaltung(speicher, kanal, titel=""):
    (u,) = [u for u in speicher.unterhaltungen(anzahl=200)["unterhaltungen"]
            if u["konto"]["kanal"] == kanal and u["titel"] == titel and (titel or u["gegenueber"]["name"] == "Jonas Albrecht")]
    return u["id"]


def _faeden(speicher):
    return {"linkedin": _unterhaltung(speicher, "linkedin"), "angebot": _unterhaltung(speicher, "mail", "Angebot Dachstuhl Lindenhof"),
            "einladung": _unterhaltung(speicher, "mail", "Einladung: Baubesprechung Lindenhof"),
            "whatsapp": _unterhaltung(speicher, "whatsapp"), "protokoll": _unterhaltung(speicher, "mail", "Protokoll Baubesprechung Lindenhof")}


def test_verlauf_fasst_alle_direkten_unterhaltungen_der_person_ueber_kanaele(monat):
    speicher, nummern = monat
    f = _faeden(speicher)
    v = speicher.personenverlauf(f["whatsapp"])
    assert v["person"] == {"id": _jonas(speicher, nummern), "name": "Jonas Albrecht"}
    # Zeitlich nach Beginn: LinkedIn, Angebot, Einladung, WhatsApp, Protokoll.
    assert [u["id"] for u in v["unterhaltungen"]] == [f["linkedin"], f["angebot"], f["einladung"], f["whatsapp"], f["protokoll"]]
    assert [u["konto"]["kanal"] for u in v["unterhaltungen"]] == ["linkedin", "mail", "mail", "whatsapp", "mail"]
    kopf = {u["id"]: u for u in v["unterhaltungen"]}
    assert kopf[f["protokoll"]]["titel"] == "Protokoll Baubesprechung Lindenhof"
    assert kopf[f["protokoll"]]["konto"]["bezeichnung"] == "Mail Büro"
    # Weitere Personen in der Unterhaltung („mit …“), ohne Jonas selbst und ohne eigene Kennungen.
    assert [m["name"] for m in kopf[f["angebot"]]["mit"]] == ["Mehmet Yilmaz"]
    assert kopf[f["linkedin"]]["mit"] == [] and kopf[f["whatsapp"]]["mit"] == []
    # Jede Unterhaltung des Verlaufs führt zu demselben Verlauf.
    for nummer in f.values():
        assert speicher.personenverlauf(nummer) == v


def test_nachrichten_des_verlaufs_in_zeitlicher_folge_und_in_abschnitten(monat):
    speicher, _ = monat
    f = _faeden(speicher)
    alle = speicher.personenverlauf_nachrichten(f["linkedin"], anzahl=50)
    assert alle["weiter"] is None
    kanal = {v: k for k, v in f.items()}
    assert [kanal[n["unterhaltung"]] for n in alle["nachrichten"]] == (
        ["linkedin"] * 2 + ["angebot"] * 3 + ["einladung"] + ["whatsapp"] * 4 + ["protokoll"])
    assert [n["zeit"] for n in alle["nachrichten"]] == sorted(n["zeit"] for n in alle["nachrichten"])
    # Gleiche Form wie die Nachrichten einer Unterhaltung.
    einzeln = speicher.nachrichten(f["whatsapp"])["nachrichten"]
    assert [n for n in alle["nachrichten"] if n["unterhaltung"] == f["whatsapp"]] == einzeln
    # Abschnitte: die jüngsten zuerst, mit `weiter` das Ältere, ohne Lücke und ohne Doppel.
    juengste = speicher.personenverlauf_nachrichten(f["linkedin"], anzahl=4)
    assert juengste["nachrichten"] == alle["nachrichten"][-4:] and juengste["weiter"]
    davor = speicher.personenverlauf_nachrichten(f["linkedin"], anzahl=50, vor=juengste["weiter"])
    assert davor["nachrichten"] + juengste["nachrichten"] == alle["nachrichten"] and davor["weiter"] is None


def test_mail_mit_kopie_gehoert_der_person_mit_der_sie_begann(monat):
    speicher, nummern = monat
    f = _faeden(speicher)
    # Mehmet per Mail: in Kopie bei Angebot, Einladung und Protokoll, dazu seine eigene Mail zur Leitungsführung.
    (eigene_mail,) = [u for u in speicher.unterhaltungen(kanal="mail", anzahl=200)["unterhaltungen"]
                      if u["gegenueber"] and u["gegenueber"]["name"] == "Mehmet Yilmaz"]
    eigene, mehmet = eigene_mail["id"], eigene_mail["gegenueber"]["person"]["id"]
    beteiligt = {u["id"] for u in speicher.unterhaltungen(person=mehmet, anzahl=50)["unterhaltungen"]}
    assert {f["angebot"], f["einladung"], f["protokoll"]} <= beteiligt
    v = speicher.personenverlauf(eigene)
    assert v["person"]["id"] == mehmet
    ids = {u["id"] for u in v["unterhaltungen"]}
    # Mehmet war in Kopie, die Fäden begannen mit Jonas: Sie stehen nur in dessen Verlauf, nie doppelt.
    assert not ids & {f["angebot"], f["einladung"], f["protokoll"]}
    assert eigene in ids


def test_gruppen_und_rundschreiben_bleiben_fuer_sich(monat):
    speicher, nummern = monat
    gruppe = next(iter(nummern["gruppen"].values()))
    v = speicher.personenverlauf(gruppe)
    assert v["person"] is None and [u["id"] for u in v["unterhaltungen"]] == [gruppe]
    rund = next(u for u in speicher.unterhaltungen(anzahl=200)["unterhaltungen"] if u["art"] == "rundschreiben")
    v = speicher.personenverlauf(rund["id"])
    assert v["person"] is None and [u["id"] for u in v["unterhaltungen"]] == [rund["id"]]
    assert speicher.personenverlauf_nachrichten(rund["id"]) == speicher.nachrichten(rund["id"])


def test_getrennte_kennung_hat_einen_eigenen_verlauf(monat):
    speicher, nummern = monat
    f = _faeden(speicher)
    jonas = _jonas(speicher, nummern)
    speicher.kennung_loesen(jonas, {"art": "linkedin", "wert": beispiel.JONAS_LINKEDIN})
    v = speicher.personenverlauf(f["whatsapp"])
    assert f["linkedin"] not in [u["id"] for u in v["unterhaltungen"]]
    neu = speicher.personenverlauf(f["linkedin"])
    assert neu["person"]["id"] != jonas and [u["id"] for u in neu["unterhaltungen"]] == [f["linkedin"]]


def test_fuer_claude_nur_was_claude_sehen_darf(monat):
    speicher, nummern = monat
    f = _faeden(speicher)
    speicher.konto_nicht_fuer_claude(nummern["konten"]["mail-arbeit"], True)
    v = speicher.personenverlauf(f["whatsapp"], fuer_claude=True)
    assert [u["id"] for u in v["unterhaltungen"]] == [f["linkedin"], f["whatsapp"]]
    n = speicher.personenverlauf_nachrichten(f["whatsapp"], anzahl=50, fuer_claude=True)
    assert {x["unterhaltung"] for x in n["nachrichten"]} == {f["linkedin"], f["whatsapp"]}
    with pytest.raises(Fehler):
        speicher.personenverlauf(f["protokoll"], fuer_claude=True)
    # Der Betreiber sieht weiter alles.
    assert len(speicher.personenverlauf(f["whatsapp"])["unterhaltungen"]) == 5


@pytest.fixture
async def dienst(aiohttp_client, monat):
    speicher, _ = monat
    return await aiohttp_client(app_bauen(Einstellungen(daten=":memory:", schluessel="x" * 40), speicher))


async def _lesen(dienst, pfad, status=200):
    antwort = await dienst.get(pfad, headers={"Authorization": "Bearer " + "x" * 40})
    assert antwort.status == status, await antwort.text()
    return await antwort.json()


async def test_verlauf_ueber_die_schnittstelle(dienst, monat):
    speicher, _ = monat
    f = _faeden(speicher)
    v = await _lesen(dienst, f"/api/unterhaltungen/{f['whatsapp']}/verlauf")
    assert v == {"verlauf": speicher.personenverlauf(f["whatsapp"])}
    n = await _lesen(dienst, f"/api/unterhaltungen/{f['whatsapp']}/verlauf/nachrichten?anzahl=3")
    assert n == speicher.personenverlauf_nachrichten(f["whatsapp"], anzahl=3)
    weiter = await _lesen(dienst, f"/api/unterhaltungen/{f['whatsapp']}/verlauf/nachrichten?anzahl=50&vor={n['weiter']}")
    assert len(weiter["nachrichten"]) == 8 and weiter["weiter"] is None
    await _lesen(dienst, "/api/unterhaltungen/999999/verlauf", status=404)
    await _lesen(dienst, f"/api/unterhaltungen/{f['whatsapp']}/verlauf?x=1", status=400)
