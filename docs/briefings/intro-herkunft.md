---
spec_file: docs/specs/feature/intro-herkunft.md
spec_sha256: bf7a7f9e688fc48ef393e1c0798cf4860f5483bb235eff5e62d5f45ffb9cbc2d
spec_frozen_sha256: 75e05a6d5c82129aae5e520c88b19ca7ca1c2794ad61e7d303fb7ef5d71c03e7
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
