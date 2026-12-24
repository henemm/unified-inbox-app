"""Probe: Wie viele Termine haben eine erkennbare Person (docs/context/proben/termine_personen.py, #105)?
Alle Daten sind erfunden."""
import hashlib
import importlib.util
import subprocess
import sys
from pathlib import Path

import pytest

from inbox.speicher import Speicher

PROBE = Path(__file__).resolve().parents[1] / "docs/context/proben/termine_personen.py"
STICHTAG = "2027-01-01"
ICH = "ich@example.com"
WEGE = ("termine", "kalender", "einladung", "titel", "regeln", "claude", "ohne_person", "vorname")


@pytest.fixture
def probe():
    spec = importlib.util.spec_from_file_location("termine_personen", PROBE)
    modul = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modul)
    return modul


class Welt:
    """Ein Speicher in einer Datei mit einem Postfach, zwei Kalendern und einer eigenen Kennung."""

    def __init__(self, pfad: Path):
        self.pfad = pfad
        self.s = Speicher(str(pfad))
        self.post = self.s.konto_anlegen({"kanal": "mail", "kurzname": "mail-a", "bezeichnung": "Mail A"})["id"]
        self.kal = self.s.konto_anlegen({"kanal": "kalender", "kurzname": "kal-a", "bezeichnung": "Kalender A"})["id"]
        self.kal_b = self.s.konto_anlegen({"kanal": "kalender", "kurzname": "kal-b", "bezeichnung": "Kalender B"})["id"]
        self.s.eigene_kennung_anlegen({"art": "mail", "wert": ICH})
        self.nr = 0

    def termin(self, titel="Besprechung", beginn="2027-02-01T10:00:00+01:00", konto=None, **mehr):
        self.nr += 1
        roh = {"kennung": f"termin-{self.nr}@example.org", "titel": titel, "beginn": beginn, **mehr}
        return self.s.termin_aufnehmen(konto or self.kal, roh)["termin"]

    def mail(self, von="lena.brandt@example.com", name="Lena Brandt", termin_kennung=""):
        self.nr += 1
        roh = {"kennung": f"<m{self.nr}@example.com>", "unterhaltung": {"kennung": f"u{self.nr}", "titel": "Nachricht", "art": "direkt"},
               "zeit": "2026-12-01T09:00:00+01:00", "von": {"art": "mail", "wert": von, "name": name},
               "an": [{"art": "mail", "wert": ICH}], "betreff": "Hallo", "text": "Erfundener Text.", "termin_kennung": termin_kennung}
        return self.s.rohnachricht_aufnehmen(self.post, roh)["nachricht"]

    def person(self, name, *werte):
        return self.s.person_anlegen({"name": name, "kennungen": [{"art": "mail", "wert": w} for w in werte]})["id"]

    def herkunft(self, termin):
        return self.s.db.execute("SELECT id FROM herkunft WHERE termin_id = ?", (termin,)).fetchone()[0]

    def messen(self, probe, stichtag=STICHTAG):
        self.s.schliessen()
        return probe.messen(str(self.pfad), stichtag)


def extern(wert="jonas.berg@example.org"):
    return [{"art": "mail", "wert": wert, "name": ""}]


@pytest.fixture
def welt(tmp_path):
    w = Welt(tmp_path / "inbox.db")
    yield w
    w.s.schliessen()


def kommend(ergebnis):
    return ergebnis["gesamt"]["kommend"]


def zahlen(gruppe, **erwartet):
    return {k: gruppe[k] for k in WEGE} == {**dict.fromkeys(WEGE, 0), **erwartet}


def test_ac1_je_weg_genau_die_passenden_termine(probe, welt):
    welt.termin(teilnehmer=extern())
    welt.termin(kennung="einladung-1@example.org")
    welt.mail(termin_kennung="einladung-1@example.org")
    welt.person("Mara Feldkamp", "mara@example.org")
    welt.termin(titel="Mittagessen mit Mara Feldkamp")
    welt.termin(titel="Zahnarzt")
    ergebnis = welt.messen(probe)
    assert zahlen(kommend(ergebnis), termine=4, kalender=1, einladung=1, titel=1, regeln=3, ohne_person=1)


def test_ac2_nur_eigene_kennungen_ergeben_keine_person(probe, welt):
    welt.termin(veranstalter={"art": "mail", "wert": ICH}, teilnehmer=extern(ICH))
    assert zahlen(kommend(welt.messen(probe)), termine=1, ohne_person=1)


def test_ac3_serie_ganztags_abgesagt_nur_als_gesamtzahl(probe, welt):
    welt.termin(folge="2027-02-01T09:00:00Z", teilnehmer=extern())
    welt.termin(beginn="2027-02-03", ganztags=True, teilnehmer=extern())
    welt.termin(abgesagt=True, teilnehmer=extern())
    ergebnis = welt.messen(probe)
    assert zahlen(kommend(ergebnis)) and zahlen(ergebnis["gesamt"]["vergangen"])
    assert ergebnis["ausgelassen"] == {"serie": 1, "ganztags": 1, "abgesagt": 1}


def test_ac4_kommend_und_vergangen_je_konto_und_gesamt(probe, welt):
    welt.termin(beginn="2026-06-01T10:00:00+02:00", teilnehmer=extern())
    welt.termin(titel="Zahnarzt")
    welt.termin(konto=welt.kal_b, teilnehmer=extern("ole.brink@example.com"))
    ergebnis = welt.messen(probe)
    a, b = ergebnis["konten"]["kal-a"], ergebnis["konten"]["kal-b"]
    assert a["kanal"] == b["kanal"] == "kalender"
    assert zahlen(a["vergangen"], termine=1, kalender=1, regeln=1) and zahlen(a["kommend"], termine=1, ohne_person=1)
    assert zahlen(b["kommend"], termine=1, kalender=1, regeln=1) and zahlen(b["vergangen"])
    assert zahlen(kommend(ergebnis), termine=2, kalender=1, regeln=1, ohne_person=1)
    assert zahlen(ergebnis["gesamt"]["vergangen"], termine=1, kalender=1, regeln=1)


def test_ac4_der_stichtag_verschiebt_die_grenze(probe, welt):
    welt.termin(beginn="2026-06-01T10:00:00+02:00")
    welt.termin()
    ergebnis = welt.messen(probe, "2026-01-01")
    assert kommend(ergebnis)["termine"] == 2 and ergebnis["gesamt"]["vergangen"]["termine"] == 0


def test_ac5_regeln_einmal_claude_nur_zusaetzlich_verworfen_nirgends(probe, welt):
    doppelt = welt.termin(kennung="einladung-1@example.org", teilnehmer=extern())
    welt.mail(termin_kennung="einladung-1@example.org")
    nur_claude, verworfen, bestaetigt = welt.termin(), welt.termin(), welt.termin()
    for termin in (nur_claude, verworfen, bestaetigt, doppelt):
        welt.s.herkunft_vorschlagen(termin, [welt.mail(von=f"paul{termin}@example.com", name="Paul Weidner")])
    welt.s.herkunft_entscheiden(welt.herkunft(verworfen), False)
    welt.s.herkunft_entscheiden(welt.herkunft(bestaetigt), True)
    einladung_verworfen = welt.termin(kennung="einladung-2@example.org")
    welt.mail(von="jule.hart@example.org", name="Jule Hart", termin_kennung="einladung-2@example.org")
    welt.s.herkunft_entscheiden(welt.herkunft(einladung_verworfen), False)
    ergebnis = welt.messen(probe)
    assert zahlen(kommend(ergebnis), termine=5, kalender=1, einladung=1, regeln=1, claude=2, ohne_person=2)


def test_ac6_name_ohne_fremde_kennung_zaehlt_nicht_schreibweise_schon(probe, welt):
    welt.person("Ole Brink")
    welt.person("Mara Feldkamp", "mara@example.org")
    welt.person("Jörg Müller", "joerg@example.com")
    welt.termin(titel="Treffen mit Ole Brink")
    welt.termin(titel="Kaffee mit MARA FELDKÄMP")
    welt.termin(titel="Abendessen: jorg MULLER")
    welt.termin(titel="Feldkamp, Mara zu Besuch")
    welt.termin(titel="Mara und Feldkamp")
    assert zahlen(kommend(welt.messen(probe)), termine=5, titel=3, regeln=3, ohne_person=2)


def test_ac8_einwortiger_name_eigene_zahl_nicht_in_regeln(probe, welt):
    welt.person("Kalle", "kalle@example.org")
    welt.termin(titel="Laufen mit kalle")
    assert zahlen(kommend(welt.messen(probe)), termine=1, vorname=1, ohne_person=1)


GEHEIM = ("Mittagessen", "Mara", "Feldkamp", "Kalle", "Zahnarzt", "Lena", "Brandt", "jonas", "example", "termin-", "einladung-1")


def volle_welt(welt):
    welt.termin(titel="Mittagessen mit Mara Feldkamp", teilnehmer=extern())
    welt.termin(beginn="2026-03-01T10:00:00+01:00", titel="Zahnarzt", kennung="einladung-1@example.org")
    welt.mail(termin_kennung="einladung-1@example.org")
    welt.person("Mara Feldkamp", "mara@example.org")
    welt.person("Kalle", "kalle@example.org")
    welt.termin(titel="Laufen mit Kalle")
    welt.s.schliessen()


def pruefsumme(pfad):
    return hashlib.sha256(pfad.read_bytes()).hexdigest()


def test_ac7_datei_unveraendert_ausgabe_ohne_daten(probe, welt, capsys):
    volle_welt(welt)
    vorher = pruefsumme(welt.pfad)
    assert probe.main([str(welt.pfad), "--stichtag", STICHTAG]) == 0
    ausgabe = capsys.readouterr().out
    assert pruefsumme(welt.pfad) == vorher
    assert "kal-a" in ausgabe and "%" in ausgabe
    assert not [g for g in GEHEIM if g.lower() in ausgabe.lower()]


def test_ac7_probe_laeuft_von_der_befehlszeile(welt):
    volle_welt(welt)
    vorher = pruefsumme(welt.pfad)
    lauf = subprocess.run([sys.executable, str(PROBE), str(welt.pfad), "--stichtag", STICHTAG],
                          capture_output=True, text=True, timeout=60)
    assert lauf.returncode == 0, lauf.stderr
    assert pruefsumme(welt.pfad) == vorher
    assert "kal-a" in lauf.stdout
    assert not [g for g in GEHEIM if g.lower() in lauf.stdout.lower()]


def test_ac7_fehlende_datei_wird_nicht_angelegt(probe, tmp_path):
    fehlt = tmp_path / "fehlt.db"
    with pytest.raises(Exception):
        probe.messen(str(fehlt), STICHTAG)
    assert not fehlt.exists()
