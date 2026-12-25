# PO-Briefing: meldung-haeufung-zugaenge

- **Spec:** docs/specs/fast/meldung-haeufung-zugaenge.md
- **Issue:** #177
- **Erstellt:** 2026-12-25

## Was gebaut wird

Der Betreiber sieht auf „Heute“ eine Achtungskarte bei gehäuften Fehlanmeldungen oder neuen Claude-Zugängen und kann sie als „Gesehen“ abhaken.

## Sichtbare Änderung

- **Heute:** „Heute“ zeigt keine Sicherheitshinweise; Fehlanmeldungen und neue Claude-Zugänge bleiben unbemerkt.
- **Danach:** Nach fünf Fehlversuchen derselben Herkunft in zehn Minuten erscheint „Viele fehlgeschlagene Anmeldungen“. Verbindet sich eine Claude-App, erscheint „Neuer Zugang für Claude“ mit Name und Uhrzeit. „Gesehen“ blendet die Karte aus.
- **Was wegfällt oder schlechter wird:** Nichts. Zusätzlich verändert ein für Claude unsichtbarer verworfener Eintrag Claudes Antwort nicht mehr.

## Definition of Done

Bei fünf Fehlversuchen und bei einem neuen Claude-Zugang erscheint auf „Heute“ je eine Karte, die „Gesehen“ entfernt.

## Wie geprüft wird

Automatische Tests samt Browsertests in drei Browsern prüfen Schwelle, Entprellen, Quittieren und Datenschutz; Push-Meldungen sind nicht Teil davon.

## Kritische Anmerkungen

- Die neuen Kartentexte sind nur Entwürfe; ihre Freigabe läuft separat über den Leitstand.
- Schwelle (5 in 10 Minuten) stammt aus der Spec, nicht erkennbar aus dem Ticket.

## Freigabe-Frage

Keine – Ampel gruen.

## Ampel

Ampel: gruen
