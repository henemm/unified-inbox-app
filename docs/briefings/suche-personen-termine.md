---
spec_file: docs/specs/fast/suche-personen-termine.md
spec_sha256: 906baafd99e0c7a84e9c2af469f7249c96a4d9bf87dcfcdd02dadebdcccfcf9b
spec_frozen_sha256: 82cd2ea43644b9778457f9bae47d21210be93954fae1675767b0fab36b02a306
---

# PO-Briefing: suche-personen-termine

- **Spec:** docs/specs/fast/suche-personen-termine.md
- **Issue:** #92
- **Erstellt:** 2026-12-25

## Was gebaut wird

Ein Suchwort liefert im Dienst Nachrichten, Personen und Termine gemeinsam, nach Art getrennt.

## Definition of Done

Die Anfrage mit einem Namen liefert Person, Nachrichten und Termine; Vergessene bleiben unsichtbar, Claude sieht keine verborgenen Personen; keine neue Datenbankstufe.

## Wie geprüft wird

Automatische Tests prüfen jede Anforderung mit erfundenen Daten; die Suchseite in der App ist nicht Teil und bleibt ungeprüft.

## Kritische Anmerkungen

- Die Seite fehlt bewusst bis #88; #92 bleibt offen, das Ticketziel „in einem Zug“ gilt nur im Dienst.
- Zusätzlich zum Ticket werden Termine auch über den Veranstalter gefunden.

## Freigabe-Frage

Keine – Ampel gruen.

## Ampel

Ampel: gruen
