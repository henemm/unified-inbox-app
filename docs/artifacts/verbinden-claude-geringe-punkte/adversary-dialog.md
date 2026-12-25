# Adversary Dialog — verbinden-claude-geringe-punkte
Spec: docs/specs/fast/verbinden-claude-geringe-punkte.md
Datum: 2026-12-25 06:48

## Checkliste
- [ ] **AC-1:** Given die Bestätigungsseite einer gültigen Anfrage / When sie ausgeliefert wird / Then enthält sie den freigegebenen Warnsatz in der Sprache der Anfrage, und ein Test hält Deutsch und Englisch fest.
- [ ] **AC-2:** Given ein Erneuerungsschlüssel wurde eben eingelöst und die Antwort ging verloren / When derselbe Schlüssel innerhalb von 30 Sekunden noch einmal vorgelegt wird, ohne dass der neue Zugangsschlüssel benutzt wurde / Then bekommt der Aufrufer neue Schlüssel, und nur die zuletzt ausgestellten gelten.
- [ ] **AC-3:** Given ein Erneuerungsschlüssel wurde eingelöst / When er nach mehr als 30 Sekunden oder nach Gebrauch des neuen Zugangsschlüssels wieder vorgelegt wird / Then lautet die Antwort `invalid_grant`, der Zugang ist widerrufen, und weder Zugangs- noch Erneuerungsschlüssel öffnen etwas.
- [ ] **AC-4:** Given ein alter Schlüssel mit der `client_id` eines anderen Programms oder ein unbekannter Schlüssel / When er vorgelegt wird / Then lautet die Antwort `invalid_grant`, und kein Zugang wird widerrufen.
- [ ] **AC-5:** Given Wiederholungen derselben alten Vorlage im Zeitfenster / When die 30 Sekunden seit der ersten Erneuerung vorbei sind / Then gilt AC-3, die Frist wird nie verlängert.
- [ ] **AC-6:** Given eine frühere Zusage von Claude, deren Beleg nachträglich ausgenommen wurde / When Claude dieselbe Zusage erneut setzt / Then antwortet der Dienst wie bei einem ersten Eintrag (kein `zusage_doppelt`), und der unsichtbare Eintrag bleibt unverändert.
- [ ] **AC-7:** Given höchstens so viele sichtbare offene Zusagen, wie erlaubt sind, plus unsichtbare / When Claude eine weitere setzt / Then zählen nur die sichtbaren (kein `zusagen_voll` wegen unsichtbarer), und der Dienst antwortet bei gleichem Stand wörtlich gleich, ob unsichtbare existieren oder nicht.
- [ ] **AC-8:** Given eine frühere Einordnung von Claude gleicher Art und gleichen Bezugs mit nachträglich ausgenommenem Beleg / When Claude eine neue Einordnung setzt / Then bleibt die unsichtbare unverändert (nicht ersetzt, kein Eintrag im Verlauf zu ihr).
- [ ] **AC-9:** Given die Richtlinie der Web-App und der Bestätigungsseite / When sie ausgeliefert werden / Then enthalten beide `require-trusted-types-for 'script'`, und die Skripte der Seiten haben keine Schreibzugriffe auf `innerHTML`, `outerHTML`, `insertAdjacentHTML`, `document.write`, `eval`, `new Function` und `srcdoc`.

## Dialog

### Runde 1
**Adversary:**
**Implementierer:**

### Runde 2
**Adversary:**
**Implementierer:**

## Herkunft der Vorbedingungen

<!-- vom Prüfer auszufüllen, siehe `precondition_origins.py` -->

## Verdict
