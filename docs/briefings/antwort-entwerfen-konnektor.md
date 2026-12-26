---
spec_file: docs/specs/fast/antwort-entwerfen-konnektor.md
spec_sha256: 5863521606599731479933f54e14715ad505d16b9a7e2f83924a5bd2031d73f3
spec_frozen_sha256: 5de2a91e30d3c0a76dcefc131329396e091799655be6c4401171f90c90823af1
---

# PO-Briefing: antwort-entwerfen-konnektor

- **Spec:** docs/specs/fast/antwort-entwerfen-konnektor.md
- **Issue:** #178
- **Erstellt:** 2026-12-26

## Was gebaut wird

Claude kann Antwortentwürfe unter einer Mail ablegen, nie mit eigenem Empfänger und ohne zu senden.

## Definition of Done

Beide Werkzeuge erscheinen, legen Entwürfe nur an den Absender an, Funde stehen auf Deutsch und Englisch in der Antwort.

## Wie geprüft wird

Je ein automatischer Test pro Anforderung mit erfundenen Daten sowie der komplette Testlauf; echte Mails und die Oberfläche (#120) werden nicht getestet.

## Kritische Anmerkungen

- Der Issue-Text lag nur als Kurzfassung vor; der Abgleich beruht darauf, nicht auf dem vollen Wortlaut.
- Zusätzlich zum Verlangten entsteht eine lesende Speicher-Funktion für frühere Mails; sie ändert nichts Sichtbares.

## Freigabe-Frage

Keine – Ampel gruen.

## Ampel

Ampel: gruen
