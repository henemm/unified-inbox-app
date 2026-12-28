"""Kein Test nutzt SQLites Echtzeit (#557): Die Testuhr (#519) friert nur die Python-Zeit ein. Wer Zeiten in SQL setzt, nimmt `testuhr.vor(tage)`."""
import re
from pathlib import Path

import testuhr

# Nur SQL-Aufrufe: `strftime(…, 'now', …)`, `datetime('now')`, `date('now')`, `unixepoch(…)`, CURRENT_TIMESTAMP/-DATE/-TIME.
ECHTZEIT = re.compile(r"""\b(?:strftime|datetime|date|time|julianday)\s*\([^)]*['"](?:now|localtime)['"]|\bunixepoch\s*\(|\bCURRENT_(?:TIMESTAMP|DATE|TIME)\b""", re.I)


def test_kein_test_nutzt_sqlite_echtzeit():
    treffer = []
    for datei in sorted(Path(__file__).parent.glob("*.py")):
        if datei.name == Path(__file__).name:
            continue
        for nr, zeile in enumerate(datei.read_text(encoding="utf-8").splitlines(), 1):
            if ECHTZEIT.search(zeile):
                treffer.append(f"{datei.name}:{nr}: {zeile.strip()[:100]}")
    assert not treffer, "SQLite-Echtzeit in Tests, stattdessen testuhr.vor(tage) nehmen:\n" + "\n".join(treffer)


def test_vor_rechnet_von_der_testuhr():
    assert testuhr.vor(0) == testuhr.TESTUHR.astimezone(testuhr.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    assert testuhr.vor(3) < testuhr.vor(1)
