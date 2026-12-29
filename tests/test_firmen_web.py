"""Ansicht „Firmen“ im Dienst (#654, Teil 3 von #639): Liste von A bis Z mit Unterzeile, Seite einer Firma. Alle Daten erfunden."""
import pytest

from inbox.dienst import app_bauen
from inbox.einstellungen import Einstellungen
from test_dienst import MIT, SCHLUESSEL
from test_personen_web import ADRESSE


@pytest.fixture
async def dienst(aiohttp_client, monat):
    speicher, nummern = monat
    app = app_bauen(Einstellungen(daten=":memory:", schluessel=SCHLUESSEL, adresse=ADRESSE), speicher)
    return await aiohttp_client(app), speicher, nummern["personen"]


async def lesen(client, pfad, status=200):
    antwort = await client.get(pfad, headers=MIT)
    assert antwort.status == status, await antwort.text()
    return await antwort.json()


def firma(speicher, name, bezug, adresse, *personen):
    return speicher.firma_anlegen({"name": name, "bezug": bezug, "adressen": [adresse],
                                   "personen": [{"person": p, "rolle": r} for p, r in personen]})["firma"]["id"]


async def test_liste_von_a_bis_z_mit_ansprechpartnern_und_suche(dienst):
    client, speicher, p = dienst
    zweite = firma(speicher, "Zimmerei Nord", "kunde", "zimmerei-nord.example", (p["Ida Sommer"], "Inhaberin"))
    erste = firma(speicher, "Ärztehaus Mitte", "sonstiges", "aerztehaus.example")
    dritte = firma(speicher, "Albrecht Holzbau", "dienstleister", "albrecht-holzbau.example", (p["Jonas Albrecht"], "Geschäftsführer"))
    liste = (await lesen(client, "/api/firmenliste"))["firmen"]
    assert [f["id"] for f in liste] == [dritte, erste, zweite]  # Ä wie A, danach nach dem Namen
    jonas = liste[0]
    assert set(jonas) == {"id", "name", "bezug", "ansprechpartner", "letzter", "wartet"}
    assert jonas["ansprechpartner"] == ["Jonas Albrecht"] and jonas["letzter"] and jonas["bezug"] == "dienstleister"
    assert liste[1]["ansprechpartner"] == [] and liste[1]["letzter"] is None and liste[1]["wartet"] is False
    assert [f["id"] for f in (await lesen(client, "/api/firmenliste?q=NORD"))["firmen"]] == [zweite]
    assert [f["id"] for f in (await lesen(client, "/api/firmenliste?q=aerztehaus.example"))["firmen"]] == [erste]
    await lesen(client, "/api/firmenliste?x=1", 400)


async def test_liste_wartet_wenn_ein_ansprechpartner_auf_antwort_wartet(dienst):
    client, speicher, p = dienst
    mit = [pid for pid in p.values() if speicher.wartet_auf_mich(person=pid)["unterhaltungen"]]
    assert mit, "die Beispieldaten haben jemanden, der wartet"
    a = firma(speicher, "Wartefirma", "kunde", "wartefirma.example", (mit[0], ""))
    ohne = [pid for pid in p.values() if pid not in mit]
    b = firma(speicher, "Ruhefirma", "kunde", "ruhefirma.example", (ohne[0], ""))
    wartet = {f["id"]: f["wartet"] for f in (await lesen(client, "/api/firmenliste"))["firmen"]}
    assert wartet == {a: True, b: False}


async def test_seite_einer_firma_mit_unterhaltungen_und_vorgaengen(dienst):
    client, speicher, p = dienst
    f = firma(speicher, "Albrecht Holzbau", "dienstleister", "albrecht-holzbau.example", (p["Jonas Albrecht"], "Geschäftsführer"))
    seite = await lesen(client, f"/api/firmen/{f}/ansicht")
    assert seite["firma"]["name"] == "Albrecht Holzbau"
    assert 0 < len(seite["unterhaltungen"]) <= 3
    zeiten = [u["letzte_zeit"] for u in seite["unterhaltungen"]]
    assert zeiten == sorted(zeiten, reverse=True)
    erwartet = {v["id"] for v in speicher.vorgaenge_seite() if v["stand"] == "offen"
                for u in speicher.unterhaltungen(anzahl=200, person=p["Jonas Albrecht"])["unterhaltungen"]
                if any(r[0] == v["id"] for r in speicher.db.execute(
                    "SELECT b.vorgang_id FROM vorgang_belege b JOIN nachrichten n ON n.id = b.nachricht_id WHERE n.unterhaltung_id = ?", (u["id"],)))}
    assert {v["id"] for v in seite["vorgaenge"]} == erwartet
    leer = firma(speicher, "Leerfirma", "kunde", "leerfirma.example")
    assert (await lesen(client, f"/api/firmen/{leer}/ansicht"))["unterhaltungen"] == []
    await lesen(client, "/api/firmen/99999/ansicht", 404)
