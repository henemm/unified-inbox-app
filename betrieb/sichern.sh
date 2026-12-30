#!/usr/bin/env bash
# Tägliche Sicherung der Datenbank der Unified Inbox: über die Backup-Schnittstelle von SQLite, geprüft, mit age
# verschlüsselt, die letzten Stände behalten, eine Kopie außerhalb des Servers, dann die Erfolgsmeldung.
# Läuft als root über den Zeitgeber inbox-sicherung.timer (docs/betrieb.md, „Sicherung und Wiederherstellung“).
#
#   sichern.sh --ordner <ORDNER>
#
# Die Einstellungen kommen aus der Umgebung (systemd reicht sie aus sicherung.env durch, Vorlage sicherung.beispiel):
#   INBOX_SICHERUNG_EMPFAENGER     öffentlicher Schlüssel von age („age1…“); der private liegt nicht auf dem Server
#   INBOX_SICHERUNG_KOPIE_BEFEHL   voller Pfad eines Programms, das die verschlüsselte Datei (erstes Argument) nach
#                                  außerhalb des Servers bringt und nur dann mit 0 endet, wenn es die Kopie geprüft hat
#   INBOX_SICHERUNG_MELDUNG        Überwachungs-Adresse (https), die nach geprüfter Sicherung und Kopie aufgerufen wird
#   INBOX_SICHERUNG_BEHALTEN       wie viele Stände auf dem Server bleiben (sonst 14)
#   INBOX_SICHERUNG_ABLAGE         voller Pfad des Ordners für die verschlüsselten Stände (sonst sicherung/taeglich), etwa
#                                  auf einer anderen Platte; der Klartext bleibt immer im Ordner der Instanz
#
# Ausgang: 0 gesichert, kopiert und gemeldet; 1 sonst. Ohne 0 geht keine Erfolgsmeldung hinaus.
# Im Ordner der Instanz: daten/inbox.sqlite (gehört dem Dienst), sicherung/taeglich/inbox-<Zeit>.sqlite.age (nur root),
# sicherung/bestand/bis-<Tag>.sqlite (einzelne Sicherung, wird nach dem Tag gelöscht).
set -euo pipefail

warnung() { printf '%s\n' "$*" >&2; }
abbruch() { warnung "Fehler: $*"; exit 1; }

# UTC mit Millisekunden, etwa 20260102T030405006Z; ohne das Programm date (siehe aktualisieren.sh).
zeitstempel() {
    local jetzt=$EPOCHREALTIME bruch
    bruch=${jetzt#*[.,]}
    TZ=UTC printf '%(%Y%m%dT%H%M%S)T%sZ' "${jetzt%[.,]*}" "${bruch:0:3}"
}

# Über die Backup-Schnittstelle von SQLite, damit auch der Inhalt des Journals (-wal) mitkommt; danach geprüft.
datenbank_sichern() {
    python3 -I - "$DB" "$1" <<'PYTHON'
import sqlite3
import sys
from contextlib import closing
from pathlib import Path

quelle, ziel = (Path(p).as_uri() for p in sys.argv[1:3])
try:
    with closing(sqlite3.connect(quelle + "?mode=rw", uri=True)) as q, closing(sqlite3.connect(ziel, uri=True)) as z:
        q.backup(z)
        ergebnis = z.execute("PRAGMA integrity_check").fetchone()[0]
except sqlite3.Error as f:
    sys.exit(f"Datenbank nicht lesbar: {f}")
if ergebnis != "ok":
    sys.exit("Die Prüfung der Sicherung (integrity_check) ist nicht in Ordnung.")
PYTHON
}

# Einzelne Sicherungen mit Ablauftag im Namen (sicherung/bestand/bis-JJJJMMTT.sqlite, #718): Nach dem Tag gehen sie weg.
bestand_aufraeumen() {
    local eintrag tag heute
    heute=$(zeitstempel)
    for eintrag in "$ORDNER"/sicherung/bestand/bis-*.sqlite; do
        tag=${eintrag##*/bis-} tag=${tag%.sqlite}
        [[ "$tag" =~ ^[0-9]{8}$ ]] || continue
        [[ ! "$tag" < "${heute:0:8}" ]] || rm -f -- "$eintrag" || warnung "Abgelaufene Sicherung ließ sich nicht löschen: $eintrag"
    done
}

ende() {
    local code=$?
    trap - EXIT
    set +e
    [ -z "$ARBEIT" ] || rm -rf -- "$ARBEIT"
    exit "$code"
}

main() {
    ORDNER="${INBOX_ORDNER:-}" ARBEIT=""
    while [ $# -gt 0 ]; do
        [ $# -ge 2 ] || abbruch "Angabe ohne Wert: $1"
        case "$1" in
            --ordner) ORDNER="$2" ;;
            *) abbruch "Unbekannte Angabe: $1" ;;
        esac
        shift 2
    done
    ORDNER="${ORDNER%/}"
    [[ "$ORDNER" == /* ]] || abbruch "Der Ordner der Instanz fehlt oder ist kein voller Pfad (--ordner)."
    local empfaenger="${INBOX_SICHERUNG_EMPFAENGER:-}" kopie="${INBOX_SICHERUNG_KOPIE_BEFEHL:-}"
    local meldung="${INBOX_SICHERUNG_MELDUNG:-}" behalten="${INBOX_SICHERUNG_BEHALTEN:-14}"
    [[ "$empfaenger" == age1* ]] || abbruch "INBOX_SICHERUNG_EMPFAENGER fehlt oder ist kein öffentlicher age-Schlüssel (age1…)."
    local ablage="${INBOX_SICHERUNG_ABLAGE:-$ORDNER/sicherung/taeglich}"
    [[ "$ablage" == /*[!/]* ]] || abbruch "INBOX_SICHERUNG_ABLAGE ist kein voller Pfad."
    { [[ "$kopie" == /* ]] && [ -x "$kopie" ]; } || abbruch "INBOX_SICHERUNG_KOPIE_BEFEHL fehlt oder ist kein ausführbares Programm mit vollem Pfad."
    [[ "$meldung" == https://* ]] || abbruch "INBOX_SICHERUNG_MELDUNG fehlt oder ist keine https-Adresse."
    [[ "$behalten" =~ ^[1-9][0-9]*$ ]] || abbruch "INBOX_SICHERUNG_BEHALTEN ist keine Zahl ab 1."
    command -v age > /dev/null || abbruch "Das Programm age fehlt (Ubuntu: apt install age)."
    DB="$ORDNER/daten/inbox.sqlite"
    { [ ! -L "$ORDNER/daten" ] && [ ! -L "$DB" ]; } || abbruch "Datenordner oder Datenbank ist ein Verweis."
    [ -f "$DB" ] || abbruch "Die Datenbank $DB gibt es nicht."
    umask 077
    trap ende EXIT
    trap 'exit 143' TERM
    trap 'exit 130' INT
    trap 'exit 129' HUP

    bestand_aufraeumen
    local ziel
    install -d -m 700 -- "$ORDNER/sicherung" "$ablage"
    ARBEIT=$(mktemp -d -- "$ORDNER/sicherung/.arbeit.XXXXXX")
    datenbank_sichern "$ARBEIT/inbox.sqlite" || abbruch "Die Datenbank ließ sich nicht sichern."
    # Der Klartext liegt nur im Arbeitsordner und verschwindet beim Ende, auch bei Abbruch.
    age -r "$empfaenger" -o "$ARBEIT/inbox.sqlite.age" -- "$ARBEIT/inbox.sqlite" || abbruch "Die Verschlüsselung ist gescheitert."
    [ "$(head -c 14 -- "$ARBEIT/inbox.sqlite.age")" = "age-encryption" ] || abbruch "Die verschlüsselte Datei ist keine age-Datei."
    ziel="$ablage/inbox-$(zeitstempel).sqlite.age"
    # Liegt die Ablage auf einer anderen Platte, ist das Verschieben ein Kopieren: erst unter fremdem Namen, nie halb.
    mv -- "$ARBEIT/inbox.sqlite.age" "$ablage/.teil"
    mv -- "$ablage/.teil" "$ziel"
    rm -rf -- "$ARBEIT"
    ARBEIT=""

    local eintrag staende=()
    for eintrag in "$ablage"/inbox-*.sqlite.age; do
        [ ! -e "$eintrag" ] || staende+=("$eintrag")
    done
    while [ "${#staende[@]}" -gt "$behalten" ]; do  # der Name beginnt mit der Zeit, der älteste steht vorn
        rm -f -- "${staende[0]}"
        staende=("${staende[@]:1}")
    done

    "$kopie" "$ziel" || abbruch "Die Kopie außerhalb des Servers ist gescheitert; die Sicherung liegt noch hier: $ziel"
    curl -fsS --max-time 30 -o /dev/null -- "$meldung" || abbruch "Die Erfolgsmeldung ließ sich nicht senden."
    printf 'Gesichert, kopiert und gemeldet: %s\n' "${ziel##*/}"
}

main "$@"
exit
