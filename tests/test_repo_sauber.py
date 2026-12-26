"""Es dürfen keine Übersetzungsdateien von Python in Git stehen (#209)."""
import subprocess
from pathlib import Path


def test_keine_pycache_dateien_in_git():
    wurzel = Path(__file__).resolve().parent.parent
    ergebnis = subprocess.run(
        ["git", "ls-files"], cwd=wurzel, capture_output=True, text=True, check=True
    )
    gefunden = [z for z in ergebnis.stdout.splitlines() if "__pycache__/" in z or z.endswith(".pyc")]
    assert gefunden == []
