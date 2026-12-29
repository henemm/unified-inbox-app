"""„✦ Was gerade läuft“ auf der Seite einer Firma (#656, Teil 5 von #639): Claude schreibt Punkte, jeder mit der Nachricht, auf die
er sich stützt; ohne Beleg, mit einem Beleg, den Claude nicht sehen darf, oder einem, der nichts mit der Firma zu tun hat, lehnt der
Dienst ab. Nachrichten von Personen mit „Nicht für Claude“ fehlen, und die Seite sagt, wer das ist. Alle Daten erfunden."""
import pytest

from inbox.speicher import Fehler


@pytest.fixture
def welt(monat):
    """Firma „Lindenhof Bau“ mit Jonas Albrecht (für Claude sichtbar) und Dr. Helene Voss („Nicht für Claude“)."""
    speicher, nummern = monat
    p = nummern["personen"]
    jonas, ida, helene = p["Jonas Albrecht"], p["Ida Sommer"], p["Dr. Helene Voss"]
    erg = speicher.firma_anlegen({"name": "Lindenhof Bau", "bezug": "beteiligt", "adressen": ["lindenhof-bau.example"],
                                  "personen": [{"person": jonas, "rolle": "Bauleiter"}, {"person": helene, "rolle": "Steuerberaterin"}]})

    def letzte(person, wer_sieht=False):
        return [u["letzte"]["id"] for u in speicher.unterhaltungen(anzahl=50, person=person, fuer_claude=wer_sieht)["unterhaltungen"] if u["letzte"]]
    return {"s": speicher, "firma": erg["firma"]["id"], "aenderung": erg["aenderung"], "jonas": jonas, "ida": ida, "helene": helene,
            "von_jonas": letzte(jonas, True), "von_ida": letzte(ida, True), "von_helene": letzte(helene)}


def _punkte(*paare):
    return [{"text": text, "belege": belege} for text, belege in paare]


def _abgelehnt(w, punkte) -> str:
    with pytest.raises(Fehler) as f:
        w["s"].firma_lauf_setzen(w["firma"], punkte)
    assert w["s"].firma_lauf(w["firma"]) is None  # alles oder nichts
    return f.value.code


def test_jeder_punkt_braucht_einen_beleg(welt):
    w = welt
    gut = ("Dachstuhl: Angebot liegt vor, Antwort bis Mittwoch.", [w["von_jonas"][0]])
    assert _abgelehnt(w, _punkte(gut, ("Protokoll: Punkt 4 ist offen.", []))) == "beleg_fehlt"
    assert _abgelehnt(w, [{"text": "Ohne Belege"}]) == "beleg_fehlt"
    assert _abgelehnt(w, []) == "eingabe"


def test_beleg_von_person_mit_nicht_fuer_claude_wird_abgelehnt(welt):
    w = welt
    assert w["von_helene"]
    assert _abgelehnt(w, _punkte(("Steuer: Unterlagen fehlen.", [w["von_helene"][0]]))) == "beleg_unbekannt"


def test_beleg_ohne_bezug_zur_firma_wird_abgelehnt(welt):
    w = welt
    assert _abgelehnt(w, _punkte(("Familienfest am Sonntag.", [w["von_ida"][0]]))) == "beleg_firma"


def test_nur_claude_schreibt(welt):
    w = welt
    with pytest.raises(Fehler):
        w["s"].firma_lauf_setzen(w["firma"], _punkte(("Text", [w["von_jonas"][0]])), wer="ich")


def test_punkte_mit_belegen_gelten_und_ersetzen_den_frueheren_stand(welt):
    w = welt
    s, a, b = w["s"], w["von_jonas"][0], w["von_jonas"][1]
    s.firma_lauf_setzen(w["firma"], _punkte(("Alt", [a])))
    x = s.firma_lauf_setzen(w["firma"], _punkte(("Protokoll: Bescheid zu Punkt 4 bis Freitag.", [a]), ("Angebot Dachstuhl liegt vor.", [b, a])))
    assert [(p["text"], p["belege"]) for p in x["punkte"]] == [("Protokoll: Bescheid zu Punkt 4 bis Freitag.", [a]),
                                                               ("Angebot Dachstuhl liegt vor.", sorted([a, b]))]
    ausfuehrlich = s.firma_lauf(w["firma"], ausfuehrlich=True)
    beleg = ausfuehrlich["punkte"][0]["belege"][0]
    assert set(beleg) == {"id", "unterhaltung", "zeit", "kanal"} and beleg["id"] == a and beleg["kanal"] == "mail"
    assert ausfuehrlich["am"]


def test_seite_nennt_wer_nicht_fuer_claude_ist(welt):
    w = welt
    s = w["s"]
    s.firma_lauf_setzen(w["firma"], _punkte(("Protokoll offen.", [w["von_jonas"][0]])))
    ansicht = s.firma_ansicht(w["firma"])
    assert ansicht["nicht_fuer_claude"] == ["Dr. Helene Voss"]
    assert [p["text"] for p in ansicht["lauf"]["punkte"]] == ["Protokoll offen."]
    fuer_claude = s.firma_ansicht(w["firma"], fuer_claude=True)
    assert fuer_claude["nicht_fuer_claude"] == [] and "Helene" not in str(fuer_claude)


def test_spaeter_ausgenommene_belege_lassen_den_punkt_fehlen(welt):
    w = welt
    s = w["s"]
    s.firma_lauf_setzen(w["firma"], _punkte(("Protokoll offen.", [w["von_jonas"][0]])))
    s.person_aendern(w["jonas"], {"nicht_fuer_claude": True})
    lauf = s.firma_lauf(w["firma"])
    assert lauf["punkte"] == [] and lauf["fehlen"] == 1
    assert s.firma_ansicht(w["firma"])["nicht_fuer_claude"] == ["Dr. Helene Voss", "Jonas Albrecht"]


def test_anlegen_zuruecknehmen_nimmt_den_stand_mit(welt):
    w = welt
    s = w["s"]
    s.firma_lauf_setzen(w["firma"], _punkte(("Protokoll offen.", [w["von_jonas"][0]])))
    s.firma_zuruecknehmen(w["aenderung"])
    assert s.db.execute("SELECT COUNT(*) FROM einordnungen WHERE art = 'firma_lauf'").fetchone()[0] == 0
    with pytest.raises(Fehler):
        s.firma_lauf_setzen(w["firma"], _punkte(("Protokoll offen.", [w["von_jonas"][0]])))


def test_offene_frage_mit_verborgener_person_nennt_auch_diese(welt):
    """Wer wegen einer offenen Frage „Dieselbe Person?“ mit Helene für Claude verborgen ist, fehlt für Claude und steht darum im Satz."""
    w = welt
    s = w["s"]
    s.db.execute("INSERT INTO vorschlaege (person_a, person_b, grund, stand, wer, am) VALUES (?, ?, 'name', 'offen', 'regel', '2026-12-01T00:00:00Z')",
                 tuple(sorted((w["jonas"], w["helene"]))))
    assert s.firma_ansicht(w["firma"])["nicht_fuer_claude"] == ["Dr. Helene Voss", "Jonas Albrecht"]
