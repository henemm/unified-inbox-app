"""Tägliche Sicherung und Wiederherstellung (betrieb/sichern.sh, wiederherstellen.sh).

Echte SQLite-Dateien und echtes `age` (Ubuntu: Paket age; die CI installiert es); `curl` und das Kopierprogramm sind
Attrappen. Kein Netz, keine Rechte als root, nur erfundene Daten. Fehlt age, wird lokal übersprungen, in der CI nicht."""
import os
import re
import shutil
import sqlite3
import stat
import subprocess
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

import pytest

BETRIEB = Path(__file__).resolve().parents[1] / "betrieb"
SICHERN, WIEDER = BETRIEB / "sichern.sh", BETRIEB / "wiederherstellen.sh"

if not shutil.which("age"):
    if os.environ.get("CI"):
        raise RuntimeError("age fehlt in der CI: apt-get install age")
    pytest.skip("age ist nicht installiert", allow_module_level=True)

CURL = """#!/bin/bash
[ -e {t}/meldung-kaputt ] && exit 22
echo "$*" >> {t}/meldungen
"""
KOPIE = """#!/bin/bash
[ -e {t}/kopie-kaputt ] && exit 1
echo "$1" >> {t}/kopien
cp -- "$1" {t}/aussen/
"""


class Instanz:
    def __init__(self, tmp: Path):
        self.tmp, self.ordner = tmp, tmp / "instanz"
        self.db, self.taeglich = self.ordner / "daten" / "inbox.sqlite", self.ordner / "sicherung" / "taeglich"
        (self.ordner / "daten").mkdir(parents=True)
        (tmp / "aussen").mkdir()
        self.schluessel = tmp / "privat.key"
        ausgabe = subprocess.run(["age-keygen", "-o", str(self.schluessel)], capture_output=True, text=True, check=True)
        self.oeffentlich = re.search(r"age1\w+", ausgabe.stderr + ausgabe.stdout).group(0)
        with closing(sqlite3.connect(self.db)) as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.execute("CREATE TABLE notiz (id INTEGER PRIMARY KEY, text TEXT)")
            db.executemany("INSERT INTO notiz (text) VALUES (?)", [("Hallo Anna",), ("Treffen mit Berta",)])
            db.commit()
            self.wal_offen = sqlite3.connect(self.db)  # hält das Journal offen, wie der laufende Dienst
            self.wal_offen.execute("INSERT INTO notiz (text) VALUES ('nur im Journal')")
            self.wal_offen.commit()
        stubs = tmp / "stubs"
        stubs.mkdir()
        (stubs / "curl").write_text(CURL.format(t=tmp))
        (tmp / "kopie").write_text(KOPIE.format(t=tmp))
        for p in (stubs / "curl", tmp / "kopie"):
            p.chmod(0o755)
        self.umgebung = dict(os.environ, PATH=f"{stubs}:{os.environ['PATH']}", INBOX_SICHERUNG_EMPFAENGER=self.oeffentlich,
                             INBOX_SICHERUNG_KOPIE_BEFEHL=str(tmp / "kopie"),
                             INBOX_SICHERUNG_MELDUNG="https://ueberwachung.example.org/ping/abc")
        self.umgebung.pop("BASH_ENV", None)

    def sichern(self, **extra):
        env = {**self.umgebung, **extra}
        env = {k: v for k, v in env.items() if v is not None}
        return subprocess.run(["bash", str(SICHERN), "--ordner", str(self.ordner)], env=env, capture_output=True, text=True,
                              timeout=60)

    def staende(self):
        return sorted(self.taeglich.glob("inbox-*.sqlite.age")) if self.taeglich.exists() else []

    def meldungen(self):
        datei = self.tmp / "meldungen"
        return datei.read_text().splitlines() if datei.exists() else []

    def wiederherstellen(self, quelle, ziel, schluessel=None, cwd=None):
        return subprocess.run(["bash", str(WIEDER), "--schluessel", str(schluessel or self.schluessel), str(quelle), str(ziel)],
                              env=self.umgebung, capture_output=True, text=True, timeout=60, cwd=cwd)

    def notizen(self, pfad):
        with closing(sqlite3.connect(pfad)) as db:
            return [z[0] for z in db.execute("SELECT text FROM notiz ORDER BY id")]


@pytest.fixture
def inst(tmp_path):
    return Instanz(tmp_path)


def test_sicherung_ist_verschluesselt_kopiert_und_gemeldet(inst):
    r = inst.sichern()
    assert r.returncode == 0, r.stdout + r.stderr
    (stand,) = inst.staende()
    roh = stand.read_bytes()
    assert roh.startswith(b"age-encryption.org/v1")
    assert b"SQLite format 3" not in roh and b"Anna" not in roh
    assert stat.S_IMODE(stand.stat().st_mode) == 0o600 and stat.S_IMODE(inst.taeglich.stat().st_mode) == 0o700
    assert (inst.tmp / "aussen" / stand.name).read_bytes() == roh
    assert inst.meldungen() and "ueberwachung.example.org/ping/abc" in inst.meldungen()[0]
    assert [p.name for p in inst.taeglich.iterdir()] == [stand.name], "kein Klartext, kein Arbeitsordner übrig"


def test_wiederherstellung_hat_gleichen_inhalt_auch_aus_dem_journal(inst):
    assert inst.sichern().returncode == 0
    (stand,) = inst.staende()
    ziel = inst.tmp / "neu.sqlite"
    r = inst.wiederherstellen(stand, ziel)
    assert r.returncode == 0, r.stdout + r.stderr
    assert inst.notizen(ziel) == inst.notizen(inst.db) == ["Hallo Anna", "Treffen mit Berta", "nur im Journal"]
    assert stat.S_IMODE(ziel.stat().st_mode) == 0o600
    assert [p.name for p in inst.tmp.iterdir() if p.name.startswith(".")] == []


def test_wiederherstellung_mit_relativem_zielpfad(inst):
    assert inst.sichern().returncode == 0
    (stand,) = inst.staende()
    r = inst.wiederherstellen(stand, "ziel.sqlite", cwd=inst.tmp)
    assert r.returncode == 0, r.stdout + r.stderr
    assert inst.notizen(inst.tmp / "ziel.sqlite") == inst.notizen(inst.db)
    assert [p.name for p in inst.tmp.iterdir() if p.name.startswith(".")] == []


def test_wiederherstellung_ueberschreibt_nie_und_braucht_den_richtigen_schluessel(inst):
    assert inst.sichern().returncode == 0
    (stand,) = inst.staende()
    vorhanden = inst.tmp / "da.sqlite"
    vorhanden.write_text("alt")
    assert inst.wiederherstellen(stand, vorhanden).returncode == 1 and vorhanden.read_text() == "alt"
    fremd = inst.tmp / "fremd.key"
    subprocess.run(["age-keygen", "-o", str(fremd)], capture_output=True, check=True)
    ziel = inst.tmp / "neu.sqlite"
    r = inst.wiederherstellen(stand, ziel, fremd)
    assert r.returncode == 1 and not ziel.exists()


def test_aufraeumen_behaelt_die_letzten_staende(inst):
    for _ in range(4):
        assert inst.sichern(INBOX_SICHERUNG_BEHALTEN="3").returncode == 0
    staende = inst.staende()
    assert len(staende) == 3 and [s.name for s in staende] == sorted(s.name for s in staende)
    assert len(inst.meldungen()) == 4
    inst.sichern(INBOX_SICHERUNG_BEHALTEN="3")
    assert {s.name for s in inst.staende()} >= {s.name for s in staende[1:]}


def test_einzelne_sicherung_geht_erst_nach_ihrem_ablauftag(inst):  # #718
    ordner = inst.ordner / "sicherung" / "bestand"
    ordner.mkdir(parents=True)
    heute = subprocess.run(["date", "-u", "+%Y%m%d"], capture_output=True, text=True, check=True).stdout.strip()  # echte Uhr wie im Skript
    namen = ["bis-20200101.sqlite", f"bis-{heute}.sqlite", "bis-29990101.sqlite", "bis-morgen.sqlite", "anderes-20200101.sqlite"]
    for name in namen:
        (ordner / name).write_text("x")
    assert inst.sichern(INBOX_SICHERUNG_BEHALTEN="1").returncode == 0
    assert {p.name for p in ordner.iterdir()} == set(namen[1:])


def test_standard_sind_14_staende(inst):
    for _ in range(15):
        assert inst.sichern().returncode == 0
    assert len(inst.staende()) == 14


def test_beschaedigte_datenbank_gibt_keine_meldung(inst):
    inst.wal_offen.close()
    inst.db.write_bytes(b"SQLite format 3\x00" + os.urandom(4096))
    for ende in ("-wal", "-shm"):
        Path(str(inst.db) + ende).unlink(missing_ok=True)
    r = inst.sichern()
    assert r.returncode == 1 and "Fehler" in r.stderr
    assert inst.meldungen() == [] and inst.staende() == []
    assert not (inst.tmp / "kopien").exists()


def test_fehlgeschlagene_kopie_gibt_keine_meldung(inst):
    (inst.tmp / "kopie-kaputt").touch()
    r = inst.sichern()
    assert r.returncode == 1 and "Kopie" in r.stderr
    assert inst.meldungen() == [] and len(inst.staende()) == 1


def test_fehlgeschlagene_meldung_endet_mit_fehler(inst):
    (inst.tmp / "meldung-kaputt").touch()
    assert inst.sichern().returncode == 1


@pytest.mark.parametrize("name", ["INBOX_SICHERUNG_EMPFAENGER", "INBOX_SICHERUNG_KOPIE_BEFEHL", "INBOX_SICHERUNG_MELDUNG"])
def test_fehlende_einstellung_sichert_nichts_und_meldet_nichts(inst, name):
    r = inst.sichern(**{name: None})
    assert r.returncode == 1 and name in r.stderr
    assert inst.meldungen() == [] and inst.staende() == [] and not (inst.tmp / "kopien").exists()


def test_falscher_schluessel_gibt_keine_meldung(inst):
    r = inst.sichern(INBOX_SICHERUNG_EMPFAENGER="age1kaputt")  # kein gültiger Schlüssel: age lehnt ab
    assert r.returncode == 1 and inst.meldungen() == [] and inst.staende() == []


def test_fehlende_datenbank_gibt_keine_meldung(inst):
    inst.wal_offen.close()
    inst.db.unlink()
    r = inst.sichern()
    assert r.returncode == 1 and inst.meldungen() == []


def test_skripte_sind_gueltiges_bash():
    for skript in (SICHERN, WIEDER, BETRIEB / "kopie.beispiel"):
        assert subprocess.run(["bash", "-n", str(skript)], capture_output=True).returncode == 0, skript.name


def test_dienst_und_zeitgeber_der_sicherung():
    dienst = (BETRIEB / "inbox-sicherung.service").read_text(encoding="utf-8")
    zeit = (BETRIEB / "inbox-sicherung.timer").read_text(encoding="utf-8")
    zeilen = {z for z in dienst.splitlines() if not z.startswith("#")}
    assert {"Type=oneshot", "NoNewPrivileges=yes", "ProtectSystem=strict", "UMask=0077",
            "ReadWritePaths=<ORDNER>/sicherung <ORDNER>/daten",
            "ExecStart=/bin/bash <ORDNER>/software/betrieb/sichern.sh --ordner <ORDNER>"} <= zeilen
    assert "EnvironmentFile=<ORDNER>/sicherung.env" in zeilen
    assert re.search(r"^OnCalendar=\*-\*-\* \d\d:\d\d:00$", zeit, re.M) and "Persistent=true" in zeit
    assert "WantedBy=timers.target" in zeit


def test_vorlagen_der_sicherung_nennen_keine_echte_instanz():
    for name in ("sichern.sh", "sicherung.beispiel", "wiederherstellen.sh", "inbox-sicherung.service", "inbox-sicherung.timer", "kopie.beispiel"):
        text = (BETRIEB / name).read_text(encoding="utf-8")
        assert not re.findall(r"\b\d{1,3}(?:\.\d{1,3}){3}\b", text)
        domains = set(re.findall(r"\b(?:[a-z0-9-]+\.)+(?:com|de|net|org|eu|io|dev)\b", text, re.I))
        assert {d for d in domains if not d.endswith("example.org")} == set(), name
        assert "/srv/" not in text and "/home/" not in text and "AGE-SECRET-KEY" not in text


def test_ablage_ausserhalb_bekommt_nie_klartext(inst):  # henemm-infra#1123
    """Der Ordner der Instanz kann verschlüsselt sein, die Ablage der Tagesstände nicht: Dorthin darf nur die age-Datei."""
    ablage, spur = inst.tmp / "ablage", inst.tmp / "spur"
    (inst.tmp / "stubs" / "age").write_text(f'#!/bin/bash\nfind {ablage} {inst.ordner}/sicherung -type f > {spur}\nexec {shutil.which("age")} "$@"\n')
    (inst.tmp / "stubs" / "age").chmod(0o755)
    for _ in range(3):
        r = inst.sichern(INBOX_SICHERUNG_ABLAGE=str(ablage), INBOX_SICHERUNG_BEHALTEN="2")
        assert r.returncode == 0, r.stdout + r.stderr
        klartext = [z for z in spur.read_text().splitlines() if not z.endswith(".age")]
        assert klartext and all(z.startswith(f"{inst.ordner}/sicherung/") for z in klartext)
    staende = sorted(ablage.iterdir())
    assert len(staende) == 2 and all(p.read_bytes().startswith(b"age-encryption") for p in staende)
    assert stat.S_IMODE(ablage.stat().st_mode) == 0o700 and stat.S_IMODE(staende[0].stat().st_mode) == 0o600
    assert (inst.tmp / "kopien").read_text().splitlines()[-1] == str(staende[-1])
    assert not inst.staende() and [p for p in (inst.ordner / "sicherung").rglob("*") if p.is_file()] == []


@pytest.mark.parametrize("wert", ["relativ/ablage", "/"])
def test_ablage_ohne_brauchbaren_pfad_sichert_nichts(inst, wert):
    assert inst.sichern(INBOX_SICHERUNG_ABLAGE=wert).returncode == 1
    assert not inst.staende() and not inst.meldungen()
