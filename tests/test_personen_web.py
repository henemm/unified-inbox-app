"""Personen und Person für die Web-App (Paket 4d, Issue #14): Liste, Entscheiden, Notiz-Schalter, Trennen. Alle Daten erfunden."""
import pytest

import beispiel
from inbox.dienst import ANMELDUNG, app_bauen
from inbox.einstellungen import Einstellungen
from test_dienst import MIT, SCHLUESSEL
from passkey import Passkey

ADRESSE = "https://posteingang.example"


@pytest.fixture
async def dienst(aiohttp_client, monat):
    speicher, nummern = monat
    app = app_bauen(Einstellungen(daten=":memory:", schluessel=SCHLUESSEL, adresse=ADRESSE), speicher)
    return await aiohttp_client(app), speicher, nummern, app


async def lesen(client, pfad, status=200):
    antwort = await client.get(pfad, headers=MIT)
    assert antwort.status == status, await antwort.text()
    return await antwort.json()


async def schreiben(client, pfad, daten=None, status=200, koepfe=MIT):
    antwort = await client.post(pfad, json=daten, headers=koepfe)
    assert antwort.status == status, await antwort.text()
    return await antwort.json()


async def test_liste_nach_letztem_kontakt_mit_kanaelen(dienst):
    client, speicher, nummern, _ = dienst
    liste = (await lesen(client, "/api/personenliste"))["personen"]
    assert {p["id"] for p in liste} == {p["id"] for p in speicher.personen()}
    zeiten = [p["letzter"] for p in liste if p["letzter"]]
    assert zeiten == sorted(zeiten, reverse=True)
    assert all(p["letzter"] for p in liste[:len(zeiten)]) and all(not p["letzter"] for p in liste[len(zeiten):])
    jonas = next(p for p in liste if p["name"] == "Jonas Albrecht")
    assert jonas["kanaele"] == sorted(jonas["kanaele"]) and jonas["kanaele"]
    assert set(jonas) == {"id", "name", "kanaele", "letzter"}


async def test_liste_suche_nach_namen_und_kennung(dienst):
    client, _, _, _ = dienst
    namen = [p["name"] for p in (await lesen(client, "/api/personenliste?q=sommer"))["personen"]]
    assert namen and all("sommer" in n.lower() for n in namen)
    assert (await lesen(client, "/api/personenliste?q=" + beispiel.JONAS_MAIL.upper()))["personen"][0]["name"] == "Jonas Albrecht"
    assert (await lesen(client, "/api/personenliste?q=gibtesnicht"))["personen"] == []
    await lesen(client, "/api/personenliste?x=1", 400)


async def test_vorschlag_annehmen_und_verwerfen(dienst):
    client, speicher, nummern, _ = dienst
    erste, zweite = nummern["personen"]["Ida Sommer"], nummern["personen"]["Wolfgang Sommer"]
    v1 = None
    for e in nummern["ergebnisse"]:  # ein Beleg, den Claude sehen darf
        try:
            v1 = speicher.zusammenfuehren_vorschlagen(erste, zweite, {"belege": [e["nachricht"]]})
            break
        except Exception:  # noqa: BLE001
            continue
    assert v1
    antwort = await schreiben(client, f"/api/vorschlaege/{v1['id']}/annehmen")
    assert antwort["stand"] == "angenommen"
    await schreiben(client, f"/api/vorschlaege/{v1['id']}/verwerfen", status=400)  # schon entschieden


async def test_vorschlag_annehmen_mit_auswahl_der_adressen(dienst):
    """#415: Die Seite schickt beim Zustimmen die Adressen, die herausbleiben; falsche Auswahl lehnt der Dienst ab."""
    client, speicher, nummern, _ = dienst
    erste, zweite = nummern["personen"]["Ida Sommer"], nummern["personen"]["Wolfgang Sommer"]
    v = None
    for e in nummern["ergebnisse"]:  # ein Beleg, den Claude sehen darf
        try:
            v = speicher.zusammenfuehren_vorschlagen(erste, zweite, {"belege": [e["nachricht"]]})
            break
        except Exception:  # noqa: BLE001
            continue
    alle = [{"art": k["art"], "wert": k["wert"]} for k in speicher.person(erste)["kennungen"]]
    await schreiben(client, f"/api/vorschlaege/{v['id']}/annehmen", {"ohne": alle}, status=400)  # von Ida bliebe nichts
    await schreiben(client, f"/api/vorschlaege/{v['id']}/annehmen", {"ohne": [], "ziel": erste}, status=400)  # nur bekannte Felder
    antwort = await schreiben(client, f"/api/vorschlaege/{v['id']}/annehmen", {"ohne": []})
    assert antwort["stand"] == "angenommen"


async def test_nicht_fuer_claude_schalten_und_nur_das(dienst):
    client, speicher, nummern, _ = dienst
    pid = nummern["personen"]["Ida Sommer"]
    await schreiben(client, f"/api/personen/{pid}/aendern", {"nicht_fuer_claude": True})
    assert speicher.person(pid)["nicht_fuer_claude"] is True
    await schreiben(client, f"/api/personen/{pid}/aendern", {"name": "Anders"}, status=400)
    await schreiben(client, f"/api/personen/{pid}/aendern", {"nicht_fuer_claude": False})
    assert speicher.person(pid)["nicht_fuer_claude"] is False


async def test_trennen_loescht_nichts_und_laesst_sich_wieder_zusammenfuehren(dienst):
    client, speicher, nummern, _ = dienst
    pid = nummern["personen"]["Jonas Albrecht"]
    vorher = len(speicher.person(pid)["kennungen"])
    antwort = await schreiben(client, f"/api/personen/{pid}/trennen", {"art": "linkedin", "wert": beispiel.JONAS_LINKEDIN})
    assert len(antwort["person"]["kennungen"]) == vorher - 1
    if antwort["neu"]:  # die Kennung wurde wieder ein eigener Kontakt: dann geht es auch wieder zusammen
        speicher.personen_zusammenfuehren(pid, antwort["neu"]["id"])
        assert len(speicher.person(pid)["kennungen"]) == vorher
    await schreiben(client, f"/api/personen/{pid}/trennen", {"art": "linkedin"}, status=400)


async def test_schreibend_nur_mit_passender_herkunft(dienst):
    client, speicher, nummern, app = dienst
    anmeldung = app[ANMELDUNG]
    aufgabe = anmeldung.aufgabe_anlegen(anmeldung.code_ausstellen()["code"], "Telefon Dachs")["aufgabe"]
    sitzung = anmeldung.anlegen(Passkey().anlegen(aufgabe, herkunft=ADRESSE, rp_id=anmeldung.rp_id))
    pid = nummern["personen"]["Ida Sommer"]
    pfad = f"/api/personen/{pid}/aendern"
    for koepfe in ({}, {"Origin": "https://boese.example"}, {"Origin": "null"}):
        antwort = await client.post(pfad, json={"nicht_fuer_claude": True}, headers=koepfe, cookies={"__Host-sitzung": sitzung})
        assert antwort.status == 401
    assert speicher.person(pid)["nicht_fuer_claude"] is False
    antwort = await client.post(pfad, json={"nicht_fuer_claude": True}, headers={"Origin": ADRESSE}, cookies={"__Host-sitzung": sitzung})
    assert antwort.status == 200
    antwort = await client.post(pfad, data="kein json", headers={"Origin": ADRESSE}, cookies={"__Host-sitzung": sitzung})
    assert antwort.status == 400


def _nachrichtenzahl(speicher) -> int:
    return speicher.db.execute("SELECT COUNT(*) FROM nachrichten").fetchone()[0]


async def test_vergessen_nur_von_der_eigenen_seite_und_nachrichten_bleiben(dienst):
    client, speicher, nummern, app = dienst
    anmeldung = app[ANMELDUNG]
    aufgabe = anmeldung.aufgabe_anlegen(anmeldung.code_ausstellen()["code"], "Telefon Dachs")["aufgabe"]
    sitzung = anmeldung.anlegen(Passkey().anlegen(aufgabe, herkunft=ADRESSE, rp_id=anmeldung.rp_id))
    pid = nummern["personen"]["Ida Sommer"]
    pfad = f"/api/personen/{pid}/vergessen"
    vorher = _nachrichtenzahl(speicher)
    for koepfe in ({}, {"Origin": "https://boese.example"}, {"Origin": "null"}):  # fremde Seiten ändern nichts
        antwort = await client.post(pfad, json={}, headers=koepfe, cookies={"__Host-sitzung": sitzung})
        assert antwort.status == 401
    assert speicher.person(pid)["name"] == "Ida Sommer"
    antwort = await client.post(pfad, json={"x": 1}, headers={"Origin": ADRESSE}, cookies={"__Host-sitzung": sitzung})
    assert antwort.status == 400 and speicher.person(pid)
    antwort = await client.post(pfad, json={}, headers={"Origin": ADRESSE}, cookies={"__Host-sitzung": sitzung})
    assert antwort.status == 200 and (await antwort.json())["vergessen"] is True
    assert pid not in {p["id"] for p in speicher.personen()}
    assert _nachrichtenzahl(speicher) == vorher  # die Nachrichten bleiben
    await lesen(client, f"/api/personen/{pid}", 404)


def test_liste_fuer_claude_ohne_ausgenommene(monat):
    speicher, nummern = monat
    alle = {p["name"] for p in speicher.personen_liste()}
    fuer_claude = {p["name"] for p in speicher.personen_liste(fuer_claude=True)}
    assert "Dr. Helene Voss" in alle and "Dr. Helene Voss" not in fuer_claude


def _mehmet_zusammengefuehrt(speicher) -> tuple[dict, dict]:
    """Der Vorschlag des Beispielmonats (Mehmet Yilmaz per Mail und per WhatsApp), vom Betreiber angenommen: (Person, Zusammenführung)."""
    paar = next(v for v in speicher.vorschlaege() if {p["name"] for p in v["personen"]} == {"Mehmet Yilmaz"})
    ergebnis = speicher.vorschlag_entscheiden(paar["id"], True)
    person = speicher.person(ergebnis["person"]["id"])
    return person, person["zusammengefuehrt"][0]


async def test_zusammenfuehrung_nennt_ihre_kennungen(dienst):  # #361: woran die Seite erkennt, was „Trennen“ zurücknimmt
    client, speicher, _, _ = dienst
    person, m = _mehmet_zusammengefuehrt(speicher)
    gelesen = (await lesen(client, f"/api/personen/{person['id']}"))["person"]
    eintrag = gelesen["zusammengefuehrt"][0]
    assert eintrag["id"] == m["id"] and eintrag["kennungen"]
    assert {(k["art"], k["wert"]) for k in eintrag["kennungen"]} < {(k["art"], k["wert"]) for k in gelesen["kennungen"]}


async def test_zusammenfuehrung_zuruecknehmen_und_nie_wieder_vorschlagen(dienst):  # #361, Teil 1
    client, speicher, _, _ = dienst
    person, m = _mehmet_zusammengefuehrt(speicher)
    antwort = await schreiben(client, f"/api/zusammenfuehrungen/{m['id']}/zuruecknehmen", {})
    assert antwort["ziel"]["id"] == person["id"] and antwort["quelle"]["id"] == m["person"]["id"]
    assert speicher.person(person["id"])["zusammengefuehrt"] == []
    assert len(speicher.person(m["person"]["id"])["kennungen"]) == len(m["kennungen"])
    speicher.personen_abgleichen()  # sucht alle Gründe neu: das getrennte Paar kommt nicht wieder
    assert not [v for v in speicher.vorschlaege() if {p["id"] for p in v["personen"]} == {person["id"], m["person"]["id"]}]
    fehler = await schreiben(client, f"/api/zusammenfuehrungen/{m['id']}/zuruecknehmen", {}, status=400)
    assert fehler["fehler"] == "zusammenfuehrung_zurueck"
    await schreiben(client, "/api/zusammenfuehrungen/999999/zuruecknehmen", {}, status=404)


async def test_zusammenfuehrungen_der_letzten_tage(dienst):  # #361, Seite Personen: was der Dienst selbst zusammengeführt hat
    client, speicher, _, _ = dienst
    assert (await lesen(client, "/api/zusammenfuehrungen")) == {"zusammenfuehrungen": []}
    assert speicher.sichere_zusammenfuehren() == {"zusammengefuehrt": 1}  # Mehmet Yilmaz: die Signatur nennt die Nummer
    (z,) = (await lesen(client, "/api/zusammenfuehrungen"))["zusammenfuehrungen"]
    assert (z["wer"], z["grund"], z["person"]["name"]) == ("dienst", "nennt", "Mehmet Yilmaz")
