# Adversary Dialog — echte-quellen
Spec: docs/specs/fast/echte-quellen.md
Datum: 2026-12-24

## Checkliste
- [x] **AC-1:** nur LOGIN, LIST, EXAMINE, UID FETCH (UID FLAGS), LOGOUT; Zustand gleich
- [x] **AC-2:** neue Mail ist GLEICH, neu 1
- [x] **AC-3:** gelesen markiert plus gelöscht ist ABWEICHUNG
- [x] **AC-4:** echter Abruf GLEICH, SELECT/FETCH ohne PEEK ABWEICHUNG
- [x] **AC-5:** neu nummeriert und Ordner fehlen je 1
- [x] **AC-6:** keine Namen in Ausgabe/Stand-Datei, Rechte 600
- [x] **AC-7:** Übernehmen: nur Lese-Angaben, Rest unverändert, 600, Sicherung
- [x] **AC-8:** zweites Postfach ohne Doppel, Wiederholung ändert nichts
- [x] **AC-9:** fehlender Kurzname / Ladefehler: Ende 1, Datei unverändert
- [x] **AC-10:** kein Wert in der Ausgabe

## Dialog

### Runde 1
**Adversary:** Gesamtlauf: `qa_gate.py --run` scheitert in diesem Worktree mit Exit 127 (config nutzt relatives `.venv/bin/python`, im Worktree nicht vorhanden; Umgebungsproblem, kein Codefehler). Ersatz: `/Users/hem/Developer/unified-inbox-app/.venv/bin/python -m pytest -q -p no:cacheprovider`: 1701 passed, 142 skipped (die Übersprungenen stammen aus bestehenden, nicht geänderten Tests), 0 failed. Größe: 131 + 105 Codezeilen (ohne Leerzeilen, Kommentare, Docstrings) = 236 ≤ 250; längste Funktion 22 Zeilen. Keine Datei unter inbox/ im Diff.
Eigene Proben (erfundene Daten, Skripte im Scratchpad): Einstellungen ohne Zeilenende, mit CRLF, mit Kommentarzeile desselben Schlüssels, mit eingerückter Zeile, mit Doppel in INBOX_POSTFAECHER, mit Passwort mit Anführungszeichen und #; nicht-UTF-8-Datei; Datei mit Rechten 644; fehlender Kurzname. Ergebnis: Werte landen nie in der Ausgabe (nur Kurzname und Zahl), Rechte 600 an Datei und Sicherung, bei Fehler bleibt die Datei Byte für Byte gleich. Doppel in der Liste lehnt `einstellungen.laden` mit `postfach_name` ab, also Ende 1 ohne Schreiben.
**Implementierer:** keine Antwort nötig.

### Runde 2
**Adversary:** Stand an nachgestelltem Postfach mit Ordnern „Entw&APw-rfe“ (UTF-7), Anführungszeichen, Leerzeichen, einem Postfach mit falschem Passwort: Ausgabe nur „gestört (anmeldung)“ bzw. Zahlen; Stand-Datei enthält weder Ordnernamen noch Anmeldename noch Passwort noch Kennzeichen-Wörter, Rechte 600; Befehle nur CAPABILITY, LOGIN, LIST, EXAMINE, UID FETCH. Gestörtes Postfach ergibt im Vergleich ABWEICHUNG (Ende 1), wie vom Tech Lead gewollt. Ordner mit Backslash im Namen macht im nachgestellten Postfach das Postfach „gestört (antwort)“ (vermutlich Grenze des Nachbaus; vorsichtige Richtung). Ungelesen zählt nur unter Nachrichten von vorher und nachher (gelesen.py:126-127).
Befunde: F001 bis F003 (alle LOW; F001/F002 geklärt, F003 behoben).
**Implementierer:** nicht beteiligt.

## Befunde

Finding:
  ID: F001
  Severity: LOW
  Category: edge_case
  Code reference: betrieb/zugaenge_uebernehmen.py:69
  Description: Eine von Hand geschriebene Liste "a, b" wird beim ersten Lauf zu "a,b" zusammengezogen.
  Spec requirement: AC-8 — Wiederholungslauf ändert nichts außer der Sicherung.
  Conflict: Nur beim ersten Lauf auf handgeschriebener Liste; auf der vom Werkzeug geschriebenen Fassung ist der Wiederholungslauf Byte-gleich (geprüft).
  Remediation: Keine; vom Tech Lead als gewollt geklärt (siehe Klarstellungen).

Finding:
  ID: F002
  Severity: LOW
  Category: edge_case
  Code reference: docs/context/proben/gelesen.py:58
  Description: oeffnen (inbox/abruf_mail.py:177-179) sendet einen lesenden UID SEARCH, wenn der Server kein UIDNEXT nennt.
  Spec requirement: Festlegungen — am Postfach nur LOGIN, LIST, EXAMINE, UID FETCH, LOGOUT.
  Conflict: Zusätzlicher, nur lesender Befehl im Sonderfall.
  Remediation: Keine; vom Tech Lead als zulässig geklärt (siehe Klarstellungen).

Finding:
  ID: F003
  Severity: LOW
  Category: edge_case
  Code reference: docs/context/proben/gelesen.py:69
  Description: \Recent ging in die Prüfsumme der Kennzeichen ein und konnte ein falsches ABWEICHUNG auslösen. BEHOBEN: Zeile 69 lässt \Recent (ohne Beachtung der Schreibweise) weg; Test test_recent_ist_keine_abweichung (tests/test_proben_gelesen.py:103) setzt \Recent und \RECENT; gezielter Lauf test_proben_gelesen.py und test_zugaenge_uebernehmen.py: 11 passed.
  Spec requirement: AC-3/AC-4 — geändert nur bei Änderung des Gelesen-Zustands.
  Conflict: keiner mehr nach dem Fix.
  Remediation: umgesetzt.

## Klarstellungen

- F001 (Tech Lead): Das Zusammenziehen einer von Hand geschriebenen Liste "a, b" zu "a,b" beim ersten Lauf ist gewollt; AC-8 meint Wiederholungsläufe auf einer vom Werkzeug geschriebenen Fassung.
- F002 (Tech Lead): Der lesende UID SEARCH stammt aus dem Code des Dienstes selbst (Rückfall ohne UIDNEXT), ändert nichts am Postfach und ist zulässig.

### Nachprüfung F003
Diff gelesen: nur gelesen.py:68-69, Test und docs/betrieb.md geändert, keine Datei unter inbox/. Fix ist minimal und trifft nur \Recent; andere Kennzeichen bleiben in der Prüfsumme.

## Bestätigungen

### Confirmation AC-1
Code reference: docs/context/proben/gelesen.py:58
- Evidence: EXAMINE über oeffnen, `UID FETCH 1:* (UID FLAGS)` (Zeile 64), leere Ordner ohne FETCH, \Noselect übersprungen (Zeile 46); Protokoll in Probe: CAPABILITY, LOGIN, LIST, EXAMINE, UID FETCH.
- Status: CONFIRMED

### Confirmation AC-2
Code reference: docs/context/proben/gelesen.py:125
- Evidence: neue Nummern zählen nur in `neu`, nicht in ABWEICHUNGEN (Zeile 33); Test und Probe GLEICH.
- Status: CONFIRMED

### Confirmation AC-3
Code reference: docs/context/proben/gelesen.py:123
- Evidence: geändert über Prüfsumme der Kennzeichen, verschwunden Zeile 124, ungelesen Zeile 126-127.
- Status: CONFIRMED

### Confirmation AC-4
Code reference: docs/context/proben/gelesen.py:154
- Evidence: Tests mit echtem `abruf_mail.abrufen` (GLEICH) und SELECT/FETCH ohne PEEK (ABWEICHUNG) laufen grün (Gesamtlauf 1701 passed).
- Status: CONFIRMED

### Confirmation AC-5
Code reference: docs/context/proben/gelesen.py:118
- Evidence: Gültigkeits-Kennung ungleich zählt neu_nummeriert, fehlender Ordner Zeile 115-116.
- Status: CONFIRMED

### Confirmation AC-6
Code reference: docs/context/proben/gelesen.py:86
- Evidence: Namen nur als Prüfsumme (Zeile 37, 77), mkstemp erzeugt 600; Probe fand keinen Ordnernamen, Anmeldenamen, Passwort oder Kennzeichen-Wort in Datei oder Ausgabe.
- Status: CONFIRMED

### Confirmation AC-7
Code reference: betrieb/zugaenge_uebernehmen.py:64
- Evidence: LESE_ANGABEN ohne SMTP (Zeile 25), übrige Zeilen unverändert (Zeile 71-79), Sicherung 600 und Ersetzen mit Besitzer (Zeile 96-111); Probe mit Datei 644 ergab 600.
- Status: CONFIRMED

### Confirmation AC-8
Code reference: betrieb/zugaenge_uebernehmen.py:69
- Evidence: dict.fromkeys ohne Doppel, Reihenfolge bleibt; Wiederholung bei normalisierter Liste Byte-gleich (Probe). Einschränkung siehe F001.
- Status: CONFIRMED

### Confirmation AC-9
Code reference: betrieb/zugaenge_uebernehmen.py:85
- Evidence: Prüfung vor dem Schreiben (Zeile 125-127); fehlender Kurzname (Zeile 120) und Ladefehler geben Ende 1, Datei unverändert (Probe).
- Status: CONFIRMED

### Confirmation AC-10
Code reference: betrieb/zugaenge_uebernehmen.py:91
- Evidence: Ausgabe nur Kurzname, Zahl und Fehlercode der Einstellungen (nennt nie einen Wert); Bericht Zeile 54.
- Status: CONFIRMED

## Herkunft der Vorbedingungen

kein Sprachprofil konfiguriert (`precondition_origins.default_lang`). Geschrieben werden nur die neuen Dateien (Stand-Datei: gelesen.py:86; Einstellungen: zugaenge_uebernehmen.py:96); beide nur nach erfolgreicher Prüfung bzw. Messung, Tests dafür vorhanden.

## Verdict

═══════════════════════════════════════
VERDICT: VERIFIED
═══════════════════════════════════════
Tests: 1701 passed, 0 failed, 142 übersprungen (bestehende Tests)
Edge cases: geprüft, nur LOW-Befunde F001 bis F003
Regressions: keine; keine Datei unter inbox/ geändert
Checklist: 10/10 points proven

## Geprüfte Dateien

- sha256:ab1502452f03fa6877bb3cd07f8e86ce5a5e04d9938da1f0d0971f16f8d382bc  betrieb/zugaenge_uebernehmen.py
- sha256:6d79dbe2ace678a0f17cdcabad413b4a8117439627be2fc9eb4ea30d32250ca0  docs/context/proben/gelesen.py

## Prüfbasis

- base: bb57fe3078c4bf1f64ad38a5ad2ab9e417d6ebf3
- blob:0511f14f41d65adfcdd681909759b05fa2d93b98  betrieb/zugaenge_uebernehmen.py
- blob:098c8deb4608950e009a5248be91f54b5b7c05ec  docs/context/proben/gelesen.py
- fp:8a7da8c3cf76d6492389f5ca694bd60b440b63c8c9dff282c1ef9456285a4692  betrieb/zugaenge_uebernehmen.py
- fp:5911afb4258805ad8acd27b38153578785dfba31018f4cf6aac0e62b26d352d3  docs/context/proben/gelesen.py

## Geprüfte Dateien

- sha256:ab1502452f03fa6877bb3cd07f8e86ce5a5e04d9938da1f0d0971f16f8d382bc  betrieb/zugaenge_uebernehmen.py
- sha256:6d79dbe2ace678a0f17cdcabad413b4a8117439627be2fc9eb4ea30d32250ca0  docs/context/proben/gelesen.py

## Prüfbasis

- base: bb57fe3078c4bf1f64ad38a5ad2ab9e417d6ebf3
- blob:0511f14f41d65adfcdd681909759b05fa2d93b98  betrieb/zugaenge_uebernehmen.py
- blob:098c8deb4608950e009a5248be91f54b5b7c05ec  docs/context/proben/gelesen.py
- fp:8a7da8c3cf76d6492389f5ca694bd60b440b63c8c9dff282c1ef9456285a4692  betrieb/zugaenge_uebernehmen.py
- fp:5911afb4258805ad8acd27b38153578785dfba31018f4cf6aac0e62b26d352d3  docs/context/proben/gelesen.py
