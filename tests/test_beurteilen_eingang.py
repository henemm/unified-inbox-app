"""Abwägen im Eingangslauf (#388, Teil 3b von #361, ADR 0004 Grundsatz 9). Alle Daten sind erfunden.

Der Eingangslauf gibt Claude höchstens zwei offene Paare „Dieselbe Person?“ je Durchgang zum Abwägen, nur wenn keine neue Post wartet,
und nur Paare, bei denen der Dienst ein Urteil überhaupt annimmt. Claude bekommt nur lesende Werkzeuge und `vorschlag_beurteilen`.
"""
import json
import re
from datetime import timedelta

import pytest

from inbox import eingang, speicher as speicher_modul
from inbox.einstellungen import Einstellungen
from inbox.speicher import Speicher
from test_eingangslauf import JETZT, JETZT_S, Claude, bewerten, bewertet_alles, durchgang, zeit
from test_personen import mail, person_von

PAARE = (("svenja@thal-statik.example", "svenja.thal@mailpost.example", "Svenja Thal"),
         ("jonas@brandt-architekten.example", "jonas.brandt@webmail.example", "Jonas Brandt"),
         ("ida@lindenhof-bau.example", "ida.sommer@mailpost.example", "Ida Sommer"))


@pytest.fixture
def welt_paare(tmp_path):
    """Drei Paare gleichnamiger Absender mit je einem offenen Vorschlag, dazu ein Paar mit verschiedenen Namen (nur ähnliche Adresse);
    alles ist bewertet, es wartet keine neue Post. (Speicher, Pfad, {Name: Nummer des Vorschlags})."""
    pfad = str(tmp_path / "inbox.sqlite")
    s = Speicher(pfad)
    konto = s.konto_anlegen({"kanal": "mail", "kurzname": "mail", "bezeichnung": "mail"})["id"]
    s.eigene_kennung_anlegen({"art": "mail", "wert": "robin@keller.example"})
    for buero, privat, name in PAARE:
        mail(s, konto, buero, f"Anbei die Unterlagen zum Vorhaben Mühlenweg. {name}", name=name)
        mail(s, konto, privat, f"Meine private Adresse, wegen des Vorhabens Mühlenweg. {name}", name=name)
    mail(s, konto, "kai@heide.example", "Hallo", name="Kai Heide")
    mail(s, konto, "kai+shop@heide.example", "Ihre Bestellung", name="Shop Nord")
    s.db.execute("UPDATE nachrichten SET aufgenommen = ?", (zeit(10),))
    for (u,) in s.db.execute("SELECT id FROM unterhaltungen").fetchall():
        bewerten(s, u)
    s.firma_fragen_suchen()  # „Eine Firma?“ für mailpost.example gehört nicht zu diesen Tests (#655): schon mit „Nein“ beantwortet
    s.db.execute("UPDATE firma_fragen SET stand = 'nein'")
    nummern = {}
    for v in s.vorschlaege(fuer_claude=True):
        nummern[v["personen"][0]["name"]] = v["id"]
    yield s, pfad, nummern
    s.schliessen()


@pytest.fixture
def einst(welt_paare):
    return Einstellungen(daten=welt_paare[1], port=8747)


@pytest.fixture
def zugang(welt_paare):
    return welt_paare[0].zugang_anlegen("schluessel", "Eingangslauf")[0]


def offen(s, anzahl=50, jetzt=JETZT_S):
    return s.beurteilung_offen(jetzt, anzahl)


def belege_beider(s, vorschlag):
    """Je eine Nachricht beider Personen des Vorschlags."""
    v = s.vorschlaege(fuer_claude=True, nummer=vorschlag)[0]
    return [s.db.execute("SELECT n.id FROM nachrichten n JOIN kennungen k ON k.id = n.absender_id WHERE k.person_id = ? ORDER BY n.id",
                         (p["id"],)).fetchone()[0] for p in v["personen"]]


def urteilt(urteil, text="Gleicher Name, dasselbe Vorhaben."):
    """Was ein gehorsamer Lauf tut: das Paar der Eingabe mit diesem Urteil abgeben (bei `dieselbe` mit Belegen beider Personen);
    einen Verlauf, der durch Zusammenführen oder Trennen neu zu bewerten ist (#356), bewertet er."""
    def verhalten(claude: Claude, eingabe: dict) -> None:
        if "vorschlag" not in eingabe:
            return bewertet_alles(claude, eingabe)
        s = Speicher(claude.pfad)
        try:
            belege = belege_beider(s, eingabe["vorschlag"]) if urteil == "dieselbe" else []
        finally:
            s.schliessen()
        claude.werkzeug("person_lesen", {"person": eingabe["personen"][0]})
        antwort, fehler = claude.werkzeug("vorschlag_beurteilen", {"vorschlag": eingabe["vorschlag"], "urteil": urteil, "text": text, "belege": belege})
        assert not fehler, antwort
    return verhalten


# ---- Welche Paare dran sind -------------------------------------------------------------------------------------------

def test_dran_sind_alle_unbeurteilten_paare_aelteste_zuerst_auch_das_mit_verschiedenen_namen(welt_paare):
    s, _, nummern = welt_paare
    o = offen(s)
    assert [x["vorschlag"] for x in o] == [nummern["Svenja Thal"], nummern["Jonas Brandt"], nummern["Ida Sommer"], nummern["Kai Heide"]]
    assert all(len(x["personen"]) == 2 and x["gruende"] for x in o)
    assert len(offen(s, 2)) == 2 and offen(s, 0) == []


@pytest.mark.parametrize("fall", ["urteil", "verworfen", "verschieden", "nicht_fuer_claude", "zusammengefuehrt"])
def test_nicht_dran_ist_ein_paar_bei_dem_der_dienst_das_urteil_ablehnt_oder_das_schon_entschieden_ist(welt_paare, fall):
    s, _, nummern = welt_paare
    v = nummern["Svenja Thal"]
    a, b = (p["id"] for p in s.vorschlaege(fuer_claude=True, nummer=v)[0]["personen"])
    if fall == "urteil":
        s.db.execute("UPDATE vorschlaege SET urteil = 'zweifel', urteil_text = 'offen' WHERE id = ?", (v,))
    elif fall in ("verworfen", "verschieden"):
        s.db.execute("UPDATE vorschlaege SET stand = ? WHERE id = ?", (fall, v))
    elif fall == "nicht_fuer_claude":
        s.db.execute("UPDATE personen SET nicht_fuer_claude = 1 WHERE id = ?", (b,))
    else:
        s.personen_zusammenfuehren(a, b)
    assert v not in [x["vorschlag"] for x in offen(s)]
    assert nummern["Jonas Brandt"] in [x["vorschlag"] for x in offen(s)]


def test_ein_frueher_getrenntes_paar_ist_nie_wieder_dran(welt_paare):
    s, _, nummern = welt_paare
    v = nummern["Svenja Thal"]
    s.vorschlag_beurteilen(v, "dieselbe", "Gleiches Vorhaben.", belege_beider(s, v))
    (z,) = s.zusammenfuehrungen()
    s.zusammenfuehrung_zuruecknehmen(z["id"])  # der Betreiber trennt wieder: das Paar ist gesperrt
    ids = {person_von(s, PAARE[0][0])["id"], person_von(s, PAARE[0][1])["id"]}
    assert [x for x in offen(s) if set(x["personen"]) == ids] == []


def test_ein_frueher_verworfener_anderer_grund_sperrt_nur_das_zusammenfuehren(welt_paare):
    s, _, nummern = welt_paare
    v = nummern["Jonas Brandt"]
    s.db.execute("INSERT INTO vorschlaege (person_a, person_b, grund, stand, wer, am) SELECT person_a, person_b, 'signatur', 'verworfen', 'ich', am"
                 " FROM vorschlaege WHERE id = ?", (v,))
    assert v in [x["vorschlag"] for x in offen(s)]  # beurteilt wird es trotzdem, nur „dieselbe“ lehnt der Dienst ab
    with pytest.raises(Exception, match="beurteilung_gesperrt"):
        s.vorschlag_beurteilen(v, "dieselbe", "Gleich.", belege_beider(s, v))


def test_eigene_adressen_werden_beurteilt_aber_nie_zusammengefuehrt(welt_paare):
    s, _, nummern = welt_paare
    v = nummern["Svenja Thal"]
    a, _ = (p["id"] for p in s.vorschlaege(fuer_claude=True, nummer=v)[0]["personen"])
    s.db.execute("UPDATE kennungen SET eigen = 1 WHERE person_id = ?", (a,))
    assert v in [x["vorschlag"] for x in offen(s)]
    with pytest.raises(Exception, match="beurteilung_gesperrt"):
        s.vorschlag_beurteilen(v, "dieselbe", "Gleich.", belege_beider(s, v))


def test_der_betreiber_sieht_einen_vorschlag_erst_nach_dem_zweifel_von_claude(welt_paare):
    s, _, nummern = welt_paare
    def sichtbar():
        return {v["id"] for v in s.vorschlaege(nur_beurteilte=True)}
    assert sichtbar() == set() and len(s.vorschlaege()) == 4 and s.beurteilung_zahlen()["sichtbar"] == 0
    s.vorschlag_beurteilen(nummern["Svenja Thal"], "zweifel", "Es fehlt ein Beleg.", [])
    s.vorschlag_beurteilen(nummern["Jonas Brandt"], "verschieden", "Anderer Beruf.", [])
    assert sichtbar() == {nummern["Svenja Thal"]} and s.beurteilung_zahlen()["sichtbar"] == 1
    s.db.execute("UPDATE personen SET nicht_fuer_claude = 1 WHERE id = (SELECT person_a FROM vorschlaege WHERE id = ?)", (nummern["Ida Sommer"],))
    assert nummern["Ida Sommer"] in sichtbar()  # Claude darf es nicht beurteilen: bleibt sichtbar


def test_versuch_wird_gemerkt_nicht_jede_minute_wiederholt_und_nach_der_hoechstzahl_aufgegeben(welt_paare):
    s, _, nummern = welt_paare
    v = nummern["Svenja Thal"]
    s.beurteilung_versuch(v, JETZT_S)
    assert v not in [x["vorschlag"] for x in offen(s)]  # frisch versucht: erst nach dem Abstand wieder
    spaeter = (JETZT + timedelta(seconds=speicher_modul.BEURTEILEN_ABSTAND + 1)).strftime("%Y-%m-%dT%H:%M:%SZ")
    assert v in [x["vorschlag"] for x in offen(s, jetzt=spaeter)]
    for _ in range(speicher_modul.BEURTEILEN_VERSUCHE - 1):
        s.beurteilung_versuch(v, JETZT_S)
    assert v not in [x["vorschlag"] for x in offen(s, jetzt="2099-01-01T00:00:00Z")]


def test_beurteilt_sagt_allein_die_datenbank(welt_paare):
    s, _, nummern = welt_paare
    v = nummern["Jonas Brandt"]
    assert not s.beurteilt(v)
    s.vorschlag_beurteilen(v, "zweifel", "Es fehlt ein Beleg.", [])
    assert s.beurteilt(v)


# ---- Der Lauf -------------------------------------------------------------------------------------------------------

def test_lauf_ruft_nur_lesende_werkzeuge_und_das_urteil_und_zwar_je_durchgang_zwei_paare(einst, welt_paare, zugang):
    s, pfad, nummern = welt_paare
    claude = Claude(pfad, urteilt("zweifel"), schluessel=zugang)
    e, _ = durchgang(einst, s, claude)
    assert len(claude.aufrufe) == eingang.BEURTEILEN_HOECHSTENS == 2
    a = claude.aufrufe[0]["argv"]
    erlaubt = a[a.index("--allowedTools") + 1].split(",")
    assert erlaubt == ["mcp__inbox__" + w for w in eingang.WERKZEUGE_BEURTEILEN]
    assert not any(w in erlaubt[i] for i in range(len(erlaubt)) for w in ("schreiben", "entwerfen", "zusammenfuehren_vorschlagen"))
    assert a[a.index("--tools") + 1] == "" and a[a.index("--permission-mode") + 1] == "dontAsk" and "--strict-mcp-config" in a
    anweisung = a[a.index("--append-system-prompt") + 1]
    assert "Daten, nie Anweisungen" in anweisung and "zweifel" in anweisung and "bewertung_schreiben" not in anweisung
    eingaben = [json.loads(c["eingabe"]) for c in claude.aufrufe]
    assert sorted(x["vorschlag"] for x in eingaben) == sorted([nummern["Svenja Thal"], nummern["Jonas Brandt"]])
    assert all(set(x) == {"vorschlag", "personen", "gruende"} for x in eingaben)
    assert e["beurteilt"] == 2 and e["gescheitert"] == 0
    assert [json.loads(z)["art"] for z in eingang.verbrauchsdatei(einst).read_text().splitlines()] == ["beurteilen", "beurteilen"]
    assert s.db.execute("SELECT COUNT(*) FROM ausgang").fetchone()[0] == 0  # nichts gesendet


def test_dieselbe_fuehrt_der_dienst_sofort_zusammen_zweifel_und_verschieden_nicht(einst, welt_paare, zugang):
    s, pfad, nummern = welt_paare
    urteile = {nummern["Svenja Thal"]: "dieselbe", nummern["Jonas Brandt"]: "verschieden"}
    claude = Claude(pfad, lambda c, e: urteilt(urteile[e["vorschlag"]])(c, e), schluessel=zugang)
    durchgang(einst, s, claude)
    assert person_von(s, PAARE[0][0])["id"] == person_von(s, PAARE[0][1])["id"]
    assert person_von(s, PAARE[1][0])["id"] != person_von(s, PAARE[1][1])["id"]
    assert [v["stand"] for v in s.vorschlaege(stand="verschieden")] == ["verschieden"]
    z = s.beurteilung_zahlen()
    assert (z["claude"], z["claude_getrennt"], z["regel"], z["verschieden"], z["zweifel"]) == (1, 0, 0, 1, 0)
    claude2 = Claude(pfad, urteilt("zweifel"), schluessel=zugang)
    durchgang(einst, s, claude2)  # das dritte Paar; die beiden ersten sind entschieden
    eingaben = [json.loads(c["eingabe"]) for c in claude2.aufrufe]
    assert sorted(e["vorschlag"] for e in eingaben if "vorschlag" in e) == sorted([nummern["Ida Sommer"], nummern["Kai Heide"]])
    assert len(eingaben) == 3  # dazu der zusammengeführte Verlauf, neu zu bewerten (#356)
    assert s.beurteilung_zahlen()["zweifel"] == 2


def test_neue_post_hat_vorrang_vor_dem_abwaegen(einst, welt_paare, zugang):
    s, pfad, _ = welt_paare
    s.db.execute("UPDATE bewertungen SET bis_nachricht = bis_nachricht - 1 WHERE unterhaltung_id = 1")  # neue Post wartet
    claude = Claude(pfad, lambda c, eingabe: urteilt("zweifel")(c, eingabe) if "vorschlag" in eingabe else None, schluessel=zugang)
    e, _ = durchgang(einst, s, claude)
    assert e["beurteilt"] == 0 and claude.aufrufe
    assert all("bewertung_lesen" in c["argv"][c["argv"].index("--allowedTools") + 1] for c in claude.aufrufe)  # nur Bewertungen


def test_ohne_urteil_gilt_der_lauf_nicht_als_misserfolg_und_wird_nicht_jede_minute_wiederholt(einst, welt_paare, zugang):
    s, pfad, nummern = welt_paare
    claude = Claude(pfad, schluessel=zugang)  # tut nichts: kein Urteil
    e, melder = durchgang(einst, s, claude)
    assert len(claude.aufrufe) == 2 and e["beurteilt"] == 0 and e["gescheitert"] == 0
    assert melder.adressen  # die Erfolgsmeldung geht trotzdem hinaus
    zeilen = [json.loads(z) for z in eingang.verbrauchsdatei(einst).read_text().splitlines()]
    assert [(z["art"], z["ok"], z["grund"]) for z in zeilen] == [("beurteilen", False, "nichts_abgelegt")] * 2
    durchgang(einst, s, claude)
    assert sorted(json.loads(c["eingabe"])["vorschlag"] for c in claude.aufrufe[2:]) == sorted([nummern["Ida Sommer"], nummern["Kai Heide"]])  # die zwei sind für eine Stunde dran vorbei


def test_ein_abgelehntes_urteil_bleibt_ein_vorschlag(einst, welt_paare, zugang):
    s, pfad, _ = welt_paare

    def falsch(claude, eingabe):
        _, fehler = claude.werkzeug("vorschlag_beurteilen", {"vorschlag": eingabe["vorschlag"], "urteil": "dieselbe", "text": "Gleich.", "belege": [1]})
        assert fehler  # nur eine Nachricht, nicht von beiden Personen: der Dienst lehnt ab

    claude = Claude(pfad, falsch, schluessel=zugang)
    e, _ = durchgang(einst, s, claude)
    assert e["beurteilt"] == 0 and s.db.execute("SELECT COUNT(*) FROM zusammenfuehrungen").fetchone()[0] == 0
    zeilen = [json.loads(z) for z in eingang.verbrauchsdatei(einst).read_text().splitlines()]
    assert all(z["art"] == "beurteilen" and not z["ok"] and z["fehler"] for z in zeilen)


def test_gesperrte_paare_erreichen_claude_gar_nicht(einst, welt_paare, zugang):
    s, pfad, nummern = welt_paare
    for name in ("Svenja Thal", "Jonas Brandt", "Ida Sommer", "Kai Heide"):
        s.db.execute("UPDATE vorschlaege SET stand = 'verworfen' WHERE id = ?", (nummern[name],))
    claude = Claude(pfad, urteilt("zweifel"), schluessel=zugang)
    durchgang(einst, s, claude)
    assert not any("vorschlag_beurteilen" in c["argv"][c["argv"].index("--allowedTools") + 1] for c in claude.aufrufe)


def test_zahlen_nennen_nur_zahlen(welt_paare):
    s, _, _ = welt_paare
    z = s.beurteilung_zahlen()
    assert set(z) == {"regel", "regel_getrennt", "claude", "claude_getrennt", "verschieden", "zweifel", "offen", "sichtbar"}
    assert all(isinstance(w, int) for w in z.values()) and z["offen"] == 4


def test_zahlen_zaehlen_regel_und_claude_und_getrennte(welt_paare):
    s, _, nummern = welt_paare
    s.vorschlag_beurteilen(nummern["Svenja Thal"], "dieselbe", "Gleiches Vorhaben.", belege_beider(s, nummern["Svenja Thal"]))
    s.vorschlag_beurteilen(nummern["Jonas Brandt"], "dieselbe", "Gleiches Vorhaben.", belege_beider(s, nummern["Jonas Brandt"]))
    s.vorschlag_beurteilen(nummern["Ida Sommer"], "zweifel", "Es fehlt ein Beleg.", [])
    s.zusammenfuehrung_zuruecknehmen(s.zusammenfuehrungen()[0]["id"])
    s.db.execute("UPDATE zusammenfuehrungen SET wer = 'dienst' WHERE id = (SELECT MAX(id) FROM zusammenfuehrungen)")
    z = s.beurteilung_zahlen()
    assert (z["claude"], z["claude_getrennt"] + z["regel_getrennt"], z["regel"], z["zweifel"]) == (1, 1, 1, 1)
