"""Vorgänge 7 (#423) und #397 Punkt 3: Die Wege des Betreibers im Dienst – Punkte ändern und „Stimmt nicht“, Akte des Vorgangs ändern,
zurücknehmen, Vorschlag übernehmen und verwerfen. Alle Daten sind erfunden."""
from test_dienst import MIT
from test_vorgaenge_web import dienst, lesen  # noqa: F401 – dienst ist eine Fixture
from test_wissen_extrakte import _sichtbar


async def _senden(client, pfad, daten, status=200):
    antwort = await client.post(pfad, json=daten, headers=MIT)
    assert antwort.status == status, await antwort.text()
    return await antwort.json()


def _aufbau(speicher):
    n = _sichtbar(speicher, 6)
    return n, speicher.vorgang_anlegen("Baustelle Lindenhof", n[:2])["id"]


async def test_seite_liefert_die_punkte_mit_fassungen_und_belegen(dienst):
    client, speicher = dienst
    n, v = _aufbau(speicher)
    erste = speicher.punkt_schreiben(v, "offen", "Angebot fehlt noch.", [n[0]])["punkt"]
    speicher.punkt_schreiben(v, "vereinbart", "Angebot über 4.200 € liegt vor.", [n[1]], frist="2099-03-01", punkt=erste)
    (p,) = (await lesen(client, f"/api/vorgaenge/{v}"))["vorgang"]["punkte"]
    assert (p["punkt"], p["art"], p["frist"], p["fassung"], p["zurueck_moeglich"]) == (erste, "vereinbart", "2099-03-01", 2, True)
    assert [f["text"] for f in p["fassungen"]] == ["Angebot fehlt noch."] and p["verweise"][0]["nachricht"] == n[1]


async def test_punkt_aendern_und_stimmt_nicht_ueber_den_dienst(dienst):
    client, speicher = dienst
    n, v = _aufbau(speicher)
    erste = speicher.punkt_schreiben(v, "offen", "Angebot fehlt noch.", [n[0]])["punkt"]
    speicher.punkt_schreiben(v, "offen", "Angebot kommt Montag.", [n[1]], punkt=erste)
    seite = (await _senden(client, f"/api/vorgaenge/{v}/punkte/{erste}/zurueck", {"fassung": 2}))["vorgang"]
    assert [p["text"] for p in seite["punkte"]] == ["Angebot fehlt noch."]
    seite = (await _senden(client, f"/api/vorgaenge/{v}/punkte/{erste}/aendern", {"text": "Angebot fehlt (mein Text).", "fassung": 1}))["vorgang"]
    assert (seite["punkte"][0]["text"], seite["punkte"][0]["wer"], seite["punkte"][0]["zurueck_moeglich"]) == ("Angebot fehlt (mein Text).", "ich", False)
    assert (await _senden(client, f"/api/vorgaenge/{v}/punkte/{erste}/aendern", {"text": "Zu spät", "fassung": 1}, 409))["fehler"] == "konflikt"
    await _senden(client, f"/api/vorgaenge/{v}/punkte/{erste}/zurueck", {}, 400)  # seine Fassung
    await _senden(client, f"/api/vorgaenge/{v}/punkte/99999/aendern", {"text": "x"}, 404)
    await _senden(client, f"/api/vorgaenge/{v}/punkte/{erste}/aendern", {"text": "x", "mehr": 1}, 400)
    await _senden(client, f"/api/vorgaenge/{v}/punkte/abc/aendern", {"text": "x"}, 404)


async def test_erledigten_punkt_wieder_oeffnen_und_rueckgaengig_ueber_den_dienst(dienst):
    client, speicher = dienst
    n, v = _aufbau(speicher)
    punkt = speicher.punkt_schreiben(v, "offen", "Angebot fehlt noch.", [n[0]])["punkt"]
    speicher.punkt_schreiben(v, "offen", None, [n[1]], punkt=punkt, entfaellt=True)
    weg = f"/api/vorgaenge/{v}/punkte/{punkt}/oeffnen"
    seite = (await _senden(client, weg, {"fassung": 2}))["vorgang"]
    assert [p["text"] for p in seite["punkte"]] == ["Angebot fehlt noch."] and seite["punkte_erledigt"] == []
    assert (await _senden(client, weg, {"fassung": 2}, 409))["fehler"] == "konflikt"
    seite = (await _senden(client, weg + "/aufheben", {"fassung": 2}))["vorgang"]
    assert seite["punkte"] == [] and [p["punkt"] for p in seite["punkte_erledigt"]] == [punkt]
    await _senden(client, weg, {"mehr": 1}, 400)


async def test_akte_des_vorgangs_aendern_zuruecknehmen_und_vorschlag_entscheiden(dienst):
    client, speicher = dienst
    n, v = _aufbau(speicher)
    speicher.akte_schreiben("vorgang", v, "Erste.", [n[0]])
    speicher.akte_schreiben("vorgang", v, "Zweite.", [n[1]])
    akte = (await _senden(client, f"/api/vorgaenge/{v}/akte/zurueck", {"fassung": 2}))["vorgang"]["akte"]
    assert (akte["text"], akte["fassung"], akte["zurueck_moeglich"]) == ("Erste.", 3, False)
    akte = (await _senden(client, f"/api/vorgaenge/{v}/akte/aendern", {"text": "Meine.", "fassung": 3}))["vorgang"]["akte"]
    assert (akte["text"], akte["wer"]) == ("Meine.", "ich")
    speicher.akte_schreiben("vorgang", v, "Meine.\nMehr.", [n[1]])
    vorschlag = (await lesen(client, f"/api/vorgaenge/{v}"))["vorgang"]["akte"]["vorschlag"]
    akte = (await _senden(client, f"/api/vorgaenge/{v}/akte/vorschlaege/{vorschlag['id']}/uebernehmen", {}))["vorgang"]["akte"]
    assert akte["text"] == "Meine.\nMehr." and akte["vorschlag"] is None
    speicher.akte_schreiben("vorgang", v, "Meine.\nMehr.\nNoch mehr.", [n[1]])
    vorschlag = (await lesen(client, f"/api/vorgaenge/{v}"))["vorgang"]["akte"]["vorschlag"]
    akte = (await _senden(client, f"/api/vorgaenge/{v}/akte/vorschlaege/{vorschlag['id']}/verwerfen", {}))["vorgang"]["akte"]
    assert akte["text"] == "Meine.\nMehr." and akte["vorschlag"] is None
