# Adversary Dialog — antworten-setup-abschnitt
Spec: docs/specs/fast/antworten-setup-abschnitt.md
Datum: 2026-12-25 22:36

## Checkliste
- [x] **AC-1:** Given eine frische Datenbank ohne gespeicherten Wert / When `GET /api/antworten` mit Sitzung aufgerufen wird / Then meldet der Dienst `vorbereiten: true`. — Beleg: Confirmation: AC: AC-1
- [x] **AC-2:** Given der Betreiber schaltet „Claude bereitet Antworten vor“ aus / When der Dienst neu gestartet und die Seite neu geladen wird / Then steht der Schalter weiter auf aus, und `GET /api/antworten` meldet `vorbereiten: false`; Wiedereinschalten wirkt ebenso. — Beleg: Confirmation: AC: AC-2
- [x] **AC-3:** Given ein Aufruf ohne gültige Sitzung oder ein schreibender Aufruf mit fremdem Origin / When `GET /api/antworten` bzw. `POST /api/antworten/aendern` aufgerufen wird / Then lehnt der Dienst ab, und der gespeicherte Wert bleibt unverändert. — Beleg: Confirmation: AC: AC-3
- [x] **AC-4:** Given ein Körper, der nicht genau `{"vorbereiten": true|false}` ist (fehlender Schlüssel, Zusatzschlüssel, Text statt Wahrheitswert) / When `POST /api/antworten/aendern` aufgerufen wird / Then antwortet der Dienst mit 400, und der Wert bleibt unverändert. — Beleg: Confirmation: AC: AC-4
- [x] **AC-5:** Given zwei erfundene Mail-Konten, eines mit SMTP in den Einstellungen und eines ohne, dazu ein Konto eines anderen Kanals / When der Abschnitt geladen wird / Then zeigt er genau die beiden Mail-Konten, das erste mit „Senden eingerichtet“, das zweite mit „nur lesen“ und dem Verweis „Senden einrichten“ auf den Abschnitt in der Betriebsdoku. — Beleg: Confirmation: AC: AC-5
- [x] **AC-6:** Given der allgemeine Stil hat Werte / When der Betreiber an „Für neue Kontakte“ auf „Ändern“ tippt, einen Wert ändert und sichert / Then ruft die Seite `/api/stil/aendern` auf, und die Zeile zeigt danach den neuen Wert samt „von dir geändert am …“. — Beleg: Confirmation: AC: AC-6
- [x] **AC-7:** Given keine Unterschrift ist ermittelt / When der Abschnitt geladen wird / Then steht die Zeile „Unterschrift“ trotzdem mit „Ändern“ da, und eine eingegebene Unterschrift wird über `/api/stil/aendern` gespeichert. — Beleg: Confirmation: AC: AC-7
- [x] **AC-8:** Given der Abschnitt Stil an einer Person / When die Personenseite geladen wird / Then sieht er aus wie vorher (Titel je Merkmal, Zeilen ohne Wert entfallen); die bestehenden Tests der Personenseite bleiben grün. — Beleg: Confirmation: AC: AC-8
- [x] **AC-9:** Given die Seite Einstellungen auf Rechner und Handy / When sie geladen wird / Then steht der Abschnitt „Antworten“ direkt nach „Gruppen“, der Schalter ist per Tastatur bedienbar und meldet seinen Zustand, und die Prüfung auf Barrierefreiheit (axe) findet keinen Verstoß. — Beleg: Confirmation: AC: AC-9
- [x] **AC-10:** Given der Textkatalog / When er geprüft wird / Then haben alle neuen Texte Deutsch und Englisch, die deutschen stimmen wörtlich mit der Freigabe überein, und kein sichtbarer Text steht im Code. — Beleg: Confirmation: AC: AC-10

## Dialog

### Runde 1
**Adversary:** Lauf gezielter Dateien (antworten_einstellungen, oberflaeche_antworten_setup, oberflaeche_stil, oberflaeche_einstellungen, texte, speicher, handgriffe, nachschlagen, person_seite, einstellungen_web): 313 passed, 0 failed. Angriff auf Dienst: Körper {}, Zusatzschlüssel, "nein", 0, null, Liste, kein Körper -> alle 400 (tests/test_antworten_einstellungen.py:235, dienst.py:652). Ohne Sitzung/fremder Origin -> 401, Wert unverändert (test Zeile 206/215). Neustart: Wert bleibt (Zeile 191, speicher.py:2236). Konten: Filter kanal=="mail", nur Bool je Konto, keine Zugangsdaten (dienst.py:640). Texte: DE wörtlich wie Spec, EN vorhanden, keine Literale im Abschnitt von app.js (Skript-Suche leer). Stil-Routen unverändert (git diff dienst.py nur Zeilen für antworten). Reihenfolge: einstellungenAntworten direkt nach Gruppen (app.js:2536).
**Implementierer:** (nicht beteiligt; Belege aus Code und Tests)

### Runde 2
**Adversary:** Hinweise geprüft. (a) Linkziel im Katalog: kein sichtbarer Text, AC-10 erfüllt, legitim. (b) Test-Anpassungen: test_handgriffe sucht Stufe über "CREATE TABLE handgriffe" (gleicher Index wie vorher len-1); test_nachschlagen nimmt app_einstellungen in die Liste leerer Spätstufen-Tabellen auf; test_speicher: antworten_aendern schreibend, antworten_lesen ohne Inhalt, beides sachlich richtig und verdeckt nichts; Stufe 26 hat eigenen Migrationstest (test_antworten_einstellungen.py:109). (c) Teilerfolg: teilweise=async()=>false (app.js:2353) baut den Block nicht neu auf, die Zeile zeigt bis zum nächsten Laden den alten Wert; harmlos, Wiederholen sendet idempotent. Person: stilFeld mit Wert null nur im Setup erreichbar (Personenzeilen ohne Wert entfallen), AC-8 Tests grün. Randfall: Fällt /api/antworten oder /api/stil aus, lädt die ganze Einstellungsseite nicht (Promise.all, app.js:2532); Spec schweigt dazu.
**Implementierer:** (nicht beteiligt)

Finding F001: Severity LOW, Category: edge_case,
  Code reference: inbox/oberflaeche/app.js:2532. Promise.all über sechs Aufrufe: Ausfall eines neuen Aufrufs blockiert die gesamte Einstellungsseite. Spec: Abschnitte bleiben gleich im Verhalten. Remediation: Abschnitt Antworten bei Fehler auslassen. Spec-Klarstellung nötig (nicht blockierend).
Finding F002: Severity LOW, Category: edge_case,
  Code reference: inbox/oberflaeche/app.js:2353. Nach Teilerfolg wird die Zeile nicht neu geladen. Spec nennt es nicht. Nicht blockierend.

Confirmation: AC: AC-1
  Code reference: inbox/speicher.py:2235 Evidence: fehlender Schlüssel -> True, Tests grün. Status: CONFIRMED
Confirmation: AC: AC-2
  Code reference: inbox/speicher.py:2238 Evidence: Upsert, Neustart-Test grün. Status: CONFIRMED
Confirmation: AC: AC-3
  Code reference: inbox/dienst.py:1068 Evidence: Route hinter _zugang/Origin-Prüfung, 401 Tests. Status: CONFIRMED
Confirmation: AC: AC-4
  Code reference: inbox/dienst.py:652 Evidence: Körper genau {vorbereiten:bool}, 8 Fälle 400. Status: CONFIRMED
Confirmation: AC: AC-5
  Code reference: inbox/dienst.py:640 Evidence: nur Mail-Konten, senden aus SMTP je Postfach. Status: CONFIRMED
Confirmation: AC: AC-6
  Code reference: inbox/oberflaeche/app.js:2353 Evidence: stilZeile/stilBlock mit /api/stil, UI-Test grün. Status: CONFIRMED
Confirmation: AC: AC-7
  Code reference: inbox/oberflaeche/app.js:1621 Evidence: Zeile ohne Wert mit Titel, Anzeige –. Status: CONFIRMED
Confirmation: AC: AC-8
  Code reference: inbox/oberflaeche/app.js:1621 Evidence: ohne titel return null bei leer, Tests grün. Status: CONFIRMED
Confirmation: AC: AC-9
  Code reference: inbox/oberflaeche/app.js:2323 Evidence: button role=switch aria-checked, axe-Test grün. Status: CONFIRMED
Confirmation: AC: AC-10
  Code reference: inbox/texte_de.py:591 Evidence: DE wörtlich, EN vorhanden, Test grün. Status: CONFIRMED
Confirmation: AC: Dateiabdeckung
  Code reference: inbox/texte_en.py:591 Evidence: EN-Texte vollständig. Status: CONFIRMED

## Herkunft der Vorbedingungen

kein Sprachprofil konfiguriert (`precondition_origins.default_lang`)

## Verdict

═══════════════════════════════════════
VERDICT: VERIFIED
═══════════════════════════════════════
Tests: 313 passed, 0 failed, 0 übersprungen. Checklist 10/10; F001/F002 LOW, nicht blockierend.

## Geprüfte Dateien

- sha256:bcf9de21fac5f8c8373ab35465cde63f488f30b242f912f234579a9757ba0b3f  inbox/dienst.py
- sha256:b0ac104e5f813730005ffd3eacb9e6f2b8fbc48027bb2a02eb25f4cd9eff00bc  inbox/oberflaeche/app.js
- sha256:0f61365e1637686f9ad097dab3dc0ef332d0b2990c5674956a2c7ca17191c95b  inbox/speicher.py
- sha256:c9a88a4724386e199de4f86dfbbb34dd1004f8eb7d3e6fb933021f031bb85d0f  inbox/texte_de.py
- sha256:8f0135f689dd5e0f1f87c3931a0f80373e436300b5746f01df82a5c7804f7c4f  inbox/texte_en.py

## Prüfbasis

- base: 2745749d1bb44cc3b4c3b59c96973ec749d9a54e
- blob:9df8e61cf6b6444f1e3f5a92a8256191baf80121  inbox/dienst.py
- blob:b230611a68db747794ddc6ac578bc32b4f40fd4d  inbox/oberflaeche/app.js
- blob:6add3d836f3313d54c55f1523884ec5fa7a71cbf  inbox/speicher.py
- blob:119d9f3b86da1b394f9f748f8efbd20cde340034  inbox/texte_de.py
- blob:bbaba1886cc0adcf26767a61a15a5972b1cbb1f4  inbox/texte_en.py
- fp:465c51fa2fc2583dbbec2ead32215f7db6fca49c19cf94ca32f755471fd11381  inbox/dienst.py
- fp:c615612c616f3b45877f6fbe0a35eeb31b0051b233ba414742d53481d2da9b0c  inbox/oberflaeche/app.js
- fp:8ecbc382954d74763447819cdb87c54e2167f8f43086fa4940ba487f82d1d50b  inbox/speicher.py
- fp:767a9064ad0cd5fd59500a353596bcb259b63398ce52c654c5329d6b4f1091c5  inbox/texte_de.py
- fp:0397467807438bbadef2bd9a0696dabc35e23b4c13da764ce60b4f9ecd030538  inbox/texte_en.py

## Geprüfte Dateien

- sha256:bcf9de21fac5f8c8373ab35465cde63f488f30b242f912f234579a9757ba0b3f  inbox/dienst.py
- sha256:b0ac104e5f813730005ffd3eacb9e6f2b8fbc48027bb2a02eb25f4cd9eff00bc  inbox/oberflaeche/app.js
- sha256:0f61365e1637686f9ad097dab3dc0ef332d0b2990c5674956a2c7ca17191c95b  inbox/speicher.py
- sha256:c9a88a4724386e199de4f86dfbbb34dd1004f8eb7d3e6fb933021f031bb85d0f  inbox/texte_de.py
- sha256:8f0135f689dd5e0f1f87c3931a0f80373e436300b5746f01df82a5c7804f7c4f  inbox/texte_en.py

## Prüfbasis

- base: 2745749d1bb44cc3b4c3b59c96973ec749d9a54e
- blob:9df8e61cf6b6444f1e3f5a92a8256191baf80121  inbox/dienst.py
- blob:b230611a68db747794ddc6ac578bc32b4f40fd4d  inbox/oberflaeche/app.js
- blob:6add3d836f3313d54c55f1523884ec5fa7a71cbf  inbox/speicher.py
- blob:119d9f3b86da1b394f9f748f8efbd20cde340034  inbox/texte_de.py
- blob:bbaba1886cc0adcf26767a61a15a5972b1cbb1f4  inbox/texte_en.py
- fp:465c51fa2fc2583dbbec2ead32215f7db6fca49c19cf94ca32f755471fd11381  inbox/dienst.py
- fp:c615612c616f3b45877f6fbe0a35eeb31b0051b233ba414742d53481d2da9b0c  inbox/oberflaeche/app.js
- fp:8ecbc382954d74763447819cdb87c54e2167f8f43086fa4940ba487f82d1d50b  inbox/speicher.py
- fp:767a9064ad0cd5fd59500a353596bcb259b63398ce52c654c5329d6b4f1091c5  inbox/texte_de.py
- fp:0397467807438bbadef2bd9a0696dabc35e23b4c13da764ce60b4f9ecd030538  inbox/texte_en.py
