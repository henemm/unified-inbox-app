"""Leistung der Abrufe (#450): Messwerkzeug und Grenzen, die eine Verschlechterung melden. Alle Daten sind erfunden.

Gemessen wird die Zahl der Datenbankabfragen, nicht die Zeit: Sie hängt nicht vom Rechner ab und wächst mit, wenn ein Abruf
wieder je Zeile nachfragt. Die Zeiten an einer Kopie der Instanz stehen in den Issues (#450 und Unterpunkte).
"""
import asyncio

import pytest

from inbox import messung
from inbox.speicher import Speicher
from beispiel import anlegen

ICH = {"art": "mail", "wert": "robin@keller.example", "name": "Robin Keller"}
JONAS = {"art": "mail", "wert": "jonas.beispiel@beispiel.de", "name": "Jonas Beispiel"}
TAG = "2027-01-07"


class Welt:
    """Ein Postfach und ein Kalender mit eigener Adresse (wie in test_woher_termin.py)."""

    def __init__(self, s):
        self.s, self.nr = s, 0
        self.post = s.konto_anlegen({"kanal": "mail", "kurzname": "mail-a", "bezeichnung": "Mail A"})["id"]
        self.kalender = s.konto_anlegen({"kanal": "kalender", "kurzname": "kal-a", "bezeichnung": "Kalender A"})["id"]
        s.eigene_kennung_anlegen(ICH)

    def mail(self, unterhaltung, von, an, zeit):
        self.nr += 1
        return self.s.rohnachricht_aufnehmen(self.post, {
            "kennung": f"<m{self.nr}@beispiel.de>", "unterhaltung": {"kennung": unterhaltung, "titel": "Hoffest", "art": "direkt"},
            "zeit": zeit, "von": von, "an": an, "betreff": "Hoffest", "text": "Bis bald."})["nachricht"]

    def termin(self, kennung, beginn, teilnehmer):
        ergebnis = self.s.termin_aufnehmen(self.kalender, {"kennung": kennung + "@kalender.beispiel.de", "titel": "Termin " + kennung,
                                                           "beginn": beginn, "ende": beginn[:11] + "23:00:00Z", "teilnehmer": teilnehmer})
        assert ergebnis["aufgenommen"]
        return ergebnis["termin"]

    def person(self, wert):
        return next(p["id"] for p in self.s.personen() if any(k["wert"] == wert for k in p["kennungen"]))


@pytest.fixture
def welt(speicher):
    return Welt(speicher)


def test_messung_misst_jeden_weg_der_web_app(tmp_path):
    """Das Messwerkzeug (`python -m inbox messen`) ruft auf einer Kopie jeden Weg ab; alle antworten, jeder Lauf hat Zahlen."""
    datei = str(tmp_path / "kopie.sqlite")
    s = Speicher(datei)
    anlegen(s)
    s.schliessen()
    ergebnis = asyncio.run(messung.messen(datei))
    namen = [z["weg"] for z in ergebnis]
    for weg in ("inbox: bereiche", "suche: alles", "inbox: ueberblick", "vorgaenge", "person", "termin", "unterhaltung", "vorrat (Nebenfaden)"):
        assert weg in namen
    for z in ergebnis:
        for lauf in ("kalt", "warm", "neu"):
            status, dauer, abfragen, block = z[lauf]
            assert status == 200, z["weg"]
            assert dauer >= 0 and abfragen >= 0 and block >= 0
    tabelle = messung.tabelle(ergebnis)
    assert tabelle.splitlines()[0].startswith("Weg") and len(tabelle.splitlines()) == len(ergebnis) + 1


def test_termine_fragen_den_ersten_kontakt_der_teilnehmer_nicht_ab(welt, monkeypatch):
    """#459: Termine zeigen von den Teilnehmern nur den Woher-Text; den ersten Kontakt (`_kontakt_nachricht`, teuer) brauchen sie
    nicht. Früher fragte jeder Termin ihn je Teilnehmer ab, die Suche „alles“ an der Instanz brauchte dadurch 7,8 s."""
    mail = welt.mail("d-jonas", JONAS, [ICH], "2026-11-03T09:00:00Z")
    for i in range(5):
        welt.termin(f"t{i}", f"{TAG}T0{i}:00:00Z", [ICH, JONAS])
    welt.s.woher_schreiben(welt.person(JONAS["wert"]), "Kennt ihr euch vom Hoffest.", [mail])
    aufrufe = []
    echt = Speicher._kontakt_nachricht
    monkeypatch.setattr(Speicher, "_kontakt_nachricht", lambda self, *a, **k: aufrufe.append(1) or echt(self, *a, **k))
    termine = welt.s.termine(von=TAG, bis=TAG)
    assert [t["teilnehmer_woher"][0]["text"] for t in termine] == ["Kennt ihr euch vom Hoffest."] * 5
    assert welt.s.suche_alles("Termin")["termine"]["treffer"]
    assert aufrufe == []


def test_suche_alles_baut_nur_die_treffer_ganz_auf(welt):
    """#459: Die Suche „alles“ fragt nicht je Termin nach; mehr Termine ohne Treffer kosten keine weiteren Abfragen, und von
    den Treffern wird nur aufgebaut, was zurückgeht (`anzahl` und die eine Zeile für „mehr“)."""
    def abfragen(text, anzahl=20):
        zaehler = messung.Zaehler(welt.s.db)
        ergebnis = welt.s.suche_alles(text, anzahl=anzahl)["termine"]
        welt.s.db.set_trace_callback(None)
        return zaehler.zahl, ergebnis
    for i in range(3):
        welt.termin(f"a{i}", f"{TAG}T0{i}:00:00Z", [ICH, JONAS])
    abfragen("Hoffest")  # der erste Aufruf liest einmal die Einstellung der Volltextsuche
    wenige, _ = abfragen("Hoffest")
    for i in range(12):
        welt.termin(f"b{i}", f"2027-02-{10 + i}T09:00:00Z", [ICH, JONAS])
    viele, _ = abfragen("Hoffest")
    assert viele == wenige
    zwei, ergebnis = abfragen("Termin", anzahl=2)
    alle, _ = abfragen("Termin", anzahl=50)
    assert len(ergebnis["treffer"]) == 2 and ergebnis["mehr"] is True
    assert zwei < alle


def _bereiche_abfragen(s, **angaben) -> tuple[int, dict]:
    """Abfragen der Bereiche nach neuem Stand (wie im Betrieb nach jedem Eingangslauf): Alles Gemerkte ist verfallen."""
    s.db.execute("UPDATE stand SET nummer = nummer + 1 WHERE id = 1")
    zaehler = messung.Zaehler(s.db)
    ergebnis = s.bereiche(anzahl=200, **angaben)
    s.db.set_trace_callback(None)
    return zaehler.zahl, ergebnis


def _unterhaltung(s, nachricht: int) -> int:
    return s.db.execute("SELECT unterhaltung_id FROM nachrichten WHERE id = ?", (nachricht,)).fetchone()[0]


def _verlaeufe(welt, von: int, bis: int, je: int = 3) -> None:
    """Personen `von`..`bis`-1, je mit `je` eigenen Unterhaltungen (ein Verlauf je Person, #379)."""
    for p in range(von, bis):
        person = {"art": "mail", "wert": f"person{p}@beispiel.de", "name": f"Person {p}"}
        for u in range(je):
            welt.mail(f"p{p}-u{u}", person, [ICH], f"2026-11-{1 + u:02d}T{p % 24:02d}:00:00Z")


def test_bereiche_fragen_je_zeile_nicht_den_verlauf_neu_ab(welt):
    """#447: Die Bereiche bauen jede Zeile einmal auf und fragen den Verlauf einer Unterhaltung je Stand einmal ab. Früher fragte
    jede Zeile ihn für Bewertung, „wichtig“ und Kopf je neu ab und baute dieselbe Zeile für „Neueste“ und ihre Gruppe zweimal; an der
    Instanz brauchten die Bereiche dadurch 3,4 s (offen 6,3 s) und hielten den Dienst so lange an. Vorher kostete jeder weitere
    Verlauf hier 121 Abfragen, jetzt 16."""
    _verlaeufe(welt, 0, 10)
    jonas = _unterhaltung(welt.s, welt.mail("d-jonas", JONAS, [ICH], "2026-11-05T09:00:00Z"))
    welt.s.handgriff("wichtig", jonas)  # je eine Unterhaltung wichtig, erledigt und zurückgestellt: die Abkürzungen greifen trotzdem
    welt.s.handgriff("erledigt", welt.s.verlauf_vertreter(_unterhaltung(welt.s, welt.mail("d-jonas-2", JONAS, [ICH], "2026-11-06T09:00:00Z"))))
    welt.s.handgriff("spaeter", _unterhaltung(welt.s, welt.mail("p0-u9", {"art": "mail", "wert": "person0@beispiel.de"}, [ICH],
                                                                "2026-11-07T09:00:00Z")),
                     bis="2027-01-01T08:00:00Z")
    wenige, ergebnis = _bereiche_abfragen(welt.s)
    assert (ergebnis["erledigt"]["zahl"], ergebnis["ordnung"]["neueste"]["zahl"]) == (1, 10)
    _verlaeufe(welt, 10, 30)
    viele, ergebnis = _bereiche_abfragen(welt.s)
    assert ergebnis["ordnung"]["neueste"]["zahl"] == 30
    assert viele - wenige <= 20 * 24, f"{(viele - wenige) / 20:.0f} Abfragen je weiterem Verlauf"


def test_bereiche_finden_eine_eben_angekommene_unterhaltung(tmp_path):
    """#447: Die Bereiche laden die Zeilen aller Unterhaltungen vorab und lesen den Stand nur einmal. Kommt mitten im Abruf eine
    neue Unterhaltung an (ein anderer Prozess, der Eingangslauf), wird sie nachgefragt, statt als unbekannt zu gelten."""
    datei = str(tmp_path / "inbox.sqlite")
    dienst = Speicher(datei)
    welt = Welt(dienst)
    welt.mail("d-alt", JONAS, [ICH], "2026-11-03T09:00:00Z")
    lauf = Speicher(datei)
    with dienst._ein_abruf():
        dienst._zeilen_vorladen(False)
        neu = lauf.rohnachricht_aufnehmen(welt.post, {
            "kennung": "<neu@beispiel.de>", "unterhaltung": {"kennung": "d-neu", "titel": "Hoffest", "art": "direkt"},
            "zeit": "2026-11-04T09:00:00Z", "von": JONAS, "an": [ICH], "betreff": "Hoffest", "text": "Bis bald."})["nachricht"]
        neu = _unterhaltung(lauf, neu)
        assert dienst._unterhaltung_zeile(neu, False)["id"] == neu
        assert neu in [z["id"] for z in dienst._verlauf_zeilen(neu, False)[1]]  # ihr Verlauf enthält sie selbst
    assert dienst.bereiche()["ordnung"]["neueste"]["zahl"] == 1  # ein Verlauf (Jonas), die neue vertritt ihn
    dienst.schliessen()
    lauf.schliessen()
