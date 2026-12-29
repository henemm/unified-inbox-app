"""Lesemarke je Unterhaltung (Issue #591, Teil von #80): Der grüne Punkt am Datum steht, solange eine Unterhaltung seit dem letzten Öffnen
eine neue eingehende Nachricht hat. Die Marke lebt nur im Dienst; an den Quellen wird nichts als gelesen markiert. Alle Daten erfunden."""
import pytest

from inbox.regeln import Fehler
from test_dienst import MIT
from test_vorgaenge_web import dienst, lesen  # noqa: F401


def _eine(speicher):
    """Eine Unterhaltung der Liste „Neueste“ mit eingehender Nachricht: (Nummer, Zeit der neuesten eingehenden)."""
    for u in speicher.bereiche(anzahl=200, jetzt="2099-01-01T00:00:00Z")["ordnung"]["neueste"]["unterhaltungen"]:
        ein = [m["zeit"] for m in speicher.nachrichten(u["id"], anzahl=200)["nachrichten"] if m["richtung"] == "eingehend"]
        if ein and u["art"] == "direkt":
            return u["id"], max(ein)
    raise AssertionError("keine passende Unterhaltung")


def _neu(speicher, u, jetzt, fuer_claude=False):
    alle = speicher.bereiche(anzahl=200, jetzt=jetzt, fuer_claude=fuer_claude)["ordnung"]["neueste"]["unterhaltungen"]
    return next(x["neu"] for x in alle if x["id"] == u)


def test_neu_bis_zum_oeffnen_und_wieder_mit_der_naechsten_nachricht(monat):
    speicher, _ = monat
    u, zeit = _eine(speicher)
    assert _neu(speicher, u, zeit)  # nie geöffnet: die letzten 7 Tage
    speicher.unterhaltung_geoeffnet(u, jetzt=zeit)
    assert not _neu(speicher, u, zeit)  # geöffnet: der Punkt ist weg
    speicher.unterhaltung_geoeffnet(u, jetzt="2000-01-01T00:00:00Z")
    assert _neu(speicher, u, "2099-01-01T00:00:00Z")  # eine Nachricht nach der Marke: der Punkt kommt wieder, auch nach über 7 Tagen


def test_nie_geoeffnet_und_aelter_als_sieben_tage_hat_keinen_punkt(monat):
    speicher, _ = monat
    u, _ = _eine(speicher)
    assert not _neu(speicher, u, "2099-01-01T00:00:00Z")


def test_die_marke_ist_nicht_der_bereich(monat):
    """Der Punkt bedeutet nicht mehr „neu und persönlich“: Eine geöffnete Unterhaltung bleibt im Bereich, hat aber keinen Punkt."""
    speicher, _ = monat
    u, zeit = _eine(speicher)
    bereich = lambda: {x["id"] for x in speicher.bereiche(anzahl=200, jetzt=zeit)["persoenlich_neu"]["unterhaltungen"]}  # noqa: E731
    vorher = bereich()
    speicher.unterhaltung_geoeffnet(u, jetzt=zeit)
    assert bereich() == vorher


def test_claude_sieht_die_marke_nie(monat):
    speicher, _ = monat
    u, zeit = _eine(speicher)
    sichtbar = {x["id"] for x in speicher.bereiche(anzahl=200, jetzt=zeit, fuer_claude=True)["ordnung"]["neueste"]["unterhaltungen"]}
    if u in sichtbar:
        assert _neu(speicher, u, zeit, fuer_claude=True) is False


def test_oeffnen_aendert_nichts_an_den_quellen_und_kennt_nur_vorhandene(monat):
    speicher, _ = monat
    u, _ = _eine(speicher)
    vorher = [tuple(z) for z in speicher.db.execute("SELECT * FROM nachrichten ORDER BY id")]
    speicher.unterhaltung_geoeffnet(u)
    assert [tuple(z) for z in speicher.db.execute("SELECT * FROM nachrichten ORDER BY id")] == vorher
    with pytest.raises(Fehler) as f:
        speicher.unterhaltung_geoeffnet(999999)
    assert f.value.code == "unbekannt"


async def test_web_oeffnen_setzt_die_marke(dienst):
    client, speicher = dienst
    u, zeit = _eine(speicher)
    antwort = await client.post(f"/api/unterhaltungen/{u}/geoeffnet", json={}, headers=MIT)
    assert antwort.status == 200 and (await antwort.json())["unterhaltung"]["id"] == u
    assert (await client.post("/api/unterhaltungen/999999/geoeffnet", json={}, headers=MIT)).status == 404
    assert (await client.post(f"/api/unterhaltungen/{u}/geoeffnet", json={})).status == 401
    liste = (await lesen(client, "/api/eingang/bereiche?anzahl=200"))["ordnung"]["neueste"]["unterhaltungen"]
    assert not next(x for x in liste if x["id"] == u)["neu"]


def test_neu_zahl_zaehlt_alle_unterhaltungen_nicht_nur_die_gezeigten(monat):
    speicher, _ = monat
    jetzt = max(u["letzte_zeit"] for u in speicher.bereiche(anzahl=200)["ordnung"]["neueste"]["unterhaltungen"])
    voll = speicher.bereiche(anzahl=200, jetzt=jetzt)["ordnung"]["neueste"]
    kurz = speicher.bereiche(anzahl=1, jetzt=jetzt)["ordnung"]["neueste"]
    erwartet = sum(1 for u in voll["unterhaltungen"] if u["neu"])
    assert voll["neu_zahl"] == kurz["neu_zahl"] >= 1 and erwartet <= voll["neu_zahl"]
    erste = next(u["id"] for u in voll["unterhaltungen"] if u["neu"])
    speicher.unterhaltung_geoeffnet(erste, jetzt=jetzt)
    assert speicher.bereiche(anzahl=1, jetzt=jetzt)["ordnung"]["neueste"]["neu_zahl"] == voll["neu_zahl"] - 1


def test_neu_zahl_ist_fuer_claude_null(monat):
    speicher, _ = monat
    assert speicher.bereiche(anzahl=1, fuer_claude=True)["ordnung"]["neueste"]["neu_zahl"] == 0
