---
spec_file: docs/specs/fast/termine-personen-messen.md
spec_sha256: 37961bde504336f42a0888fc94262ecf48935093277d787023a8a765bfe02e5d
spec_frozen_sha256: 9760da7e18628e378547db64fd86015e71a6d1c9c8417471fbeca8296775fcb0
---

# PO-Briefing: termine-personen-messen

- **Spec:** docs/specs/fast/termine-personen-messen.md
- **Issue:** #105
- **Erstellt:** 2026-12-24

## Was gebaut wird

Ein Messwerkzeug zählt, wie viele Termine eine fremde Person haben, getrennt nach Erkennungsweg, vorerst nur mit erfundenen Daten.

## Definition of Done

Das Werkzeug liefert an erfundenen Daten je Weg, je Konto, kommend und vergangen nur Zahlen, und die Datenbank bleibt unverändert.

## Wie geprüft wird

Tests mit erfundenen Daten belegen jede Anforderung; sie sagen nichts über die Trefferquote an echten Postfächern.

## Kritische Anmerkungen

- Die eigentliche Antwort („genug Inhalt für die Seiten?“) und die zwei Läufe vor und nach #106 folgen erst später.
- Einwortige Namen im Titel zählen nicht in die Regeln, sondern stehen als eigene Zahl „nur Vorname im Titel“; der Betreiber entscheidet danach.
- Zusätzlich eingebaut: Prozentanteile und Gesamtzahlen für Serien, ganztägige und abgesagte Termine; unkritisch.

## Freigabe-Frage

Keine – Ampel gruen.

## Ampel

Ampel: gruen
