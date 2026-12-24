# PO-Briefing: issue-109-anmeldung-robuster

- **Spec:** docs/specs/fast/anmeldung-robuster.md
- **Issue:** #109
- **Erstellt:** 2026-12-24

## Was gebaut wird

Fremde können Anmeldung und Koppeln nicht mehr stören, und der Dienst bremst zu viele Aufrufe je Herkunft.

## Sichtbare Änderung

- **Heute:** Der Kopplungs-Code hat 6 Ziffern. Fünf falsche Eingaben von irgendwem lassen alle offenen Codes verfallen.
- **Danach:** Der Code hat 8 Ziffern. Nach 5 Fehlversuchen ist nur die fremde Adresse 10 Minuten gesperrt. Bei zu vielen Aufrufen erscheint: „Zu viele Versuche in kurzer Zeit. Bitte warte eine Minute und versuche es dann noch einmal.“
- **Was wegfällt oder schlechter wird:** Sechsstellige Codes werden nicht mehr angenommen. Sonst nichts.

## Definition of Done

Fremde Fehlversuche und Aufgabenflut lassen Anmeldung und Koppeln nicht scheitern; auf der Instanz laufen Anmeldeseite, Anmeldung und Konnektor mit dem neuen Stand.

## Wie geprüft wird

Automatische Tests, zuerst rot dann grün, belegen jede Anforderung; das Einspielen auf der Instanz wird nur von Hand kurz angeschaut.

## Kritische Anmerkungen

- Abgleich mit dem Issue (Tech Lead, 2026-12-24): Umfang B2, erster Teil B7 und der vertrauliche Befund sind abgedeckt; B3, B4, B6 und #110 bleiben draußen.
- Neue Klarstellungen: Nach Ablauf eines Codes zählen Restfehler beim nächsten mit; das macht die Grenze nur strenger.
- Zähler liegen im Speicher: Ein Neustart des Dienstes setzt sie zurück.

## Freigabe-Frage

Keine – Ampel gruen.

## Ampel

Ampel: gruen
