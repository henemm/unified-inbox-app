---
spec_file: docs/specs/fast/web-app-wer-ist-das.md
spec_sha256: bb039284e28003c853bf89d0836f2ce9bf3fd2255fbc9a87bf8ea8f738868fd9
spec_frozen_sha256: f6ee6db09d2d2cc992f529703137638c6444e9567c9b171ec568fca07604585b
---

# PO-Briefing: person-linkedin-wer-ist-das

- **Spec:** docs/specs/fast/web-app-wer-ist-das.md
- **Issue:** #89
- **Erstellt:** 2026-12-25

## Was gebaut wird

Auf der Seite einer Person erscheint „Wer ist das?“ mit LinkedIn-Vorschlag, Nachschlagen im Internet und Ergebnis samt Quellen.

## Sichtbare Änderung

- **Heute:** Die Seite einer Person hat keinen Bereich „Wer ist das?“.
- **Danach:** Zwischen „Termine“ und „Woher du sie kennst“ steht der neue Bereich. Beispiel: „Anna Muster, vermutet, verbunden seit März 2024“ mit „Passt“ und „Falsche Person“.
- **Was wegfällt oder schlechter wird:** Nichts.

## Definition of Done

Der Bereich funktioniert auf der Personenseite vollständig, und alles ist mit erfundenen Daten in Chromium, Firefox und WebKit durchgespielt.

## Wie geprüft wird

Browser-Tests in drei Browsern mit erfundenen Daten und Ersatz-Suche belegen alle Kriterien; echte Internetsuche und echte Kontakte werden nicht getestet.

## Kritische Anmerkungen

- Zusätzlich zum Ticket: „Stimmt nicht“ nimmt auch ein bestätigtes Nachgeschlagenes zurück; das ändert eine bestehende Regel, laut Entwurf vorgesehen.
- Neue Texte (zum Beispiel „Es wird nachgeschlagen …“) hat der Tech Lead festgelegt, jederzeit änderbar.

## Freigabe-Frage

Keine – Ampel gruen.

## Ampel

Ampel: gruen
