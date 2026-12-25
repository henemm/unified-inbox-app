---
spec_file: docs/specs/feature/heute-zusagen.md
spec_sha256: f653525ff3f8ec78aaf7390c0d1d130a3b68b9e467d9e6603abcd5d2a0cc64c5
spec_frozen_sha256: 9973232fcec75c422db13f34e8f2fc841e8c16daa1c13bd5cb630631ea70ad87
---

# PO-Briefing: heute-zusagen

- **Spec:** docs/specs/feature/heute-zusagen.md
- **Issue:** #91
- **Erstellt:** 2026-12-25

## Was gebaut wird

Die Startseite „Heute“ zeigt zusätzlich, worauf du wartest, und offene Zusagen in beide Richtungen.

## Sichtbare Änderung

- **Heute:** Heute zeigt nur „Wartet auf dich“ und Termine. „Mehr anzeigen“ öffnet den Eingang mit „Persönlich“.
- **Danach:** Neue Abschnitte „Du wartest · 2“ und „Zusagen · 3“, etwa „Du an Anna · bis Fr 11.12.“ oder „Anna an dich“. Bei über 10 Einträgen klappt „Mehr anzeigen“ die Liste auf. Unter „Wartet auf dich“ öffnet es den Eingang mit „Wartet auf dich“. Sind alle Abschnitte leer, steht „Gerade ist nichts offen.“
- **Was wegfällt oder schlechter wird:** Nichts.

## Definition of Done

Heute zeigt „Du wartest“ und Zusagen beider Richtungen, Zusagen lassen sich abhaken, und jedes „Mehr anzeigen“ führt zum vollständigen Rest.

## Wie geprüft wird

Automatische Tests mit erfundenen Daten und Browser-Durchlauf in drei Browsern belegen jede Anforderung; echte Daten und Optik beurteilt niemand.

## Kritische Anmerkungen

- Abhaken nur bei Zusagen: vom Tech Lead entschieden, nicht von dir; das Ticket nennt „Abhaken“ allgemein.
- Leerzeile „Gerade ist nichts offen.“ ist Zusatz des Tech Leads, nicht von dir verlangt.
- Das Ticket-Thema „mehr“ ist jetzt für alle drei Abschnitte gelöst und getestet.

## Freigabe-Frage

Bestätigst du, dass nur Zusagen auf Heute abhakbar sind und bei leerer Seite „Gerade ist nichts offen.“ erscheint?

## Ampel

Ampel: rot
