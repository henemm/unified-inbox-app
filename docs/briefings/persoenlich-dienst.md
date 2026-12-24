---
spec_file: docs/specs/fast/persoenlich.md
spec_sha256: abb92d19a71be2d861122674ab63cd60e28e2cf966255c4c96026e794d002dc6
spec_frozen_sha256: 3e147fe2929f0faace306628521afcf84687f299eafd38698b9eeaf58eb843b0
---

# PO-Briefing: persoenlich-dienst

- **Spec:** docs/specs/fast/persoenlich.md
- **Issue:** #83
- **Erstellt:** 2026-12-24

## Was gebaut wird

Der Dienst filtert den Eingang auf „Persönlich“, nennt die Zahl ausgeblendeter Unterhaltungen und merkt sich persönliche Absender.

## Definition of Done

Persönlich zeigt direkte, gewählte Gruppen und festgelegte Absender; die Ausgeblendet-Zahl stimmt mit der Liste überein; Festlegen und Aufheben wirken rückwirkend.

## Wie geprüft wird

Automatische Tests mit erfundenen Daten belegen jede Anforderung; die Web-Seite ist nicht Teil und bleibt ungeprüft.

## Kritische Anmerkungen

- Festgelegter Absender in abgewählter oder unentschiedener Gruppe bleibt ausgeblendet; im Ticket nicht ausdrücklich entschieden, aber naheliegend.
- Zusätzlich: neue Datenbank-Tabelle (nur Ergänzung, nichts wird verändert) und Kopf-Feld „persoenlich“ je Unterhaltung.

## Freigabe-Frage

Keine – Ampel gruen.

## Ampel

Ampel: gruen
