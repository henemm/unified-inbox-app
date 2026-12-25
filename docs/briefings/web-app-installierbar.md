---
spec_file: docs/specs/feature/web-app-installierbar.md
spec_sha256: 87c6a80a0f013cb66f6e78cce506ef04395c9070d91bec02cb7ca35e58f58c64
spec_frozen_sha256: 74055cfd4d5929bfd336ba2e3ebbcbe8b30ec10c9d6495670cd21b7c7e041d2b
---

# PO-Briefing: web-app-installierbar

- **Spec:** docs/specs/feature/web-app-installierbar.md
- **Issue:** #55
- **Erstellt:** 2026-12-25

## Was gebaut wird

Die Web-App lässt sich auf dem Startbildschirm ablegen, startet ohne Netz und meldet neue Versionen per Tipp.

## Sichtbare Änderung

- **Heute:** Die App ist nicht installierbar, startet ohne Netz nicht und kennt keinen Versionshinweis.
- **Danach:** Bei neuer Version erscheint oben die Leiste „Neue Version bereit“ mit Knopf „Aktualisieren“. In den Einstellungen steht unter „Dieses Gerät“ der Abschnitt „Version 3a9f… · aktuell“ mit „Auf Neueres prüfen“.
- **Was wegfällt oder schlechter wird:** Nichts.

## Definition of Done

Die App lässt sich ablegen, startet im Flugmodus mit Oberfläche, zeigt Hinweise nur bei echter Neuerung, und der Simulator-Durchlauf ist belegt.

## Wie geprüft wird

Automatische Tests in drei Browsern prüfen Installation, Offline-Start, Hinweis, Tippflächen und Kontrast; Nachrichten-Vorrat und Mitteilungen bleiben ungeprüft.

## Kritische Anmerkungen

- Überschrift „Version“ und Zustandstexte sind nur Entwurfsvorschlag; freigegeben ist allein der Wortlaut aus Issue #16.
- Für „Nicht-GET nie durch den Worker“ (AC-6) nennt der Test Plan keinen eigenen Browsertest.
- Das endgültige App-Symbol verweist jetzt auf Issue #149 statt auf das geschlossene #62; iOS nur im Simulator geprüft.

## Freigabe-Frage

Keine – Ampel gruen.

## Ampel

Ampel: gruen
