---
spec_file: docs/specs/fast/handgriffe-eingang.md
spec_sha256: 5235ec4a13ec9d7edd2799aaf0202597264bc6e63633e3f03d1ebd7c9b32881b
spec_frozen_sha256: d181bd652cd126abe3115e2da9a5cc794daf94640861dfa97a18fc2e2fa099e3
---

# PO-Briefing: handgriffe-eingang

- **Spec:** docs/specs/fast/handgriffe-eingang.md
- **Issue:** #193
- **Erstellt:** 2026-12-25

## Was gebaut wird

Im Eingang erledigst oder stufst du Unterhaltungen per Wischen, Leiste oder Taste um, mit 8 Sekunden Rückgängig.

## Sichtbare Änderung

- **Heute:** Im Eingang gibt es nur "Doch persönlich" in gesammelten Bereichen und "Erledigt, keine Antwort nötig".
- **Danach:** Nach rechts wischen erledigt sofort; unten erscheint "Erledigt · Anna" mit "Rückgängig". Die Leiste bietet auch "Nicht persönlich"; am Rechner gelten E, N, P, Z, J, K, ?.
- **Was wegfällt oder schlechter wird:** Nichts. Links-Wischen, Später und Wichtig kommen erst mit #206 und #207.

## Definition of Done

Wischen, Leiste, Tasten und Rückgängig funktionieren auf Handy und Rechner, Fehler bleiben sichtbar, und alle Tests laufen grün.

## Wie geprüft wird

Browser-Tests mit erfundenen Daten prüfen jeden Handgriff und den Fehlerfall; echte Quellen und echtes Handy werden nicht geprüft.

## Kritische Anmerkungen

- Ursprungsanfrage war nur als Titel lesbar; Deckung der Spec gegen den vollen Issue-Text und die Kommentare ungeprüft.
- Test Plan nennt keine Zuordnung je Acceptance Criterion; nur AC-8 fordert pauschal Tests für alles.
- Der Hinweistext zu "Doch persönlich" ist nicht genannt, nur "aus dem Textkatalog".

## Freigabe-Frage

Keine – Ampel gruen.

## Ampel

Ampel: gruen
