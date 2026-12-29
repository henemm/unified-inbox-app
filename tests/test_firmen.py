"""Firmen im Dienst (#653, Teil von #639): anlegen, umbenennen, Bezug, Adressen, Personen mit Rolle, jede Handlung genau einmal
rückgängig. Alle Daten erfunden."""
import pytest

import beispiel
from inbox.speicher import Fehler


@pytest.fixture
def welt(monat):
    speicher, nummern = monat
    p = nummern["personen"]
    return speicher, p["Jonas Albrecht"], p["Ida Sommer"]


def _firma(speicher, **mehr):
    daten = {"name": "Albrecht Holzbau", "bezug": "dienstleister", "adressen": ["Albrecht-Holzbau.example"]}
    return speicher.firma_anlegen({**daten, **mehr})


def test_anlegen_mit_bezug_adressen_und_personen(welt):
    speicher, jonas, ida = welt
    erg = _firma(speicher, personen=[{"person": jonas, "rolle": "Geschäftsführer"}, {"person": ida}])
    f = erg["firma"]
    assert (f["name"], f["bezug"], f["adressen"]) == ("Albrecht Holzbau", "dienstleister", ["albrecht-holzbau.example"])
    assert {(p["id"], p["rolle"]) for p in f["personen"]} == {(jonas, "Geschäftsführer"), (ida, "")}
    assert [x["id"] for x in speicher.firmen()] == [f["id"]]
    assert speicher.firma(f["id"]) == f


def test_anlegen_pruefungen(welt):
    speicher, jonas, _ = welt
    for schlecht in ({"name": " "}, {"bezug": "freund"}, {"adressen": ["gmx.de"]}, {"adressen": ["kein domain"]},
                     {"personen": [{"person": 99999}]}, {"personen": [{"person": jonas}, {"person": jonas}]}):
        with pytest.raises(Fehler):
            _firma(speicher, **schlecht)
    assert speicher.firmen() == []  # alles oder nichts
    _firma(speicher)
    with pytest.raises(Fehler) as f:  # eine Firmenadresse gehört einer Firma
        _firma(speicher, name="Andere")
    assert f.value.code == "firma_adresse_vergeben"


def test_anlegen_rueckgaengig_loescht_alles_und_nur_einmal(welt):
    speicher, jonas, _ = welt
    erg = _firma(speicher, personen=[{"person": jonas}])
    speicher.firma_zuruecknehmen(erg["aenderung"])
    assert speicher.firmen() == []
    with pytest.raises(Fehler) as f:
        speicher.firma_zuruecknehmen(erg["aenderung"])
    assert f.value.code == "firma_zurueck"
    _firma(speicher)  # die Adresse ist wieder frei


def test_umbenennen_und_rueckgaengig(welt):
    speicher, *_ = welt
    fid = _firma(speicher)["firma"]["id"]
    erg = speicher.firma_umbenennen(fid, "Albrecht Holzbau GmbH")
    assert erg["firma"]["name"] == "Albrecht Holzbau GmbH"
    assert speicher.firma_zuruecknehmen(erg["aenderung"])["firma"]["name"] == "Albrecht Holzbau"
    with pytest.raises(Fehler):
        speicher.firma_umbenennen(fid, "")


def test_bezug_aendern_und_rueckgaengig(welt):
    speicher, *_ = welt
    fid = _firma(speicher)["firma"]["id"]
    erg = speicher.firma_bezug_aendern(fid, "kunde")
    assert erg["firma"]["bezug"] == "kunde"
    assert speicher.firma_zuruecknehmen(erg["aenderung"])["firma"]["bezug"] == "dienstleister"
    with pytest.raises(Fehler):
        speicher.firma_bezug_aendern(fid, "egal")


def test_adressen_setzen_und_rueckgaengig(welt):
    speicher, *_ = welt
    fid = _firma(speicher)["firma"]["id"]
    erg = speicher.firma_adressen_setzen(fid, ["holzbau-albrecht.example", "ALBRECHT.example"])
    assert erg["firma"]["adressen"] == ["albrecht.example", "holzbau-albrecht.example"]
    assert speicher.firma_zuruecknehmen(erg["aenderung"])["firma"]["adressen"] == ["albrecht-holzbau.example"]


def test_person_zuordnen_loesen_rolle_und_jeweils_rueckgaengig(welt):
    speicher, jonas, ida = welt
    fid = _firma(speicher)["firma"]["id"]
    z = speicher.firma_person_zuordnen(fid, jonas, "Inhaber")
    assert [(p["id"], p["rolle"]) for p in z["firma"]["personen"]] == [(jonas, "Inhaber")]
    r = speicher.firma_rolle_setzen(fid, jonas, "Geschäftsführer")
    assert r["firma"]["personen"][0]["rolle"] == "Geschäftsführer"
    assert speicher.firma_zuruecknehmen(r["aenderung"])["firma"]["personen"][0]["rolle"] == "Inhaber"
    l = speicher.firma_person_loesen(fid, jonas)
    assert l["firma"]["personen"] == []
    assert speicher.firma_zuruecknehmen(l["aenderung"])["firma"]["personen"][0]["rolle"] == "Inhaber"
    assert speicher.firma_zuruecknehmen(z["aenderung"])["firma"]["personen"] == []  # jetzt ist es die jüngste
    with pytest.raises(Fehler) as f:
        speicher.firma_person_loesen(fid, ida)  # gehört nicht dazu
    assert f.value.code == "unbekannt"


def test_eine_person_in_mehreren_firmen_und_doppelt_nicht(welt):
    speicher, jonas, _ = welt
    a = _firma(speicher)["firma"]["id"]
    b = _firma(speicher, name="Verein Lindenau", bezug="beteiligt", adressen=[])["firma"]["id"]
    speicher.firma_person_zuordnen(a, jonas, "Inhaber")
    speicher.firma_person_zuordnen(b, jonas, "Kassenwart")
    assert speicher.person_firmen(jonas) == [{"id": a, "name": "Albrecht Holzbau", "bezug": "dienstleister", "rolle": "Inhaber"},
                                             {"id": b, "name": "Verein Lindenau", "bezug": "beteiligt", "rolle": "Kassenwart"}]
    with pytest.raises(Fehler) as f:
        speicher.firma_person_zuordnen(a, jonas)
    assert f.value.code == "firma_person_schon"


def test_rueckgaengig_nur_die_juengste_offene_handlung_je_firma(welt):
    speicher, jonas, _ = welt
    erg = _firma(speicher)
    erst = speicher.firma_umbenennen(erg["firma"]["id"], "Neu")
    spaeter = speicher.firma_bezug_aendern(erg["firma"]["id"], "kunde")
    with pytest.raises(Fehler) as f:
        speicher.firma_zuruecknehmen(erst["aenderung"])
    assert f.value.code == "firma_reihenfolge"
    speicher.firma_zuruecknehmen(spaeter["aenderung"])
    assert speicher.firma_zuruecknehmen(erst["aenderung"])["firma"]["name"] == "Albrecht Holzbau"


def test_zusammenfuehrung_der_personen_wirkt_in_der_firma(welt):
    speicher, jonas, ida = welt
    fid = _firma(speicher, personen=[{"person": ida, "rolle": "Bürokraft"}])["firma"]["id"]
    erg = speicher.personen_zusammenfuehren(jonas, ida)
    assert [p["id"] for p in speicher.firma(fid)["personen"]] == [jonas]
    speicher.zusammenfuehrung_zuruecknehmen(erg["zusammenfuehrung"])
    assert [p["id"] for p in speicher.firma(fid)["personen"]] == [ida]


def test_nicht_fuer_claude_und_nur_ich(welt, monat):
    speicher, nummern = monat
    helene = nummern["personen"]["Dr. Helene Voss"]
    fid = _firma(speicher, personen=[{"person": helene}])["firma"]["id"]
    assert [p["id"] for p in speicher.firma(fid)["personen"]] == [helene]
    assert speicher.firma(fid, fuer_claude=True)["personen"] == []
    assert speicher.person_firmen(helene, fuer_claude=True) == []
    with pytest.raises(Fehler) as f:
        speicher.firma_umbenennen(fid, "X", wer="claude")
    assert f.value.code == "nur_ich"
    erg = speicher.firma_anlegen({"name": "Von Claude", "bezug": "sonstiges"}, wer="claude")  # Anlegen darf Claude (Teil 4)
    with pytest.raises(Fehler):
        speicher.firma_zuruecknehmen(erg["aenderung"], wer="claude")


def test_person_vergessen_nimmt_sie_aus_der_firma(welt):
    speicher, jonas, ida = welt
    fid = _firma(speicher, personen=[{"person": jonas}, {"person": ida}])["firma"]["id"]
    speicher.person_vergessen(ida)
    assert [p["id"] for p in speicher.firma(fid)["personen"]] == [jonas]


# ---- Web-Schnittstelle (dieselben Methoden des Speichers) ---------------------------------------------------------

from inbox.dienst import app_bauen  # noqa: E402
from inbox.einstellungen import Einstellungen  # noqa: E402
from test_dienst import MIT, SCHLUESSEL  # noqa: E402


@pytest.fixture
async def dienst(aiohttp_client, monat):
    speicher, nummern = monat
    app = app_bauen(Einstellungen(daten=":memory:", schluessel=SCHLUESSEL, adresse="https://posteingang.example"), speicher)
    return await aiohttp_client(app), speicher, nummern["personen"]


async def _post(client, pfad, daten=None, status=200):
    antwort = await client.post(pfad, json=daten if daten is not None else {}, headers=MIT)
    assert antwort.status == status, await antwort.text()
    return await antwort.json()


async def _get(client, pfad):
    antwort = await client.get(pfad, headers=MIT)
    assert antwort.status == 200, await antwort.text()
    return await antwort.json()


async def test_web_jede_handlung_und_rueckgaengig(dienst):
    client, speicher, p = dienst
    jonas = p["Jonas Albrecht"]
    a = await _post(client, "/api/firmen", {"name": "Albrecht Holzbau", "bezug": "dienstleister", "adressen": ["albrecht-holzbau.example"]})
    fid = a["firma"]["id"]
    assert (await _get(client, "/api/firmen"))["firmen"] == [a["firma"]]
    assert (await _get(client, f"/api/firmen/{fid}"))["firma"] == a["firma"]
    u = await _post(client, f"/api/firmen/{fid}/umbenennen", {"name": "Albrecht Holzbau GmbH"})
    b = await _post(client, f"/api/firmen/{fid}/bezug", {"bezug": "kunde"})
    ad = await _post(client, f"/api/firmen/{fid}/adressen", {"adressen": ["neu.example"]})
    z = await _post(client, f"/api/firmen/{fid}/personen", {"person": jonas, "rolle": "Inhaber"})
    r = await _post(client, f"/api/firmen/{fid}/personen/rolle", {"person": jonas, "rolle": "Chef"})
    assert r["firma"]["personen"][0]["rolle"] == "Chef"
    assert (await _get(client, f"/api/personen/{jonas}/firmen"))["firmen"] == [
        {"id": fid, "name": "Albrecht Holzbau GmbH", "bezug": "kunde", "rolle": "Chef"}]
    l = await _post(client, f"/api/firmen/{fid}/personen/loesen", {"person": jonas})
    assert l["firma"]["personen"] == []
    for schritt, pruefung in ((l, lambda f: f["personen"][0]["rolle"] == "Chef"), (r, lambda f: f["personen"][0]["rolle"] == "Inhaber"),
                              (z, lambda f: f["personen"] == []), (ad, lambda f: f["adressen"] == ["albrecht-holzbau.example"]),
                              (b, lambda f: f["bezug"] == "dienstleister"), (u, lambda f: f["name"] == "Albrecht Holzbau")):
        zurueck = await _post(client, f"/api/firmen/aenderungen/{schritt['aenderung']}/zuruecknehmen")
        assert pruefung(zurueck["firma"])
    await _post(client, f"/api/firmen/aenderungen/{a['aenderung']}/zuruecknehmen")
    assert (await _get(client, "/api/firmen"))["firmen"] == []


async def test_web_fehler_und_unbekannte_felder(dienst):
    client, _, p = dienst
    a = await _post(client, "/api/firmen", {"name": "Verein Lindenau"})
    assert a["firma"]["bezug"] == "sonstiges"
    fid = a["firma"]["id"]
    await _post(client, f"/api/firmen/{fid}/bezug", {"bezug": "egal"}, status=400)
    await _post(client, f"/api/firmen/{fid}/umbenennen", {"nam": "X"}, status=400)
    await _post(client, "/api/firmen/99999/umbenennen", {"name": "X"}, status=404)
    erst = await _post(client, f"/api/firmen/{fid}/umbenennen", {"name": "Neu"})
    await _post(client, f"/api/firmen/{fid}/bezug", {"bezug": "kunde"})
    await _post(client, f"/api/firmen/aenderungen/{erst['aenderung']}/zuruecknehmen", status=400)
    antwort = await client.post(f"/api/firmen/{fid}/umbenennen", json={"name": "Z"})  # ohne Anmeldung
    assert antwort.status in (401, 403)
