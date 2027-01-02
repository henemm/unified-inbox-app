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
    s._nummern = False  # wie vor Stufe 77 (#784): SQLite vergibt freie Nummern neu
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


@pytest.fixture
def nachfolger(paar):
    """Zoe steht als „Chefin“ in der Firma a; `weg(frueher)` lässt sie vergessen, ihre Nummer bekommt Max. Mit `frueher` liegt alles davor
    lange zurück und der Verweis im Protokoll steht noch da (so blieb er vor #773 stehen)."""
    s, konto, a, b, _ = paar
    s._nummern = False  # wie vor Stufe 77 (#784): SQLite vergibt freie Nummern neu
    s.db.execute("UPDATE firmen SET erstellt = '2026-01-01T00:00:00Z'")
    mail(s, konto, "zoe@alt.example", "Hallo", name="Zoe Alt")
    zoe = person_von(s, "zoe@alt.example")["id"]
    zugeordnet = s.firma_person_zuordnen(a, zoe, "Chefin")["aenderung"]

    def weg(frueher, adresse="max@fremd.example", vergessen=s.person_vergessen):
        protokoll = [tuple(z) for z in s.db.execute("SELECT vorher, nachher, id FROM firma_aenderungen")]
        vergessen(zoe)
        if frueher:
            s.db.executemany("UPDATE firma_aenderungen SET vorher = ?, nachher = ?, am = '2026-02-01T00:00:00Z' WHERE id = ?", protokoll)
        mail(s, konto, adresse, "Hallo", name="Max Fremd")
        assert person_von(s, adresse)["id"] == zoe
    return s, a, b, zoe, zugeordnet, weg


@pytest.mark.parametrize("frueher", [False, True], ids=["neu", "altbestand"])
def test_loesen_zuruecknehmen_traegt_niemand_anderen_ein(nachfolger, frueher):
    """#773: Gelöst, vergessen, Nummer neu vergeben: „Rückgängig“ sagt, dass es nicht mehr geht."""
    s, a, _, zoe, _, weg = nachfolger
    x = s.firma_person_loesen(a, zoe)["aenderung"]
    weg(frueher)
    vorher = abbild(s)
    with fehler("firma_zurueck_unmoeglich"):
        s.firma_zuruecknehmen(x)
    assert zoe not in rollen(s, a) and abbild(s) == vorher


@pytest.mark.parametrize("frueher", [False, True], ids=["neu", "altbestand"])
def test_rolle_zuruecknehmen_gibt_sie_niemand_anderem(nachfolger, frueher):
    s, a, _, zoe, _, weg = nachfolger
    umbenannt = s.firma_umbenennen(a, "Nordwind GmbH")["aenderung"]
    x = s.firma_rolle_setzen(a, zoe, "Beirat")["aenderung"]
    weg(frueher)
    s.db.execute("INSERT INTO firma_personen (firma_id, person_id) VALUES (?, ?)", (a, zoe))  # wie vom Dienst zugeordnet
    with fehler("firma_zurueck_unmoeglich"):
        s.firma_zuruecknehmen(x)
    assert s.firma_zuruecknehmen(umbenannt)["firma"]["name"] == "Nordwind"  # was mit Zoe verschwand, hält Früheres nicht auf
    assert rollen(s, a)[zoe] == ""


@pytest.mark.parametrize("frueher", [False, True], ids=["neu", "altbestand"])
def test_zuordnung_zuruecknehmen_entfernt_niemand_anderen(nachfolger, frueher):
    s, a, _, zoe, zugeordnet, weg = nachfolger
    weg(frueher)
    s.db.execute("INSERT INTO firma_personen (firma_id, person_id) VALUES (?, ?)", (a, zoe))  # wie vom Dienst zugeordnet
    s.firma_zuruecknehmen(zugeordnet)  # Zoe ist schon nicht mehr dabei: der Stand davor
    assert rollen(s, a)[zoe] == ""


@pytest.mark.parametrize("frueher", [False, True], ids=["neu", "altbestand"])
def test_zusammenlegen_zuruecknehmen_traegt_niemand_anderen_ein(nachfolger, frueher):
    s, a, b, zoe, _, weg = nachfolger
    davor = (rollen(s, a), rollen(s, b))
    del davor[0][zoe]
    x = s.firmen_zusammenlegen(a, b)["aenderung"]
    weg(frueher, "max@" + B)
    s.firma_fragen_suchen()
    s.firma_zuruecknehmen(x)
    assert (rollen(s, a), rollen(s, b)) == davor


def test_dienst_ordnet_den_nachfolger_wie_jeden_neuen_zu(nachfolger):
    """Die Zuordnung von Zoe gilt nicht für Max: Er kommt über die Firmenadresse dazu, mit leerer Rolle, und „Rückgängig“ lässt ihn so."""
    s, a, _, zoe, _, weg = nachfolger
    x = s.firma_rolle_setzen(a, zoe, "Beirat")["aenderung"]
    weg(False, "max@" + A)
    s.firma_fragen_suchen()
    assert rollen(s, a)[zoe] == ""
    with fehler("firma_zurueck_unmoeglich"):
        s.firma_zuruecknehmen(x)
    assert rollen(s, a)[zoe] == ""


def test_eigene_adresse_hinterlaesst_keinen_verweis(nachfolger):
    """Auch wer verschwindet, weil die Adresse dem Betreiber gehört, kommt nicht als jemand anderes zurück."""
    s, a, _, zoe, _, weg = nachfolger
    x = s.firma_person_loesen(a, zoe)["aenderung"]
    weg(False, vergessen=lambda _: s.eigene_kennung_anlegen({"art": "mail", "wert": "zoe@alt.example"}))
    with fehler("firma_zurueck_unmoeglich"):
        s.firma_zuruecknehmen(x)
    assert zoe not in rollen(s, a)


def test_loesen_zuruecknehmen_bringt_nur_die_noch_bekannte_zurueck(nachfolger):
    """Gelöst, solange zwei Kontakte eine Person waren, dann getrennt und einer vergessen: Nur der andere kommt zurück."""
    s, a, _, zoe, _, weg = nachfolger
    ute = next(x["id"] for x in s.firma(a)["personen"] if x["name"] == "Ute Lang")
    s.personen_zusammenfuehren(ute, zoe)
    x = s.firma_person_loesen(a, ute)["aenderung"]
    s.zusammenfuehrung_zuruecknehmen(s.db.execute("SELECT MAX(id) FROM zusammenfuehrungen").fetchone()[0])
    weg(False)
    s.firma_zuruecknehmen(x)
    assert zoe not in rollen(s, a) and rollen(s, a)[ute] == "Leitung"


@pytest.fixture
def getrennt(nachfolger):
    """Zoe war in „tim“ aufgegangen, als er aus der Firma a entfernt wurde; danach wurden beide wieder getrennt. Er war dort selbst nie."""
    s, a, b, zoe, zugeordnet, weg = nachfolger
    tim = min(set(rollen(s, b)) - set(rollen(s, a)))
    s.personen_zusammenfuehren(tim, zoe)
    x = s.firma_person_loesen(a, tim)["aenderung"]
    s.zusammenfuehrung_zuruecknehmen(s.db.execute("SELECT MAX(id) FROM zusammenfuehrungen").fetchone()[0])
    return s, a, zoe, tim, zugeordnet, x, weg


@pytest.mark.parametrize("frueher", [False, True], ids=["neu", "altbestand"])
def test_loesen_zuruecknehmen_gibt_die_rolle_nicht_dem_der_nie_dabei_war(getrennt, frueher):
    s, a, zoe, tim, zugeordnet, x, weg = getrennt
    weg(frueher)
    with fehler("firma_zurueck_unmoeglich"):
        s.firma_zuruecknehmen(x)
    s.firma_zuruecknehmen(zugeordnet)  # was nicht mehr geht, hält Früheres nicht auf
    assert not {zoe, tim} & set(rollen(s, a))
    if not frueher:
        assert "Chefin" not in " ".join(z[0] + z[1] for z in s.db.execute("SELECT vorher, nachher FROM firma_aenderungen"))


def test_loesen_zuruecknehmen_geht_solange_es_die_geloeste_gibt(getrennt):
    """Vergessen ist nur Tim: Zoe kommt zurück, und bis dahin hält ihr Lösen die frühere Zuordnung auf."""
    s, a, zoe, tim, zugeordnet, x, _ = getrennt
    s.person_vergessen(tim)
    with fehler("firma_reihenfolge"):
        s.firma_zuruecknehmen(zugeordnet)
    s.firma_zuruecknehmen(x)
    assert rollen(s, a)[zoe] == "Chefin" and tim not in rollen(s, a)


def test_vergessen_nimmt_auch_die_rolle_aus_dem_protokoll(nachfolger):
    s, a, b, zoe, _, weg = nachfolger
    s.firma_rolle_setzen(a, zoe, "Beirätin Zoe")
    s.firmen_zusammenlegen(b, a)
    s.firma_person_loesen(b, zoe)
    weg(False)
    protokoll = " ".join(z[0] + z[1] for z in s.db.execute("SELECT vorher, nachher FROM firma_aenderungen"))
    assert "Chefin" not in protokoll and "Zoe" not in protokoll


def test_neu_vergebene_nummer_einer_einordnung_bleibt_unberuehrt(paar):
    s, _, a, b, p = paar
    s._nummern = False  # wie vor Stufe 77 (#784): SQLite vergibt freie Nummern neu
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
    s._nummern = False  # wie vor Stufe 77 (#784): SQLite vergibt freie Nummern neu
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
    s._nummern = False  # wie vor Stufe 77 (#784): SQLite vergibt freie Nummern neu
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
