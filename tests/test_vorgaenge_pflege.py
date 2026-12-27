"""Vorgänge pflegen, Teil 1: Dienst (#335, Teil von #296, Epic #287): Umbenennen, Zusammenlegen, Merkname, Vorschläge.
Alle Daten sind erfunden (tests/beispiel.py)."""
import pytest

from inbox import konnektor
from inbox.regeln import Fehler
from test_dienst import MIT
from test_vorgaenge_web import JETZT, dienst  # noqa: F401 – dienst ist eine Fixture
from test_wissen_extrakte import _sichtbar


def _zwei(speicher):
    """Zwei Vorgänge zum selben Thema mit je zwei eigenen Nachrichten, Extrakten und (falls gewünscht) Akten: (nachrichten, ziel, quelle)."""
    n = _sichtbar(speicher, 6)
    ziel = speicher.vorgang_anlegen("Omas 70.", n[:2])["id"]
    quelle = speicher.vorgang_anlegen("Omas 70. – Geschenk", n[2:4])["id"]
    speicher.extrakt_setzen(n[0], "Feier am Sonntag.", vorgang=ziel)
    speicher.extrakt_setzen(n[2], "Gutschein fehlt noch.", vorgang=quelle)
    return n, ziel, quelle


def _fehler(code, aufruf, *args, **angaben):
    with pytest.raises(Fehler) as f:
        aufruf(*args, **angaben)
    assert f.value.code == code


# ---- Umbenennen -----------------------------------------------------------------------------------------------------

def test_umbenennen_merkt_sich_den_alten_namen(monat):
    speicher, _ = monat
    n, v, _ = _zwei(speicher)
    assert speicher.vorgang_umbenennen(v, "  Omas Geburtstag ")["name"] == "Omas Geburtstag"
    # Claude legt unter dem alten Namen nichts Neues an (Groß- und Kleinschreibung egal) und findet den Vorgang darüber
    _fehler("vorgang_vorhanden", speicher.vorgang_anlegen, "OMAS 70.", n[4:6])
    speicher.akte_schreiben("vorgang", v, "Stand.", n[:1])
    assert [a["gegenstand"] for a in speicher.akten(suche="omas 70.", fuer_claude=True)] == [v]


def test_umbenennen_auf_vergebenen_namen_oder_mit_unsinn_scheitert(monat):
    speicher, _ = monat
    _, v, w = _zwei(speicher)
    _fehler("vorgang_vorhanden", speicher.vorgang_umbenennen, v, "omas 70. – geschenk")
    for name in ("", "   ", "a\nb", "x" * 81, None):
        _fehler("eingabe", speicher.vorgang_umbenennen, v, name)
    _fehler("unbekannt", speicher.vorgang_umbenennen, 999, "Neu")
    assert speicher.vorgang_umbenennen(v, "OMAS 70.")["name"] == "OMAS 70."  # nur die Schreibweise
    assert speicher.vorgang_umbenennen(w, "Geschenk")["name"] == "Geschenk"


# ---- Zusammenlegen --------------------------------------------------------------------------------------------------

def test_zusammenlegen_nimmt_belege_extrakte_und_namen_mit(monat):
    speicher, _ = monat
    n, ziel, quelle = _zwei(speicher)
    v = speicher.vorgaenge_zusammenlegen(ziel, quelle)
    assert (v["id"], v["name"], v["belege"]) == (ziel, "Omas 70.", sorted(n[:4]))
    assert [z["id"] for z in speicher.vorgaenge_seite(jetzt=JETZT)] == [ziel]
    assert sorted(e["text"] for e in speicher.vorgang_seite(ziel)["zeitleiste"]) == ["Feier am Sonntag.", "Gutschein fehlt noch."]
    assert speicher.extrakt(n[2])["vorgang"]["id"] == ziel
    _fehler("unbekannt", speicher.vorgang, quelle)
    _fehler("unbekannt", speicher.extrakt_setzen, n[3], "Text.", vorgang=quelle)
    _fehler("vorgang_vorhanden", speicher.vorgang_anlegen, "Omas 70. – Geschenk", n[4:6])


def test_zusammenlegen_mit_neuem_namen_auch_dem_der_quelle(monat):
    speicher, _ = monat
    n, ziel, quelle = _zwei(speicher)
    assert speicher.vorgaenge_zusammenlegen(ziel, quelle, "Omas 70. – Geschenk")["name"] == "Omas 70. – Geschenk"
    _fehler("vorgang_vorhanden", speicher.vorgang_anlegen, "Omas 70.", n[4:6])


def test_zusammenlegen_behaelt_beide_akten_und_merkt_sie_zum_neuschreiben_vor(monat):
    speicher, _ = monat
    n, ziel, quelle = _zwei(speicher)
    speicher.akte_schreiben("vorgang", ziel, "Ziel eins.", n[:1])
    speicher.akte_schreiben("vorgang", quelle, "Quelle eins.", n[2:3])
    speicher.akte_schreiben("vorgang", ziel, "Ziel zwei.", n[:2])
    speicher.vorgaenge_zusammenlegen(ziel, quelle)
    a = speicher.akte("vorgang", ziel)
    assert (a["text"], a["fassung"]) == ("Ziel zwei.", 3)
    assert sorted((f["fassung"], f["text"]) for f in a["fassungen"]) == [(1, "Ziel eins."), (2, "Quelle eins.")]
    assert [e["gegenstand"] for e in speicher.akten_neuschreiben(True)] == [ziel]
    assert speicher.akte_schreiben("vorgang", ziel, "Neu.", n[:4])["fassung"] == 4
    assert speicher.akten_neuschreiben(True) == []


def test_zusammenlegen_ohne_akte_am_ziel_nimmt_die_der_quelle(monat):
    speicher, _ = monat
    n, ziel, quelle = _zwei(speicher)
    speicher.akte_schreiben("vorgang", quelle, "Quelle.", n[2:3])
    speicher.vorgaenge_zusammenlegen(ziel, quelle)
    assert speicher.akte("vorgang", ziel)["text"] == "Quelle."
    assert [e["gegenstand"] for e in speicher.akten_neuschreiben(True)] == [ziel]


def test_zusammenlegen_stand_lesemarke_und_ausgenommenes(monat):
    speicher, _ = monat
    n, ziel, quelle = _zwei(speicher)
    speicher.db.execute("UPDATE vorgaenge SET stand = 'erledigt', gelesen = '2027-01-05T00:00:00Z' WHERE id = ?", (ziel,))
    speicher.db.execute("UPDATE vorgaenge SET gelesen = '2027-01-03T00:00:00Z' WHERE id = ?", (quelle,))
    speicher.vorgaenge_zusammenlegen(ziel, quelle)
    z = speicher.db.execute("SELECT stand, gelesen, neu FROM vorgaenge WHERE id = ?", (ziel,)).fetchone()
    assert tuple(z) == ("offen", "2027-01-03T00:00:00Z", 0)  # offen gewinnt, nichts Neues verschwindet


def test_nie_geoeffnet_zaehlt_wie_die_letzten_tage(monat):
    speicher, _ = monat
    _, ziel, quelle = _zwei(speicher)
    speicher.db.execute("UPDATE vorgaenge SET gelesen = '2999-01-01T00:00:00Z' WHERE id = ?", (ziel,))
    speicher.vorgaenge_zusammenlegen(ziel, quelle)
    assert speicher.db.execute("SELECT gelesen FROM vorgaenge WHERE id = ?", (ziel,)).fetchone()[0] < "2999"


def test_ein_fuer_claude_verborgener_vorgang_wird_nicht_in_einen_sichtbaren_gelegt(monat):
    speicher, _ = monat
    _, ziel, quelle = _zwei(speicher)
    speicher.db.execute("UPDATE vorgaenge SET neu = 1 WHERE id = ?", (quelle,))
    _fehler("vorgang_gemischt", speicher.vorgaenge_zusammenlegen, ziel, quelle)
    _fehler("vorgang_gemischt", speicher.vorgaenge_zusammenlegen, quelle, ziel)
    speicher.db.execute("UPDATE vorgaenge SET neu = 1 WHERE id = ?", (ziel,))
    assert speicher.vorgaenge_zusammenlegen(ziel, quelle)["id"] == ziel  # beide verborgen: es ändert sich für Claude nichts
    assert speicher.vorgaenge(fuer_claude=True) == []


def test_ist_nur_die_akte_der_quelle_fuer_claude_lesbar_gilt_sie(monat):
    speicher, _ = monat
    n, ziel, quelle = _zwei(speicher)
    speicher.akte_schreiben("vorgang", ziel, "Gesperrt.", n[4:5])
    speicher.akte_schreiben("vorgang", quelle, "Lesbar.", n[2:3])
    speicher.db.execute("UPDATE akten SET neu = 1 WHERE vorgang_id = ?", (ziel,))
    speicher.vorgaenge_zusammenlegen(ziel, quelle)
    assert speicher.akte("vorgang", ziel, fuer_claude=True)["text"] == "Lesbar."


def test_claude_bekommt_beim_neuschreiben_auch_die_akte_der_quelle(monat):
    speicher, _ = monat
    n, ziel, quelle = _zwei(speicher)
    speicher.akte_schreiben("vorgang", quelle, "Gutschein vom Buchladen.", n[2:3])
    speicher.akte_schreiben("vorgang", ziel, "Ziel alt.", n[:1])
    speicher.akte_schreiben("vorgang", ziel, "Feier um drei.", n[:2])
    speicher.vorgaenge_zusammenlegen(ziel, quelle)
    text, geliefert = konnektor.akte_lesen(speicher, {"art": "vorgang", "gegenstand": ziel}, "de")
    assert "Gutschein vom Buchladen." in text and "Feier um drei." in text and "Ziel alt." not in text
    assert set(n[:3]) <= set(geliefert["nachrichten"])
    speicher.akte_schreiben("vorgang", ziel, "Beides.", n[:3])
    assert "Gutschein vom Buchladen." not in konnektor.akte_lesen(speicher, {"art": "vorgang", "gegenstand": ziel}, "de")[0]


def test_offene_vorschlaege_wandern_mit_und_ohne_beleg_werden_sie_erneuert(monat):
    speicher, _ = monat
    n, ziel, quelle = _zwei(speicher)
    dritter = speicher.vorgang_anlegen("Feier Omas", n[4:6])["id"]
    alt = speicher.vorgang_vorschlagen(quelle, dritter, "Dieselbe Feier.", n[2:3])
    speicher.vorgaenge_zusammenlegen(ziel, quelle)
    [v] = speicher.vorgang_vorschlaege()
    assert [x["id"] for x in v["vorgaenge"]] == [ziel, dritter] and v["belege"]
    _fehler("vorschlag_entschieden", speicher.vorgang_getrennt_lassen, alt)
    speicher.db.execute("DELETE FROM vorgang_vorschlag_belege")
    assert speicher.vorgang_vorschlaege() == []
    assert speicher.vorgang_vorschlagen(ziel, dritter, "Neu belegt.", n[:1]) == v["id"]
    assert [x["text"] for x in speicher.vorgang_vorschlaege()] == ["Neu belegt."]


def test_zusammenlegen_mit_sich_selbst_oder_unbekanntem_aendert_nichts(monat):
    speicher, _ = monat
    _, ziel, quelle = _zwei(speicher)
    vorher = speicher.vorgaenge()
    _fehler("eingabe", speicher.vorgaenge_zusammenlegen, ziel, ziel)
    _fehler("unbekannt", speicher.vorgaenge_zusammenlegen, ziel, 999)
    _fehler("vorgang_vorhanden", speicher.vorgaenge_zusammenlegen, ziel, quelle, _anderer(speicher))
    assert [v for v in speicher.vorgaenge() if v["id"] in (ziel, quelle)] == vorher


def _anderer(speicher):
    speicher.vorgang_anlegen("Lindenhof", _sichtbar(speicher, 6)[4:6])
    return "Lindenhof"


# ---- Vorschläge -----------------------------------------------------------------------------------------------------

def test_vorschlag_nennt_vorgaenge_und_belege_und_legt_nichts_zusammen(monat):
    speicher, _ = monat
    n, ziel, quelle = _zwei(speicher)
    nummer = speicher.vorgang_vorschlagen(quelle, ziel, "Dieselbe Feier.", [n[0], n[2]])
    [v] = speicher.vorgang_vorschlaege()
    assert v["id"] == nummer and v["text"] == "Dieselbe Feier."
    assert [x["id"] for x in v["vorgaenge"]] == [ziel, quelle]  # das ältere ist das Ziel
    assert [b["nachricht"] for b in v["belege"]] == sorted([n[0], n[2]]) and all(b["unterhaltung"] for b in v["belege"])
    assert len(speicher.vorgaenge()) == 2
    assert speicher.vorgang_vorschlagen(ziel, quelle, "Noch einmal.", n[:1]) == nummer  # kein zweiter


def test_vorschlag_braucht_belege_und_sichtbare_vorgaenge(monat):
    speicher, _ = monat
    n, ziel, quelle = _zwei(speicher)
    _fehler("beleg_fehlt", speicher.vorgang_vorschlagen, ziel, quelle, "Grund.", [])
    _fehler("beleg_unbekannt", speicher.vorgang_vorschlagen, ziel, quelle, "Grund.", [999999])
    _fehler("eingabe", speicher.vorgang_vorschlagen, ziel, quelle, "", n[:1])
    _fehler("eingabe", speicher.vorgang_vorschlagen, ziel, ziel, "Grund.", n[:1])
    _fehler("eingabe", speicher.vorgang_vorschlagen, ziel, quelle, "Grund.", n[:1], wer="ich")
    _fehler("unbekannt", speicher.vorgang_vorschlagen, ziel, 999, "Grund.", n[:1])
    assert speicher.vorgang_vorschlaege() == []


def test_getrennt_lassen_bleibt_und_wandert_beim_zusammenlegen_mit(monat):
    speicher, _ = monat
    n, ziel, quelle = _zwei(speicher)
    dritter = speicher.vorgang_anlegen("Feier Omas", n[4:6])["id"]
    nummer = speicher.vorgang_vorschlagen(quelle, dritter, "Dieselbe Feier.", n[2:3])
    speicher.vorgang_getrennt_lassen(nummer)
    assert speicher.vorgang_vorschlaege() == []
    _fehler("vorschlag_abgelehnt", speicher.vorgang_vorschlagen, dritter, quelle, "Doch.", n[2:3])
    _fehler("vorschlag_entschieden", speicher.vorgang_getrennt_lassen, nummer)
    _fehler("unbekannt", speicher.vorgang_getrennt_lassen, 999)
    speicher.vorgaenge_zusammenlegen(ziel, quelle)
    _fehler("vorschlag_abgelehnt", speicher.vorgang_vorschlagen, dritter, ziel, "Doch.", n[2:3])


def test_vorschlag_verschwindet_mit_dem_zusammenlegen(monat):
    speicher, _ = monat
    n, ziel, quelle = _zwei(speicher)
    nummer = speicher.vorgang_vorschlagen(ziel, quelle, "Dieselbe Feier.", n[:1])
    speicher.vorgaenge_zusammenlegen(ziel, quelle)
    assert speicher.vorgang_vorschlaege() == []
    _fehler("vorschlag_entschieden", speicher.vorgang_getrennt_lassen, nummer)


def test_claude_kann_weder_umbenennen_noch_zusammenlegen():
    quelle = open(konnektor.__file__, encoding="utf-8").read()
    for name in ("vorgang_umbenennen", "vorgaenge_zusammenlegen", "vorgang_getrennt_lassen", "vorgang_vorschlaege"):
        assert name not in quelle


# ---- Web ------------------------------------------------------------------------------------------------------------

async def _senden(client, pfad, daten, status=200):
    antwort = await client.post(pfad, json=daten, headers=MIT)
    assert antwort.status == status, await antwort.text()
    return await antwort.json()


async def test_web_umbenennen_zusammenlegen_und_getrennt_lassen(dienst):
    client, speicher = dienst
    n, ziel, quelle = _zwei(speicher)
    dritter = speicher.vorgang_anlegen("Lindenhof", n[4:6])["id"]
    speicher.vorgang_vorschlagen(ziel, quelle, "Dieselbe Feier.", n[:1])
    nummer = speicher.vorgang_vorschlagen(ziel, dritter, "Vielleicht.", n[:1])
    liste = await (await client.get("/api/vorgaenge", headers=MIT)).json()
    assert [v["text"] for v in liste["vorschlaege"]] == ["Dieselbe Feier.", "Vielleicht."]
    await _senden(client, f"/api/vorgaenge/vorschlaege/{nummer}/getrennt", {})
    await _senden(client, f"/api/vorgaenge/vorschlaege/{nummer}/getrennt", {}, 400)
    v = (await _senden(client, f"/api/vorgaenge/{dritter}/umbenennen", {"name": "Umbau Lindenhof"}))["vorgang"]
    assert v["name"] == "Umbau Lindenhof"
    await _senden(client, f"/api/vorgaenge/{dritter}/umbenennen", {"name": "Omas 70."}, 400)
    await _senden(client, f"/api/vorgaenge/{ziel}/zusammenlegen", {"quelle": quelle, "extra": 1}, 400)
    await _senden(client, f"/api/vorgaenge/{ziel}/zusammenlegen", {"quelle": 999}, 404)
    v = (await _senden(client, f"/api/vorgaenge/{ziel}/zusammenlegen", {"quelle": quelle, "name": "Omas Feier"}))["vorgang"]
    assert v["name"] == "Omas Feier" and v["nachrichten"] == 2
    liste = await (await client.get("/api/vorgaenge", headers=MIT)).json()
    assert liste["vorschlaege"] == [] and len(liste["vorgaenge"]) == 2
