---
spec_file: docs/specs/fast/lernen-regeln.md
spec_sha256: 55724d82a2e2fb8528ebb1460c83a58a77921d673ffb3ad051f0ff966fc04584
spec_frozen_sha256: 8d00531a559fc1f339df606fe05980b721066bd3edcb8061fb658a853fe70de8
---

# PO-Briefing: lernen-regeln

- **Spec:** docs/specs/fast/lernen-regeln.md
- **Issue:** #245
- **Erstellt:** 2026-12-26

## Was gebaut wird

Beim „Nicht persönlich“ kann der Betreiber per Knopf „Immer für diesen Absender“ eine Rundschreiben-Regel anlegen; ohne Wahl entsteht keine.

## Definition of Done

Mit erfundenen Daten legt die ausdrückliche Wahl eine Regel an, die alle Mails des Absenders ins Rundschreiben sortiert; Rücknahme und „Doch persönlich“ heben sie auf.

## Wie geprüft wird

Automatische Tests mit erfundenen Daten decken jedes Kriterium ab; der sichtbare Knopf selbst wird erst in #250 gebaut und geprüft.

## Kritische Anmerkungen

- Die Ursprungsanfrage (Issue samt Kommentaren) war nicht lesbar; geprüft gegen die PO-Entscheidung aus dem Leitstand-Auftrag.
- Ohne Oberfläche (#250) sieht der PO noch nichts; Angebot und Regel gibt es vorerst nur im Dienst.
- Die Zählung der Handgriffe entfällt ganz; Vorschläge (#246/#247) kommen aus dem Protokoll, nicht aus dieser Zählung.

## Freigabe-Frage

Keine – Ampel gruen.

## Ampel

Ampel: gruen
