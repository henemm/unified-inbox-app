---
spec_file: docs/specs/fast/meets-extern.md
spec_sha256: 210ea27cce713e3f4951627f43678e69f7dc0f5fa3fd757e4c1c32f46a7a251d
spec_frozen_sha256: 4d8bed53111c9675ccd1a098341a7dd53511eec9ccd47dbea4fb08258ed03cbe
---

# PO-Briefing: meets-extern

- **Spec:** docs/specs/fast/meets-extern.md
- **Issue:** #93
- **Erstellt:** 2026-12-25

## Was gebaut wird

Der Dienst liefert für Meets und Today nur einmalige Termine, an denen mindestens eine externe Person beteiligt ist.

## Sichtbare Änderung

- **Heute:** Today und die Termin-Abfrage liefern alle Termine, auch Serien und rein interne.
- **Danach:** Today nennt nur einmalige Termine mit Externen, etwa „Angebot mit Kunde“. Das wöchentliche Team-Meeting fehlt. Termine ganz ohne bekannte Beteiligte bleiben, mit Vermerk „Teilnehmer unbekannt“.
- **Was wegfällt oder schlechter wird:** Serientermine (auch einzeln verschobene) und rein interne Termine verschwinden aus Today. Die Meets-Seite ändert sich noch nicht; Person und Suche zeigen weiter alle.

## Definition of Done

Today zeigt nur einmalige Termine mit Externen oder unbekannten Beteiligten, die eigene Firmendomäne ist einstellbar, und alle Tests laufen grün.

## Wie geprüft wird

Automatische Tests mit erfundenen Daten decken alle zehn Kriterien ab; die Anzeige auf der Meets-Seite wird nicht geprüft.

## Kritische Anmerkungen

- Termine ohne bekannte Teilnehmer bleiben sichtbar, obwohl „mindestens eine externe Person“ verlangt war; Spec begründet das mit Google-Abos.
- Die Anzeige (Variante A/B) fehlt bewusst; Meets-Seite zeigt vorerst weiter alles, Issue bleibt offen.
- Ursprungsanfrage lag nur als Kurztext vor; Issue-Entwurf A/B nicht gegengelesen.

## Freigabe-Frage

Keine – Ampel gruen.

## Ampel

Ampel: gruen
