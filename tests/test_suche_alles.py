"""Ein Suchfeld für Unterhaltungen, Personen und Termine, Teil im Dienst (Issue #92, AC-1 bis AC-8). Alle Daten sind erfunden."""
from pathlib import Path

import pytest

from inbox import speicher as speicher_modul
from inbox.dienst import app_bauen
from inbox.einstellungen import Einstellungen
from inbox.regeln import Fehler

SCHLUESSEL = "nur-fuer-tests-erfunden-0123456789abcdef"
MIT = {"Authorization": "Bearer " + SCHLUESSEL}
WURZEL = Path(__file__).resolve().parent.parent
JETZT = "2026-11-20T12:00:00Z"  # mitten im Beispielmonat


def namen(ergebnis: dict, art: str) -> list[str]:
    feld = "name" if art == "personen" else "titel"
    return [t[feld] for t in ergebnis[art]["treffer"]]


def kalender(speicher, kurzname: str = "kal-test", ausnahme: bool = False) -> int:
    return speicher.konto_anlegen({"kanal": "kalender", "kurzname": kurzname, "bezeichnung": "Kalender Test",
                                   "nicht_fuer_claude": ausnahme})["id"]


def termin(speicher, konto: int, kennung: str, titel: str, beginn: str, **kw) -> int:
    roh = {"kennung": kennung + "@kalender.example", "titel": titel, "beginn": beginn, "ende": beginn, **kw}
    ergebnis = speicher.termin_aufnehmen(konto, roh)
    assert ergebnis["aufgenommen"]
    return ergebnis["termin"]


def person(speicher, name: str, mail: str, merkmale=(), **kw) -> int:
    nummer = speicher.person_anlegen({"name": name, "kennungen": [{"art": "mail", "wert": mail}], **kw})["id"]
    if merkmale:
        speicher.person_aendern(nummer, {"merkmale": list(merkmale)})
    return nummer


# ---- AC-1 ------------------------------------------------------------------------------------------------------------

def test_ac1_ein_name_findet_person_nachrichten_und_termine(monat):
    speicher, nummern = monat
    ergebnis = speicher.suche_alles("Albrecht", jetzt=JETZT)
    assert set(ergebnis) == {"nachrichten", "personen", "termine", "linkedin"}
    assert ergebnis["nachrichten"] == speicher.suche("Albrecht") and ergebnis["nachrichten"]["treffer"]
    assert nummern["personen"]["Jonas Albrecht"] in [p["id"] for p in ergebnis["personen"]["treffer"]]
    assert "Baubesprechung Lindenhof" in namen(ergebnis, "termine")
    jonas = next(p for p in ergebnis["personen"]["treffer"] if p["id"] == nummern["personen"]["Jonas Albrecht"])
    liste = next(p for p in speicher.personen_liste() if p["id"] == jonas["id"])
    assert {k: jonas[k] for k in ("id", "name", "kanaele", "letzter")} == liste
    assert "name" in jonas["gefunden_in"]


# ---- AC-2 ------------------------------------------------------------------------------------------------------------

def test_ac2_personen_ueber_namen_kennungen_und_merkmale(speicher):
    zoe = person(speicher, "Zoë Brückner", "zoe@werkstatt-nord.example")
    karl = person(speicher, "Karl Dorn", "karl@brueckner-werkstatt.example")
    lena = person(speicher, "Lena Feld", "lena@feld.example", merkmale=["Brücknerverein"])
    person(speicher, "Otto Ganz", "otto@ganz.example")
    ergebnis = speicher.suche_alles("BRÜCKNER", jetzt=JETZT)
    treffer = ergebnis["personen"]["treffer"]
    assert [p["id"] for p in treffer][0] == zoe and {p["id"] for p in treffer} == {zoe, lena}
    # „brueckner“ in der Adresse trifft nur das Wort, wie es dasteht
    assert [p["id"] for p in speicher.suche_alles("brueckner")["personen"]["treffer"]] == [karl]
    assert treffer[0]["gefunden_in"] == ["name"] and treffer[1]["gefunden_in"] == ["merkmal"]
    # Akzente und Groß- und Kleinschreibung spielen keine Rolle
    assert [p["id"] for p in speicher.suche_alles("zoe")["personen"]["treffer"]] == [zoe]
    assert [p["id"] for p in speicher.suche_alles("Brückner-Werkstatt")["personen"]["treffer"]] == [zoe]
    # Mehrere Wörter: alle müssen vorkommen, in irgendeinem Feld
    gemischt = speicher.suche_alles("zoe nord")["personen"]["treffer"]
    assert [p["id"] for p in gemischt] == [zoe] and gemischt[0]["gefunden_in"] == ["name", "kennung"]
    assert speicher.suche_alles("zoe karl")["personen"]["treffer"] == []


def test_ac2_namenstreffer_vor_kennungstreffern(speicher):
    kennung = person(speicher, "Paul Hecht", "paul@marlene-weber.example")
    name = person(speicher, "Marlene Weber", "mw@post.example")
    assert [p["id"] for p in speicher.suche_alles("marlene")["personen"]["treffer"]] == [name, kennung]


# ---- AC-3 ------------------------------------------------------------------------------------------------------------

def test_ac3_termine_ueber_titel_ort_veranstalter_teilnehmer(speicher):
    konto = kalender(speicher)
    termin(speicher, konto, "t1", "Quittenfest Vorbereitung", "2026-11-10T10:00:00Z")
    termin(speicher, konto, "t2", "Abendessen", "2026-11-15T18:00:00Z",
           teilnehmer=[{"art": "mail", "wert": "kasse@quittenfest.example", "name": "Kasse"}])
    termin(speicher, konto, "t3", "Aufbau", "2026-12-05T08:00:00Z", ort="Quittenwiese, Quittenfest-Zelt")
    termin(speicher, konto, "t4", "Treffen", "2026-11-25T09:00:00Z",
           veranstalter={"art": "mail", "wert": "verein@obst.example", "name": "Quittenfest Verein"})
    termin(speicher, konto, "t5", "Quittenfest abgesagt", "2026-11-28T09:00:00Z", abgesagt=True)
    termin(speicher, konto, "t6", "Anderes", "2026-11-29T09:00:00Z")
    ergebnis = speicher.suche_alles("quittenfest", jetzt=JETZT)
    # Kommende nach Beginn aufsteigend, dann die vergangenen, neueste zuerst; der abgesagte fehlt
    assert namen(ergebnis, "termine") == ["Treffen", "Aufbau", "Abendessen", "Quittenfest Vorbereitung"]
    assert ergebnis["termine"]["mehr"] is False
    form = next(t for t in speicher.termine() if t["titel"] == "Treffen")
    assert ergebnis["termine"]["treffer"][0] == form


# ---- AC-4 ------------------------------------------------------------------------------------------------------------

def test_ac4_vergessene_person_wird_nirgends_gefunden(speicher):
    konto = kalender(speicher)
    wanda = person(speicher, "Wanda Quaste", "wanda@quaste.example")
    termin(speicher, konto, "t1", "Abstimmung", "2026-11-25T09:00:00Z",
           teilnehmer=[{"art": "mail", "wert": "wanda@quaste.example", "name": "Wanda Quaste"}])
    termin(speicher, konto, "t2", "Rückfrage", "2026-11-26T09:00:00Z",
           veranstalter={"art": "mail", "wert": "wanda@quaste.example", "name": "Wanda Quaste"})
    vorher = speicher.suche_alles("quaste", jetzt=JETZT)
    assert [p["id"] for p in vorher["personen"]["treffer"]] == [wanda] and len(vorher["termine"]["treffer"]) == 2
    speicher.person_vergessen(wanda)
    for fuer_claude in (False, True):
        nachher = speicher.suche_alles("quaste", jetzt=JETZT, fuer_claude=fuer_claude)
        assert nachher["personen"] == {"treffer": [], "mehr": False}
        assert nachher["termine"] == {"treffer": [], "mehr": False}
    assert speicher.suche_alles("Wanda", jetzt=JETZT)["termine"]["treffer"] == []


# ---- AC-5 ------------------------------------------------------------------------------------------------------------

def test_ac5_fuer_claude_fehlt_verborgenes(monat):
    speicher, nummern = monat
    ausgenommen = kalender(speicher, "kal-geheim", ausnahme=True)
    termin(speicher, ausgenommen, "g1", "Voss Jahresgespräch", "2026-11-25T09:00:00Z")
    betreiber = speicher.suche_alles("Voss", jetzt=JETZT)
    claude = speicher.suche_alles("Voss", jetzt=JETZT, fuer_claude=True)
    helene = nummern["personen"]["Dr. Helene Voss"]
    assert helene in [p["id"] for p in betreiber["personen"]["treffer"]]
    assert helene not in [p["id"] for p in claude["personen"]["treffer"]]
    assert {"Besprechung Steuererklärung", "Voss Jahresgespräch"} <= set(namen(betreiber, "termine"))
    assert not {"Besprechung Steuererklärung", "Voss Jahresgespräch"} & set(namen(claude, "termine"))
    assert claude["nachrichten"] == speicher.suche("Voss", fuer_claude=True)
    assert betreiber["nachrichten"] == speicher.suche("Voss")
    assert len(claude["nachrichten"]["treffer"]) < len(betreiber["nachrichten"]["treffer"])


# ---- AC-6 ------------------------------------------------------------------------------------------------------------

def test_ac6_anzahl_begrenzt_jede_art_und_mehr(speicher):
    konto = kalender(speicher)
    for i in range(3):
        person(speicher, f"Hanna Kiesel {i}", f"hanna{i}@kiesel.example")
        termin(speicher, konto, f"k{i}", f"Kiesel Runde {i}", f"2026-11-2{i}T09:00:00Z")
    ergebnis = speicher.suche_alles("kiesel", anzahl=2, jetzt=JETZT)
    assert len(ergebnis["personen"]["treffer"]) == 2 and ergebnis["personen"]["mehr"] is True
    assert len(ergebnis["termine"]["treffer"]) == 2 and ergebnis["termine"]["mehr"] is True
    alle = speicher.suche_alles("kiesel", anzahl=3, jetzt=JETZT)
    assert alle["personen"]["mehr"] is False and alle["termine"]["mehr"] is False
    assert len(alle["personen"]["treffer"]) == 3 and len(alle["termine"]["treffer"]) == 3


@pytest.mark.parametrize("eingabe, code", [("", "suche_leer"), ("  ** ", "suche_leer"), (None, "suche_leer"),
                                           ("a b c d e f g h i j k", "suche_lang")])
def test_ac6_fehler_wie_bei_suche(speicher, eingabe, code):
    with pytest.raises(Fehler) as alles:
        speicher.suche_alles(eingabe)
    with pytest.raises(Fehler) as suche:
        speicher.suche(eingabe)
    assert alles.value.code == suche.value.code == code


# ---- AC-7 ------------------------------------------------------------------------------------------------------------

@pytest.fixture
async def dienst(aiohttp_client, monat):
    speicher, nummern = monat
    return await aiohttp_client(app_bauen(Einstellungen(daten=":memory:", schluessel=SCHLUESSEL), speicher)), speicher, nummern


def stand(speicher) -> list[str]:
    return list(speicher.db.iterdump())


async def test_ac7_get_und_post_wie_suche_ohne_aenderung(dienst):
    client, speicher, nummern = dienst
    vorher = stand(speicher)
    antwort = await client.get("/api/suche/alles?q=Albrecht", headers=MIT)
    assert antwort.status == 200, await antwort.text()
    daten = await antwort.json()
    assert set(daten) == {"nachrichten", "personen", "termine", "linkedin"}
    assert nummern["personen"]["Jonas Albrecht"] in [p["id"] for p in daten["personen"]["treffer"]]
    assert daten["nachrichten"] == speicher.suche("Albrecht")
    begrenzt = await (await client.get("/api/suche/alles?q=Albrecht&anzahl=1", headers=MIT)).json()
    assert len(begrenzt["nachrichten"]["treffer"]) == 1 and len(begrenzt["personen"]["treffer"]) <= 1
    post = await client.post("/api/suche/alles", json={"q": "Albrecht"}, headers=MIT)
    assert post.status == 200, await post.text()
    inhalt = await post.json()
    assert inhalt["personen"] == daten["personen"] and inhalt["termine"] == daten["termine"]
    assert all("\x02" in t["auszug"] for t in inhalt["nachrichten"]["treffer"])  # markiert wie POST /api/suche
    assert stand(speicher) == vorher


async def test_ac7_anmeldung_und_eingaben(dienst):
    client, _, _ = dienst
    assert (await client.get("/api/suche/alles?q=Albrecht")).status == 401
    assert (await client.post("/api/suche/alles", json={"q": "Albrecht"})).status == 401
    for pfad, code in (("/api/suche/alles", "suche_leer"), ("/api/suche/alles?q=", "suche_leer"),
                       ("/api/suche/alles?q=a+b+c+d+e+f+g+h+i+j+k", "suche_lang")):
        antwort = await client.get(pfad, headers=MIT)
        assert antwort.status == 400 and (await antwort.json())["fehler"] == code
    for inhalt in ({"q": ""}, {"q": "a", "x": 1}, [], {"q": 5}):
        assert (await client.post("/api/suche/alles", json=inhalt, headers=MIT)).status == 400
    assert (await client.get("/api/suche/alles?q=a&x=1", headers=MIT)).status == 400


# ---- AC-8 ------------------------------------------------------------------------------------------------------------

def test_ac8_keine_neue_stufe_und_doku():
    assert len(speicher_modul.SCHEMA) >= 18  # #92 fügte keine Stufe hinzu; spätere Aufgaben dürfen welche anfügen
    doku = "".join((WURZEL / "docs" / name).read_text(encoding="utf-8") for name in ("architektur.md", "konnektor.md", "web-app.md")
                   if (WURZEL / "docs" / name).exists())
    assert "/api/suche/alles" in doku
