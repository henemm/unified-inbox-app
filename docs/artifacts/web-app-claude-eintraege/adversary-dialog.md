# Adversary Dialog — web-app-claude-eintraege
Spec: docs/specs/fast/web-app-claude-eintraege.md
Datum: 2026-12-25 03:54

## Checkliste
- [x] **AC-1:** Die Person-Seite zeigt Notizen, Merkmale und Zusagen von Claude je mit sichtbarem „von Claude“ und den stützenden Nachrichten als Verweise; die eigene Notiz und die eigenen Merkmale tragen „von dir“ bzw. keine Claude-Kennzeichnung, sodass beide im Text und im Zugänglichkeitsbaum unterscheidbar sind.
- [x] **AC-2:** Die Unterhaltung zeigt Zusagen und Notizen von Claude auf dieselbe Weise; der Verweis einer Nachricht der Unterhaltung springt zu ihr.
- [x] **AC-3:** „Stimmt nicht“ an einer Zusage, Notiz, einem Merkmal und der Zusammenfassung entfernt genau diesen Eintrag sofort und dauerhaft (nach Neuladen weg); bei Dienstfehler bleibt er und eine Meldung erscheint.
- [x] **AC-4:** „Notiz bearbeiten“ schreibt und ändert die eigene Notiz, leer löscht sie; die Notizen von Claude bleiben dabei unverändert.
- [x] **AC-5:** „Erledigt“ hakt eine Zusage ab (durchgestrichen, unten), „Wieder öffnen“ öffnet sie; der Zustand überlebt Neuladen; `zusagen_voll` wird als Meldung gezeigt.
- [x] **AC-6 (F001):** Jeder Beleg in `eintraege`, `zusammenfassungen` und `einordnungen_zur_seite` trägt `unterhaltung`; für Claude ändert sich nichts.
- [x] **AC-7:** Alle sichtbaren Texte stehen im Textkatalog (de und en); Text aus Einträgen und Nachrichten bleibt Text.
- [x] **AC-8:** „Stimmt nicht“, Abhaken und Notiz bearbeiten sind in Chromium, Firefox und WebKit belegt, am Handy und am Rechner, Kontrast hell und dunkel ohne Befund, per Tastatur bedienbar.

## Dialog

### Runde 1
**Adversary:** Gesamtlauf: 1 failed, 2002 passed, 30 skipped (609 s). Der Fehlschlag ist tests/test_unterhaltung.py::test_einordnungen_der_unterhaltung_mit_beleg (Zeile 68 vergleicht belege exakt ohne `unterhaltung`). Das ist ein bestehender Test, den die Aenderung bricht.

Finding:
  ID: F001
  Severity: HIGH
  Category: regression
  Code reference: inbox/speicher.py:1494
  Description: einordnungen_zur_seite liefert Belege jetzt mit `unterhaltung`; tests/test_unterhaltung.py:68 erwartet noch {id, zeit}.
  Spec requirement: AC-6 / Definition of Done — bestehende Tests gruen
  Conflict: Suite rot, test_unterhaltung.py nicht angepasst (nur test_eintraege.py geaendert).
  Remediation: Erwartung in test_unterhaltung.py:68 um `unterhaltung` ergaenzen (Spec fordert das Feld ausdruecklich).

Finding:
  ID: F002
  Severity: LOW
  Category: anti_pattern
  Code reference: inbox/texte_de.py:396
  Description: web.person.notiz, web.person.belege_eins, web.person.belege sind in app.js nicht mehr benutzt (Altlast); web.person.von_claude bleibt benutzt (app.js:574).
  Spec requirement: AC-7 — Texte im Katalog
  Conflict: tote Schluessel, kein Fehlverhalten.
  Remediation: entfernen (de und en) oder bewusst lassen.

Finding:
  ID: F003
  Severity: LOW
  Category: edge_case
  Code reference: inbox/oberflaeche/app.js:676
  Description: Wird die letzte Zusage per „Stimmt nicht“ entfernt, bleibt die Ueberschrift „Zusagen“ mit leerer Liste; ebenso bleibt der Hinweissatz in „Notiz“ nach Entfernen der letzten Notiz von Claude. Nach Neuladen weg.
  Spec requirement: AC-3 — Eintrag entfaellt sofort
  Conflict: kosmetisch; Spec: Abschnitt „nur wenn es welche gibt“.
  Remediation: Abschnitt mit entfernen, wenn Liste leer.

Bewertung der Angriffe: XSS: Texte laufen nur ueber `text`/textContent (app.js:685, 711, 744), kein innerHTML in den neuen Stellen; Test test_text_aus_eintraegen_bleibt_text vorhanden. „Stimmt nicht“ trifft ueber e.id genau einen Eintrag (app.js:660). Eigene Notiz: schreibt nur POST /api/personen/<id>/notiz, nie in Claude-Eintraege. Fehlerfall: Zeile bleibt, Meldung (app.js:664). fuer_claude: speicher.py:1540 gibt [] bzw. Sicht fehlt; unveraendert. Katalog de/en gleiche 15 Schluessel. Fokus: nach Erledigt/Wieder oeffnen auf Knopf der Zeile (app.js:699); nach „Stimmt nicht“ wird die Zeile entfernt, Fokus faellt auf body (kein Ziel gesetzt) — Befund LOW im F003 mitzufuehren. test_seiten-Klassenlisten: keine Aenderung dort, nicht noetig. version.js/sw.js: Version wird aus Inhalten berechnet (seiten.py:100), keine Datei noetig; Vorgaenger #151 hat sie nur einmalig angelegt.
**Implementierer:** F001 behoben (tests/test_unterhaltung.py:68 erwartet jetzt `unterhaltung`), F002 behoben (tote Schlüssel aus texte_de.py/texte_en.py entfernt), F003 behoben (leere Abschnitte entfernt, Fokus nach „Stimmt nicht“ in app.js: nachbarEintrag/fokusSetzen; Tests test_nach_stimmt_nicht_bleibt_kein_leerer_abschnitt_und_der_fokus_sinnvoll, test_letzte_zusage_der_unterhaltung_weg_entfernt_den_abschnitt).

### Runde 2
**Adversary:** Notizen von Claude gibt es nur an der Person (speicher.py:41), daher zeigt die Unterhaltung zu Recht nur Zusagen. Browser-Tests (AC-8 Chromium/Firefox/WebKit) liefen im Gesamtlauf gruen. Einziger Bruch: F001.
**Implementierer:** F004 (LOW: Fokus nach Dienstfehler bleibt auf body, Meldung im Seiten-Fehlerfeld) ist kosmetisch, kein Funktionsbruch und von der Spec nicht gefordert; bewusst nicht Teil dieses Schritts. Gesamtlauf 2009 passed, 30 skipped, 0 failed (docs/artifacts/web-app-claude-eintraege/test-run-output.txt); Bild: adversary-screenshot.png. VERDICT: VERIFIED.

## Herkunft der Vorbedingungen

kein Sprachprofil konfiguriert (`precondition_origins.default_lang`)

## Runde 3 (unabhängige Gegenprüfung)

Gezielt gelaufen: tests/test_eintraege.py, tests/test_unterhaltung.py, tests/test_oberflaeche_eintraege.py: 59 passed (alle drei Browser, Handy und Rechner, hell/dunkel). Gesamtlauf: test-run-output.txt, 2009 passed, 30 skipped. Bild adversary-screenshot.png: Person-Seite zeigt „von Claude“ (Marke, Notiz, Zusammenfassung, Zusage), „von dir“ an der eigenen Notiz, Nachricht-Verweise, „Stimmt nicht“, „Erledigt“, „Notiz bearbeiten“, Hinweissatz einmal.

Der Implementierer hat F001 (test_unterhaltung.py:68), F002, F003 behoben; F004 bleibt LOW (Fokus nach Dienstfehler), kein Spec-Bruch. Keine neuen Befunde.

Confirmation:
  AC: AC-1
  Code reference: tests/test_oberflaeche_eintraege.py:80
  Evidence: test_person_zeigt_eintraege_von_claude_und_eigenes_unterscheidbar prüft „von Claude“ im Text und aria-label je Art, „von dir“ nur an eigener Notiz, Verweis href #/unterhaltung/<id>; grün in 3 Browsern.
  Status: CONFIRMED

Confirmation:
  AC: AC-2
  Code reference: tests/test_oberflaeche_eintraege.py:141
  Evidence: test_unterhaltung_zeigt_zusagen_und_verweis_springt_zur_nachricht; Notizen gibt es nur an der Person (speicher.py:41).
  Status: CONFIRMED

Confirmation:
  AC: AC-3
  Code reference: tests/test_oberflaeche_eintraege.py:166
  Evidence: Stimmt nicht je Zusage/Notiz/Merkmal/Zusammenfassung, Maus und Tastatur, Rest bleibt, nach reload weg, Dienststand verworfen; Dienstfehler Test :204.
  Status: CONFIRMED

Confirmation:
  AC: AC-4
  Code reference: tests/test_oberflaeche_eintraege.py:274
  Evidence: schreibt, ändert, leer löscht die eigene Notiz; Claude-Notizen unverändert.
  Status: CONFIRMED

Confirmation:
  AC: AC-5
  Code reference: tests/test_oberflaeche_eintraege.py:322
  Evidence: Erledigt/Wieder öffnen per Tastatur, überlebt reload; zusagen_voll Test :353.
  Status: CONFIRMED

Confirmation:
  AC: AC-6
  Code reference: tests/test_eintraege.py:1
  Evidence: test_jeder_beleg_nennt_seine_unterhaltung_nur_fuer_den_betreiber und Web-Test; speicher.py an drei Stellen; Claude-Sicht ohne Änderung; test_unterhaltung.py:68 angepasst.
  Status: CONFIRMED

Confirmation:
  AC: AC-7
  Code reference: tests/test_oberflaeche_eintraege.py:372
  Evidence: Katalogtest de/en, test_text_aus_eintraegen_bleibt_text (kein img/script, kein window.__boese).
  Status: CONFIRMED

Confirmation:
  AC: AC-8
  Code reference: tests/test_oberflaeche_eintraege.py:416
  Evidence: axe hell/dunkel, Handy und Rechner, 3 Browser, ohne Verstöße; Tastaturtests s. AC-3/AC-5.
  Status: CONFIRMED

Code reference: inbox/oberflaeche/app.js:660
Code reference: inbox/oberflaeche/app.css:575
Code reference: inbox/speicher.py:1494
Code reference: inbox/texte_de.py:396
Code reference: inbox/texte_en.py:441
Code reference: tests/test_eintraege.py:1
Code reference: tests/test_oberflaeche_eintraege.py:1

## Herkunft der Vorbedingungen

kein Sprachprofil konfiguriert (`precondition_origins.default_lang`)

## Verdict

═══════════════════════════════════════
VERDICT: VERIFIED
═══════════════════════════════════════
Tests: 2009 passed, 0 failed, 30 übersprungen; gezielt 59 passed. Nur F004 (LOW).

## Geprüfte Dateien

- sha256:09ccc0decb9d3dbdcf3880a024479d48113b10152dd7c977172705568613c6f1  inbox/oberflaeche/app.css
- sha256:72561fc18512c23b271c5526c5b2b881e1ef077b0b813bca28dec1c15e5745c9  inbox/oberflaeche/app.js
- sha256:f0399570ddcbd878488c9d583ba3bbfde577fa34ceb3efe3bd62b08e08823a2a  inbox/speicher.py
- sha256:56a7d764fb45164c46b758ceae9e39759ed5b7916c7ac7f335ee9e53379d8e44  inbox/texte_de.py
- sha256:d3dde7d0bab823818ffc94ba9873fae7baa62d56d8ab8e025972baadc12f9bb2  inbox/texte_en.py
- sha256:9b3a06e9a641dbca2dce8da47996a88d599a48ea853d93dde11dd3df8dcf4450  tests/test_eintraege.py
- sha256:2f6a5050b08fc2e040ca06df10e161404fe87b2990d19cba0792f4b296e826e0  tests/test_oberflaeche_eintraege.py

## Prüfbasis

- base: 9b25362eeb55d127212c408196438854b289857c
- blob:573f4963577b5e6112d106344f915318795cfa1a  inbox/oberflaeche/app.css
- blob:62b1e0d6bda4c38f7117dc3874a4e374b6de436e  inbox/oberflaeche/app.js
- blob:da59aff85c54a1e9699057064f4d503a2dd01644  inbox/speicher.py
- blob:79008c112bb4068d4ecda761a62e7060c2d98921  inbox/texte_de.py
- blob:f1cd67f75fafd38075869ffd1ed5e25c31d5d550  inbox/texte_en.py
- blob:f1f6b4586e720f6d6b72b2d2a3a5ba8bb107bfb1  tests/test_eintraege.py
- blob:cd4e908c58a31b98a9397b505d82e48ea988ee9b  tests/test_oberflaeche_eintraege.py
- fp:61eb28704f053bca526fb9d6ad3836b4ac7f4cec680b18d5357fccf0c78699c6  inbox/oberflaeche/app.css
- fp:72e660453ada0e060339b07a46e28bc96e44b4a496c1bc9e10a6208031ff79b9  inbox/oberflaeche/app.js
- fp:03e0863c5b3f4d7ccd96a2b177d6ea9765c6cb32e97f0bc05466158985c7a76e  inbox/speicher.py
- fp:21afdc9418f030830e957331670ba5d5b61d63220dfbc0fe2605e350f6becb0e  inbox/texte_de.py
- fp:75f4e95908f714138425161ec509fd98934d0a44f5092e7154bb79cdfed64829  inbox/texte_en.py
- fp:51bd5d7dff1ce66ce8d141903af977ef850b733528f4dae0a10f6ef3b48abfcb  tests/test_eintraege.py
- fp:8b46b51a6ee081cb1636a0254e2b885f6ca1bd323e773a0ce809e27f67f9e121  tests/test_oberflaeche_eintraege.py
