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


# ---- Wer zuletzt selbst geschrieben hat, hat gelesen (#782) --------------------------------------------------------

JETZT = "2027-01-13T12:00:00Z"
KIM = {"art": "telefon", "wert": "+4915550001782", "name": "Kim Erfunden"}


def _nachricht(speicher, zeit, art="direkt", faden="lm-782", kanal="whatsapp", von=KIM, **mehr) -> int:
    """Eine erfundene Nachricht; mit `richtung="ausgehend"` eine des Betreibers, auch am Handy geschrieben. Antwort: die Unterhaltung."""
    konto = next(k["id"] for k in speicher.konten() if k["kanal"] == kanal)
    roh = {"kennung": f"{faden}-{zeit}", "unterhaltung": {"kennung": faden, "titel": "Gartenfest", "art": art, "beteiligte": [von]},
           "zeit": zeit, "richtung": "eingehend", "von": von, "text": "Bringst du den Kuchen mit?", **mehr}
    if roh["richtung"] == "ausgehend":
        roh.update(von=None, an=[von])
    antwort = speicher.rohnachricht_aufnehmen(konto, roh)
    if antwort["grund"] == "gruppe_nicht_ausgewaehlt":  # der Betreiber wählt die Gruppe aus, dann kommt die Nachricht an
        speicher.gruppe_waehlen(antwort["unterhaltung"], True)
        antwort = speicher.rohnachricht_aufnehmen(konto, roh)
    assert antwort["aufgenommen"], antwort
    return antwort["unterhaltung"]


def _neu_zahl(speicher) -> int:
    return speicher.bereiche(anzahl=1, jetzt=JETZT)["ordnung"]["neueste"]["neu_zahl"]


@pytest.mark.parametrize("geoeffnet", [False, True])
@pytest.mark.parametrize("art", ["gruppe", "direkt"])
def test_kein_punkt_wenn_ich_zuletzt_geschrieben_habe(monat, art, geoeffnet):  # #782
    speicher, _ = monat
    vorher = _neu_zahl(speicher)
    u = _nachricht(speicher, "2027-01-13T09:00:00Z", art)
    if geoeffnet:  # die Lesemarke liegt vor der Nachricht
        speicher.unterhaltung_geoeffnet(u, jetzt="2027-01-13T08:00:00Z")
    assert _neu(speicher, u, JETZT) and _neu_zahl(speicher) == vorher + 1
    _nachricht(speicher, "2027-01-13T10:00:00Z", art, richtung="ausgehend")
    assert not _neu(speicher, u, JETZT) and _neu_zahl(speicher) == vorher  # die Zahl an „Inbox“ folgt dem Punkt
    _nachricht(speicher, "2027-01-13T11:00:00Z", art)
    assert _neu(speicher, u, JETZT) and _neu_zahl(speicher) == vorher + 1  # danach schreibt jemand: der Punkt kommt wieder


@pytest.mark.parametrize("art", ["gruppe", "direkt"])
def test_automatisch_verschicktes_ist_keine_antwort(monat, art):  # #782, wie #286
    speicher, _ = monat
    u = _nachricht(speicher, "2027-01-13T09:00:00Z", art)
    _nachricht(speicher, "2027-01-13T09:01:00Z", art, richtung="ausgehend", automatisch=True)
    assert _neu(speicher, u, JETZT)


def test_antwort_gilt_je_unterhaltung_nicht_fuer_die_ganze_person(monat):  # #782, #382
    """Eine Zeile, zwei Unterhaltungen derselben Person: Die Antwort in WhatsApp nimmt den Punkt der ungelesenen Mail nicht weg."""
    speicher, _ = monat
    mail = {"art": "mail", "wert": "kim@erfunden.example", "name": "Kim Erfunden"}
    chat = _nachricht(speicher, "2027-01-13T09:00:00Z")
    brief = _nachricht(speicher, "2027-01-13T08:00:00Z", faden="lm-782-mail", kanal="mail", von=mail, betreff="Gartenfest")
    person = speicher.person_anlegen({"name": "Kim Erfunden"})["id"]
    with speicher._schreiben() as db:
        db.execute("UPDATE kennungen SET person_id = ?, stand = 'bestaetigt' WHERE wert IN (?, ?)", (person, KIM["wert"], mail["wert"]))
    _nachricht(speicher, "2027-01-13T10:00:00Z", richtung="ausgehend")
    assert set(speicher._verlauf_ids(chat)) == {chat, brief}
    assert _neu(speicher, chat, JETZT)  # die Mail ist weiter ungelesen
    _nachricht(speicher, "2027-01-13T11:00:00Z", faden="lm-782-mail", kanal="mail", von=mail, betreff="Re: Gartenfest", richtung="ausgehend")
    assert not _neu(speicher, brief, JETZT)  # beide beantwortet; jetzt vertritt die Mail die Zeile
