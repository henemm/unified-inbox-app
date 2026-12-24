---
spec_file: docs/specs/fast/google-kalender.md
spec_sha256: dbe5811ef8fecd5414a37042008c4f2557ebe31d166633a00a5e71eee97ca5c1
spec_frozen_sha256: 850ad78f571226d3a31f289b4331b97ebfc003a2d9e0409ff91330a6478d722a
---

# PO-Briefing: google-kalender

- **Spec:** docs/specs/fast/google-kalender.md
- **Issue:** #106
- **Erstellt:** 2026-12-24

## Was gebaut wird

Der dienstliche Google-Kalender wird nur lesend abgerufen, sodass Termine ihre eingeladenen Personen zeigen.

## Sichtbare Änderung

- **Heute:** Termine aus dem dienstlichen Kalender zeigen über die Privatadresse keine fremden Teilnehmer.
- **Danach:** Ein selbst angelegter Termin nennt Veranstalter und alle Eingeladenen mit Name und Adresse. Nach einmaliger Anmeldung, ohne Ablauf nach 7 Tagen. Entzogene Anmeldung zeigt das Konto als gestört.
- **Was wegfällt oder schlechter wird:** Nichts. Räume werden bewusst nicht gezeigt, Zusagen der Teilnehmer folgen erst später (#111).

## Definition of Done

Nach der Anmeldung zeigt ein Termin des dienstlichen Kalenders, auch ein selbst angelegter, seine Teilnehmer auf dem Server.

## Wie geprüft wird

Automatische Tests gegen einen Ersatz-Server mit erfundenen Daten belegen alle neun Kriterien; echte Google-Anmeldung und Organisationsregeln prüft nur der Betrieb.

## Kritische Anmerkungen

- Ob der Verwalter der Organisation die Anwendung zulassen muss, zeigt sich erst bei der echten Anmeldung.
- Zusagen der Teilnehmer fehlen vorerst; vom Leitstand entschieden, kommt mit #111.

## Freigabe-Frage

Keine – Ampel gruen.

## Ampel

Ampel: gruen
