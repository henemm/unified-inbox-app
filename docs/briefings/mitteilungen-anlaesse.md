---
spec_file: docs/specs/fast/mitteilungen-anlaesse.md
spec_sha256: 09c48d986da2dd9f9031fc6f36c6bcf3c61648865058d73e277e920ad66de5b1
spec_frozen_sha256: b0a49cdd8411bc0f40eaf2b6b1d7d9c191de867b0fab2f9114c8b7ac9a6e3ef7
---

# PO-Briefing: mitteilungen-anlaesse

- **Spec:** docs/specs/fast/mitteilungen-anlaesse.md
- **Issue:** #27
- **Erstellt:** 2026-12-26

## Was gebaut wird

Das Gerät meldet drei Anlässe: Überblick fertig, ausgewählte Person hat geschrieben, Quelle länger ausgefallen, je mit eigenem Schalter.

## Sichtbare Änderung

- **Heute:** Setup hat keine Schalter für Mitteilungen; an der Person gibt es keine Zeile „Sofort melden“.
- **Danach:** Unter Setup stehen drei Schalter. An einer Person schaltest du „Sofort melden“ ein. Schreibt sie, erscheint eine Mitteilung ohne Namen und Text.
- **Was wegfällt oder schlechter wird:** Nichts. Neue Gruppen und Termine melden sich bewusst nicht.

## Definition of Done

Im Browser lassen sich die drei Schalter und „Sofort melden“ bedienen, und jeder Anlass löst genau eine Mitteilung aus, sobald er eintritt.

## Wie geprüft wird

Automatische Tests mit erfundenen Daten decken alle zwölf Kriterien ab; echte Geräte werden nicht geprüft.

## Kritische Anmerkungen

- Die Schwelle „länger ausgefallen“ (30 Minuten) hat der Tech Lead gewählt, das Ticket nennt keinen Wert.
- Nach dem Update meldet eine schon länger gestörte Quelle einmal, Altes bei Überblick und Person nicht.

## Freigabe-Frage

Keine – Ampel gruen.

## Ampel

Ampel: gruen
