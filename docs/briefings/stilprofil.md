---
spec_file: docs/specs/fast/stilprofil.md
spec_sha256: ae66e41d6f913e9b0520d708139eca12efc8ea0d3e42b999de793fa1821ab6b4
spec_frozen_sha256: b3bc40e676cb4c52630021e2efbcec2391f688923f88be7e163a7ad8dab6f913
---

# PO-Briefing: stilprofil

- **Spec:** docs/specs/fast/stilprofil.md
- **Issue:** #118
- **Erstellt:** 2026-12-24

## Was gebaut wird

Aus deinen gesendeten Mails ermittelt der Dienst nach festen Regeln deinen Schreibstil, je Person und allgemein.

## Definition of Done

Du kannst Stil je Person und allgemein abrufen, eigene Änderungen bleiben erhalten, „Wie ermittelt“ setzt zurück, und ein Messbericht steht im Issue.

## Wie geprüft wird

Automatische Tests mit erfundenen Mails belegen jede Regel, Ändern, Zurücksetzen und „Nicht für Claude“; die echte Trefferquote prüfen sie nicht.

## Kritische Anmerkungen

- Der Messbericht läuft nur auf erfundenen Mails; die Trefferquote an deinen echten Mails bleibt unbekannt.
- Zusatz: Das allgemeine Profil für Claude lässt Mails aus „Nicht für Claude“-Konten weg.

## Freigabe-Frage

Keine – Ampel gruen.

## Ampel

Ampel: gruen
