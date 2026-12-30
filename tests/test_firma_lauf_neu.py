"""„Was gerade läuft“ nach dem Zusammenlegen zweier Firmen (#741): Der Eingangslauf lässt Claude den Stand der bleibenden Firma neu
schreiben, höchstens eine je Durchgang und nur, wenn keine neue Post wartet. Alle Daten sind erfunden."""
import json
from datetime import timedelta

import pytest

from inbox import eingang, speicher as speicher_modul
from inbox.einstellungen import Einstellungen
from inbox.speicher import Speicher
from test_eingangslauf import JETZT, JETZT_S, Claude, bewerten, durchgang, zeit
from test_personen import mail, person_von

A, B = "nordwind.example", "nordwind-technik.example"


@pytest.fixture
def firmen(tmp_path):
    """Zwei Firmen mit je einem Ansprechpartner, nur die zweite hat einen Stand; alle Post ist bewertet."""
    pfad = str(tmp_path / "inbox.sqlite")
    s = Speicher(pfad)
    konto = s.konto_anlegen({"kanal": "mail", "kurzname": "mail", "bezeichnung": "mail"})["id"]
    nummern, belege = [], []
    for name, adresse in (("Tom Reuter", "tom@" + A), ("Kai Berg", "kai@" + B)):
        mail(s, konto, adresse, "Hallo zum Angebot", name=name)
        p = person_von(s, adresse)["id"]
        belege.append(s.unterhaltungen(anzahl=5, person=p, fuer_claude=True)["unterhaltungen"][0]["letzte"]["id"])
        nummern.append(s.firma_anlegen({"name": "Nordwind", "adressen": [adresse.split("@")[1]], "personen": [{"person": p}]})["firma"]["id"])
    s.db.execute("UPDATE nachrichten SET aufgenommen = ?", (zeit(10),))
    for (u,) in s.db.execute("SELECT id FROM unterhaltungen").fetchall():
        bewerten(s, u)
    s.firma_lauf_setzen(nummern[1], [{"text": "Angebot der Technik.", "belege": [belege[1]]}])
    yield s, pfad, *nummern, belege
    s.schliessen()


def lauf(s, pfad, verhalten):
    claude = Claude(pfad, verhalten, schluessel=s.zugang_anlegen("schluessel", "Eingangslauf")[0])
    durchgang(Einstellungen(daten=pfad, port=8747), s, claude)
    return [a for a in claude.aufrufe if '"firma_lauf"' in a["eingabe"]]


def dran(s, jetzt=JETZT_S):
    return [f["firma"] for f in s.firma_lauf_neu_offen(jetzt, 5)]


def test_der_lauf_schreibt_den_stand_fuer_beide_neu_und_nur_einmal(firmen):
    s, pfad, a, b, belege = firmen
    assert dran(s) == []
    s.firmen_zusammenlegen(a, b)

    def schreibt(claude, eingabe):
        assert not claude.werkzeug("firma_lesen", {"firma": eingabe["firma_lauf"]})[1]
        text, fehler = claude.werkzeug("firma_lauf_schreiben", {"firma": eingabe["firma_lauf"], "punkte": [{"text": "Für beide neu.", "belege": belege}]})
        assert not fehler, text
    (aufruf,) = lauf(s, pfad, schreibt)
    assert json.loads(aufruf["eingabe"]) == {"firma_lauf": a}
    argv = aufruf["argv"]
    assert argv[argv.index("--allowedTools") + 1].split(",") == ["mcp__inbox__" + w for w in eingang.WERKZEUGE_FIRMA_LAUF]
    assert argv[argv.index("--append-system-prompt") + 1] == eingang.ANWEISUNG_FIRMA_LAUF
    assert [p["text"] for p in s.firma_lauf(a)["punkte"]] == ["Für beide neu."]
    zeile = json.loads(eingang.verbrauchsdatei(Einstellungen(daten=pfad, port=8747)).read_text().splitlines()[-1])
    assert (zeile["art"], zeile["ok"]) == ("firma_lauf", True)
    assert dran(s) == [] and dran(s, "2099-01-01T00:00:00Z") == []


def test_ohne_frueheren_stand_schreibt_niemand(firmen):
    s, _, a, b, _ = firmen
    s.db.execute("UPDATE einordnungen SET stand = 'ersetzt' WHERE art = 'firma_lauf'")
    s.firmen_zusammenlegen(a, b)
    assert dran(s) == []


def test_rueckgaengig_erledigt_es_und_nach_dem_neuschreiben_kommt_der_alte_stand_zurueck(firmen):
    s, _, a, b, belege = firmen
    x = s.firmen_zusammenlegen(a, b)["aenderung"]
    assert dran(s) == [a]
    s.firma_zuruecknehmen(x)
    assert dran(s) == []
    x = s.firmen_zusammenlegen(a, b)["aenderung"]
    s.firma_lauf_setzen(a, [{"text": "Für beide neu.", "belege": belege}])
    s.firma_zuruecknehmen(x)
    assert dran(s) == [] and s.firma_lauf(a) is None and s.firma_lauf(b)["punkte"][0]["text"] == "Angebot der Technik."


def test_eine_kette_wird_einmal_an_der_bleibenden_geschrieben(firmen):
    s, _, a, b, _ = firmen
    c = s.firma_anlegen({"name": "Nordwind Gruppe"})["firma"]["id"]
    s.firmen_zusammenlegen(a, b)
    zweites = s.firmen_zusammenlegen(c, a)["aenderung"]
    assert dran(s) == [c]
    s.firma_zuruecknehmen(zweites)
    assert dran(s) == [a]  # das erste Zusammenlegen gilt noch


def test_hoechstens_drei_versuche_mit_abstand_und_der_alte_stand_bleibt(firmen):
    s, pfad, a, b, _ = firmen
    s.firmen_zusammenlegen(a, b)
    assert len(lauf(s, pfad, lambda claude, eingabe: None)) == 1
    assert dran(s) == [] and s.firma_lauf(a)["punkte"][0]["text"] == "Angebot der Technik."
    spaeter = (JETZT + timedelta(seconds=speicher_modul.BEURTEILEN_ABSTAND + 1)).strftime("%Y-%m-%dT%H:%M:%SZ")
    (f,) = s.firma_lauf_neu_offen(spaeter, 5)
    for _ in range(speicher_modul.BEURTEILEN_VERSUCHE - 1):
        s.firma_beurteilung_versuch(f["zusammenlegen"], JETZT_S, "firma_lauf_neu")
    assert dran(s, "2099-01-01T00:00:00Z") == []


def test_nicht_wenn_claude_niemanden_dort_sehen_darf(firmen):
    s, _, a, b, _ = firmen
    s.firmen_zusammenlegen(a, b)
    for p in s.firma(a)["personen"]:
        s.person_aendern(p["id"], {"nicht_fuer_claude": True})
    assert dran(s) == []


def test_neue_post_hat_vorrang(firmen):
    s, pfad, a, b, _ = firmen
    s.firmen_zusammenlegen(a, b)
    mail(s, s.db.execute("SELECT id FROM konten").fetchone()[0], "tom@" + A, "Noch eine Frage", name="Tom Reuter")
    s.db.execute("UPDATE nachrichten SET aufgenommen = ? WHERE id = (SELECT MAX(id) FROM nachrichten)", (zeit(10),))
    assert lauf(s, pfad, lambda claude, eingabe: None) == [] and dran(s) == [a]
