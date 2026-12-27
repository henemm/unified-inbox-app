"""Legt fest, welche Kalender-Konten für Meets und Heute zählen (#412). Jede Änderung steht im Verlauf der Instanz.

Am Server als Dienstnutzer, im Ordner der Software:
    python betrieb/meets_kalender_setzen.py <Datenbank> kurzname [kurzname ...]

Die genannten Kalender-Konten zählen, alle übrigen Kalender-Konten zählen nicht mehr. Ohne Kurznamen passiert nichts
(Vorgabe der Instanz: alle zählen). Ausgegeben werden nur Kurznamen und Zahlen, nie Inhalte.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from inbox.speicher import Speicher  # noqa: E402


def setzen(speicher: Speicher, kurznamen: list[str]) -> dict[str, bool]:
    kalender = {k["kurzname"]: k for k in speicher.konten() if k["kanal"] == "kalender"}
    unbekannt = [n for n in kurznamen if n not in kalender]
    if unbekannt or not kurznamen:
        raise SystemExit("Kein Kalender-Konto mit dem Kurznamen: " + ", ".join(unbekannt or ["(keiner angegeben)"]))
    return {n: speicher.konto_fuer_meets(k["id"], n in kurznamen)["fuer_meets"] for n, k in kalender.items()}


def main(argumente: list[str]) -> int:
    if len(argumente) < 2:
        print(__doc__)
        return 2
    speicher = Speicher(argumente[0])
    try:
        for name, zaehlt in setzen(speicher, argumente[1:]).items():
            print(f"{name}: {'zählt' if zaehlt else 'zählt nicht'}")
    finally:
        speicher.schliessen()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
