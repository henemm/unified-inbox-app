# Adversary Dialog — intro-herkunft
Spec: docs/specs/feature/intro-herkunft.md
Datum: 2026-12-26

## Checkliste
- [x] **AC-1:** Ein Termin mit unbekannter Herkunft zeigt das Woher der externen Teilnehmer, die einen geltenden Woher-Text haben (Name und Text); eigene Teilnehmer und Teilnehmer ohne Text erscheinen nicht. — Beleg: Test 1 bis 3 und 9 grün
- [x] **AC-2:** Beim Claude-Lauf kommen Personen mit bevorstehendem, nicht abgesagtem Termin zuerst dran, früherer Termin zuerst; höchstens 15 je Lauf; die Konnektor-Ausgabe nennt den Termin. — Beleg: Test 4 und 7 grün
- [x] **AC-3:** Personen und Konten mit „Nicht für Claude“ gelangen weiterhin nie in die Auswahl für Claude. — Beleg: Test 5 und Probe grün
- [x] **AC-4:** Ein Woher-Text des Betreibers wird nie überschrieben; Claude schreibt nur mit Beleg (#69 unverändert). — Beleg: schon_da ab
- [x] **AC-5:** Der Auftragstext der Morgen-Sitzung verlangt, eine Vorstellung als „Intro durch <Name>“ mit der Vorstellungs-Mail als Beleg festzuhalten. — Beleg: Test 8 grün
- [x] **AC-6:** Alle neuen Texte stehen im deutschen und englischen Katalog; keine Schemaänderung, keine neue Bibliothek, keine neue schreibende Web-Adresse. — Beleg: set(de) == set(en)
- [ ] **AC-7 (nachgelagert):** Auf dem Server läuft der Zeitgeber der Morgen-Sitzung von selbst. Nach einem angestoßenen Lauf zeigt der echte Termin vom 7.1. das Woher seiner externen Teilnehmer (mindestens eines mit Text; bei Vorstellung „Intro durch“). Beleg nur in Worten, ohne echte Namen und Mailinhalte, mit `workflow.py nachweis AC-7 '<beleg>'`; #235 wird erst danach geschlossen. — NACHGELAGERT

## Dialog

### Runde 1
**Adversary:** Zielgerichtete Tests (test_woher_termin, test_heute, test_speicher, test_woher, test_morgen, test_texte, test_konnektor) selbst ausgeführt: 212 passed, 1 skipped (Firefox nicht verfügbar, test_oberflaeche.py:81, Chromium lief). Diff gelesen. Eigene Probe-Tests (außerhalb des Repos): Person mit zwei Terminen bekommt den früheren; laufender Termin (Beginn vor 10 min) gibt keinen Vorrang; ganztägiger Termin heute gibt Vorrang und steht vor dem Termin morgen; Person mit Termin und "Nicht für Claude": für Claude weder in ohne_woher noch in termine, für den Betreiber ja. AC-1 beleg: speicher.py:3520 _teilnehmer_woher filtert eigene über _ist_extern und verlangt gilt-Woher; Test 1 bis 3 und 9 grün. AC-2: speicher.py:1018/1040, Sortierung (beginn, id), Obergrenze [:15], abgesagte per t.abgesagt = 0, vergangene per beginn >= jetzt; Test 4 und 7 grün. AC-3: _FUER_CLAUDE_TERMIN im Termin-Vorrang, personen(fuer_claude) unverändert; Test 5 und Probe grün. AC-4: woher_schreiben unverändert, Test 6 schon_da. AC-5: morgen.py:48, Test 8. AC-6: Kataloge Zeile 266 und 352 in beiden Dateien, set(de) == set(en) in Test 10 und test_texte grün; im Diff kein CREATE/ALTER TABLE, keine neue Route, keine neue Bibliothek.
**Implementierer:** (nicht beteiligt; Prüfung allein aus Spec und Diff)

### Runde 2
**Adversary:** Gezielte Angriffe auf Lücken. (a) Herkunft "vermutet" oder "sicher" ohne Woher-Zeile: app.js:2243 zeigt Woher nur bei stufe === 'unbekannt'; das ist Entscheidung 3 der Spec, also Absicht, kein Bruch. (b) Für Claude: teilnehmer_woher nutzt _woher(fuer_claude); ein Claude-Text mit ausgenommenem Beleg liefert text None und wird übersprungen; Termine mit verborgener Person fehlen für Claude schon in termine() durch _FUER_CLAUDE_TERMIN. (c) Mehr als 15 Personen: Test 4 mit 20 Personen, Länge 15, Rest in alter Reihenfolge. (d) Überschreiben von Betreiber-Woher: schon_da. (e) XSS: app.js nutzt text-Eigenschaft über el(), kein innerHTML. (f) Rückwärtskompatibilität: Schlüsselsatz der schlanken Heute-Termine in test_heute und test_speicher angepasst, beide grün; weitere Verbraucher des Feldes nicht gebrochen (212 grün). (g) Sortierstabilität: gleiche Termine ordnen nach Termin-Nummer, dann bisherige Personenreihenfolge, deterministisch. Kein Bruch gefunden.
**Implementierer:** (nicht beteiligt)

Finding:
  ID: F001
  Severity: LOW
  Category: spec_violation
  Code reference: inbox/oberflaeche/app.js:2245
  Description: Zeile "Woher" erscheint nur bei Herkunft unbekannt; bei "vermutet" ohne Beleg-Zeile bleibt das Woher unsichtbar.
  Spec requirement: AC-1 — Termin mit unbekannter Herkunft; Entscheidung 3 legt es so fest.
  Conflict: Kein Bruch, Spec-Klarstellung nötig: Ist es gewollt, dass bei vermuteter Herkunft das Woher nie erscheint?
  Remediation: Spec bestätigt Absicht; ggf. Folgepaket.

Confirmation:
  AC: AC-1
  Code reference: inbox/speicher.py:3520
  Evidence: _teilnehmer_woher liefert nur externe Teilnehmer mit geltendem Woher-Text; Tests 1 bis 3 und 9 grün.
  Status: CONFIRMED

Confirmation:
  AC: AC-1
  Code reference: inbox/oberflaeche/app.js:2245
  Evidence: Zeile Woher mit Name und Text, bei mehreren +N, nur bei unbekannter Herkunft; Browser-Test 9 grün.
  Status: CONFIRMED

Confirmation:
  AC: AC-2
  Code reference: inbox/speicher.py:1040
  Evidence: _naechste_termine ohne abgesagte und eigene, frühester bevorstehender je Person; Sortierung vorn + neu + rest, höchstens 15; Test 4 und Probe grün.
  Status: CONFIRMED

Confirmation:
  AC: AC-2
  Code reference: inbox/konnektor.py:268
  Evidence: Zeile enthält "Termin N am Beginn (daher vorn)" für Personen mit Termin; Test 7 grün.
  Status: CONFIRMED

Confirmation:
  AC: AC-3
  Code reference: inbox/speicher.py:1018
  Evidence: Auswahl geht weiter über personen(fuer_claude) und _FUER_CLAUDE_TERMIN; gesperrte Person und Konto fehlen bzw. geben keinen Vorrang; Test 5 und Probe grün.
  Status: CONFIRMED

Confirmation:
  AC: AC-4
  Code reference: inbox/speicher.py:3520
  Evidence: Betreiber-Text bleibt mit Herkunft ich sichtbar, woher_schreiben lehnt mit schon_da ab (unverändert); Test 6 grün.
  Status: CONFIRMED

Confirmation:
  AC: AC-5
  Code reference: inbox/morgen.py:48
  Evidence: Auftrag verlangt Termin-Personen zuerst und "Intro durch <Name>: " mit Vorstellungs-Mail als Beleg; Test 8 grün.
  Status: CONFIRMED

Confirmation:
  AC: AC-6
  Code reference: inbox/texte_de.py:352
  Evidence: web.heute.woher, web.heute.woher_mehr, konnektor.woher_termin in de und en vorhanden; Test 10 und test_texte grün; keine Schema-, Routen- oder Bibliotheksänderung im Diff.
  Status: CONFIRMED

Confirmation:
  AC: AC-6
  Code reference: inbox/texte_en.py:352
  Evidence: englische Gegenstücke vorhanden (Known from, Appointment ... hence first).
  Status: CONFIRMED

## Herkunft der Vorbedingungen

kein Sprachprofil konfiguriert (`precondition_origins.default_lang`)

## Verdict

VERDICT: VERIFIED
Tests: 212 passed, 0 failed, 1 übersprungen (Firefox nicht verfügbar)
Checklist: AC-1 bis AC-6 bewiesen; AC-7 ist Einsatz, nachgelagert.

## Geprüfte Dateien

- sha256:2cc04e1671f03d057e0c5af0a0f76cc0130ffb70b54fcf6e5006dc0983ae8a36  inbox/konnektor.py
- sha256:884df34b50b4c45a89fe6fbe5fe44b0912bc7a6b3d4352276529fcfcf9e4af79  inbox/morgen.py
- sha256:15745010480877769844afa03503c896c1b3155416ad08f6f5639d30ffdb5585  inbox/oberflaeche/app.js
- sha256:48a02e091cee08062b93d54e8671f2cc914d0a7f3cb2fec22e66d32a0455b11a  inbox/speicher.py
- sha256:5792e2d0da53a1575f97b28d59b38f69ef941fff35d2e4420b4409fbc0b38493  inbox/texte_de.py
- sha256:784f9a7dcd9f44a6e93e3203c8679fc09e3bbf126aaed9d8682ff9b9da289b3e  inbox/texte_en.py

## Prüfbasis

- base: 5edc50ba2c32756d1a4a56fd4488fec5adf99aa6
- blob:b5f5847c0cd8fd12e38e6246df1058f77bcf7b4c  inbox/konnektor.py
- blob:a90183be774c77468fefcdc14ca2db7f22258d22  inbox/morgen.py
- blob:442a18cf894b92f0334877bcf2f250447e83d159  inbox/oberflaeche/app.js
- blob:d926ef00c5377bb5a5352d4481331f42defa7084  inbox/speicher.py
- blob:ad93292a1485cd43ce4f82e16d3eb7e96341d7e0  inbox/texte_de.py
- blob:f4178392aa959393c4673e054e95a2e06ef90df9  inbox/texte_en.py
- fp:ad5546ca24023452bd5122b920db8ef1e90eb924ceae1357dd321da118b8e7d3  inbox/konnektor.py
- fp:47db0c38d3bab492fa3786565f0479fce2b2e90c616e3e4761e7bab741310d07  inbox/morgen.py
- fp:562a428dc0ad381ca94da9a3ec98896988eea1d4fce54aa577a872a8b7ae9561  inbox/oberflaeche/app.js
- fp:029985d74c9296932e5d1b667b8bf65476d5b60d0f6c411b125ecdee90d006fa  inbox/speicher.py
- fp:a8a03997e4fd6123e2099fb921b6331dc0f3794a65a924522d53a63443979d62  inbox/texte_de.py
- fp:fba85eb5900076b06265e07d8dc954b108d3b98e8df3207ca45ee8b94bd9b274  inbox/texte_en.py

## Geprüfte Dateien

- sha256:2cc04e1671f03d057e0c5af0a0f76cc0130ffb70b54fcf6e5006dc0983ae8a36  inbox/konnektor.py
- sha256:884df34b50b4c45a89fe6fbe5fe44b0912bc7a6b3d4352276529fcfcf9e4af79  inbox/morgen.py
- sha256:15745010480877769844afa03503c896c1b3155416ad08f6f5639d30ffdb5585  inbox/oberflaeche/app.js
- sha256:48a02e091cee08062b93d54e8671f2cc914d0a7f3cb2fec22e66d32a0455b11a  inbox/speicher.py
- sha256:5792e2d0da53a1575f97b28d59b38f69ef941fff35d2e4420b4409fbc0b38493  inbox/texte_de.py
- sha256:784f9a7dcd9f44a6e93e3203c8679fc09e3bbf126aaed9d8682ff9b9da289b3e  inbox/texte_en.py

## Prüfbasis

- base: 5edc50ba2c32756d1a4a56fd4488fec5adf99aa6
- blob:b5f5847c0cd8fd12e38e6246df1058f77bcf7b4c  inbox/konnektor.py
- blob:a90183be774c77468fefcdc14ca2db7f22258d22  inbox/morgen.py
- blob:442a18cf894b92f0334877bcf2f250447e83d159  inbox/oberflaeche/app.js
- blob:d926ef00c5377bb5a5352d4481331f42defa7084  inbox/speicher.py
- blob:ad93292a1485cd43ce4f82e16d3eb7e96341d7e0  inbox/texte_de.py
- blob:f4178392aa959393c4673e054e95a2e06ef90df9  inbox/texte_en.py
- fp:ad5546ca24023452bd5122b920db8ef1e90eb924ceae1357dd321da118b8e7d3  inbox/konnektor.py
- fp:47db0c38d3bab492fa3786565f0479fce2b2e90c616e3e4761e7bab741310d07  inbox/morgen.py
- fp:562a428dc0ad381ca94da9a3ec98896988eea1d4fce54aa577a872a8b7ae9561  inbox/oberflaeche/app.js
- fp:029985d74c9296932e5d1b667b8bf65476d5b60d0f6c411b125ecdee90d006fa  inbox/speicher.py
- fp:a8a03997e4fd6123e2099fb921b6331dc0f3794a65a924522d53a63443979d62  inbox/texte_de.py
- fp:fba85eb5900076b06265e07d8dc954b108d3b98e8df3207ca45ee8b94bd9b274  inbox/texte_en.py
