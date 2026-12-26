---
spec_file: docs/specs/feature/intro-herkunft.md
spec_sha256: 109b5b4c81f379ea494139104de3cf4e4814d246a00a1e901fc7f2ea8be04bd5
spec_frozen_sha256: fd4d8e01153f9b4f0ebf2e8adf51a73987be8d1f84c917bb879c5f1c68172918
---

# PO-Briefing: intro-herkunft

- **Spec:** docs/specs/feature/intro-herkunft.md
- **Issue:** #235
- **Erstellt:** 2026-12-26

## Was gebaut wird

Termine mit unbekannter Herkunft zeigen, woher du die Teilnehmer kennst, und Claude prüft Personen mit bevorstehendem Termin zuerst.

## Sichtbare Änderung

- **Heute:** Ein Termin ohne Einladung zeigt nur „unbekannt“. Ein Woher-Text zu den Teilnehmern fehlt völlig, weil die tägliche Morgen-Sitzung auf dem Server gar nicht läuft.
- **Danach:** Unter dem Termin steht zum Beispiel „Woher: Jonas Beispiel: Intro durch Lena Muster“. Claude erkennt Vorstellungen und arbeitet Personen mit nahem Termin zuerst ab; die Morgen-Sitzung läuft täglich von selbst.
- **Was wegfällt oder schlechter wird:** Nichts. Neue Texte erscheinen erst nach dem nächsten Morgenlauf; Termine, die später am Tag entstehen, am Folgetag.

## Definition of Done

Der echte Termin vom 7.1. zeigt nach einem Lauf auf dem Server das Woher mindestens eines externen Teilnehmers, bei Vorstellung als „Intro durch“.

## Wie geprüft wird

Tests mit erfundenen Personen belegen Anzeige, Reihenfolge, Sperre und Schutz deiner Texte; der echte Termin wird erst nach dem Einsatz am Server belegt.

## Kritische Anmerkungen

- Die Regel-Erkennung von Vorstellungen kommt erst mit Paket 2 (#236); bis dahin gibt es keinen Gegencheck zu Claude, nur deine Stichprobe.
- Die Herkunft des Termins selbst bleibt „unbekannt“; nur das Woher der Teilnehmer erscheint zusätzlich.

## Freigabe-Frage

Keine – Ampel gruen.

## Ampel

Ampel: gruen
