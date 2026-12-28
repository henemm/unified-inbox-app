"""Fahrtenschreiber der Web-App (#444): Was der Dienst annimmt, was er ablegt, wie lange. Alle Daten sind erfunden.

Der Browser-Teil (hängende Anfrage kommt beim Dienst an, kein Inhalt auf dem Gerät) steht in
`test_oberflaeche_fahrtenschreiber.py`."""
import json
from datetime import datetime, timedelta, timezone

import pytest

from inbox import geraeteprotokoll as g
from inbox.dienst import SPEICHER, app_bauen
from inbox.einstellungen import Einstellungen
from inbox.speicher import Speicher
from test_dienst import MIT, SCHLUESSEL

GERAET = "3f2a9c1e-7b64-4d0a-9a55-0c1d2e3f4a5b"
T0 = 1_798_000_000_000  # Millisekunden, Ende 2026


def zeile(s, art="req", t=T0, **daten):
    return {"s": s, "t": t + s, "k": art, "d": daten}


# ---- Pfad: nie Suchteil, nie Kennungen -------------------------------------------------------------------------

@pytest.mark.parametrize("roh, rein", [
    ("/api/stand", "/api/stand"),
    ("/api/stand?q=Lindenhof+Rechnung", "/api/stand"),
    ("/api/unterhaltungen/42/verlauf?x=1", "/api/unterhaltungen/:id/verlauf"),
    ("/api/personen/17", "/api/personen/:id"),
    ("/api/personen/Anna-Beispiel", "/api/personen/:id"),
    ("/api/suche?q=geheim#teil", "/api/suche"),
    ("/api/eingang/bereiche", "/api/eingang/bereiche"),
    ("/", "/"),
])
def test_pfad_ohne_suchteil_und_kennungen(roh, rein):
    assert g.pfad_ohne_inhalt(roh) == rein


@pytest.mark.parametrize("roh", [None, 5, "api/stand", "https://x.example/api/stand", "/a/" * 20, "/" + "a" * 400])
def test_was_kein_pfad_ist_wird_zum_fragezeichen(roh):
    assert g.pfad_ohne_inhalt(roh) == "?"


# ---- Zulassung: nur Technik kommt durch ------------------------------------------------------------------------

def test_kein_inhalt_gelangt_ins_protokoll():
    """Selbst wenn eine Seite (oder jemand mit Sitzung) Inhalt schickt, fällt er weg: Suchteil, Kennungen im Pfad, Namen, Texte."""
    roh = [
        zeile(1, "req", p="/api/suche?q=Mietvertrag+Anna", m="GET", ms=120, r=200, name="Anna Beispiel", text="Hallo Anna"),
        zeile(2, "req", p="/api/unterhaltungen/4711/verlauf", m="POST", ms=30, r=401),
        zeile(3, "fehler", at="app.js:1234", m="Anna Beispiel hat geschrieben"),
        zeile(4, "start", v="ab12cd34ef56", online=True, standalone=False, sw=True, nutzer="anna@beispiel.example"),
        {"s": 5, "t": T0, "k": "nachricht", "d": {"text": "Hallo"}},  # unbekannte Art
        {"s": 6, "t": T0, "k": "req", "d": {"p": "/api/stand", "r": "Anna Beispiel"}},  # r ist weder Status noch Fehlerart
    ]
    geraet, rein = g.bereinigen(GERAET, roh)
    gesamt = json.dumps(rein)
    for inhalt in ("Mietvertrag", "Anna", "4711", "Hallo", "beispiel.example", "Beispiel"):
        assert inhalt not in gesamt, inhalt
    assert [z["k"] for z in rein] == ["req", "req", "fehler", "start", "req"]
    assert rein[0]["d"] == {"p": "/api/suche", "m": "GET", "ms": 120, "r": 200}
    assert rein[1]["d"]["p"] == "/api/unterhaltungen/:id/verlauf"
    assert rein[2]["d"] == {"at": "app.js:1234"}
    assert rein[3]["d"] == {"v": "ab12cd34ef56", "online": True, "standalone": False, "sw": True}
    assert rein[4]["d"] == {"p": "/api/stand"}


def test_fehler_und_unbehandelte_zusagen_tragen_nur_stelle_und_art():
    """JavaScript-Fehler (#482): Stelle (Datei:Zeile) und Art des Fehlers aus fester Liste; nie sein Text."""
    roh = [
        zeile(1, "fehler", at="app.js:12", n="TypeError", text="Anna Beispiel", message="Mietvertrag"),
        zeile(2, "zusage", at="app.js:99", n="RangeError", stack="at Anna (app.js:1:1)"),
        zeile(3, "zusage", at="Anna Beispiel:3", n="Anna Beispiel"),  # weder Stelle noch Art sind zugelassen
        zeile(4, "fehler", n="TypeError: Anna hat geschrieben"),
    ]
    _, rein = g.bereinigen(GERAET, roh)
    assert [z["d"] for z in rein] == [
        {"at": "app.js:12", "n": "TypeError"}, {"at": "app.js:99", "n": "RangeError"}, {}, {}]
    assert "Anna" not in json.dumps(rein) and "Mietvertrag" not in json.dumps(rein)


def test_ungueltige_sendungen_werden_abgelehnt():
    assert g.bereinigen("Anna Beispiel", []) is None  # keine zufällige Kennung des Geräts
    assert g.bereinigen("kurz", []) is None
    assert g.bereinigen(GERAET, "nichts") is None
    assert g.bereinigen(GERAET, [zeile(i) for i in range(g.JE_SENDUNG + 1)]) is None
    assert g.bereinigen(GERAET, [zeile(i) for i in range(1, g.JE_SENDUNG + 1)]) is not None


def test_eine_schlechte_zeile_verwirft_die_uebrigen_nicht():
    roh = ["text", 5, None, {"s": 0, "t": T0, "k": "req"}, {"s": 1, "t": 5, "k": "req"}, {"s": True, "t": T0, "k": "req"},
           zeile(2, "netz", z="weg"), zeile(3, "netz", z="Anna")]
    _, rein = g.bereinigen(GERAET, roh)
    assert [(z["s"], z["d"]) for z in rein] == [(2, {"z": "weg"}), (3, {})]


@pytest.mark.parametrize("wert, bleibt", [(200, True), (503, True), ("zeit", True), ("abbruch", True), ("netz", True),
                                          (99, False), (600, False), ("Anna", False), (True, False), (2.5, False)])
def test_ergebnis_ist_status_oder_art_des_fehlers(wert, bleibt):
    _, rein = g.bereinigen(GERAET, [zeile(1, "req", p="/api/stand", r=wert)])
    assert ("r" in rein[0]["d"]) is bleibt


# ---- Ablage und Aufräumen nach 7 Tagen -------------------------------------------------------------------------

def text(jetzt):
    return jetzt.strftime("%Y-%m-%dT%H:%M:%SZ")


JETZT = datetime(2026, 12, 27, 12, 0, 0, tzinfo=timezone.utc)


def ablegen(speicher, geraet, zeilen, jetzt):
    return speicher.geraeteprotokoll_ablegen(geraet, g.bereinigen(geraet, zeilen)[1], text(jetzt), g.TAGE, g.HOECHSTENS)


def test_dieselbe_zeile_zweimal_ergibt_eine(speicher):
    assert ablegen(speicher, GERAET, [zeile(1, "netz", z="weg"), zeile(2, "netz", z="da")], JETZT) == 2
    assert ablegen(speicher, GERAET, [zeile(2, "netz", z="da"), zeile(3, "online")], JETZT) == 1
    assert [r["s"] for r in speicher.geraeteprotokoll(7, text(JETZT))] == [1, 2, 3]


def test_nach_sieben_tagen_ist_alles_weg(speicher):
    ablegen(speicher, GERAET, [zeile(1, "netz", z="weg")], JETZT - timedelta(days=g.TAGE, seconds=1))
    ablegen(speicher, GERAET, [zeile(2, "netz", z="da")], JETZT - timedelta(days=g.TAGE - 1))
    # Kommt eine Sendung, fällt Älteres als 7 Tage weg, auch wenn es nur noch dort lag.
    ablegen(speicher, GERAET, [zeile(3, "online")], JETZT)
    assert [r["s"] for r in speicher.db.execute("SELECT s FROM geraeteprotokoll ORDER BY s")] == [2, 3]
    ablegen(speicher, GERAET, [zeile(4, "online")], JETZT + timedelta(days=g.TAGE - 1, hours=1))
    assert [r["s"] for r in speicher.db.execute("SELECT s FROM geraeteprotokoll ORDER BY s")] == [3, 4]


def test_aufraeumen_ohne_neue_sendung(speicher):
    ablegen(speicher, GERAET, [zeile(1, "online")], JETZT - timedelta(days=g.TAGE, seconds=1))
    ablegen(speicher, "9e8d7c6b-5a49-4382-b1a0-f9e8d7c6b5a4", [zeile(1, "online")], JETZT - timedelta(days=1))
    speicher.geraeteprotokoll_aufraeumen(text(JETZT), g.TAGE)
    assert [r["geraet"] for r in speicher.db.execute("SELECT geraet FROM geraeteprotokoll")] == ["9e8d7c6b-5a49-4382-b1a0-f9e8d7c6b5a4"]


def test_die_gesamtmenge_ist_begrenzt_die_aeltesten_fallen_zuerst(speicher):
    zeilen = [g.bereinigen(GERAET, [zeile(i)])[1][0] for i in range(1, 11)]
    speicher.geraeteprotokoll_ablegen(GERAET, zeilen, text(JETZT), g.TAGE, 4)
    assert [r["s"] for r in speicher.db.execute("SELECT s FROM geraeteprotokoll ORDER BY s")] == [7, 8, 9, 10]


def test_nur_technik_steht_in_der_datenbank(speicher):
    ablegen(speicher, GERAET, [zeile(1, "req", p="/api/suche?q=Mietvertrag", m="GET", ms=5, r=200)], JETZT)
    roh = json.dumps([tuple(r) for r in speicher.db.execute("SELECT * FROM geraeteprotokoll")])
    assert "Mietvertrag" not in roh and "/api/suche" in roh


# ---- Annahme am Dienst -----------------------------------------------------------------------------------------

@pytest.fixture
async def dienst(aiohttp_client, speicher):
    app = app_bauen(Einstellungen(daten=":memory:", schluessel=SCHLUESSEL), speicher)
    return await aiohttp_client(app)


async def test_ohne_zugang_wird_nichts_angenommen(dienst, speicher):
    antwort = await dienst.post("/api/geraeteprotokoll", json={"geraet": GERAET, "zeilen": [zeile(1, "online")]})
    assert antwort.status == 401
    assert speicher.db.execute("SELECT COUNT(*) FROM geraeteprotokoll").fetchone()[0] == 0


async def test_mit_zugang_wird_angenommen_und_gefiltert(dienst, speicher):
    roh = [zeile(1, "req", p="/api/suche?q=Mietvertrag", m="POST", ms=7000, r="zeit"), zeile(2, "haengt", p="/api/heute", ms=5100, online=True)]
    antwort = await dienst.post("/api/geraeteprotokoll", json={"geraet": GERAET, "zeilen": roh}, headers=MIT)
    assert antwort.status == 200 and await antwort.json() == {"neu": 2}
    zeilen = [(r["art"], json.loads(r["daten"])) for r in speicher.db.execute("SELECT * FROM geraeteprotokoll ORDER BY s")]
    assert zeilen == [("req", {"p": "/api/suche", "m": "POST", "ms": 7000, "r": "zeit"}), ("haengt", {"p": "/api/heute", "ms": 5100, "online": True})]
    wieder = await dienst.post("/api/geraeteprotokoll", json={"geraet": GERAET, "zeilen": roh}, headers=MIT)
    assert await wieder.json() == {"neu": 0}


@pytest.mark.parametrize("koerper", [{}, {"geraet": GERAET}, {"geraet": "Anna", "zeilen": []}, {"geraet": GERAET, "zeilen": "x"},
                                     {"geraet": GERAET, "zeilen": [], "extra": 1}, [1, 2]])
async def test_ungueltige_sendung_ist_eine_eingabe_und_nichts_wird_abgelegt(dienst, speicher, koerper):
    antwort = await dienst.post("/api/geraeteprotokoll", json=koerper, headers=MIT)
    assert antwort.status == 400
    assert speicher.db.execute("SELECT COUNT(*) FROM geraeteprotokoll").fetchone()[0] == 0
