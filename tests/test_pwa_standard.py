"""PWA-Standard im Projekt (#483): Kopien, Einstellungen, Verweis in der CLAUDE.md und Hinweis-Schritt in der CI."""
import json
import re
import subprocess
import sys
from pathlib import Path

WURZEL = Path(__file__).resolve().parent.parent
BEKANNTE_MERKMALE = {"lesen-ohne-netz", "schreiben-ohne-netz", "mitteilungen", "claude", "mehrere-nutzer"}


def test_kopie_des_standards_und_pruefskript_liegen_im_projekt():
    standard = (WURZEL / "docs/pwa-standard.md").read_text(encoding="utf-8")
    assert "PWA-01" in standard and "Fassung" in standard
    assert (WURZEL / "docs/pwa_pruefen.py").is_file()


def test_einstellungen_sind_gueltig_und_auf_dem_stand_des_standards():
    einstellungen = json.loads((WURZEL / "docs/pwa-standard.json").read_text(encoding="utf-8"))
    fassung = int(re.search(r"Fassung (\d+)", (WURZEL / "docs/pwa-standard.md").read_text(encoding="utf-8"))[1])
    assert einstellungen["fassung"] >= fassung
    assert set(einstellungen["merkmale"]) <= BEKANNTE_MERKMALE
    assert {"lesen-ohne-netz", "mitteilungen", "claude"} <= set(einstellungen["merkmale"])
    for ausnahme in einstellungen["ausnahmen"]:
        assert all(ausnahme.get(feld) for feld in ("kennung", "grund", "seit", "beleg"))


def test_claude_md_verweist_auf_den_standard():
    text = (WURZEL / "CLAUDE.md").read_text(encoding="utf-8")
    assert "docs/pwa-standard.md" in text and "docs/pwa-standard.json" in text


def test_ci_fuehrt_das_pruefskript_nur_als_hinweis_aus():
    ablauf = (WURZEL / ".github/workflows/tests.yml").read_text(encoding="utf-8")
    assert "python3 docs/pwa_pruefen.py ." in ablauf
    assert "--streng" not in ablauf


def test_pruefskript_laeuft_durch_ohne_hinweise_zur_kopie():
    lauf = subprocess.run([sys.executable, "-I", str(WURZEL / "docs/pwa_pruefen.py"), str(WURZEL)],
                          capture_output=True, text=True, timeout=120)
    assert lauf.returncode == 0, lauf.stderr
    assert "PWA-01" in lauf.stdout
    assert "Fehler:" not in lauf.stdout
    assert "Hinweis: docs/pwa-standard" not in lauf.stdout
