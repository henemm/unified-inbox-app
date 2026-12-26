---
spec_file: docs/specs/feature/termin-angaben-zur-person.md
spec_sha256: ca937616a5af9413ed2c128793a1a8c2a82b3051dc568fd897cb8c61d2e97ae5
spec_frozen_sha256: 23774749fb7566a952a878d1df5a1282a33a28add134dd55fdeb2ccdedc9ee68
---

# PO-Briefing: termin-angaben-zur-person

- **Spec:** docs/specs/feature/termin-angaben-zur-person.md
- **Issue:** #76
- **Erstellt:** 2026-12-26

## Was gebaut wird

Einmalige Termine mit externer Person zeigen in den Notizen Name, Herkunft und letztes Thema.

## Sichtbare Änderung

- **Heute:** Die Notiz eines Termins enthält nur Ihren eigenen Text.
- **Danach:** Am Ende der Notiz steht, zwischen zwei Markierungszeilen, je Person eine Zeile, etwa „Jonas Albrecht · bekannt seit März über LinkedIn · zuletzt: Angebot Carport“. Höchstens 5 Personen; fehlt die Herkunft, steht „Name · zuletzt: Thema“.
- **Was wegfällt oder schlechter wird:** Nichts verschwindet. Neu ist, dass die Inbox erstmals in einen Kalender schreibt; der Schalter ist je Kalender aus, Abschalten entfernt alle Abschnitte.

## Definition of Done

Am Testkalender zeigt ein Termin den Abschnitt, Abschalten entfernt ihn, und die Probe zur Sichtbarkeit für Teilnehmer ist Ihnen berichtet.

## Wie geprüft wird

Tests mit erfundenen Daten belegen die Kriterien; die Teilnehmer-Probe ist nur ein Bericht, kein Test.

## Kritische Anmerkungen

- Sieben Kriterien sind „nachgelagert“: erst mit den Paketen 2 und 3 belegbar; Paket 1 (Abschnitt, Texte) ist fertig und geprüft.
- Probe nur am Testkalender; Abschnittstext und Ergebnis kommen als Entwurf zu Ihnen, bevor ein echter Kalender eingeschaltet wird.
- Beispielzeile und „Nicht für Claude schreibt nie in den Termin“ gelten erst mit Ihrer Freigabe.

## Freigabe-Frage

Geben Sie die Beispielzeile und die Regel frei, dass bei „Nicht für Claude“ nie in den Termin geschrieben wird?

## Ampel

Ampel: rot
