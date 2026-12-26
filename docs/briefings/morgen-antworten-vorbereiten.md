---
spec_file: docs/specs/fast/morgen-antworten-vorbereiten.md
spec_sha256: d23636f053345a0b32a47580fb46e614a30b4ae3c8e3c4809cf74b55b86473e5
spec_frozen_sha256: ce12adfd32d15bf178c06c82f9a0baa4228ab2b5501268b91f66b5092c3576cb
---

# PO-Briefing: morgen-antworten-vorbereiten

- **Spec:** docs/specs/fast/morgen-antworten-vorbereiten.md
- **Issue:** #122
- **Erstellt:** 2026-12-26

## Was gebaut wird

Die Morgen-Sitzung entwirft bei eingeschaltetem „Claude bereitet Antworten vor“ für wartende Unterhaltungen Antwortentwürfe, gesendet wird nie.

## Definition of Done

Ein Probelauf mit erfundenen Daten erzeugt Entwürfe nur für zulässige Unterhaltungen, und der erste echte Morgen ist mit Zahlen belegt.

## Wie geprüft wird

Tests mit erfundenen Daten decken Schalter, Ausnahmen und Tageshöchstzahl ab; der echte Morgen wird nur manuell geprüft.

## Kritische Anmerkungen

- Zusatz zum Ticket: Unterhaltungen mit offenem Entwurf bekommen für Claude einen Listenhinweis; Betreiber sieht nichts Neues.
- Echtbetrieb-Nachweis hat keinen automatischen Test; das Issue bleibt bis dahin offen.

## Freigabe-Frage

Keine – Ampel gruen.

## Ampel

Ampel: gruen
