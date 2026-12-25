---
spec_file: docs/specs/fast/antworten-entwuerfe.md
spec_sha256: 4420015e3a8f4bcdb232d0f44603a6f8386eb2bba47e42598c7c77cf5007664f
spec_frozen_sha256: 09bde8ac904fb700e6a35f11549012da28fec358679f932fe20380124e292b7e
---

# PO-Briefing: antworten-entwuerfe

- **Spec:** docs/specs/fast/antworten-entwuerfe.md
- **Issue:** #119
- **Erstellt:** 2026-12-25

## Was gebaut wird

Antwort-Entwürfe werden gespeichert, von Claude geschriebene automatisch auf fremde Angaben geprüft und dort gesperrt, wo Claude nicht antworten darf.

## Definition of Done

Alle zehn Kriterien sind erfüllt, alle Tests laufen grün, und die Datenmodell- und Sicherheitsdokumentation ist für diesen Teil nachgezogen.

## Wie geprüft wird

Automatische Tests mit erfundenen Daten decken jede Regel ab; Oberfläche und Claude-Werkzeug gibt es hier noch nicht und werden nicht geprüft.

## Kritische Anmerkungen

- Das Ticket selbst war nicht lesbar; geprüft wurde gegen das Kontextdokument mit der Leitstand-Entscheidung zum Zuschnitt.
- Nur Teilumfang: Claude-Werkzeug, Web-Routen und Texte kommen mit #178; bis dahin sieht niemand einen Entwurf.
- Die Nummer der neuen Speicher-Stufe (voraussichtlich 22) wird erst beim Zusammenführen festgelegt.

## Freigabe-Frage

Keine – Ampel gruen.

## Ampel

Ampel: gruen
