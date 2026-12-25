---
spec_file: docs/specs/fast/handgriff-wichtig-eingang.md
spec_sha256: 04d20668edbe5d5d33644dc015254a101a61e9ea3ab32c39f91215fc5632ba98
spec_frozen_sha256: f38a7463e990d028249771ce2d236474e670643bcb2185e5b0be86080b90a663
---

# PO-Briefing: handgriff-wichtig-eingang

- **Spec:** docs/specs/fast/handgriff-wichtig-eingang.md
- **Issue:** #207
- **Erstellt:** 2026-12-25

## Was gebaut wird

Eine wichtige Person markierst du im Eingang per Handgriff; sie steht mit grüner Kante zuoberst, auch bei künftigen Nachrichten.

## Sichtbare Änderung

- **Heute:** Im Eingang gibt es Erledigt, Nicht persönlich und Doch persönlich; Unterhaltungen stehen nach Zeit.
- **Danach:** Neuer Handgriff „Wichtig“ (auch Taste W). Du markierst Anna: Sie steht mit grüner Kante und Marke „wichtig“ oben in ihrem Bereich, auch bei neuer Nachricht. Rückgängig acht Sekunden; später „Nicht mehr wichtig“.
- **Was wegfällt oder schlechter wird:** Nichts. Bereiche ohne wichtige Personen bleiben unverändert; Später (#206) und automatisches Umsortieren sind nicht dabei.

## Definition of Done

Du markierst eine Person als wichtig, sie steht grün gekennzeichnet oben, und Rückgängig stellt die alte Reihenfolge wieder her.

## Wie geprüft wird

Automatische Tests mit erfundenen Daten (Speicher, Dienst, Browser in Rechner- und Handybreite) belegen alle Kriterien samt Sprachen und Tastatur; echte Nutzung zeigt nur der Durchlauf mit Bildern.

## Kritische Anmerkungen

- Zusatz zur Anfrage: Taste W und „Nicht mehr wichtig“ in der Leiste; beides unkritisch, aber nicht ausdrücklich verlangt.
- Der Issue-Text war nicht lesbar; geprüft wurde gegen die im Auftrag genannte Zusammenfassung.

## Freigabe-Frage

Keine – Ampel gruen.

## Ampel

Ampel: gruen
