"""Regelarten „Domain“ und „Betreff-Muster“ im Dienst (#269, Teil von #247). Neben der Absender-Regel (#245) gibt es zwei
Arten, die ein Muster statt eines Absenders tragen; Ziel bleibt „Rundschreiben“ (#252). Noch ohne Oberfläche. Alle Daten sind
erfunden.

Festgelegte Schnittstelle (die Umsetzung trifft sie genau):

inbox.speicher
  Neue Schema-Stufe 31: absender_regeln trägt zusätzlich art ('absender' | 'domain' | 'betreff') und muster; kennung_id ist
      nur bei art 'absender' gesetzt. Bestehende Regeln bleiben unverändert.
  Speicher.regel_muster_anlegen(muster: dict {art: 'domain' | 'betreff', wert}, wer: str = "ich") -> Regel
      regel_muster: Art oder Wert ungültig (Domain: Kleinschreibung, mindestens ein Punkt, nur Buchstaben, Ziffern, Bindestrich;
      Betreff-Muster: 4 bis 120 Zeichen); regel_leer: das Muster träfe keine Unterhaltung. Gilt schon eine Regel mit
      demselben Muster (Groß- und Kleinschreibung egal), kommt sie zurück.
  Regel = wie bisher, dazu "art", "muster" (None bei art 'absender'); "absender" ist bei Muster-Regeln None; "belege" leer.
  Wirkung: Unterhaltungen (nicht Gruppe, nicht Meldung) mit mindestens einer eingehenden Nachricht, die zum Muster passt
      (Domain: Absender-Adresse endet auf @domain, genau diese Domain; Betreff-Muster: Betreff beginnt damit, Groß- und
      Kleinschreibung egal) stehen unter „Rundschreiben“ — außer der Betreiber hat in ihr geantwortet (ausgehende Nachricht),
      ein bekannter Kontakt ist beteiligt oder ein Absender ist als persönlich festgelegt.

inbox.dienst
  POST /api/regeln mit Körper {"muster": {"art", "wert"}} -> {"regel": Regel}; Zurücknehmen wie bisher.
"""
import pytest

from inbox import speicher as speicher_modul, texte, texte_de, texte_en
from inbox.speicher import Fehler, Speicher
from test_dienst import MIT
from test_lernen_regeln import (  # noqa: F401  (Fixtures und Hilfen der Absender-Regel)
    ANNA, BRANDT, ICH, IDA, KRUMM, LENA, PERSOENLICH, _vor, bereich, dienst, einteilung, kennung, mail, mit_regel, welt,
    zahl_der_regeln)

KRUMM_SERVICE = ("Gartencenter Krumm Service", "service@gartencenter-krumm.example")
KRUMM_FALSCH = ("Krumm Nachahmer", "post@evil-gartencenter-krumm.example")  # endet auf …gartencenter-krumm.example, aber nicht auf @…
KRUMM_SUB = ("Krumm Neuigkeiten", "a@news.gartencenter-krumm.example")  # Unterdomain: andere Domain
DOMAIN = {"art": "domain", "wert": "gartencenter-krumm.example"}
BETREFF = {"art": "betreff", "wert": "Wochenangebote"}


def angeboten(s, konto, wer, betreff, **kw):
    return mail(s, konto, wer, betreff=betreff, **kw)


# ---- Domain --------------------------------------------------------------------------------------------------------

def test_domain_regel_sortiert_alle_absender_der_domain_nach_rundschreiben(welt):
    """GIVEN Unterhaltungen von zwei Adressen bei gartencenter-krumm.example, einer Nachahmer-Domain, einer Unterdomain und Anna
    WHEN der Betreiber die Domain-Regel anlegt
    THEN stehen genau die Unterhaltungen der beiden Adressen unter „Rundschreiben“, auch künftige und für Claude; Nachahmer,
    Unterdomain und Anna bleiben."""
    s, k = welt
    krumm, service = mail(s, k["mail"], KRUMM), mail(s, k["mail"], KRUMM_SERVICE)
    bleiben = [mail(s, k["mail"], w) for w in (KRUMM_FALSCH, KRUMM_SUB, ANNA)]
    assert all(bereich(s, u) in PERSOENLICH for u in [krumm, service, *bleiben])
    regel = s.regel_muster_anlegen({"art": "domain", "wert": "Gartencenter-Krumm.example"})  # Schreibweise egal
    assert regel["art"] == "domain" and regel["muster"] == "gartencenter-krumm.example" and regel["absender"] is None
    assert regel["ziel"] == "rundschreiben" and regel["belege"] == [] and regel["aufgehoben"] is None and regel["betrifft"] == 2
    assert bereich(s, krumm) == bereich(s, service) == "rundschreiben"
    assert all(bereich(s, u) in PERSOENLICH for u in bleiben)
    spaeter = mail(s, k["mail"], KRUMM_SERVICE)
    assert bereich(s, spaeter) == "rundschreiben" and bereich(s, spaeter, fuer_claude=True) == "rundschreiben"
    assert {u["id"] for u in s.wartet_auf_mich(anzahl=200)["unterhaltungen"]} >= set(bleiben)
    assert not {krumm, service, spaeter} & {u["id"] for u in s.wartet_auf_mich(anzahl=200)["unterhaltungen"]}


# ---- Betreff-Muster ------------------------------------------------------------------------------------------------

def test_betreff_muster_greift_nur_am_anfang_ohne_gross_und_kleinschreibung(welt):
    """GIVEN Mails mit „Wochenangebote KW 49“ (zwei Absender), „WOCHENANGEBOTE“, „Re: Wochenangebote“ und „Unsere Wochenangebote“
    WHEN der Betreiber das Betreff-Muster „Wochenangebote“ anlegt
    THEN stehen die ersten drei unter „Rundschreiben“, die letzten beiden bleiben."""
    s, k = welt
    treffer = [angeboten(s, k["mail"], BRANDT, "Wochenangebote KW 49"), angeboten(s, k["mail"], KRUMM, "Wochenangebote KW 50"),
               angeboten(s, k["mail"], ANNA, "WOCHENANGEBOTE zum Wochenende")]
    # andere Absender: Unterhaltungen eines Absenders bilden einen Verlauf, die Zeile gehört dann seiner neuesten (#382)
    bleiben = [angeboten(s, k["mail"], ("Laden Fünf", "fuenf@laden-fuenf.example"), "Re: Wochenangebote"),
               angeboten(s, k["mail"], ("Laden Sechs", "sechs@laden-sechs.example"), "Unsere Wochenangebote")]
    regel = s.regel_muster_anlegen(BETREFF)
    assert regel["art"] == "betreff" and regel["muster"] == "Wochenangebote" and regel["betrifft"] == 3
    assert [bereich(s, u) for u in treffer] == ["rundschreiben"] * 3
    assert all(bereich(s, u) in PERSOENLICH for u in bleiben)
    assert bereich(s, angeboten(s, k["mail"], LENA, "wochenangebote neu")) == "rundschreiben"  # künftige


def test_betreff_muster_vergleicht_auch_umlaute_ohne_gross_und_kleinschreibung(welt):
    s, k = welt
    u = angeboten(s, k["mail"], BRANDT, "ÜBERRASCHUNG für dich")
    zerlegt = angeboten(s, k["mail"], KRUMM, "U\u0308berraschung zum Fest")  # Ü als U und Trema getrennt geschrieben
    s.regel_muster_anlegen({"art": "betreff", "wert": "Überraschung"})
    assert bereich(s, u) == bereich(s, zerlegt) == "rundschreiben"


# ---- Ausnahmen: nie wegräumen, was dem Betreiber wichtig ist -------------------------------------------------------

@pytest.mark.parametrize("muster", [DOMAIN, BETREFF])
def test_antwort_kontakt_und_festlegung_gehen_der_regel_vor(welt, muster):
    """GIVEN je eine Unterhaltung, in der der Betreiber geantwortet hat, eine mit bekanntem Kontakt, eine mit als persönlich
    festgelegtem Absender und eine gewöhnliche, alle zum Muster passend
    WHEN die Regel angelegt wird
    THEN bleiben die ersten drei, wo sie waren; nur die gewöhnliche steht unter „Rundschreiben“."""
    s, k = welt
    s.person_anlegen({"name": IDA[0], "kennungen": [kennung(IDA)]})
    s.absender_persoenlich(kennung(LENA), True)
    haus = "gartencenter-krumm.example" if muster is DOMAIN else "moebelhaus-brandt.example"

    def von(n):  # je Unterhaltung ein eigener Absender des Hauses: sonst wären es ein Verlauf und eine Zeile (#382)
        return (f"Haus {n}", f"post{n}@{haus}")
    betreff = "Wochenangebote KW 49"
    gewoehnlich = angeboten(s, k["mail"], von(1), betreff)
    beantwortet = angeboten(s, k["mail"], von(2), betreff, faden="beantwortet", zeit=_vor(days=4))
    angeboten(s, k["mail"], von(2), betreff, faden="beantwortet", zeit=_vor(days=3), ausgehend=True)
    mit_kontakt = angeboten(s, k["mail"], IDA, betreff, faden="kontakt", zeit=_vor(days=4))
    angeboten(s, k["mail"], von(3), betreff, faden="kontakt", zeit=_vor(days=3))
    festgelegt = angeboten(s, k["mail"], LENA, betreff, faden="festgelegt", zeit=_vor(days=4))
    angeboten(s, k["mail"], von(4), betreff, faden="festgelegt", zeit=_vor(days=3))
    vorher = {u: bereich(s, u) for u in (beantwortet, mit_kontakt, festgelegt)}
    regel = s.regel_muster_anlegen(muster)
    assert bereich(s, gewoehnlich) == "rundschreiben" and regel["betrifft"] == 1
    assert {u: bereich(s, u) for u in vorher} == vorher
    assert all(b != "rundschreiben" for b in vorher.values())


# ---- Anlegen: Prüfung, doppelt, nur Betreiber ----------------------------------------------------------------------

@pytest.mark.parametrize("muster", [
    {"art": "domain", "wert": "@gartencenter-krumm.example"}, {"art": "domain", "wert": "krumm"}, {"art": "domain", "wert": ""},
    {"art": "domain", "wert": "garten center.example"}, {"art": "domain", "wert": "a" * 250 + ".example"},
    {"art": "betreff", "wert": ""}, {"art": "betreff", "wert": "Re:"}, {"art": "betreff", "wert": "x" * 121},
    {"art": "betreff", "wert": "Zeile\x07zwei"}, {"art": "absender", "wert": "a@b.example"}, {"art": "domain", "wert": 5},
    {"art": "betreff"}, {"wert": "Wochenangebote"}])
def test_ungueltiges_muster_wird_abgelehnt(welt, muster):
    s, k = welt
    mail(s, k["mail"], KRUMM, betreff="Wochenangebote")
    with pytest.raises(Fehler) as f:
        s.regel_muster_anlegen(muster)
    assert f.value.code in ("regel_muster", "eingabe") and zahl_der_regeln(s) == 0


def test_kein_muster_ohne_wirkung_und_nichts_ausser_art_und_wert(welt):
    s, k = welt
    mail(s, k["mail"], ANNA)
    for muster in (DOMAIN, BETREFF):
        with pytest.raises(Fehler) as f:
            s.regel_muster_anlegen(muster)
        assert f.value.code == "regel_leer"
    with pytest.raises(Fehler) as f:
        s.regel_muster_anlegen({**DOMAIN, "x": 1})
    assert f.value.code == "eingabe" and zahl_der_regeln(s) == 0


def test_zweites_anlegen_liefert_dieselbe_regel_und_nur_der_betreiber(welt):
    s, k = welt
    mail(s, k["mail"], BRANDT, betreff="Wochenangebote KW 49")
    erste = s.regel_muster_anlegen(BETREFF)
    assert s.regel_muster_anlegen({"art": "betreff", "wert": "  WOCHENANGEBOTE "})["id"] == erste["id"] and zahl_der_regeln(s) == 1
    with pytest.raises(Fehler) as f:
        s.regel_muster_anlegen(BETREFF, wer="claude")
    assert f.value.code == "nur_ich"


# ---- Liste, Beleg der Wirkung, Zurücknehmen ------------------------------------------------------------------------

def test_liste_zeigt_art_muster_betrifft_und_beispiele_ohne_text_und_zuruecknehmen_stellt_alles_wieder_her(welt):
    """GIVEN eine Absender-Regel und eine Betreff-Regel mit vier betroffenen Unterhaltungen
    WHEN die Regeln gelesen und die Betreff-Regel zurückgenommen wird
    THEN stehen beide mit Art, Muster, betrifft und höchstens drei Beispielen (Titel und Zeit, nie Text) in der Liste; nach
    der Rücknahme stehen die Unterhaltungen wie vorher und eine zweite Rücknahme lehnt der Speicher ab."""
    s, k = welt
    _, _, absender_regel = mit_regel(s, k["mail"])
    u = [angeboten(s, k["mail"], w, f"Wochenangebote KW {n}", zeit=_vor(days=n)) for n, w in enumerate((KRUMM, KRUMM, ANNA, LENA), 1)]
    vorher = {x: bereich(s, x) for x in u}
    regel = s.regel_muster_anlegen(BETREFF)
    liste = s.regeln()
    assert [r["id"] for r in liste] == [regel["id"], absender_regel["id"]]  # neueste zuerst
    assert regel["betrifft"] == 4 and len(regel["beispiele"]) == 3 and "Geheimer" not in str(liste) and "quark" not in str(liste)
    assert regel["beispiele"][0] == {"titel": "Wochenangebote KW 1", "zeit": regel["beispiele"][0]["zeit"]}
    assert liste[1]["art"] == "absender" and liste[1]["muster"] is None and liste[1]["absender"]["wert"] == BRANDT[1]
    assert {x: bereich(s, x) for x in u} == dict.fromkeys(u, "rundschreiben")
    zurueck = s.regel_zuruecknehmen(regel["id"])
    assert zurueck["aufgehoben"] and {x: bereich(s, x) for x in u} == vorher
    assert [r["id"] for r in s.regeln()] == [absender_regel["id"]]
    with pytest.raises(Fehler) as f:
        s.regel_zuruecknehmen(regel["id"])
    assert f.value.code == "regel_zurueck"
    assert s.db.execute("SELECT COUNT(*) FROM absender_regeln").fetchone()[0] == 2  # nichts gelöscht


def test_nach_zuruecknehmen_darf_dasselbe_muster_neu_angelegt_werden(welt):
    s, k = welt
    mail(s, k["mail"], KRUMM)
    erste = s.regel_muster_anlegen(DOMAIN)
    s.regel_zuruecknehmen(erste["id"])
    zweite = s.regel_muster_anlegen(DOMAIN)
    assert zweite["id"] != erste["id"] and [r["id"] for r in s.regeln()] == [zweite["id"]]


def test_messung_zaehlt_muster_regeln_mit(welt):
    s, k = welt
    mail(s, k["mail"], KRUMM)
    s.regel_muster_anlegen(DOMAIN)
    assert s.lernen_messung()["regeln"] == 1


def test_doch_persoenlich_holt_eine_unterhaltung_aus_der_muster_regel(welt):
    """GIVEN eine Domain-Regel / WHEN der Betreiber bei einer Unterhaltung „Doch persönlich“ wählt / THEN steht sie wieder
    unter Persönlich (der Absender gilt als festgelegt), die Regel selbst gilt weiter."""
    s, k = welt
    u = mail(s, k["mail"], KRUMM)
    regel = s.regel_muster_anlegen(DOMAIN)
    s.handgriff("doch_persoenlich", u)
    assert bereich(s, u) in PERSOENLICH and [r["id"] for r in s.regeln()] == [regel["id"]]


# ---- Migration -----------------------------------------------------------------------------------------------------

def test_datenbank_mit_absender_regel_wird_ohne_verlust_auf_stufe_31_gehoben(tmp_path, monkeypatch):
    """GIVEN eine Datenbank der Stufe 30 mit einer aufgehobenen und einer geltenden Absender-Regel
    WHEN sie mit dem neuen Programm geöffnet wird
    THEN stehen beide unverändert in der Tabelle (art 'absender', ohne Muster), und Muster-Regeln gehen jetzt."""
    assert len(speicher_modul.SCHEMA) >= 31
    pfad = str(tmp_path / "alt.db")
    with monkeypatch.context() as m:
        m.setattr(speicher_modul, "SCHEMA", speicher_modul.SCHEMA[:30])
        alt = Speicher(pfad)
        konto = alt.konto_anlegen({"kanal": "mail", "kurzname": "mail", "bezeichnung": "mail"})["id"]
        alt.eigene_kennung_anlegen({"art": "mail", "wert": ICH[1]})
        for wer, aufgehoben in ((BRANDT, "2026-12-26T10:00:00Z"), (KRUMM, None)):  # Regeln, wie die Stufe 30 sie schrieb
            h = alt.handgriff("nicht_persoenlich", mail(alt, konto, wer))["id"]
            kn = alt.db.execute("SELECT id FROM kennungen WHERE wert = ?", (wer[1],)).fetchone()[0]
            alt.db.execute("INSERT INTO absender_regeln (kennung_id, zeit, handgriff_id, aufgehoben) VALUES (?, ?, ?, ?)",
                           (kn, "2026-12-26T09:00:00Z", h, aufgehoben))
        vorher = [tuple(z) for z in alt.db.execute(
            "SELECT id, kennung_id, ziel, zeit, handgriff_id, aufgehoben, aufgehoben_durch FROM absender_regeln ORDER BY id")]
        alt.schliessen()
    neu = Speicher(pfad)
    assert neu.db.execute("PRAGMA user_version").fetchone()[0] == len(speicher_modul.SCHEMA)
    assert [tuple(z) for z in neu.db.execute(
        "SELECT id, kennung_id, ziel, zeit, handgriff_id, aufgehoben, aufgehoben_durch FROM absender_regeln ORDER BY id")] == vorher
    assert {tuple(z) for z in neu.db.execute("SELECT art, muster FROM absender_regeln")} == {("absender", None)}
    assert [r["absender"]["wert"] for r in neu.regeln()] == [KRUMM[1]] and neu.regeln()[0]["art"] == "absender"
    neu.regel_muster_anlegen({"art": "betreff", "wert": "Wohnzimmer"})  # Muster-Regeln gehen auf der gehobenen Datenbank
    neu.schliessen()


def test_datenmodell_und_fehlertexte():
    from pathlib import Path
    doku = (Path(__file__).resolve().parent.parent / "docs" / "datenmodell.md").read_text(encoding="utf-8")
    assert "Betreff-Muster" in doku and "Domain" in doku and "Stufe 31" in doku
    for code in ("regel_muster", "regel_leer"):
        schluessel = "fehler." + code
        assert texte_de.TEXTE.get(schluessel) and texte_en.TEXTE.get(schluessel), schluessel
        assert texte.text("de", schluessel) != texte.text("en", schluessel)


# ---- Dienst --------------------------------------------------------------------------------------------------------

async def test_dienst_muster_regel_anlegen_lesen_zuruecknehmen(dienst):
    client, s, k = dienst
    u = mail(s, k["mail"], KRUMM, betreff="Wochenangebote KW 49")
    antwort = await client.post("/api/regeln", json={"muster": BETREFF}, headers=MIT)
    assert antwort.status == 200
    regel = (await antwort.json())["regel"]
    assert regel["art"] == "betreff" and regel["betrifft"] == 1 and s.regeln() == [regel]
    assert await (await client.get("/api/regeln", headers=MIT)).json() == {"regeln": [regel]}
    assert bereich(s, u) == "rundschreiben"
    zurueck = await client.post(f"/api/regeln/{regel['id']}/zurueck", json={}, headers=MIT)
    assert zurueck.status == 200 and (await zurueck.json())["regel"]["aufgehoben"] and bereich(s, u) in PERSOENLICH


async def test_dienst_muster_ablehnungen_und_sperren(dienst):
    client, s, k = dienst
    mail(s, k["mail"], KRUMM, betreff="Wochenangebote KW 49")
    for koerper, code in (({"muster": {"art": "domain", "wert": "krumm"}}, "regel_muster"),
                          ({"muster": {"art": "betreff", "wert": "Rabatt-Aktion"}}, "regel_leer")):
        for sprache in ("de", "en"):
            antwort = await client.post("/api/regeln", json=koerper, headers=MIT | {"Accept-Language": sprache})
            assert antwort.status == 400
            assert await antwort.json() == {"fehler": code, "meldung": texte.text(sprache, "fehler." + code)}
    for falsch in ({"muster": "Wochenangebote"}, {"muster": BETREFF, "handgriff": 1}, {"muster": {**BETREFF, "x": 1}}, {"muster": None}):
        assert (await client.post("/api/regeln", json=falsch, headers=MIT)).status == 400, falsch
    _, claude = s.zugang_anlegen("schluessel", "Claude Code am iMac")
    for koepfe in ({}, {"Authorization": "Bearer falsch"}, {"Authorization": "Bearer " + claude}):
        assert (await client.post("/api/regeln", json={"muster": BETREFF}, headers=koepfe)).status == 401
    assert zahl_der_regeln(s) == 0
