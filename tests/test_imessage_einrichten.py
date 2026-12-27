"""Einrichtungsprogramm für den iMac (Paket 10d, docs/specs/fast/imessage-dienst.md). Alle Daten sind erfunden.

`launchctl` wird durch eine Attrappe ersetzt, die ihre Aufrufe sammelt; gearbeitet wird in einem temporären Zielordner.
"""
import os
import plistlib
import stat

import pytest

from imac import einrichten

SCHLUESSEL = "nur-fuer-tests-erfunden-schluessel-9876543210"
ADRESSE = "http://100.64.0.9:8765"
KENNUNG = "de.unified-inbox.imessage"


class Attrappe:
    def __init__(self, geladen=False):
        self.aufrufe = []
        self.geladen = geladen

    def __call__(self, argumente):
        self.aufrufe.append(list(argumente))
        if argumente[0] == "bootstrap":
            self.geladen = True
        elif argumente[0] == "bootout":
            gewesen, self.geladen = self.geladen, False
            return 0 if gewesen else 3
        elif argumente[0] == "print":
            return 0 if self.geladen else 113
        return 0


@pytest.fixture
def ziel(tmp_path):
    return tmp_path / "home"


@pytest.fixture
def lc():
    return Attrappe()


def lauf(ziel, lc, *argumente, umgebung=None, capsys=None):
    umgebung = {"INBOX_ANNAHME_URL": ADRESSE, "INBOX_ANNAHME_SCHLUESSEL": SCHLUESSEL} if umgebung is None else umgebung
    code = einrichten.haupt([*argumente, "--ziel", str(ziel)], umgebung=umgebung, launchctl=lc)
    ausgabe = capsys.readouterr() if capsys else None
    return code, ausgabe


def dateien(ziel):
    return sorted(str(p.relative_to(ziel)) for p in ziel.rglob("*") if p.is_file())


def test_installieren_legt_alles_an(ziel, lc, capsys):
    code, _ = lauf(ziel, lc, "installieren", capsys=capsys)
    assert code == 0
    huelle = ziel / "Applications" / "Unified Inbox iMessage.app" / "Contents"
    info = plistlib.loads((huelle / "Info.plist").read_bytes())
    assert info["CFBundleIdentifier"] == KENNUNG and info["LSUIElement"] is True
    skript = huelle / "MacOS" / "imessage"
    assert os.access(skript, os.X_OK)
    assert (ziel / ".config/unified-inbox/imessage.konfig").is_file()
    assert (ziel / "Library/LaunchAgents" / f"{KENNUNG}.plist").is_file()
    bootstrap = [a for a in lc.aufrufe if a[0] == "bootstrap"]
    assert len(bootstrap) == 1 and bootstrap[0][1] == f"gui/{os.getuid()}"
    assert bootstrap[0][2].endswith(f"{KENNUNG}.plist")


def test_schluessel_nur_in_der_konfig_mit_0600(ziel, lc, capsys):
    code, aus = lauf(ziel, lc, "installieren", capsys=capsys)
    konfig = ziel / ".config/unified-inbox/imessage.konfig"
    assert stat.S_IMODE(konfig.stat().st_mode) == 0o600
    assert SCHLUESSEL in konfig.read_text()
    assert SCHLUESSEL not in aus.out + aus.err
    for datei in dateien(ziel):
        if datei.endswith("imessage.konfig"):
            continue
        assert SCHLUESSEL.encode() not in (ziel / datei).read_bytes(), datei
    for aufruf in lc.aufrufe:
        assert SCHLUESSEL not in " ".join(aufruf)


def test_startauftrag_inhalt(ziel, lc, capsys):
    lauf(ziel, lc, "installieren", capsys=capsys)
    auftrag = plistlib.loads((ziel / "Library/LaunchAgents" / f"{KENNUNG}.plist").read_bytes())
    skript = str(ziel / "Applications/Unified Inbox iMessage.app/Contents/MacOS/imessage")
    assert auftrag["Label"] == KENNUNG
    assert auftrag["ProgramArguments"] == [skript]
    assert auftrag["RunAtLoad"] is True and auftrag["KeepAlive"] is True
    protokoll = str(ziel / "Library/Logs/unified-inbox-imessage.log")
    assert auftrag["StandardOutPath"] == protokoll and auftrag["StandardErrorPath"] == protokoll
    assert "EnvironmentVariables" not in auftrag


def test_zweimal_installieren_ist_gleich(ziel, lc, capsys):
    lauf(ziel, lc, "installieren", capsys=capsys)
    vorher = {d: (ziel / d).read_bytes() for d in dateien(ziel)}
    lc.aufrufe.clear()
    code, _ = lauf(ziel, lc, "installieren", capsys=capsys)
    assert code == 0
    assert {d: (ziel / d).read_bytes() for d in dateien(ziel)} == vorher
    arten = [a[0] for a in lc.aufrufe]
    assert arten.index("bootout") < arten.index("bootstrap")


def test_entfernen_raeumt_nur_eigenes(ziel, lc, capsys):
    lauf(ziel, lc, "installieren", capsys=capsys)
    fremd = ziel / "Applications" / "Andere.app"
    fremd.mkdir()
    (fremd / "x").write_text("fremd")
    fremd2 = ziel / "Library/LaunchAgents/anderer.plist"
    fremd2.write_bytes(b"x")
    code, _ = lauf(ziel, lc, "entfernen", capsys=capsys)
    assert code == 0
    assert not (ziel / "Applications/Unified Inbox iMessage.app").exists()
    assert not (ziel / "Library/LaunchAgents" / f"{KENNUNG}.plist").exists()
    assert (ziel / ".config/unified-inbox/imessage.konfig").is_file()
    assert (fremd / "x").is_file() and fremd2.is_file()
    assert lc.geladen is False


def test_entfernen_alles_loescht_auch_die_konfig(ziel, lc, capsys):
    lauf(ziel, lc, "installieren", capsys=capsys)
    lauf(ziel, lc, "entfernen", "--alles", capsys=capsys)
    assert not (ziel / ".config/unified-inbox/imessage.konfig").exists()


@pytest.mark.parametrize("fehlt", ["INBOX_ANNAHME_URL", "INBOX_ANNAHME_SCHLUESSEL"])
def test_fehlende_angaben_legen_nichts_an(ziel, lc, capsys, fehlt):
    umgebung = {"INBOX_ANNAHME_URL": ADRESSE, "INBOX_ANNAHME_SCHLUESSEL": SCHLUESSEL}
    del umgebung[fehlt]
    code, aus = lauf(ziel, lc, "installieren", umgebung=umgebung, capsys=capsys)
    assert code != 0 and fehlt in aus.err
    assert not ziel.exists() and lc.aufrufe == []


def test_status_ohne_geheimnisse(ziel, lc, capsys):
    lauf(ziel, lc, "installieren", capsys=capsys)
    code, aus = lauf(ziel, lc, "status", capsys=capsys)
    text = aus.out + aus.err
    assert code == 0
    assert SCHLUESSEL not in text and ADRESSE not in text and "100.64.0.9" not in text
    assert "Hülle: ja" in text and "Einstellungen: ja" in text and "Auftrag geladen: ja" in text
    assert "Protokoll: noch keins" in text


def test_status_alter_des_protokolls_und_nicht_installiert(ziel, lc, capsys):
    code, aus = lauf(ziel, lc, "status", capsys=capsys)
    assert "Hülle: nein" in aus.out and "Auftrag geladen: nein" in aus.out
    lauf(ziel, lc, "installieren", capsys=capsys)
    log = ziel / "Library/Logs/unified-inbox-imessage.log"
    log.parent.mkdir(parents=True, exist_ok=True)
    log.write_text("x\n")
    alt = log.stat().st_mtime - 7200
    os.utime(log, (alt, alt))
    _, aus = lauf(ziel, lc, "status", capsys=capsys)
    assert "Protokoll: vor 2 Stunden" in aus.out


def test_anleitung_in_betrieb_md():
    text = (os.path.dirname(__file__) + "/../docs/betrieb.md")
    text = open(text, encoding="utf-8").read()
    abschnitt = text.split("## iMac zu Hause", 1)[1].split("\n## ", 1)[0]
    for wort in ("Festplattenvollzugriff", "einrichten", "status", "entfernen"):
        assert wort in abschnitt, wort


def test_starter_startet_das_skript_als_kindprozess(tmp_path):
    """Der Eintrag der Hülle ist ein übersetztes Programm (oder ohne Übersetzer das Skript) und führt start.sh aus."""
    import shutil
    import subprocess

    if not (shutil.which("cc") or shutil.which("clang")):
        pytest.skip("kein Übersetzer")
    huelle = tmp_path / "Test.app"
    marke = tmp_path / "lief"
    einrichten._starter_bauen(huelle, f"#!/bin/sh\ntouch '{marke}'\nexit 3\n".encode())
    starter = huelle / "Contents" / "MacOS" / "imessage"
    assert starter.read_bytes()[:2] != b"#!"  # übersetzt, kein Skript
    assert subprocess.run([str(starter)]).returncode == 3
    assert marke.exists()
