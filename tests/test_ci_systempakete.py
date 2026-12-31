"""Systempakete der CI (.github/skripte/systempakete.sh, #347): ohne Netz aus dem Zwischenspeicher, sonst mit Zeitgrenze und
Wechsel des Spiegels. sudo, timeout, python und apt-get sind hier Attrappen, die ihren Aufruf mitschreiben."""
import os
import subprocess
from pathlib import Path

import pytest

SKRIPT = Path(__file__).resolve().parent.parent / ".github/skripte/systempakete.sh"
ATTRAPPEN = {
    "sudo": '[ "$1" = env ] && shift 2\nexec "$@"',
    "timeout": 'echo "grenze $3" >> "$PROTOKOLL"; shift 3; exec "$@"',
    # Laden: scheitert, solange die Zahl der Versuche unter $LANGSAM liegt (124 wie timeout nach Ablauf der Frist).
    "python": 'echo "laden $(grep -c . "$SPIEGEL")" >> "$PROTOKOLL"\n'
              '[ "$(grep -c "^laden" "$PROTOKOLL")" -le "$LANGSAM" ] && exit 124\ntouch "$ABLAGE/libx.deb"',
    "apt-get": 'echo "apt-get $*" >> "$PROTOKOLL"',
}


@pytest.fixture
def lauf(tmp_path):
    befehle = tmp_path / "bin"
    befehle.mkdir()
    for name, inhalt in ATTRAPPEN.items():
        (befehle / name).write_text(f"#!/bin/bash\n{inhalt}\n")
        (befehle / name).chmod(0o755)
    spiegel = tmp_path / "spiegel.txt"
    spiegel.write_text("http://langsam.example/\tpriority:1\nhttps://haupt.example/\tpriority:2\nhttps://sicherheit.example/\tpriority:3\n")
    ablage, protokoll = tmp_path / "ablage", tmp_path / "protokoll"
    protokoll.touch()

    def starten(langsam=0):
        umgebung = os.environ | {"PATH": f"{befehle}:{os.environ['PATH']}", "SPIEGEL": str(spiegel), "ABLAGE": str(ablage),
                                 "PROTOKOLL": str(protokoll), "LANGSAM": str(langsam), "EINSTELLUNG": str(tmp_path / "apt.conf")}
        ergebnis = subprocess.run([str(SKRIPT), str(ablage)], env=umgebung, capture_output=True, text=True, timeout=60)
        return ergebnis, protokoll.read_text().splitlines(), spiegel.read_text()
    starten.ablage = ablage
    starten.einstellung = tmp_path / "apt.conf"
    return starten


def test_treffer_installiert_ohne_netz(lauf):
    lauf.ablage.mkdir()
    (lauf.ablage / "libx.deb").touch()
    ergebnis, protokoll, _ = lauf()
    assert ergebnis.returncode == 0, ergebnis.stderr
    [aufruf] = protokoll
    assert aufruf.startswith("apt-get install") and aufruf.endswith(f" {lauf.ablage}/libx.deb")
    assert "Acquire::http::Proxy=http://127.0.0.1:9 " in aufruf and "Acquire::https::Proxy=http://127.0.0.1:9 " in aufruf


def test_laden_hat_eine_zeitgrenze_und_installiert_danach(lauf):
    ergebnis, protokoll, spiegel = lauf()
    assert ergebnis.returncode == 0, ergebnis.stderr
    assert protokoll[:2] == ["grenze 150", "laden 3"]
    assert protokoll[-1].endswith(f" {lauf.ablage}/libx.deb")
    assert "langsam.example" in spiegel
    assert not lauf.einstellung.exists()  # sonst lüde auch das Installieren nur


def test_langsamer_spiegel_wird_nach_ablauf_der_frist_gewechselt(lauf):
    ergebnis, protokoll, spiegel = lauf(langsam=1)
    assert ergebnis.returncode == 0, ergebnis.stderr
    assert [z for z in protokoll if z.startswith("laden")] == ["laden 3", "laden 2"]
    assert "langsam.example" not in spiegel and "haupt.example" in spiegel


def test_nach_drei_versuchen_ist_schluss_mit_klarer_meldung(lauf):
    ergebnis, protokoll, spiegel = lauf(langsam=9)
    assert ergebnis.returncode == 1
    assert "kein Testfehler" in ergebnis.stdout
    assert [z for z in protokoll if z.startswith("laden")] == ["laden 3", "laden 2", "laden 2"]
    assert "haupt.example" in spiegel
    assert not lauf.ablage.exists()  # nichts Halbes im Zwischenspeicher


def test_ci_laedt_systempakete_nur_ueber_das_skript_und_wiederholt_keine_tests():
    ablauf = (SKRIPT.parent.parent / "workflows/tests.yml").read_text(encoding="utf-8")
    assert "systempakete.sh" in ablauf
    for verboten in ("apt-get", "install-deps", "--with-deps", "--reruns", "continue-on-error"):
        assert verboten not in ablauf
