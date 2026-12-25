---
spec_file: docs/specs/fast/antwort-entwerfen-konnektor.md
spec_sha256: e0a4d42097559a4b67e2322ab79cf03a3237f0a1b32fcac9e0d692db41d658fe
spec_frozen_sha256: 9c60a1c64eb34c2d4dce9f409bf3ae693ee1c04dd09ff8fb690274d69b75e80f
---

# PO-Briefing: antwort-entwerfen-konnektor

- **Spec:** docs/specs/fast/antwort-entwerfen-konnektor.md
- **Issue:** #178
- **Erstellt:** 2026-12-25

## Was gebaut wird

Claude kann zu einer Mail einen Antwort-Entwurf ablegen, den nur der Betreiber sieht und sendet.

## Definition of Done

Claude legt über den Konnektor einen Entwurf an, der immer an den Absender geht; Senden durch Claude ist unmöglich.

## Wie geprüft wird

Je ein automatischer Test pro Anforderung mit erfundenen Daten und der komplette Testlauf; die Bedienoberfläche (#120) wird nicht geprüft.

## Kritische Anmerkungen

- Web-Routen, laut Kontext Teil von #178, sind schon mit #201 ausgeliefert und fehlen hier bewusst.
- Der Text der Ursprungsanfrage lag nur als Titel vor; Abgleich stützt sich auf das Kontextdokument.

## Freigabe-Frage

Keine – Ampel gruen.

## Ampel

Ampel: gruen
