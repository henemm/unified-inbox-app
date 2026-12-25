---
spec_file: docs/specs/fast/antworten-entwuerfe.md
spec_sha256: 5aa57a4d0b838c03bcdd355dc57b8cb6e0f9f8475b11667ef83fb8ea4bc12061
spec_frozen_sha256: ab770a0d280b7a27de0694aa3933adcb1194141abb05ee8268cfab0fa293685a
---

# PO-Briefing: antworten-entwuerfe

- **Spec:** docs/specs/fast/antworten-entwuerfe.md
- **Issue:** #119
- **Erstellt:** 2026-12-25

## Was gebaut wird

Antwort-Entwürfe werden im Speicher gesichert, von Claude erstellte Entwürfe automatisch geprüft und gesperrt, wo Claude nicht antworten darf.

## Definition of Done

Alle zehn Kriterien sind erfüllt, alle Tests laufen grün, und die Datenmodell- und Sicherheitsdokumentation ist für diesen Teil nachgezogen.

## Wie geprüft wird

Automatische Tests mit erfundenen Daten decken jede Regel ab; die Oberfläche und das Claude-Werkzeug werden hier nicht geprüft, weil sie fehlen.

## Kritische Anmerkungen

- Teilumfang: Claude-Werkzeug, Web-Routen und Texte fehlen bewusst und kommen mit #178; der Leitstand hat den Zuschnitt bestätigt.
- Vor #178 kann niemand einen Entwurf sehen oder bedienen; der Nutzen zeigt sich erst dann.

## Freigabe-Frage

Keine – Ampel gruen.

## Ampel

Ampel: gruen
