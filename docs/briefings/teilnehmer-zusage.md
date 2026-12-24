---
spec_file: docs/specs/fast/teilnehmer-zusage.md
spec_sha256: 73c0c0c4a7ebe4c85437a47b033c63e4f975b88914477ffa3ee922d26d829f76
spec_frozen_sha256: 5753b68d19d1588aeff33131e5d5ed9b8a684ff44888e38707e448724b9b2193
---

# PO-Briefing: teilnehmer-zusage

- **Spec:** docs/specs/fast/teilnehmer-zusage.md
- **Issue:** #111
- **Erstellt:** 2026-12-24

## Was gebaut wird

Zu jedem Termin wird gespeichert, welcher Teilnehmer zugesagt, abgesagt, vielleicht gesagt oder noch nicht geantwortet hat, für alle Kalender gleich.

## Definition of Done

Bei jedem abgerufenen Termin ist je Teilnehmer lesbar, wie er geantwortet hat, und eine Änderung im Kalender erscheint beim nächsten Abruf.

## Wie geprüft wird

Automatische Tests mit erfundenen Daten decken alle sieben Kriterien ab, auch den Google-Kalender; die Anzeige in der Web-App wird nicht geprüft.

## Kritische Anmerkungen

- Fehlt die Angabe im Kalender, gilt die Zusage als unbekannt, nicht als offen; Teilnehmer aus Einladungs-Mails bleiben ebenfalls unbekannt.
- Bestehende Teilnehmer zeigen die Zusage erst nach dem nächsten Abruf.

## Freigabe-Frage

Keine – Ampel gruen.

## Ampel

Ampel: gruen
