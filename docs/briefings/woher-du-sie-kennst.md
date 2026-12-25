---
spec_file: docs/specs/fast/woher-du-sie-kennst.md
spec_sha256: 365378481220b1dad1bdfe89c663dd87bf01933b66470d7eb7e540021c383563
spec_frozen_sha256: c42d65084a080d71bfa239949e918d7047532325ba9958ce606966a124714ec5
---

# PO-Briefing: woher-du-sie-kennst

- **Spec:** docs/specs/fast/woher-du-sie-kennst.md
- **Issue:** #69
- **Erstellt:** 2026-12-25

## Was gebaut wird

Bei jeder Person steht, woher du sie kennst: erster Kontakt automatisch, dazu ein Satz von Claude mit Beleg oder von dir.

## Sichtbare Änderung

- **Heute:** Die Seite einer Person sagt nicht, woher du sie kennst.
- **Danach:** Neuer Abschnitt „Woher du sie kennst“, z. B. „Erster Kontakt: 14. Sep. 2024 per Mail, Ida Sommer hat zuerst geschrieben.“ Darunter Karte „von Claude“ mit Beleg, „Stimmt nicht“ und „Ändern“, oder „von dir“, oder ein Hinweis mit „Selbst schreiben“.
- **Was wegfällt oder schlechter wird:** Nichts. Die Spec nennt keinen Wegfall.

## Definition of Done

Auf der Personen-Seite erscheinen in allen drei Zuständen die Zeile zum ersten Kontakt und die Karte, im Browser mit erfundenen Daten vorgeführt.

## Wie geprüft wird

Automatische Tests decken alle neun Kriterien ab; das Aussehen im Browser prüft nur die manuelle Vorführung.

## Kritische Anmerkungen

- Bestand wird nur schrittweise gefüllt: höchstens 15 Personen je Morgen-Lauf, kein Sonderlauf; vom Tech Lead im Issue so entschieden.
- Gemeinsame Termine zählen nicht als erster Kontakt, anders als im Ticket-Text genannt; im Issue vom Tech Lead entschieden.

## Freigabe-Frage

Keine – Ampel gruen.

## Ampel

Ampel: gruen
