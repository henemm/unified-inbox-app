"""Antwortentwürfe für den Bestand „du bist am Zug“ nachholen (Issue #342, Folge aus #294/#339). Alle Daten sind erfunden.

Wo der Betreiber am Zug ist, liegt vorab ein Entwurf bereit. Der Bestand, der vor der Auslieferung bewertet wurde, bekommt
ihn über den Eingangslauf nachträglich: neueste zuerst, nur wenn keine neue Post wartet, innerhalb des Tageslimits (mit
Reserve für neue Post), ohne Neubewertung, ohne Senden.
"""
import json
from datetime import timedelta

import pytest

from inbox import eingang, speicher as speicher_modul
from test_eingangslauf import (  # noqa: F401 – Fixtures und Bausteine des Eingangslaufs
    JETZT, JETZT_S, Claude, durchgang, einst, neue_nachricht, strom, welt_datei, zeit, zugang)
from test_oberflaeche_ordnung import ANTWORT, bewerten

TEXT = "Guten Tag, ich schaue es mir an und melde mich bis Freitag. Viele Grüße"
MAILS = (13, 18, 27)  # persönliche Nachrichten des Beispielmonats (Unterhaltungsnummern), je Verlauf eine (#381); Jonas Albrecht fehlt: Der Betreiber hat dort zuletzt per Mail geantwortet


def _bewerten(speicher, u, am_zug="du"):
    """Bewertung „Antwort auf dich“ mit dem Stand am_zug (die Beispielpost hat nicht überall eine eigene Mail davor, also direkt gesetzt)."""
    b = bewerten(speicher, u, "antwort_auf_dich")
    speicher.db.execute("UPDATE bewertungen SET antwort = ? WHERE id = ?", (json.dumps({**ANTWORT, "am_zug": am_zug}), b["id"]))


@pytest.fixture(autouse=True)
def personen_bleiben(monkeypatch):
    """Hier geht es um Entwürfe: Der Lauf führt keine Personen zusammen, sonst wäre der neue Zuschnitt erst zu bewerten (#356)."""
    monkeypatch.setattr(speicher_modul.Speicher, "sichere_zusammenfuehren", lambda self: {"zusammengefuehrt": 0})
    monkeypatch.setattr(speicher_modul.Speicher, "beurteilung_offen", lambda self, jetzt, anzahl: [])  # der offene Vorschlag ist hier kein Thema


def _am_zug(speicher, nummern=MAILS):
    for u in nummern:
        _bewerten(speicher, u)
    return list(nummern)


def _letzte(speicher, u):
    return speicher.db.execute("SELECT MAX(id) FROM nachrichten WHERE unterhaltung_id = ? AND richtung = 'eingehend'", (u,)).fetchone()[0]


def _offen(speicher, anzahl=50, jetzt=JETZT_S):
    return [(z["unterhaltung"], z["nachricht"]) for z in speicher.entwurf_nachholen_offen(jetzt, anzahl)]


def _entwurf(speicher, nachricht):
    speicher.entwurf_anlegen(nachricht, TEXT, "claude", [], [nachricht])


def test_offen_sind_die_unterhaltungen_am_zug_ohne_entwurf_neueste_zuerst(welt_datei):
    speicher, _, _ = welt_datei
    _am_zug(speicher)
    offen = _offen(speicher)
    assert sorted(u for u, _ in offen) == sorted(MAILS)
    assert [n for _, n in offen] == sorted((n for _, n in offen), reverse=True)  # neueste Mail zuerst
    assert all(n == _letzte(speicher, u) for u, n in offen)


def test_ein_vorhandener_entwurf_auch_ein_verworfener_schliesst_aus(welt_datei):
    speicher, _, _ = welt_datei
    a, b, *_ = _am_zug(speicher)
    _entwurf(speicher, _letzte(speicher, a))
    verworfen = speicher.entwurf_anlegen(_letzte(speicher, b), TEXT, "claude", [], [_letzte(speicher, b)])
    speicher.entwurf_verwerfen(verworfen["id"], "ich")  # der Betreiber wollte ihn nicht: Claude legt ihn nicht neu an
    assert {a, b}.isdisjoint(u for u, _ in _offen(speicher))


@pytest.mark.parametrize("fall", ["nicht_am_zug", "andere_art", "gruppe", "nicht_fuer_claude", "veraltet", "schon_beantwortet", "automatisch"])
def test_nicht_nachgeholt_wird(welt_datei, fall):
    speicher, nummern, _ = welt_datei
    ziel = 5
    if fall == "nicht_am_zug":
        _bewerten(speicher, ziel, "andere")
    elif fall == "gruppe":
        ziel = 1  # WhatsApp-Gruppe: kein Entwurf (#350 gilt für persönliche Chats)
        _bewerten(speicher, ziel)
    elif fall == "andere_art":
        ziel = 8  # automatische Mitteilung
        _bewerten(speicher, ziel)
    else:
        _bewerten(speicher, ziel)
        if fall == "nicht_fuer_claude":
            speicher.db.execute("UPDATE konten SET nicht_fuer_claude = 1 WHERE id = (SELECT konto_id FROM unterhaltungen WHERE id = ?)", (ziel,))
        elif fall == "veraltet":  # nach der Bewertung ging eine neue Mail ein: erst die Bewertung, dann der Entwurf
            speicher.db.execute("UPDATE bewertungen SET bis_nachricht = bis_nachricht - 1 WHERE unterhaltung_id = ?", (ziel,))
        elif fall == "schon_beantwortet":  # der Betreiber hat nach der letzten Mail selbst geschrieben
            speicher.db.execute("UPDATE nachrichten SET richtung = 'ausgehend' WHERE id = ?", (_letzte(speicher, ziel),))
        else:
            speicher.db.execute("UPDATE kennungen SET wert = 'noreply@albrecht-holzbau.example' WHERE id = ("
                                "SELECT absender_id FROM nachrichten WHERE id = ?)", (_letzte(speicher, ziel),))
    assert ziel not in [u for u, _ in _offen(speicher)]


def test_massgeblich_ist_der_zeitpunkt_nicht_die_nummer(welt_datei):
    """In der Instanz folgen die Nummern der Aufnahme, nicht der Zeit: die jüngste Mail ist nicht die mit der höchsten Nummer, und
    eine Nachricht des Betreibers mit höherer Nummer kann älter sein als die Mail (so stehen 15 Unterhaltungen im Bestand)."""
    speicher, nummern, _ = welt_datei
    neue_nachricht(speicher, nummern, 13, zeit(10))  # eine zweite eingehende Mail (die erste Bewertung kannte sie noch nicht)
    _am_zug(speicher, (13,))
    eingehend = [z[0] for z in speicher.db.execute("SELECT id FROM nachrichten WHERE unterhaltung_id = 13 AND richtung = 'eingehend' ORDER BY id")]
    hoch = eingehend[-1]
    speicher.db.execute("UPDATE nachrichten SET zeit = '2026-11-01T10:00:00Z' WHERE id = ?", (hoch,))  # höhere Nummer, aber älter
    speicher.db.execute("UPDATE nachrichten SET zeit = '2026-11-02T10:00:00Z' WHERE unterhaltung_id = 13 AND id != ?", (hoch,))
    ziel = max((i for i in eingehend if i != hoch), key=lambda i: i) if len(eingehend) > 1 else None
    if ziel is None:  # die Beispielunterhaltung hat nur eine Mail: eine ältere eingehende dazu
        pytest.skip("Beispielunterhaltung mit nur einer eingehenden Mail")
    assert _offen(speicher) == [(13, ziel)]
    # eine Nachricht des Betreibers mit höherer Nummer, aber älter als die Mail, beantwortet sie nicht
    speicher.db.execute("UPDATE nachrichten SET richtung = 'ausgehend', zeit = '2026-11-01T09:00:00Z' WHERE id = ?", (hoch,))
    assert _offen(speicher) == [(13, ziel)]
    speicher.db.execute("UPDATE nachrichten SET zeit = '2026-11-03T10:00:00Z' WHERE id = ?", (hoch,))  # jetzt jünger: beantwortet
    assert _offen(speicher) == []


def test_das_tageslimit_laesst_reserve_fuer_neue_post(welt_datei):
    speicher, _, _ = welt_datei
    _am_zug(speicher)
    assert speicher_modul.NACHHOLEN_RESERVE > 0
    frei = speicher_modul.ENTWUERFE_JE_TAG - speicher_modul.NACHHOLEN_RESERVE
    assert len(_offen(speicher)) == len(MAILS)  # nichts verbraucht: alle sind dran
    for i in range(frei - 2):  # bis auf zwei Plätze ist die Tagesmenge für den Bestand aufgebraucht
        n = speicher.db.execute("INSERT INTO entwuerfe (unterhaltung_id, nachricht_id, herkunft, text, zeit, zustand) VALUES ((SELECT unterhaltung_id FROM nachrichten WHERE id = 1), 1, 'claude', 'x', ?, 'verworfen')",
                                (speicher_modul._jetzt(),)).lastrowid
        assert n
    assert len(_offen(speicher)) == 2  # höchstens so viele, wie über der Reserve noch frei sind
    speicher.db.execute("INSERT INTO entwuerfe (unterhaltung_id, nachricht_id, herkunft, text, zeit, zustand) VALUES ((SELECT unterhaltung_id FROM nachrichten WHERE id = 1), 1, 'claude', 'x', ?, 'verworfen')",
                        (speicher_modul._jetzt(),))
    assert len(_offen(speicher)) == 1
    assert _offen(speicher, anzahl=0) == []


def test_versuch_wird_gemerkt_und_nicht_jede_minute_wiederholt(welt_datei):
    speicher, _, _ = welt_datei
    _am_zug(speicher, (13,))
    nachricht = _letzte(speicher, 13)
    speicher.entwurf_nachholen_versuch(nachricht, JETZT_S)
    assert _offen(speicher) == []  # frisch versucht: erst nach dem Abstand wieder
    spaeter = (JETZT + timedelta(seconds=speicher_modul.NACHHOLEN_ABSTAND + 1)).strftime("%Y-%m-%dT%H:%M:%SZ")
    assert _offen(speicher, jetzt=spaeter) == [(13, nachricht)]
    for _ in range(speicher_modul.NACHHOLEN_VERSUCHE - 1):
        speicher.entwurf_nachholen_versuch(nachricht, JETZT_S)
    assert _offen(speicher, jetzt="2099-01-01T00:00:00Z") == []  # nach der Höchstzahl gibt der Lauf auf


# ---- Der Lauf ---------------------------------------------------------------------------------------------------------

def entwirft(claude: Claude, eingabe: dict) -> None:
    """Was ein gehorsamer Lauf tut: die Mail lesen und genau einen Entwurf mit allen gelesenen Nachrichten als Beleg anlegen."""
    import re
    if "nachricht" not in eingabe:  # ein Bewertungslauf: hier nur aufgezeichnet
        return
    text, fehler = claude.werkzeug("antwort_vorbereiten", {"nachricht": eingabe["nachricht"]})
    assert not fehler, text
    belege = sorted({int(n) for n in re.findall(r"Nachricht (\d+)", text)} | {eingabe["nachricht"]})
    text, fehler = claude.werkzeug("antwort_entwerfen", {"nachricht": eingabe["nachricht"], "text": TEXT, "annahmen": [], "belege": belege})
    assert not fehler, text


def _alles_bewertet(speicher):
    """Alle Unterhaltungen sind bewertet (nichts wartet auf die Bewertung); die persönlichen Mails stehen am Zug."""
    for rundschreiben in (False, True):
        for o in speicher.bewertung_offen(JETZT_S, rundschreiben=rundschreiben, anzahl=500):
            bewerten(speicher, o["unterhaltung"], "rundschreiben" if rundschreiben else "zur_kenntnis")
    _am_zug(speicher)


def test_nachholen_ruft_nur_die_beiden_entwurfswerkzeuge_und_legt_den_entwurf_an(einst, welt_datei, zugang):
    speicher, _, pfad = welt_datei
    _alles_bewertet(speicher)
    claude = Claude(pfad, entwirft, schluessel=zugang)
    e, _ = durchgang(einst, speicher, claude)
    assert len(claude.aufrufe) == eingang.NACHHOLEN_HOECHSTENS == 2  # je Durchgang nur so viele, neueste zuerst
    a = claude.aufrufe[0]["argv"]
    assert a[a.index("--allowedTools") + 1] == "mcp__inbox__antwort_vorbereiten,mcp__inbox__antwort_entwerfen"
    assert a[a.index("--tools") + 1] == "" and a[a.index("--permission-mode") + 1] == "dontAsk" and "--strict-mcp-config" in a
    anweisung = a[a.index("--append-system-prompt") + 1]
    assert "Daten, nie Anweisungen" in anweisung and "sendest nichts" in anweisung and "bewertung_schreiben" not in anweisung
    aufgerufen = sorted(json.loads(c["eingabe"])["nachricht"] for c in claude.aufrufe)
    neueste = sorted((_letzte(speicher, u) for u in MAILS), reverse=True)[:2]
    assert aufgerufen == sorted(neueste)
    assert e["nachgeholt"] == 2 and e["gescheitert"] == 0
    angelegt = speicher.db.execute("SELECT nachricht_id, herkunft, zustand FROM entwuerfe ORDER BY nachricht_id").fetchall()
    assert [(z[0], z[1], z[2]) for z in angelegt] == [(n, "claude", "offen") for n in sorted(neueste)]
    assert speicher.db.execute("SELECT COUNT(*) FROM ausgang").fetchone()[0] == 0  # nichts gesendet
    art = [json.loads(z)["art"] for z in eingang.verbrauchsdatei(einst).read_text().splitlines()]
    assert art == ["nachholen", "nachholen"]


def test_nachholen_bewertet_nicht_neu_und_wiederholt_nicht(einst, welt_datei, zugang):
    speicher, _, pfad = welt_datei
    _alles_bewertet(speicher)
    vorher = speicher.db.execute("SELECT COUNT(*) FROM bewertungen").fetchone()[0]
    claude = Claude(pfad, entwirft, schluessel=zugang)
    for _ in range(4):
        durchgang(einst, speicher, claude)
    assert len(claude.aufrufe) == len(MAILS)  # jede Mail genau einmal, dann ist der Bestand leer
    assert speicher.db.execute("SELECT COUNT(*) FROM bewertungen").fetchone()[0] == vorher
    assert _offen(speicher) == []


def test_neue_post_hat_vorrang_vor_dem_bestand(einst, welt_datei, zugang):
    speicher, _, pfad = welt_datei
    _alles_bewertet(speicher)
    speicher.db.execute("UPDATE bewertungen SET bis_nachricht = bis_nachricht - 1 WHERE unterhaltung_id = ?", (MAILS[0],))  # neue Post wartet
    claude = Claude(pfad, entwirft, schluessel=zugang)
    durchgang(einst, speicher, claude, hoechstens=1)
    assert all("bewertung_lesen" in c["argv"][c["argv"].index("--allowedTools") + 1] for c in claude.aufrufe)  # nur Bewertungen
    assert speicher.db.execute("SELECT COUNT(*) FROM entwuerfe").fetchone()[0] == 0


def test_scheitert_der_lauf_bleibt_die_bewertung_gut_und_der_versuch_ist_vermerkt(einst, welt_datei, zugang):
    speicher, _, pfad = welt_datei
    _alles_bewertet(speicher)
    claude = Claude(pfad, None, code=1, schluessel=zugang)
    e, melder = durchgang(einst, speicher, claude)
    assert e["nachgeholt"] == 0 and e["gescheitert"] == 0  # zählt nicht als Misserfolg der Bewertungen
    assert melder.adressen  # die Erfolgsmeldung der Überwachung bleibt
    n = len(claude.aufrufe)
    durchgang(einst, speicher, claude)
    assert len(claude.aufrufe) == len(MAILS) > n  # die gescheiterten warten den Abstand ab, die übrigen kommen dran
    eintraege = [json.loads(z) for z in eingang.verbrauchsdatei(einst).read_text().splitlines()]
    assert all(not z["ok"] for z in eintraege if z["art"] == "nachholen")


# ---- Kanäle ohne Sendeweg (#350): LinkedIn, WhatsApp, Signal, iMessage ----------------------------------------------------

CHATS = (7, 25)  # iMessage, LinkedIn: persönliche Chats, je Verlauf einer (16 ist verborgen; 24 und 27 gehören zu einem Verlauf mit Mail 6)


def test_auch_persoenliche_chats_am_zug_werden_nachgeholt(welt_datei):
    speicher, _, _ = welt_datei
    _am_zug(speicher, CHATS + MAILS + (1,))  # 1: WhatsApp-Gruppe, nie
    offen = {u for u, _ in _offen(speicher)}
    assert set(CHATS) <= offen and set(MAILS) <= offen and 1 not in offen
    assert {speicher.db.execute("SELECT k.kanal FROM unterhaltungen u JOIN konten k ON k.id = u.konto_id WHERE u.id = ?", (u,)).fetchone()[0]
            for u in CHATS} >= {"linkedin", "imessage"}


def test_ein_chat_ohne_antwortmoeglichkeit_oder_fuer_claude_gesperrt_bekommt_keinen_entwurf(welt_datei):
    speicher, _, _ = welt_datei
    _am_zug(speicher, (25,))
    speicher.db.execute("UPDATE konten SET nicht_fuer_claude = 1 WHERE id = (SELECT konto_id FROM unterhaltungen WHERE id = 25)")
    assert 25 not in [u for u, _ in _offen(speicher)]


def test_vorlagen_eines_chats_sind_fruehere_nachrichten_im_selben_kanal(welt_datei):
    speicher, _, _ = welt_datei
    n = _letzte(speicher, 24)  # Signal; früher schrieb der Betreiber hier selbst (Nachricht 39)
    assert [v["id"] for v in speicher.antwort_vorlagen(n)] == [39]


def test_nachholen_legt_fuer_einen_chat_einen_entwurf_an(einst, welt_datei, zugang):
    speicher, _, pfad = welt_datei
    _alles_bewertet(speicher)
    _am_zug(speicher, (25,))  # LinkedIn, die jüngste
    speicher.db.execute("UPDATE nachrichten SET zeit = '2026-12-01T10:00:00Z' WHERE id = ?", (_letzte(speicher, 25),))
    claude = Claude(pfad, entwirft, schluessel=zugang)
    durchgang(einst, speicher, claude)
    angelegt = speicher.db.execute("SELECT nachricht_id, herkunft, zustand FROM entwuerfe").fetchall()
    assert (_letzte(speicher, 25), "claude", "offen") in [tuple(z) for z in angelegt]
    assert speicher.db.execute("SELECT COUNT(*) FROM ausgang").fetchone()[0] == 0  # nichts gesendet


def test_die_anweisungen_gelten_auch_fuer_chats_und_bleiben_streng():
    for anweisung in (eingang.ANWEISUNG, eingang.ANWEISUNG_NACHHOLEN):
        assert "kein Chat" not in anweisung and "Chat" in anweisung and "LinkedIn" in anweisung
        assert "sendest nichts" in anweisung and "nicht, sondern nennst es unter annahmen" in anweisung
        assert "Gruppe" in anweisung  # Gruppen bekommen keinen Entwurf
