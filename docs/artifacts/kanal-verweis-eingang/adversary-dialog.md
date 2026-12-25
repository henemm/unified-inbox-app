# Adversary Dialog — kanal-verweis-eingang
Spec: docs/specs/fast/kanal-verweis-eingang.md
Datum: 2026-12-25 21:11

## Checkliste
- [x] **AC-1:** Given eine Mail mit Message-ID `<abc@beispiel.example>` / When sie gelesen wird / Then trägt die Rohnachricht die `adresse` `message://%3Cabc%40beispiel.example%3E`; ohne Message-ID bleibt `adresse` leer. — Beleg: mail_adresse(selbst[0]
- [x] **AC-2:** Given eine Unterhaltung, deren letzte Nachricht eine Adresse trägt / When der Eingang geladen wird / Then enthält `letzte.adresse` diese Adresse, sonst einen leeren Text. — Beleg: liefert letzte.adresse
- [x] **AC-3:** Given Unterhaltungen aller Kanäle im Eingang und in „Heute“ / When die Zeilen erscheinen / Then zeigt jede links eine Kachel mit Zeichen und dem Kanalwort aus dem Textkatalog, und das Kanalwort ist mindestens 11 px groß. — Beleg: kanalKachel (app.js:155)
- [x] **AC-4:** Given eine Mail-Unterhaltung / When die Zeile erscheint / Then steht unter dem Anriss „Konto <Bezeichnung>“; bei anderen Kanälen steht dort keine Konto-Zeile. — Beleg: Konto-Zeile nur bei kanal mail
- [x] **AC-5:** Given eine letzte Nachricht mit bekannter Adresse (`message:`, `https:`, `whatsapp:`, `sgnl:`, `imessage:`, `linkedin:`) / When die Zeile erscheint / Then gibt es rechts einen Pfeil-Link mit dem Namen „Im Original öffnen“, dessen Ziel genau diese Adresse ist und dessen Tippfläche mindestens 44 × 44 px misst. — Beleg: Pfeil 44x44
- [x] **AC-6:** Given eine letzte Nachricht ohne oder mit unbekannter Adresse (zum Beispiel `javascript:`) / When die Zeile erscheint / Then gibt es keinen Pfeil. — Beleg: kein Pfeil
- [x] **AC-7:** Given der Pfeil wird getippt / When der Link folgt / Then öffnet sich nicht zusätzlich die Unterhaltung (Hash bleibt unverändert); Tippen auf die übrige Zeile öffnet die Unterhaltung wie bisher. — Beleg: stopPropagation
- [x] **AC-8:** Given der Textkatalog / When er geprüft wird / Then haben alle neuen Texte Deutsch und Englisch, und kein sichtbarer Text steht im Code. — Beleg: beide Sprachen
- [x] **AC-9:** Given Eingang und „Heute“ in Hell und Dunkel auf Handy- und Rechnerbreite / When die Seiten geprüft werden / Then gibt es keine automatisch erkennbaren Kontrast- oder Bedienbarkeitsfehler und kein waagerechtes Scrollen (bestehende Barrierefreiheitsprüfung). — Beleg: Tests grün in Chromium

## Dialog

### Runde 1
**Adversary:** Suite: 268 passed, 52 skipped (Firefox/WebKit nicht verfügbar, Chromium lief; 76 UI-Tests grün). Diff gelesen. Angriffe: (a) Adresse über 2000 Zeichen: inbox/mail.py:374-380 mail_adresse liefert dann "" (probiert: Message-ID mit 2100 Zeichen -> Länge 0), Speicher inbox/speicher.py:2439 würde sonst mit text_lesen(…,2000) ablehnen; kein Absturz. (b) Sonderzeichen: <a%b/c?d#e@x.example> -> message://%3Ca%25b%2Fc%3Fd%23e%40x.example%3E, Leerzeichen/ä korrekt kodiert; leere ID <> ist durch _KENNUNG (inbox/mail.py:27, mindestens ein Zeichen) nicht möglich. (c) javascript: -> originalAdresse (inbox/oberflaeche/app.js:609) lässt nur ORIGINAL_SCHEMATA zu, sonst null, kein Pfeil. (d) AC-1: mail_adresse(selbst[0]) nur bei vorhandener Message-ID, sonst "". (e) AC-2: inbox/speicher.py:2686/2699 liefert letzte.adresse (Spalte NOT NULL DEFAULT '' -> leerer Text). (f) AC-8: inbox/texte_de.py:357-358 und inbox/texte_en.py:357-358 beide Sprachen, Texte nur über t().
**Implementierer:** (nicht befragt; Belege aus Code und Tests)

### Runde 2
**Adversary:** AC-7: Pfeil ist Geschwister von a.zeile, nicht darin (inbox/oberflaeche/app.js:187-188), click und pointerdown mit stopPropagation (app.js:166-167), Test grün. AC-3/4/5: kanalKachel (app.js:155) mit Wort 11 px (app.css:313), Konto-Zeile nur bei kanal mail (app.js:183), Pfeil 44x44 (app.css:317-). AC-6/9: Tests grün in Chromium. Heute nutzt dieselbe zeile() (app.js:237/444). Restfund: globale Regel a.original (app.css:420, margin-top 12px, für Seite Unterhaltung) wirkt auch auf den Pfeil, weil die Eingangsregel kein margin setzt; Pfeil sitzt dadurch 12 px tiefer als beabsichtigt (kosmetisch, Tests messen nur Größe). Kein Bruch der AC.
**Implementierer:** (nicht befragt)

## Herkunft der Vorbedingungen

kein Sprachprofil konfiguriert (`precondition_origins.default_lang`)

## Befunde und Bestätigungen

Finding:
  ID: F001
  Severity: LOW
  Category: anti_pattern
  Code reference: inbox/oberflaeche/app.css:420
  Description: globale Regel a.original (margin-top 12px) trifft auch den neuen Pfeil im Eingang (position absolute, top 38px), Versatz um 12 px.
  Spec requirement: AC-9 — keine Bedienbarkeitsfehler
  Conflict: nur kosmetisch, Tippfläche und Tests unberührt.
  Remediation: margin: 0 in ul.eingang a.original setzen oder Klassen trennen.

Confirmation:
  AC: AC-1
  Code reference: inbox/mail.py:374
  Evidence: mail_adresse kodiert die Message-ID, leer ohne ID oder über 2000 Zeichen.
  Status: CONFIRMED

Confirmation:
  AC: AC-2
  Code reference: inbox/speicher.py:2699
  Evidence: letzte.adresse aus nachrichten.adresse, Standard leer.
  Status: CONFIRMED

Confirmation:
  AC: AC-3
  Code reference: inbox/oberflaeche/app.js:155
  Evidence: kanalKachel mit Zeichen und Kanalwort aus dem Katalog, 11 px.
  Status: CONFIRMED

Confirmation:
  AC: AC-8
  Code reference: inbox/texte_de.py:357
  Evidence: neue Schlüssel in Deutsch und Englisch (inbox/texte_en.py:357).
  Status: CONFIRMED

## Verdict

═══════════════════════════════════════
VERDICT: VERIFIED
═══════════════════════════════════════
Tests: 268 passed, 0 failed, 52 übersprungen (Firefox/WebKit nicht installiert; Chromium grün)
Edge cases: Adresse über 2000, javascript:, Sonderzeichen, Pfeil ohne Unterhaltung: alle geprüft, nichts gebrochen
Regressions: None found
Checklist: 9/9 points proven; F001 LOW kosmetisch

## Geprüfte Dateien

- sha256:cee1c52ae40a0e9f2352366051f306f9e47ed67a1ad700ac5eac15e3a248726a  inbox/mail.py
- sha256:76da86b13a3f6d21670df5e21d9f4810be4e28f6b8a041773662911e74a0bed1  inbox/oberflaeche/app.css
- sha256:6fe5ea012182aa59f86228f31928cd8c296b93026ce07141d199234ae0aaad83  inbox/oberflaeche/app.js
- sha256:c3cc94e074a2a195e01fd06e0a749dbf06786c5b167f7340dbd89e1772d1a6d4  inbox/speicher.py
- sha256:2979b3eea23bb561da2d936d84436f461ca9f3521df47e899e10cff11b8db953  inbox/texte_de.py

## Prüfbasis

- base: 0be7ad6bffde638b92dde1d3705d9c1531c83503
- blob:ae2544b1125d8b64f8312def525ff7e744bc2422  inbox/mail.py
- blob:ce04f5ac42384e575a4f5e4da827a346877ee3bd  inbox/oberflaeche/app.css
- blob:7ee38d812050444a3a9b66060addb84856aa922b  inbox/oberflaeche/app.js
- blob:f6675dea4a2b2ae9d38cf40ff7c0ecaf92419dd3  inbox/speicher.py
- blob:03bf9095eadcd2cf16f672d2d58ef071b5d5a155  inbox/texte_de.py
- fp:d023ba03c38d5c2c10deaca0f1e72446a4ce1da7e1881166719580ecadfd8522  inbox/mail.py
- fp:573fb7b75736f9a65071c11c594b8802245e7d50e4622f58577ca265d3df65e4  inbox/oberflaeche/app.css
- fp:cb122ee8331a4dfd44a53f3c7fa084f51afdea6dcd6c2316640027c7819a661d  inbox/oberflaeche/app.js
- fp:496f5e8c54cad15ec803b81582d5c2117e1cfc1ccd5439fcb0f25d8e3a649fb5  inbox/speicher.py
- fp:ab28f3a81eb6e0306d4f3c5663e656dd1ff2923fdc4d33fee74947a76f3b23bf  inbox/texte_de.py

## Geprüfte Dateien

- sha256:cee1c52ae40a0e9f2352366051f306f9e47ed67a1ad700ac5eac15e3a248726a  inbox/mail.py
- sha256:76da86b13a3f6d21670df5e21d9f4810be4e28f6b8a041773662911e74a0bed1  inbox/oberflaeche/app.css
- sha256:6fe5ea012182aa59f86228f31928cd8c296b93026ce07141d199234ae0aaad83  inbox/oberflaeche/app.js
- sha256:c3cc94e074a2a195e01fd06e0a749dbf06786c5b167f7340dbd89e1772d1a6d4  inbox/speicher.py
- sha256:2979b3eea23bb561da2d936d84436f461ca9f3521df47e899e10cff11b8db953  inbox/texte_de.py

## Prüfbasis

- base: 0be7ad6bffde638b92dde1d3705d9c1531c83503
- blob:ae2544b1125d8b64f8312def525ff7e744bc2422  inbox/mail.py
- blob:ce04f5ac42384e575a4f5e4da827a346877ee3bd  inbox/oberflaeche/app.css
- blob:7ee38d812050444a3a9b66060addb84856aa922b  inbox/oberflaeche/app.js
- blob:f6675dea4a2b2ae9d38cf40ff7c0ecaf92419dd3  inbox/speicher.py
- blob:03bf9095eadcd2cf16f672d2d58ef071b5d5a155  inbox/texte_de.py
- fp:d023ba03c38d5c2c10deaca0f1e72446a4ce1da7e1881166719580ecadfd8522  inbox/mail.py
- fp:573fb7b75736f9a65071c11c594b8802245e7d50e4622f58577ca265d3df65e4  inbox/oberflaeche/app.css
- fp:cb122ee8331a4dfd44a53f3c7fa084f51afdea6dcd6c2316640027c7819a661d  inbox/oberflaeche/app.js
- fp:496f5e8c54cad15ec803b81582d5c2117e1cfc1ccd5439fcb0f25d8e3a649fb5  inbox/speicher.py
- fp:ab28f3a81eb6e0306d4f3c5663e656dd1ff2923fdc4d33fee74947a76f3b23bf  inbox/texte_de.py
