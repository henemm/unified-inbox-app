"""Zusatzadressen (`name+etwas@…`) einer eigenen Adresse gelten als eigene Adresse (#368). Alle Angaben sind erfunden."""
import json

import pytest

from inbox import abruf_mail, mail as mailtext, regeln, zusatzadressen
from inbox.__main__ import _zusatzadressen_befehl
from inbox.einstellungen import Postfach
from inbox.regeln import Fehler
from inbox.speicher import Speicher

ICH = "robin@keller.example"
SHOP = "robin+shop@keller.example"
BANK = "robin+bank@keller.example"
IDA = "ida@sommer-familie.example"
IDA_ZUSATZ = "ida+rechnung@sommer-familie.example"


@pytest.fixture
def s(tmp_path):
    speicher = Speicher(str(tmp_path / "inbox.sqlite"))
    yield speicher
    speicher.schliessen()


def konto(s):
    return s.konto_anlegen({"kanal": "mail", "kurzname": "post", "bezeichnung": "Post"})["id"]


def eigene(s, wert=ICH):
    return s.eigene_kennung_anlegen({"art": "mail", "wert": wert})


_zaehler = iter(range(1, 10_000))


def mail(s, konto_id, von, an, richtung="eingehend", zeit="2027-01-01T08:00:00Z", **mehr):
    nr = next(_zaehler)
    roh = {"kennung": f"<{nr}@post.example>", "verweise": [], "unterhaltung": {"titel": f"Betreff {nr}", "art": "direkt"}, "zeit": zeit,
           "von": {"art": "mail", "wert": von, "name": mehr.pop("name", "")}, "an": [{"art": "mail", "wert": a} for a in an],
           "betreff": f"Betreff {nr}", "text": "Guten Tag", **mehr}
    if richtung:
        roh["richtung"] = richtung
    return s.rohnachricht_aufnehmen(konto_id, roh)


def kennung(s, wert):
    return s.db.execute("SELECT * FROM kennungen WHERE wert = ?", (wert,)).fetchone()


def abbild(s, ohne=("verlauf", "stand")):
    """Alle Zeilen aller Tabellen, zum Vergleich vorher/nachher."""
    tabellen = [z[0] for z in s.db.execute("SELECT name FROM sqlite_master WHERE type = 'table' ORDER BY 1") if z[0] not in ohne]
    return {t: sorted((tuple(z) for z in s.db.execute(f'SELECT * FROM "{t}"')), key=repr) for t in tabellen}


@pytest.fixture
def bestand(s):
    """Stand vor #368: zwei Zusatzadressen wurden Personen, weil die eigene Adresse erst danach bekannt ist."""
    k = konto(s)
    mail(s, k, IDA, [SHOP], name="Ida Sommer")
    mail(s, k, IDA, [BANK])
    mail(s, k, IDA_ZUSATZ, [ICH])
    s.db.execute("UPDATE kennungen SET person_id = NULL, stand = '', eigen = 1 WHERE wert = ?", (ICH,))
    s.db.execute("DELETE FROM personen WHERE name = ?", (ICH,))
    return s


# ---- Neues --------------------------------------------------------------------------------------------------------

def test_neue_zusatzadresse_ist_eigen_ohne_person_und_vorschlag(s):
    k = konto(s)
    eigene(s)
    mail(s, k, IDA, [SHOP], name="Ida Sommer")
    mail(s, k, IDA, [BANK])
    assert kennung(s, SHOP)["eigen"] == 1 and kennung(s, SHOP)["person_id"] is None
    assert [p["name"] for p in s.personen()] == ["Ida Sommer"] and s.vorschlaege() == []


def test_zusatzadresse_von_aussen_bleibt_wie_sie_war(s):
    k = konto(s)
    eigene(s)
    mail(s, k, IDA, [ICH])
    mail(s, k, IDA_ZUSATZ, [ICH])
    assert kennung(s, IDA_ZUSATZ)["eigen"] == 0 and len(s.personen()) == 2
    assert [v["grund"] for v in s.vorschlaege()] == ["adresse_aehnlich"]


def test_richtung_wie_bei_der_eigenen_adresse(s):
    k = konto(s)
    eigene(s)
    nummer = mail(s, k, SHOP, [IDA], richtung=None)["nachricht"]
    assert s.db.execute("SELECT richtung FROM nachrichten WHERE id = ?", (nummer,)).fetchone()[0] == "ausgehend"


@pytest.mark.ablehnen
def test_mail_von_mir_an_meine_neue_zusatzadresse_ist_kein_gespraech(s):
    """Auch beim ersten Mal, wenn die Zusatzadresse noch keine Kennung ist, und über Postfächer hinweg."""
    k = konto(s)
    eigene(s)
    assert mail(s, k, ICH, [SHOP], richtung="ausgehend")["aufgenommen"] is False
    assert mail(s, k, ICH, [SHOP, IDA], richtung="ausgehend")["aufgenommen"] is True


@pytest.mark.parametrize("an, art", [(SHOP, "an_mich"), (IDA, "direkt"), ("robin.shop@keller.example", "direkt"), ("robin+shop@anders.example", "direkt")])
def test_einstufung_beim_lesen(an, art):
    roh = f"From: {ICH}\r\nTo: {an}\r\nSubject: Notiz\r\nMessage-ID: <a@b.example>\r\n\r\nText".encode()
    assert mailtext.lesen(roh, gesendet=True, eigene=(ICH,))["unterhaltung"]["art"] == art
    assert mailtext.lesen(roh, eigene=(ICH,))["unterhaltung"]["art"] == art


def test_eigene_adresse_mit_zusatz_macht_die_grundform_nicht_eigen():
    assert regeln.nur_an_mich([SHOP], (SHOP,)) and not regeln.nur_an_mich([ICH], (SHOP,)) and not regeln.nur_an_mich([BANK], (SHOP,))


# ---- Bestand -----------------------------------------------------------------------------------------------------

def test_bestand_wird_beim_einrichten_des_postfachs_eigen(bestand):
    s = bestand
    assert {p["name"] for p in s.personen()} >= {SHOP, BANK} and len(s.vorschlaege()) == 2
    unterhaltungen = [u["id"] for u in s.unterhaltungen()["unterhaltungen"]]
    zugang = Postfach(kurzname="post", host="imap.example", benutzer=ICH, passwort="x", adressen=(ICH,))
    abruf_mail.konto_einrichten(s, zugang)
    assert {p["name"] for p in s.personen()} == {"Ida Sommer", IDA_ZUSATZ}
    assert [v["grund"] for v in s.vorschlaege()] == ["adresse_aehnlich"]  # Ida und ihre Zusatzadresse: unberührt
    assert kennung(s, SHOP)["eigen"] == kennung(s, BANK)["eigen"] == 1
    assert [u["id"] for u in s.unterhaltungen()["unterhaltungen"]] == unterhaltungen
    vorher = s.stand()
    abruf_mail.konto_einrichten(s, zugang)  # ein zweiter Start ändert nichts
    assert s.stand() == vorher


def test_zuruecknehmen_stellt_alles_wieder_her_und_haelt(bestand):
    s = bestand
    a, b = (kennung(s, w)["person_id"] for w in (SHOP, BANK))
    v = next(v for v in s.vorschlaege() if {p["id"] for p in v["personen"]} == {a, b})
    s.vorschlag_entscheiden(v["id"], False)
    s.db.execute("INSERT INTO stilprofile (person_id, merkmal, wert, mails) VALUES (?, 'du_sie', 'du', 2)", (a,))
    vorher, verlauf = abbild(s), [tuple(z) for z in s.db.execute("SELECT * FROM verlauf WHERE gegenstand = 'person' ORDER BY id")]
    assert zusatzadressen.uebernehmen(s) == {"adressen": 2, "personen": 2, "vorschlaege": 1, "geblieben": 0}
    assert s.db.execute("SELECT COUNT(*) FROM verlauf WHERE gegenstand = 'person' AND gegenstand_id IN (?, ?)", (a, b)).fetchone()[0] == 0
    assert zusatzadressen.zuruecknehmen(s) == {"adressen": 2, "personen": 2, "vorschlaege": 1}
    assert abbild(s) == vorher
    assert [tuple(z) for z in s.db.execute("SELECT * FROM verlauf WHERE gegenstand = 'person' ORDER BY id")] == verlauf
    assert zusatzadressen.uebernehmen(s)["adressen"] == 0  # der nächste Start macht es nicht wieder rückgängig
    assert zusatzadressen.zuruecknehmen(s)["adressen"] == 0


def test_zuruecknehmen_wenn_die_nummer_inzwischen_vergeben_ist(bestand):
    s = bestand
    s._nummern = False  # wie vor Stufe 77 (#784): SQLite vergibt freie Nummern neu
    zusatzadressen.uebernehmen(s)
    # Ginge auch, was danach kam, wären die Nummern wieder frei.
    s.db.execute("DELETE FROM personen WHERE id > 1")
    neue = [s.person_anlegen({"name": n})["id"] for n in ("Mara Lenz", "Tom Lenz", "Uli Lenz", "Eva Lenz")]
    assert set(neue) & {z["person_id"] for (a,) in s.db.execute("SELECT angaben FROM verlauf WHERE art = ?", (zusatzadressen.UEBERNOMMEN,))
                        for z in json.loads(a)["staende"]}
    zusatzadressen.zuruecknehmen(s)
    namen = {p["id"]: p["name"] for p in s.personen()}
    assert [namen[n] for n in neue] == ["Mara Lenz", "Tom Lenz", "Uli Lenz", "Eva Lenz"]
    for wert in (SHOP, BANK):
        assert namen[kennung(s, wert)["person_id"]] == wert and kennung(s, wert)["eigen"] == 0
    assert {frozenset(p["id"] for p in v["personen"]) for v in s.vorschlaege()} >= {frozenset(kennung(s, w)["person_id"] for w in (SHOP, BANK))}


def test_zuruecknehmen_trennt_zwei_abbilder_mit_derselben_nummer(bestand):
    s = bestand
    s._nummern = False  # wie vor Stufe 77 (#784): SQLite vergibt freie Nummern neu
    s.db.execute("UPDATE personen SET erstellt = '2026-12-01T00:00:00Z'")
    nummer = kennung(s, SHOP)["person_id"]
    zusatzadressen.uebernehmen(s)
    k = s.db.execute("SELECT id FROM konten").fetchone()[0]
    s.db.execute("DELETE FROM personen WHERE id >= ?", (nummer,))
    mail(s, k, IDA, ["kim+news@zweit.example"])
    assert kennung(s, "kim+news@zweit.example")["person_id"] == nummer
    mail(s, k, "mara@lenz.example", [ICH], name="Mara Lenz")
    eigene(s, "kim@zweit.example")
    assert zusatzadressen.uebernehmen(s)["personen"] == 1
    assert zusatzadressen.zuruecknehmen(s)["personen"] == 3
    namen = {p["id"]: p["name"] for p in s.personen()}
    for wert in (SHOP, BANK, "kim+news@zweit.example"):
        assert namen[kennung(s, wert)["person_id"]] == wert


def test_zuruecknehmen_haengt_keinen_vorschlag_an_eine_fremde_person(bestand):
    s = bestand
    s.db.execute("UPDATE personen SET erstellt = '2026-12-01T00:00:00Z'")
    a, ida = kennung(s, SHOP)["person_id"], kennung(s, IDA)["person_id"]
    s.db.execute("INSERT INTO vorschlaege (person_a, person_b, grund, wer, am) VALUES (?, ?, 'name', 'dienst', 'x')", (min(a, ida), max(a, ida)))
    zusatzadressen.uebernehmen(s)
    s.db.execute("UPDATE personen SET erstellt = '2026-12-31T00:00:00Z', name = 'Andere Person' WHERE id = ?", (ida,))  # Nummer neu vergeben
    zusatzadressen.zuruecknehmen(s)
    assert not s.db.execute("SELECT 1 FROM vorschlaege WHERE ? IN (person_a, person_b) AND grund = 'name'", (ida,)).fetchone()


def test_hoechste_nummer_bleibt_bis_es_eine_neuere_person_gibt(s):
    k = konto(s)
    mail(s, k, IDA, [SHOP], name="Ida Sommer")
    eigene(s)
    assert kennung(s, SHOP)["person_id"] == s.db.execute("SELECT MAX(id) FROM personen").fetchone()[0]
    assert zusatzadressen.uebernehmen(s)["geblieben"] == 1
    mail(s, k, "mara@lenz.example", [ICH], name="Mara Lenz")
    assert zusatzadressen.uebernehmen(s)["personen"] == 1


def test_was_claude_nicht_sieht_bleibt_verborgen(bestand):
    s = bestand
    # Im Zweifel verborgen ist auch, wen ein offener Vorschlag mit jemandem verbindet, den Claude nicht sieht.
    s.db.execute("UPDATE personen SET nicht_fuer_claude = 1 WHERE id = ?", (kennung(s, BANK)["person_id"],))
    vorher = [z[0] for z in s.db.execute("SELECT id FROM verborgene_personen ORDER BY 1")]
    assert len(vorher) == 2 and zusatzadressen.uebernehmen(s)["geblieben"] == 2
    assert [z[0] for z in s.db.execute("SELECT id FROM verborgene_personen ORDER BY 1")] == vorher


def test_verborgene_adresse_ohne_person_bleibt_verborgen(bestand):
    s = bestand
    s.db.execute("UPDATE kennungen SET person_id = NULL, stand = 'vergessen', verborgen = 1 WHERE wert = ?", (SHOP,))
    assert zusatzadressen.uebernehmen(s)["geblieben"] == 1
    assert tuple(kennung(s, SHOP)[f] for f in ("eigen", "stand", "verborgen")) == (0, "vergessen", 1)


def test_nach_dem_zuruecknehmen_geht_auch_die_zurueckgehaltene_nicht_mehr(s):
    k = konto(s)
    mail(s, k, IDA, [SHOP], name="Ida Sommer")
    mail(s, k, IDA, [BANK])
    eigene(s)
    ergebnis = zusatzadressen.uebernehmen(s)
    assert (ergebnis["adressen"], ergebnis["geblieben"]) == (1, 1)
    assert zusatzadressen.zuruecknehmen(s)["adressen"] == 1
    mail(s, k, "mara@lenz.example", [ICH], name="Mara Lenz")
    assert zusatzadressen.uebernehmen(s)["adressen"] == 0
    assert kennung(s, SHOP)["eigen"] == kennung(s, BANK)["eigen"] == 0


def test_trennen_danach_loescht_keinen_fremden_vorschlag(bestand):
    """Die Zusammenführung merkt sich ihre Vorschlagskopien nach Nummer; die Übernahme kann die Nummer freigeben."""
    s = bestand
    shop = kennung(s, SHOP)["person_id"]
    a, b = (s.person_anlegen({"name": n})["id"] for n in ("Mara Lenz", "Mara L."))
    s.db.execute("INSERT INTO vorschlaege (person_a, person_b, grund, wer, am) VALUES (?, ?, 'name', 'dienst', 'x')", (shop, b))
    s.personen_zusammenfuehren(a, b)
    nummer, kopien = s.db.execute("SELECT id, json_extract(abbild, '$.vorschlaege') FROM zusammenfuehrungen").fetchone()
    kopie, stand = json.loads(kopien)[0]
    zusatzadressen.uebernehmen(s)
    assert not s.db.execute("SELECT 1 FROM vorschlaege WHERE id = ?", (kopie,)).fetchone()
    c, d = (s.person_anlegen({"name": n})["id"] for n in ("Tom Lenz", "T. Lenz"))
    s.db.execute("INSERT INTO vorschlaege (id, person_a, person_b, grund, wer, am, stand) VALUES (?, ?, ?, 'name', 'dienst', 'x', ?)",
                 (kopie, c, d, stand))
    s.zusammenfuehrung_zuruecknehmen(nummer)
    assert tuple(s.db.execute("SELECT person_a, person_b FROM vorschlaege WHERE id = ?", (kopie,)).fetchone()) == (c, d)


def _notiz(s, p):
    s.person_aendern(p, {"notiz": "Zweitkonto"})


def _name(s, p):
    s.person_aendern(p, {"name": "Shop-Konto"})


def _sofort(s, p):
    s.db.execute("UPDATE personen SET sofort_melden = 1 WHERE id = ?", (p,))


def _weitere(s, p):
    s.kennung_zuordnen(p, {"art": "telefon", "wert": "+49 170 0000001"})


def _stil(s, p):
    s.db.execute("INSERT INTO stilprofile (person_id, merkmal, aenderung, geaendert) VALUES (?, 'du_sie', 'sie', 'x')", (p,))


def _merkmal(s, p):
    s.db.execute("INSERT INTO merkmale (person_id, merkmal) VALUES (?, 'privat')", (p,))


def _akte(s, p):
    s.db.execute("INSERT INTO linkedin_abgelehnt (person_id, profil) VALUES (?, 'x')", (p,))


@pytest.mark.parametrize("festlegen", [_notiz, _name, _sofort, _weitere, _stil, _merkmal, _akte])
def test_was_der_betreiber_festgelegt_hat_bleibt(bestand, festlegen):
    s = bestand
    person = kennung(s, SHOP)["person_id"]
    festlegen(s, person)
    ergebnis = zusatzadressen.uebernehmen(s)
    assert (ergebnis["adressen"], ergebnis["geblieben"]) == (1, 1)
    assert kennung(s, SHOP)["person_id"] == person and kennung(s, SHOP)["eigen"] == 0
    assert person in {p["id"] for p in s.personen()}


def test_festgelegter_absender_bleibt(bestand):
    s = bestand
    s.db.execute("INSERT INTO persoenliche_absender (kennung_id, am, wer) VALUES (?, 'x', 'ich')", (kennung(s, SHOP)["id"],))
    assert zusatzadressen.uebernehmen(s)["geblieben"] == 1 and kennung(s, SHOP)["eigen"] == 0


def _vorgang(s):
    nachricht = s.db.execute("SELECT nachricht_id FROM empfaenger WHERE kennung_id = ?", (kennung(s, SHOP)["id"],)).fetchone()[0]
    s.vorgang_anlegen("Gartentisch", [nachricht], "vertrag")


def _veranstalter(s):
    s.db.execute("PRAGMA foreign_keys = OFF")
    _einfuegen(s, "termine", veranstalter_id=kennung(s, SHOP)["id"])


def _teilnehmer(s):
    s.db.execute("PRAGMA foreign_keys = OFF")
    _einfuegen(s, "teilnehmer", kennung_id=kennung(s, SHOP)["id"])


def _einfuegen(s, tabelle, **werte):
    """Eine Zeile mit irgendetwas in den Pflichtspalten."""
    for z in s.db.execute(f"PRAGMA table_info({tabelle})").fetchall():
        if z["notnull"] and z["dflt_value"] is None and z["name"] != "id":
            werte.setdefault(z["name"], 1)
    s.db.execute(f"INSERT INTO {tabelle} ({', '.join(werte)}) VALUES ({', '.join('?' * len(werte))})", list(werte.values()))


@pytest.mark.parametrize("anhaengen", [_vorgang, _veranstalter, _teilnehmer])
def test_was_an_einem_vorgang_oder_termin_haengt_bleibt(bestand, anhaengen):
    s = bestand
    anhaengen(s)
    ergebnis = zusatzadressen.uebernehmen(s)
    assert (ergebnis["adressen"], ergebnis["geblieben"]) == (1, 1)
    assert kennung(s, SHOP)["eigen"] == 0 and kennung(s, SHOP)["person_id"] is not None


# ---- Befehl -------------------------------------------------------------------------------------------------------

def test_befehl_nennt_nur_zahlen(bestand):
    s = bestand
    vorher = abbild(s, ohne=())
    text = _zusatzadressen_befehl(s, ["pruefen"])
    assert "2" in text and "robin" not in text.lower() and abbild(s, ohne=()) == vorher
    zusatzadressen.uebernehmen(s)
    assert "2" in _zusatzadressen_befehl(s, ["zuruecknehmen"])
    with pytest.raises(Fehler):
        _zusatzadressen_befehl(s, ["loeschen"])
    assert json.loads(s.db.execute("SELECT angaben FROM verlauf WHERE art = ?", (zusatzadressen.ZURUECK,)).fetchone()[0])["kennungen"]
