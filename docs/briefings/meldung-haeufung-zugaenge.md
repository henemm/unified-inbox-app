---
spec_file: docs/specs/fast/meldung-haeufung-zugaenge.md
spec_sha256: 108436178c572d77fd0dd4a22db902508d603613704baa48d6c1a1b9da3adc0b
spec_frozen_sha256: 511c2e7ae1dcbb115244cb23f326b436a129ae40719b9f8b41a095fcd9ef5107
---

# PO-Briefing: meldung-haeufung-zugaenge

- **Spec:** docs/specs/fast/meldung-haeufung-zugaenge.md
- **Issue:** #177
- **Erstellt:** 2026-12-25

## Was gebaut wird

Du siehst auf „Heute“ eine Achtungskarte, wenn Anmeldungen gehäuft scheitern oder ein neuer Claude-Zugang entsteht.

## Sichtbare Änderung

- **Heute:** Die Heute-Seite zeigt nur Hinweise zu Quellen-Störungen. Fehlanmeldungen und neue Zugänge bleiben unbemerkt.
- **Danach:** Nach fünf Fehlversuchen derselben Herkunft in zehn Minuten erscheint die Karte „Viele fehlgeschlagene Anmeldungen“. Ein neuer Zugang erscheint als „Neuer Zugang für Claude“. „Gesehen“ blendet die Karte aus.
- **Was wegfällt oder schlechter wird:** Nichts. Sicherheitsmeldungen stehen vor den Quellen-Störungen; die Seite zeigt weiter höchstens zwei Karten.

## Definition of Done

Fünf Fehlversuche und ein neuer Claude-Zugang erzeugen je eine Karte auf „Heute“, die „Gesehen“ entfernt, ohne dass Adressen sichtbar sind.

## Wie geprüft wird

Automatische Tests und Browser-Tests (drei Browser, Handy, Rechner, hell, dunkel) decken alle Kriterien ab; die Textwahl prüfen sie nicht.

## Kritische Anmerkungen

- Kartentexte und Wahl „Herkunft“ oder „vom selben Gerät oder Netz“ sind nicht freigegeben; Auslieferung wartet auf dich.
- Der Testplan nennt Migration 21→22, die Spec aber Stufe 23; Stufe 22 gehört #119.
- Der Name der Widerrufs-Seite („Setup“) ist in der Spec noch nicht gegen die App geprüft.

## Freigabe-Frage

Gibst du die Kartentexte frei, und soll es „Herkunft“ oder „vom selben Gerät oder Netz“ heissen?

## Ampel

Ampel: rot
