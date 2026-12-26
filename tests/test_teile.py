"""Die Aufteilung der Testreihe für gleichzeitige Läufe (`--teil K/N`, #200). Alle Daten sind erfunden."""
import subprocess
import sys
from pathlib import Path

import pytest

WURZEL = Path(__file__).resolve().parent.parent


def _gesammelt(*args: str) -> list[str]:
    ergebnis = subprocess.run([sys.executable, "-m", "pytest", "--collect-only", "-q", "-p", "no:cacheprovider",
                               "tests/test_regeln.py", "tests/test_serien.py", "tests/test_stil.py", *args],
                              cwd=WURZEL, capture_output=True, text=True, check=True)
    return [zeile for zeile in ergebnis.stdout.splitlines() if "::" in zeile]


def test_teile_decken_alles_genau_einmal_ab():
    alle = _gesammelt()
    teile = [_gesammelt("--teil", f"{k}/3") for k in (1, 2, 3)]
    zusammen = [test for teil in teile for test in teil]
    assert sorted(zusammen) == sorted(alle)
    assert len(set(zusammen)) == len(zusammen)
    assert all(teil for teil in teile)


def test_ganze_dateien_bleiben_zusammen():
    dateien = [{test.split("::")[0] for test in _gesammelt("--teil", f"{k}/2")} for k in (1, 2)]
    assert not dateien[0] & dateien[1]


def test_ungueltiger_teil_bricht_ab():
    with pytest.raises(subprocess.CalledProcessError):
        _gesammelt("--teil", "4/3")
