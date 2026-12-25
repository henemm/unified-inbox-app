---
spec_file: docs/specs/fast/web-push.md
spec_sha256: a2107442d180d806a380b0b188a6a5c91ea94217632332a773968a19d082a186
spec_frozen_sha256: 023f4bccf0132ad7c2b0c3f458da25b7357b781f194655d0dccc0e3b4975324d
---

# PO-Briefing: web-push-geraet

- **Spec:** docs/specs/fast/web-push.md
- **Issue:** #26
- **Erstellt:** 2026-12-25

## Was gebaut wird

Du kannst unter Einstellungen einschalten, dass dieses Gerät kurze Mitteilungen bekommt, und eine Probe senden.

## Sichtbare Änderung

- **Heute:** Unter Einstellungen › Dieses Gerät gibt es keine Mitteilungen; die App meldet sich nicht von selbst.
- **Danach:** Neuer Schalter „Mitteilungen auf diesem Gerät“. Ist er an, erscheint „Probe senden“, und das Gerät zeigt eine Probe-Mitteilung. Bei blockiertem Browser ist der Schalter gesperrt, auf dem iPhone ohne Home-Bildschirm gibt es nur eine Erklärung.
- **Was wegfällt oder schlechter wird:** Nichts.

## Definition of Done

Schalter einschalten, „Probe senden“ tippen und die Mitteilung auf genau diesem Gerät sehen; Ausschalten beendet sie.

## Wie geprüft wird

Automatische Tests und Browser-Tests belegen Anmeldung, Verschlüsselung, Anzeige und Abmeldung; echte Geräte und die späteren Auslöser werden nicht geprüft.

## Kritische Anmerkungen

- Das Issue war nicht lesbar; geprüft wurde gegen deine Auftragsbeschreibung, der Wortlaut der gewählten Texte im Issue blieb ungeprüft.
- Die Spec nennt nur den Erklärsatz wörtlich; Texte der übrigen Zustände verweist sie auf Issue und Entwurf.
- Auslöser fehlen bewusst; bis zum Folgeschritt kommt nur die Probe an.

## Freigabe-Frage

Keine – Ampel gruen.

## Ampel

Ampel: gruen
