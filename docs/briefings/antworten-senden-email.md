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

- Das Issue selbst war nicht lesbar; geprüft wurde gegen das Kontext-Dokument. Teilweise Abdeckung der Anfrage (Route, Gesendet-Ablage) folgt bewusst erst in #124.
- Test zu „nur einer von mehreren Empfängern abgelehnt“ passt kaum zu genau einem Empfänger; die Spec erklärt nicht, wie das entsteht.
- Ein Absturz nach „offen“ bleibt sichtbar offen; ein Löschen der Datenbankdatei fängt der Schutz nicht ab (dokumentiert).

## Freigabe-Frage

Keine – Ampel gruen.

## Ampel

Ampel: gruen
