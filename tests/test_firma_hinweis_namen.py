"""Claude schlägt auf der Firmenseite saubere Namen für Ansprechpartner vor (#747, Teil 3), wo die feste Regel nichts erkennt; erst
„Übernehmen“ benennt um, über dieselbe Methode wie an der Person, „Rückgängig“ stellt den alten Namen her. Alle Daten sind erfunden."""
import pytest

from inbox import eingang, konnektor
from test_firma_hinweis import fertig, verlauf
from test_firmen_zusammenlegen import A, fehler
from test_personen import mail, person_von, welt  # noqa: F401 – Fixture

FRAGE = "Hinter vielen Namen steht noch das Team, entferne das bitte."
MIRA, TOM = "Mira Beispiel Team Nord", "Tom Muster Team Nord"


@pytest.fixture
def firma(welt):
    s, konten = welt
    p = {}
    for name, adresse in ((MIRA, "mira@" + A), (TOM, "tom@" + A), ("Vera Still Team Nord", "vera@" + A), ("Kai Berg", "kai@fern.example")):
        mail(s, konten["mail"], adresse, "Hallo zum Angebot", name=name)
        p[name.split()[0]] = person_von(s, adresse)["id"]
    f = s.firma_anlegen({"name": "Nordwind", "adressen": [A], "personen": [{"person": p[n]} for n in ("Mira", "Tom", "Vera")]})["firma"]["id"]
    s.person_aendern(p["Vera"], {"nicht_fuer_claude": True})
    return s, konten["mail"], f, p


@pytest.fixture
def vorschlag(firma):
    s, _, f, p = firma
    h = s.firma_hinweis_geben(f, FRAGE)["id"]
    s.firma_hinweis_vorschlagen(h, "person_name", person=p["Mira"], name="Mira Beispiel")
    s.firma_hinweis_vorschlagen(h, "person_name", person=p["Tom"], name="Tom Muster")
    fertig(s, h)
    return s, f, p, h


def namen(s):
    return [tuple(z) for z in s.db.execute("SELECT id, name, namensschluessel FROM personen ORDER BY id")]


def offene_paare(s):
    return [tuple(z) for z in s.db.execute("SELECT person_a, person_b, grund, stand FROM vorschlaege ORDER BY 1, 2, 3")]


def test_die_karte_nennt_alten_und_neuen_namen_und_aendert_noch_nichts(firma):
    s, _, f, p = firma
    vorher = namen(s)
    h = s.firma_hinweis_geben(f, FRAGE)["id"]
    s.firma_hinweis_vorschlagen(h, "person_name", person=p["Mira"], name="Mira B.")
    s.firma_hinweis_vorschlagen(h, "person_name", person=p["Tom"], name="Tom Muster")
    s.firma_hinweis_vorschlagen(h, "person_name", person=p["Mira"], name="Mira Beispiel")  # dieselbe Person: ersetzt an ihrem Platz
    assert [(v["art"], v["text"]) for v in verlauf(s, f)[0]["vorschlag"]] == [
        ("person_name", f"{MIRA} → Mira Beispiel"), ("person_name", f"{TOM} → Tom Muster")]
    assert namen(s) == vorher


def test_uebernehmen_und_rueckgaengig(vorschlag):
    s, f, p, h = vorschlag
    vorher = namen(s)
    s.hinweis_uebernehmen(h)
    assert [x["name"] for x in s.firma(f)["personen"]] == ["Mira Beispiel", "Tom Muster", "Vera Still Team Nord"]
    assert s.db.execute("SELECT name FROM kennungen WHERE wert = ?", ("mira@" + A,)).fetchone()[0] == MIRA  # aus der Quelle bleibt er
    s.hinweis_rueckgaengig(h)
    assert namen(s) == vorher
    s.hinweis_uebernehmen(h)  # und noch einmal
    assert s.person(p["Mira"])["name"] == "Mira Beispiel"


def test_rueckgaengig_nimmt_auch_die_frage_dieselbe_person_mit(firma):
    s, konto, f, p = firma
    mail(s, konto, "mira@privat.example", "Hallo", name="Mira Beispiel")
    h = s.firma_hinweis_geben(f, FRAGE)["id"]
    s.firma_hinweis_vorschlagen(h, "person_name", person=p["Mira"], name="Mira Beispiel")
    fertig(s, h)
    vorher = offene_paare(s)
    s.hinweis_uebernehmen(h)
    assert [z[2:] for z in offene_paare(s) if z not in vorher] == [("gleicher_name", "offen")]  # nur gefragt, nichts zusammengeführt
    s.hinweis_rueckgaengig(h)
    assert offene_paare(s) == vorher


def test_nur_ansprechpartner_dieser_firma_die_claude_sehen_darf(firma):
    s, _, f, p = firma
    h = s.firma_hinweis_geben(f, FRAGE)["id"]
    for wer in (p["Kai"], p["Vera"], 99999):
        with fehler("unbekannt"):
            s.firma_hinweis_vorschlagen(h, "person_name", person=wer, name="Neu Name")
    for angaben in ({"person": p["Mira"]}, {"name": "Mira Beispiel"}, {"person": p["Mira"], "name": "Mira", "rolle": "x"},
                    {"person": p["Mira"], "name": MIRA}):  # derselbe Name ist keine Änderung
        with fehler("eingabe"):
            s.firma_hinweis_vorschlagen(h, "person_name", **angaben)
    with fehler("name"):
        s.firma_hinweis_vorschlagen(h, "person_name", person=p["Mira"], name="  ")
    assert verlauf(s, f)[0]["vorschlag"] == []


def test_uebernommen_wird_nur_was_auf_der_karte_steht(vorschlag):
    s, _, p, h = vorschlag
    s.person_aendern(p["Tom"], {"name": "Thomas Muster"})
    vorher = namen(s)
    with fehler("hinweis_geaendert"):
        s.hinweis_uebernehmen(h)
    assert namen(s) == vorher  # auch Mira nicht


def test_schon_so_benannt_haelt_die_anderen_nicht_auf(vorschlag):
    s, _, p, h = vorschlag
    s.person_aendern(p["Tom"], {"name": "Tom Muster"})
    s.hinweis_uebernehmen(h)
    assert s.person(p["Mira"])["name"] == "Mira Beispiel"
    s.hinweis_rueckgaengig(h)
    assert (s.person(p["Mira"])["name"], s.person(p["Tom"])["name"]) == (MIRA, "Tom Muster")  # Toms Name kam nicht von hier


def test_nach_nicht_fuer_claude_gilt_der_vorschlag_nicht_mehr(vorschlag):
    s, _, p, h = vorschlag
    s.person_aendern(p["Tom"], {"nicht_fuer_claude": True})
    with fehler("hinweis_nicht_fuer_claude"):
        s.hinweis_uebernehmen(h)
    assert s.person(p["Mira"])["name"] == MIRA


@pytest.mark.parametrize("seither", ("umbenannt", "aufgegangen"))
def test_rueckgaengig_lehnt_nach_spaeteren_aenderungen_ab(vorschlag, seither):
    s, _, p, h = vorschlag
    s.hinweis_uebernehmen(h)
    if seither == "umbenannt":
        s.person_aendern(p["Tom"], {"name": "Thomas Muster"})
    else:
        s.personen_zusammenfuehren(p["Kai"], p["Tom"])
    vorher = namen(s)
    with fehler("hinweis_geaendert"):
        s.hinweis_rueckgaengig(h)
    assert namen(s) == vorher


def test_zusammen_mit_anderen_aenderungen_der_firma(firma):
    s, _, f, p = firma
    h = s.firma_hinweis_geben(f, FRAGE)["id"]
    s.firma_hinweis_vorschlagen(h, "person", person=p["Kai"], rolle="Technik")
    s.firma_hinweis_vorschlagen(h, "person_name", person=p["Kai"], name="Kai Bergmann")  # kommt erst mit diesem Vorschlag dazu
    s.firma_hinweis_vorschlagen(h, "name", name="Nordwind Gruppe")
    fertig(s, h)
    vorher = s.firma(f)
    s.hinweis_uebernehmen(h)
    assert s.firma(f)["name"] == "Nordwind Gruppe" and "Kai Bergmann" in [x["name"] for x in s.firma(f)["personen"]]
    s.hinweis_rueckgaengig(h)
    assert s.firma(f) == vorher and s.person(p["Kai"])["name"] == "Kai Berg"


def test_die_regel_im_eingangslauf_laesst_beide_staende_stehen(vorschlag):
    s, _, _, h = vorschlag
    for tun in (s.hinweis_uebernehmen, s.hinweis_rueckgaengig):
        tun(h)
        vorher = namen(s)
        s.namen_bereinigen()
        assert namen(s) == vorher


def test_ueber_den_konnektor_und_im_auftrag(firma):
    s, _, f, p = firma
    h = s.firma_hinweis_geben(f, FRAGE)["id"]
    text, geliefert = konnektor.firma_aendern_vorschlagen(s, {"hinweis": h, "art": "person_name", "person": p["Mira"], "name": "Mira Beispiel"}, "de")
    assert "Vera" not in text and geliefert == {"personen": [p["Mira"]]}
    assert [v["art"] for v in verlauf(s, f)[0]["vorschlag"]] == ["person_name"]
    assert "person_name" in konnektor.WERKZEUGE["firma_aendern_vorschlagen"].schema["properties"]["art"]["enum"]
    assert "person_name" in eingang.ANWEISUNG_FIRMA_HINWEIS


def test_claude_liest_an_der_probe_nicht_ab_dass_es_jemanden_nicht_fuer_claude_gibt(firma):
    """Gegenprüfung: Heißt eine verborgene Person genau so, verbarg die Frage „Dieselbe Person?“ aus der Probe die umbenannte."""
    s, konto, f, p = firma
    mail(s, konto, "mira@privat.example", "Hallo", name="Mira Beispiel")
    s.person_aendern(person_von(s, "mira@privat.example")["id"], {"nicht_fuer_claude": True})
    h = s.firma_hinweis_geben(f, FRAGE)["id"]
    s.firma_hinweis_vorschlagen(h, "person_name", person=p["Mira"], name="Mira Beispiel")
    s.firma_hinweis_vorschlagen(h, "rolle", person=p["Mira"], rolle="Leitung")
    fertig(s, h)
    s.hinweis_uebernehmen(h)
    assert {"id": p["Mira"], "name": "Mira Beispiel", "rolle": "Leitung"} in s.firma(f)["personen"]


@pytest.mark.parametrize("neu", (("Mira Berg", MIRA), (TOM, MIRA)))  # Tom bekommt Miras alten Namen; beide tauschen
def test_rueckgaengig_laesst_keine_frage_zurueck_wenn_namen_wandern(firma, neu):
    s, _, f, p = firma
    h = s.firma_hinweis_geben(f, FRAGE)["id"]
    for wer, name in zip(("Mira", "Tom"), neu):
        s.firma_hinweis_vorschlagen(h, "person_name", person=p[wer], name=name)
    fertig(s, h)
    vorher = namen(s), offene_paare(s)
    s.hinweis_uebernehmen(h)
    s.hinweis_rueckgaengig(h)
    assert (namen(s), offene_paare(s)) == vorher


def test_spaeter_eingetroffene_namensgleiche_werden_nach_rueckgaengig_nicht_mehr_gefragt(vorschlag, welt):
    s, _, _, h = vorschlag
    vorher = offene_paare(s)
    s.hinweis_uebernehmen(h)
    mail(s, welt[1]["mail"], "mira@privat.example", "Hallo", name="Mira Beispiel")
    assert offene_paare(s) != vorher
    s.hinweis_rueckgaengig(h)
    assert offene_paare(s) == vorher


def test_rueckgaengig_erst_nach_dem_trennen_wenn_jemand_gleichen_namens_aufging(vorschlag, welt):
    s, _, p, h = vorschlag
    mail(s, welt[1]["mail"], "mira@privat.example", "Hallo", name="Mira Beispiel")
    s.hinweis_uebernehmen(h)
    s.personen_zusammenfuehren(p["Mira"], person_von(s, "mira@privat.example")["id"])
    with fehler("hinweis_geaendert"):
        s.hinweis_rueckgaengig(h)
    s.zusammenfuehrung_zuruecknehmen(s.db.execute("SELECT MAX(id) FROM zusammenfuehrungen").fetchone()[0])
    s.hinweis_rueckgaengig(h)
    assert s.person(p["Mira"])["name"] == MIRA


@pytest.mark.parametrize("name", ("Mira → Tom", "Mira\nBeispiel", "Mira\u202eBeispiel", "Mira\u200bBeispiel"))
def test_namen_die_die_karte_verfaelschen_lehnt_der_dienst_ab(firma, name):
    s, _, f, p = firma
    h = s.firma_hinweis_geben(f, FRAGE)["id"]
    with fehler("name"):
        s.firma_hinweis_vorschlagen(h, "person_name", person=p["Mira"], name=name)
