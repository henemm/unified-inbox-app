"""Wartezeiten und selbst markieren (Issue #81, Teil von #80): „Wartet auf dich“ nach 24 Stunden, „Du wartest“ nach 2 Tagen,
nach 90 Tagen verschwindet beides; „Du wartest“ von Hand markieren, „Wartet auf dich“ von Hand abhaken. Alle Daten erfunden."""
import pytest

from inbox import einstellungen as einstellungen_modul
from inbox import regeln
from inbox.dienst import app_bauen
from inbox.einstellungen import Einstellungen
from inbox.regeln import Fehler
from inbox.speicher import Speicher
from test_dienst import MIT, SCHLUESSEL
from test_personen import HANDELNDE, chat, fehler, mail

JETZT = "2026-12-24T12:00:00Z"
MINUTE = "%Y-%m-%dT%H:%M:%SZ"


def vor(stunden: float = 0, tage: float = 0, sekunden: int = 0) -> str:
    """Ein Zeitpunkt so weit vor JETZT."""
    from datetime import datetime, timedelta, timezone
    jetzt = datetime(2026, 12, 24, 12, 0, 0, tzinfo=timezone.utc)
    return (jetzt - timedelta(hours=stunden, days=tage, seconds=sekunden)).strftime(MINUTE)


@pytest.fixture
def welt():
    s = Speicher(":memory:")
    konto = s.konto_anlegen({"kanal": "mail", "kurzname": "mail", "bezeichnung": "mail"})["id"]
    s.eigene_kennung_anlegen({"art": "mail", "wert": "robin@keller.example"})
    yield s, konto
    s.schliessen()


def ids(ergebnis) -> list[int]:
    return [u["id"] for u in ergebnis["unterhaltungen"]]


# ---- Regel (regeln.offen) ------------------------------------------------------------------------------------------

def test_regel_du_wartest_erst_nach_zwei_tagen():
    def offen(zeit, text="Passt Dienstag?", markiert=False, warte=48):
        return regeln.offen("ausgehend", zeit, text, markiert, JETZT, 24, 90, warte)

    assert offen(vor(stunden=47, sekunden=59 * 60 + 59)) == ""  # 47:59:59
    assert offen(vor(stunden=48)) == "ich_warte"  # genau 48 Stunden
    assert offen(vor(stunden=48, sekunden=1)) == "ich_warte"
    assert offen(vor(stunden=47, sekunden=59 * 60 + 59), "Ja, passt.", markiert=True) == ""  # auch selbst markiert
    assert offen(vor(stunden=48), "Ja, passt.", markiert=True) == "ich_warte"
    assert offen(vor(stunden=48), "Ja, passt.") == ""  # ohne Frage und ohne Markierung nie
    assert offen(vor(stunden=2), warte=1) == "ich_warte"  # einstellbar


def test_regel_wartet_auf_dich_nach_24_stunden_und_beides_endet_nach_90_tagen():
    def offen(richtung, zeit, text="Passt?", markiert=False):
        return regeln.offen(richtung, zeit, text, markiert, JETZT, 24, 90, 48)

    assert offen("eingehend", vor(stunden=23, sekunden=3599)) == ""
    assert offen("eingehend", vor(stunden=24)) == "wartet_auf_mich"
    assert offen("eingehend", vor(tage=90)) == "wartet_auf_mich"  # genau 90 Tage: noch offen
    assert offen("eingehend", vor(tage=90, sekunden=1)) == ""
    assert offen("ausgehend", vor(tage=90)) == "ich_warte"
    assert offen("ausgehend", vor(tage=90, sekunden=1)) == ""
    assert offen("ausgehend", vor(tage=90, sekunden=1), "Ja.", markiert=True) == ""  # auch Markiertes verschwindet


# ---- Speicher: Du wartest ------------------------------------------------------------------------------------------

def test_speicher_du_wartest_gilt_erst_nach_der_wartezeit(welt):
    s, konto = welt
    knapp = mail(s, konto, "anna@beirat.example", "Passt Dienstag?", zeit=vor(stunden=47, sekunden=59 * 60 + 59), ausgehend=True)
    genau = mail(s, konto, "bert@beirat.example", "Kommst du?", zeit=vor(stunden=48), ausgehend=True)
    assert ids(s.ich_warte(jetzt=JETZT)) == [genau["unterhaltung"]]
    assert knapp["unterhaltung"] not in ids(s.ich_warte(jetzt=JETZT))
    assert ids(s.ich_warte(jetzt=vor(stunden=-1))) == [knapp["unterhaltung"], genau["unterhaltung"]]  # eine Stunde später auch die knappe


def test_speicher_selbst_markiert_gilt_auch_erst_nach_der_wartezeit(welt):
    s, konto = welt
    frisch = mail(s, konto, "anna@beirat.example", "Ja, passt.", zeit=vor(stunden=10), ausgehend=True)
    alt = mail(s, konto, "bert@beirat.example", "Ja, passt.", zeit=vor(tage=3), ausgehend=True)
    assert s.unterhaltung_wartend(frisch["unterhaltung"], True)["wartend"] is True
    assert s.unterhaltung_wartend(alt["unterhaltung"], True)["wartend"] is True
    assert ids(s.ich_warte(jetzt=JETZT)) == [alt["unterhaltung"]]
    assert ids(s.ich_warte(jetzt=vor(stunden=-38))) == [frisch["unterhaltung"], alt["unterhaltung"]]  # 48 Stunden nach der Nachricht
    assert s.unterhaltung_wartend(alt["unterhaltung"], False)["wartend"] is False and ids(s.ich_warte(jetzt=JETZT)) == []


def test_speicher_wartezeit_je_instanz_einstellbar():
    s = Speicher(":memory:", warte_stunden=6)
    konto = s.konto_anlegen({"kanal": "mail", "kurzname": "mail", "bezeichnung": "mail"})["id"]
    s.eigene_kennung_anlegen({"art": "mail", "wert": "robin@keller.example"})
    a = mail(s, konto, "anna@beirat.example", "Passt?", zeit=vor(stunden=7), ausgehend=True)
    mail(s, konto, "bert@beirat.example", "Passt?", zeit=vor(stunden=5), ausgehend=True)
    assert ids(s.ich_warte(jetzt=JETZT)) == [a["unterhaltung"]]
    s.schliessen()


def test_speicher_90_tage_gelten_fuer_markiertes_und_abgehaktes(welt):
    s, konto = welt
    markiert = mail(s, konto, "anna@beirat.example", "Ja.", zeit=vor(tage=89), ausgehend=True)
    s.unterhaltung_wartend(markiert["unterhaltung"], True)
    assert ids(s.ich_warte(jetzt=JETZT)) == [markiert["unterhaltung"]]
    assert ids(s.ich_warte(jetzt=vor(tage=-2))) == []  # über 90 Tage: Geschichte, auch mit Markierung


# ---- Speicher: Wartet auf dich ---------------------------------------------------------------------------------------

def test_speicher_wartet_auf_dich_nach_24_stunden_und_endet_nach_90_tagen(welt):
    s, konto = welt
    zu_frisch = mail(s, konto, "anna@beirat.example", "Hallo", zeit=vor(stunden=23, sekunden=3599))
    genau = mail(s, konto, "bert@beirat.example", "Hallo", zeit=vor(stunden=24))
    neunzig = mail(s, konto, "cora@beirat.example", "Hallo", zeit=vor(tage=90))
    mail(s, konto, "dirk@beirat.example", "Hallo", zeit=vor(tage=90, sekunden=1))
    assert ids(s.wartet_auf_mich(jetzt=JETZT)) == [genau["unterhaltung"], neunzig["unterhaltung"]]
    assert zu_frisch["unterhaltung"] not in ids(s.wartet_auf_mich(jetzt=JETZT))


def test_abhaken_nimmt_die_unterhaltung_aus_allen_listen(welt):
    s, konto = welt
    a = mail(s, konto, "anna@beirat.example", "Hallo", zeit=vor(stunden=30))
    b = mail(s, konto, "bert@beirat.example", "Hallo", zeit=vor(stunden=31))
    assert ids(s.wartet_auf_mich(jetzt=JETZT)) == [a["unterhaltung"], b["unterhaltung"]]
    stand = s.stand()
    erledigt = s.unterhaltung_erledigt(a["unterhaltung"], True)
    assert erledigt["erledigt"] is True and s.stand() == stand + 1
    assert s.unterhaltung_erledigt(a["unterhaltung"], True)["erledigt"] is True and s.stand() == stand + 1  # zweimal ändert nichts
    assert ids(s.wartet_auf_mich(jetzt=JETZT)) == [b["unterhaltung"]]
    eingang = {u["id"]: u["wartet_auf_dich"] for u in s.eingang(jetzt=JETZT)["unterhaltungen"]}
    assert eingang == {a["unterhaltung"]: False, b["unterhaltung"]: True}
    assert ids(s.eingang(wartet=True, jetzt=JETZT)) == [b["unterhaltung"]]
    assert s.heute(jetzt=JETZT)["wartet_auf_mich"]["anzahl"] == 1
    person = s.unterhaltung(a["unterhaltung"])["beteiligte"][0]["person"]["id"]
    assert s.person(person)["offen"]["wartet_auf_mich"] == 0
    assert s.unterhaltung_erledigt(a["unterhaltung"], False)["erledigt"] is False  # zurücknehmen
    assert ids(s.wartet_auf_mich(jetzt=JETZT)) == [a["unterhaltung"], b["unterhaltung"]]
    assert s.unterhaltung_erledigt(a["unterhaltung"], False)["erledigt"] is False  # nichts zurückzunehmen ist kein Fehler


def test_abhaken_gilt_nur_bis_zur_naechsten_eingehenden_nachricht(welt):
    s, konto = welt
    erste = mail(s, konto, "anna@beirat.example", "Hallo", faden="f", zeit=vor(tage=5))
    s.unterhaltung_erledigt(erste["unterhaltung"], True)
    assert ids(s.wartet_auf_mich(jetzt=JETZT)) == []
    mail(s, konto, "anna@beirat.example", "Noch da?", faden="f", zeit=vor(tage=3))
    assert ids(s.wartet_auf_mich(jetzt=JETZT)) == [erste["unterhaltung"]]  # neue Nachricht: wartet wieder
    assert s.unterhaltung(erste["unterhaltung"])["erledigt"] is False
    s.unterhaltung_erledigt(erste["unterhaltung"], True)
    assert ids(s.wartet_auf_mich(jetzt=JETZT)) == []
    mail(s, konto, "anna@beirat.example", "Danke, ich antworte selbst.", faden="f", zeit=vor(tage=2), ausgehend=True)
    assert ids(s.wartet_auf_mich(jetzt=JETZT)) == []  # nach meiner Antwort wartet ohnehin keiner auf mich


def test_abhaken_nur_wo_jemand_auf_mich_wartet_und_nur_der_betreiber(welt):
    s, konto = welt
    eigene = mail(s, konto, "anna@beirat.example", "Passt?", zeit=vor(tage=3), ausgehend=True)
    eingehend = mail(s, konto, "bert@beirat.example", "Hallo", zeit=vor(tage=3))
    chat_konto = s.konto_anlegen({"kanal": "whatsapp", "kurzname": "wa", "bezeichnung": "wa"})["id"]
    s.eigene_kennung_anlegen({"art": "telefon", "wert": "+491713920001"})
    gruppe = s.gruppe_melden(chat_konto, {"kennung": "verein", "titel": "verein"})["id"]
    s.gruppe_waehlen(gruppe, True)
    gruppe = chat(s, chat_konto, "+491713920042", "Wer kommt?", gruppe="verein", zeit=vor(tage=3))["unterhaltung"]
    for wer in HANDELNDE:
        with fehler("nur_ich"):
            s.unterhaltung_erledigt(eingehend["unterhaltung"], True, wer=wer)
    with fehler("erledigt_nicht_moeglich"):
        s.unterhaltung_erledigt(eigene["unterhaltung"], True)  # die letzte Nachricht ist von mir
    with fehler("erledigt_nicht_moeglich"):
        s.unterhaltung_erledigt(gruppe, True)
    with fehler("unbekannt"):
        s.unterhaltung_erledigt(999, True)
    with fehler("eingabe"):
        s.unterhaltung_erledigt(eingehend["unterhaltung"], "ja")
    assert s.unterhaltung(eingehend["unterhaltung"])["erledigt"] is False


def test_abgehaktes_verschwindet_nach_90_tagen_ohnehin(welt):
    s, konto = welt
    a = mail(s, konto, "anna@beirat.example", "Hallo", zeit=vor(tage=89))
    s.unterhaltung_erledigt(a["unterhaltung"], True)
    assert ids(s.wartet_auf_mich(jetzt=JETZT)) == [] and ids(s.wartet_auf_mich(jetzt=vor(tage=-2))) == []


def test_abgehaktes_steht_nicht_im_konnektor_fuer_claude_aber_ist_gemerkt(welt):
    s, konto = welt
    a = mail(s, konto, "anna@beirat.example", "Hallo", zeit=vor(tage=3))
    s.unterhaltung_erledigt(a["unterhaltung"], True)
    assert ids(s.wartet_auf_mich(jetzt=JETZT, fuer_claude=True)) == []


# ---- Einstellung -----------------------------------------------------------------------------------------------------

def test_einstellung_wartezeit_vorgabe_und_pruefung():
    assert Einstellungen().warte_stunden == 48 and einstellungen_modul.laden({}).warte_stunden == 48
    assert einstellungen_modul.laden({"INBOX_WARTEZEIT_STUNDEN": "72"}).warte_stunden == 72
    for falsch in ("0", "bald", "-1", "8761"):
        with pytest.raises(Fehler, match="^wartezeit$"):
            einstellungen_modul.laden({"INBOX_WARTEZEIT_STUNDEN": falsch})


def test_dienst_gibt_die_wartezeit_an_den_speicher():
    app = app_bauen(Einstellungen(daten=":memory:", schluessel=SCHLUESSEL, warte_stunden=12))
    from inbox.dienst import SPEICHER
    assert app[SPEICHER].warte_stunden == 12


# ---- Web-Schnittstelle -----------------------------------------------------------------------------------------------

@pytest.fixture
async def dienst(aiohttp_client, welt):
    s, konto = welt
    client = await aiohttp_client(app_bauen(Einstellungen(daten=":memory:", schluessel=SCHLUESSEL), s))
    return client, s, konto


async def test_adressen_markieren_und_abhaken(dienst):
    client, s, konto = dienst
    ausgehend = mail(s, konto, "anna@beirat.example", "Ja.", zeit=vor(tage=3), ausgehend=True)["unterhaltung"]
    eingehend = mail(s, konto, "bert@beirat.example", "Hallo", zeit=vor(tage=3))["unterhaltung"]
    antwort = await client.post(f"/api/unterhaltungen/{ausgehend}/wartend", json={"wartend": True}, headers=MIT)
    assert antwort.status == 200
    assert (await antwort.json())["unterhaltung"]["wartend"] is True and s.unterhaltung(ausgehend)["wartend"] is True
    antwort = await client.post(f"/api/unterhaltungen/{ausgehend}/wartend", json={"wartend": False}, headers=MIT)
    assert (await antwort.json())["unterhaltung"]["wartend"] is False
    antwort = await client.post(f"/api/unterhaltungen/{eingehend}/erledigt", json={"erledigt": True}, headers=MIT)
    assert antwort.status == 200 and (await antwort.json())["unterhaltung"]["erledigt"] is True
    assert s.unterhaltung(eingehend)["erledigt"] is True
    antwort = await client.post(f"/api/unterhaltungen/{eingehend}/erledigt", json={"erledigt": False}, headers=MIT)
    assert (await antwort.json())["unterhaltung"]["erledigt"] is False
    # Falsche Lage und falsche Eingaben
    assert (await client.post(f"/api/unterhaltungen/{eingehend}/wartend", json={"wartend": True}, headers=MIT)).status == 400
    assert (await client.post(f"/api/unterhaltungen/{ausgehend}/erledigt", json={"erledigt": True}, headers=MIT)).status == 400
    assert (await client.post(f"/api/unterhaltungen/{ausgehend}/wartend", json={}, headers=MIT)).status == 400
    assert (await client.post(f"/api/unterhaltungen/{ausgehend}/wartend", json={"wartend": True, "x": 1}, headers=MIT)).status == 400
    assert (await client.post(f"/api/unterhaltungen/{ausgehend}/wartend", json={"wartend": "ja"}, headers=MIT)).status == 400
    assert (await client.post("/api/unterhaltungen/9999/erledigt", json={"erledigt": True}, headers=MIT)).status == 404


async def test_ohne_sitzung_ist_keine_der_adressen_nutzbar(dienst):
    client, s, konto = dienst
    n = mail(s, konto, "bert@beirat.example", "Hallo", zeit=vor(tage=3))["unterhaltung"]
    o = mail(s, konto, "anna@beirat.example", "Ja.", zeit=vor(tage=3), ausgehend=True)["unterhaltung"]
    unbekannt = await client.post("/api/gibt-es-nicht", json={})
    assert unbekannt.status == 401
    for pfad, koerper in ((f"/api/unterhaltungen/{o}/wartend", {"wartend": True}), (f"/api/unterhaltungen/{n}/erledigt", {"erledigt": True})):
        for koepfe in ({}, {"Authorization": "Bearer falsch"}, {"Authorization": SCHLUESSEL}):
            antwort = await client.post(pfad, json=koerper, headers=koepfe)
            assert antwort.status == 401 and await antwort.read() == await unbekannt.read()
    assert s.unterhaltung(o)["wartend"] is False and s.unterhaltung(n)["erledigt"] is False
