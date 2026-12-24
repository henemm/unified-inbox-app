---
spec_file: docs/specs/fast/anmeldung-robuster.md
spec_sha256: 4678caf27c40d72e3d075e139417be76c6c9f568c2324d9c9e73272405e903a2
spec_frozen_sha256: 30ce317e1286769f1ab37a7ab96a4d2c55a9422b0e8831b7cab83c7ee1555779
---

# PO-Briefing: issue-109-anmeldung-robuster

- **Spec:** docs/specs/fast/anmeldung-robuster.md
- **Issue:** #109
- **Erstellt:** 2026-12-24

## Was gebaut wird

Laufende Anmeldungen und Koppeln lassen sich von Fremden nicht mehr stören, und der Dienst bremst zu viele Aufrufe je Herkunft.

## Sichtbare Änderung

- **Heute:** Der Kopplungs-Code hat 6 Ziffern. Fünf falsche Eingaben von irgendwem lassen alle offenen Codes verfallen.
- **Danach:** Der Code hat 8 Ziffern. Nach 5 Fehlversuchen ist nur die fremde Adresse 10 Minuten gesperrt. Bei zu vielen Aufrufen erscheint: „Zu viele Versuche in kurzer Zeit. Bitte warte eine Minute und versuche es dann noch einmal.“
- **Was wegfällt oder schlechter wird:** Sechsstellige Codes werden nicht mehr angenommen. Sonst nichts.

## Definition of Done

Fremde Fehlversuche und Aufgabenflut lassen Anmeldung und Koppeln nicht scheitern, und auf der Instanz laufen Anmeldeseite, Anmeldung und Konnektor mit dem neuen Stand.

## Wie geprüft wird

Automatische Tests, zuerst rot dann grün, belegen jede Anforderung; das Einspielen auf der Instanz wird nur von Hand kurz angeschaut.

## Kritische Anmerkungen

- Test Plan nennt Testdateien, aber keine Zuordnung je Anforderung; AC-10 („Dienst bremst weiter“) ist etwas unscharf formuliert.
- Die Bremse zählt im Speicher: Ein Neustart des Dienstes setzt alle Zähler zurück.

## Freigabe-Frage

Keine – Ampel gruen.

## Ampel

Ampel: gruen
