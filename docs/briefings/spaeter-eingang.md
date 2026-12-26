---
spec_file: docs/specs/fast/handgriff-spaeter-eingang.md
spec_sha256: 14bcb71edc59291af3ccdcba5507cb28264bdc06376b14ec4fc876098f58e29a
spec_frozen_sha256: aeb1c3e8a56fd56d77d9b251c29e108d133e7bbecab33fbd3157541d726783cf
---

# PO-Briefing: spaeter-eingang

- **Spec:** docs/specs/fast/handgriff-spaeter-eingang.md
- **Issue:** #213
- **Erstellt:** 2026-12-26

## Was gebaut wird

Du kannst eine Unterhaltung im Eingang per Wischen, Taste S oder Leiste auf einen späteren Zeitpunkt zurückstellen.

## Sichtbare Änderung

- **Heute:** Nach links wischen bewirkt nichts; es gibt kein Später, keine Taste S und keine Zeile dafür.
- **Danach:** Nach links wischen öffnet ein Blatt mit Zeiten, etwa „Morgen früh 8:00“. Die Wahl wirkt sofort, unten steht „Später · Anna, morgen 8:00“ mit Rückgängig für 8 Sekunden. Zurückgestellte stehen unter „Gesammelt“ in der Zeile „Später“; kommt eine zurück, trägt sie „wieder da“.
- **Was wegfällt oder schlechter wird:** Nichts. Einen Knopf „Zurückholen“ gibt es bewusst nicht (eigenes Ticket #222).

## Definition of Done

Wischen, Taste S und Leiste stellen Unterhaltungen zurück, Rückgängig wirkt, und die Zeile „Später“ sowie die Marke „wieder da“ erscheinen.

## Wie geprüft wird

Browser-Tests auf Handy- und Rechnerbreite mit erfundenen Daten, Deutsch und Englisch; sie belegen nicht, wie es sich auf echten Geräten anfühlt.

## Kritische Anmerkungen

- Das Issue lag nicht im Wortlaut vor; Abgleich nur gegen die Zusammenfassung im Auftrag.
- „Lesbar“ in hell und dunkel (AC-12) ist nicht messbar; Beurteilung per Augenschein auf den Bildern.

## Freigabe-Frage

Keine – Ampel gruen.

## Ampel

Ampel: gruen
