#!/usr/bin/env bash
# Stellt eine verschlüsselte Sicherung (sichern.sh) als SQLite-Datei wieder her und prüft sie. Der private Schlüssel
# von age liegt nicht auf dem Server: Er wird nur für diesen Befehl bereitgelegt und danach wieder entfernt.
#
#   wiederherstellen.sh --schluessel <Schlüsseldatei> <Sicherung.sqlite.age> <Ziel.sqlite>
#
# Das Ziel darf noch nicht existieren; die Datei bekommt Rechte 600 und gehört dem, der das Skript ausführt.
# Der laufende Dienst und die Datenbank bleiben unberührt (Ablauf: docs/betrieb.md).
# Ausgang: 0 wiederhergestellt und geprüft; 1 sonst, dann liegt am Ziel nichts.
set -euo pipefail

abbruch() { printf 'Fehler: %s\n' "$*" >&2; exit 1; }

main() {
    local schluessel="" quelle ziel
    arbeit=""  # global: Die Falle (trap) läuft erst nach dem Ende von main
    while [ $# -gt 0 ]; do
        case "$1" in
            --schluessel) [ $# -ge 2 ] || abbruch "Angabe ohne Wert: $1"; schluessel="$2"; shift 2 ;;
            -*) abbruch "Unbekannte Angabe: $1" ;;
            *) break ;;
        esac
    done
    [ $# -eq 2 ] || abbruch "Aufruf: wiederherstellen.sh --schluessel <Schlüsseldatei> <Sicherung.sqlite.age> <Ziel.sqlite>"
    quelle="$1" ziel="$2"
    command -v age > /dev/null || abbruch "Das Programm age fehlt."
    [ -f "$schluessel" ] || abbruch "Die Schlüsseldatei fehlt (--schluessel)."
    [ -f "$quelle" ] || abbruch "Die Sicherung $quelle gibt es nicht."
    { [ ! -e "$ziel" ] && [ ! -L "$ziel" ]; } || abbruch "Das Ziel $ziel gibt es schon; es wird nie überschrieben."
    [ -d "$(dirname -- "$ziel")" ] || abbruch "Der Ordner des Ziels fehlt."
    umask 077
    arbeit=$(mktemp -d -- "$(dirname -- "$ziel")/.wiederherstellen.XXXXXX")
    trap 'rm -rf -- "$arbeit"' EXIT
    age -d -i "$schluessel" -o "$arbeit/inbox.sqlite" -- "$quelle" || abbruch "Die Sicherung ließ sich nicht entschlüsseln."
    python3 -I - "$arbeit/inbox.sqlite" <<'PYTHON' || abbruch "Die entschlüsselte Datei ist keine gesunde Datenbank."
import sqlite3
import sys
from contextlib import closing
from pathlib import Path

try:
    with closing(sqlite3.connect(Path(sys.argv[1]).resolve().as_uri() + "?mode=ro", uri=True)) as db:
        ergebnis = db.execute("PRAGMA integrity_check").fetchone()[0]
except sqlite3.Error as f:
    sys.exit(f"nicht lesbar: {f}")
if ergebnis != "ok":
    sys.exit("integrity_check nicht in Ordnung")
PYTHON
    mv -- "$arbeit/inbox.sqlite" "$ziel"
    printf 'Wiederhergestellt und geprüft: %s\n' "$ziel"
}

main "$@"
