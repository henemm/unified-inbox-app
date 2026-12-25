# Adversary Dialog — antworten-5-web-stil-ausgang
Spec: docs/specs/fast/antworten-web-stil-setup.md
Datum: 2026-12-25 10:44

## Checkliste
- [x] **AC-1:** An der Person mit mindestens zwei gesendeten Mails zeigt der Abschnitt „Dein Stil mit {Name}“ Du oder Sie, Anrede, Gruß, Länge und Sprache mit den Werten des Dienstes, darunter den Satz „Ermittelt aus {n} Mails …“ mit richtiger Zahl; ohne Mails und ohne Änderung fehlt der Abschnitt.
- [x] **AC-2:** „Ändern“ öffnet den Block „{Merkmal} ändern“; „Sichern“ speichert den Wert, die Zeile zeigt ihn sofort mit „von dir geändert am …“, und ein erneutes Laden der Seite zeigt ihn weiterhin; bei „Gruß“ werden Gruß und Unterschrift gemeinsam gesichert.
- [x] **AC-3:** „Wie ermittelt“ entfernt die Änderung des Merkmals; die Zeile zeigt wieder den ermittelten Wert ohne „von dir geändert“, der Satz „Ermittelt aus …“ bleibt richtig.
- [x] **AC-4:** Ungültige Eingaben (zu langer Text, leeres Feld, Wert außerhalb der Auswahl) und ein Fehler des Dienstes lassen den Block offen und zeigen die Fehlermeldung; gespeichert wird nichts.
- [x] **AC-5:** Bei weniger als zwei Mails an die Person zeigt der Abschnitt die allgemeinen Werte mit dem Satz „Gilt, bis du einer Person zweimal geschrieben hast.“; ab der zweiten Mail die eigenen mit dem Satz „Ermittelt aus …“.
- [x] **AC-6:** Unter dem Schalter „Nicht für Claude“ an der Person steht der Satz „Claude sieht diese Person nicht und entwirft ihr keine Antworten.“ in Deutsch und Englisch.
- [x] **AC-7:** Alle neuen Texte stehen im Textkatalog in Deutsch und Englisch (die Katalog-Tests bleiben grün), die Oberfläche läuft auf Rechner- und Handybreite ohne waagerechtes Scrollen und ohne Verstoß gegen die Zugänglichkeitsprüfung (axe) im Browser-Test.
- [x] **AC-8:** Alle Tests nutzen nur erfundene Daten; die bestehenden Tests bleiben grün.

## Dialog

### Runde 1
**Adversary:** Nachprüfung F001/F002. tests/test_oberflaeche_stil.py 29 passed. Eigene Probe (Datei gelöscht): Gruß+Unterschrift ändern, zweiter Aufruf /aendern unterschrift mit 500 beim ersten Versuch, Handybreite. Ergebnis: Gruß gespeichert und in der Zeile sichtbar, Block offen mit web.fehler, Gruß-Feld zeigt "Bis bald", kein waagerechtes Scrollen; Wiederholung sendet nur die Unterschrift (gesendet: gruss, unterschrift[500], unterschrift), danach kein Fehler und Block zu. Gruß geleert (Leerzeichen) oder Sichern ohne Änderung: kein Aufruf, Stil unverändert. Gesamtlauf 2024 passed, 226 skipped (bestehende Skips), 0 failed.
**Implementierer:** Keine Rückmeldung, Prüfung gegen den Code.

### Runde 2
**Adversary:**
**Implementierer:**

## Herkunft der Vorbedingungen

kein Sprachprofil konfiguriert (`precondition_origins.default_lang`)

## Befunde

Keine neuen Befunde. F001 und F002 behoben. Hinweis (kein Fehler): Das Eingabefeld hat maxlength, der Browser schneidet zu langen Text ab; die Gültigkeitsprüfung in stilGueltig greift zusätzlich.

## Confirmations
Confirmation:
  AC: AC-1
  Code reference: inbox/oberflaeche/app.js:1042
  Evidence: personStil baut Abschnitt aus Stil; Tests grün
  Status: CONFIRMED

Confirmation:
  AC: AC-2
  Code reference: inbox/oberflaeche/app.js:980
  Evidence: stilBlock sendet nur geänderte Felder, Gruß ohne Unterschrift sendet nur Gruß (F002 behoben), Teilerfolg lädt neu (F001 behoben)
  Status: CONFIRMED

Confirmation:
  AC: AC-3
  Code reference: inbox/oberflaeche/app.js:1004
  Evidence: zuruecksetzen je Merkmal; bei Teilerfolg teilweise() zeigt Stand
  Status: CONFIRMED

Confirmation:
  AC: AC-4
  Code reference: inbox/oberflaeche/app.js:1001
  Evidence: Ungültig oder Dienstfehler: Block offen mit web.fehler, kein Aufruf bei Ungültigkeit
  Status: CONFIRMED

Confirmation:
  AC: AC-5
  Code reference: inbox/oberflaeche/app.js:1048
  Evidence: gilt=allgemein zeigt Allgemein-Satz
  Status: CONFIRMED

Confirmation:
  AC: AC-6
  Code reference: inbox/texte_de.py:1
  Evidence: Satz im Katalog, Test test_satz_unter_nicht_fuer_claude grün
  Status: CONFIRMED

Confirmation:
  AC: AC-7
  Code reference: inbox/texte_en.py:1
  Evidence: Katalog de/en, axe und Handybreite im Test grün, Probe ohne waagerechtes Scrollen
  Status: CONFIRMED

Confirmation:
  AC: AC-8
  Code reference: inbox/oberflaeche/app.js:1
  Evidence: nur erfundene Daten, Gesamtlauf 2024 passed, 0 failed
  Status: CONFIRMED


## Verdict

═══════════════════════════════════════
VERDICT: VERIFIED
═══════════════════════════════════════
Tests: 2024 passed, 0 failed, 226 übersprungen (tests/test_oberflaeche_stil.py: 29 passed)
Edge cases: Teilerfolg Gruß mit Wiederholung, leerer Gruß, Sichern ohne Änderung, Handybreite, alle geprüft, keine gebrochen
Regressions: None found
Checklist: 8/8 points proven

## Geprüfte Dateien

- sha256:2bcb2b41b8c512a0ffb60db6505092aed532f73837e0ed62f4b8f9e4ae61cae5  inbox/oberflaeche/app.js
- sha256:b3816af44798b151f04d8ac1204a30b8a9199e3cd63365379ac7fc994ed72eb1  inbox/texte_de.py
- sha256:30aabb6f24fd794e51beda5493a2372763e265720cb0379c465b0ffa0a3f9fde  inbox/texte_en.py

## Prüfbasis

- base: 943bc48b2473e3b5ed49830e5b509d765927a719
- blob:5eff6d531992a745e68d635151d74a59684fc3b1  inbox/oberflaeche/app.js
- blob:4c967cb9bff70bf9d2ba81881a14c87ed91b00a8  inbox/texte_de.py
- blob:538150c8cf6bd8b18580cf22c182a3339a0f9e88  inbox/texte_en.py
- fp:7e3e343bdd96ff4f2dd87005cc8c867a47af838a22e8056904b59188c84ee3fc  inbox/oberflaeche/app.js
- fp:8344a254dd193aafd9dfdabf022a1c51263de969a2573a5e9f45127ca397ee88  inbox/texte_de.py
- fp:f1608aa97c53a9035f5975698fd2ff40eda84cfd1be55bc3dd1a05164d568a0d  inbox/texte_en.py

## Geprüfte Dateien

- sha256:2bcb2b41b8c512a0ffb60db6505092aed532f73837e0ed62f4b8f9e4ae61cae5  inbox/oberflaeche/app.js
- sha256:b3816af44798b151f04d8ac1204a30b8a9199e3cd63365379ac7fc994ed72eb1  inbox/texte_de.py
- sha256:30aabb6f24fd794e51beda5493a2372763e265720cb0379c465b0ffa0a3f9fde  inbox/texte_en.py

## Prüfbasis

- base: 943bc48b2473e3b5ed49830e5b509d765927a719
- blob:5eff6d531992a745e68d635151d74a59684fc3b1  inbox/oberflaeche/app.js
- blob:4c967cb9bff70bf9d2ba81881a14c87ed91b00a8  inbox/texte_de.py
- blob:538150c8cf6bd8b18580cf22c182a3339a0f9e88  inbox/texte_en.py
- fp:7e3e343bdd96ff4f2dd87005cc8c867a47af838a22e8056904b59188c84ee3fc  inbox/oberflaeche/app.js
- fp:8344a254dd193aafd9dfdabf022a1c51263de969a2573a5e9f45127ca397ee88  inbox/texte_de.py
- fp:f1608aa97c53a9035f5975698fd2ff40eda84cfd1be55bc3dd1a05164d568a0d  inbox/texte_en.py
