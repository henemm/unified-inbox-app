---
spec_file: docs/specs/fast/antworten-web-stil-setup.md
spec_sha256: 6d95dcce3147e0b17c3aa8b51cb477c51dc48991292d04b4065987070fc794b8
spec_frozen_sha256: ff9d223979a7238be04ddbfade795ff8cfe00fd2503d18ec7b315e2c15e9d9cc
---

# PO-Briefing: antworten-5-web-stil-ausgang

- **Spec:** docs/specs/fast/antworten-web-stil-setup.md
- **Issue:** #121
- **Erstellt:** 2026-12-25

## Was gebaut wird

Der Betreiber sieht und ändert an der Person seinen Schreibstil; „Nicht für Claude“ bekommt einen erklärenden Satz.

## Sichtbare Änderung

- **Heute:** An der Person gibt es keinen Stil-Abschnitt. Unter „Nicht für Claude“ steht keine Erklärung.
- **Danach:** Vor „Notiz“ steht „Dein Stil mit Jonas“ mit Du oder Sie, Anrede, Gruß, Länge und Sprache, je mit „Ändern“ und „Wie ermittelt“. Unter dem Schalter steht: „Claude sieht diese Person nicht und entwirft ihr keine Antworten.“
- **Was wegfällt oder schlechter wird:** Nichts. Setup-Abschnitt „Antworten“ (#182) und Ausgang (#181) kommen als eigene Issues.

## Definition of Done

An der Person zeigt „Dein Stil mit …“ die Werte, Änderungen und „Wie ermittelt“ wirken nach Neuladen, und der Satz bei „Nicht für Claude“ steht.

## Wie geprüft wird

Browser-Tests (Rechner, Handy, Zugänglichkeit) mit erfundenen Daten belegen jede Anforderung; Setup-Abschnitt und Ausgang prüfen sie nicht.

## Kritische Anmerkungen

- Drei Texte leitete der Tech Lead selbst ab („… ändern“, „lang …“, „Englisch“); sie standen nicht in der Freigabe, umkehrbar.
- Der Stil-Abschnitt steht vor „Notiz“, angepasst an die gebaute Seite, nicht exakt wie im Entwurf.
- Der allgemeine Stil lässt sich erst mit #182 ändern.

## Freigabe-Frage

Keine – Ampel gruen.

## Ampel

Ampel: gruen
