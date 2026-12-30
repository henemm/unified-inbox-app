"""Doppelte Firmen zusammenlegen (#741): Die eine bleibt, die andere geht in ihr auf; nichts wird gelöscht, „Rückgängig“ stellt beide
genau wie vorher wieder her. Alle Daten sind erfunden."""
import pytest

from inbox.regeln import Fehler
from test_personen import mail, person_von, welt  # noqa: F401 – Fixture

A, B = "nordwind.example", "nordwind-technik.example"


def fehler(code):
    return pytest.raises(Fehler, match=f"^{code}$")


def abbild(s):
    """Alles, was Zusammenlegen und Rückgängig berühren, ohne die Zeit der letzten Änderung und das Protokoll."""
    lesen = lambda sql: [tuple(z) for z in s.db.execute(sql)]  # noqa: E731
    return {"firmen": lesen("SELECT id, name, bezug, wer, erstellt, aufgegangen_in FROM firmen ORDER BY id"),
            "adressen": lesen("SELECT domain, firma_id FROM firma_adressen ORDER BY domain"),
            "personen": lesen("SELECT firma_id, person_id, rolle FROM firma_personen ORDER BY 1, 2"),
            "lauf": lesen("SELECT wert, id FROM einordnungen WHERE art = 'firma_lauf' AND stand = 'gilt' ORDER BY id"),
            "hinweise": lesen("SELECT id, firma_id, text, stand, antwort FROM person_hinweise ORDER BY id"),
            "ansichten": [s.firma_ansicht(f["id"]) for f in s.firmen()]}


@pytest.fixture
def paar(welt):
    """Dieselbe Firma zweimal, je Adresse eine: Tom steht in beiden (Rolle nur bei der zweiten), Ute in beiden mit verschiedener Rolle,
    Kai nur bei der zweiten, Vera (Nicht für Claude) auch."""
    s, konten = welt
    p = {}
    for name, adresse in (("Tom Reuter", "tom@" + A), ("Ute Lang", "ute@" + A), ("Kai Berg", "kai@" + B), ("Vera Still", "vera@" + B)):
        mail(s, konten["mail"], adresse, "Hallo zum Angebot", name=name)
        p[name.split()[0]] = person_von(s, adresse)["id"]
    a = s.firma_anlegen({"name": "Nordwind", "adressen": [A], "personen": [{"person": p["Tom"]}, {"person": p["Ute"], "rolle": "Leitung"}]})["firma"]["id"]
    b = s.firma_anlegen({"name": "Nordwind", "bezug": "kunde", "adressen": [B], "personen": [
        {"person": p["Tom"], "rolle": "Vertrieb"}, {"person": p["Ute"], "rolle": "Büro"}, {"person": p["Kai"], "rolle": "Technik"}, {"person": p["Vera"]}]})["firma"]["id"]
    s.person_aendern(p["Vera"], {"nicht_fuer_claude": True})
    return s, konten["mail"], a, b, p


def rollen(s, f, **mehr):
    return {x["id"]: x["rolle"] for x in s.firma(f, **mehr)["personen"]}


def beleg(s, person):
    return s.unterhaltungen(anzahl=5, person=person, fuer_claude=True)["unterhaltungen"][0]["letzte"]["id"]


def test_die_bleibende_bekommt_adressen_personen_und_den_fehlenden_bezug(paar):
    s, _, a, b, p = paar
    f = s.firmen_zusammenlegen(a, b)["firma"]
    assert (f["id"], f["name"], f["bezug"], f["adressen"]) == (a, "Nordwind", "kunde", sorted([A, B]))
    assert rollen(s, a) == {p["Tom"]: "Vertrieb", p["Ute"]: "Leitung", p["Kai"]: "Technik", p["Vera"]: ""}
    assert p["Vera"] not in rollen(s, a, fuer_claude=True)  # wandert mit, Claude erfährt nichts
    assert [x["id"] for x in s.firmen()] == [x["id"] for x in s.firmen_liste("nordwind")] == [x["id"] for x in s.firmen_liste(fuer_claude=True)] == [a]
    assert s.person_firmen(p["Kai"]) == [{"id": a, "name": "Nordwind", "bezug": "kunde", "rolle": "Technik"}]


def test_name_und_eigener_bezug_der_bleibenden_gelten(paar):
    s, _, a, b, _ = paar
    s.firma_umbenennen(a, "Nordwind Nord")
    s.firma_bezug_aendern(a, "beteiligt")
    f = s.firmen_zusammenlegen(a, b)["firma"]
    assert (f["name"], f["bezug"]) == ("Nordwind Nord", "beteiligt")


def test_die_alte_nummer_fuehrt_zur_bleibenden(paar):
    s, _, a, b, _ = paar
    s.firmen_zusammenlegen(a, b)
    assert s.firma(b)["id"] == s.firma_ansicht(b)["firma"]["id"] == s.firma(b, fuer_claude=True)["id"] == a
    assert s.firma_umbenennen(b, "Nordwind Nord")["firma"]["id"] == a
    with fehler("firma_dieselbe"):
        s.firmen_zusammenlegen(a, b)


def test_rueckgaengig_stellt_beide_genau_wieder_her(paar):
    s, _, a, b, p = paar
    s.firma_lauf_setzen(b, [{"text": "Angebot offen.", "belege": [beleg(s, p["Kai"])]}])
    s.firma_hinweis_geben(b, "Alter Hinweis an der zweiten.")
    vorher = abbild(s)
    x = s.firmen_zusammenlegen(a, b)
    assert s.firma_lauf(a)["punkte"][0]["text"] == "Angebot offen."  # gilt weiter, bis er neu geschrieben ist
    s.firma_lauf_setzen(a, [{"text": "Für beide neu.", "belege": [beleg(s, p["Kai"])]}])
    assert s.firma_zuruecknehmen(x["aenderung"])["firma"]["id"] == a
    assert abbild(s) == vorher
    s.firmen_zusammenlegen(b, a)  # danach geht es wieder, auch andersherum
    assert [f["id"] for f in s.firmen()] == [b]


def test_der_eigene_stand_der_bleibenden_kommt_beim_rueckgaengig_zurueck(paar):
    s, _, a, b, p = paar
    for f in (a, b):
        s.firma_lauf_setzen(f, [{"text": f"Stand {f}.", "belege": [beleg(s, p["Tom"])]}])
    vorher = abbild(s)
    x = s.firmen_zusammenlegen(a, b)
    s.firma_lauf_setzen(a, [{"text": "Für beide neu.", "belege": [beleg(s, p["Tom"])]}])
    s.firma_zuruecknehmen(x["aenderung"])
    assert abbild(s) == vorher


def test_rueckgaengig_nicht_nach_spaeteren_aenderungen(paar):
    s, _, a, b, p = paar
    alt = s.firma_umbenennen(b, "Nordwind Technik")
    x = s.firmen_zusammenlegen(a, b)
    with fehler("firma_reihenfolge"):  # an der aufgegangenen geht nichts mehr, solange sie es ist
        s.firma_zuruecknehmen(alt["aenderung"])
    y = s.firma_rolle_setzen(a, p["Kai"], "Leitung Technik")
    with fehler("firma_reihenfolge"):
        s.firma_zuruecknehmen(x["aenderung"])
    s.firma_zuruecknehmen(y["aenderung"])
    s.firma_zuruecknehmen(x["aenderung"])
    s.firma_zuruecknehmen(alt["aenderung"])
    assert s.firma(b)["name"] == "Nordwind"


def test_neue_post_der_zweiten_adresse_und_rueckgaengig_danach(paar):
    s, konto, a, b, p = paar
    s.db.execute("UPDATE firmen SET erstellt = '2026-01-01T00:00:00Z'")
    vorher = abbild(s)
    x = s.firmen_zusammenlegen(a, b)
    mail(s, konto, "nele@" + B, "Hallo, ich bin neu hier.", name="Nele Neu")
    nele = person_von(s, "nele@" + B)["id"]
    s.firma_fragen_suchen()
    assert nele in rollen(s, a) and s.db.execute("SELECT COUNT(*) FROM firma_fragen").fetchone()[0] == 0
    s.firma_zuruecknehmen(x["aenderung"])  # was der Dienst zuordnet, steht dem nicht im Weg
    assert abbild(s)["personen"] == vorher["personen"]
    s.firma_fragen_suchen()
    assert nele in rollen(s, b) and nele not in rollen(s, a)


def test_wer_geloest_war_oder_nie_dabei_kommt_nicht_von_selbst_zurueck(paar):
    s, konto, a, b, p = paar
    mail(s, konto, "olaf@" + B, "Hallo", name="Olaf Alt")
    s.db.execute("UPDATE firmen SET erstellt = '2026-01-01T00:00:00Z' WHERE id = ?", (a,))
    s.db.execute("UPDATE firmen SET erstellt = '2026-06-01T00:00:00Z' WHERE id = ?", (b,))
    s.db.execute("UPDATE personen SET erstellt = '2026-03-01T00:00:00Z' WHERE id = ?", (person_von(s, "olaf@" + B)["id"],))  # vor der zweiten Firma
    s.firma_person_loesen(b, p["Kai"])
    s.firmen_zusammenlegen(a, b)
    vorher = rollen(s, a)
    s.firma_fragen_suchen()
    assert rollen(s, a) == vorher and p["Kai"] not in vorher


def test_zusammengefuehrte_personen_stehen_nur_einmal_da(paar):
    s, _, a, b, p = paar
    s.personen_zusammenfuehren(p["Ute"], p["Kai"])
    vorher = abbild(s)
    x = s.firmen_zusammenlegen(a, b)
    assert rollen(s, a) == {p["Tom"]: "Vertrieb", p["Ute"]: "Leitung", p["Vera"]: ""}
    s.firma_zuruecknehmen(x["aenderung"])
    assert abbild(s) == vorher


def test_vergessene_person_bleibt_beim_rueckgaengig_vergessen(paar):
    s, _, a, b, p = paar
    x = s.firmen_zusammenlegen(a, b)
    s.person_vergessen(p["Tom"])
    s.firma_zuruecknehmen(x["aenderung"])
    assert rollen(s, a) == {p["Ute"]: "Leitung"} and set(rollen(s, b)) == {p["Ute"], p["Kai"], p["Vera"]}


def test_drei_firmen_nacheinander_und_in_umgekehrter_folge_zurueck(paar):
    s, _, a, b, _ = paar
    c = s.firma_anlegen({"name": "Nordwind Service", "adressen": ["nordwind-service.example"]})["firma"]["id"]
    vorher = abbild(s)
    x = s.firmen_zusammenlegen(b, c)
    y = s.firmen_zusammenlegen(a, b)
    assert s.firma(c)["id"] == a and len(s.firma(a)["adressen"]) == 3
    with fehler("firma_reihenfolge"):
        s.firma_zuruecknehmen(x["aenderung"])
    s.firma_zuruecknehmen(y["aenderung"])
    s.firma_zuruecknehmen(x["aenderung"])
    assert abbild(s) == vorher


def test_der_verlauf_beider_steht_an_der_bleibenden(paar):
    s, _, a, b, _ = paar
    eigener = s.firma_hinweis_geben(a, "Die gibt es doppelt.")["id"]
    fremder = s.firma_hinweis_geben(b, "Etwas zur zweiten.")["id"]
    x = s.firmen_zusammenlegen(a, b)
    assert [v["id"] for v in s.firma_ansicht(a)["claude_verlauf"]] == [eigener, fremder]  # der eigene oben, an ihm hängt „Rückgängig“
    s.firma_zuruecknehmen(x["aenderung"])
    assert [v["id"] for v in s.firma_ansicht(a)["claude_verlauf"]] == [eigener]


def test_eine_von_claude_angelegte_firma_wird_zusammengelegt_nicht_geloescht(paar):
    s, _, a, b, _ = paar
    s.db.execute("UPDATE firmen SET wer = 'claude'")
    for nr, (f, d) in enumerate(((a, A), (b, B)), 1):
        s.db.execute("INSERT INTO firma_fragen (id, domain, name, stand, firma_id, am, entschieden_am) VALUES (?, ?, 'Nordwind', 'angelegt', ?, ?, ?)",
                     (nr, d, f, "2099-01-01T00:00:00Z", "2099-01-01T00:00:00Z"))
    s.firmen_zusammenlegen(a, b)
    assert [x["id"] for x in s.firmen_angelegt()] == [1]
    for frage in (1, 2):
        with fehler("firma_reihenfolge"):
            s.firma_frage_zuruecknehmen(frage)


def test_nur_der_betreiber_legt_zusammen(paar):
    s, _, a, b, _ = paar
    with pytest.raises(Fehler):
        s.firmen_zusammenlegen(a, b, wer="claude")
    with fehler("unbekannt"):
        s.firmen_zusammenlegen(a, 99999)
    assert len(s.firmen()) == 2


def test_getrennte_personen_bleiben_an_der_bleibenden(paar):
    """Wer beim Zusammenlegen in einer anderen Person steckte, ist nach dem Trennen wieder Ansprechpartner, mit seiner Rolle."""
    s, _, a, b, p = paar
    s.personen_zusammenfuehren(p["Ute"], p["Kai"])
    vorher = abbild(s)
    x = s.firmen_zusammenlegen(a, b)
    nummer = s.db.execute("SELECT MAX(id) FROM zusammenfuehrungen").fetchone()[0]
    s._zuruecknehmen(nummer, "ich")
    assert rollen(s, a) == {p["Tom"]: "Vertrieb", p["Ute"]: "Leitung", p["Kai"]: "Technik", p["Vera"]: ""}
    s.firma_zuruecknehmen(x["aenderung"])
    assert abbild(s)["personen"] == vorher["personen"]


def test_die_vorhandene_rolle_gilt_auch_bei_zusammengefuehrten(paar):
    s, _, a, b, p = paar
    s.firma_person_loesen(a, p["Ute"])
    s.firma_person_zuordnen(a, p["Kai"], "Einkauf")
    s.personen_zusammenfuehren(p["Ute"], p["Kai"])
    s.firmen_zusammenlegen(a, b)
    assert rollen(s, a)[p["Ute"]] == "Einkauf"


def test_neu_vergebene_personennummer_wird_kein_ansprechpartner(paar):
    """SQLite vergibt die Nummer einer vergessenen Person neu; „Rückgängig“ darf die neue nicht in die Firma setzen."""
    s, konto, a, b, _ = paar
    s.db.execute("UPDATE firmen SET erstellt = '2026-01-01T00:00:00Z'")
    mail(s, konto, "zoe@" + A, "Hallo", name="Zoe Alt")
    zoe = person_von(s, "zoe@" + A)["id"]
    s.firma_person_zuordnen(a, zoe, "Geschäftsführung")
    x = s.firmen_zusammenlegen(a, b)
    s.person_vergessen(zoe)
    mail(s, konto, "max@fremd.example", "Hallo", name="Max Fremd")
    assert person_von(s, "max@fremd.example")["id"] == zoe
    s.firma_zuruecknehmen(x["aenderung"])
    assert zoe not in rollen(s, a)


def test_neu_vergebene_nummer_einer_einordnung_bleibt_unberuehrt(paar):
    s, _, a, b, p = paar
    s.firma_lauf_setzen(b, [{"text": "Angebot offen.", "belege": [beleg(s, p["Kai"])]}])
    x = s.firmen_zusammenlegen(a, b)
    alt = s.db.execute("SELECT MAX(id) FROM einordnungen").fetchone()[0]
    s.db.execute("DELETE FROM einordnungen WHERE id = ?", (alt,))  # wie beim Aufräumen, wenn die Belege weg sind
    s.einordnung_setzen("merkmal", {"person": p["Tom"]}, "Kunde", "", [beleg(s, p["Tom"])])
    lesen = lambda: [tuple(z) for z in s.db.execute("SELECT id, art, wert, stand FROM einordnungen")]  # noqa: E731
    vorher = lesen()
    assert vorher[-1][:2] == (alt, "merkmal")
    s.firma_zuruecknehmen(x["aenderung"])
    assert lesen() == vorher


def test_zuordnung_des_dienstes_haelt_auch_nach_umbenennen_nicht_auf(paar):
    s, konto, a, b, _ = paar
    s.db.execute("UPDATE firmen SET erstellt = '2026-01-01T00:00:00Z'")
    vorher = abbild(s)
    x = s.firmen_zusammenlegen(a, b)
    y = s.firma_umbenennen(a, "Nordwind Gruppe")
    mail(s, konto, "nele@" + B, "Hallo", name="Nele Neu")
    s.firma_fragen_suchen()
    with fehler("firma_reihenfolge"):
        s.firma_zuruecknehmen(x["aenderung"])
    s.firma_zuruecknehmen(y["aenderung"])
    s.firma_zuruecknehmen(x["aenderung"])
    nachher = abbild(s)
    assert (nachher["firmen"], nachher["personen"]) == (vorher["firmen"], vorher["personen"])


def test_zurueckgenommene_zuordnung_kommt_nach_rueckgaengig_nicht_wieder(paar):
    s, konto, a, b, _ = paar
    s.db.execute("UPDATE firmen SET erstellt = '2026-01-01T00:00:00Z'")
    x = s.firmen_zusammenlegen(a, b)
    mail(s, konto, "nele@" + B, "Hallo", name="Nele Neu")
    s.firma_fragen_suchen()
    s.firma_zuruecknehmen(s.db.execute("SELECT MAX(id) FROM firma_aenderungen WHERE wer = 'dienst'").fetchone()[0])
    s.firma_zuruecknehmen(x["aenderung"])
    s.firma_fragen_suchen()
    assert s.person_firmen(person_von(s, "nele@" + B)["id"]) == []


@pytest.mark.parametrize("bleibt, geht", (("Ute", "Kai"), ("Kai", "Ute")))
def test_entfernen_und_rolle_wirken_auf_zusammengefuehrte_personen(paar, bleibt, geht):
    """Eine Person aus zweien hat in der Firma zwei Zeilen: „Entfernen“ und die Rolle gelten für das, was die Seite zeigt."""
    s, _, a, b, p = paar
    s.personen_zusammenfuehren(p[bleibt], p[geht])
    s.firmen_zusammenlegen(a, b)
    vorher = abbild(s)
    x = s.firma_rolle_setzen(a, p[bleibt], "Neu")
    assert rollen(s, a)[p[bleibt]] == "Neu"
    y = s.firma_person_loesen(a, p[bleibt])
    assert p[bleibt] not in rollen(s, a)
    s.firma_zuruecknehmen(y["aenderung"])
    s.firma_zuruecknehmen(x["aenderung"])
    assert abbild(s) == vorher
