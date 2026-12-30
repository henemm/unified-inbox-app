"""Claude schlägt das Zusammenlegen zweier Firmen vor (#741): Der Betreiber sagt es auf der Firmenseite, die Firma dieser Seite bleibt;
erst „Übernehmen“ führt es aus, „Rückgängig“ stellt beide wieder her. Alle Daten sind erfunden."""
import pytest

from inbox import eingang, konnektor
from test_firma_hinweis import fertig, verlauf
from test_firmen_zusammenlegen import A, B, abbild, fehler, paar, rollen, welt  # noqa: F401 – Fixture
from test_personen import mail, person_von

FRAGE = "Die gibt es doppelt, siehe #/personen/firmen/2"


def ohne_hinweise(s):
    return {k: v for k, v in abbild(s).items() if k not in ("hinweise", "ansichten")}


@pytest.fixture
def vorschlag(paar):
    """Der Vorschlag liegt an der ersten Firma, der Lauf ist vorbei."""
    s, _, a, b, p = paar
    h = s.firma_hinweis_geben(a, FRAGE)["id"]
    s.firma_hinweis_vorschlagen(h, "zusammenlegen", firma=b)
    fertig(s, h)
    return s, a, b, p, h


def test_die_karte_nennt_name_und_adressen_der_anderen(vorschlag):
    s, a, b, _, _ = vorschlag
    assert [(v["art"], v["text"]) for v in verlauf(s, a)[0]["vorschlag"]] == [("zusammenlegen", f"Nordwind · {B}")]
    assert {x["id"] for x in s.firmen()} == {a, b}  # nichts ändert sich vor dem Übernehmen


def test_uebernehmen_und_rueckgaengig(vorschlag):
    s, a, b, p, h = vorschlag
    vorher = abbild(s)
    s.hinweis_uebernehmen(h)
    assert [x["id"] for x in s.firmen()] == [a] and s.firma(a)["adressen"] == sorted([A, B])
    assert s.firma(b)["id"] == a and p["Vera"] in rollen(s, a) and p["Vera"] not in rollen(s, a, fuer_claude=True)
    s.hinweis_rueckgaengig(h)
    assert abbild(s) == vorher
    s.hinweis_uebernehmen(h)  # und noch einmal
    assert [x["id"] for x in s.firmen()] == [a]


def test_zusammen_mit_anderen_aenderungen_in_einem_vorschlag(paar):
    s, _, a, b, _ = paar
    h = s.firma_hinweis_geben(a, FRAGE)["id"]
    s.firma_hinweis_vorschlagen(h, "zusammenlegen", firma=b)
    s.firma_hinweis_vorschlagen(h, "name", name="Nordwind Gruppe")
    s.firma_hinweis_vorschlagen(h, "zusammenlegen", firma=b)  # noch einmal: ersetzt an seinem Platz
    with fehler("firma_adresse_vergeben"):  # die Adresse kommt schon mit
        s.firma_hinweis_vorschlagen(h, "adresse", adresse=B)
    fertig(s, h)
    assert [v["art"] for v in verlauf(s, a)[0]["vorschlag"]] == ["zusammenlegen", "name"]
    vorher = ohne_hinweise(s)
    s.hinweis_uebernehmen(h)
    assert s.firma(a)["name"] == "Nordwind Gruppe" and s.firma(a)["adressen"] == sorted([A, B])
    s.hinweis_rueckgaengig(h)
    assert ohne_hinweise(s) == vorher


def test_drei_doppelte_in_einem_vorschlag(paar):
    s, _, a, b, _ = paar
    c = s.firma_anlegen({"name": "Nordwind Service", "adressen": ["nordwind-service.example"]})["firma"]["id"]
    h = s.firma_hinweis_geben(a, "Alle drei sind dieselbe.")["id"]
    for andere in (b, c):
        s.firma_hinweis_vorschlagen(h, "zusammenlegen", firma=andere)
    fertig(s, h)
    vorher = ohne_hinweise(s)
    s.hinweis_uebernehmen(h)
    assert [x["id"] for x in s.firmen()] == [a] and len(s.firma(a)["adressen"]) == 3
    s.hinweis_rueckgaengig(h)
    assert ohne_hinweise(s) == vorher


def test_nicht_mit_sich_selbst_und_nicht_mit_unbekannten(paar):
    s, _, a, b, _ = paar
    h = s.firma_hinweis_geben(a, FRAGE)["id"]
    with fehler("firma_dieselbe"):
        s.firma_hinweis_vorschlagen(h, "zusammenlegen", firma=a)
    with fehler("unbekannt"):
        s.firma_hinweis_vorschlagen(h, "zusammenlegen", firma=99999)
    for angaben in ({}, {"firma": b, "name": "X"}):
        with fehler("eingabe"):
            s.firma_hinweis_vorschlagen(h, "zusammenlegen", **angaben)
    assert verlauf(s, a)[0]["vorschlag"] == []


def test_uebernehmen_geht_nicht_mehr_wenn_die_andere_inzwischen_weg_ist(vorschlag):
    s, a, b, _, h = vorschlag
    c = s.firma_anlegen({"name": "Beispiel GmbH"})["firma"]["id"]
    weg = s.firmen_zusammenlegen(c, b)["aenderung"]  # inzwischen in einer dritten aufgegangen: die dritte ist nicht gemeint
    vorher = abbild(s)
    with fehler("hinweis_geaendert"):
        s.hinweis_uebernehmen(h)
    assert abbild(s) == vorher
    s.firma_zuruecknehmen(weg)
    s.hinweis_uebernehmen(h)
    assert s.firma(b)["id"] == a


def test_rueckgaengig_lehnt_nach_spaeteren_aenderungen_ab(vorschlag):
    s, a, _, _, h = vorschlag
    s.hinweis_uebernehmen(h)
    s.firma_umbenennen(a, "Nordwind Holding")
    vorher = abbild(s)
    with fehler("hinweis_geaendert"):
        s.hinweis_rueckgaengig(h)
    assert abbild(s) == vorher


def test_ueber_den_konnektor_ohne_ein_wort_ueber_gesperrte_personen(paar):
    s, _, a, b, _ = paar
    h = s.firma_hinweis_geben(a, FRAGE)["id"]
    assert "Vera" not in konnektor.firma_lesen(s, {"firma": b}, "de")[0]
    text, geliefert = konnektor.firma_aendern_vorschlagen(s, {"hinweis": h, "art": "zusammenlegen", "firma": b}, "de")
    assert "Vera" not in text and geliefert == {"personen": []}
    assert [v["art"] for v in verlauf(s, a)[0]["vorschlag"]] == ["zusammenlegen"]
    schema = konnektor.WERKZEUGE["firma_aendern_vorschlagen"].schema["properties"]
    assert "zusammenlegen" in schema["art"]["enum"] and "firma" in schema


def test_der_auftrag_erklaert_das_zusammenlegen():
    a = eingang.ANWEISUNG_FIRMA_HINWEIS
    assert "zusammenlegen" in a and "#/personen/firmen/" in a and "firma_lesen" in a


def test_nie_mit_einer_fremden_firma_unter_neu_vergebener_nummer(paar):
    s, _, a, _, _ = paar
    doppelt = s.firma_anlegen({"name": "Doppelt", "adressen": ["doppelt.example"]})
    h = s.firma_hinweis_geben(a, FRAGE)["id"]
    s.firma_hinweis_vorschlagen(h, "zusammenlegen", firma=doppelt["firma"]["id"])
    fertig(s, h)
    s.firma_zuruecknehmen(doppelt["aenderung"])
    fremd = s.firma_anlegen({"name": "Ganz Andere AG", "adressen": ["anders.example"]})["firma"]["id"]
    assert fremd == doppelt["firma"]["id"]  # SQLite vergibt die Nummer neu
    with fehler("hinweis_geaendert"):
        s.hinweis_uebernehmen(h)
    assert s.firma(fremd)["name"] == "Ganz Andere AG" and s.firma(a)["adressen"] == [A]


def test_uebernommen_wird_nur_was_auf_der_karte_steht(vorschlag):
    s, a, b, _, h = vorschlag
    aenderung = s.firma_umbenennen(b, "Suedwind")["aenderung"]
    with fehler("hinweis_geaendert"):
        s.hinweis_uebernehmen(h)
    s.firma_zuruecknehmen(aenderung)
    s.hinweis_uebernehmen(h)
    assert s.firma(b)["id"] == a


def test_neue_post_haelt_rueckgaengig_auch_mit_neuer_adresse_nicht_auf(paar):
    s, konto, a, b, _ = paar
    h = s.firma_hinweis_geben(a, FRAGE)["id"]
    s.firma_hinweis_vorschlagen(h, "zusammenlegen", firma=b)
    s.firma_hinweis_vorschlagen(h, "adresse", adresse="nordwind-neu.example")
    fertig(s, h)
    vorher = ohne_hinweise(s)
    s.hinweis_uebernehmen(h)
    mail(s, konto, "nora@" + B, "Hallo, ich bin neu", name="Nora Neu")
    s.firma_fragen_suchen()
    assert person_von(s, "nora@" + B)["id"] in rollen(s, a)
    s.hinweis_rueckgaengig(h)
    assert ohne_hinweise(s) == vorher
