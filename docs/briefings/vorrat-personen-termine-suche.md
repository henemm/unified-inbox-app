---
spec_file: docs/specs/feature/web-app-vorrat-lesen.md
spec_sha256: 5755a3ccfa7e2ad84e0027358f219301443db25c29ca01be6bca1da8326d5f94
spec_frozen_sha256: b33950a7f956fcc5c0708d232ed2c40380043240e1d5a565bb6da716d7f91646
---

# PO-Briefing: vorrat-personen-termine-suche

- **Spec:** docs/specs/feature/web-app-vorrat-lesen.md
- **Issue:** #58
- **Erstellt:** 2026-12-26

## Was gebaut wird

Ohne Netz zeigen Personen, Termine und Suche den gespeicherten Stand; die Suche findet Wortanfänge, gebündelt je Unterhaltung.

## Sichtbare Änderung

- **Heute:** Ohne Netz zeigen diese fünf Seiten eine Fehlerzeile; die Suche geht nicht.
- **Danach:** Im Flugmodus erscheinen Personen, Person, Termine, Termin wie mit Netz. Suche nach „Mül“ findet die Unterhaltung mit Müller, darüber steht „Suche im Vorrat: Es zählen Wortanfänge der letzten 30 Tage. Mit Netz kann die Suche mehr oder anderes finden.“
- **Was wegfällt oder schlechter wird:** Ohne Netz fehlen die Vorschläge zum Zusammenführen und der Abschnitt „Stil“. Personen und Termine außerhalb des gespeicherten Zeitraums zeigen die bisherige Fehlerzeile. Die Suche findet keine Wortmitten. Änderungsknöpfe sind gesperrt.

## Definition of Done

Im Flugmodus öffnen die fünf Seiten mit gespeichertem Stand, Suche findet Wortanfänge, Änderungsknöpfe sind gesperrt; Tests und Simulator-Durchlauf bestanden.

## Wie geprüft wird

Browsertests in drei Browsern vergleichen Anzeige mit und ohne Netz; Suchtempo zeigt nur der Simulator-Durchlauf, nicht Hennings Geräte.

## Kritische Anmerkungen

- Die Spec führt beide Textfragen noch als offen; der Tech Lead hat sie entschieden, der Abschnitt gehört nachgezogen.
- Ohne Netz fehlen Zusammenführ-Vorschläge und Stil; die Anfrage nennt das nicht ausdrücklich.
- Suchtempo ist nur im Simulator messbar; davon hängt ein möglicher Wortindex ab.

## Freigabe-Frage

Keine – Ampel gruen.

## Ampel

Ampel: gruen
