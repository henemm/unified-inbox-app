"""Vorgänge 3 (#419, Teil von Epic #426): Zustand je Vorgang (du bist dran, andere sind dran, ruht, erledigt). Die feste Regel (letzte
zählende Nachricht vom Betreiber → andere sind dran) ist Absicherung und Nulllinie; Claude setzt den Zustand mit Beleg; die Wahl des
Betreibers gilt und Claude überschreibt sie nicht; Claude setzt nie selbst „erledigt“, er legt nur die Frage „Erledigt?“ ab. Alle Daten
sind erfunden."""
import pytest

from inbox import konnektor
from inbox import speicher as speicher_modul
from inbox.regeln import Fehler
from test_dienst import MIT
from test_vorgang_zuordnung import ICH, _aufnehmen, welt  # noqa: F401 – welt ist eine Fixture
from test_vorgaenge_web import dienst  # noqa: F401 – dienst ist eine Fixture

TAG = "2027-01-12"


@pytest.fixture
def uhr(monkeypatch):
    """Eine Uhr, die der Test stellt (die Nachrichten der Welt stammen vom 11. und 12. Januar 2027)."""
    stand = {"jetzt": "2027-01-12T12:00:00Z"}
    monkeypatch.setattr(speicher_modul, "_jetzt", lambda: stand["jetzt"])
    return stand


def _aus(s, n, text="Ich schicke es Ihnen.", zeit="2027-01-12T11:45:00+01:00", faden="f9"):
    """Der Betreiber antwortet (Mail, ausgehend)."""
    return _aufnehmen(s, s.konten()[0]["id"], "svenja@nordlicht.example", "Svenja Hartmann", "AW: Angebot Nordlicht 2027-014", text, faden=faden, zeit=zeit, ausgehend=True)


def _fehler(code, aufruf, *args, **angaben):
    with pytest.raises(Fehler) as f:
        aufruf(*args, **angaben)
    assert f.value.code == code


# ---- Die feste Regel ------------------------------------------------------------------------------------------------------

def test_regel_letzte_eingehende_nachricht_heisst_du_bist_dran(welt, uhr):
    s, v, n = welt
    z = s.vorgang_zustand(v)
    assert (z["zustand"], z["wer"], z["regel"], z["seit"]) == ("du", "regel", "du", "2027-01-11T09:00:00Z")


def test_regel_letzte_nachricht_vom_betreiber_heisst_andere_sind_dran(welt, uhr):
    s, v, n = welt
    ich = _aus(s, n)
    s.vorgang_zuordnen(v, ich, [n["angebot"]], "Meine Antwort auf das Angebot.") if False else s.db.execute("INSERT INTO vorgang_belege VALUES (?, ?)", (v, ich))
    z = s.vorgang_zustand(v)
    assert (z["zustand"], z["wer"], z["seit"]) == ("andere", "regel", "2027-01-12T10:45:00Z")
    # eine neue Nachricht von ihr dreht es wieder: du bist dran
    s.db.execute("INSERT INTO vorgang_belege VALUES (?, ?)", (v, n["antwort"]))
    s.db.execute("UPDATE nachrichten SET zeit = '2027-01-12T11:00:00Z' WHERE id = ?", (n["antwort"],))
    assert s.vorgang_zustand(v)["zustand"] == "du"


def test_eine_antwort_im_selben_mail_faden_zaehlt_sofort_ein_chat_nicht(welt, uhr):
    s, v, n = welt
    ich = _aus(s, n, faden="f1")                                  # im Faden der Anlage, aber noch nicht im Vorgang
    assert ich not in s.vorgang(v)["belege"] and s.vorgang_zustand(v)["zustand"] == "andere"
    s.db.execute("UPDATE nachrichten SET zeit = '2027-01-12T11:00:00Z' WHERE id = ?", (n["chat"],))
    s.vorgang_zuordnen(v, n["chat"], [n["angebot"]], "Nennt das Angebot.")
    assert s.vorgang_zustand(v)["zustand"] == "du"                # ihre spätere Chat-Nachricht ist im Vorgang und jünger
    s.vorgang_zuordnung_zurueck(v, n["chat"])
    assert s.vorgang_zustand(v)["zustand"] == "andere"            # zurückgenommen zählt sie nicht mehr


def test_claude_erfaehrt_nichts_aus_nachrichten_die_er_nicht_sehen_darf(welt, uhr):
    s, v, n = welt
    ich = _aufnehmen(s, s.konten()[1]["id"], "+4917600000999", "Fremd", "", "Ich rufe zurück.", faden="c9", zeit="2027-01-12T11:00:00+01:00", kanal="whatsapp", ausgehend=True)
    s.extrakt_setzen(ich, "Rückruf zugesagt.", vorgang=v)
    assert s.vorgang_zustand(v)["zustand"] == "andere"
    s.db.execute("UPDATE konten SET nicht_fuer_claude = 1 WHERE id = ?", (s.konten()[1]["id"],))
    assert s.vorgang_zustand(v)["zustand"] == "andere"                                # der Betreiber sieht alles
    assert s.vorgang_zustand(v, fuer_claude=True)["zustand"] == "du"                  # Claude rechnet ohne die verborgene Nachricht


def test_ruht_zaehlt_nach_dem_tag_der_instanz_nicht_nach_utc(welt, uhr):
    s, v, n = welt
    uhr["jetzt"] = "2027-01-14T23:30:00Z"                                              # in Berlin schon der 15.
    _fehler("eingabe", s.vorgang_zustand_waehlen, v, "ruht", bis="2027-01-14")
    s.vorgang_zustand_waehlen(v, "ruht", bis="2027-01-15")
    assert s.vorgang_zustand(v)["zustand"] == "ruht"
    uhr["jetzt"] = "2027-01-15T23:30:00Z"                                              # in Berlin der 16.
    assert s.vorgang_zustand(v)["zustand"] == "du"


def test_zusammenlegen_nimmt_wahl_und_frage_der_quelle_mit(welt, uhr):
    s, v, n = welt
    q = s.vorgang_anlegen("Nordlicht Zeitplan", [n["zweite"]], anlass="Zeitplan")["id"]
    s.vorgang_zustand_waehlen(q, "ruht", bis="2027-02-01")
    s.vorgang_erledigt_fragen(q, [n["zweite"]], "Fertig?")
    s.vorgaenge_zusammenlegen(v, q)
    assert (s.vorgang_zustand(v)["zustand"], s.vorgang_zustand(v)["wer"]) == ("ruht", "ich")
    assert s.vorgang_erledigt_frage(v)["grund"] == "Fertig?"


def test_automatische_nachrichten_zaehlen_nicht(welt, uhr):
    s, v, n = welt
    ich = _aus(s, n)
    s.db.execute("INSERT INTO vorgang_belege VALUES (?, ?)", (v, ich))
    s.db.execute("UPDATE nachrichten SET automatisch = 1 WHERE id = ?", (ich,))  # etwa eine Abwesenheitsnotiz
    assert s.vorgang_zustand(v)["zustand"] == "du"


# ---- Claude setzt den Zustand mit Beleg -----------------------------------------------------------------------------------

def test_claude_setzt_andere_mit_zusage_und_beleg(welt, uhr):
    s, v, n = welt
    z = s.vorgang_zustand_setzen(v, "andere", [n["angebot"]], "Svenja hat zugesagt, sich zu melden.", bis="2027-01-15")
    assert (z["zustand"], z["wer"], z["bis"], z["belege"], z["regel"]) == ("andere", "claude", "2027-01-15", [n["angebot"]], "du")
    assert s.vorgang_zustand(v)["grund"] == "Svenja hat zugesagt, sich zu melden."
    # die Liste und die Seite tragen ihn
    assert next(x for x in s.vorgaenge_seite(jetzt=uhr["jetzt"]) if x["id"] == v)["zustand"]["zustand"] == "andere"
    assert s.vorgang_seite(v, uhr["jetzt"])["zustand"]["bis"] == "2027-01-15"


def test_claude_braucht_beleg_aus_dem_vorgang_und_darf_nicht_erledigt_setzen(welt, uhr):
    s, v, n = welt
    for belege, code in (([], "beleg_fehlt"), ([n["zweite"]], "zuordnung_beleg"), ([999999], "beleg_unbekannt")):
        _fehler(code, s.vorgang_zustand_setzen, v, "andere", belege, "Grund")
    for zustand in ("erledigt", "regel", "", None):
        _fehler("eingabe", s.vorgang_zustand_setzen, v, zustand, [n["angebot"]], "Grund")
    _fehler("eingabe", s.vorgang_zustand_setzen, v, "andere", [n["angebot"]], "")
    _fehler("eingabe", s.vorgang_zustand_setzen, v, "ruht", [n["angebot"]], "Grund")                       # ruht braucht ein Datum
    _fehler("eingabe", s.vorgang_zustand_setzen, v, "ruht", [n["angebot"]], "Grund", bis="2027-01-11")     # nicht in der Vergangenheit
    _fehler("eingabe", s.vorgang_zustand_setzen, v, "du", [n["angebot"]], "Grund", bis="2027-01-15")
    _fehler("eingabe", s.vorgang_zustand_setzen, v, "andere", [n["angebot"]], "Grund", bis="morgen")
    _fehler("unbekannt", s.vorgang_zustand_setzen, 999, "andere", [n["angebot"]], "Grund")
    assert s.vorgang_zustand(v)["wer"] == "regel"
    assert s.vorgang(v)["stand"] == "offen"


def test_zustand_von_claude_gilt_bis_eine_neue_nachricht_kommt_dann_die_regel(welt, uhr):
    s, v, n = welt
    s.vorgang_zustand_setzen(v, "andere", [n["angebot"]], "Wartet auf Svenja.")
    assert s.vorgang_zustand(v)["zustand"] == "andere"
    uhr["jetzt"] = "2027-01-13T09:00:00Z"
    assert s.vorgang_zustand(v)["zustand"] == "andere"                    # ohne neue Nachricht bleibt er
    s.db.execute("INSERT INTO vorgang_belege VALUES (?, ?)", (v, n["antwort"]))
    s.db.execute("UPDATE nachrichten SET zeit = '2027-01-13T08:00:00Z' WHERE id = ?", (n["antwort"],))
    z = s.vorgang_zustand(v)
    assert (z["zustand"], z["wer"]) == ("du", "regel")                    # sie hat geantwortet: die Regel gilt wieder


def test_ruht_gilt_bis_zum_tag_danach_gilt_die_regel(welt, uhr):
    s, v, n = welt
    s.vorgang_zustand_setzen(v, "ruht", [n["angebot"]], "Svenja ist bis Mittwoch im Urlaub.", bis="2027-01-14")
    assert s.vorgang_zustand(v)["zustand"] == "ruht"
    uhr["jetzt"] = "2027-01-14T22:00:00Z"
    assert s.vorgang_zustand(v)["zustand"] == "ruht"                       # der Tag selbst zählt noch (Berlin: 14., 23 Uhr)
    uhr["jetzt"] = "2027-01-15T07:00:00Z"
    assert (s.vorgang_zustand(v)["zustand"], s.vorgang_zustand(v)["wer"]) == ("du", "regel")


# ---- Der Betreiber wählt, Claude überschreibt nicht -----------------------------------------------------------------------

def test_wahl_des_betreibers_gilt_und_claude_ueberschreibt_sie_nicht(welt, uhr):
    s, v, n = welt
    s.vorgang_zustand_setzen(v, "andere", [n["angebot"]], "Claudes Sicht.")
    seite = s.vorgang_zustand_waehlen(v, "du")
    assert (seite["zustand"]["zustand"], seite["zustand"]["wer"]) == ("du", "ich")
    _fehler("zustand_gewaehlt", s.vorgang_zustand_setzen, v, "andere", [n["angebot"]], "Doch andere.")
    assert s.vorgang_zustand(v)["wer"] == "ich"
    # der Betreiber ändert wieder, auch auf andere mit Zusage
    assert s.vorgang_zustand_waehlen(v, "andere", bis="2027-01-20")["zustand"]["bis"] == "2027-01-20"
    # die Wahl zurücknehmen: die feste Regel gilt, Claude darf wieder
    assert s.vorgang_zustand_waehlen(v, "regel")["zustand"]["wer"] == "regel"
    assert s.vorgang_zustand_setzen(v, "andere", [n["angebot"]], "Jetzt wieder meine Sicht.")["wer"] == "claude"


def test_wahl_des_betreibers_ist_nach_einer_neuen_nachricht_ueberholt(welt, uhr):
    s, v, n = welt
    s.vorgang_zustand_waehlen(v, "andere")
    uhr["jetzt"] = "2027-01-13T09:00:00Z"
    assert s.vorgang_zustand(v)["wer"] == "ich"
    s.db.execute("INSERT INTO vorgang_belege VALUES (?, ?)", (v, n["antwort"]))
    s.db.execute("UPDATE nachrichten SET zeit = '2027-01-13T08:00:00Z' WHERE id = ?", (n["antwort"],))
    z = s.vorgang_zustand(v)
    assert (z["zustand"], z["wer"]) == ("du", "regel")                     # ihre Antwort kann nicht hinter einer alten Wahl verschwinden
    assert s.vorgang_zustand_setzen(v, "du", [n["angebot"]], "Svenja hat geantwortet.")["wer"] == "claude"


def test_betreiber_ruht_bis_datum_und_ungueltige_eingaben(welt, uhr):
    s, v, n = welt
    assert s.vorgang_zustand_waehlen(v, "ruht", bis="2027-02-01")["zustand"]["zustand"] == "ruht"
    for args in (("ruht", None), ("ruht", "2027-01-01"), ("du", "2027-02-01"), ("erledigt", "2027-02-01"), ("morgen", None), (None, None), ("andere", "x")):
        _fehler("eingabe", s.vorgang_zustand_waehlen, v, *args)
    _fehler("unbekannt", s.vorgang_zustand_waehlen, 999, "du")


def test_erledigt_nur_durch_den_betreiber_und_er_kann_wieder_oeffnen(welt, uhr):
    s, v, n = welt
    seite = s.vorgang_zustand_waehlen(v, "erledigt")
    assert (seite["stand"], seite["zustand"]["zustand"], seite["zustand"]["wer"]) == ("erledigt", "erledigt", "ich")
    _fehler("erledigt_schon", s.vorgang_zustand_setzen, v, "andere", [n["angebot"]], "Grund")
    _fehler("erledigt_schon", s.vorgang_erledigt_fragen, v, [n["angebot"]], "Grund")
    seite = s.vorgang_zustand_waehlen(v, "du")
    assert (seite["stand"], seite["zustand"]["zustand"]) == ("offen", "du")


# ---- „Erledigt?“ ------------------------------------------------------------------------------------------------------------

def test_claude_fragt_erledigt_und_der_betreiber_antwortet_ja(welt, uhr):
    s, v, n = welt
    f = s.vorgang_erledigt_fragen(v, [n["angebot"]], "Das Angebot ist angenommen, nichts mehr offen.")
    assert (f["vorgang"], f["belege"]) == (v, [n["angebot"]])
    zeile = next(x for x in s.vorgaenge_seite(jetzt=uhr["jetzt"]) if x["id"] == v)
    assert zeile["erledigt_frage"]["grund"] == "Das Angebot ist angenommen, nichts mehr offen." and zeile["stand"] == "offen"
    assert zeile["zustand"]["zustand"] == "du"                              # gefragt ist nicht erledigt
    seite = s.vorgang_erledigt_antwort(v, "ja")
    assert (seite["stand"], seite["zustand"]["zustand"], seite["erledigt_frage"]) == ("erledigt", "erledigt", None)


def test_noch_offen_haelt_claude_bis_zu_einer_neuen_nachricht_vom_fragen_ab(welt, uhr):
    s, v, n = welt
    s.vorgang_erledigt_fragen(v, [n["angebot"]], "Erste Frage.")
    s.vorgang_erledigt_fragen(v, [n["angebot"]], "Zweite Fassung ersetzt die erste.")
    assert s.vorgang_erledigt_frage(v)["grund"] == "Zweite Fassung ersetzt die erste."
    seite = s.vorgang_erledigt_antwort(v, "offen")
    assert (seite["stand"], seite["erledigt_frage"]) == ("offen", None)
    uhr["jetzt"] = "2027-01-13T09:00:00Z"
    _fehler("erledigt_frage_beantwortet", s.vorgang_erledigt_fragen, v, [n["angebot"]], "Nochmal?")
    s.db.execute("INSERT INTO vorgang_belege VALUES (?, ?)", (v, n["antwort"]))
    s.db.execute("UPDATE nachrichten SET zeit = '2027-01-13T08:30:00Z' WHERE id = ?", (n["antwort"],))
    assert s.vorgang_erledigt_fragen(v, [n["antwort"]], "Jetzt wirklich?")["vorgang"] == v


def test_erledigt_frage_braucht_beleg_und_eine_offene_frage_zum_antworten(welt, uhr):
    s, v, n = welt
    for belege, code in (([], "beleg_fehlt"), ([n["zweite"]], "zuordnung_beleg"), ([999999], "beleg_unbekannt")):
        _fehler(code, s.vorgang_erledigt_fragen, v, belege, "Grund")
    _fehler("eingabe", s.vorgang_erledigt_fragen, v, [n["angebot"]], "")
    _fehler("unbekannt", s.vorgang_erledigt_fragen, 999, [n["angebot"]], "Grund")
    _fehler("unbekannt", s.vorgang_erledigt_antwort, v, "ja")             # keine offene Frage
    s.vorgang_erledigt_fragen(v, [n["angebot"]], "Grund")
    _fehler("eingabe", s.vorgang_erledigt_antwort, v, "vielleicht")
    # die Wahl „Erledigt“ des Betreibers beantwortet die offene Frage
    s.vorgang_zustand_waehlen(v, "erledigt")
    assert s.vorgang_erledigt_frage(v) is None


def test_was_claude_nicht_sehen_darf_bleibt_ihm_verborgen(welt, uhr):
    s, v, n = welt
    s.db.execute("UPDATE konten SET nicht_fuer_claude = 1")  # alle Konten sind für Claude ausgenommen
    _fehler("unbekannt", s.vorgang_zustand_setzen, v, "andere", [n["angebot"]], "Grund")
    _fehler("unbekannt", s.vorgang_erledigt_fragen, v, [n["angebot"]], "Grund")
    assert s.vorgang_zustand(v)["zustand"] == "du"                          # der Betreiber sieht ihn weiter


# ---- Web und Konnektor: dieselben Methoden ---------------------------------------------------------------------------------

def test_konnektor_setzt_zustand_fragt_erledigt_und_zeigt_beides_beim_bewerten(welt, uhr):
    s, v, n = welt
    text, geliefert = konnektor.vorgang_zustand_setzen(s, {"vorgang": v, "zustand": "andere", "grund": "Wartet auf Svenja.", "belege": [n["angebot"]], "bis": "2027-01-15"}, "de")
    assert "andere sind dran" in text and geliefert == {"nachrichten": [n["angebot"]]}
    text, _ = konnektor.vorgang_erledigt_fragen(s, {"vorgang": v, "grund": "Fertig?", "belege": [n["angebot"]]}, "de")
    assert "liegt beim Betreiber" in text
    s.vorgang_zuordnen(v, n["chat"], [n["angebot"]], "Nennt das Angebot.")
    u2 = s.nachricht(n["chat"], fuer_claude=True)["unterhaltung"]
    antwort, _ = konnektor.bewertung_lesen(s, {"unterhaltung": u2}, "de")
    assert f"Vorgang {v} „Nordlicht Umbau“, Zustand: andere sind dran" in antwort and "von Claude gesetzt" in antwort and "die feste Regel sagt: du bist dran" in antwort
    assert "Die Frage „Erledigt?“ ist offen." in antwort
    for e, code in (({"vorgang": v, "zustand": "erledigt", "grund": "x", "belege": [n["angebot"]]}, "eingabe"),):
        with pytest.raises(Fehler) as f:
            konnektor.vorgang_zustand_setzen(s, e, "de")
        assert f.value.code == code
    assert "vorgang_zustand_setzen" in konnektor.WERKZEUGE and "vorgang_erledigt_fragen" in konnektor.WERKZEUGE
    schema = konnektor.WERKZEUGE["vorgang_zustand_setzen"].schema
    assert schema["properties"]["zustand"]["enum"] == ["du", "andere", "ruht"]


async def test_web_zustand_waehlen_und_erledigt_antworten(dienst):
    client, s = dienst
    from test_wissen_extrakte import _sichtbar
    n = _sichtbar(s, 4)
    v = s.vorgang_anlegen("Omas 70.", n[:2])["id"]

    async def senden(pfad, daten, status=200):
        antwort = await client.post(pfad, json=daten, headers=MIT)
        assert antwort.status == status, await antwort.text()
        return await antwort.json()

    liste = await (await client.get("/api/vorgaenge", headers=MIT)).json()
    assert liste["vorgaenge"][0]["zustand"]["wer"] == "regel" and liste["vorgaenge"][0]["erledigt_frage"] is None
    z = (await senden(f"/api/vorgaenge/{v}/zustand", {"zustand": "ruht", "bis": "2999-01-01"}))["vorgang"]["zustand"]
    assert (z["zustand"], z["wer"], z["bis"]) == ("ruht", "ich", "2999-01-01")
    await senden(f"/api/vorgaenge/{v}/zustand", {"zustand": "ruht"}, 400)
    await senden(f"/api/vorgaenge/{v}/zustand", {"zustand": "du", "extra": 1}, 400)
    await senden(f"/api/vorgaenge/999/zustand", {"zustand": "du"}, 404)
    await senden(f"/api/vorgaenge/{v}/erledigt", {"antwort": "ja"}, 404)           # keine Frage
    s.vorgang_erledigt_fragen(v, [n[0]], "Alles geklärt?")
    seite = (await (await client.get(f"/api/vorgaenge/{v}", headers=MIT)).json())["vorgang"]
    assert seite["erledigt_frage"]["grund"] == "Alles geklärt?"
    seite = (await senden(f"/api/vorgaenge/{v}/erledigt", {"antwort": "offen"}))["vorgang"]
    assert (seite["stand"], seite["erledigt_frage"]) == ("offen", None)
    with pytest.raises(Fehler) as f:
        s.vorgang_erledigt_fragen(v, [n[0]], "Nochmal?")
    assert f.value.code == "erledigt_frage_beantwortet"
    seite = (await senden(f"/api/vorgaenge/{v}/zustand", {"zustand": "erledigt"}))["vorgang"]
    assert (seite["stand"], seite["zustand"]["zustand"]) == ("erledigt", "erledigt")


def test_neue_nachricht_holt_einen_erledigten_vorgang_zurueck(welt, uhr):
    """#456 in #420: Erledigt unten in der Liste, eine neue Nachricht holt den Vorgang zurück (Zustand wieder nach der Regel)."""
    s, v, n = welt
    s.vorgang_zustand_waehlen(v, "erledigt")
    uhr["jetzt"] = "2027-01-12T13:00:00Z"
    assert s.vorgang_seite(v, uhr["jetzt"])["stand"] == "erledigt"          # ohne neue Nachricht bleibt er erledigt
    _aufnehmen(s, s.konten()[0]["id"], "svenja@nordlicht.example", "Svenja Hartmann", "Angebot Nordlicht 2027-014", "Noch eine Frage.", faden="f1",
               zeit="2027-01-12T13:30:00+01:00")
    uhr["jetzt"] = "2027-01-12T14:00:00Z"
    seite = s.vorgang_seite(v, uhr["jetzt"])
    assert (seite["stand"], seite["zustand"]["zustand"], seite["zustand"]["wer"]) == ("offen", "du", "regel")
    assert next(x for x in s.vorgaenge_seite(jetzt=uhr["jetzt"]) if x["id"] == v)["stand"] == "offen"


# ---- Die Tagesgrenze (#497): „seit n Tagen“ zählt Kalendertage der Instanz (Berlin), nicht UTC ----------------------------------

def test_seit_tage_zaehlt_ortstage_nach_mitternacht(welt, uhr):
    s, v, n = welt  # seit 2027-01-11T09:00Z = 10:00 Uhr Ortszeit am 11.
    uhr["jetzt"] = "2027-01-11T22:30:00Z"  # 23:30 Uhr am 11. Ortszeit
    assert s.vorgang_zustand(v)["seit_tage"] == 0
    uhr["jetzt"] = "2027-01-11T23:30:00Z"  # 00:30 Uhr am 12. Ortszeit: in UTC noch derselbe Tag, in Berlin schon der nächste
    assert s.vorgang_zustand(v)["seit_tage"] == 1


def test_seit_tage_nachricht_kurz_nach_mitternacht_ist_heute(welt, uhr):
    s, v, n = welt
    ich = _aus(s, n, zeit="2027-01-12T00:30:00+01:00")  # 23:30 Uhr UTC am 11.
    s.db.execute("INSERT INTO vorgang_belege VALUES (?, ?)", (v, ich))
    uhr["jetzt"] = "2027-01-12T00:10:00Z"  # 01:10 Uhr am 12. Ortszeit; in UTC wäre die Nachricht „von gestern“
    z = s.vorgang_zustand(v)
    assert (z["zustand"], z["seit"], z["seit_tage"]) == ("andere", "2027-01-11T23:30:00Z", 0)
