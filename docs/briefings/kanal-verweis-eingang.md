---
spec_file: docs/specs/fast/kanal-verweis-eingang.md
spec_sha256: eb098ce4d45683c24d8bfb48d28ed86ebaf1ba38b06ac61ee78e50aaeb3b3a8c
spec_frozen_sha256: 5bdbb6e0dad5f5ea72010780e7cddf021e2f3628c9feabfbd547ecb3c012703f
---

# PO-Briefing: kanal-verweis-eingang

- **Spec:** docs/specs/fast/kanal-verweis-eingang.md
- **Issue:** #170
- **Erstellt:** 2026-12-25

## Was gebaut wird

Im Eingang und in „Heute“ zeigt jede Unterhaltung den Kanal als Kachel mit Wort und einen Pfeil zum Original.

## Sichtbare Änderung

- **Heute:** Links nur ein Einzelzeichen für den Kanal, kein Verweis zum Original.
- **Danach:** Links eine Kachel mit Zeichen und Wort, zum Beispiel „E-Mail“; bei Mail steht darunter „Konto Privat“. Rechts öffnet ein Pfeil die Mail in der Mail-App.
- **Was wegfällt oder schlechter wird:** Das Einzelzeichen ersetzt die Kachel. Sonst nichts.

## Definition of Done

Eine Mail-Zeile zeigt Kachel, Konto und Pfeil, der Pfeil öffnet die Mail, Tippen auf die Zeile öffnet weiter die Unterhaltung.

## Wie geprüft wird

Automatische Tests mit erfundenen Daten prüfen Anzeige, Pfeil, Lesbarkeit und Bedienbarkeit; echte Geräte und das tatsächliche Öffnen in fremden Apps prüfen sie nicht.

## Kritische Anmerkungen

- Pfeil erscheint nur bei Mail; WhatsApp, Signal, iMessage und LinkedIn bekommen vorerst keinen Verweis (in der Spec ausdrücklich ausgeschlossen).
- Der Mail-Verweis öffnet nur die Mail-App, nicht Gmail im Browser.
- Das Issue selbst war beim Abgleich nicht abrufbar; Abgleich nur gegen die Kurzfassung der Anfrage.

## Freigabe-Frage

Keine – Ampel gruen.

## Ampel

Ampel: gruen
