---
spec_file: docs/specs/fast/antworten-web-routen-entwuerfe.md
spec_sha256: bf28a6a34f11002b2443f1eab36326777a02b524cad2cd826247f3291da5ac02
spec_frozen_sha256: 06dc45fbfd5572c397fdb71f7ab7675576a991040189a8922ca1c885e9d6371b
---

# PO-Briefing: antworten-web-routen-entwuerfe

- **Spec:** docs/specs/fast/antworten-web-routen-entwuerfe.md
- **Issue:** #201
- **Erstellt:** 2026-12-25

## Was gebaut wird

Die Web-App bekommt Wege, Entwürfe zu einer Mail zu lesen, anzulegen, zu ändern, zu verwerfen und genau einmal abzusenden.

## Definition of Done

Alle neun Entwurfs-Tests und die bestehende Testsuite laufen grün, die Doku nennt die Routen, und der Stand ist ausgeliefert.

## Wie geprüft wird

Automatische Tests gegen den echten Dienst mit Test-Mailservern und erfundenen Daten; eine Oberfläche gibt es noch nicht, also keine manuelle Abnahme.

## Kritische Anmerkungen

- Die Spec fügt gegenüber dem Ticket eine Sperre gegen gleichzeitiges Senden und das Nachsetzen nach Abbruch hinzu; beides dient dem Einmal-Senden.
- Die Sperre gilt nur je laufendem Dienst; ein erneuter Versuch nach SMTP-Fehler kann doppelt zustellen (benannte Grenze).
- AC-10 (Doku nachgezogen) hat keinen eigenen Test, nur die Prüfung beim Abschluss.

## Freigabe-Frage

Keine – Ampel gruen.

## Ampel

Ampel: gruen
