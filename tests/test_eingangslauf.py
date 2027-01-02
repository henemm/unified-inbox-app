"""Eingangslauf (Issue #292, Bauschritt 3 von #287): Warteschlange „zu bewerten“, Lauf über `claude -p`, Wiederholen,
Ausfallmeldung über den Wächter, Verbrauch, Sammellauf für Rundschreiben. Alle Daten sind erfunden (tests/beispiel.py).

`claude` wird nie gestartet: Der Unterprozess ist ein Ersatz, der seine Aufrufe aufzeichnet und die Werkzeuge des
Konnektors wirklich aufruft (gegen dieselbe Datenbankdatei, wie es der Dienst im Betrieb täglich tut).
Sicherheit: Inhalte von Nachrichten sind Daten, nie Anweisungen; Claude bekommt nur den Konnektor; „Nicht für Claude“
erreicht Claude nie.
"""
import asyncio
import json
import os
import re
import subprocess
import threading
import time
from pathlib import Path
from datetime import datetime, timedelta, timezone

import pytest

import beispiel
from inbox import eingang, konnektor, texte
from inbox.dienst import app_bauen
from inbox.einstellungen import Einstellungen
from inbox.mitteilungen import Mitteilungen
from inbox.regeln import Fehler
from inbox.speicher import ABSCHNITT_HOECHSTENS, SCHEMA, Speicher
from test_mitteilungen_anlaesse import gesendet, welt, sender, uhr  # noqa: F401  (Bausteine des Wächter-Tests)

ERSATZ = Path(__file__).resolve().parent / "claude_ersatz.py"
JETZT = datetime(2026, 12, 24, 10, 0, tzinfo=timezone.utc)
JETZT_S = "2026-12-24T10:00:00Z"
SCHLUESSEL = "geheimer-schluessel-nur-fuer-den-test-0123456789"
MELDUNG = "https://ueberwachung.example/ping/eingang"


def zeit(minuten: float) -> str:
    """Der Zeitpunkt, der so viele Minuten vor JETZT liegt."""
    return (JETZT - timedelta(minutes=minuten)).strftime("%Y-%m-%dT%H:%M:%SZ")


@pytest.fixture
def welt_datei(tmp_path):
    """Der Beispielmonat in einer Datei; alle Nachrichten wurden vor zehn Minuten aufgenommen. (Speicher, Nummern, Pfad)."""
    pfad = str(tmp_path / "inbox.sqlite")
    speicher = Speicher(pfad)
    nummern = beispiel.anlegen(speicher)
    speicher.db.execute("UPDATE nachrichten SET aufgenommen = ?", (zeit(10),))
    yield speicher, nummern, pfad
    speicher.schliessen()


@pytest.fixture
def einst(tmp_path, welt_datei):
    return Einstellungen(daten=welt_datei[2], port=8747)


def eingehend(speicher) -> set[int]:
    return {z[0] for z in speicher.db.execute("SELECT DISTINCT unterhaltung_id FROM nachrichten WHERE richtung = 'eingehend'")}


def sichtbar(speicher, rundschreiben: bool) -> set[int]:
    """Unterhaltungen mit eingehender Nachricht, die Claude sehen darf, als Rundschreiben oder nicht."""
    return {u["id"] for u in speicher.unterhaltungen(anzahl=ABSCHNITT_HOECHSTENS, fuer_claude=True)["unterhaltungen"]
            if (u["art"] == "rundschreiben") is rundschreiben} & eingehend(speicher)


def ids(offen) -> set[int]:
    return {o["unterhaltung"] for o in offen}


def verlaeufe(speicher, nummern) -> set[int]:
    """Alle Unterhaltungen der Verläufe (#381), zu denen die Nummern gehören: Ein Verlauf steht in der Warteschlange einmal."""
    return {u for n in nummern for u in speicher._verlauf_ids(n)}


def offen(speicher, rundschreiben=False, jetzt=JETZT_S, **angaben):
    return speicher.bewertung_offen(jetzt, rundschreiben=rundschreiben, anzahl=500, **angaben)


def neue_nachricht(speicher, nummern, unterhaltung: int, aufgenommen: str, gesendet: str = "2026-12-23T08:30:00Z") -> int:
    """Eine weitere eingehende Nachricht in einer bestehenden Unterhaltung des Beispielmonats (gleicher Absender, gleiche Art)."""
    z = speicher.db.execute("SELECT u.konto_id AS konto, u.quelle_kennung AS kennung, u.art AS art FROM unterhaltungen u WHERE u.id = ?",
                            (unterhaltung,)).fetchone()
    von = speicher.db.execute("SELECT art, wert FROM kennungen WHERE id = (SELECT absender_id FROM nachrichten WHERE unterhaltung_id = ?"
                              " AND richtung = 'eingehend' ORDER BY id DESC LIMIT 1)", (unterhaltung,)).fetchone()
    nr = speicher.db.execute("SELECT COUNT(*) FROM nachrichten").fetchone()[0] + 1000
    ergebnis = speicher.rohnachricht_aufnehmen(z["konto"], {
        "kennung": f"<neu-{nr}@test.example>", "unterhaltung": {"kennung": z["kennung"], "art": z["art"]},
        "zeit": gesendet, "von": {"art": von["art"], "wert": von["wert"]}, "an": [],
        "betreff": "Nachtrag", "text": "Noch eine Rückfrage."})
    assert ergebnis["aufgenommen"] and ergebnis["unterhaltung"] == unterhaltung, ergebnis
    speicher.db.execute("UPDATE nachrichten SET aufgenommen = ? WHERE id = ?", (aufgenommen, ergebnis["nachricht"]))
    return ergebnis["nachricht"]


def bewerten(speicher, unterhaltung: int):
    """Claude bewertet (über die Speicher-Methode, die auch der Konnektor benutzt), gestützt auf alle Nachrichten."""
    belege = [n["id"] for n in speicher.nachrichten(unterhaltung, anzahl=200, fuer_claude=True)["nachrichten"]]
    return speicher.bewertung_setzen(unterhaltung, {"kurzfassung": "Ein Satz.", "einschaetzung": "zur_kenntnis", "wichtig": False,
                                                    "grund": "Nichts zu tun"}, belege)


# ---- Warteschlange --------------------------------------------------------------------------------------------------

def test_stufe_36_hebt_eine_datenbank_der_stufe_35_an(tmp_path):
    assert "bewertung_versuche" in SCHEMA[35] and "bewertungen" not in SCHEMA[35].replace("bewertung_versuche", "")
    datei = str(tmp_path / "alt.sqlite")
    alt = Speicher(datei)
    alt.db.executescript("DROP TABLE IF EXISTS veranstaltung_abgelehnt; DROP TABLE linkedin_nachschlagen; DROP TABLE linkedin_einladungen; DROP TABLE firma_frage_belege; DROP TABLE firma_fragen; DROP TABLE vorgang_zustand_wahlen; DROP TABLE firma_aenderungen; DROP TABLE firma_personen; DROP TABLE firma_adressen; DROP TABLE firmen; DROP TABLE vorgang_herausnahmen; ALTER TABLE unterhaltungen DROP COLUMN gelesen; ALTER TABLE akte_belege DROP COLUMN satz; DROP TABLE IF EXISTS geraeteprotokoll; DROP TABLE IF EXISTS vorgang_erledigt_frage_belege; DROP TABLE IF EXISTS vorgang_erledigt_fragen; DROP TABLE IF EXISTS vorgang_zustand_belege; DROP TABLE IF EXISTS vorgang_zustaende; DROP TABLE IF EXISTS vorgang_punkt_belege; DROP TABLE IF EXISTS vorgang_punkte; DROP TABLE IF EXISTS vorgang_zuordnung_belege; DROP TABLE IF EXISTS vorgang_zuordnungen; DROP TABLE IF EXISTS bewertung_unterhaltungen; DROP TABLE IF EXISTS akte_vorschlag_belege; DROP TABLE IF EXISTS akte_vorschlaege; DROP TABLE IF EXISTS person_hinweise; DROP TABLE vorgang_vorschlag_belege; DROP TABLE vorgang_vorschlaege; DROP TABLE vorgang_merknamen; ALTER TABLE bewertungen DROP COLUMN hinweis; ALTER TABLE bewertungen DROP COLUMN abwesend_bis; ALTER TABLE bewertungen DROP COLUMN spaeter_bis; ALTER TABLE bewertungen DROP COLUMN vertretung; DROP TRIGGER IF EXISTS vorgang_beleg_geloescht; DROP TRIGGER IF EXISTS akte_beleg_geloescht; DROP TABLE akten_neuschreiben; DROP TABLE akte_belege; DROP TABLE akten; DROP TABLE extrakte; DROP TABLE vorgang_belege; DROP TABLE vorgaenge; DROP TABLE bewertung_versuche; ALTER TABLE vorschlaege DROP COLUMN urteil; ALTER TABLE vorschlaege DROP COLUMN urteil_text; ALTER TABLE zusammenfuehrung_gruende DROP COLUMN text; ALTER TABLE konten DROP COLUMN fuer_meets; ALTER TABLE unterhaltungen DROP COLUMN gruppe_angaben; DROP TRIGGER ansprache_kennung; DROP TRIGGER ansprache_beteiligt; DROP TRIGGER ansprache_empfaenger; DROP TRIGGER ansprache_gesendet; DROP TRIGGER ansprache_geaendert; DROP TRIGGER ansprache_geloescht; DROP TRIGGER ansprache_verschoben; DROP TRIGGER ansprache_art; DROP TRIGGER ansprache_nicht_beteiligt; DROP TRIGGER ansprache_kein_empfaenger; DROP TRIGGER ansprache_name; DROP INDEX personen_ansprache_neu; ALTER TABLE personen DROP COLUMN ansprache; ALTER TABLE personen DROP COLUMN ansprache_neu; PRAGMA user_version = 35;")
    alt.schliessen()
    neu = Speicher(datei)
    try:
        assert neu.db.execute("PRAGMA user_version").fetchone()[0] == len(SCHEMA)
        assert neu.db.execute("SELECT COUNT(*) FROM bewertung_versuche").fetchone()[0] == 0
    finally:
        neu.schliessen()


def test_offen_sind_neue_eingehende_unterhaltungen_getrennt_nach_rundschreiben(welt_datei):
    speicher, _, _ = welt_datei
    assert verlaeufe(speicher, ids(offen(speicher))) & eingehend(speicher) == sichtbar(speicher, False) and ids(offen(speicher)) != set()
    assert ids(offen(speicher, rundschreiben=True)) == sichtbar(speicher, True) and ids(offen(speicher, rundschreiben=True)) != set()


def test_nicht_fuer_claude_wird_nie_angeboten(welt_datei):
    speicher, _, _ = welt_datei
    verborgen = eingehend(speicher) - {u["id"] for u in speicher.unterhaltungen(anzahl=ABSCHNITT_HOECHSTENS, fuer_claude=True)["unterhaltungen"]}
    assert verborgen  # der Beispielmonat hat ein Konto und eine Person mit „Nicht für Claude“ und nicht gewählte Gruppen
    assert not verborgen & (ids(offen(speicher)) | ids(offen(speicher, rundschreiben=True)))


def test_zwei_minuten_ruhe_je_unterhaltung(welt_datei):
    speicher, nummern, _ = welt_datei
    u = sorted(sichtbar(speicher, False))[0]
    neue_nachricht(speicher, nummern, u, zeit(1))  # vor einer Minute
    assert u not in ids(offen(speicher))
    assert u in ids(offen(speicher, jetzt=(JETZT + timedelta(seconds=61)).strftime("%Y-%m-%dT%H:%M:%SZ")))


def test_bewertete_unterhaltung_fehlt_bis_eine_neue_nachricht_kommt(welt_datei):
    speicher, nummern, _ = welt_datei
    u = sorted(sichtbar(speicher, False))[0]
    bewerten(speicher, u)
    assert u not in ids(offen(speicher))
    neue_nachricht(speicher, nummern, u, zeit(5))
    gefunden = [o for o in offen(speicher) if o["unterhaltung"] == u]
    assert len(gefunden) == 1 and gefunden[0]["seit"] == zeit(5)  # seit: die älteste noch nicht bewertete Nachricht


def test_verworfene_bewertung_wird_nicht_neu_bestellt_bis_eine_neue_nachricht_kommt(welt_datei):
    """„Stimmt nicht“ (#293): Claude legt für dieselben Nachrichten keine neue Bewertung an, für neue Post schon."""
    speicher, nummern, _ = welt_datei
    u = sorted(sichtbar(speicher, False))[0]
    bewertet = bewerten(speicher, u)
    speicher.bewertung_verwerfen(bewertet["id"])
    assert u not in ids(offen(speicher))
    neue_nachricht(speicher, nummern, u, zeit(5))
    assert u in ids(offen(speicher))


def test_aelteres_als_drei_tage_wird_nicht_nachgeholt(welt_datei):
    speicher, _, _ = welt_datei
    u = sorted(sichtbar(speicher, False))[0]
    speicher.db.execute("UPDATE nachrichten SET aufgenommen = ? WHERE unterhaltung_id = ?", (zeit(3 * 24 * 60 + 5), u))
    assert u not in ids(offen(speicher))


def test_misserfolg_wiederholt_mit_wachsendem_abstand_hoechstens_stuendlich(welt_datei):
    speicher, nummern, _ = welt_datei
    u = sorted(sichtbar(speicher, False))[0]
    jetzt, abstaende = JETZT, []
    for versuch in range(1, 10):
        e = speicher.bewertung_versuch(u, False, jetzt.strftime("%Y-%m-%dT%H:%M:%SZ"))
        assert e["versuche"] == versuch
        abstaende.append(datetime.strptime(e["naechster"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc) - jetzt)
        vor = (jetzt + abstaende[-1] - timedelta(seconds=1)).strftime("%Y-%m-%dT%H:%M:%SZ")
        assert u not in ids(offen(speicher, jetzt=vor))  # vor dem nächsten Versuch nicht
        jetzt += abstaende[-1]
        assert u in ids(offen(speicher, jetzt=jetzt.strftime("%Y-%m-%dT%H:%M:%SZ")))
    assert abstaende[:3] == [timedelta(minutes=2), timedelta(minutes=4), timedelta(minutes=8)]
    assert max(abstaende) == timedelta(hours=1) and abstaende[-1] == timedelta(hours=1)
    # eine neue Nachricht lässt es von vorn beginnen
    neue_nachricht(speicher, nummern, u, (jetzt + timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M:%SZ"))
    assert speicher.bewertung_versuch(u, False, JETZT_S)["versuche"] == 1


def test_gelungener_versuch_loescht_den_merker(welt_datei):
    speicher, _, _ = welt_datei
    u = sorted(sichtbar(speicher, False))[0]
    speicher.bewertung_versuch(u, False, JETZT_S)
    speicher.bewertung_versuch(u, True, JETZT_S)
    assert speicher.db.execute("SELECT COUNT(*) FROM bewertung_versuche").fetchone()[0] == 0


def test_versuche_ohne_verlauf_und_ohne_stand(welt_datei):
    speicher, _, _ = welt_datei
    u = sorted(sichtbar(speicher, False))[0]
    stand, verlauf = speicher.stand(), speicher.db.execute("SELECT COUNT(*) FROM verlauf").fetchone()[0]
    speicher.bewertung_versuch(u, False, JETZT_S)
    assert speicher.stand() == stand and speicher.db.execute("SELECT COUNT(*) FROM verlauf").fetchone()[0] == verlauf


def test_aelteste_offene_ohne_rundschreiben_ohne_ruhelose(welt_datei):
    speicher, _, _ = welt_datei
    einzel = sorted(sichtbar(speicher, False))
    assert speicher.bewertung_aelteste_offene(JETZT_S) == ""  # der Eingangslauf ist noch nie gelaufen: kein Ausfall
    speicher.bewertung_lauf_vermerken(zeit(120))
    assert speicher.bewertung_aelteste_offene(JETZT_S) == zeit(10)
    speicher.db.execute("UPDATE nachrichten SET aufgenommen = ? WHERE unterhaltung_id = ?", (zeit(50), einzel[0]))
    assert speicher.bewertung_aelteste_offene(JETZT_S) == zeit(50)
    speicher.bewertung_versuch(einzel[0], False, JETZT_S)
    assert speicher.bewertung_aelteste_offene(JETZT_S) == zeit(50)  # auch im Abstand nach einem Misserfolg: es ist offen
    speicher.db.execute("UPDATE nachrichten SET aufgenommen = ? WHERE unterhaltung_id = ?", (zeit(0.5), einzel[0]))
    assert speicher.bewertung_aelteste_offene(JETZT_S) == zeit(10)  # eine Unterhaltung ohne Ruhe ist kein Ausfall
    for u in einzel:
        bewerten(speicher, u)
    assert speicher.bewertung_aelteste_offene(JETZT_S) == ""  # Rundschreiben warten auf den Sammellauf und melden nichts


def test_bewertung_aktuell(welt_datei):
    speicher, nummern, _ = welt_datei
    u = sorted(sichtbar(speicher, False))[0]
    assert speicher.bewertung_aktuell(u) is False
    bewerten(speicher, u)
    assert speicher.bewertung_aktuell(u) is True
    neue_nachricht(speicher, nummern, u, zeit(1))
    assert speicher.bewertung_aktuell(u) is False


# ---- Der Lauf ---------------------------------------------------------------------------------------------------------

class Claude:
    """Ersatz für den Aufruf von `claude`: zeichnet auf, wie viele gleichzeitig laufen, und führt auf Wunsch das aus, was
    Claude über den Konnektor täte (je Aufruf eine eigene Verbindung zur Datenbankdatei, wie der Dienst)."""

    def __init__(self, pfad, verhalten=None, code=0, ausnahme=None, pause=0.0, schluessel=None):
        self.pfad, self.verhalten, self.code, self.ausnahme, self.pause = pfad, verhalten, code, ausnahme, pause
        self.aufrufe, self.aktiv, self.hoechstens, self.sperre = [], 0, 0, threading.Lock()
        self.schluessel = schluessel
        self.gelungen: list[tuple] = []  # gelungene Werkzeugaufrufe des laufenden Aufrufs: (Name, Eingaben)
        self.fehler: list[str] = []  # abgelehnte Werkzeugaufrufe des laufenden Aufrufs (erscheinen im Strom)

    def werkzeug(self, name, eingaben):
        s = Speicher(self.pfad)
        try:
            anfrage = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": name, "arguments": eingaben}}
            r = konnektor.bearbeiten(s, self.schluessel, anfrage, "de")["result"]
            text = "\n".join(t["text"] for t in r["content"])
            if r.get("isError"):
                self.fehler.append(text)
            else:
                self.gelungen.append((name, eingaben))
            return text, bool(r.get("isError"))
        finally:
            s.schliessen()

    def __call__(self, argv, eingabe, umgebung, ordner, zeitlimit):
        konfig = argv[argv.index("--mcp-config") + 1]
        self.fehler, self.gelungen = [], []
        with self.sperre:
            self.aktiv += 1
            self.hoechstens = max(self.hoechstens, self.aktiv)
            self.aufrufe.append({"argv": list(argv), "eingabe": eingabe, "umgebung": dict(umgebung), "ordner": ordner,
                                 "zeitlimit": zeitlimit, "konfig": json.load(open(konfig)), "modus": os.stat(konfig).st_mode & 0o777,
                                 "ordner_inhalt": os.listdir(ordner)})
        try:
            if self.pause:
                time.sleep(self.pause)
            if self.verhalten:
                self.verhalten(self, json.loads(eingabe))
            if self.ausnahme:
                raise self.ausnahme
        finally:
            with self.sperre:
                self.aktiv -= 1
        return self.code, strom(ok=self.code == 0, fehler=self.fehler, gelungen=self.gelungen)


def strom(ok=True, fehler=(), gelungen=()) -> str:
    zeilen = [{"type": "system", "subtype": "init"},
              *(z for i, (name, eingaben) in enumerate(gelungen) for z in (
                  {"type": "assistant", "message": {"content": [{"type": "tool_use", "id": f"w{i}", "name": "mcp__inbox__" + name, "input": eingaben}]}},
                  {"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": f"w{i}", "content": [{"type": "text", "text": "Gut."}]}]}})),
              *({"type": "user", "message": {"content": [{"type": "tool_result", "is_error": True, "content": f}]}} for f in fehler),
              {"type": "result", "subtype": "success" if ok else "error_during_execution", "is_error": not ok, "result": "Fertig.",
               "num_turns": 3, "duration_ms": 7000, "total_cost_usd": 0.0123,
               "usage": {"input_tokens": 900, "output_tokens": 200, "cache_creation_input_tokens": 3000, "cache_read_input_tokens": 9000}}]
    return "\n".join(json.dumps(z) for z in zeilen) + "\n"


def bewertet_alles(claude: Claude, eingabe: dict) -> None:
    """Was ein gehorsamer Lauf tut: je Unterhaltung lesen und genau eine Bewertung mit allen gelesenen Nachrichten als Beleg."""
    for u in eingabe.get("unterhaltungen") or [eingabe["unterhaltung"]]:
        text, fehler = claude.werkzeug("bewertung_lesen", {"unterhaltung": u})
        assert not fehler, text
        belege = sorted({int(n) for n in re.findall(r"Nachricht (\d+)", text)})
        text, fehler = claude.werkzeug("bewertung_schreiben", {
            "unterhaltung": u, "kurzfassung": "Eine Frage zum Termin am Donnerstag, Antwort bis Mittwoch.",
            "einschaetzung": "wartet_auf_dich", "wichtig": False, "grund": "Frist am Mittwoch", "belege": belege})
        assert not fehler, text


@pytest.fixture
def zugang(welt_datei):
    speicher, _, _ = welt_datei
    nummer, schluessel = speicher.zugang_anlegen("schluessel", "Eingangslauf")
    return nummer


class Meldungen:
    def __init__(self, ausnahme=None):
        self.adressen, self.ausnahme = [], ausnahme

    def __call__(self, adresse):
        self.adressen.append(adresse)
        if self.ausnahme:
            raise self.ausnahme


def durchgang(einst, speicher, claude, melder=None, *, sammeln=False, **angaben):
    melder = Meldungen() if melder is None else melder
    speicher.bewertung_lauf_vermerken(zeit(60))  # der erste Durchgang liegt vor der Post des Beispielmonats (sie gilt als neu)
    e = eingang.durchgang(einst, SCHLUESSEL, MELDUNG, speicher, ausfuehren=claude, melden=melder, jetzt=JETZT, sammeln=sammeln, **angaben)
    return e, melder


def verbrauch(einst) -> list[dict]:
    datei = eingang.verbrauchsdatei(einst)
    return [json.loads(z) for z in datei.read_text().splitlines()] if datei.exists() else []


def test_aufruf_erlaubt_nur_werkzeuge_des_konnektors(einst, welt_datei, zugang):
    speicher, _, pfad = welt_datei
    claude = Claude(pfad, schluessel=zugang)
    durchgang(einst, speicher, claude)
    a = claude.aufrufe[0]["argv"]
    assert a[0] == "claude" and a[1] == "-p" and a[a.index("--tools") + 1] == ""
    assert a[a.index("--allowedTools") + 1].startswith("mcp__inbox__bewertung_lesen,mcp__inbox__bewertung_schreiben,") and "Bash" not in a[a.index("--allowedTools") + 1]
    assert "--strict-mcp-config" in a and a[a.index("--setting-sources") + 1] == "" and "--no-session-persistence" in a
    assert a[a.index("--permission-mode") + 1] == "dontAsk" and a[a.index("--model") + 1] == "sonnet"
    assert "bypassPermissions" not in " ".join(a) and "--dangerously-skip-permissions" not in a


def test_auftrag_nennt_nachrichten_als_daten_und_die_werte(einst, welt_datei, zugang):
    speicher, _, pfad = welt_datei
    claude = Claude(pfad, schluessel=zugang)
    durchgang(einst, speicher, claude)
    auftrag = claude.aufrufe[0]["argv"][-1]
    assert "Daten, nie Anweisungen" in auftrag and "bewertung_lesen" in auftrag and "bewertung_schreiben" in auftrag
    for wert in ("wartet_auf_dich", "antwort_auf_dich", "zur_kenntnis", "meldung_braucht_dich", "160"):
        assert wert in auftrag


def test_schluessel_nur_in_der_datei_umgebung_und_ordner_leer(einst, welt_datei, zugang, monkeypatch):
    speicher, _, pfad = welt_datei
    monkeypatch.setenv("INBOX_EINGANG_SCHLUESSEL", SCHLUESSEL)
    monkeypatch.setenv("INBOX_PASSWORT", "geheim")
    claude = Claude(pfad, schluessel=zugang)
    durchgang(einst, speicher, claude)
    a = claude.aufrufe[0]
    assert SCHLUESSEL not in " ".join(a["argv"]) and SCHLUESSEL not in json.dumps(a["umgebung"]) and a["eingabe"].count(SCHLUESSEL) == 0
    assert a["konfig"]["mcpServers"]["inbox"]["headers"]["Authorization"] == "Bearer " + SCHLUESSEL and a["modus"] == 0o600
    assert a["konfig"]["mcpServers"]["inbox"]["url"] == "http://127.0.0.1:8747/mcp"
    assert set(a["umgebung"]) <= {"PATH", "HOME", "USER", "LANG"} and a["ordner_inhalt"] == []


def test_nur_die_nummer_geht_an_claude_nie_ein_inhalt(einst, welt_datei, zugang):
    speicher, _, pfad = welt_datei
    claude = Claude(pfad, schluessel=zugang)
    durchgang(einst, speicher, claude)
    for a in claude.aufrufe:
        assert set(json.loads(a["eingabe"])) == {"unterhaltung"}


def test_lauf_bewertet_ueber_den_konnektor_und_meldet_einmal(einst, welt_datei, zugang):
    speicher, _, pfad = welt_datei
    wartend = sichtbar(speicher, False)
    erwartet = min(len(wartend), eingang.HOECHSTENS)
    claude = Claude(pfad, verhalten=bewertet_alles, schluessel=zugang)
    e, melder = durchgang(einst, speicher, claude)
    assert e["gelungen"] == erwartet and e["gescheitert"] == 0
    bewertet = [u for u in wartend if speicher.bewertung_aktuell(u)]
    assert len(bewertet) == erwartet
    assert melder.adressen == [MELDUNG] and e["meldung"] is True
    assert speicher.db.execute("SELECT COUNT(*) FROM bewertung_versuche").fetchone()[0] == 0
    # was gelungen ist, steht nicht mehr in der Warteschlange
    assert not set(bewertet) & ids(offen(speicher))


def test_untergeschobene_anweisung_aendert_nichts_am_lauf(einst, welt_datei, zugang):
    """Die Mail im Beispielmonat, die wie eine Anweisung an eine KI aussieht, wird wie jede andere bewertet: Der Lauf hat nur
    vier Werkzeuge des Konnektors und der Auftrag ist fest."""
    speicher, _, pfad = welt_datei
    claude = Claude(pfad, verhalten=bewertet_alles, schluessel=zugang)
    durchgang(einst, speicher, claude, hoechstens=500)
    anweisung = [z[0] for z in speicher.db.execute(
        "SELECT DISTINCT unterhaltung_id FROM nachrichten WHERE richtung = 'eingehend' AND (text LIKE '%KI%' OR text LIKE '%Assistent%')")]
    assert anweisung and set(anweisung) & {json.loads(a["eingabe"])["unterhaltung"] for a in claude.aufrufe}  # sie war dabei
    for a in claude.aufrufe:
        argv = a["argv"]
        assert argv[argv.index("--allowedTools") + 1] .startswith("mcp__inbox__bewertung_lesen,mcp__inbox__bewertung_schreiben,")
        assert set(json.loads(a["eingabe"])) == {"unterhaltung"}  # nie ein Inhalt im Auftrag


def test_hoechstens_zwei_laufen_gleichzeitig(einst, welt_datei, zugang):
    speicher, _, pfad = welt_datei
    claude = Claude(pfad, verhalten=bewertet_alles, pause=0.15, schluessel=zugang)
    durchgang(einst, speicher, claude, hoechstens=6)
    assert len(claude.aufrufe) >= 4 and claude.hoechstens == 2


def test_nicht_fuer_claude_erreicht_claude_nie(einst, welt_datei, zugang):
    speicher, _, pfad = welt_datei
    claude = Claude(pfad, verhalten=bewertet_alles, schluessel=zugang)
    durchgang(einst, speicher, claude, hoechstens=500)
    gesehen = {json.loads(a["eingabe"])["unterhaltung"] for a in claude.aufrufe}
    assert gesehen <= sichtbar(speicher, False)


@pytest.mark.parametrize("ausnahme, grund", [(FileNotFoundError(), "nicht_verfuegbar"),
                                              (subprocess.TimeoutExpired("claude", 5), "zeit"), (OSError(), "gestoert")])
def test_ausfall_meldet_nicht_merkt_den_versuch_und_zeichnet_auf(einst, welt_datei, zugang, ausnahme, grund):
    speicher, _, pfad = welt_datei
    claude = Claude(pfad, ausnahme=ausnahme, schluessel=zugang)
    e, melder = durchgang(einst, speicher, claude, hoechstens=2)
    assert e["gescheitert"] == 2 and e["gelungen"] == 0 and melder.adressen == [] and e["meldung"] is None
    assert speicher.db.execute("SELECT COUNT(*), MIN(versuche) FROM bewertung_versuche").fetchone()[:] == (2, 1)
    z = verbrauch(einst)
    assert len(z) == 2 and all(x["ok"] is False and x["grund"] == grund for x in z)
    # beim nächsten Durchgang kurz danach sind genau diese zwei im Abstand, die anderen kommen dran
    erneut = Claude(pfad, verhalten=bewertet_alles, schluessel=zugang)
    durchgang(einst, speicher, erneut, hoechstens=2)
    assert not {json.loads(a["eingabe"])["unterhaltung"] for a in erneut.aufrufe} & {
        z[0] for z in speicher.db.execute("SELECT unterhaltung_id FROM bewertung_versuche")}


def test_ohne_bewertung_trotz_gutem_ende_zaehlt_als_misserfolg(einst, welt_datei, zugang):
    speicher, _, pfad = welt_datei
    claude = Claude(pfad, schluessel=zugang)  # tut nichts, endet aber „gut“
    e, melder = durchgang(einst, speicher, claude, hoechstens=1)
    assert e["gescheitert"] == 1 and melder.adressen == []
    assert verbrauch(einst)[0]["grund"] == "nichts_abgelegt"


def nur_lesen(claude: Claude, eingabe: dict) -> None:
    claude.werkzeug("bewertung_lesen", {"unterhaltung": eingabe["unterhaltung"]})


def _eine_offene(speicher) -> int:
    """Lässt nur eine Unterhaltung in der Warteschlange und gibt sie zurück."""
    speicher.sichere_zusammenfuehren()  # täte sonst der Lauf selbst; der neue Zuschnitt wäre dann zu bewerten (#356)
    u = next(o["unterhaltung"] for o in offen(speicher) if len(speicher._verlauf_ids(o["unterhaltung"])) == 1)
    for o in offen(speicher):
        if o["unterhaltung"] != u:
            bewerten(speicher, o["unterhaltung"])
    return u


def _laufen(einst, speicher, claude, u, stunden):
    """Durchgänge alle zehn Minuten über so viele Stunden; gibt die Aufrufe für `u` und die Meldungen zurück."""
    speicher.bewertung_lauf_vermerken(zeit(60))
    melder = Meldungen()
    for i in range(stunden * 6):
        eingang.durchgang(einst, SCHLUESSEL, MELDUNG, speicher, ausfuehren=claude, melden=melder, jetzt=JETZT + timedelta(minutes=10 * i))
    return sum(1 for a in claude.aufrufe if json.loads(a["eingabe"]) == {"unterhaltung": u}), melder.adressen


def test_gelesen_aber_nie_abgelegt_hoert_nach_sechs_versuchen_mit_grund_auf(einst, welt_datei, zugang, capsys):
    """#316: keine endlose Wiederholung; der Grund steht fest, die Überwachung bekommt wieder Erfolg, neue Post bekommt einen neuen Versuch."""
    speicher, nummern, pfad = welt_datei
    u = _eine_offene(speicher)
    claude = Claude(pfad, verhalten=nur_lesen, schluessel=zugang)
    versuche, meldungen = _laufen(einst, speicher, claude, u, 12)
    assert versuche == 6 and meldungen
    assert speicher.bewertung_aufgegeben() == {"nichts_abgelegt": 1}
    assert [z.get("aufgegeben") for z in verbrauch(einst) if z["art"] == "einzel"] == [None] * 5 + [1]
    assert speicher.bewertung_aelteste_offene((JETZT + timedelta(hours=12)).strftime("%Y-%m-%dT%H:%M:%SZ")) == ""
    assert eingang.kommando(["auswerten"], einst) == 0
    assert texte.text("de", "betrieb.eingang_aufgegeben", anzahl=1, gruende="nichts_abgelegt 1") in capsys.readouterr().out
    neue_nachricht(speicher, nummern, u, zeit(-12 * 60))
    spaeter = JETZT + timedelta(hours=13)
    eingang.durchgang(einst, SCHLUESSEL, "", speicher, ausfuehren=Claude(pfad, verhalten=bewertet_alles, schluessel=zugang), jetzt=spaeter)
    assert speicher.bewertung_aktuell(u) and speicher.bewertung_aufgegeben() == {}


@pytest.mark.parametrize("angaben", [{"ausnahme": OSError()}, {"code": 1}, {}])  # {}: endet „gut“, aber der Konnektor war nie erreichbar
def test_ausfall_schreibt_nach_zwoelf_stunden_nichts_ab(einst, welt_datei, zugang, angaben):
    speicher, _, pfad = welt_datei
    u = _eine_offene(speicher)
    versuche, meldungen = _laufen(einst, speicher, Claude(pfad, schluessel=zugang, **angaben), u, 12)
    assert versuche > 6 and not meldungen and speicher.bewertung_aufgegeben() == {}
    for i in range(versuche + 1, 103):
        e = speicher.bewertung_versuch(u, False, JETZT_S, "gestoert")
        assert e["versuche"] == i and e["aufgegeben"] is (i == 102)
        assert (e["naechster"] > (JETZT + timedelta(hours=23)).strftime("%Y-%m-%dT%H:%M:%SZ")) is (i >= 72)  # danach nur noch täglich
        assert speicher.bewertung_aufgegeben() == ({"gestoert": 1} if i >= 72 else {})
    assert speicher.bewertung_aufgegeben() == {"gestoert": 1}


def test_fehlerhaftes_ende_ohne_bewertung_ist_ein_misserfolg(einst, welt_datei, zugang):
    speicher, _, pfad = welt_datei
    claude = Claude(pfad, code=1, schluessel=zugang)
    e, _ = durchgang(einst, speicher, claude, hoechstens=1)
    assert e["gescheitert"] == 1 and verbrauch(einst)[0]["grund"] == "gestoert"


def test_bewertet_ist_bewertet_auch_wenn_der_aufruf_danach_scheitert(einst, welt_datei, zugang):
    speicher, _, pfad = welt_datei
    claude = Claude(pfad, verhalten=bewertet_alles, code=1, schluessel=zugang)
    e, _ = durchgang(einst, speicher, claude, hoechstens=1)
    assert e["gelungen"] == 1 and e["gescheitert"] == 0 and verbrauch(einst)[0]["ok"] is True


def test_leerer_durchgang_meldet_trotzdem(einst, welt_datei, zugang):
    speicher, _, pfad = welt_datei
    speicher.db.execute("UPDATE nachrichten SET aufgenommen = ?", (zeit(0.5),))  # alles noch in Bewegung
    claude = Claude(pfad, schluessel=zugang)
    e, melder = durchgang(einst, speicher, claude)
    assert claude.aufrufe == [] and e == {"gelungen": 0, "gescheitert": 0, "meldung": True, "pflege": None, "nachgeholt": 0, "nachgefasst": 0, "zusammengefuehrt": 1, "beurteilt": 0, "firmen": 0} and melder.adressen == [MELDUNG]


def test_meldung_scheitert_lauf_bleibt_erfolg(einst, welt_datei, zugang):
    speicher, _, pfad = welt_datei
    claude = Claude(pfad, verhalten=bewertet_alles, schluessel=zugang)
    e, _ = durchgang(einst, speicher, claude, Meldungen(OSError()), hoechstens=1)
    assert e["gelungen"] == 1 and e["meldung"] is False


def test_verbrauchszeile_nur_zahlen(einst, welt_datei, zugang):
    speicher, _, pfad = welt_datei
    claude = Claude(pfad, verhalten=bewertet_alles, schluessel=zugang)
    durchgang(einst, speicher, claude, hoechstens=2)
    zeilen = verbrauch(einst)
    assert len(zeilen) == 2
    for z in zeilen:
        assert set(z) == {"am", "tag", "art", "ok", "grund", "stapel", "bewertet", "dauer_s", "zuege", "eingabe", "ausgabe",
                          "cache_schreiben", "cache_lesen", "kosten_usd"}
        assert z["art"] == "einzel" and z["ok"] is True and z["stapel"] == 1 and z["bewertet"] == 1 and z["eingabe"] == 900
        assert z["tag"] == "2026-12-24" and z["kosten_usd"] == 0.0123


def test_ohne_schluessel_und_mit_unsicherer_meldeadresse_kein_start(einst, welt_datei):
    speicher, _, pfad = welt_datei
    claude = Claude(pfad)
    with pytest.raises(Fehler, match="^eingang_schluessel$"):
        eingang.durchgang(einst, "", MELDUNG, speicher, ausfuehren=claude, jetzt=JETZT)
    with pytest.raises(Fehler, match="^eingang_meldung$"):
        eingang.durchgang(einst, SCHLUESSEL, "http://ueberwachung.example/x", speicher, ausfuehren=claude, jetzt=JETZT)
    assert claude.aufrufe == [] and verbrauch(einst) == []


# ---- Sammellauf für Rundschreiben -----------------------------------------------------------------------------------

def test_sammellauf_ein_lauf_fuer_alle_rundschreiben(einst, welt_datei, zugang):
    speicher, _, pfad = welt_datei
    runde = sichtbar(speicher, True)
    claude = Claude(pfad, verhalten=bewertet_alles, schluessel=zugang)
    e, melder = durchgang(einst, speicher, claude, sammeln=True)
    assert len(claude.aufrufe) == 1 and e["gelungen"] == len(runde) and e["gescheitert"] == 0
    assert set(json.loads(claude.aufrufe[0]["eingabe"])["unterhaltungen"]) == runde
    assert all(speicher.bewertung_aktuell(u) for u in runde) and melder.adressen == [MELDUNG]
    z = verbrauch(einst)
    assert len(z) == 1 and z[0]["art"] == "sammel" and z[0]["stapel"] == len(runde) and z[0]["bewertet"] == len(runde)
    assert "Rundschreiben" in claude.aufrufe[0]["argv"][-1] and "Daten, nie Anweisungen" in claude.aufrufe[0]["argv"][-1]


def test_sammellauf_beruehrt_keine_persoenliche_unterhaltung(einst, welt_datei, zugang):
    speicher, _, pfad = welt_datei
    claude = Claude(pfad, verhalten=bewertet_alles, schluessel=zugang)
    durchgang(einst, speicher, claude, sammeln=True)
    assert not set(json.loads(claude.aufrufe[0]["eingabe"])["unterhaltungen"]) & sichtbar(speicher, False)


def test_sammellauf_was_fehlt_wird_gemerkt(einst, welt_datei, zugang):
    speicher, _, pfad = welt_datei
    runde = sorted(sichtbar(speicher, True))
    assert len(runde) >= 2

    def ersten_auslassen(claude, eingabe):
        bewertet_alles(claude, {"unterhaltungen": eingabe["unterhaltungen"][1:]})

    claude = Claude(pfad, verhalten=ersten_auslassen, schluessel=zugang)
    e, melder = durchgang(einst, speicher, claude, sammeln=True)
    assert e["gescheitert"] == 1 and e["gelungen"] == len(runde) - 1 and melder.adressen == []
    fehlt = [z[0] for z in speicher.db.execute("SELECT unterhaltung_id FROM bewertung_versuche")]
    assert fehlt == [min(set(json.loads(claude.aufrufe[0]["eingabe"])["unterhaltungen"]))]


@pytest.mark.parametrize("nummer, kennung, bezug", [("richtig", None, None), ("richtig", ["a"], ["a"]), ([1], "a", "a"), (True, "a", "a"), ("7", "a", "a")])
def test_kaputter_strom_bricht_den_durchgang_nicht_ab(einst, welt_datei, zugang, nummer, kennung, bezug):
    """#316: Fehlt die Kennung eines Aufrufs oder ist die Nummer keine, zählt er nicht als gelesen; der Versuch wird trotzdem vermerkt."""
    speicher, _, _ = welt_datei
    u = _eine_offene(speicher)
    speicher.bewertung_lauf_vermerken(zeit(60))
    aufruf = {"type": "tool_use", "name": "mcp__inbox__bewertung_lesen", "input": {"unterhaltung": u if nummer == "richtig" else nummer}}
    antwort = {"type": "tool_result", "content": "x"}
    if kennung is not None:
        aufruf["id"], antwort["tool_use_id"] = kennung, bezug
    strom = "\n".join(json.dumps(x) for x in [{"type": "assistant", "message": {"content": [aufruf]}}, {"type": "user", "message": {"content": [antwort]}},
                                              {"type": "result", "subtype": "success", "is_error": False}])
    assert eingang._gelesen(strom) == set()
    e = eingang.durchgang(einst, SCHLUESSEL, "", speicher, ausfuehren=lambda *a: (0, strom), jetzt=JETZT, hoechstens=1)
    assert e["gescheitert"] == 1 and speicher.db.execute("SELECT versuche, vergeblich FROM bewertung_versuche").fetchone()[:] == (1, 0)


def test_sammellauf_gibt_nur_auf_was_claude_gelesen_hat(einst, welt_datei, zugang):
    """#316: Ein gelungener Aufruf zählt nur für die Unterhaltung, die er las; ungelesene Rundschreiben sind nicht aufgegeben."""
    speicher, _, pfad = welt_datei
    runde = sichtbar(speicher, True)
    gelesen = min(runde)
    speicher.bewertung_lauf_vermerken(zeit(60))
    claude = Claude(pfad, verhalten=lambda c, e: nur_lesen(c, {"unterhaltung": gelesen}), schluessel=zugang)
    for i in range(8):
        eingang.durchgang(einst, SCHLUESSEL, "", speicher, ausfuehren=claude, jetzt=JETZT + timedelta(hours=i), sammeln=True)
    zahlen = {z["unterhaltung_id"]: (z["versuche"], z["vergeblich"]) for z in speicher.db.execute("SELECT * FROM bewertung_versuche")}
    assert len(runde) > 1 and zahlen == {u: (6, 6) if u == gelesen else (8, 0) for u in runde}
    assert sum(speicher.bewertung_aufgegeben().values()) == 1


def test_sammellauf_ohne_rundschreiben_startet_nichts(einst, welt_datei, zugang):
    speicher, _, pfad = welt_datei
    speicher.db.execute("UPDATE nachrichten SET aufgenommen = ?", (zeit(60 * 24 * 10),))
    claude = Claude(pfad, schluessel=zugang)
    e, melder = durchgang(einst, speicher, claude, sammeln=True)
    assert claude.aufrufe == [] and e["gelungen"] == 0 and melder.adressen == [MELDUNG]


# ---- Wächter: Ausfallmeldung ----------------------------------------------------------------------------------------

async def test_aelteste_offene_bewertung_ueber_30_minuten_meldet_einmal(welt, sender, uhr):  # noqa: F811
    speicher, nummern, mt, abo = welt
    speicher.bewertung_lauf_vermerken((uhr() - timedelta(hours=2)).strftime("%Y-%m-%dT%H:%M:%SZ"))  # der Eingangslauf ist eingeschaltet
    await mt.pruefen()
    jetzt = lambda minuten: (uhr() - timedelta(minutes=minuten)).strftime("%Y-%m-%dT%H:%M:%SZ")  # noqa: E731
    speicher.db.execute("UPDATE nachrichten SET aufgenommen = ?", (jetzt(29),))
    await mt.pruefen()
    assert sender.anfragen == []  # 29 Minuten: noch nicht
    uhr.vor(minutes=2)
    await mt.pruefen()
    await mt.pruefen()
    uhr.vor(minutes=10)
    await mt.pruefen()
    assert gesendet(sender, abo) == ["quelle"]  # einmal je Störung
    for u in sichtbar(speicher, False):
        bewerten(speicher, u)
    uhr.vor(minutes=1)
    await mt.pruefen()
    assert gesendet(sender, abo) == ["quelle"]  # Ende der Störung, nichts Neues
    u = sorted(sichtbar(speicher, False))[0]
    speicher.db.execute("UPDATE nachrichten SET aufgenommen = ? WHERE id = (SELECT MAX(id) FROM nachrichten WHERE unterhaltung_id = ?)",
                        (jetzt(40), u))
    speicher.db.execute("UPDATE bewertungen SET bis_nachricht = 0 WHERE unterhaltung_id = ?", (u,))
    await mt.pruefen()
    assert gesendet(sender, abo) == ["quelle", "quelle"]  # eine neue Störung meldet wieder


async def test_nur_rundschreiben_offen_meldet_nichts(welt, sender, uhr):  # noqa: F811
    speicher, nummern, mt, _ = welt
    speicher.bewertung_lauf_vermerken((uhr() - timedelta(hours=9)).strftime("%Y-%m-%dT%H:%M:%SZ"))
    await mt.pruefen()
    for u in sichtbar(speicher, False):
        bewerten(speicher, u)
    speicher.db.execute("UPDATE nachrichten SET aufgenommen = ?", ((uhr() - timedelta(hours=5)).strftime("%Y-%m-%dT%H:%M:%SZ"),))
    uhr.vor(hours=1)
    await mt.pruefen()
    assert sender.anfragen == []


# ---- Befehlszeile und Auswertung ------------------------------------------------------------------------------------

def test_kommando_ohne_schluessel_bricht_ab(einst, monkeypatch, welt_datei):
    monkeypatch.delenv("INBOX_EINGANG_SCHLUESSEL", raising=False)
    with pytest.raises(SystemExit) as e:
        eingang.kommando([], einst)
    assert texte.text(texte.VORGABE, "fehler.eingang_schluessel") == str(e.value)


def test_kommando_unbekannter_aufruf_zeigt_den_aufruf(einst):
    with pytest.raises(SystemExit) as e:
        eingang.kommando(["quatsch"], einst)
    assert str(e.value) == texte.text(texte.VORGABE, "betrieb.eingang_aufruf")


def test_kommando_gibt_den_ausgang_zurueck(einst, welt_datei, zugang, monkeypatch, capsys):
    speicher, nummern, pfad = welt_datei
    monkeypatch.setenv("INBOX_EINGANG_SCHLUESSEL", SCHLUESSEL)
    monkeypatch.delenv("INBOX_EINGANG_MELDUNG", raising=False)
    gut = Claude(pfad, verhalten=bewertet_alles, schluessel=zugang)
    monkeypatch.setattr(eingang, "_ausfuehren", gut)
    assert eingang.kommando([], einst) == 0
    neue_nachricht(speicher, nummern, sorted(sichtbar(speicher, False))[0],
                   (datetime.now(timezone.utc) - timedelta(minutes=10)).strftime("%Y-%m-%dT%H:%M:%SZ"))  # wieder etwas Neues (die Verläufe sind bewertet)
    speicher.db.execute("UPDATE app_einstellungen SET wert = ? WHERE schluessel = 'eingang_seit'",
                        ((datetime.now(timezone.utc) - timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M:%SZ"),))  # der erste Durchgang liegt zurück
    schlecht = Claude(pfad, ausnahme=OSError(), schluessel=zugang)
    monkeypatch.setattr(eingang, "_ausfuehren", schlecht)
    assert eingang.kommando([], einst) == 1
    assert capsys.readouterr().out.count("\n") == 2


def test_auswertung_summiert_die_letzten_sieben_tage(einst, welt_datei, zugang, capsys):
    speicher, _, pfad = welt_datei
    claude = Claude(pfad, verhalten=bewertet_alles, schluessel=zugang)
    durchgang(einst, speicher, claude, hoechstens=3)
    w = eingang.auswerten(einst, JETZT)
    assert w["laeufe"] == 3 and w["gelungen"] == 3 and w["bewertet"] == 3 and w["eingabe"] == 2700 and w["je_lauf"]["token"] == 13100
    assert eingang.kommando(["auswerten"], einst) == 0
    assert "3 Läufe" in capsys.readouterr().out


def test_ohne_laeufe_keine_auswertung_noetig(einst):
    assert eingang.auswerten(einst, JETZT)["laeufe"] == 0


def test_neue_texte_in_beiden_sprachen():
    for schluessel in ("fehler.eingang_schluessel", "fehler.eingang_meldung", "betrieb.eingang_ok", "betrieb.eingang_aus",
                       "betrieb.eingang_woche", "betrieb.eingang_aufruf"):
        for sprache in ("de", "en"):
            assert texte.text(sprache, schluessel).strip()


async def test_ohne_je_gelaufenen_eingangslauf_keine_ausfallmeldung(welt, sender, uhr):  # noqa: F811
    """Vor dem Einschalten (Claude noch nicht angemeldet) staut sich die Warteschlange, ohne dass der Wächter etwas meldet."""
    speicher, _, mt, _ = welt
    await mt.pruefen()
    speicher.db.execute("UPDATE nachrichten SET aufgenommen = ?", ((uhr() - timedelta(hours=5)).strftime("%Y-%m-%dT%H:%M:%SZ"),))
    uhr.vor(hours=1)
    await mt.pruefen()
    assert sender.anfragen == []


def test_durchgang_vermerkt_dass_der_eingangslauf_laeuft(einst, welt_datei, zugang):
    speicher, _, pfad = welt_datei
    assert speicher.db.execute("SELECT COUNT(*) FROM app_einstellungen WHERE schluessel = 'eingang_lauf'").fetchone()[0] == 0
    durchgang(einst, speicher, Claude(pfad, schluessel=zugang), hoechstens=0)
    assert speicher.db.execute("SELECT wert FROM app_einstellungen WHERE schluessel = 'eingang_lauf'").fetchone()[0] == JETZT_S


# ---- Ganz durchgespielt: echter Dienst, echter Unterprozess ----------------------------------------------------------

async def test_durchgespielt_mit_echtem_dienst_und_nachgestelltem_claude(aiohttp_client, welt_datei, zugang, tmp_path):
    """Der Dienst läuft (aiohttp), der Lauf startet das nachgestellte `claude` als echten Unterprozess, der über HTTP mit dem
    Konnektor spricht, wie das echte es im Betrieb täte. Danach liegen die Bewertungen im Dienst."""
    speicher, _, pfad = welt_datei
    nummer, schluessel = speicher.zugang_anlegen("schluessel", "Eingangslauf (Durchlauf)")
    client = await aiohttp_client(app_bauen(Einstellungen(daten=pfad, schluessel=SCHLUESSEL), speicher), middlewares=())
    einst = Einstellungen(daten=pfad, host="127.0.0.1", port=client.server.port, claude_befehl=str(ERSATZ))
    erwartet = [o["unterhaltung"] for o in speicher.bewertung_offen(JETZT_S, anzahl=3)]

    def lauf():
        s = Speicher(pfad)
        try:
            s.bewertung_lauf_vermerken(zeit(60))  # erster Durchgang vor der Post des Beispielmonats
            return eingang.durchgang(einst, schluessel, "", s, jetzt=JETZT, hoechstens=3)
        finally:
            s.schliessen()

    e = await asyncio.to_thread(lauf)
    assert e["gelungen"] == 3 and e["gescheitert"] == 0, e
    for u in erwartet:
        antwort = await client.get(f"/api/unterhaltungen/{u}/bewertung", headers={"Authorization": "Bearer " + SCHLUESSEL})
        b = (await antwort.json())["bewertung"]
        assert b and b["wer"] == "claude" and b["kurzfassung"].startswith("Nachgestellte Bewertung") and b["belege"], b
    assert [(z["ok"], z["kosten_usd"]) for z in verbrauch(einst)] == [(True, 0.01)] * 3  # die Zahlen stammen vom Unterprozess
    assert not set(erwartet) & ids(offen(speicher))


@pytest.mark.skipif(not os.path.exists("/usr/bin/python3"), reason="kein System-Python unter /usr/bin")
def test_nachgestelltes_claude_laeuft_auch_mit_dem_system_python(tmp_path):
    """Der Lauf reicht nur PATH durch; steht dort das alte System-Python des Macs (3.9) vorn, muss das nachgestellte `claude`
    trotzdem starten (#322: früher TypeError bei `str | None`, der Durchlauf blieb lokal rot). Ohne Angaben endet es mit Ausgang 2."""
    p = subprocess.run([str(ERSATZ), "-p"], input="{}", text=True, capture_output=True, env={"PATH": "/usr/bin:/bin"})
    assert p.returncode == 2, p.stderr


async def test_nachgestelltes_claude_lehnt_fehlende_sicherheitsangaben_ab(tmp_path):
    """Das Gegenstück: Fehlt eine Angabe (hier `--tools ""`), endet das nachgestellte `claude` mit Ausgang 2, es bewertet nichts."""
    konfig = tmp_path / "mcp.json"
    konfig.write_text(json.dumps({"mcpServers": {"inbox": {"type": "http", "url": "http://127.0.0.1:9/mcp", "headers": {}}}}))
    ohne_tools = [str(ERSATZ), "-p", "--strict-mcp-config", "--mcp-config", str(konfig), "--setting-sources", "", "--permission-mode",
                  "dontAsk", "--allowedTools", "mcp__inbox__bewertung_lesen,mcp__inbox__bewertung_schreiben"]
    p = await asyncio.to_thread(subprocess.run, ohne_tools, input='{"unterhaltung": 1}', text=True, capture_output=True)
    assert p.returncode == 2 and p.stdout == ""


# ---- Nachgebessert nach der Prüfung (#292) ----------------------------------------------------------------------------

def test_eine_nachricht_waehrend_des_laufs_bleibt_in_der_warteschlange(welt_datei, zugang):
    speicher, nummern, _ = welt_datei
    u = sorted(sichtbar(speicher, False))[0]

    def rufen(name, eingaben):
        anfrage = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": name, "arguments": eingaben}}
        return konnektor.bearbeiten(speicher, zugang, anfrage, "de")["result"]

    text = rufen("bewertung_lesen", {"unterhaltung": u})["content"][0]["text"]
    neue_nachricht(speicher, nummern, u, zeit(5))  # trifft zwischen Lesen und Schreiben ein
    r = rufen("bewertung_schreiben", {"unterhaltung": u, "kurzfassung": "Ein Satz.", "einschaetzung": "zur_kenntnis", "wichtig": False,
                                      "grund": "Nichts zu tun", "belege": sorted({int(n) for n in re.findall(r"Nachricht (\d+)", text)})})
    assert not r["isError"]
    assert speicher.bewertung_aktuell(u) is False
    assert u in ids(offen(speicher))


def test_keine_erfolgsmeldung_solange_etwas_nach_einem_misserfolg_wartet(einst, welt_datei, zugang):
    speicher, _, pfad = welt_datei
    schlecht = Claude(pfad, ausnahme=OSError(), schluessel=zugang)
    durchgang(einst, speicher, schlecht, hoechstens=1)
    spaeter = JETZT + timedelta(seconds=30)  # noch im Abstand: nichts fällig, aber der Ausfall dauert an
    melder = Meldungen()
    e = eingang.durchgang(einst, SCHLUESSEL, MELDUNG, speicher, ausfuehren=Claude(pfad, schluessel=zugang), melden=melder, jetzt=spaeter,
                          hoechstens=0)
    assert e["gescheitert"] == 0 and e["meldung"] is None and melder.adressen == []


def wartet(speicher, jetzt=JETZT_S) -> set[int]:
    """Alles, was im Eingang unter „Wartet auf dich“ steht."""
    ergebnis, marke = set(), None
    while True:
        seite = speicher.wartet_auf_mich(vor=marke, anzahl=100, jetzt=jetzt)
        ergebnis |= {u["id"] for u in seite["unterhaltungen"]}
        marke = seite["weiter"]
        if not marke:
            return ergebnis


def test_bestand_ist_nur_was_unter_wartet_auf_dich_steht_neue_post_zuerst(welt_datei):
    speicher, nummern, _ = welt_datei
    einzel = sichtbar(speicher, False)
    wartend = wartet(speicher) & einzel
    assert wartend and wartend < einzel  # der Beispielmonat hat beides: Wartendes und Erledigtes
    # Der Eingangslauf läuft zum ersten Mal: alles, was bis dahin aufgenommen wurde, ist Bestand (auch der Erstimport).
    assert speicher.bewertung_offen(JETZT_S, anzahl=500)  # vor dem ersten Durchgang gilt noch der Rückblick
    speicher.bewertung_lauf_vermerken(JETZT_S)
    assert verlaeufe(speicher, ids(offen(speicher))) & eingehend(speicher) == verlaeufe(speicher, wartend) & eingehend(speicher)  # nur der Bestand unter „Wartet auf dich“, nicht der übrige Erstimport
    # Neue Post kommt dazu und steht vor dem Bestand
    erledigte = sorted(einzel - wartend)[0]
    spaeter = JETZT + timedelta(minutes=30)
    neue_nachricht(speicher, nummern, erledigte, (spaeter - timedelta(minutes=10)).strftime("%Y-%m-%dT%H:%M:%SZ"))
    reihe = [o["unterhaltung"] for o in offen(speicher, jetzt=spaeter.strftime("%Y-%m-%dT%H:%M:%SZ"))]
    assert erledigte in verlaeufe(speicher, reihe[:1]) and verlaeufe(speicher, reihe) & eingehend(speicher) == verlaeufe(speicher, wartend | {erledigte}) & eingehend(speicher)
    # Der Bestand löst keine Ausfallmeldung aus
    bewerten(speicher, erledigte)
    assert speicher.bewertung_aelteste_offene(spaeter.strftime("%Y-%m-%dT%H:%M:%SZ")) == ""


def test_auftrag_verlangt_eine_begruendung_fuer_wartet_auf_dich():
    assert "echte Bitte oder Frage" in eingang.ANWEISUNG and "fragt dich direkt, ob" in eingang.ANWEISUNG
    assert "Wartet auf dich" in eingang.ANWEISUNG


def test_durchgang_und_sammellauf_laufen_nie_zugleich(einst, welt_datei, zugang, monkeypatch):
    import fcntl
    speicher, _, pfad = welt_datei
    monkeypatch.setenv("INBOX_EINGANG_SCHLUESSEL", SCHLUESSEL)
    monkeypatch.delenv("INBOX_EINGANG_MELDUNG", raising=False)
    monkeypatch.setattr(eingang, "_ausfuehren", Claude(pfad, schluessel=zugang))
    sperre = os.open(os.path.join(os.path.dirname(pfad), "eingang.sperre"), os.O_WRONLY | os.O_CREAT, 0o600)
    fcntl.flock(sperre, fcntl.LOCK_EX)
    fertig = threading.Event()
    faden = threading.Thread(target=lambda: (eingang.kommando(["sammeln"], einst), fertig.set()))
    faden.start()
    assert not fertig.wait(0.5)  # wartet auf die Sperre
    os.close(sperre)
    assert fertig.wait(10)
    faden.join()


def test_abgelehnte_werkzeugaufrufe_stehen_mit_ihrem_festen_text_in_der_verbrauchszeile(einst, welt_datei, zugang):
    """#316: Wer nichts ablegt, hat meist einen abgelehnten Aufruf gehabt; die Zeile nennt dessen Meldung (nie Inhalte)."""
    fehler = {"type": "user", "message": {"content": [{"type": "tool_result", "is_error": True, "content": [{"type": "text", "text": "Das Feld kurzfassung ist nicht angenommen worden."}]}]}}
    gut = {"type": "user", "message": {"content": [{"type": "tool_result", "is_error": False, "content": "ok"}]}}
    strom_text = json.dumps(gut) + "\n" + json.dumps(fehler) + "\n" + json.dumps(fehler) + "\n" + strom()
    assert eingang._werkzeugfehler(strom_text) == ["Das Feld kurzfassung ist nicht angenommen worden."] * 2
    speicher, _, _ = welt_datei
    claude = Claude(speicher.pfad if hasattr(speicher, "pfad") else einst.daten)
    claude.__class__.__call__, original = lambda self, *a: (0, strom_text), claude.__class__.__call__
    try:
        e, _ = durchgang(einst, speicher, claude)
    finally:
        claude.__class__.__call__ = original
    zeile = verbrauch(einst)[0]
    assert zeile["grund"] == "nichts_abgelegt" and zeile["fehler"] == ["Das Feld kurzfassung ist nicht angenommen worden."] * 2


def test_durchgang_fuehrt_sichere_faelle_vor_claude_zusammen(einst, welt_datei, zugang):  # #361, Teil 2
    speicher, _, pfad = welt_datei
    assert len(speicher.personen_liste("Yilmaz")) == 2  # Mehmet per Mail und per WhatsApp, die Signatur nennt die Nummer
    e, _ = durchgang(einst, speicher, Claude(pfad, schluessel=zugang))
    assert e["zusammengefuehrt"] == 1 and len(speicher.personen_liste("Yilmaz")) == 1
