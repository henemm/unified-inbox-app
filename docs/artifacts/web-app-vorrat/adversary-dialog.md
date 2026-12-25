# Adversary Dialog — web-app-vorrat
Spec: docs/specs/feature/web-app-vorrat.md
Datum: 2026-12-25 11:53

## Checkliste
- [x] **AC-1:** GIVEN ein Dienst mit erfundenen Daten und ein angemeldeter Browser / WHEN die App startet / THEN steht nach dem Hintergrundabgleich ein Vorrat in IndexedDB mit Unterhaltungen, Nachrichten, Einordnungen, Personen, Termine, Heute und `meta` (Stand, Zeitpunkt); ein zweiter Start mit gleichem Stand holt nur die Kurzantwort `unveraendert` und lässt die Daten gleich.
- [x] **AC-2:** GIVEN ein Vorrat und ein Schnappschuss, der mittendrin abbricht (Antwort zerschnitten oder Transaktion bricht ab) / WHEN der Abgleich läuft / THEN bleibt der alte Vorrat vollständig unverändert; ein vollständiger Schnappschuss ersetzt ihn ganz, Dinge, die er nicht mehr enthält, sind weg.
- [x] **AC-3:** GIVEN ein Vorrat mit einer Nachricht, die älter als 30 Tage ist / WHEN die App startet, auch bei unverändertem Stand / THEN ist diese Nachricht lokal entfernt; Nachrichten innerhalb der 30 Tage bleiben.
- [x] **AC-4:** GIVEN ein gefüllter Vorrat und kein Netz (`set_offline`) / WHEN die App neu gestartet wird / THEN gilt sie als angemeldet und zeigt Heute, Überblick, Eingang (mit den Filtern „Wartet auf dich“, Kanal, Tage und der Voreinstellung Persönlich samt Zahl der Ausgeblendeten) und eine Unterhaltung mit Nachrichten und Einordnungen mit demselben Inhalt wie mit Netz (Vergleich mit den Antworten des Dienstes); die Leiste zeigt „Ohne Netz · Stand von {zeit}“.
- [x] **AC-5:** GIVEN kein Netz und die Seite Unterhaltung / WHEN „Wartet“, „Erledigt“, „Persönlich“ oder Senden angeboten werden / THEN sind diese Knöpfe gesperrt mit „Nur mit Netz“ und lösen keine Anfrage aus; sobald das Netz wieder da ist, sind sie entsperrt und die Seite gleicht im Hintergrund ab.
- [x] **AC-6:** GIVEN kein Netz und kein Vorrat (frisch oder gelöscht) / WHEN die App startet / THEN zeigt sie die Anmeldung mit dem Fehlertext, nicht eine leere angemeldete Seite; nach einem „Vorrat löschen“ ohne Netz steht „Kein Vorrat auf diesem Gerät …“.
- [x] **AC-7:** GIVEN ein Vorrat / WHEN der Dienst auf den Abgleich mit 401, `application/json` und `{"fehler": "anmeldung"}` antwortet / THEN ist die Datenbank `vorrat` gelöscht und die Anmeldung steht da. GIVEN derselbe Vorrat / WHEN stattdessen Netzfehler, 500, 302 auf eine Anmeldeseite, 200 mit HTML einer fremden Seite oder 401 ohne dieses JSON kommt / THEN bleibt der Vorrat unverändert und die App zeigt weiter aus dem Vorrat (je Fall ein Test).
- [x] **AC-8:** GIVEN ein Vorrat / WHEN in den Einstellungen „Vorrat löschen“ getippt wird / THEN erscheint die Rückfrage auf der Seite (kein Browser-Dialog) mit der Zahl der Nachrichten; „Abbrechen“ ändert nichts; „Endgültig löschen“ leert die Datenbank (Zahl 0), der Hüllen-Cache und die Seite bleiben; die Zeile „Vorrat: letzte 30 Tage, {n} Nachrichten“ zeigt vorher die richtige Zahl.
- [x] **AC-9:** GIVEN ein Vorrat / WHEN „Abmelden“ getippt wird / THEN erscheint zuerst die Ansage, dass der Vorrat mitgelöscht wird; nach Bestätigung ist der Vorrat gelöscht, **bevor** `POST /api/anmeldung/abmelden` abgeschickt wird, und die Anmeldung steht da; „Abbrechen“ ändert nichts.
- [x] **AC-10:** GIVEN ein Vorrat mit einer Person / WHEN die Person vergessen wird / THEN stößt die App sofort danach einen Abgleich an; der Vorrat enthält die Person nicht mehr, die Nachrichten bleiben.
- [x] **AC-11:** GIVEN `vorrat.schnappschuss` mit einer Unterhaltung, in der die letzte Nachricht eingehend und offen ist, und einer erledigten / WHEN er gebaut wird / THEN trägt jede Unterhaltung `wartet_auf_dich` mit demselben Wert wie `Speicher.eingang`; alle bisherigen Schlüssel bleiben unverändert; ohne Sitzung antwortet `/api/vorrat` weiter mit 401 und `/vorrat.js` ist ohne Sitzung als Hülle erreichbar, liefert aber keine Daten.
- [x] **AC-12:** GIVEN die Kataloge und Dateien / WHEN auf Vollständigkeit geprüft / THEN stehen alle neuen `web.vorrat.*`-Schlüssel in Deutsch und Englisch, im Code stehen keine sichtbaren Texte, Tippflächen sind ≥ 44 px und Eingaben ≥ 16 px; die Tests AC-1 bis AC-10 laufen grün in Chromium, Firefox und WebKit.

## Dialog

### Runde 1
**Adversary:**
Nachprüfung nach Rebase auf origin/main (15 neue Commits). Lauf gezielt, 3 Browser: test_oberflaeche_vorrat, _einstellungen, _heute, _version, test_texte, test_seiten, test_installierbar, test_betrieb, test_vorrat: 208 passed, 42 skipped (alle Linux-only, "flock fehlt", wie zuvor), 0 failed.
(1) Textmerge: `git diff origin/main -- inbox/texte_*.py` zeigt nur 12 hinzugefügte web.vorrat.*-Zeilen je Katalog, nichts entfernt; main-Schlüssel mitteilung.probe vorhanden (je 1 Treffer).
(3) Kollisionen: `/api/anmeldung/abmelden` wird nur in abmelden() (app.js:1864) aufgerufen; `abgemeldet()` und `vorrat.*` werden nur von den Stellen aus der Umsetzung genutzt; die neuen Hauptstand-Stellen (Web-Push-Gerät, Personen-Einträge) verwenden weder abmelden noch die Prüfstelle. sw.js unverändert gegenüber origin/main (kein Diff), HUELLE nur um /vorrat.js ergänzt (seiten.py-Diff), Version-Test grün.
Keine neuen Befunde. Runden 1-3 der Hauptprüfung (F001-F006 behoben) stehen in adversary-dialog.md.
Confirmation:
  AC: AC-1
  Code reference: inbox/oberflaeche/vorrat.js:48
  Evidence: ersetzen in einer Transaktion; Browser-Tests AC-1 grün auf neuem Stand.
  Status: CONFIRMED
Confirmation:
  AC: AC-4
  Code reference: inbox/oberflaeche/app.js:385
  Evidence: Lesen aus dem Vorrat bei Netzfehler; Tests AC-4/5/6 grün.
  Status: CONFIRMED
Confirmation:
  AC: AC-7
  Code reference: inbox/oberflaeche/app.js:406
  Evidence: abgemeldet() unverändert (nur 401+JSON+anmeldung); je Fall ein Test grün in 3 Browsern.
  Status: CONFIRMED
Confirmation:
  AC: AC-9
  Code reference: inbox/oberflaeche/app.js:1857
  Evidence: Löschen vor POST, Flag abmeldend; Tests grün.
  Status: CONFIRMED
Confirmation:
  AC: AC-11
  Code reference: inbox/vorrat.py:48
  Evidence: wartet_auf_dich über speicher.eingang; test_vorrat grün.
  Status: CONFIRMED
Confirmation:
  AC: AC-11
  Code reference: inbox/seiten.py:32
  Evidence: /vorrat.js in DATEIEN und HUELLE nach dem Rebase unverändert.
  Status: CONFIRMED
Confirmation:
  AC: AC-12
  Code reference: inbox/texte_de.py:546
  Evidence: 12 web.vorrat.*-Schlüssel nach Merge vorhanden.
  Status: CONFIRMED
Confirmation:
  AC: AC-12
  Code reference: inbox/texte_en.py:546
  Evidence: dito Englisch.
  Status: CONFIRMED
**Implementierer:**

### Runde 2
**Adversary:**
**Implementierer:**

## Herkunft der Vorbedingungen

kein Sprachprofil konfiguriert (`precondition_origins.default_lang`)

## Verdict

═══════════════════════════════════════
VERDICT: VERIFIED
═══════════════════════════════════════
Textmerge sauber, keine Kollision mit dem neuen Hauptstand.
Tests: 208 passed, 0 failed, 42 übersprungen (Linux-only flock)
Checklist: 12/12 points proven

## Geprüfte Dateien

- sha256:8d95b1d077c4901c5440836a96be03a44b5909266a9a127a2f0938fdd8fe8b5c  inbox/oberflaeche/app.js
- sha256:21dfc2ec79ec2cfa4b1d5c21f4f6de255f60f3169d2ce69456d70069c6dc7ff2  inbox/oberflaeche/vorrat.js
- sha256:82beaa5608ffae9ab6e2c63701bc1620a0d3aa6ed9350c0a822322221f33a8b5  inbox/seiten.py
- sha256:210b025e6aa92c1dedceb22308dfd070236473d5274513484ab421efba8e9a94  inbox/texte_de.py
- sha256:997939d470daa9a5241598f1798cf65ed6f47be0f6d851411a5f8b8c458984f3  inbox/texte_en.py
- sha256:9c77d37ed96b3cc806cf9ab3dbc0f802101c11c3a9bdc485ccb1a3092c330347  inbox/vorrat.py

## Prüfbasis

- base: aeb02ebabc0f17cd31ceee22b08913b34960a8e9
- blob:8a09143cee58854ace9fa1e23cf10695dda777f0  inbox/oberflaeche/app.js
- blob:118cad13c5c931a791e52fbf4106e2dff3bce1c0  inbox/oberflaeche/vorrat.js
- blob:919ccbcfdee806d9caf8cab3c52d0c42dbff6263  inbox/seiten.py
- blob:f0a13de7590c29590ed1247a228e390a63bfdc65  inbox/texte_de.py
- blob:d2a8aa40389559eb32f375ac29bf9d07c6b436a8  inbox/texte_en.py
- blob:ebe146097600dfdb3e5d41c073d93d95825005f2  inbox/vorrat.py
- fp:1d63f2ace42b2b184579608bce7570b0c293db9bd39fc8d880f6e4b7a6445151  inbox/oberflaeche/app.js
- fp:d74917db8e3432f278ff517e44545fcb8c68e9ac20f12d8dc6bb8829d28d0541  inbox/oberflaeche/vorrat.js
- fp:905d154451bac46b977556383ee89fc79a4b18c1f3ab8c2868a6281a841f7131  inbox/seiten.py
- fp:a36ee6428fc529efedb88e8a4aa14312ee379088da0f1b0663b642f589258636  inbox/texte_de.py
- fp:ee28eb2cdac687d848b282091a3d1e0b4fe3681b79ebc16fe469109fcdf368e9  inbox/texte_en.py
- fp:36058f9c34ce5ceb0b51a288e32f3e6bd392c203e8b762e981d74304ec2ea2bc  inbox/vorrat.py

## Geprüfte Dateien

- sha256:8d95b1d077c4901c5440836a96be03a44b5909266a9a127a2f0938fdd8fe8b5c  inbox/oberflaeche/app.js
- sha256:21dfc2ec79ec2cfa4b1d5c21f4f6de255f60f3169d2ce69456d70069c6dc7ff2  inbox/oberflaeche/vorrat.js
- sha256:82beaa5608ffae9ab6e2c63701bc1620a0d3aa6ed9350c0a822322221f33a8b5  inbox/seiten.py
- sha256:210b025e6aa92c1dedceb22308dfd070236473d5274513484ab421efba8e9a94  inbox/texte_de.py
- sha256:997939d470daa9a5241598f1798cf65ed6f47be0f6d851411a5f8b8c458984f3  inbox/texte_en.py
- sha256:9c77d37ed96b3cc806cf9ab3dbc0f802101c11c3a9bdc485ccb1a3092c330347  inbox/vorrat.py

## Prüfbasis

- base: aeb02ebabc0f17cd31ceee22b08913b34960a8e9
- blob:8a09143cee58854ace9fa1e23cf10695dda777f0  inbox/oberflaeche/app.js
- blob:118cad13c5c931a791e52fbf4106e2dff3bce1c0  inbox/oberflaeche/vorrat.js
- blob:919ccbcfdee806d9caf8cab3c52d0c42dbff6263  inbox/seiten.py
- blob:f0a13de7590c29590ed1247a228e390a63bfdc65  inbox/texte_de.py
- blob:d2a8aa40389559eb32f375ac29bf9d07c6b436a8  inbox/texte_en.py
- blob:ebe146097600dfdb3e5d41c073d93d95825005f2  inbox/vorrat.py
- fp:1d63f2ace42b2b184579608bce7570b0c293db9bd39fc8d880f6e4b7a6445151  inbox/oberflaeche/app.js
- fp:d74917db8e3432f278ff517e44545fcb8c68e9ac20f12d8dc6bb8829d28d0541  inbox/oberflaeche/vorrat.js
- fp:905d154451bac46b977556383ee89fc79a4b18c1f3ab8c2868a6281a841f7131  inbox/seiten.py
- fp:a36ee6428fc529efedb88e8a4aa14312ee379088da0f1b0663b642f589258636  inbox/texte_de.py
- fp:ee28eb2cdac687d848b282091a3d1e0b4fe3681b79ebc16fe469109fcdf368e9  inbox/texte_en.py
- fp:36058f9c34ce5ceb0b51a288e32f3e6bd392c203e8b762e981d74304ec2ea2bc  inbox/vorrat.py
