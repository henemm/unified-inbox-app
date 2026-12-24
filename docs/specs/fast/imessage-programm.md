---
entity_id: imessage-programm
type: feature
created: 2026-12-23
updated: 2026-12-23
status: entwurf
workflow: imessage-programm
version: "1.0"
tags: [imessage, imac, chat-db, schieber, tests]
---

# iMessage: Programm auf dem iMac (Issue #48, Paket 10c, Teil von Epic #11)

## Approval

- [ ] Approved

## Purpose

Ein kleines Programm für den iMac liest die Nachrichten-Datenbank (`chat.db`) nur lesend und schiebt Neues in Stapeln an die Annahme auf dem Server (10a). Es meldet sich regelmäßig, auch ohne Neues, damit der Server „still“ (10b) von „nichts Neues“ unterscheiden kann. Es wird in diesem Paket nur gebaut und gegen eine erfundene Datenbank getestet; Dauerbetrieb, App-Hülle und Anleitung folgen in 10d (#49), ein Lauf auf dem echten iMac erst dann mit ausdrücklichem Ja des Betreibers.

## Source

- **Neu:** `imac/__init__.py`, `imac/imessage_schieber.py` (nur Standardbibliothek: `sqlite3`, `urllib`, `json`), `tests/test_imessage_schieber.py` (erfundene `chat.db`, erfundener Server, Anbindung an die echte Annahme).
- **Gelesen, nicht geändert:** `inbox/annahme_imessage.py` (Form von Marke und Stapel, `_einliefern` im Test).

## Festlegungen

| Thema | Festlegung |
|---|---|
| Einstellungen | Umgebungsvariablen `INBOX_ANNAHME_URL` (Adresse der Annahme im privaten Netz), `INBOX_ANNAHME_SCHLUESSEL`, `IMESSAGE_DB` (Standard `~/Library/Messages/chat.db`). Nichts davon steht im Repo. |
| Lesen | Die Datenbank wird nur mit `file:…?mode=ro` (URI) geöffnet; das Programm schreibt nie in sie und markiert nichts als gelesen. |
| Start-Abgleich | Beim Start fragt es die Marke des Servers (`rowid`, `guid`, `rueckblick_ab`). Passt die `guid` der `rowid` in der lokalen Datenbank, geht es ab dieser `rowid` weiter. Ist die Marke leer oder passt die `guid` nicht (Neuaufbau der Datenbank), beginnt es bei der Rückblick-Grenze; Doppelte verhindert der Server über die `guid`. |
| Zeilen | Je Nachricht die Felder der Annahme: `rowid`, `guid`, `chat_identifier`, `style`, `display_name`, `participants`, `handle`, `is_from_me`, `date`, `text`, `attributedBody` (base64, unverändert), `is_reaction` (Typ 2000–3999), `attachments` (`name`, `mime_type`, `total_bytes`). Anhangsinhalte werden nie gelesen. |
| Stapel | Aufsteigend nach `rowid`; höchstens 200 Zeilen und rund 200 KB je Stapel. Eine einzelne Zeile über der Größe wird ohne Text und ohne `attributedBody` geschickt. |
| Vorrücken | Der Lesestand rückt erst vor, wenn der Server den Stapel bestätigt hat (Antwort 200), und zwar bis zur letzten Zeile dieses Stapels (nicht bis zur Marke der Antwort). |
| Lebenszeichen | In jedem Durchgang (Standard alle 60 Sekunden) geht, wenn es nichts Neues gibt, ein leerer Stapel an den Server. |
| Wiederholung | Netzfehler, 429 und 5xx wiederholen denselben Stapel mit wachsender Pause (1 s, verdoppelt, höchstens 300 s). Bei 400/413 wird der Stapel halbiert; eine einzelne Zeile, die der Server ablehnt, wird übersprungen. Der Durchgang endet nie mit einem Absturz. |
| Protokoll | Nur Art und Zahlen (Anzahl Zeilen, Statuscode, Art des Fehlers), nie Text, Namen, Adressen oder Schlüssel. |

## Scope

### Affected Files

| File | Change Type | Description |
|------|-------------|-------------|
| `imac/__init__.py` | CREATE | leeres Paket |
| `imac/imessage_schieber.py` | CREATE | Lesen, Abgleich, Stapel, Wiederholung, Lebenszeichen, Aufruf von der Kommandozeile |
| `tests/test_imessage_schieber.py` | CREATE | Tests gegen eine erfundene Datenbank |

### Estimated Changes

- 2 Dateien App-Code, etwa +200 Zeilen, keine neuen Abhängigkeiten, keine Änderung am Server und keine sichtbare Änderung der Oberfläche (kein neuer Text).

### Nicht in diesem Paket

Hintergrunddienst, App-Hülle, Festplattenvollzugriff und Anleitung (10d, #49); ein Lauf auf dem echten iMac; Senden; Anhangsinhalte; bearbeitete Nachrichten nachführen.

## Sicherheit

- Nur Lesen an der Quelle: Öffnen mit `mode=ro`, Test belegt, dass die Datenbankdatei danach unverändert ist.
- Der Schlüssel steht nur in der Umgebung, nie im Protokoll und nie in Fehlermeldungen.
- Nachrichteninhalte sind Daten: sie gehen nur als JSON-Werte an den Server, nie in Befehle oder Abfragetexte (Abfragen mit gebundenen Parametern).
- Tests nutzen nur erfundene Namen, Nummern und Texte.

## Acceptance Criteria

- **AC-1:** GIVEN eine erfundene `chat.db` mit Einzelchat, Gruppe (Stil 43), Reaktion, Nachricht nur mit `attributedBody`, Nachricht mit zwei Anhängen / WHEN das Programm einen Durchgang gegen die echte Annahme macht / THEN stehen alle Nachrichten außer der Reaktion im Konto, die Richtung stimmt, die Zeit ist richtig, und die Marke des Servers steht auf der höchsten `rowid`.
- **AC-2:** GIVEN die Datenbank wurde geöffnet und gelesen / WHEN der Durchgang endet / THEN ist die Datei byte-gleich zu vorher, und eine Schreibabfrage über dieselbe Verbindungsart scheitert (nur Lesen).
- **AC-3:** GIVEN der Server hat schon bis `rowid` N angenommen (passende `guid`) / WHEN das Programm startet / THEN schickt es nur Zeilen mit `rowid` größer N.
- **AC-4:** GIVEN die Marke des Servers hat eine `guid`, die lokal zu dieser `rowid` nicht passt (Neuaufbau) / WHEN das Programm startet / THEN beginnt es bei der Rückblick-Grenze, schickt nur Zeilen ab dieser Zeit, und der Server zählt schon bekannte als doppelt, ohne dass Nachrichten doppelt im Speicher stehen.
- **AC-5:** GIVEN der Server hat noch nichts / WHEN das Programm startet / THEN schickt es nur Zeilen ab der Rückblick-Grenze, ältere nicht.
- **AC-6:** GIVEN 450 neue Zeilen / WHEN ein Durchgang läuft / THEN gehen drei Stapel zu höchstens 200 Zeilen, aufsteigend nach `rowid`, und jeder Stapel bleibt unter 256 KiB.
- **AC-7:** GIVEN der Server antwortet auf einen Stapel mit einem Fehler (Netz, 429, 500) / WHEN das Programm weiterläuft / THEN rückt der Lesestand nicht vor, derselbe Stapel wird mit wachsender Pause (1, 2, 4 … höchstens 300 Sekunden) wiederholt, und nach dem Erfolg fehlt nichts und nichts steht doppelt.
- **AC-8:** GIVEN der Server lehnt einen Stapel mit 413 ab / WHEN das Programm antwortet / THEN halbiert es den Stapel; lehnt er eine einzelne Zeile ab, wird sie übersprungen und die folgenden gehen durch.
- **AC-9:** GIVEN es gibt nichts Neues / WHEN ein Durchgang läuft / THEN geht ein leerer Stapel an den Server (Lebenszeichen), und ein gestörtes Konto steht danach auf „laeuft“.
- **AC-10:** GIVEN eine einzelne Zeile ist größer als die Stapelgrenze / WHEN sie geschickt wird / THEN geht sie ohne Text und ohne `attributedBody`, der Stapel bleibt unter der Grenze, und die folgenden Zeilen kommen an.
- **AC-11:** GIVEN die Datenbank fehlt, ist gesperrt oder der Schlüssel ist falsch / WHEN ein Durchgang läuft / THEN endet er mit einer Protokollzeile ohne Inhalt, Schlüssel oder Adresse und ohne Absturz; der nächste Durchgang versucht es wieder.
- **AC-12:** GIVEN der Aufruf von der Kommandozeile / WHEN Adresse oder Schlüssel in der Umgebung fehlen / THEN endet das Programm mit einer klaren Meldung, ohne etwas zu lesen oder zu senden.

## Test Plan

Alle Tests in `tests/test_imessage_schieber.py` mit erfundener `chat.db` (im Test aufgebaut, Schema der Nachrichten-Datenbank), erfundenen `attributedBody`-Bytes und einem Übergabeweg, der die echte Annahme (`_einliefern`, Speicher im Arbeitsspeicher) aufruft. Die Wiederholungspausen werden mit einer Ersatzuhr geprüft, ohne zu warten; die HTTP-Schicht mit einem lokalen Testserver aus der Standardbibliothek.

- [ ] Test 1 (AC-1): voller Durchgang gegen die echte Annahme, Konto und Marke geprüft.
- [ ] Test 2 (AC-2): Datei vorher und nachher byte-gleich, Schreiben über `mode=ro` scheitert.
- [ ] Test 3 (AC-3, AC-4, AC-5): Start-Abgleich mit passender, unpassender und leerer Marke.
- [ ] Test 4 (AC-6, AC-10): Stapelgrenzen, aufsteigende Reihenfolge, übergroße Zeile.
- [ ] Test 5 (AC-7, AC-8): Fehlerfolge mit Pausen, Halbieren bei 413, Überspringen einer abgelehnten Zeile.
- [ ] Test 6 (AC-9): Lebenszeichen hebt „gestört“ auf.
- [ ] Test 7 (AC-11, AC-12): Fehlerfälle ohne Inhalt im Protokoll, fehlende Einstellungen.

## Definition of Done

- [ ] Alle Acceptance Criteria durch Tests belegt, Gesamtlauf der Tests grün.
- [ ] Nur Standardbibliothek im Programm; keine neue Abhängigkeit, keine Änderung am Server.
- [ ] Nur erfundene Daten in Tests; im Protokoll nie Inhalt, Adresse oder Schlüssel.
- [ ] Kein Lauf auf dem echten iMac in diesem Paket (kommt mit 10d und dem Ja des Betreibers).

## Klarstellungen

- F002: Bei einer übergroßen Zeile werden nur `text` und `attributedBody` entfernt; Beteiligte und Anhangsangaben bleiben (praktisch klein; sonst lehnt der Server mit 413 ab und die Zeile wird übersprungen).
