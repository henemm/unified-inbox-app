#!/usr/bin/env bash
# Bringt eine Instanz der Unified Inbox auf einen neuen Stand und geht zurück, wenn er nicht gesund ist.
# Läuft als root (docs/betrieb.md, „Aktualisieren“); taugt auch für den ersten Start.
#
#   aktualisieren.sh --ordner <ORDNER> [--dienst inbox] [--benutzer inbox] [--stand origin/main]
#                    [--gesundheit 127.0.0.1:8747]
#
# Dieselben Angaben gehen über die Umgebung: INBOX_ORDNER, INBOX_DIENST, INBOX_BENUTZER, INBOX_STAND,
# INBOX_GESUNDHEIT; dazu INBOX_WARTEZEIT (Sekunden bis zur Gesundheit, sonst 30).
#
# Im Ordner der Instanz:
#   software/            git-Klon, gehört root
#   python               Verweis auf python-<Prüfwert der requirements-betrieb.txt>, je Fassung eine Umgebung;
#                        mit -2, -3 … dahinter, wenn die laufende unfertig war und daneben neu gebaut wurde
#   daten/inbox.sqlite   gehört dem Benutzer des Dienstes
#   sicherung/           Datenbank vor jeder Aktualisierung, die letzten 5, nur für root
#
# Die Vorlagen unter betrieb/ (inbox.service, nginx-inbox.conf, nginx-inbox-zone.conf) spielt das Skript nie ein: Instanzeigene
# Werte stehen darin. Ändert sich eine, schreibt es nach dem Einspielen die Datei <ORDNER>/vorlage-geaendert (je Zeile ein
# Name, für jeden lesbar, bleibt bis zur Übernahme) und gibt „VORLAGE GEÄNDERT: …“ aus; der Ausgang bleibt 0. Beim ersten
# Lauf wird nur der Stand der Vorlagen gemerkt (<ORDNER>/vorlagen.pruefwert). Wer die Vorlage durchgesehen und von Hand
# eingespielt hat, bestätigt mit `aktualisieren.sh --ordner <ORDNER> --vorlage-uebernommen`.
#
# Ausgang: 0 neuer Stand läuft oder nichts zu tun; 1 nicht eingespielt, der alte Zustand gilt; 2 auch der Rückweg ist
# gescheitert, bitte von Hand nachsehen.
set -euo pipefail

meldung() { printf '%s\n' "$*"; }
warnung() { printf '%s\n' "$*" >&2; }
abbruch() { warnung "Fehler: $*"; exit 1; }

gesund() {
    systemctl is-active --quiet "$DIENST" || return 1
    curl -fsS --noproxy '*' --max-time 3 "http://$GESUNDHEIT/api/gesundheit" 2>/dev/null | grep -qE '"ok": *true'
}

warten_bis_gesund() {
    local ende=$((SECONDS + WARTEZEIT))
    until gesund; do
        [ "$SECONDS" -lt "$ende" ] || return 1
        sleep 1
    done
}

# UTC mit Millisekunden, etwa 20260102T030405006Z. Ohne das Programm date: Das von Ubuntu 26.04 (uutils) verliert bei
# %3N führende Nullen, dann sortieren Sicherungen derselben Sekunde falsch und das Aufräumen löscht die falsche.
zeitstempel() {
    local jetzt=$EPOCHREALTIME bruch  # Sekunden, Punkt oder Komma je nach Sprache, sechs Stellen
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

verweis_setzen() {
    ln -sfn -- "$1" "$ORDNER/python.neu" && mv -Tf -- "$ORDNER/python.neu" "$ORDNER/python"
}

datenbank_zurueck() {
    if [ -z "$SICHERUNG" ]; then  # vorher gab es keine: Was da ist, hat erst der neue Stand angelegt
        rm -f -- "$DB" "$DB-wal" "$DB-shm"
        return $?  # ohne Angabe gälte in einer Falle (trap) der Ausgang von davor
    fi
    # Erst vollständig daneben legen: Reicht der Platz nicht, bleibt die vorhandene Datei stehen.
    rm -f -- "$DB.zurueck" \
        && cp -- "$SICHERUNG" "$DB.zurueck" \
        && chown -- "$DB_BESITZER" "$DB.zurueck" \
        && chmod -- "$DB_RECHTE" "$DB.zurueck" \
        && rm -f -- "$DB-wal" "$DB-shm" \
        && mv -Tf -- "$DB.zurueck" "$DB"
}

# Alter Stand, alter Verweis, alte Datenbank. Die Datenbank gehört dazu, weil der neue Stand ihre Schemastufe angehoben
# haben kann und der alte sie dann nicht mehr öffnet. Läuft ohne „set -e“; jeder Schritt meldet sich selbst.
rueckweg() {
    meldung "Zurück auf den alten Stand ${ALT:0:12} …"
    systemctl stop "$DIENST" || { warnung "Der Dienst lässt sich nicht anhalten."; return 1; }
    git -C "$SOFTWARE" checkout --quiet --force --detach "$ALT" || { warnung "Der alte Stand lässt sich nicht holen."; return 1; }
    if [ "$NEU_GESTARTET" = ja ]; then
        datenbank_zurueck || { warnung "Die Datenbank ließ sich nicht zurückholen; Sicherung: ${SICHERUNG:-keine}"; return 1; }
    fi
    if [ -z "$ALT_PYTHON" ]; then
        rm -f -- "$ORDNER/python"
        meldung "Vorher war nichts eingerichtet; der Dienst bleibt aus."
        return 0
    fi
    verweis_setzen "$ALT_PYTHON" || { warnung "Der Verweis python lässt sich nicht zurückstellen."; return 1; }
    "$ORDNER/python/bin/python" -m compileall -q "$SOFTWARE/inbox" || true
    systemctl start "$DIENST" || { warnung "Der alte Stand startet nicht."; return 1; }
    warten_bis_gesund || { warnung "Auch der alte Stand antwortet nicht."; return 1; }
    meldung "Der alte Stand läuft wieder."
}

# Läuft bei jedem Ende, auch bei Abbruch von außen.
ende() {
    local code=$?
    trap - EXIT
    trap '' INT TERM HUP PIPE
    set +e
    [ -z "$UNFERTIG" ] || rm -rf -- "$UNFERTIG"
    [ -z "$ZWISCHEN" ] || rm -rf -- "$ZWISCHEN"
    if [ "$ANGEHALTEN" = ja ]; then
        [ "$code" -ne 0 ] || code=1
        if ! rueckweg; then
            warnung "Fehler: Der Rückweg ist gescheitert, bitte von Hand nachsehen: systemctl status $DIENST"
            code=2
        else
            warnung "Fehler: Die Aktualisierung ist gescheitert, es gilt der alte Zustand."
        fi
    fi
    exit "$code"
}

umgebung_fertig() {
    [ -e "$ORDNER/$1/.fertig" ] && "$ORDNER/$1/bin/python" -m pip --version > /dev/null 2>&1
}

# Zeigt der Verweis „python“ auf diese Umgebung (auch, wenn es sie nicht mehr gibt)?
umgebung_laeuft() {
    [ "$(readlink -m -- "$ORDNER/$1")" = "$(readlink -m -- "$ORDNER/python")" ]
}

# Ist das eine Umgebung für die Pakete des neuen Stands, mit oder ohne Zähler?
umgebung_passt() {
    [[ "$1" == "$PAKETE" || "$1" == "$PAKETE"-* ]]
}

# Bestimmt NEU_PYTHON: eine fertige Umgebung mit denselben Paketen, zuerst die laufende; sonst wird eine gebaut, solange
# der alte Stand noch läuft. Die laufende bleibt dabei immer unberührt, auch wenn sie unfertig ist. Die Datei .fertig
# steht erst am Schluss darin.
umgebung_bauen() {
    local eintrag nummer=2
    for eintrag in "$ORDNER/$ALT_PYTHON" "$ORDNER/$PAKETE" "$ORDNER/$PAKETE"-*; do
        NEU_PYTHON="${eintrag##*/}"
        if umgebung_passt "$NEU_PYTHON" && umgebung_fertig "$NEU_PYTHON"; then
            return 0
        fi
    done
    NEU_PYTHON="$PAKETE"
    while umgebung_laeuft "$NEU_PYTHON"; do
        NEU_PYTHON="$PAKETE-$nummer"
        nummer=$((nummer + 1))
    done
    meldung "Umgebung $NEU_PYTHON wird gebaut …"
    UNFERTIG="$ORDNER/$NEU_PYTHON"
    rm -rf -- "$UNFERTIG"
    python3 -m venv "$UNFERTIG" || abbruch "Die Umgebung $NEU_PYTHON ließ sich nicht anlegen."
    # Nur fertige Pakete: Beim Einspielen läuft so kein fremder Code als root.
    "$UNFERTIG/bin/python" -m pip install --quiet --no-cache-dir --disable-pip-version-check --only-binary :all: \
        -r "$ZWISCHEN/requirements.txt" || abbruch "Die Pakete für $NEU_PYTHON ließen sich nicht einspielen."
    touch "$UNFERTIG/.fertig"
    UNFERTIG=""
}

aufraeumen() {
    local eintrag sicherungen=()
    for eintrag in "$ORDNER"/sicherung/inbox-*.sqlite; do
        [ ! -e "$eintrag" ] || sicherungen+=("$eintrag")
    done
    while [ "${#sicherungen[@]}" -gt 5 ]; do  # der Name beginnt mit der Zeit, die älteste steht vorn
        rm -f -- "${sicherungen[0]}"
        sicherungen=("${sicherungen[@]:1}")
    done
    # Bleibt die Umgebung dieselbe, ist die „vorige“ nicht bekannt; dann bleibt alles liegen.
    [ "$NEU_PYTHON" != "$ALT_PYTHON" ] || return 0
    for eintrag in "$ORDNER"/python-*; do
        case "${eintrag##*/}" in
            "$NEU_PYTHON" | "${ALT_PYTHON##*/}") ;;
            *) [ ! -d "$eintrag" ] || rm -rf -- "$eintrag" ;;
        esac
    done
}

VORLAGEN=(inbox.service nginx-inbox.conf nginx-inbox-zone.conf)

# „<Name> <Prüfwert>“ je Vorlage des laufenden Stands.
vorlagen_werte() {
    local name
    for name in "${VORLAGEN[@]}"; do
        [ -f "$SOFTWARE/betrieb/$name" ] || continue
        printf '%s %s\n' "$name" "$(sha256sum < "$SOFTWARE/betrieb/$name" | cut -c1-16)"
    done
}

# Vergleicht die Vorlagen mit dem Stand, den jemand zuletzt durchgesehen hat; ändert nichts an der Instanz außer den
# beiden Dateien. Mit „uebernehmen“ gilt der jetzige Stand als durchgesehen.
vorlagen_pruefen() {
    local pruefwert="$ORDNER/vorlagen.pruefwert" marke="$ORDNER/vorlage-geaendert" jetzt geaendert
    jetzt=$(vorlagen_werte)
    if [ "${1:-}" = uebernehmen ] || [ ! -f "$pruefwert" ]; then
        printf '%s\n' "$jetzt" > "$pruefwert.neu" && mv -f -- "$pruefwert.neu" "$pruefwert" && rm -f -- "$marke"
        return
    fi
    geaendert=$(comm -13 <(sort "$pruefwert") <(printf '%s\n' "$jetzt" | sort) | cut -d' ' -f1)
    if [ -z "$geaendert" ]; then
        rm -f -- "$marke"
        return
    fi
    printf '%s\n' "$geaendert" > "$marke.neu" && chmod 644 -- "$marke.neu" && mv -f -- "$marke.neu" "$marke"
    meldung "VORLAGE GEÄNDERT: $(printf '%s' "$geaendert" | paste -sd, - | sed 's/,/, /g') – wird nicht eingespielt, bitte durchsehen und von Hand übernehmen (docs/betrieb.md)."
}

main() {
    UEBERNEHMEN=nein
    ORDNER="${INBOX_ORDNER:-}" DIENST="${INBOX_DIENST:-inbox}" BENUTZER="${INBOX_BENUTZER:-inbox}"
    STAND="${INBOX_STAND:-origin/main}" GESUNDHEIT="${INBOX_GESUNDHEIT:-127.0.0.1:8747}" WARTEZEIT="${INBOX_WARTEZEIT:-30}"
    while [ $# -gt 0 ]; do
        if [ "$1" = --vorlage-uebernommen ]; then UEBERNEHMEN=ja; shift; continue; fi
        [ $# -ge 2 ] || abbruch "Angabe ohne Wert: $1"
        case "$1" in
            --ordner) ORDNER="$2" ;;
            --dienst) DIENST="$2" ;;
            --benutzer) BENUTZER="$2" ;;
            --stand) STAND="$2" ;;
            --gesundheit) GESUNDHEIT="$2" ;;
            *) abbruch "Unbekannte Angabe: $1" ;;
        esac
        shift 2
    done
    ORDNER="${ORDNER%/}"
    [[ "$ORDNER" == /* ]] || abbruch "Der Ordner der Instanz fehlt oder ist kein voller Pfad (--ordner)."
    [[ "$STAND" != -* ]] || abbruch "Ungültiger Stand: $STAND"
    [[ "$WARTEZEIT" =~ ^[0-9]+$ ]] || abbruch "INBOX_WARTEZEIT ist keine Zahl."
    SOFTWARE="$ORDNER/software" DB="$ORDNER/daten/inbox.sqlite"
    ALT="" ALT_PYTHON="" SICHERUNG="" UNFERTIG="" ZWISCHEN="" ANGEHALTEN=nein NEU_GESTARTET=nein
    [ -d "$SOFTWARE/.git" ] || abbruch "$SOFTWARE ist kein git-Klon."
    id -- "$BENUTZER" > /dev/null 2>&1 || abbruch "Den Benutzer $BENUTZER gibt es nicht."
    [ -L "$ORDNER/python" ] || [ ! -e "$ORDNER/python" ] || abbruch "$ORDNER/python ist kein Verweis."
    # Dateien der Software und der Umgebung muss der Dienst lesen können, egal wie root sonst eingestellt ist.
    umask 022

    exec 9> "$ORDNER/.aktualisieren.lock"
    flock -n 9 || abbruch "Eine andere Aktualisierung läuft gerade."
    if [ "$UEBERNEHMEN" = ja ]; then
        vorlagen_pruefen uebernehmen || abbruch "Der Stand der Vorlagen ließ sich nicht festhalten."
        meldung "Vorlagen als durchgesehen vermerkt."
        return 0
    fi
    trap ende EXIT
    trap 'exit 129' HUP
    trap 'exit 130' INT
    trap 'exit 141' PIPE
    trap 'exit 143' TERM

    # 1. Den neuen Stand bestimmen und alles vorbereiten; der Dienst läuft weiter.
    git -C "$SOFTWARE" fetch --quiet --tags origin
    ALT=$(git -C "$SOFTWARE" rev-parse --verify HEAD)
    NEU=$(git -C "$SOFTWARE" rev-parse --verify --quiet "$STAND^{commit}") || abbruch "Den Stand $STAND gibt es nicht."
    [ ! -L "$ORDNER/python" ] || ALT_PYTHON=$(readlink -- "$ORDNER/python")
    ZWISCHEN=$(mktemp -d)
    git -C "$SOFTWARE" show "$NEU:requirements-betrieb.txt" > "$ZWISCHEN/requirements.txt"
    PAKETE="python-$(sha256sum < "$ZWISCHEN/requirements.txt" | cut -c1-12)"
    if [ "$NEU" = "$ALT" ] && umgebung_passt "$ALT_PYTHON" && gesund; then
        meldung "Stand ${NEU:0:12} läuft schon, nichts zu tun."
        return 0
    fi
    [ -z "$(git -C "$SOFTWARE" status --porcelain --untracked-files=no)" ] || abbruch "In $SOFTWARE ist etwas von Hand geändert."
    # Der Datenordner gehört dem Dienst: Einem Verweis darin folgt root nicht.
    [ ! -L "$ORDNER/daten" ] && [ ! -L "$DB" ] || abbruch "Datenordner oder Datenbank ist ein Verweis."
    umgebung_bauen
    install -d -m 700 -- "$ORDNER/sicherung"
    install -d -m 700 -o "$BENUTZER" -g "$(id -gn -- "$BENUTZER")" -- "$ORDNER/daten"

    # 2. Ab hier führt jeder Fehler über „ende“ auf den alten Stand zurück.
    meldung "Neuer Stand ${NEU:0:12} (bisher ${ALT:0:12}) …"
    ANGEHALTEN=ja
    systemctl stop "$DIENST"
    if [ -e "$DB" ]; then
        DB_BESITZER=$(stat -c %u:%g -- "$DB") DB_RECHTE=$(stat -c %a -- "$DB")
        local ziel
        ziel="$ORDNER/sicherung/inbox-$(zeitstempel)-${ALT:0:12}.sqlite"
        UNFERTIG="$ziel"
        (umask 077; datenbank_sichern "$ziel") || abbruch "Die Datenbank ließ sich nicht sichern."
        UNFERTIG=""
        SICHERUNG="$ziel"
        meldung "Datenbank gesichert: $SICHERUNG"
    fi
    git -C "$SOFTWARE" checkout --quiet --detach "$NEU"
    verweis_setzen "$NEU_PYTHON"
    "$ORDNER/python/bin/python" -m compileall -q "$SOFTWARE/inbox"
    NEU_GESTARTET=ja
    systemctl start "$DIENST"
    warten_bis_gesund || abbruch "Der neue Stand ist nach $WARTEZEIT Sekunden nicht gesund."
    ANGEHALTEN=nein
    meldung "Stand ${NEU:0:12} läuft."
    vorlagen_pruefen || warnung "Der Vergleich der Vorlagen ist gescheitert; der neue Stand läuft."
    aufraeumen || warnung "Aufräumen alter Sicherungen oder Umgebungen ist gescheitert; der neue Stand läuft."
}

# Alles steht in Funktionen: Die Aktualisierung ersetzt diese Datei, während sie läuft.
main "$@"
exit
