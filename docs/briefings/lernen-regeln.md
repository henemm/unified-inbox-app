---
spec_file: docs/specs/fast/lernen-regeln.md
spec_sha256: f8b25857c751c0d08b3627371d8f86f3a7c4f0ccace2f7d45be5d9788cf41a88
spec_frozen_sha256: 4d0db54703954535780f92b2b871f3e4ae0185ae93ac1c11135b7d1f129a24eb
---

# PO-Briefing: lernen-regeln

- **Spec:** docs/specs/fast/lernen-regeln.md
- **Issue:** #245
- **Erstellt:** 2026-12-26

## Was gebaut wird

Nach dreimal „Nicht persönlich“ beim selben Absender schlägt der Dienst eine Regel vor und legt sie nur nach „Ja“ an.

## Definition of Done

Bei erfundenen Daten entsteht nach drei Handgriffen ein Vorschlag, „Ja“ sortiert alle Mails des Absenders ins Rundschreiben, Rücknahme klappt, Messung stimmt.

## Wie geprüft wird

Automatische Tests mit erfundenen Daten decken alle Kriterien ab; die sichtbare Frage im Eingang wird bewusst nicht geprüft (kommt in #250).

## Kritische Anmerkungen

- Ohne Oberfläche (#250) sieht der PO noch nichts; Vorschlag und Ja gibt es vorerst nur im Dienst.
- Ziel ist immer Rundschreiben; Meldungen-Unterscheidung (#252) fehlt bewusst, vom Leitstand so entschieden.
- „Richtig sortiert“ wird als Anteil nicht korrigierter Unterhaltungen gemessen, eine Näherung.

## Freigabe-Frage

Keine – Ampel gruen.

## Ampel

Ampel: gruen
