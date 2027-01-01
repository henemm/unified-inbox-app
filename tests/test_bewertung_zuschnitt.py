"""Bewertung nach dem Zusammenführen und Trennen von Personen (#356): Ändert sich, welche Unterhaltungen zu einem Verlauf gehören, wird
er neu bewertet, auch ohne neue Nachricht und auch, wenn alles älter als der Rückblick ist (der Bestand). Nachgeholt wird gedrosselt,
nach der neuen Post. Alle Daten sind erfunden (tests/beispiel.py)."""
import pytest

import beispiel
from inbox import eingang

from test_eingangslauf import (JETZT_S, Claude, bewerten, bewertet_alles, durchgang, einst, neue_nachricht, verbrauch,  # noqa: F401
                               welt_datei, zeit, zugang)
from test_oberflaeche_ordnung import bewerten as einschaetzen
from test_personenverlauf import _faeden, _jonas

ALT = "2026-11-20T08:00:00Z"  # lange vor dem Rückblick
LINKEDIN = {"art": "linkedin", "wert": beispiel.JONAS_LINKEDIN}


@pytest.fixture
def getrennt(welt_datei):  # noqa: F811
    """Jonas auf LinkedIn und Jonas per Mail sind zwei Personen, alles ist alt und je für sich bewertet; keine Aufgabe ist offen."""
    speicher, nummern, _ = welt_datei
    speicher.bewertung_lauf_vermerken(ALT)
    f, jonas = _faeden(speicher), _jonas(speicher, nummern)
    neu = speicher.kennung_loesen(jonas, LINKEDIN)["neu"]["id"]
    speicher.sichere_zusammenfuehren()  # was der Lauf sonst selbst zusammenführte
    for runde in (False, True):
        for o in speicher.bewertung_offen(JETZT_S, rundschreiben=runde, anzahl=500):
            bewerten(speicher, o["unterhaltung"])
    speicher.db.execute("UPDATE nachrichten SET aufgenommen = ?", (ALT,))
    assert _offen(speicher) == []
    return speicher, nummern, f, jonas, neu


def _offen(speicher, jetzt=JETZT_S):
    return speicher.bewertung_offen(jetzt, anzahl=500)


def _neu(speicher):
    return [o for o in _offen(speicher) if o["verlauf"]]


def test_zusammenfuehren_macht_den_alten_verlauf_einmal_faellig(getrennt):
    speicher, _, f, jonas, neu = getrennt
    speicher.personen_zusammenfuehren(jonas, neu)
    assert speicher.unterhaltung(f["linkedin"])["bewertung"] is None  # keine der beiden alten Bewertungen kannte den ganzen Verlauf
    (o,) = _offen(speicher)
    assert o["unterhaltung"] in f.values() and o["verlauf"]
    b = bewerten(speicher, o["unterhaltung"])
    assert _offen(speicher) == [] and {speicher.unterhaltung(u)["bewertung"]["id"] for u in f.values()} == {b["id"]}
    assert speicher.db.execute("SELECT COUNT(*) FROM bewertungen WHERE stand = 'gilt' AND unterhaltung_id IN (SELECT value FROM json_each(?))",
                               (str(list(f.values())),)).fetchone()[0] == 1


@pytest.mark.parametrize("zuerst", ["linkedin", "whatsapp"])
def test_trennen_macht_beide_teile_faellig_und_zeigt_die_gemeinsame_bewertung_nicht_mehr(getrennt, zuerst):
    speicher, _, f, jonas, neu = getrennt
    speicher.personen_zusammenfuehren(jonas, neu)
    bewerten(speicher, _offen(speicher)[0]["unterhaltung"])
    assert _offen(speicher) == []
    speicher.zusammenfuehrung_zuruecknehmen(speicher.db.execute("SELECT MAX(id) FROM zusammenfuehrungen").fetchone()[0])
    for u in f.values():
        assert speicher.unterhaltung(u)["bewertung"] is None and speicher.bewertung(u) is None and not speicher.bewertung_aktuell(u)
        assert speicher.bewertung(u, fuer_claude=True) is None  # auch Claude liest beim Neubewerten nichts über die andere Person
    offen = {o["unterhaltung"] for o in _neu(speicher)}
    assert len(offen) == 2 and f["linkedin"] in offen
    teil = {"linkedin": f["linkedin"], "whatsapp": (offen - {f["linkedin"]}).pop()}
    bewerten(speicher, teil.pop(zuerst))
    (rest,) = teil.values()
    assert [o["unterhaltung"] for o in _offen(speicher)] == [rest]  # der andere Teil geht nicht verloren
    bewerten(speicher, rest)
    assert _offen(speicher) == [] and all(speicher.unterhaltung(u)["bewertung"] for u in f.values())


def test_kennung_loesen_macht_beide_teile_faellig(getrennt):
    speicher, _, f, jonas, neu = getrennt
    speicher.personen_zusammenfuehren(jonas, neu)
    bewerten(speicher, _offen(speicher)[0]["unterhaltung"])
    speicher.kennung_loesen(jonas, LINKEDIN)
    assert len(_neu(speicher)) == 2


def test_ausnehmen_ist_kein_trennen(getrennt):
    speicher, _, f, jonas, neu = getrennt
    speicher.personen_zusammenfuehren(jonas, neu)
    bewerten(speicher, _offen(speicher)[0]["unterhaltung"])
    konto = speicher.db.execute("SELECT konto_id FROM unterhaltungen WHERE id = ?", (f["linkedin"],)).fetchone()[0]
    speicher.konto_nicht_fuer_claude(konto, True)
    assert _offen(speicher) == [] and speicher.bewertung(f["protokoll"])  # der Betreiber sieht sie weiter


def test_misserfolg_wartet_und_haelt_die_ueberwachung_nicht_an(getrennt):
    speicher, _, f, jonas, neu = getrennt
    speicher.personen_zusammenfuehren(jonas, neu)
    (o,) = _offen(speicher)
    speicher.bewertung_versuch(o["unterhaltung"], False, JETZT_S)
    assert _offen(speicher) == []
    (o,) = _offen(speicher, "2026-12-24T11:00:00Z")
    assert o["versuche"] == 1
    assert speicher.bewertung_wiederholungen(JETZT_S) == 0 and speicher.bewertung_aelteste_offene(JETZT_S) == ""


def test_misserfolg_mit_neuer_nachricht_im_kleineren_teil_wartet(getrennt):
    """Die ungedeckte Nachricht hat eine niedrigere Nummer als eine gedeckte: Der Abstand nach einem Misserfolg gilt trotzdem."""
    speicher, nummern, f, jonas, neu = getrennt
    nachricht = neue_nachricht(speicher, nummern, f["linkedin"], zeit(10))
    spaeter = neue_nachricht(speicher, nummern, f["whatsapp"], zeit(9))
    assert nachricht < spaeter
    bewerten(speicher, f["whatsapp"])
    speicher.personen_zusammenfuehren(jonas, neu)
    (o,) = _offen(speicher)
    speicher.bewertung_versuch(o["unterhaltung"], False, JETZT_S)
    assert _offen(speicher) == []


def test_neue_post_kommt_vor_dem_neuen_zuschnitt(getrennt):
    speicher, nummern, f, jonas, neu = getrennt
    speicher.personen_zusammenfuehren(jonas, neu)
    andere = next(z[0] for z in speicher.db.execute("SELECT DISTINCT unterhaltung_id FROM bewertung_unterhaltungen ORDER BY 1")
                  if z[0] not in f.values() and speicher.unterhaltung(z[0])["art"] == "direkt")
    neue_nachricht(speicher, nummern, andere, zeit(10))
    assert [o["verlauf"] for o in _offen(speicher)] == [False, True]


def test_der_lauf_holt_gedrosselt_nach_ohne_entwurf(einst, getrennt, zugang, monkeypatch):  # noqa: F811
    speicher, _, f, jonas, neu = getrennt
    monkeypatch.setattr(eingang, "VERLAUF_HOECHSTENS", 1)
    speicher.personen_zusammenfuehren(jonas, neu)
    bewerten(speicher, _offen(speicher)[0]["unterhaltung"])
    speicher.kennung_loesen(jonas, LINKEDIN)
    claude = Claude(einst.daten, bewertet_alles, schluessel=zugang)
    e, _ = durchgang(einst, speicher, claude)
    assert e["gelungen"] == 1 and len(_neu(speicher)) == 1
    argv = claude.aufrufe[0]["argv"]
    werkzeuge = argv[argv.index("--allowedTools") + 1]
    assert "bewertung_schreiben" in werkzeuge and "antwort_entwerfen" not in werkzeuge and "extrakt_schreiben" not in werkzeuge
    assert "antwort_entwerfen" not in argv[argv.index("--append-system-prompt") + 1]
    assert verbrauch(einst)[0]["art"] == "verlauf"
    e, _ = durchgang(einst, speicher, claude)
    assert e["gelungen"] == 1 and _offen(speicher) == []


def test_das_nachholen_haelt_die_uebrige_arbeit_nicht_an_neue_post_schon(einst, getrennt, zugang, monkeypatch):  # noqa: F811
    speicher, nummern, f, jonas, neu = getrennt
    gelaufen = []
    monkeypatch.setattr(eingang, "_nachholen", lambda *a: gelaufen.append("entwuerfe"))
    speicher.personen_zusammenfuehren(jonas, neu)
    claude = Claude(einst.daten, bewertet_alles, schluessel=zugang)
    durchgang(einst, speicher, claude)
    assert verbrauch(einst)[0]["art"] == "verlauf" and gelaufen == ["entwuerfe"]
    neue_nachricht(speicher, nummern, f["linkedin"], zeit(10))
    durchgang(einst, speicher, claude)
    assert gelaufen == ["entwuerfe"]


@pytest.mark.parametrize("vorher_wichtig", [True, False])
def test_neubewertung_meldet_schon_gemeldetes_wichtiges_nicht_noch_einmal(getrennt, vorher_wichtig):
    speicher, nummern, f, jonas, neu = getrennt
    nachricht = neue_nachricht(speicher, nummern, f["linkedin"], zeit(10), zeit(10))
    einschaetzen(speicher, f["linkedin"], "zur_kenntnis", wichtig=vorher_wichtig)
    stand = speicher.mitteilung_lage(0, JETZT_S)
    assert (f["linkedin"] in stand["wichtig"]) is vorher_wichtig
    speicher.personen_zusammenfuehren(jonas, neu)
    einschaetzen(speicher, f["linkedin"], "zur_kenntnis", wichtig=True)
    danach = speicher.mitteilung_lage(stand["nachricht"], JETZT_S, stand["bewertung"])["wichtig"]
    assert danach == ({} if vorher_wichtig else {f["linkedin"]: [nachricht]})  # erst jetzt als wichtig erkannt: das meldet
    neuer = neue_nachricht(speicher, nummern, f["linkedin"], zeit(9), zeit(9))
    einschaetzen(speicher, f["linkedin"], "zur_kenntnis", wichtig=True)
    assert speicher.mitteilung_lage(stand["nachricht"], JETZT_S, stand["bewertung"])["wichtig"] == {f["linkedin"]: [neuer]}
