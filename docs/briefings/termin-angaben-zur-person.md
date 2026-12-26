---
spec_file: docs/specs/feature/termin-angaben-zur-person.md
spec_sha256: 7347e3f7090eabeef2992b60070d2a0d3879fcbf20d1e8a4c37d66cb6d95430b
spec_frozen_sha256: df54e16daaffbb44dccfdfb058dadde0a6a35490f5156a9fc9c15366f89d8185
---

# PO-Briefing: termin-angaben-zur-person

- **Spec:** docs/specs/feature/termin-angaben-zur-person.md
- **Issue:** #76
- **Erstellt:** 2026-12-26

## Was gebaut wird

Einmalige Termine mit externer Person zeigen in den Notizen Name, Herkunft und letztes Thema.

## Sichtbare Änderung

- **Heute:** Die Notiz eines Termins enthält nur Ihren eigenen Text.
- **Danach:** Am Ende der Notiz steht, abgegrenzt durch zwei Markierungszeilen, je Person eine Zeile, zum Beispiel: „Jonas Albrecht · bekannt seit März über LinkedIn · zuletzt: Angebot Carport“. Höchstens 5 Personen.
- **Was wegfällt oder schlechter wird:** Nichts verschwindet. Neu ist, dass die Unified Inbox erstmals in einen Kalender schreibt (zweite Ausnahme von „nur lesen“). Schalter ist je Kalender aus; Abschalten entfernt alle Abschnitte.

## Definition of Done

Am Testkalender zeigt ein Termin den Abschnitt, Abschalten entfernt ihn, und die Probe zur Teilnehmer-Sichtbarkeit ist berichtet.

## Wie geprüft wird

Tests mit erfundenen Daten decken alle Kriterien ausser der Vorab-Probe; diese ist nur ein Bericht.

## Kritische Anmerkungen

- Vorab-Probe ist Tor vor dem Bau: Sehen Teilnehmer die Notiz, wird nicht gebaut; Rückfall eigener Kalender oder nur App.
- Beispielzeile „Jonas Albrecht · bekannt seit März über LinkedIn · zuletzt: Angebot Carport“ braucht Ihre Bestätigung.
- „Nicht für Claude“ führt nie zu einem Abschnitt (Empfehlung Tech Lead, noch unbestätigt).

## Freigabe-Frage

Bestätigen Sie die Beispielzeile und, dass bei „Nicht für Claude“ nie in den Termin geschrieben wird?

## Ampel

Ampel: rot
