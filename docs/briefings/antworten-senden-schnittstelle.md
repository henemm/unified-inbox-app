---
spec_file: docs/specs/fast/antworten-senden-schnittstelle.md
spec_sha256: a782ff6c21bb3a2b1d3763ebbbc15b96b818d0a58b510094386f9957a96ef5ab
spec_frozen_sha256: a5a5c9d95e54556d72e8aaf32dbf678ad961a45e4f2bef0920f90a0342c3bff5
---

# PO-Briefing: antworten-senden-schnittstelle

- **Spec:** docs/specs/fast/antworten-senden-schnittstelle.md
- **Issue:** #124
- **Erstellt:** 2026-12-24

## Was gebaut wird

Antworten auf Mails lassen sich nur aus der angemeldeten Web-App senden, und eine Kopie landet im Ordner „Gesendet“.

## Definition of Done

Eine Antwort aus angemeldeter Sitzung kommt beim Test-Mailserver an und liegt in „Gesendet“; Schlüssel der Instanz und Konnektor werden abgewiesen.

## Wie geprüft wird

Automatische Tests mit Test-Mailservern belegen alle elf Kriterien; echte Postfächer und eine Bedienoberfläche zum Senden werden nicht geprüft.

## Kritische Anmerkungen

- Zusatz: Einstellung, ob abgelegt wird (auto/ja/nein); bei Gmail und Microsoft wird standardmäßig nicht abgelegt, weil dort der Server selbst ablegt.
- Scheitert die Ablage, gilt Senden trotzdem als erfolgt; der Fehler steht nur im Protokoll.
- Ursprungsanfrage lag nur als Kurzfassung vor, nicht im vollen Wortlaut.

## Freigabe-Frage

Keine – Ampel gruen.

## Ampel

Ampel: gruen
