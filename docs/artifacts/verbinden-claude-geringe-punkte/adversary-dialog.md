# Adversary Dialog — verbinden-claude-geringe-punkte
Spec: docs/specs/fast/verbinden-claude-geringe-punkte.md
Datum: 2026-12-25 06:48

## Checkliste
- [x] **AC-1:** Given die Bestätigungsseite einer gültigen Anfrage / When sie ausgeliefert wird / Then enthält sie den freigegebenen Warnsatz in der Sprache der Anfrage, und ein Test hält Deutsch und Englisch fest.
- [x] **AC-2:** Given ein Erneuerungsschlüssel wurde eben eingelöst und die Antwort ging verloren / When derselbe Schlüssel innerhalb von 30 Sekunden noch einmal vorgelegt wird, ohne dass der neue Zugangsschlüssel benutzt wurde / Then bekommt der Aufrufer neue Schlüssel, und nur die zuletzt ausgestellten gelten.
- [x] **AC-3:** Given ein Erneuerungsschlüssel wurde eingelöst / When er nach mehr als 30 Sekunden oder nach Gebrauch des neuen Zugangsschlüssels wieder vorgelegt wird / Then lautet die Antwort `invalid_grant`, der Zugang ist widerrufen, und weder Zugangs- noch Erneuerungsschlüssel öffnen etwas.
- [x] **AC-4:** Given ein alter Schlüssel mit der `client_id` eines anderen Programms oder ein unbekannter Schlüssel / When er vorgelegt wird / Then lautet die Antwort `invalid_grant`, und kein Zugang wird widerrufen.
- [x] **AC-5:** Given Wiederholungen derselben alten Vorlage im Zeitfenster / When die 30 Sekunden seit der ersten Erneuerung vorbei sind / Then gilt AC-3, die Frist wird nie verlängert.
- [x] **AC-6:** Given eine frühere Zusage von Claude, deren Beleg nachträglich ausgenommen wurde / When Claude dieselbe Zusage erneut setzt / Then antwortet der Dienst wie bei einem ersten Eintrag (kein `zusage_doppelt`), und der unsichtbare Eintrag bleibt unverändert.
- [x] **AC-7:** Given höchstens so viele sichtbare offene Zusagen, wie erlaubt sind, plus unsichtbare / When Claude eine weitere setzt / Then zählen nur die sichtbaren (kein `zusagen_voll` wegen unsichtbarer), und der Dienst antwortet bei gleichem Stand wörtlich gleich, ob unsichtbare existieren oder nicht.
- [x] **AC-8:** Given eine frühere Einordnung von Claude gleicher Art und gleichen Bezugs mit nachträglich ausgenommenem Beleg / When Claude eine neue Einordnung setzt / Then bleibt die unsichtbare unverändert (nicht ersetzt, kein Eintrag im Verlauf zu ihr).
- [x] **AC-9:** Given die Richtlinie der Web-App und der Bestätigungsseite / When sie ausgeliefert werden / Then enthalten beide `require-trusted-types-for 'script'`, und die Skripte der Seiten haben keine Schreibzugriffe auf `innerHTML`, `outerHTML`, `insertAdjacentHTML`, `document.write`, `eval`, `new Function` und `srcdoc`.

## Dialog

### Runde 1
**Adversary:** AC-1 bis AC-8 bestätigt, mit Gegenproben auf einer von Stufe 19 auf 20 migrierten Datenbank (Wiedervorlage bei t=15 gibt neue Schlüssel, bei t=40 noch, bei t=41 Widerruf; fremde `client_id` widerruft nichts; Fehlertext `zusagen_voll` wörtlich gleich mit und ohne unsichtbare Einträge).
Code reference: inbox/oauth.py:231 (Warnsatz), inbox/texte_de.py:265, inbox/texte_en.py:265, inbox/speicher.py:3176-3204 (Wiedervorlage und Widerruf), inbox/speicher.py:1403-1459 (nur sichtbare Einträge), inbox/dienst.py:116 und inbox/dienst.py:777 (Uhr, im Betrieb unverändert), inbox/seiten.py:22-25.
**BROKEN F001 (HIGH):** `require-trusted-types-for 'script'` bricht `serviceWorker.register('/sw.js')` in inbox/oberflaeche/version.js:112; Chromium 161: „This document requires 'TrustedScriptURL' assignment“. Die Web-App liefe still ohne Service Worker.
**Implementierer:** Trusted-Types-Richtlinie `worker` (nur `/sw.js`) in inbox/oberflaeche/version.js, `trusted-types worker` in inbox/seiten.py, neuer Test `test_worker_laden_nur_ueber_die_richtlinie` (zuerst rot, dann grün); Commit 4454c3f.
Hinweis F002 (LOW, kein Bruch): `_verworfenes_pruefen` (inbox/speicher.py:1421-1431) sieht weiter unsichtbare verworfene Einträge; die Spec nennt nur Dublette, Grenze und Ersetzen. Tech-Lead-Entscheidung: bleibt außerhalb dieses Pakets, wird als eigenes Issue festgehalten.

### Runde 2
**Adversary:** Fix nachgeprüft in der echten Web-App (Chromium 161, Wegwerf-DB): Service Worker registriert und aktiv (`reg ... active: True`), nach Neuladen `controller True`, `update ok`, keine CSP- oder Trusted-Types-Fehler. Gegenprobe `innerHTML` wird abgewiesen, die Durchsetzung ist aktiv. Absuche aller Skripte unter inbox/oberflaeche nach DOM-Senken ohne Treffer (inbox/oberflaeche/version.js:20-23, inbox/oberflaeche/version.js:109). Bestätigungsseite im Browser: Warnsatz sichtbar, Skript läuft unter Nonce und Trusted Types, Abbrechen führt zurück (inbox/oauth.py:127-145). 52 Tests grün.
**Implementierer:** keine weiteren Änderungen nötig.

## Herkunft der Vorbedingungen

Keine Vorbedingungen aus fremden Quellen; alle Daten im Test sind erfundene Werte.

## Verdict

VERDICT: VERIFIED

## Geprüfte Dateien

- sha256:5ea0e5219035afe015e22d4de1faa746da9c3441fd562edaef8bed24a6f2576b  inbox/oauth.py

## Prüfbasis

- base: e88d825499efbf62ae264cb2e04eeb0cbe9c0564
- blob:7ecc71ec0776393112886b51bc860ebf2cb8efc6  inbox/oauth.py
- fp:8ed299bc1b2d8e8fc77b028886baced7ac45203f874aa81b93826376a897c768  inbox/oauth.py

## Geprüfte Dateien

- sha256:5ea0e5219035afe015e22d4de1faa746da9c3441fd562edaef8bed24a6f2576b  inbox/oauth.py

## Prüfbasis

- base: 57d0e3c739a485dbf299f142de8c4cfbc066bcda
- blob:7ecc71ec0776393112886b51bc860ebf2cb8efc6  inbox/oauth.py
- fp:8ed299bc1b2d8e8fc77b028886baced7ac45203f874aa81b93826376a897c768  inbox/oauth.py
