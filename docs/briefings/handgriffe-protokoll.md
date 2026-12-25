---
spec_file: docs/specs/fast/handgriffe-protokoll.md
spec_sha256: 1a97b6981b77458598b3f98261b01526406581e74d8802af26a6d2770ae625f9
spec_frozen_sha256: 7b91f2005f0a4296f432424593bb274c9effdd51577f0e5fdc065b5a56acb68f
---

# PO-Briefing: handgriffe-protokoll

- **Spec:** docs/specs/fast/handgriffe-protokoll.md
- **Issue:** #192
- **Erstellt:** 2026-12-25

## Was gebaut wird

Jeder Handgriff des Betreibers im Eingang wird ohne Nachrichtentext protokolliert und lässt sich samt Wirkung zurücknehmen.

## Definition of Done

Alle Tests sind grün, eine bestehende Datenbank wird ohne Verlust umgestellt, die Beschreibung ist nachgezogen, und das Issue ist geschlossen.

## Wie geprüft wird

Automatische Tests mit erfundenen Daten belegen Einträge, Rücknahme, Datenschutz und Umstellung; eine Prüfung am echten Betrieb gibt es nicht.

## Kritische Anmerkungen

- Rücknahme hebt die Wirkung nur bei Erledigt, Doch persönlich und Nicht persönlich auf; bei Später, Wichtig und Original-Antworten wird nur der Eintrag markiert.
- Test Plan nennt nur eine Testdatei, keine Zuordnung je Anforderung; die Anforderungen selbst sind aber messbar formuliert.

## Freigabe-Frage

Keine – Ampel gruen.

## Ampel

Ampel: gruen
