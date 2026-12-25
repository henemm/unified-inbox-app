---
spec_file: docs/specs/fast/anmelde-code-claude-verbinden.md
spec_sha256: e4f68d22301536e804043814114d2bb7246428630f2a42ba6eb6ee4f54ae425e
spec_frozen_sha256: 8b093c896b4240d225e1f25971218b38763b82557808d620ec0077b6bb44834d
---

# PO-Briefing: anmelde-code-claude-verbinden

- **Spec:** docs/specs/fast/anmelde-code-claude-verbinden.md
- **Issue:** #100
- **Erstellt:** 2026-12-25

## Was gebaut wird

Anmelden verweist auf den Weg zum Code, und Setup erklärt Schritt für Schritt, wie man Claude verbindet.

## Sichtbare Änderung

- **Heute:** Anmelden hat keinen Weg zum Code; „Zugänge von Claude“ erscheint nur, wenn schon ein Zugang existiert.
- **Danach:** Unter „Neues Gerät?“ steht „Ich habe einen Code“. In Setup klappt „Claude verbinden“ fünf Schritte auf; Schritt 2 zeigt die in den Einstellungen hinterlegte Adresse mit „/mcp“ und Kopieren-Knopf.
- **Was wegfällt oder schlechter wird:** Nichts.

## Definition of Done

„Ich habe einen Code“ führt zu „Erstes Gerät einrichten“, und Setup zeigt aufklappbar fünf Schritte samt kopierbarer Adresse.

## Wie geprüft wird

Browser-Tests in drei Browsern prüfen Link, Texte, Anleitung, Kopieren, Barrierefreiheit und Schmalansicht; eine echte Claude-Verbindung wird nicht getestet.

## Kritische Anmerkungen

- „Zugänge von Claude“ erscheint jetzt immer, auch ohne Zugang; in der Anfrage nicht ausdrücklich verlangt, aber nötig für den ersten Zugang.
- Spec sagt „keine Änderung an Schnittstellen“, ergänzt aber ein Feld in der Zugänge-Antwort; rein technisch, nur additiv.

## Freigabe-Frage

Keine – Ampel gruen.

## Ampel

Ampel: gruen
