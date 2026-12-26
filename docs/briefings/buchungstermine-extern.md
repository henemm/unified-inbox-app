---
spec_file: docs/specs/fast/buchungstermine-extern.md
spec_sha256: 7773c97dc2f9264ac5ac74bda0aeea94a9e52e37d392033beab4fe6934ef2e83
spec_frozen_sha256: 21c624cd4f023a95ca589504505c599426ba8edb412b66aafd19604c5cea44ae
---

# PO-Briefing: buchungstermine-extern

- **Spec:** docs/specs/fast/buchungstermine-extern.md
- **Issue:** #166
- **Erstellt:** 2026-12-25

## Was gebaut wird

Meets erkennt Termine aus den vier Buchungslinks am Titelanfang immer als extern, ohne die Marke „Teilnehmer unbekannt“.

## Sichtbare Änderung

- **Heute:** Ein Buchungstermin ohne fremde Teilnehmer gilt nicht als extern oder trägt „Teilnehmer unbekannt“.
- **Danach:** Ein Termin „Erstgespräch: … (Kim)“ steht in Meets unter den externen Terminen, ohne die Marke.
- **Was wegfällt oder schlechter wird:** Nichts. Serien bleiben wie bisher ausgeschlossen.

## Definition of Done

Im laufenden Dienst erscheinen die Buchungstermine als extern ohne Marke; die echten Titelanfänge sind eingetragen und mit Zahlen im Issue belegt.

## Wie geprüft wird

Neun automatische Tests mit erfundenen Daten prüfen die Regeln; der Betrieb mit den echten Titelanfängen wird erst nach dem Ausliefern per Zahlenbeleg geprüft.

## Kritische Anmerkungen

- Issue-Text war nicht lesbar; Abgleich nur gegen die Betreiberentscheidung vom 25.12.2026, die die Spec deckt.
- Erkennung nur am Titelanfang: Weicht ein echter Buchungstitel ab, bleibt der Termin unerkannt.
- Die echte Wirkung (Anforderung 10) hat keinen automatischen Test; das Issue schließt erst nach dem Beleg.

## Freigabe-Frage

Keine – Ampel gruen.

## Ampel

Ampel: gruen
