---
spec_file: docs/specs/feature/antworten-senden-email.md
spec_sha256: 46cda9a0a143532657e0185621ee42e3b3096743f4ac81282e735f7f95a9fcd3
spec_frozen_sha256: 338fd5529c8e879cbdde6522aba9e36c103daa2a85c9a65eb647c562c053e3d8
---

# PO-Briefing: antworten-senden-email

- **Spec:** docs/specs/feature/antworten-senden-email.md
- **Issue:** #117
- **Erstellt:** 2026-12-24

## Was gebaut wird

Der Dienst kann eine Antwort per E-Mail an den Absender senden und hält jede Sendung unlöschbar in einem Ausgangs-Protokoll fest.

## Definition of Done

Eine Antwort geht an einen Test-Mailserver, steht danach unveränderbar im Protokoll und als ausgehende Mail in der Unterhaltung; ein zweiter Versuch sendet nicht.

## Wie geprüft wird

Automatische Tests gegen einen eigenen Test-Mailserver belegen jedes Kriterium; Route, Gerät aus Passkey und Ablage in „Gesendet“ bleiben ungeprüft (#124).

## Kritische Anmerkungen

- Test zu „nur einer von mehreren Empfängern abgelehnt“ passt kaum zu genau einem Empfänger; die Spec erklärt nicht, wie das entsteht.
- Ein Absturz nach „offen“ bleibt ohne Nachtrag sichtbar offen; ein Löschen der Datenbankdatei fängt der Schutz nicht ab (dokumentiert).

## Freigabe-Frage

Keine – Ampel gruen.

## Ampel

Ampel: gruen
