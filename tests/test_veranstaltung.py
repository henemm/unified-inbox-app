"""#700: „Vom Gründerabend am 17. Nov.?“ an der Person (Entwurf C, Regel b vom 29.12.2026). Alle Daten erfunden.

Vorschlag nur, wenn nach einer Veranstaltung des gewählten Kalenders auffällig viele LinkedIn-Verbindungen kamen (mindestens 5 in
0–3 Tagen, mindestens das Dreifache der Erwartung) und die Anfrage dieser Person am Tag der Veranstaltung oder danach kam.
"""
import pytest

from inbox.regeln import Fehler
from inbox.speicher import Speicher
from test_linkedin_abgleich import kontakte, li_chat, person_von

TAG = "2026-11-17"
SVENJA = ("Svenja Thal", "svenja-thal-erfunden")
VORHER = ("Bruno Vorab", "bruno-vorab-erfunden")
ALT = ("Olga Ohnetag", "olga-ohnetag-erfunden")
FUELLER = [(f"Füll Person {i}", f"fuell-{i}-erfunden", "2026-11-1" + "8899"[i % 4]) for i in range(4)]


def neu(woerter=("gründerabend", "pitch"), ausschluss=("call",), kalender=("dienst",)) -> Speicher:
    return Speicher(":memory:", veranstaltung_woerter=woerter, veranstaltung_ausschluss=ausschluss, veranstaltung_kalender=kalender)


def welt(s: Speicher, titel="Gründerabend", kalender="dienst", folge="", abgesagt=False, fueller=FUELLER, anfrage="2026-11-18"):
    """Ein Kalender mit einer Veranstaltung am 17.11., LinkedIn mit Svenja (Anfrage danach), Bruno (Anfrage vorher), Olga (ohne Tag)
    und Füllkontakten. Antwort: (Speicher, Termin, {Name: Person})."""
    k = s.konto_anlegen({"kanal": "kalender", "kurzname": kalender, "bezeichnung": "Kalender"})["id"]
    termin = s.termin_aufnehmen(k, {"kennung": "ga", "folge": folge, "titel": titel, "beginn": TAG + "T18:00:00Z",
                                    "ende": TAG + "T21:00:00Z", "abgesagt": abgesagt})["id"]
    li = s.konto_anlegen({"kanal": "linkedin", "kurzname": "linkedin", "bezeichnung": "LinkedIn"})["id"]
    for name, profil in (SVENJA, VORHER, ALT):
        li_chat(s, li, profil, name, zeit="2026-11-20T10:00:00Z")
    kontakte(s, li, (*SVENJA, "2026-11-19"), (*VORHER, "2026-11-18"), (*ALT, "2026-11-18"), *fueller)
    s.linkedin_einladungen_aufnehmen(li, {SVENJA[1]: ("person", anfrage, ""), VORHER[1]: ("person", "2026-11-09", "")})
    return termin, {n: person_von(s, p)["id"] for n, p in (SVENJA, VORHER, ALT)}


def frage(s, pid):
    return s.person(pid)["veranstaltung"]


def test_frage_nur_bei_anfrage_nach_der_veranstaltung():
    s = neu()
    termin, p = welt(s)
    assert frage(s, p["Svenja Thal"]) == {"termin": termin, "titel": "Gründerabend", "tag": TAG, "abstand": 1}
    assert frage(s, p["Bruno Vorab"]) is None  # hatte schon vorher angefragt
    assert frage(s, p["Olga Ohnetag"]) is None  # Tag der Anfrage unbekannt
    assert "veranstaltung" not in s.person(p["Svenja Thal"], fuer_claude=True)


def test_anfrage_am_selben_tag_zaehlt():
    s = neu()
    termin, p = welt(s, anfrage=TAG)
    assert frage(s, p["Svenja Thal"])["abstand"] == 0


def test_ohne_haeufung_keine_frage():
    s = neu()
    _, p = welt(s, fueller=FUELLER[:1])  # nur 4 Verbindungen in den Tagen danach
    assert frage(s, p["Svenja Thal"]) is None


def test_haeufung_muss_dreimal_ueber_der_erwartung_liegen():
    s = neu()
    umfeld = [(f"Umfeld {i}", f"umfeld-{i}-erfunden", f"2026-10-{10 + i:02d}") for i in range(15)]  # 15 in 60 Tagen: 1 je 4 Tage
    _, p = welt(s, fueller=FUELLER + umfeld)
    assert frage(s, p["Svenja Thal"]) is not None  # 7 Verbindungen, erwartet 1
    s2 = neu()
    umfeld = [(f"Umfeld {i}", f"umfeld-{i}-erfunden", f"2026-1{i % 2}-{10 + i // 2:02d}") for i in range(40)]  # 40 in 60 Tagen
    _, p = welt(s2, fueller=FUELLER + umfeld)
    assert frage(s2, p["Svenja Thal"]) is None


@pytest.mark.parametrize("abweichung", [{"titel": "Gründerabend Call"}, {"titel": "Teamrunde"}, {"kalender": "privat"},
                                        {"folge": "2026-11-17T18:00:00Z"}, {"abgesagt": True}])
def test_nur_passende_veranstaltungen(abweichung):
    s = neu()
    _, p = welt(s, **abweichung)
    assert frage(s, p["Svenja Thal"]) is None


def test_ohne_stichwoerter_abgeschaltet():
    s = neu(woerter=())
    _, p = welt(s)
    assert frage(s, p["Svenja Thal"]) is None


def test_ohne_kalenderwahl_zaehlen_alle_kalender():
    s = neu(kalender=())
    _, p = welt(s, kalender="privat")
    assert frage(s, p["Svenja Thal"]) is not None


def test_nein_kommt_nicht_wieder_und_rueckgaengig_stellt_her():
    s = neu()
    termin, p = welt(s)
    pid = p["Svenja Thal"]
    vorher = s.person(pid)
    s.veranstaltung_ablehnen(pid, termin)
    assert frage(s, pid) is None
    s.veranstaltung_ablehnen_zuruecknehmen(pid, termin)
    assert s.person(pid) == vorher
    with pytest.raises(Fehler):
        s.veranstaltung_ablehnen(pid, termin + 99)
    with pytest.raises(Fehler):
        s.veranstaltung_ablehnen(pid, termin, wer="claude")


def test_ja_traegt_woher_ein_und_rueckgaengig_stellt_den_vorigen_stand_her():
    s = neu()
    _, p = welt(s)
    pid = p["Svenja Thal"]
    vorher = s.person(pid)
    s.woher_setzen(pid, "Gründerabend, 17.11.2026")
    nachher = s.person(pid)
    assert nachher["woher"]["text"] == "Gründerabend, 17.11.2026" and nachher["veranstaltung"] is None
    s.woher_setzen(pid, "")
    assert s.person(pid) == vorher
