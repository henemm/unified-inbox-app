---
spec_file: docs/specs/fast/ausgang-web.md
spec_sha256: eefa844f745d517a553832b02d56535ee5f2fd2abe296d3ba7a057bade8f77f6
spec_frozen_sha256: 36865fefc59de66846750058695ed00ad9c3a27c3f88179b104721d1339300cb
---

# PO-Briefing: ausgang-web

- **Spec:** docs/specs/fast/ausgang-web.md
- **Issue:** #181
- **Erstellt:** 2026-12-26

## Was gebaut wird

Der Betreiber sieht in der Web-App seinen Ausgang als Liste und Einzeleintrag, erreichbar aus Setup und aus der Unterhaltung.

## Sichtbare Änderung

- **Heute:** Setup, Abschnitt „Antworten“, zeigt keinen Ausgang. Die Zeile „Gesendet an … Steht im Ausgang.“ in der Unterhaltung hat keinen Knopf.
- **Danach:** Setup zeigt „Ausgang“ mit den letzten drei Sendungen, etwa „heute 09:44 · Mail Privat, Entwurf von Claude, unverändert gesendet“, und „Ganzen Ausgang ansehen“. Ein Eintrag zeigt Empfänger, Konto, Ergebnis, Text und „Zur Unterhaltung“. In der Unterhaltung führt „Ausgang ansehen“ zum Eintrag.
- **Was wegfällt oder schlechter wird:** Nichts.

## Definition of Done

Im Handy-Format hell lassen sich Setup, Liste, Eintrag, Unterhaltung und Senden samt „Ausgang ansehen“ durchklicken, Bilder liegen im Issue, Tests sind grün.

## Wie geprüft wird

Automatische Tests prüfen jede Anforderung in Schnittstelle und Browser, auch Zugriffsschutz; Wortlaut und Aussehen beurteilt nur Ihr Blick auf die Bilder.

## Kritische Anmerkungen

- Zusätzlich zu den freigegebenen Texten ergänzt der Tech Lead etwa 15 neue, von Ihnen nie gesehene Texte („ja“, „nicht gesendet: …“, „Noch nichts gesendet.“).
- Ist ein Eintrag ohne Entwurf gesendet worden, zeigt er keinen Text; das ist als Einschränkung benannt.

## Freigabe-Frage

Sind die vom Tech Lead ergänzten Zusatztexte (etwa „vom Mail-Server abgelehnt“, „Noch nichts gesendet.“) in dieser Form für den Ausgang in Ordnung?

## Ampel

Ampel: rot
