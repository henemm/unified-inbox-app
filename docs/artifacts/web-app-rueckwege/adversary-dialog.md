# Adversary Dialog — web-app-rueckwege
Spec: docs/specs/fast/web-app-rueckwege.md
Datum: 2026-12-25 06:36

## Checkliste
- [x] **AC-1:** „‹ Zurück“ der Unterhaltung führt zur Herkunft (Today, Überblick, Termin, Suche, Person, Inbox) mit deren Beschriftung; bei direkt geöffneter Adresse oder nach Neuladen zur Inbox.
- [x] **AC-2:** „‹ Zurück“ des Termins führt zur Herkunft (Today, Suche, Person, Unterhaltung, Meets); direkt geöffnet zu Meets.
- [x] **AC-3:** „‹ Zurück“ der Person-Seite nutzt dieselbe Funktion und kennt zusätzlich Suche und Überblick; Unterhaltung → Person → Zurück → Zurück führt zur ursprünglichen Herkunft, nicht zurück zur Person.
- [x] **AC-4:** Aus der Suche geöffnet und zurück zeigt die Suche mit demselben Suchwort und denselben Trefferbereichen; aus der Inbox mit gesetztem Filter geöffnet und zurück gilt der Filter weiter (Schalter und Auswahlfelder).
- [x] **AC-5:** Ein Verweis [n] im Überblick öffnet die Unterhaltung an dieser Nachricht: sie ist sichtbar, hat den Fokus und trägt kurz die Hervorhebung; auch eine ältere, noch nicht geladene Nachricht wird erreicht.
- [x] **AC-6:** Der Verweis im Beleg eines Termins führt ebenfalls an die Nachricht; zu einer unbekannten Nachrichtennummer öffnet sich die Unterhaltung ohne Fehler.
- [x] **AC-7:** Je Herkunft ein Hin- und Rückweg und der Sprung zur Nachricht sind in Chromium, Firefox und WebKit belegt, am Handy und am Rechner, Kontrast hell und dunkel ohne Befund (axe).
- [x] **AC-8:** Alle sichtbaren Texte stehen im Textkatalog (de und en); die bestehenden Tests der Person-Seite bleiben grün.

## Dialog

### Runde 1
**Adversary:** Diff gelesen, 70 gezielte Browser-Tests (tests/test_oberflaeche_rueckwege.py, 3 Browser) laufen; Randfaelle per Code geprueft: Neuladen (weg leer -> standard), Kreis (wegMerken schneidet), Reiter-Reset, Filter (eingangStand, f.value), unbekannte Nachricht (springen endet ohne Fehler), kein innerHTML (el(..., text)), Katalog de/en.
**Implementierer:** n/a (Prueferlauf ohne Rueckfrage).

Finding:
  ID: F001
  Severity: LOW
  Category: edge_case
  Code reference: inbox/oberflaeche/app.js:1666
  Description: wegMerken haengt jede Unterhaltungsadresse an; wer in der geteilten Inbox von Unterhaltung 5 zu 6 wechselt, hat Stapel [eingang, u5, u6]; Zurueck fuehrt zu u5 ("Unterhaltung"), nicht zur Inbox.
  Spec requirement: AC-1 — Zurueck zur Herkunft (Inbox)
  Conflict: Nach Spec ("vorletzter Eintrag") korrekt, fuer die Listenansicht aber moeglicherweise unerwartet.
  Remediation: Spec-Klarstellung nötig: soll der Wechsel zwischen Unterhaltungen der Liste den Stapel ersetzen?

Finding:
  ID: F002
  Severity: LOW
  Category: edge_case
  Code reference: inbox/oberflaeche/app.js:1670
  Description: Regex /^#\/[^/]*$/ erkennt "#/eingang/wartet" nicht als Reiter-Adresse; dieser Einstieg wird angehaengt statt neuen Stapel zu beginnen.
  Spec requirement: AC-1 — Reiter beginnt neuen Stapel
  Conflict: Nur wenn dieser Einstieg ueber die Leiste kaeme; Rueckweg bleibt korrekt, Stapel waechst nur.
  Remediation: Adresse "#/eingang/wartet" im Reiter-Muster aufnehmen.

Finding:
  ID: F003
  Severity: LOW
  Category: anti_pattern
  Code reference: inbox/texte_de.py:444
  Description: qa_gate --run bricht nach 600 s bei 65 % der Gesamtsuite ab (Timeout), im Worktree fehlt .venv (Exit 127, von mir per Symlink behoben). Bis zum Abbruch keine Fehlschlaege; Rest der Suite nicht gelaufen.
  Spec requirement: AC-8 — bestehende Tests gruen
  Conflict: Gesamtlauf nicht vollstaendig belegt; Person-Tests liefen in den 70 gezielten Tests nicht separat.
  Remediation: Timeout in qa_gate.test_command erhoehen oder Suite aufteilen.

Confirmation:
  AC: AC-1
  Code reference: inbox/oberflaeche/app.js:621
  Evidence: rueckweg(standard) nimmt weg[-2] nur bei bekanntem Muster, sonst standard; seiteUnterhaltung nutzt zurueckLink('#/eingang'); Tests gruen.
  Status: CONFIRMED

Confirmation:
  AC: AC-2
  Code reference: inbox/oberflaeche/app.js:1408
  Evidence: seiteTermin nutzt zurueckLink('#/termine'); RUECKWEGE kennt heute, suche, personen/<id>, unterhaltung, termine.
  Status: CONFIRMED

Confirmation:
  AC: AC-3
  Code reference: inbox/oberflaeche/app.js:903
  Evidence: seitePerson nutzt zurueckLink('#/personen'); wegMerken (Zeile 1666) schneidet bei bekannter Adresse, kein Kreis.
  Status: CONFIRMED

Confirmation:
  AC: AC-4
  Code reference: inbox/oberflaeche/app.js:25
  Evidence: eingangStand haelt Filter ausserhalb der Seite, bei rueckkehr wiederverwendet, f.value setzt Auswahlfelder, aria-pressed aus filter; letzteSuche bleibt (Zeile 997).
  Status: CONFIRMED

Confirmation:
  AC: AC-5
  Code reference: inbox/oberflaeche/app.js:458
  Evidence: springen laedt per nachladen(false), bis Nachricht da ist, Fokus, scrollIntoView, Klasse markiert 3000 ms; Verweise nutzen nachrichtAdresse (Zeile 1072).
  Status: CONFIRMED

Confirmation:
  AC: AC-6
  Code reference: inbox/oberflaeche/app.js:1339
  Evidence: Termin-Beleg verlinkt nachrichtAdresse; unbekannte Nummer: springen kehrt ohne Fehler zurueck (if (!ziel) return).
  Status: CONFIRMED

Confirmation:
  AC: AC-7
  Code reference: inbox/oberflaeche/app.js:1686
  Evidence: 70 Tests (3 Browser, Handy/Rechner, axe) gruen.
  Status: CONFIRMED

Confirmation:
  AC: AC-8
  Code reference: inbox/texte_en.py:444
  Evidence: web.rueckweg.person in de (texte_de.py:444) und en vorhanden; Texte per text-Eigenschaft, kein innerHTML.
  Status: CONFIRMED

### Runde 2
**Adversary:** Nachlauf: jeden der 8 Punkte erneut gegen Spec, Code (app.js:621 rueckweg, 1666 wegMerken, 459 springen, 1072/1339 nachrichtAdresse), green-targeted.txt (103 passed) und test-run-output.txt (2160 passed, 30 skipped) geprueft; alle bestaetigt, Haken gesetzt. F003 (Timeout) erledigt, der Gesamtlauf liegt vollstaendig vor.
**Implementierer:** n/a.

## Herkunft der Vorbedingungen

kein Sprachprofil konfiguriert (`precondition_origins.default_lang`)

## Verdict

VERDICT: VERIFIED

## Geprüfte Dateien

- sha256:676963e1a8cef6f2cc61c78f8727f3a8f4cb2bcfdf4ad0e34555a06096d836bf  inbox/oberflaeche/app.js
- sha256:2b5e7c03269534a78f216165c5f05cfe9449867e14a98f16e1b3f26bae31c099  inbox/texte_de.py
- sha256:f8b7e92341ffd4c89bf785c0c15e490109fa602d3fe04f0dac4c9ac42ddae3a7  inbox/texte_en.py

## Prüfbasis

- base: e88d825499efbf62ae264cb2e04eeb0cbe9c0564
- blob:30755879dd0dc5a44852458feedb4a3a0fead8d9  inbox/oberflaeche/app.js
- blob:f4793a210fe70db22c6034a257ddc90e28e10889  inbox/texte_de.py
- blob:6fb0c04f1cb2eddcf59a64e9afb11f3f4af2e4fd  inbox/texte_en.py
- fp:f541cfb182589a7736a0519fbfa61c6b0034d763f26e7f9a1771947420f3dd54  inbox/oberflaeche/app.js
- fp:34f82f05c4dbb1f0cb213e732554ab2421dab4f1d020933455f3673fa054fb22  inbox/texte_de.py
- fp:34f82f05c4dbb1f0cb213e732554ab2421dab4f1d020933455f3673fa054fb22  inbox/texte_en.py

## Geprüfte Dateien

- sha256:676963e1a8cef6f2cc61c78f8727f3a8f4cb2bcfdf4ad0e34555a06096d836bf  inbox/oberflaeche/app.js
- sha256:2b5e7c03269534a78f216165c5f05cfe9449867e14a98f16e1b3f26bae31c099  inbox/texte_de.py
- sha256:f8b7e92341ffd4c89bf785c0c15e490109fa602d3fe04f0dac4c9ac42ddae3a7  inbox/texte_en.py

## Prüfbasis

- base: e88d825499efbf62ae264cb2e04eeb0cbe9c0564
- blob:30755879dd0dc5a44852458feedb4a3a0fead8d9  inbox/oberflaeche/app.js
- blob:f4793a210fe70db22c6034a257ddc90e28e10889  inbox/texte_de.py
- blob:6fb0c04f1cb2eddcf59a64e9afb11f3f4af2e4fd  inbox/texte_en.py
- fp:f541cfb182589a7736a0519fbfa61c6b0034d763f26e7f9a1771947420f3dd54  inbox/oberflaeche/app.js
- fp:34f82f05c4dbb1f0cb213e732554ab2421dab4f1d020933455f3673fa054fb22  inbox/texte_de.py
- fp:34f82f05c4dbb1f0cb213e732554ab2421dab4f1d020933455f3673fa054fb22  inbox/texte_en.py

Nachlauf: 8/8 Punkte erneut gegen Code, green-targeted.txt (103 passed inkl. Person-Seite), eigenen Lauf (70 passed) und test-run-output.txt (2160 passed, 30 skipped; F003 damit erledigt) bestätigt.

## Geprüfte Dateien

- sha256:676963e1a8cef6f2cc61c78f8727f3a8f4cb2bcfdf4ad0e34555a06096d836bf  inbox/oberflaeche/app.js
- sha256:2b5e7c03269534a78f216165c5f05cfe9449867e14a98f16e1b3f26bae31c099  inbox/texte_de.py
- sha256:f8b7e92341ffd4c89bf785c0c15e490109fa602d3fe04f0dac4c9ac42ddae3a7  inbox/texte_en.py

## Prüfbasis

- base: e88d825499efbf62ae264cb2e04eeb0cbe9c0564
- blob:30755879dd0dc5a44852458feedb4a3a0fead8d9  inbox/oberflaeche/app.js
- blob:f4793a210fe70db22c6034a257ddc90e28e10889  inbox/texte_de.py
- blob:6fb0c04f1cb2eddcf59a64e9afb11f3f4af2e4fd  inbox/texte_en.py
- fp:f541cfb182589a7736a0519fbfa61c6b0034d763f26e7f9a1771947420f3dd54  inbox/oberflaeche/app.js
- fp:34f82f05c4dbb1f0cb213e732554ab2421dab4f1d020933455f3673fa054fb22  inbox/texte_de.py
- fp:34f82f05c4dbb1f0cb213e732554ab2421dab4f1d020933455f3673fa054fb22  inbox/texte_en.py

## Geprüfte Dateien

- sha256:676963e1a8cef6f2cc61c78f8727f3a8f4cb2bcfdf4ad0e34555a06096d836bf  inbox/oberflaeche/app.js
- sha256:2b5e7c03269534a78f216165c5f05cfe9449867e14a98f16e1b3f26bae31c099  inbox/texte_de.py
- sha256:f8b7e92341ffd4c89bf785c0c15e490109fa602d3fe04f0dac4c9ac42ddae3a7  inbox/texte_en.py

## Prüfbasis

- base: e88d825499efbf62ae264cb2e04eeb0cbe9c0564
- blob:30755879dd0dc5a44852458feedb4a3a0fead8d9  inbox/oberflaeche/app.js
- blob:f4793a210fe70db22c6034a257ddc90e28e10889  inbox/texte_de.py
- blob:6fb0c04f1cb2eddcf59a64e9afb11f3f4af2e4fd  inbox/texte_en.py
- fp:f541cfb182589a7736a0519fbfa61c6b0034d763f26e7f9a1771947420f3dd54  inbox/oberflaeche/app.js
- fp:34f82f05c4dbb1f0cb213e732554ab2421dab4f1d020933455f3673fa054fb22  inbox/texte_de.py
- fp:34f82f05c4dbb1f0cb213e732554ab2421dab4f1d020933455f3673fa054fb22  inbox/texte_en.py

## Geprüfte Dateien

- sha256:676963e1a8cef6f2cc61c78f8727f3a8f4cb2bcfdf4ad0e34555a06096d836bf  inbox/oberflaeche/app.js
- sha256:2b5e7c03269534a78f216165c5f05cfe9449867e14a98f16e1b3f26bae31c099  inbox/texte_de.py
- sha256:f8b7e92341ffd4c89bf785c0c15e490109fa602d3fe04f0dac4c9ac42ddae3a7  inbox/texte_en.py

## Prüfbasis

- base: e88d825499efbf62ae264cb2e04eeb0cbe9c0564
- blob:30755879dd0dc5a44852458feedb4a3a0fead8d9  inbox/oberflaeche/app.js
- blob:f4793a210fe70db22c6034a257ddc90e28e10889  inbox/texte_de.py
- blob:6fb0c04f1cb2eddcf59a64e9afb11f3f4af2e4fd  inbox/texte_en.py
- fp:f541cfb182589a7736a0519fbfa61c6b0034d763f26e7f9a1771947420f3dd54  inbox/oberflaeche/app.js
- fp:34f82f05c4dbb1f0cb213e732554ab2421dab4f1d020933455f3673fa054fb22  inbox/texte_de.py
- fp:34f82f05c4dbb1f0cb213e732554ab2421dab4f1d020933455f3673fa054fb22  inbox/texte_en.py
