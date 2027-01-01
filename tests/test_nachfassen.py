"""Vorgänge 6 (#422, Teil von Epic #426): Nachfassen. Fällig ist es einen Werktag nach einem zugesagten Tag, sonst nach fünf Werktagen
ohne Antwort (feste Regel, kein Modell); „Noch warten“ verschiebt im Einzelfall; Claude legt für fällige Vorgänge vorab einen Entwurf
bereit, gesendet wird nur auf Tipp. Alle Daten sind erfunden."""
import testuhr
import pytest

from inbox import regeln
from inbox.regeln import Fehler
from test_dienst import MIT
from test_vorgang_zuordnung import welt  # noqa: F401 – welt ist eine Fixture
from test_vorgang_zustand import _aus, _fehler, uhr  # noqa: F401 – uhr ist eine Fixture
from test_vorgaenge_web import dienst  # noqa: F401 – dienst ist eine Fixture
from test_eingangslauf import einst, welt_datei, zugang  # noqa: F401 – Fixtures des Eingangslaufs

# 12.1.2027 ist ein Dienstag; die Antwort des Betreibers (_aus) steht dort um 11:45 Uhr.


@pytest.mark.parametrize("tag, n, ergebnis", [
    ("2027-01-12", 5, "2027-01-19"),   # Dienstag + 5 Werktage = nächster Dienstag
    ("2027-01-15", 1, "2027-01-18"),   # Freitag + 1 = Montag
    ("2027-01-16", 1, "2027-01-18"),   # Samstag + 1 = Montag
    ("2027-01-17", 1, "2027-01-18"),   # Sonntag + 1 = Montag
    ("2027-01-14", 3, "2027-01-19"),   # Donnerstag + 3 = Dienstag
    ("2027-01-12", 0, "2027-01-12"),
])
def test_werktage_nach(tag, n, ergebnis):
    assert regeln.werktage_nach(tag, n) == ergebnis


def _andere(s, v, n):
    """Der Betreiber hat geantwortet: andere sind dran, seit Dienstag 12.1."""
    s.db.execute("INSERT INTO vorgang_belege VALUES (?, ?)", (v, _aus(s, n, faden="f1")))  # im Faden des Angebots


def _zeile(s, v):
    return next(z for z in s.vorgaenge_seite() if z["id"] == v)


def test_ohne_zusage_nach_fuenf_werktagen(welt, uhr):
    s, v, n = welt
    _andere(s, v, n)
    z = _zeile(s, v)["nachfassen"]
    assert z == {"ab": "2027-01-19", "faellig": False, "zusage": False}
    uhr["jetzt"] = "2027-01-18T12:00:00Z"
    assert _zeile(s, v)["nachfassen"]["faellig"] is False
    uhr["jetzt"] = "2027-01-19T12:00:00Z"
    assert _zeile(s, v)["nachfassen"] == {"ab": "2027-01-19", "faellig": True, "zusage": False}


def test_mit_zusage_einen_werktag_nach_dem_zugesagten_tag(welt, uhr):
    s, v, n = welt
    _andere(s, v, n)
    s.vorgang_zustand_waehlen(v, "andere", "2027-01-15")          # zugesagt bis Freitag
    assert _zeile(s, v)["nachfassen"] == {"ab": "2027-01-18", "faellig": False, "zusage": True}
    uhr["jetzt"] = "2027-01-15T20:00:00Z"
    assert _zeile(s, v)["nachfassen"]["faellig"] is False
    uhr["jetzt"] = "2027-01-18T08:00:00Z"
    assert _zeile(s, v)["nachfassen"]["faellig"] is True


def test_nur_wer_andere_sind_dran_hat_nachfassen(welt, uhr):
    s, v, n = welt
    assert _zeile(s, v)["nachfassen"] is None                     # du bist dran
    _andere(s, v, n)
    s.vorgang_zustand_waehlen(v, "ruht", "2027-02-01")
    assert _zeile(s, v)["nachfassen"] is None
    s.vorgang_zustand_waehlen(v, "erledigt")
    assert _zeile(s, v)["nachfassen"] is None


def test_noch_warten_verschiebt_um_fuenf_werktage_ab_heute(welt, uhr):
    s, v, n = welt
    _andere(s, v, n)
    _fehler("eingabe", s.vorgang_warten, v)                       # noch nicht fällig: nichts zu verschieben
    uhr["jetzt"] = "2027-01-19T12:00:00Z"
    seite = s.vorgang_warten(v)
    assert seite["nachfassen"] == {"ab": "2027-01-26", "faellig": False, "zusage": False}
    uhr["jetzt"] = "2027-01-26T12:00:00Z"
    assert _zeile(s, v)["nachfassen"]["faellig"] is True


def test_eine_neue_nachricht_hebt_noch_warten_und_nachfassen_auf(welt, uhr):
    s, v, n = welt
    _andere(s, v, n)
    uhr["jetzt"] = "2027-01-19T12:00:00Z"
    s.vorgang_warten(v)
    s.db.execute("INSERT INTO vorgang_belege VALUES (?, ?)", (v, n["antwort"]))
    s.db.execute("UPDATE nachrichten SET zeit = '2027-01-19T13:00:00Z' WHERE id = ?", (n["antwort"],))
    uhr["jetzt"] = "2027-01-19T14:00:00Z"
    assert _zeile(s, v)["zustand"]["zustand"] == "du" and _zeile(s, v)["nachfassen"] is None


def test_noch_warten_gilt_nicht_fuer_die_naechste_runde(welt, uhr):
    s, v, n = welt
    _andere(s, v, n)
    uhr["jetzt"] = "2027-01-19T12:00:00Z"
    s.vorgang_warten(v)
    # der Betreiber schreibt erneut (neue Wartezeit ab dort): die frühere Verschiebung zählt nicht mehr
    zweite = _aus(s, n, text="Kurze Nachfrage.", zeit="2027-01-20T09:00:00+01:00", faden="f9")
    s.db.execute("INSERT INTO vorgang_belege VALUES (?, ?)", (v, zweite))
    uhr["jetzt"] = "2027-01-20T12:00:00Z"
    assert _zeile(s, v)["nachfassen"] == {"ab": "2027-01-27", "faellig": False, "zusage": False}


# ---- Entwurf vorab -----------------------------------------------------------------------------------------------------

def _offen(s, anzahl=10):
    return s.nachfassen_entwurf_offen(uhr_jetzt(s), anzahl)


def uhr_jetzt(s):
    from inbox import speicher as m
    return m._jetzt()


def test_entwurf_wird_nur_fuer_faellige_vorgaenge_bereitgelegt(welt, uhr):
    s, v, n = welt
    _andere(s, v, n)
    assert _offen(s) == []                                        # noch nicht fällig
    uhr["jetzt"] = "2027-01-19T12:00:00Z"
    offen = _offen(s)
    assert [(o["vorgang"], o["nachricht"]) for o in offen] == [(v, n["angebot"])]  # die letzte eingehende Nachricht des Vorgangs


def test_ein_vorhandener_entwurf_von_claude_nach_der_antwort_schliesst_aus(welt, uhr):
    s, v, n = welt
    _andere(s, v, n)
    uhr["jetzt"] = "2027-01-19T12:00:00Z"
    e = s.entwurf_anlegen(n["angebot"], "Guten Tag, kurze Nachfrage zu unserem Angebot.", "claude", [], [n["angebot"]])
    assert _offen(s) == []
    s.entwurf_verwerfen(e["id"], "ich")                           # was der Betreiber verwarf, legt Claude nicht neu an
    assert _offen(s) == []


def test_ein_offener_entwurf_des_betreibers_schliesst_aus(welt, uhr):
    s, v, n = welt
    _andere(s, v, n)
    uhr["jetzt"] = "2027-01-19T12:00:00Z"
    s.entwurf_anlegen(n["angebot"], "Ich schreibe selbst.", "ich")
    assert _offen(s) == []


def test_ein_frueherer_entwurf_vor_der_antwort_zaehlt_nicht(welt, uhr):
    """Der Entwurf, mit dem der Betreiber die Antwort schickte, ist erledigt; das Nachfassen bekommt einen neuen."""
    s, v, n = welt
    e = s.entwurf_anlegen(n["angebot"], "Danke, ich schicke es Ihnen.", "claude", [], [n["angebot"]])
    s.entwurf_verwerfen(e["id"], "ich")
    uhr["jetzt"] = "2027-01-12T09:00:00Z"
    s.db.execute("UPDATE entwuerfe SET zeit = '2027-01-12T09:00:00Z'")
    _andere(s, v, n)
    uhr["jetzt"] = "2027-01-19T12:00:00Z"
    assert [o["vorgang"] for o in _offen(s)] == [v]


def test_versuche_werden_gezaehlt_und_begrenzt(welt, uhr):
    s, v, n = welt
    _andere(s, v, n)
    uhr["jetzt"] = "2027-01-19T12:00:00Z"
    s.nachfassen_versuch(v, uhr["jetzt"])
    assert _offen(s) == []                                        # gerade versucht: erst nach dem Abstand wieder
    from inbox import speicher as m
    uhr["jetzt"] = "2027-01-19T20:00:00Z"
    assert [o["vorgang"] for o in _offen(s)] == [v]
    for _ in range(m.NACHHOLEN_VERSUCHE):
        s.nachfassen_versuch(v, "2027-01-19T00:00:00Z")
    assert _offen(s) == []


def test_ohne_eingehende_nachricht_gibt_es_keinen_entwurf(welt, uhr):
    s, v, n = welt
    s.db.execute("DELETE FROM vorgang_belege WHERE vorgang_id = ?", (v,))
    s.db.execute("INSERT INTO vorgang_belege VALUES (?, ?)", (v, _aus(s, n)))
    s.db.execute("UPDATE nachrichten SET richtung = 'ausgehend' WHERE id IN (?, ?)", (n["angebot"], n["antwort"]))
    uhr["jetzt"] = "2027-01-19T12:00:00Z"
    assert _offen(s) == []


def test_die_zeile_nennt_den_offenen_entwurf(welt, uhr):
    s, v, n = welt
    _andere(s, v, n)
    assert _zeile(s, v)["entwurf"] is None
    e = s.entwurf_anlegen(n["angebot"], "Kurze Nachfrage.", "claude", [], [n["angebot"]])
    assert _zeile(s, v)["entwurf"] == {"id": e["id"], "unterhaltung": e["unterhaltung"], "nachricht": n["angebot"]}


# ---- Web ---------------------------------------------------------------------------------------------------------------

async def test_web_noch_warten(dienst):
    client, s = dienst
    from test_wissen_extrakte import _sichtbar
    nr = _sichtbar(s, 4)
    v = s.vorgang_anlegen("Omas 70.", nr[:2])["id"]
    s.vorgang_zustand_waehlen(v, "andere")
    antwort = await client.post(f"/api/vorgaenge/{v}/warten", json={}, headers=MIT)
    assert antwort.status == 400                                  # noch nicht fällig
    s.db.execute("UPDATE vorgang_zustaende SET seit = ?", (testuhr.vor(30),))
    liste = (await (await client.get("/api/vorgaenge", headers=MIT)).json())["vorgaenge"]
    assert next(z for z in liste if z["id"] == v)["nachfassen"]["faellig"] is True
    antwort = await client.post(f"/api/vorgaenge/{v}/warten", json={}, headers=MIT)
    assert antwort.status == 200
    assert (await antwort.json())["vorgang"]["nachfassen"]["faellig"] is False
    liste = (await (await client.get("/api/vorgaenge", headers=MIT)).json())["vorgaenge"]
    assert next(z for z in liste if z["id"] == v)["nachfassen"]["faellig"] is False


# ---- Der Eingangslauf -------------------------------------------------------------------------------------------------

def _nachfassen_vorbereiten(welt_datei):
    """Alles bewertet (nichts wartet auf Bewertung); in einem Vorgang sind andere dran, seit dem 10.12. (zehn Werktage her)."""
    from test_entwuerfe_nachholen import _letzte
    from test_eingangslauf import JETZT_S
    from test_oberflaeche_ordnung import bewerten
    speicher, _, _ = welt_datei
    speicher.sichere_zusammenfuehren()  # täte sonst der Lauf selbst; der neue Zuschnitt wäre dann zu bewerten (#356)
    for rundschreiben in (False, True):
        for o in speicher.bewertung_offen(JETZT_S, rundschreiben=rundschreiben, anzahl=500):
            bewerten(speicher, o["unterhaltung"], "rundschreiben" if rundschreiben else "zur_kenntnis")
    n = _letzte(speicher, 13)
    v = speicher.vorgang_anlegen("Angebot Umzugsfirma", [n], anlass="Angebot, auf das keine Antwort kam.")["id"]
    speicher.vorgang_zustand_waehlen(v, "andere")
    speicher.db.execute("UPDATE vorgang_zustaende SET seit = '2026-12-10T10:00:00Z', am = ?", (JETZT_S,))
    return speicher, v, n


def test_lauf_legt_den_nachfass_entwurf_vorab_an_und_sendet_nichts(einst, welt_datei, zugang):
    import json
    from inbox import eingang
    from test_eingangslauf import Claude, durchgang
    from test_entwuerfe_nachholen import entwirft
    speicher, v, n = _nachfassen_vorbereiten(welt_datei)
    claude = Claude(welt_datei[2], entwirft, schluessel=zugang)
    e, _ = durchgang(einst, speicher, claude)
    assert [json.loads(c["eingabe"]) for c in claude.aufrufe] == [{"nachricht": n}] and e["nachgefasst"] == 1 and e["gescheitert"] == 0
    a = claude.aufrufe[0]["argv"]
    assert a[a.index("--allowedTools") + 1] == "mcp__inbox__antwort_vorbereiten,mcp__inbox__antwort_entwerfen"
    assert "nachzufassen" in a[a.index("--append-system-prompt") + 1] or "Nachfassen ist fällig" in a[a.index("--append-system-prompt") + 1]
    assert [(z[0], z[1]) for z in speicher.db.execute("SELECT herkunft, zustand FROM entwuerfe WHERE nachricht_id = ?", (n,))] == [("claude", "offen")]
    assert speicher.vorgaenge_seite()[0]["entwurf"]["nachricht"] == n
    assert speicher.db.execute("SELECT COUNT(*) FROM ausgang").fetchone()[0] == 0
    assert [json.loads(z)["art"] for z in eingang.verbrauchsdatei(einst).read_text().splitlines()] == ["nachfassen"]
    claude2 = Claude(welt_datei[2], entwirft, schluessel=zugang)
    durchgang(einst, speicher, claude2)
    assert claude2.aufrufe == []                                  # liegt schon bereit: kein zweiter Lauf


def test_lauf_fasst_nicht_nach_solange_es_nicht_faellig_ist(einst, welt_datei, zugang):
    from test_eingangslauf import Claude, durchgang
    from test_entwuerfe_nachholen import entwirft
    speicher, v, n = _nachfassen_vorbereiten(welt_datei)
    speicher.db.execute("UPDATE vorgang_zustaende SET seit = '2026-12-23T10:00:00Z'")
    claude = Claude(welt_datei[2], entwirft, schluessel=zugang)
    e, _ = durchgang(einst, speicher, claude)
    assert claude.aufrufe == [] and e["nachgefasst"] == 0


# ---- Befunde der unabhängigen Prüfung ---------------------------------------------------------------------------------

def test_der_entwurf_geht_in_die_unterhaltung_des_letzten_schreibens(welt, uhr):
    """Hat der Betreiber zuletzt an B geschrieben, aber A schrieb später als alle anderen, bezieht sich der Entwurf auf B."""
    s, v, n = welt
    s.db.execute("INSERT INTO vorgang_belege VALUES (?, ?)", (v, n["antwort"]))      # eingehend von Svenja, Faden f3
    ich = _aus(s, n, faden="f1")                                                     # der Betreiber antwortet im Faden f1 (Anlage) …
    s.db.execute("INSERT INTO vorgang_belege VALUES (?, ?)", (v, ich))
    s.db.execute("UPDATE nachrichten SET zeit = '2027-01-11T08:00:00Z' WHERE id = ?", (n["antwort"],))   # … nachdem die Antwort in f3 kam
    s.db.execute("UPDATE nachrichten SET zeit = '2027-01-12T10:45:00Z' WHERE id = ?", (ich,))
    uhr["jetzt"] = "2027-01-19T12:00:00Z"
    assert [(o["vorgang"], o["nachricht"]) for o in _offen(s)] == [(v, n["angebot"])]


def test_ein_vorgang_den_claude_nicht_sehen_darf_bekommt_keinen_entwurf(welt, uhr):
    s, v, n = welt
    _andere(s, v, n)
    uhr["jetzt"] = "2027-01-19T12:00:00Z"
    assert len(_offen(s)) == 1
    s.db.execute("UPDATE konten SET nicht_fuer_claude = 1")
    assert _offen(s) == []


def test_ein_alter_entwurf_zaehlt_nicht_als_erfolg_des_neuen_laufs(welt, uhr):
    s, v, n = welt
    s.entwurf_anlegen(n["angebot"], "Alter Entwurf.", "claude", [], [n["angebot"]])
    assert s.entwurf_von_claude_da(n["angebot"]) is True
    assert s.entwurf_von_claude_da(n["angebot"], "2099-01-01T00:00:00Z") is False


def test_noch_warten_bei_zusage_gilt_den_spaeteren_tag(welt, uhr):
    s, v, n = welt
    _andere(s, v, n)
    s.vorgang_zustand_waehlen(v, "andere", "2027-01-15")
    uhr["jetzt"] = "2027-01-18T12:00:00Z"
    assert s.vorgang_warten(v)["nachfassen"]["ab"] == "2027-01-25"
