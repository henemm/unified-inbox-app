---
spec_file: docs/specs/fast/verbinden-claude-geringe-punkte.md
spec_sha256: fbe75158c216ef9abc4d52e6c2d44815a76ff8cd4fc27f67bfde41ee540d545c
spec_frozen_sha256: cbfe0c97055367dca9351a51099da1c823baa6380c517610bfa9b5e65ce15638
---

# PO-Briefing: verbinden-claude-geringe-punkte

- **Spec:** docs/specs/fast/verbinden-claude-geringe-punkte.md
- **Issue:** #110
- **Erstellt:** 2026-12-25

## Was gebaut wird

Das Verbinden mit Claude wird sicherer: Warnhinweis vor dem Bestätigen, Schutz vor gestohlenen Schlüsseln, sauberere Einträge, strengere Skriptregeln.

## Sichtbare Änderung

- **Heute:** Die Bestätigungsseite zeigt nur Anfrage, Bestätigen und Abbrechen.
- **Danach:** Über dem Bestätigen-Knopf steht ein Warnsatz, etwa: „Nur bestätigen, wenn du gerade selbst in der Claude-App verbindest.“ (Deutsch und Englisch).
- **Was wegfällt oder schlechter wird:** Nichts.

## Definition of Done

Der Warnsatz erscheint auf der Bestätigungsseite in beiden Sprachen, alle neun Prüfpunkte sind per Test belegt, die ganze Testreihe ist grün.

## Wie geprüft wird

Automatische Tests belegen jede Anforderung; den Warnsatz sieht der Betreiber zusätzlich im Browser, Meldungen bei Fehlanmeldungen sind nicht enthalten.

## Kritische Anmerkungen

- Meldung bei gehäuften Fehlanmeldungen (zweiter Teil von B7) ist ausgelagert in Paket 2; Issue #110 bleibt bis dahin offen.
- Endgültiger Warnsatz-Wortlaut steht in der Spec noch nicht; er gilt laut Auftrag als vom Betreiber freigegeben.
- Ursprungsanfrage lag nur als Auftragstext vor, nicht als Datei.

## Freigabe-Frage

Keine – Ampel gruen.

## Ampel

Ampel: gruen
