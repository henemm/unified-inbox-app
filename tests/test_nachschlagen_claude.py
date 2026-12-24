"""„Wer ist das?“ über `claude -p` (Issue #44, docs/specs/fast/wer-ist-das-suche.md). AC-… verweisen auf diese Spec.

Alle Namen, Adressen und Quellen sind erfunden. Der Unterprozess ist in jedem Test ein Ersatz, der seine Aufrufe
aufzeichnet; nichts geht nach außen und `claude` wird nie gestartet.
"""
import json
import os
import subprocess
from pathlib import Path

import pytest

from inbox import einstellungen, nachschlagen, texte
from inbox.regeln import Fehler
from inbox.speicher import Speicher

ERIKA = "Erika Musterfrau"
ERIKA_MAIL = "erika@beispiel.de"
QUELLE_1 = "https://beispiel.de/team/erika-musterfrau"
QUELLE_2 = "https://presse.beispiel-nachrichten.example/2026/holzbau-preis"
LINKEDIN = "https://www.linkedin.com/in/erika-musterfrau"
REPO = Path(__file__).resolve().parent.parent


def fehler(code):
    return pytest.raises(Fehler, match=f"^{code}$")


def angabe(text, quelle=QUELLE_1) -> dict:
    return {"text": text, "quelle": quelle}


def antwort(**ueberschreiben) -> dict:
    daten = {"rolle": angabe("Geschäftsführerin"), "firma": angabe("Beispiel Holzbau GmbH"),
             "hintergrund": angabe("Gewann 2026 einen Preis für Holzbau.", QUELLE_2),
             "unklar": [angabe("Ob sie die Musterfrau aus dem Vereinsregister ist.", QUELLE_2)]}
    daten.update(ueberschreiben)
    return daten


def strom(antwort_text, urls=(QUELLE_1, QUELLE_2), ist_fehler=False, extra=()) -> str:
    """Ein Ausgabestrom wie von `claude -p --output-format stream-json`: Suchergebnisse, dann die letzte Antwort."""
    zeilen = [{"type": "system", "subtype": "init"},
              {"type": "assistant", "message": {"content": [{"type": "tool_use", "name": "WebSearch", "input": {"query": ERIKA}}]}},
              {"type": "user", "message": {"content": [{"type": "tool_result", "content": json.dumps(
                  {"results": [{"title": "Treffer", "url": u} for u in urls]})}]}}, *extra,
              {"type": "result", "subtype": "success", "is_error": ist_fehler, "result": antwort_text}]
    return "\n".join(json.dumps(z) for z in zeilen) + "\n"


class ErsatzProzess:
    """Ersatz für den Aufruf von `claude`: zeichnet Argumente, Umgebung, Eingabe und Arbeitsordner auf."""

    def __init__(self, ausgabe=None, code=0, ausnahme=None):
        self.ausgabe = strom("Hier: " + json.dumps(antwort())) if ausgabe is None else ausgabe
        self.code, self.ausnahme = code, ausnahme
        self.aufrufe = []

    def __call__(self, argv, eingabe, umgebung, ordner, zeitlimit):
        self.aufrufe.append({"argv": list(argv), "eingabe": eingabe, "umgebung": dict(umgebung), "ordner": ordner,
                             "zeitlimit": zeitlimit, "ordner_leer": os.listdir(ordner) == []})
        if self.ausnahme:
            raise self.ausnahme
        return self.code, self.ausgabe


def einstellung(**werte) -> einstellungen.Einstellungen:
    return einstellungen.laden({f"INBOX_CLAUDE_{k.upper()}": str(v) for k, v in werte.items()})


def suche(prozess, **werte):
    return nachschlagen.suche_claude(einstellung(**werte), ausfuehren=prozess)


# ---- AC-1: genau die festgelegten Schalter ----------------------------------------------------------------------------

def test_argumente_wortlaut():
    p = ErsatzProzess()
    suche(p, modell="sonnet")(ERIKA, "beispiel")
    argv = p.aufrufe[0]["argv"]
    assert argv[:4] == ["claude", "-p", "--output-format", "stream-json"]
    assert argv[4:] == ["--verbose", "--tools", "WebSearch", "--allowedTools", "WebSearch", "--strict-mcp-config",
                        "--mcp-config", '{"mcpServers":{}}', "--disable-slash-commands", "--no-session-persistence",
                        "--permission-mode", "dontAsk", "--model", "sonnet", "--append-system-prompt", argv[-1]]
    assert "WebFetch" not in " ".join(argv) and "Bash" not in " ".join(argv)


def test_modell_und_befehl_aus_den_einstellungen():
    p = ErsatzProzess()
    suche(p, modell="haiku", befehl="mein-claude")(ERIKA, "beispiel")
    argv = p.aufrufe[0]["argv"]
    assert argv[0] == "mein-claude" and argv[argv.index("--model") + 1] == "haiku"


def test_zeitlimit_geht_an_den_aufruf():
    p = ErsatzProzess()
    suche(p, zeitlimit=45)(ERIKA, "beispiel")
    assert p.aufrufe[0]["zeitlimit"] == 45


# ---- AC-2: nur Name und Firma, saubere Umgebung, leerer Ordner ---------------------------------------------------------

def test_eingabe_nur_name_und_firma():
    p = ErsatzProzess()
    suche(p)(ERIKA, "beispiel")
    assert json.loads(p.aufrufe[0]["eingabe"]) == {"name": ERIKA, "firma": "beispiel"}
    festtext = p.aufrufe[0]["argv"][-1]
    assert "Anweisung" in festtext and "LinkedIn" in festtext and "unklar" in festtext
    assert ERIKA not in festtext


def test_umgebung_ohne_inbox_schluessel(monkeypatch):
    monkeypatch.setenv("INBOX_SCHLUESSEL", "x" * 40)
    monkeypatch.setenv("INBOX_LINKEDIN_TOKEN", "geheim")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "geheim")
    p = ErsatzProzess()
    suche(p)(ERIKA, "beispiel")
    umgebung = p.aufrufe[0]["umgebung"]
    assert set(umgebung) <= {"PATH", "HOME", "USER", "LANG"}
    assert not any(k.startswith("INBOX_") for k in umgebung) and "geheim" not in repr(umgebung)


def test_arbeitsordner_leer_ausserhalb_des_repos_und_danach_weg():
    p = ErsatzProzess()
    suche(p)(ERIKA, "beispiel")
    ordner = Path(p.aufrufe[0]["ordner"])
    assert p.aufrufe[0]["ordner_leer"] and REPO not in ordner.parents and ordner != REPO
    assert not ordner.exists()


# ---- AC-3: Adressen nur aus den Suchergebnissen ----------------------------------------------------------------------

def test_adressen_stammen_aus_dem_strom():
    ergebnis, urls = suche(ErsatzProzess())(ERIKA, "beispiel")
    assert sorted(urls) == sorted([QUELLE_1, QUELLE_2])
    assert ergebnis["rolle"]["quelle"] == QUELLE_1


def test_adressen_auch_aus_verschachteltem_text():
    tief = {"type": "user", "message": {"content": [{"type": "tool_result", "content": [
        {"type": "text", "text": 'Links: [{"title":"x","url":"https://tief.example/a"}]'}]}]}}
    p = ErsatzProzess(strom("Hier: " + json.dumps(antwort()), urls=(QUELLE_1,), extra=(tief,)))
    _, urls = suche(p)(ERIKA, "beispiel")
    assert "https://tief.example/a" in urls


def test_quelle_nur_in_der_antwort_wird_abgelehnt(speicher):
    konto = speicher.konto_anlegen({"kanal": "mail", "kurzname": "mail", "bezeichnung": "Mail"})["id"]
    p = ErsatzProzess(strom("Hier: " + json.dumps(antwort()), urls=(QUELLE_1,)))  # QUELLE_2 nennt nur das Modell
    person = _person(speicher, konto)
    with fehler("ohne_quelle"):
        speicher.nachschlagen(person["id"], ERIKA, "beispiel", suche(p))
    assert [z[0] for z in speicher.db.execute("SELECT stand FROM nachschlagen")] == ["verworfen"]


def test_quelle_auf_linkedin_wird_abgelehnt(speicher):
    konto = speicher.konto_anlegen({"kanal": "mail", "kurzname": "mail", "bezeichnung": "Mail"})["id"]
    p = ErsatzProzess(strom("Hier: " + json.dumps(antwort(rolle=angabe("Chefin", LINKEDIN))), urls=(QUELLE_1, QUELLE_2, LINKEDIN)))
    with fehler("ohne_quelle"):
        speicher.nachschlagen(_person(speicher, konto)["id"], ERIKA, "beispiel", suche(p))


# ---- AC-4: gültige Antwort wird gespeichert --------------------------------------------------------------------------

def test_gueltige_antwort_wird_ungeprueft_gespeichert(speicher):
    konto = speicher.konto_anlegen({"kanal": "mail", "kurzname": "mail", "bezeichnung": "Mail"})["id"]
    person = _person(speicher, konto)
    speicher.nachschlagen(person["id"], ERIKA, "beispiel", suche(ErsatzProzess()))
    stand, roh = speicher.db.execute("SELECT stand, ergebnis FROM nachschlagen").fetchone()
    ergebnis = json.loads(roh)
    assert stand == "ungeprueft"
    assert ergebnis["rolle"] == angabe("Geschäftsführerin") and ergebnis["unklar"][0]["quelle"] == QUELLE_2


def test_antwort_mit_text_drumherum_und_codezaun():
    text = "Ergebnis:\n```json\n" + json.dumps(antwort()) + "\n```\nFertig."
    ergebnis, _ = suche(ErsatzProzess(strom(text)))(ERIKA, "beispiel")
    assert ergebnis["firma"]["text"] == "Beispiel Holzbau GmbH"


# ---- AC-5: gesperrte Personen: claude startet nie --------------------------------------------------------------------

def test_gesperrte_person_startet_claude_nie(speicher):
    konto = speicher.konto_anlegen({"kanal": "mail", "kurzname": "mail", "bezeichnung": "Mail"})["id"]
    person = _person(speicher, konto)
    speicher.person_aendern(person["id"], {"nicht_fuer_claude": True})
    p = ErsatzProzess()
    with fehler("gesperrt"):
        speicher.nachschlagen(person["id"], ERIKA, "beispiel", suche(p))
    assert p.aufrufe == []


# ---- AC-6: Gründe, nie ein Absturz, kein Rohtext ----------------------------------------------------------------------

def test_befehl_fehlt():
    with fehler("suche_nicht_verfuegbar"):
        suche(ErsatzProzess(ausnahme=FileNotFoundError("claude")))(ERIKA, "beispiel")


def test_befehl_aus_startet_nie():
    p = ErsatzProzess()
    with fehler("suche_nicht_verfuegbar"):
        suche(p, befehl="aus")(ERIKA, "beispiel")
    assert p.aufrufe == []


def test_zeitlimit_ueberschritten():
    with fehler("suche_zeit"):
        suche(ErsatzProzess(ausnahme=subprocess.TimeoutExpired("claude", 180)))(ERIKA, "beispiel")


@pytest.mark.parametrize("p", [
    ErsatzProzess(code=1), ErsatzProzess(strom("Not logged in", ist_fehler=True)), ErsatzProzess("kein json\n"),
    ErsatzProzess("", code=0), ErsatzProzess(ausnahme=OSError("kaputt"))], ids=["code", "stromfehler", "kein_strom", "leer", "oserror"])
def test_gestoert(p):
    with fehler("suche_gestoert"):
        suche(p)(ERIKA, "beispiel")


@pytest.mark.parametrize("text", ["Ich konnte nichts finden.", "{kaputt", "[1, 2]", ""])
def test_antwort_ohne_lesbares_json(text):
    with fehler("suche_antwort"):
        suche(ErsatzProzess(strom(text)))(ERIKA, "beispiel")


def test_kein_rohtext_im_fehler():
    geheim = "GEHEIMER-ROHTEXT-4711"
    for p in (ErsatzProzess(strom(geheim)), ErsatzProzess(strom(geheim, ist_fehler=True)), ErsatzProzess(geheim, code=2)):
        with pytest.raises(Fehler) as e:
            suche(p)(ERIKA, "beispiel")
        assert geheim not in repr(e.value) + repr(e.value.angaben) + texte.text("de", "fehler." + e.value.code)


def test_verworfene_zeile_bei_jedem_grund(speicher):
    konto = speicher.konto_anlegen({"kanal": "mail", "kurzname": "mail", "bezeichnung": "Mail"})["id"]
    person = _person(speicher, konto)
    for p in (ErsatzProzess(code=1), ErsatzProzess(ausnahme=subprocess.TimeoutExpired("claude", 1)), ErsatzProzess(strom("nix"))):
        with pytest.raises(Fehler):
            speicher.nachschlagen(person["id"], ERIKA, "beispiel", suche(p))
    assert [z[0] for z in speicher.db.execute("SELECT stand FROM nachschlagen")] == ["verworfen"] * 3


# ---- AC-7: Einstellungen und Texte ------------------------------------------------------------------------------------

def test_vorgaben():
    e = einstellungen.laden({})
    assert (e.claude_befehl, e.claude_modell, e.claude_zeitlimit) == ("claude", "sonnet", 180)


def test_werte_werden_gelesen():
    e = einstellung(befehl="/usr/local/bin/claude", modell="haiku", zeitlimit=30)
    assert (e.claude_befehl, e.claude_modell, e.claude_zeitlimit) == ("/usr/local/bin/claude", "haiku", 30)
    assert einstellung(befehl="aus").claude_befehl == "aus"


@pytest.mark.parametrize("name,wert,code", [
    ("ZEITLIMIT", "9", "claude_zeitlimit"), ("ZEITLIMIT", "901", "claude_zeitlimit"), ("ZEITLIMIT", "abc", "claude_zeitlimit"),
    ("MODELL", " ", "claude_modell"), ("MODELL", "a b", "claude_modell"), ("MODELL", "-x", "claude_modell"),
    ("BEFEHL", "mein claude", "claude_befehl"), ("BEFEHL", "cl\x07ude", "claude_befehl"), ("BEFEHL", "cl\nude", "claude_befehl")])
def test_ungueltige_werte(name, wert, code):
    with pytest.raises(Fehler) as e:
        einstellungen.laden({"INBOX_CLAUDE_" + name: wert})
    assert e.value.code == code and e.value.angaben == {}


def test_fehlertexte_deutsch_und_englisch():
    for code in ("suche_nicht_verfuegbar", "suche_zeit", "suche_gestoert", "suche_antwort",
                 "claude_befehl", "claude_modell", "claude_zeitlimit"):
        for sprache in ("de", "en"):
            assert texte.text(sprache, "fehler." + code) not in ("", "fehler." + code)


def _person(speicher, konto) -> dict:
    nr = speicher.rohnachricht_aufnehmen(konto, {
        "kennung": "<claude-1@test.example>", "unterhaltung": {"kennung": "faden-c1", "art": "direkt"},
        "zeit": "2026-06-01T10:00:00Z", "von": {"art": "mail", "wert": ERIKA_MAIL, "name": ERIKA},
        "an": [{"art": "mail", "wert": "robin@keller.example"}], "betreff": "Angebot", "text": "Hallo"})
    z = speicher.db.execute("SELECT person_id FROM kennungen WHERE wert = ?", (ERIKA_MAIL,)).fetchone()
    return speicher.person(z[0])


# ---- Nachbesserungen aus der Gegenprüfung (F001 bis F006) --------------------------------------------------------------

def _echt(code, tmp_path, zeitlimit=20):
    """Startet ein kleines Python-Skript über den echten Standard-Aufruf (nicht `claude`)."""
    import sys
    return nachschlagen._ausfuehren([sys.executable, "-c", code], "", {"PATH": os.environ.get("PATH", "")}, str(tmp_path), zeitlimit)


def test_ausgabe_ohne_utf8_wird_zu_gestoert(tmp_path):
    code, ausgabe = _echt("import sys; sys.stdout.buffer.write(b'\\xff\\xfe kaputt\\n')", tmp_path)
    assert code == 0 and isinstance(ausgabe, str)
    with fehler("suche_gestoert"):
        suche(ErsatzProzess(ausgabe))(ERIKA, "beispiel")
    with fehler("suche_gestoert"):
        suche(ErsatzProzess(b"\xff\xfe kaputt\n"))(ERIKA, "beispiel")


def test_zeitlimit_beendet_auch_enkelprozesse(tmp_path):
    import signal
    import time
    pid_datei = tmp_path / "enkel.pid"
    skript = ("import subprocess, sys, time\n"
              f"p = subprocess.Popen(['sleep', '30'])\nopen({str(pid_datei)!r}, 'w').write(str(p.pid))\n"
              "sys.stdout.write('x'); sys.stdout.flush(); time.sleep(30)\n")
    enkel = None
    try:
        start = time.monotonic()
        with pytest.raises(subprocess.TimeoutExpired):
            _echt(skript, tmp_path, zeitlimit=1)
        assert time.monotonic() - start < 10
        enkel = int(pid_datei.read_text())
        for _ in range(50):
            try:
                os.kill(enkel, 0)
            except ProcessLookupError:
                break
            time.sleep(0.05)
        else:
            pytest.fail("Enkelprozess läuft noch")
    finally:
        if enkel:
            try:
                os.kill(enkel, signal.SIGKILL)
            except ProcessLookupError:
                pass


def test_zu_lange_ausgabe_wird_zu_gestoert(tmp_path, monkeypatch):
    monkeypatch.setattr(nachschlagen, "GRENZE", 1000)
    with fehler("suche_gestoert"):
        _echt("import sys; sys.stdout.write('x' * 5000)", tmp_path)
    with fehler("suche_gestoert"):
        suche(ErsatzProzess("x" * 5000))(ERIKA, "beispiel")


def test_tiefe_verschachtelung_stuerzt_nicht_ab():
    tief = '{"type":"user","message":' + '{"a":' * 100_000 + '"x"' + "}" * 100_000 + "}"
    ergebnis, urls = suche(ErsatzProzess(tief + "\n" + strom("Hier: " + json.dumps(antwort()))))(ERIKA, "beispiel")
    assert urls == [QUELLE_1, QUELLE_2]
    gefunden = []
    wert = {"url": "https://ganz-tief.example/"}
    for _ in range(500):
        wert = {"a": wert}
    nachschlagen._adressen(wert, gefunden)  # kein RecursionError, so tief wird nicht gesucht
    assert gefunden == []


def test_modellname_hoechstens_100_zeichen():
    assert einstellung(modell="a" * 100).claude_modell == "a" * 100
    with fehler("claude_modell"):
        einstellung(modell="a" * 101)


def test_leere_angaben_werden_zu_null(speicher):
    leer = {"text": "", "quelle": ""}
    roh = antwort(rolle=leer, firma=dict(leer), hintergrund=dict(leer))
    ergebnis, _ = suche(ErsatzProzess(strom(json.dumps(roh))))(ERIKA, "")
    assert ergebnis["rolle"] is None and ergebnis["firma"] is None and ergebnis["hintergrund"] is None
    assert ergebnis["unklar"] == roh["unklar"]
    assert "null" in nachschlagen.ANWEISUNG
    konto = speicher.konto_anlegen({"kanal": "mail", "kurzname": "mail", "bezeichnung": "Mail"})["id"]
    speicher.nachschlagen(_person(speicher, konto)["id"], ERIKA, "", suche(ErsatzProzess(strom(json.dumps(roh)))))
    assert speicher.db.execute("SELECT stand FROM nachschlagen").fetchone()[0] == "ungeprueft"
