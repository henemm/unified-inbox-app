---
spec_file: docs/specs/fast/web-app-rueckwege.md
spec_sha256: f6f77233d6416bfb8507235386fb4b80d0190ca494da9f7326c52623f3b5b92d
spec_frozen_sha256: 088e2e9bd0af7c913e1d752d6dbcfea2d4f1c56e05138922dd0bdbd1f62ced84
---

# PO-Briefing: web-app-rueckwege

- **Spec:** docs/specs/fast/web-app-rueckwege.md
- **Issue:** #99
- **Erstellt:** 2026-12-25

## Was gebaut wird

„Zurück“ führt in der Web-App dorthin, woher man kam, und Verweise im Überblick öffnen die Unterhaltung an der Nachricht.

## Sichtbare Änderung

- **Heute:** „Zurück“ in Unterhaltung und Termin führt immer in Inbox bzw. Meets. Ein Verweis [1] im Überblick öffnet nur die Unterhaltung.
- **Danach:** Wer aus der Suche eine Unterhaltung öffnet, landet zurück in der Suche, mit Suchwort und Treffern. Ein Verweis springt zur Nachricht und hebt sie etwa 3 Sekunden hervor.
- **Was wegfällt oder schlechter wird:** Nichts.

## Definition of Done

Von jeder genannten Herkunft führt „Zurück“ dorthin zurück, und ein Verweis im Überblick zeigt die hervorgehobene Nachricht.

## Wie geprüft wird

Browser-Tests in drei Browsern, Handy und Rechner, hell und dunkel, belegen alle Wege; Geschmack der Hervorhebung bleibt Ihre Sichtprüfung.

## Kritische Anmerkungen

- Zusatz: Auch der Verweis im Beleg eines Termins springt zur Nachricht; im Ticket steht nur der Überblick.
- Rückweg des Termins nennt den Überblick nicht als Herkunft, anders als bei Unterhaltung und Person.

## Freigabe-Frage

Keine – Ampel gruen.

## Ampel

Ampel: gruen
