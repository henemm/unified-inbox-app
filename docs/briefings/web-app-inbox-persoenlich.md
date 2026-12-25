---
spec_file: docs/specs/fast/web-app-inbox-persoenlich.md
spec_sha256: a8fcaa91cb2f213bf11b08b48bf74b998097e6bf10735cf9184761f74a160d0d
spec_frozen_sha256: 29fddc3034be318151388c5dd303185a5c561529516ecfd15af6a0ac7f9871d7
---

# PO-Briefing: web-app-inbox-persoenlich

- **Spec:** docs/specs/fast/web-app-inbox-persoenlich.md
- **Issue:** #87
- **Erstellt:** 2026-12-25

## Was gebaut wird

Die Inbox zeigt zuerst nur Persönliches, nennt die Zahl ausgeblendeter Unterhaltungen und erlaubt „Doch persönlich“ samt Zurücknehmen sowie Warten/Erledigt-Markierung.

## Sichtbare Änderung

- **Heute:** Die Inbox zeigt nur direkte Unterhaltungen; ausgeblendete gibt es nicht.
- **Danach:** Die Inbox öffnet mit „Persönlich“, also direkte Unterhaltungen, gewählte Gruppen und freigeschaltete Absender. Unten steht „12 ausgeblendet“; ein Tipp zeigt sie mit „Doch persönlich“. In der Unterhaltung gibt es „Ich warte auf Antwort“ und „Erledigt, keine Antwort nötig“.
- **Was wegfällt oder schlechter wird:** Nichts. Rundschreiben und automatische Mails stehen nicht mehr in der Hauptliste, nur noch unter „ausgeblendet“.

## Definition of Done

Inbox öffnet mit „Persönlich“, die Zahl stimmt, „Doch persönlich“ und Zurücknehmen wirken nach Neuladen, in drei Browsern.

## Wie geprüft wird

Automatische Tests belegen alle Kriterien in drei Browsern, Bedienbarkeit und Barrierefreiheit; Gestaltungsgeschmack prüft nur der PO selbst.

## Kritische Anmerkungen

- Vier neue sichtbare Texte (Zurücknehmen, Nicht mehr warten, Wieder offen, Bestätigungssatz) wurden vom Tech Lead ergänzt, nicht im Entwurf freigegeben.
- Die Ursprungsanfrage lag nur als Kurzfassung vor, nicht als vollständiger Issue-Text.

## Freigabe-Frage

Sind die vier ergänzten Texte „Zurücknehmen“, „Nicht mehr warten“, „Wieder offen“ und der Bestätigungssatz in dieser Fassung für dich in Ordnung?

## Ampel

Ampel: rot
