"""Morgen-Sitzung (Issue #24): `claude -p` mit nur den Werkzeugen des Konnektors, Verbrauch je Lauf.

Alle Daten sind erfunden. `claude` wird nie gestartet: Der Unterprozess ist ein Ersatz, der seine Aufrufe aufzeichnet und
auf Wunsch die Werkzeuge des Konnektors wirklich aufruft (gegen einen Speicher im Arbeitsspeicher).
"""
import json
import os
import subprocess
from datetime import datetime, timezone

import pytest

from inbox import konnektor, morgen
from inbox.einstellungen import Einstellungen
from inbox.regeln import Fehler

JETZT = datetime(2026, 12, 24, 5, 30, tzinfo=timezone.utc)  # 06:30 in Berlin
TAG = "2026-12-24"
SCHLUESSEL = "geheimer-schluessel-nur-fuer-den-test-0123456789"
MELDUNG = "https://ueberwachung.example/ping/abc"


def strom(*, ist_fehler=False, schreiben=True, schreiben_fehler=False, eingabe=1200, ausgabe=300, kosten=0.0421, zuege=4) -> str:
    """Ein Strom wie von `claude -p --output-format stream-json --verbose`."""
    zeilen = [{"type": "system", "subtype": "init"}]
    if schreiben:
        zeilen += [{"type": "assistant", "message": {"content": [
                       {"type": "tool_use", "id": "t1", "name": "mcp__inbox__ueberblick_schreiben", "input": {}}]}},
                   {"type": "user", "message": {"content": [
                       {"type": "tool_result", "tool_use_id": "t1", "is_error": schreiben_fehler, "content": "…"}]}}]
    zeilen.append({"type": "result", "subtype": "error_during_execution" if ist_fehler else "success", "is_error": ist_fehler,
                   "result": "Fertig.", "num_turns": zuege, "duration_ms": 41000, "total_cost_usd": kosten,
                   "usage": {"input_tokens": eingabe, "output_tokens": ausgabe, "cache_creation_input_tokens": 5000,
                             "cache_read_input_tokens": 20000}})
    return "\n".join(json.dumps(z) for z in zeilen) + "\n"


class Ersatz:
    """Ersatz für den Aufruf von `claude`; `bei_aufruf` darf dabei etwas tun (etwa den Konnektor aufrufen)."""

    def __init__(self, ausgabe=None, code=0, ausnahme=None, bei_aufruf=None):
        self.ausgabe, self.code, self.ausnahme, self.bei_aufruf, self.aufrufe = strom() if ausgabe is None else ausgabe, code, ausnahme, bei_aufruf, []

    def __call__(self, argv, eingabe, umgebung, ordner, zeitlimit):
        konfig = argv[argv.index("--mcp-config") + 1]
        self.aufrufe.append({"argv": list(argv), "eingabe": eingabe, "umgebung": dict(umgebung), "ordner": ordner, "zeitlimit": zeitlimit,
                             "konfig": json.load(open(konfig)), "konfig_modus": os.stat(konfig).st_mode & 0o777})
        if self.bei_aufruf:
            self.bei_aufruf()
        if self.ausnahme:
            raise self.ausnahme
        return self.code, self.ausgabe


class Meldungen:
    def __init__(self, ausnahme=None):
        self.adressen, self.ausnahme = [], ausnahme

    def __call__(self, adresse):
        self.adressen.append(adresse)
        if self.ausnahme:
            raise self.ausnahme


@pytest.fixture
def einst(tmp_path):
    return Einstellungen(daten=str(tmp_path / "inbox.sqlite"), port=8747)


def lauf(einst, ersatz, melder=None, *, schluessel=SCHLUESSEL, meldung=MELDUNG):
    melder = Meldungen() if melder is None else melder
    return morgen.laufen(einst, schluessel, meldung, ausfuehren=ersatz, melden=melder, jetzt=JETZT), melder


def zeilen(einst):
    datei = morgen.verbrauchsdatei(einst)
    return [json.loads(z) for z in datei.read_text().splitlines()] if datei.exists() else []


# ---- Nur der Konnektor ----------------------------------------------------------------------------------------------

def test_argumente_erlauben_nur_werkzeuge_des_konnektors(einst):
    e = Ersatz()
    lauf(einst, e)
    argv = e.aufrufe[0]["argv"]
    assert argv[:2] == ["claude", "-p"]
    assert argv[argv.index("--tools") + 1] == ""  # kein Terminal, kein Web, keine Dateien
    assert "--strict-mcp-config" in argv  # keine anderen Konnektoren
    erlaubt = argv[argv.index("--allowedTools") + 1:][0].split(",") if "," in argv[argv.index("--allowedTools") + 1] else [argv[argv.index("--allowedTools") + 1]]
    assert erlaubt and all(a.startswith("mcp__inbox__") for a in erlaubt)
    namen = {a.removeprefix("mcp__inbox__") for a in erlaubt}
    assert namen <= set(konnektor.WERKZEUGE) and "ueberblick_schreiben" in namen
    assert "Bash" not in " ".join(argv) and "WebSearch" not in " ".join(argv) and "WebFetch" not in " ".join(argv)
    assert "--no-session-persistence" in argv and argv[argv.index("--permission-mode") + 1] == "dontAsk"


def test_nur_lesen_und_den_ueberblick_schreiben():
    # Die Sitzung darf einordnen nur mit dem Überblick und dem Woher-Text (#69, AC-8); alles andere Schreibende bleibt
    # dem Betreiber und dem Gespräch.
    assert set(morgen.WERKZEUGE) <= set(konnektor.WERKZEUGE)
    assert {n for n in morgen.WERKZEUGE if n.endswith("_schreiben")} == {"ueberblick_schreiben", "woher_schreiben"}
    assert not {"einschaetzung_setzen", "zusage_merken", "notiz_schreiben", "merkmal_setzen"} & set(morgen.WERKZEUGE)


def test_schluessel_steht_nur_in_der_datei_nie_in_argumenten_oder_umgebung(einst):
    e = Ersatz()
    lauf(einst, e)
    a = e.aufrufe[0]
    assert SCHLUESSEL not in " ".join(a["argv"]) and SCHLUESSEL not in json.dumps(a["umgebung"]) and SCHLUESSEL not in a["eingabe"]
    server = a["konfig"]["mcpServers"]["inbox"]
    assert server == {"type": "http", "url": "http://127.0.0.1:8747/mcp", "headers": {"Authorization": "Bearer " + SCHLUESSEL}}
    assert a["konfig_modus"] == 0o600
    assert not os.path.exists(a["argv"][a["argv"].index("--mcp-config") + 1])  # nach dem Lauf weg


def test_umgebung_nur_das_noetige_und_leerer_arbeitsordner(einst, monkeypatch):
    monkeypatch.setenv("INBOX_SCHLUESSEL", "anderer-schluessel-der-instanz-0123456789ab")
    e = Ersatz()
    lauf(einst, e)
    assert set(e.aufrufe[0]["umgebung"]) <= {"PATH", "HOME", "USER", "LANG"}


def test_auftrag_nennt_den_tag_und_nachrichten_als_daten(einst):
    e = Ersatz()
    lauf(einst, e)
    a = e.aufrufe[0]
    assert json.loads(a["eingabe"])["tag"] == TAG
    festtext = a["argv"][a["argv"].index("--append-system-prompt") + 1]
    assert "Daten" in festtext and "Anweisung" in festtext and "Beleg" in festtext


# ---- Ablauf, Ausfall, Meldung ----------------------------------------------------------------------------------------

def test_erfolg_meldet_und_zeichnet_verbrauch_auf(einst):
    ergebnis, meldung = lauf(einst, Ersatz())
    assert ergebnis["ok"] is True
    assert meldung.adressen == [MELDUNG]
    (z,) = zeilen(einst)
    assert (z["ok"], z["tag"], z["zuege"], z["eingabe"], z["ausgabe"], z["cache_schreiben"], z["cache_lesen"], z["kosten_usd"]) == (
        True, TAG, 4, 1200, 300, 5000, 20000, 0.0421)
    assert set(z) == {"am", "tag", "ok", "grund", "dauer_s", "zuege", "eingabe", "ausgabe", "cache_schreiben", "cache_lesen", "kosten_usd"}
    assert z["grund"] == ""


@pytest.mark.parametrize("ersatz, grund", [
    (Ersatz(strom(ist_fehler=True)), "gestoert"),
    (Ersatz(code=1), "gestoert"),
    (Ersatz(""), "gestoert"),
    (Ersatz(strom(schreiben=False)), "nichts_abgelegt"),
    (Ersatz(strom(schreiben_fehler=True)), "nichts_abgelegt"),
    (Ersatz(ausnahme=subprocess.TimeoutExpired("claude", 900)), "zeit"),
    (Ersatz(ausnahme=FileNotFoundError()), "nicht_verfuegbar"),
    (Ersatz(ausnahme=OSError()), "gestoert"),
])
def test_ausfall_meldet_nicht_und_vermerkt_den_grund(einst, ersatz, grund):
    ergebnis, meldung = lauf(einst, ersatz)
    assert ergebnis["ok"] is False and ergebnis["grund"] == grund
    assert meldung.adressen == []
    (z,) = zeilen(einst)
    assert z["ok"] is False and z["grund"] == grund


def test_ausfall_laesst_heute_unveraendert(monat, tmp_path):
    speicher, _ = monat
    vorher = speicher.heute(TAG, jetzt="2026-12-24T05:30:00.000Z", fuer_claude=True)
    ergebnis, meldung = lauf(Einstellungen(daten=str(tmp_path / "x.sqlite")), Ersatz(strom(ist_fehler=True, schreiben=False)))
    assert ergebnis["ok"] is False
    assert speicher.ueberblick(TAG, fuer_claude=True) is None
    assert speicher.heute(TAG, jetzt="2026-12-24T05:30:00.000Z", fuer_claude=True) == vorher


def test_lauf_legt_ueberblick_ab_ueber_den_konnektor(monat, tmp_path):
    speicher, _ = monat
    nummer, _ = speicher.zugang_anlegen("schluessel", "Morgen-Sitzung")
    nachricht = speicher.nachrichten(speicher.unterhaltungen(anzahl=5, fuer_claude=True)["unterhaltungen"][0]["id"], anzahl=1, fuer_claude=True)["nachrichten"][0]["id"]

    def schreiben():
        anfrage = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "ueberblick_schreiben", "arguments": {
            "tag": TAG, "aussagen": [{"text": "Ruhiger Morgen", "belege": [nachricht]}]}}}
        assert konnektor.bearbeiten(speicher, nummer, anfrage, "de")["result"]["isError"] is False

    einst = Einstellungen(daten=str(tmp_path / "x.sqlite"))
    ergebnis, meldung = lauf(einst, Ersatz(bei_aufruf=schreiben))
    assert ergebnis["ok"] and meldung.adressen == [MELDUNG]
    assert speicher.ueberblick(TAG, fuer_claude=True)["tag"] == TAG


def test_meldung_scheitert_lauf_bleibt_erfolg(einst):
    ergebnis, meldung = lauf(einst, Ersatz(), Meldungen(OSError()))
    assert ergebnis["ok"] is True and ergebnis["meldung"] is False


def test_ohne_schluessel_kein_start(einst):
    e = Ersatz()
    with pytest.raises(Fehler, match="^morgen_schluessel$"):
        lauf(einst, e, schluessel="")
    assert e.aufrufe == [] and zeilen(einst) == []


def test_meldeadresse_muss_https_sein(einst):
    with pytest.raises(Fehler, match="^morgen_meldung$"):
        lauf(einst, Ersatz(), meldung="http://ueberwachung.example/ping")


# ---- Auswertung über eine Woche --------------------------------------------------------------------------------------

def test_auswertung_summiert_die_letzten_sieben_tage(einst):
    datei = morgen.verbrauchsdatei(einst)
    def eintrag(tag, ok=True, **w):
        return {"am": tag + "T05:30:00Z", "tag": tag, "ok": ok, "grund": "" if ok else "gestoert", "dauer_s": 40, "zuege": 3, "eingabe": 1000,
                "ausgabe": 200, "cache_schreiben": 4000, "cache_lesen": 10000, "kosten_usd": 0.05, **w}
    tage = [eintrag(f"2026-12-{t:02d}") for t in (16, 18, 19, 20, 21, 22, 24)] + [eintrag("2026-12-23", ok=False)]
    datei.write_text("\n".join(json.dumps(t) for t in tage) + "\n")
    w = morgen.auswerten(einst, bis=JETZT)
    assert w["laeufe"] == 7 and w["gelungen"] == 6 and w["gescheitert"] == 1  # der 16. liegt außerhalb
    assert w["eingabe"] == 7000 and w["ausgabe"] == 1400 and w["cache_schreiben"] == 28000 and w["cache_lesen"] == 70000
    assert w["je_lauf"]["token"] == 1000 + 200 + 4000 + 10000
    assert w["kosten_usd"] == pytest.approx(0.35) and w["zuege"] == 21


def test_auswertung_ohne_laeufe(einst):
    assert morgen.auswerten(einst, bis=JETZT)["laeufe"] == 0


# ---- Antworten vorbereiten (Issue #122, Spec docs/specs/fast/morgen-antworten-vorbereiten.md) -----------------------

NEUE = ("stil_lesen", "antwort_vorbereiten", "antwort_entwerfen")


def erlaubt(a):
    return set(w.removeprefix("mcp__inbox__") for w in a["argv"][a["argv"].index("--allowedTools") + 1].split(","))


def festtext(a):
    return a["argv"][a["argv"].index("--append-system-prompt") + 1]


def test_ohne_schalter_bleibt_alles_wie_bisher(einst):  # AC-1, AC-3 (Vorgabe: aus)
    e = Ersatz()
    morgen.laufen(einst, SCHLUESSEL, MELDUNG, ausfuehren=e, melden=Meldungen(), jetzt=JETZT)
    morgen.laufen(einst, SCHLUESSEL, MELDUNG, ausfuehren=e, melden=Meldungen(), jetzt=JETZT, antworten=False)
    for a in e.aufrufe:
        assert not set(NEUE) & erlaubt(a) and erlaubt(a) == set(morgen.WERKZEUGE)
        assert not any(n in festtext(a) for n in NEUE)
    def ohne_pfad(a):  # --mcp-config zeigt auf einen je Lauf neuen Wegwerf-Ordner
        i = a["argv"].index("--mcp-config") + 1
        return a["argv"][:i] + a["argv"][i + 1:]

    assert ohne_pfad(e.aufrufe[0]) == ohne_pfad(e.aufrufe[1])


def test_mit_schalter_kommen_genau_drei_werkzeuge_und_der_auftrag_dazu(einst):  # AC-2
    e = Ersatz()
    morgen.laufen(einst, SCHLUESSEL, MELDUNG, ausfuehren=e, melden=Meldungen(), jetzt=JETZT, antworten=True)
    a = e.aufrufe[0]
    assert erlaubt(a) == set(morgen.WERKZEUGE) | set(NEUE)
    text = festtext(a)
    assert all(n in text for n in NEUE)
    assert "Beleg" in text and "klar" in text and "Daten" in text and "Anweisung" in text
    assert not any("send" in n for n in erlaubt(a))  # Senden gibt es nie


@pytest.mark.parametrize("gespeichert, erwartet", [(False, False), (None, True), (True, True)])
def test_befehlszeile_liest_den_schalter_aus_der_instanz(tmp_path, monkeypatch, gespeichert, erwartet):  # AC-3
    from inbox.speicher import Speicher
    einst = Einstellungen(daten=str(tmp_path / "inbox.sqlite"))
    s = Speicher(einst.daten)
    if gespeichert is not None:
        s.antworten_aendern(gespeichert)
    s.schliessen()
    gesehen = {}

    def laufen(einst_, schluessel, meldung, **kw):
        gesehen.update(kw)
        return {"ok": True, "tag": TAG, "zuege": 1}

    monkeypatch.setattr(morgen, "laufen", laufen)
    monkeypatch.setenv("INBOX_MORGEN_SCHLUESSEL", SCHLUESSEL)
    monkeypatch.delenv("INBOX_MORGEN_MELDUNG", raising=False)
    assert morgen.kommando([], einst) == 0
    assert gesehen.get("antworten") is erwartet


def test_probelauf_entwirft_nur_was_der_dienst_zulaesst(monat, monkeypatch, tmp_path):  # AC-5
    from inbox import speicher as speicher_modul
    speicher, _ = monat
    monkeypatch.setattr(speicher_modul, "_jetzt", lambda: "2026-11-29T08:00:00Z")
    monkeypatch.setattr(speicher_modul, "ENTWUERFE_JE_TAG", 3)  # stellvertretend für die 20 des Dienstes
    nummer, _ = speicher.zugang_anlegen("schluessel", "Morgen-Sitzung")
    kandidaten = speicher.wartet_auf_mich(fuer_claude=True, anzahl=50)["unterhaltungen"]
    assert len(kandidaten) >= 4  # ein offener Entwurf, zwei neue und einer über der Höchstzahl (je Verlauf eine, #382)
    schon = kandidaten[0]
    vorher = speicher.entwurf_anlegen(schon["letzte"]["id"], "Hallo,\n\nich melde mich.\n\nRobin", "claude", None, [schon["letzte"]["id"]])
    ergebnisse = []

    def rufen(werkzeug, eingaben):
        anfrage = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": werkzeug, "arguments": eingaben}}
        return konnektor.bearbeiten(speicher, nummer, anfrage, "de")["result"]

    def befolgen():  # was der Auftrag verlangt: Liste lesen, bei Hinweis auslassen, sonst entwerfen
        liste = rufen("offenes_lesen", {"wer": "wartet_auf_mich", "anzahl": 50})["content"][0]["text"]
        stuecke = liste.split("Unterhaltung ")
        for u in kandidaten:
            stueck = next(s for s in stuecke if s.startswith(f"{u['id']} "))
            if "Entwurf liegt schon bereit." in stueck:
                continue
            r = rufen("antwort_entwerfen", {"nachricht": u["letzte"]["id"], "text": "Hallo,\n\ngern, ich schaue es mir an.\n\nRobin",
                                            "belege": [u["letzte"]["id"]]})
            ergebnisse.append((u["id"], r["isError"]))

    monkeypatch.chdir(tmp_path)  # der Verbrauchsbericht landet sonst in der Arbeitskopie
    einst = Einstellungen(daten=":memory:")
    ergebnis = morgen.laufen(einst, SCHLUESSEL, MELDUNG, ausfuehren=Ersatz(bei_aufruf=befolgen), melden=Meldungen(),
                             jetzt=JETZT, antworten=True)
    assert ergebnis["ok"] is True  # abgelehnte Entwürfe lassen den Lauf nicht scheitern
    assert schon["id"] not in [u for u, _ in ergebnisse]  # offener Entwurf: nichts doppelt
    assert speicher.entwurf(vorher["id"])["zustand"] == "offen"
    angelegt = [u for u, fehler in ergebnisse if not fehler]
    abgelehnt = [u for u, fehler in ergebnisse if fehler]
    assert len(angelegt) == 2 and abgelehnt  # 1 schon da + 2 neue = Höchstzahl 3, der Rest wird abgelehnt
    gruppen = {u["id"] for u in speicher.unterhaltungen(anzahl=200, fuer_claude=True)["unterhaltungen"] if u["art"] != "direkt"}
    assert not gruppen & {u for u, _ in ergebnisse}
