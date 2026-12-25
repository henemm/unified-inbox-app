---
spec_file: docs/specs/fast/web-app-suche-alles.md
spec_sha256: 0f796d9bcdd960a0682006200593241fcca2831cfb28ff4d33bdfb817b9f76f4
spec_frozen_sha256: 1720ef26bbdb306918627c9a416bc969c6c269ec649303fd6460e532d2a6a2f6
---

# PO-Briefing: suche-seite-alles

- **Spec:** docs/specs/fast/web-app-suche-alles.md
- **Issue:** #92
- **Erstellt:** 2026-12-25

## Was gebaut wird

Die Suchseite der Web-App findet neben Unterhaltungen auch Personen und Termine und zeigt sie als Bereiche untereinander.

## Sichtbare Änderung

- **Heute:** Die Suche zeigt nur Unterhaltungen mit gelb markierten Fundstellen.
- **Danach:** Über den Treffern steht eine Zählzeile, etwa „3 Unterhaltungen · 2 Personen · 1 Termin“. Darunter folgen die Bereiche Unterhaltungen, Personen und Termine. Personen nennen, wo der Treffer lag, etwa „Gefunden im Namen“. Ein Tipp öffnet die Unterhaltung, die Person oder den Termin.
- **Was wegfällt oder schlechter wird:** Nichts. Bereiche ohne Treffer werden nicht angezeigt.

## Definition of Done

Eine Suche zeigt Unterhaltungen, Personen und Termine als getrennte Bereiche, Tipps öffnen den richtigen Treffer, und alle Tests laufen in drei Browsern grün.

## Wie geprüft wird

Automatische Browsertests je Anforderung mit erfundenen Daten, auch Kontrast und Bedienbarkeit; echte Daten und Gefühl der Bedienung prüfen sie nicht.

## Kritische Anmerkungen

- Keine Funde, die eine Entscheidung erfordern; Gestaltung entspricht der freigegebenen Variante A, nur der Wortlaut des Issues liegt als Kurzfassung vor.

## Freigabe-Frage

Keine – Ampel gruen.

## Ampel

Ampel: gruen
