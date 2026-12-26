---
spec_file: docs/specs/fast/antworten-setup-abschnitt.md
spec_sha256: 5eecd98dd66315f33a7a88313c46e0df2f18211af90e94fdec0f7106c25f46b8
spec_frozen_sha256: ba5437df85f6a84acd0bbb1edf238fb2ed37e0818f722d80af068f18514920fb
---

# PO-Briefing: antworten-setup-abschnitt

- **Spec:** docs/specs/fast/antworten-setup-abschnitt.md
- **Issue:** #182
- **Erstellt:** 2026-12-25

## Was gebaut wird

Im Setup steuert der Betreiber in einem neuen Abschnitt „Antworten“ den Morgen-Schalter, sieht Sende-Status je Konto, Stil und Unterschrift.

## Sichtbare Änderung

- **Heute:** Das Setup hat keinen Abschnitt „Antworten“; ob Claude Antworten vorbereitet, lässt sich nicht einstellen.
- **Danach:** Nach „Gruppen“ steht „Antworten“ mit dem Schalter „Claude bereitet Antworten vor“ (bleibt nach Neustart), je Mail-Konto „Senden eingerichtet“ oder „nur lesen“, dazu „Dein Stil allgemein“ und „Unterschrift“ mit „Ändern“.
- **Was wegfällt oder schlechter wird:** Nichts. Die Stil-Anzeige an der Person bleibt unverändert.

## Definition of Done

Der Abschnitt steht im Setup auf Rechner und Handy, der Schalter hält seinen Zustand nach Neustart, Bilder liegen im Issue.

## Wie geprüft wird

Automatische Tests belegen Schnittstelle, Schalter, Konten, Stil, Unterschrift und Barrierefreiheit; der echte Browser-Durchlauf bleibt manuell.

## Kritische Anmerkungen

- Keine — Spec deckt die Anfrage ab, jede Anforderung hat einen Test.

## Freigabe-Frage

Keine – Ampel gruen.

## Ampel

Ampel: gruen
