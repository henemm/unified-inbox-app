---
spec_file: docs/specs/fast/handgriff-spaeter-dienst.md
spec_sha256: 61a9f7ed4150c27f51c1cb1a107c8224b21c6d7b252fa226a0efb32d691a1eea
spec_frozen_sha256: 44b766f0ccf3641bf37be0a68885ba210b2f542a758b42f8d87fce5072a18017
---

# PO-Briefing: handgriff-spaeter-wiedervorlage

- **Spec:** docs/specs/fast/handgriff-spaeter-dienst.md
- **Issue:** #206
- **Erstellt:** 2026-12-25

## Was gebaut wird

Eine Unterhaltung lässt sich auf einen Zeitpunkt zurückstellen und kommt dann mit Marke in den Eingang zurück (nur Speicher und Schnittstelle).

## Sichtbare Änderung

- **Heute:** Es gibt kein Zurückstellen; jede offene Unterhaltung steht im Eingang.
- **Danach:** Eine bis Freitag zurückgestellte Unterhaltung fehlt im Eingang und in „Wartet auf dich“, steht im neuen Abschnitt „spaeter“ und kommt am Freitag oder bei neuer eingehender Nachricht mit Marke zurück.
- **Was wegfällt oder schlechter wird:** Nichts. Bedienelemente (Wischen, Taste, Zeile) fehlen noch, sie kommen mit #213.

## Definition of Done

Eine zurückgestellte Unterhaltung verschwindet über die Web-Schnittstelle aus dem Eingang und erscheint zur gewählten Zeit mit Marke wieder.

## Wie geprüft wird

Automatische Tests mit erfundenen Daten belegen jede Regel; das Aussehen in der App ist nicht Teil dieser Prüfung.

## Kritische Anmerkungen

- Das Ticket konnte nicht geladen werden; geprüft wurde nur gegen die Kurzfassung im Auftrag.
- Zusätzlich: Höchstgrenze von einem Jahr und Option „nur wenn keine Antwort kommt“ (ohne_antwort), laut Auftrag im Entwurf #193 entschieden.

## Freigabe-Frage

Keine – Ampel gruen.

## Ampel

Ampel: gruen
