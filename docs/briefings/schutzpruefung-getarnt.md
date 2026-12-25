---
spec_file: docs/specs/fast/schutzpruefung-getarnt.md
spec_sha256: 82bc0584e358774b591555e31ebbdb9147ea103bab702c4a95ced43a30fd7a63
spec_frozen_sha256: d8f17944cdb4669b840c5d7bb53eaefb3ab9a07484b4fdde36f22e4dcd7b30e0
---

# PO-Briefing: schutzpruefung-getarnt

- **Spec:** docs/specs/fast/schutzpruefung-getarnt.md
- **Issue:** #190
- **Erstellt:** 2026-12-25

## Was gebaut wird

Die Schutzprüfung erkennt auch getarnte fremde Adressen, Links, Telefonnummern, IBANs und Beträge in Entwürfen und warnt.

## Sichtbare Änderung

- **Heute:** Wer eine fremde Adresse mit unsichtbaren Zeichen, „[at]“ oder ohne „http“ schreibt, umgeht die Warnung „Prüfe diesen Entwurf genau“.
- **Danach:** „evil.example/login“, „0170.123.4567“ oder „500k EUR“ lösen die Warnung aus; Bekanntes in anderer Schreibweise nicht.
- **Was wegfällt oder schlechter wird:** Nichts.

## Definition of Done

Tests mit erfundenen Daten belegen für jede Fundart, dass getarnte fremde Werte warnen und Bekanntes nicht; die Gegenprüfung findet nichts Offenes.

## Wie geprüft wird

Automatische Tests mit erfundenen Daten decken jede Anforderung ab; echte Entwürfe aus Claude (#178) werden hier nicht geprüft.

## Kritische Anmerkungen

- Links ohne Schema werden nur bei Pfad oder einer festen Endungsliste erkannt; seltene Endungen (etwa .club) bleiben unerkannt.
- Doppelgänger-Buchstaben (kyrillisch, griechisch) sind über das Ticket hinaus aufgenommen, vom Tech Lead entschieden.

## Freigabe-Frage

Keine – Ampel gruen.

## Ampel

Ampel: gruen
