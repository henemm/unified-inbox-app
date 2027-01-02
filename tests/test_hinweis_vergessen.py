"""Hinweise nach „Person vergessen“ (#777): Die Nummer einer Vergessenen wird neu vergeben. „Übernehmen“ und „Rückgängig“ treffen trotzdem
nie ihren Nachfolger, und ihr Name verschwindet aus Vorschlag und Merkbuch der Hinweise, auch im Bestand. Alle Daten sind erfunden."""
import json

import pytest

from inbox import speicher as speicher_modul
from test_firma_hinweis import fertig
from test_firmen_zusammenlegen import A, fehler, rollen
from test_personen import mail, person_von, welt  # noqa: F401 – Fixture

ZOE, NEU = "zoe@alt.example", "max@fremd.example"


@pytest.fixture
def firma(welt):
    """Firma mit Mira als Ansprechpartnerin. `weg(frueher, name)` lässt Zoe vergessen, ihre Nummer bekommt jemand Neues; mit `frueher` liegt
    alles davor lange zurück, und die Hinweise sehen aus wie vor #777: Name und Nummer stehen noch da, ohne `erstellt` der Person."""
    s, konten = welt
    s._nummern = False  # wie vor Stufe 77 (#784): SQLite vergibt freie Nummern neu
    mail(s, konten["mail"], "mira@" + A, "Hallo", name="Mira Beispiel")
    mail(s, konten["mail"], ZOE, "Hallo", name="Zoe Alt")
    s.db.execute("UPDATE personen SET erstellt = '2026-01-01T00:00:00Z'")
    mira, zoe = person_von(s, "mira@" + A)["id"], person_von(s, ZOE)["id"]
    f = s.firma_anlegen({"name": "Nordwind", "personen": [{"person": mira, "rolle": "Leitung"}]})["firma"]["id"]

    def weg(frueher=False, name="Max Muster", vergessen=s.person_vergessen):
        alt = [(json.dumps([{k: w for k, w in v.items() if k != "erstellt"} for v in json.loads(z["vorschlag"])], ensure_ascii=False),
                z["uebernommen"], z["id"]) for z in s.db.execute("SELECT * FROM person_hinweise")]
        vergessen(zoe)
        if frueher:
            s.db.executemany("UPDATE person_hinweise SET vorschlag = ?, uebernommen = ?, am = '2026-02-01T00:00:00Z',"
                             " antwort_am = '2026-02-01T00:01:00Z' WHERE id = ?", alt)
        mail(s, konten["mail"], NEU, "Hallo", name=name)
        assert person_von(s, NEU)["id"] == zoe
    return s, f, mira, zoe, weg


def hinweis(s, f, *vorschlaege):
    h = s.firma_hinweis_geben(f, "Bitte anpassen.")["id"]
    for art, angaben in vorschlaege:
        s.firma_hinweis_vorschlagen(h, art, **angaben)
    fertig(s, h)
    return h


def zeile(s, h):
    z = s.db.execute("SELECT vorschlag, uebernommen FROM person_hinweise WHERE id = ?", (h,)).fetchone()
    return z[0] + z[1]


def alles(s):
    """Jede Zeile der Datenbank, die ein Hinweis ändern könnte."""
    return [[tuple(z) for z in s.db.execute(f"SELECT * FROM {t} ORDER BY 1, 2")] for t in (
        "personen", "firmen", "firma_personen", "firma_aenderungen", "person_hinweise", "vorschlaege", "zusammenfuehrungen", "verlauf", "kennungen")]


def bestand_bereinigen(s):
    s.db.executescript(speicher_modul.SCHEMA[75])


FRUEHER = pytest.mark.parametrize("frueher", [False, True], ids=["neu", "altbestand"])


@FRUEHER
@pytest.mark.parametrize("art", ["person", "rolle", "loesen", "person_name"])
def test_uebernehmen_trifft_nie_den_nachfolger(firma, art, frueher):
    s, f, mira, zoe, weg = firma
    if art != "person":
        s.firma_person_zuordnen(f, zoe, "Chefin")
    mehr = {"person": {"rolle": "Chefin"}, "rolle": {"rolle": "Beirat"}, "person_name": {"name": "Max Muster"}}.get(art, {})
    h = hinweis(s, f, ("name", {"name": "Nordwind GmbH"}), (art, {"person": zoe, **mehr}))
    weg(frueher)
    if art != "person":
        s.db.execute("INSERT INTO firma_personen (firma_id, person_id) VALUES (?, ?)", (f, zoe))  # wie vom Dienst zugeordnet
    vorher = alles(s)
    with fehler("hinweis_person_weg"):
        s.hinweis_uebernehmen(h)
    assert alles(s) == vorher  # auch der Rest des Vorschlags nicht
    s.hinweis_verwerfen(h)
    s.hinweis_rueckgaengig(h)
    with fehler("hinweis_person_weg"):
        s.hinweis_uebernehmen(h)


@FRUEHER
def test_rueckgaengig_benennt_den_nachfolger_nicht_um(firma, frueher):
    """Der Nachfolger heißt genau so, wie Claude Zoe umbenannt hatte."""
    s, f, _, zoe, weg = firma
    s.firma_person_zuordnen(f, zoe)
    h = hinweis(s, f, ("person_name", {"person": zoe, "name": "Max Muster"}))
    s.hinweis_uebernehmen(h)
    weg(frueher)
    vorher = alles(s)
    with fehler("firma_zurueck_unmoeglich"):
        s.hinweis_rueckgaengig(h)
    assert alles(s) == vorher and s.person(zoe)["name"] == "Max Muster"


@pytest.mark.parametrize("art", ["rolle", "loesen"])
def test_rueckgaengig_am_hinweis_sagt_dass_es_die_person_nicht_mehr_gibt(firma, art):
    s, f, _, zoe, weg = firma
    s.firma_person_zuordnen(f, zoe, "Chefin")
    h = hinweis(s, f, (art, {"person": zoe, **({"rolle": "Beirat"} if art == "rolle" else {})}))
    s.hinweis_uebernehmen(h)
    weg()
    with fehler("firma_zurueck_unmoeglich"):
        s.hinweis_rueckgaengig(h)
    assert zoe not in rollen(s, f)


def test_uebernehmen_an_einer_person_fuehrt_nie_den_nachfolger_zusammen(firma):
    s, _, mira, zoe, weg = firma
    h = s.hinweis_geben(mira, "Das ist dieselbe.")["id"]
    s.hinweis_vorschlagen(h, "zusammenfuehren", mira, "", [], andere=zoe)
    fertig(s, h)
    assert "Zoe" in zeile(s, h)
    weg()
    assert "Zoe" not in zeile(s, h)
    with fehler("hinweis_person_weg"):
        s.hinweis_uebernehmen(h)
    assert s.person(zoe)["name"] == "Max Muster"


def test_vergessen_nimmt_die_namen_und_laesst_alles_andere(firma):
    s, f, mira, zoe, weg = firma
    s.firma_person_zuordnen(f, zoe)
    h1 = hinweis(s, f, ("person_name", {"person": zoe, "name": "Zoe Neu"}), ("person_name", {"person": mira, "name": "Mira B."}),
                 ("rolle", {"person": zoe, "rolle": "Beirätin Zoe"}))
    s.hinweis_uebernehmen(h1)
    h2 = hinweis(s, f, ("rolle", {"person": mira, "rolle": "Chefin"}))
    unbeteiligt = zeile(s, h2)
    davor = json.loads(s.db.execute("SELECT vorschlag FROM person_hinweise WHERE id = ?", (h1,)).fetchone()[0])
    weg()
    assert "Zoe" not in zeile(s, h1) and zeile(s, h2) == unbeteiligt
    vorschlag, u = (json.loads(x) for x in s.db.execute("SELECT vorschlag, uebernommen FROM person_hinweise WHERE id = ?", (h1,)).fetchone())
    assert vorschlag == [{"art": "person_name", "person": None, "text": ""}, davor[1], {"art": "rolle", "person": None, "text": ""}]
    assert sorted(u["namen"], key=str) == [[mira, "Mira Beispiel", "Mira B."], [None, "", ""]]
    assert [(v["art"], v["text"]) for v in s.firma_ansicht(f)["claude_verlauf"][1]["vorschlag"]] == [
        ("person_name", ""), ("person_name", "Mira Beispiel → Mira B."), ("rolle", "")]


def test_eigene_adresse_hinterlaesst_keinen_namen(firma):
    s, f, _, zoe, weg = firma
    h = hinweis(s, f, ("person", {"person": zoe, "rolle": "Chefin"}))
    weg(vergessen=lambda _: s.eigene_kennung_anlegen({"art": "mail", "wert": ZOE}))
    assert "Zoe" not in zeile(s, h)
    with fehler("hinweis_person_weg"):
        s.hinweis_uebernehmen(h)


def test_laufender_hinweis_geht_ohne_die_vergessene_weiter(firma):
    """Wird jemand vergessen, während Claude noch arbeitet, hält das seine übrigen Vorschläge nicht auf."""
    s, f, mira, zoe, weg = firma
    h = s.firma_hinweis_geben(f, "Bitte anpassen.")["id"]
    s.firma_hinweis_vorschlagen(h, "person", person=zoe, rolle="Chefin")
    weg()
    s.firma_hinweis_vorschlagen(h, "rolle", person=mira, rolle="Inhaberin")
    fertig(s, h)
    s.hinweis_uebernehmen(h)
    assert rollen(s, f) == {mira: "Inhaberin"}


def test_wer_erst_nach_dem_hinweis_entstand_laesst_sich_uebernehmen(firma):
    """Zwischen Hinweis und Vorschlag kommt jemand neu dazu: Das ist kein Nachfolger."""
    s, f, _, zoe, _ = firma
    h = hinweis(s, f, ("person", {"person": zoe, "rolle": "Chefin"}))
    s.db.execute("UPDATE person_hinweise SET am = '2025-12-01T00:00:00Z', antwort_am = '2025-12-01T00:00:00Z' WHERE id = ?", (h,))
    s.hinweis_uebernehmen(h)
    assert rollen(s, f)[zoe] == "Chefin"


# ---- Bestand: Stufe 76 ------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("nachfolger", [True, False])
def test_bestand_verliert_die_namen_frueher_vergessener(firma, nachfolger):
    s, f, mira, zoe, weg = firma
    s.firma_person_zuordnen(f, zoe)
    h1 = hinweis(s, f, ("person_name", {"person": zoe, "name": "Zoe Neu"}), ("person_name", {"person": mira, "name": "Mira „B.“ Ö"}))
    s.hinweis_uebernehmen(h1)
    h2 = hinweis(s, f, ("name", {"name": "Nordwind GmbH"}), ("rolle", {"person": zoe, "rolle": "Beirätin Zoe"}), ("loesen", {"person": zoe}))
    h3 = s.hinweis_geben(mira, "Das ist dieselbe.")["id"]
    s.hinweis_vorschlagen(h3, "merkmal", mira, "", [], merkmal="Kunde")
    s.hinweis_vorschlagen(h3, "zusammenfuehren", mira, "", [], andere=zoe)
    fertig(s, h3)
    weg(True)
    if not nachfolger:
        s.db.execute("DELETE FROM personen WHERE id = ?", (zoe,))
    davor = {h: [json.loads(x) for x in s.db.execute("SELECT vorschlag, uebernommen FROM person_hinweise WHERE id = ?", (h,)).fetchone()] for h in (h1, h2, h3)}
    assert all("Zoe" in zeile(s, h) for h in davor)
    bestand_bereinigen(s)
    assert not any("Zoe" in zeile(s, h) for h in davor)
    nach = {h: [json.loads(x) for x in s.db.execute("SELECT vorschlag, uebernommen FROM person_hinweise WHERE id = ?", (h,)).fetchone()] for h in davor}
    assert nach[h1][0] == [{"art": "person_name", "person": None, "text": ""}, davor[h1][0][1]]
    assert nach[h1][1] == {**davor[h1][1], "namen": [[None, "", ""] if n[0] == zoe else n for n in davor[h1][1]["namen"]]}
    assert nach[h2][0] == [davor[h2][0][0], {"art": "rolle", "person": None, "text": ""}, {"art": "loesen", "person": None, "text": ""}]
    assert nach[h3][0] == [davor[h3][0][0], {"art": "zusammenfuehren", "person": mira, "text": "", "belege": [], "andere": None}]
    for h, code in ((h2, "hinweis_person_weg"), (h3, "hinweis_person_weg")):
        with fehler(code):
            s.hinweis_uebernehmen(h)
    with fehler("firma_zurueck_unmoeglich"):
        s.hinweis_rueckgaengig(h1)
    bereinigt = alles(s)
    bestand_bereinigen(s)
    assert alles(s) == bereinigt


def test_bestand_lebender_bleibt_zeichengenau(firma):
    """Wer noch da ist, behält alles: umbenannt, zusammengeführt, getrennt, zurückgenommen, oder erst nach dem Hinweis entstanden."""
    s, f, mira, zoe, _ = firma
    s.firma_person_zuordnen(f, zoe, "Chefin")
    hs = [hinweis(s, f, ("person_name", {"person": zoe, "name": "Zoe Neu"}), ("rolle", {"person": mira, "rolle": "Inhaberin"}))]
    s.hinweis_uebernehmen(hs[0])
    s.person_aendern(zoe, {"name": "Zoe Ganz Anders"})  # danach selbst umbenannt
    hs.append(hinweis(s, f, ("rolle", {"person": zoe, "rolle": "Beirat"}), ("person_name", {"person": mira, "name": "Mira B."})))
    s.person_aendern(zoe, {"name": "Zoe Wieder Anders"})
    hs.append(s.hinweis_geben(mira, "Das ist dieselbe.")["id"])
    s.hinweis_vorschlagen(hs[2], "zusammenfuehren", mira, "", [], andere=zoe)
    fertig(s, hs[2])
    s.hinweis_uebernehmen(hs[2])
    vorher = alles(s)
    bestand_bereinigen(s)
    assert alles(s) == vorher
    s.hinweis_rueckgaengig(hs[2])
    s.db.execute("UPDATE person_hinweise SET antwort_am = '' WHERE id = ?", (hs[1],))  # ohne Antwort ist nicht eindeutig, wann vorgeschlagen wurde
    s.db.execute("UPDATE personen SET erstellt = '2099-01-01T00:00:00Z' WHERE id = ?", (mira,))  # heißt noch wie im Vorschlag: bleibt
    vorher = alles(s)
    bestand_bereinigen(s)
    assert alles(s) == vorher


@pytest.mark.parametrize("antwort", [True, False], ids=["mit-antwort", "ohne-antwort"])
@pytest.mark.parametrize("uebernommen", [True, False])
def test_bestand_auch_wenn_der_nachfolger_wie_der_neue_name_heisst(firma, uebernommen, antwort):
    s, f, _, zoe, weg = firma
    s.firma_person_zuordnen(f, zoe)
    h = hinweis(s, f, ("person_name", {"person": zoe, "name": "Max Muster"}), ("rolle", {"person": zoe, "rolle": "Beirat"}))
    if uebernommen:
        s.hinweis_uebernehmen(h)
    weg(True)
    if not antwort:
        s.db.execute("UPDATE person_hinweise SET antwort_am = ''")
    bestand_bereinigen(s)
    assert "Zoe" not in zeile(s, h) and "Max" not in zeile(s, h)


def test_bestand_verliert_auch_das_urteil_zum_paar(firma):
    s, _, mira, zoe, weg = firma
    h = s.hinweis_geben(mira, "Das ist dieselbe.")["id"]
    s.hinweis_vorschlagen(h, "zusammenfuehren", mira, "", [], andere=zoe)
    fertig(s, h)
    s.hinweis_uebernehmen(h)
    s.zusammenfuehrung_zuruecknehmen(s.db.execute("SELECT MAX(id) FROM zusammenfuehrungen").fetchone()[0])
    u = json.loads(s.db.execute("SELECT uebernommen FROM person_hinweise WHERE id = ?", (h,)).fetchone()[0])
    u["paare"] = [[mira, zoe, [{"id": 1, "urteil_text": "Zoe Alt wirkt wie Mira"}]]]
    s.db.execute("UPDATE person_hinweise SET uebernommen = ? WHERE id = ?", (json.dumps(u), h))
    weg(True)
    bestand_bereinigen(s)
    assert "Zoe" not in zeile(s, h)


@pytest.mark.parametrize("art", ["rolle", "zusammenfuehren"])
def test_bestand_auch_wenn_waehrend_claudes_lauf_vergessen_wurde(firma, art):
    """Vorgeschlagen, vergessen, Nummer neu vergeben, und erst dann antwortet Claude: Der Nachfolger ist älter als die Antwort."""
    s, f, mira, zoe, weg = firma
    if art == "rolle":
        s.firma_person_zuordnen(f, zoe)
        h = hinweis(s, f, ("rolle", {"person": zoe, "rolle": "Chefin"}))
    else:
        h = s.hinweis_geben(mira, "Das ist dieselbe.")["id"]
        s.hinweis_vorschlagen(h, "zusammenfuehren", mira, "", [], andere=zoe)
        fertig(s, h)
    weg(True)
    s.db.execute("UPDATE person_hinweise SET am = '2025-01-01T00:00:00Z', antwort_am = '2099-01-01T00:00:00Z'")
    bestand_bereinigen(s)
    assert "Zoe" not in zeile(s, h)
    with fehler("hinweis_person_weg"):
        s.hinweis_uebernehmen(h)


def test_bestand_laesst_wer_nach_der_antwort_entstand_und_spaeter_umbenannt_wurde(firma):
    """Claude antwortet, jemand kommt neu dazu, dann erst der Vorschlag: Der Verlauf der Person belegt, dass sie gemeint ist."""
    s, f, _, zoe, _ = firma
    s.firma_person_zuordnen(f, zoe)
    h = hinweis(s, f, ("person_name", {"person": zoe, "name": "Zoe Neu"}), ("rolle", {"person": zoe, "rolle": "Beirat"}))
    s.person_aendern(zoe, {"name": "Zoe Ganz Anders"})
    s.db.execute("UPDATE person_hinweise SET am = '2025-01-01T00:00:00Z', antwort_am = '2025-01-01T00:01:00Z'")
    vorher = alles(s)
    bestand_bereinigen(s)
    assert alles(s) == vorher


def test_stufe_76_laeuft_beim_start(tmp_path, monkeypatch):
    pfad = str(tmp_path / "inbox.sqlite")
    with monkeypatch.context() as m:
        m.setattr(speicher_modul, "SCHEMA", speicher_modul.SCHEMA[:75])
        alt = speicher_modul.Speicher(pfad)
        f = alt.firma_anlegen({"name": "Nordwind"})["firma"]["id"]
        alt.db.execute("INSERT INTO person_hinweise (firma_id, text, am, stand, antwort_am, vorschlag) VALUES (?, 'x', '2026-02-01T00:00:00Z',"
                       " 'erledigt', '2026-02-01T00:01:00Z', ?)", (f, json.dumps([{"art": "loesen", "person": 77, "text": "Zoe Alt"}])))
        alt.schliessen()
    s = speicher_modul.Speicher(pfad)
    try:
        assert s.db.execute("SELECT vorschlag FROM person_hinweise").fetchone()[0] == '[{"art":"loesen","person":null,"text":""}]'
    finally:
        s.schliessen()
