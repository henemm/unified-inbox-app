---
spec_file: docs/specs/fast/web-push.md
spec_sha256: a2107442d180d806a380b0b188a6a5c91ea94217632332a773968a19d082a186
spec_frozen_sha256: 023f4bccf0132ad7c2b0c3f458da25b7357b781f194655d0dccc0e3b4975324d
---

# PO-Briefing: web-push-teil2

- **Spec:** docs/specs/fast/web-push.md
- **Issue:** #180
- **Erstellt:** 2026-12-26

## Was gebaut wird

Das Gerät zeigt Mitteilungen an, auch bei geschlossener App, und in den Einstellungen gibt es dafür einen Schalter.

## Sichtbare Änderung

- **Heute:** Unter Einstellungen, Dieses Gerät, gibt es keinen Schalter für Mitteilungen.
- **Danach:** Schalter „Mitteilungen auf diesem Gerät“ mit vier Zuständen: aus, an (mit Knopf „Probe senden“), vom Browser blockiert, iPhone ohne Home-Bildschirm. Ein Tipp auf die Probe-Mitteilung öffnet die App.
- **Was wegfällt oder schlechter wird:** Nichts.

## Definition of Done

Im Browser zeigt der Schalter alle vier Zustände, die Probe-Mitteilung erscheint, ein Tipp darauf öffnet die App, und alle Texte gibt es deutsch und englisch.

## Wie geprüft wird

Automatische Browser-Tests in Chromium mit nachgestelltem Abo und Push; echte Geräte und echte Push-Dienste werden nicht geprüft.

## Kritische Anmerkungen

- Das Ticket #180 lag nicht im Wortlaut vor; der Abgleich beruht auf dem Auftragstext, nicht auf dem Ticket selbst.
- Die Spec enthält weiterhin den ausgelieferten Teil 1; Teil-2-Umfang ist dort nicht eigens abgegrenzt.

## Freigabe-Frage

Keine – Ampel gruen.

## Ampel

Ampel: gruen
