---
spec_file: docs/specs/feature/web-app-vorrat.md
spec_sha256: 6d740f41e11186d6a0682cdbbae4e139127d56c6d4e0667bd472f196341e0bbb
spec_frozen_sha256: 8cd93ed46e26f1b050b852cc3f8487a2a12c66f38ad2134d67d6fd25f5d507c8
---

# PO-Briefing: web-app-vorrat

- **Spec:** docs/specs/feature/web-app-vorrat.md
- **Issue:** #57
- **Erstellt:** 2026-12-25

## Was gebaut wird

Die App speichert die letzten 30 Tage auf dem Gerät und zeigt sie ohne Netz, mit festen Löschregeln.

## Sichtbare Änderung

- **Heute:** Ohne Netz zeigt die App nur die Anmeldung.
- **Danach:** Heute, Überblick, Eingang und Unterhaltungen lesbar; Leiste „Ohne Netz · Stand von {zeit}“. Neue Texte: „Vorrat auf diesem Gerät löschen? {n} Nachrichten werden entfernt. Mit Netz lädt die App ihn beim nächsten Start neu.“ („Endgültig löschen“/„Abbrechen“); „Beim Abmelden wird auch der Vorrat auf diesem Gerät gelöscht. Mit Netz meldest du dich später wieder an.“ („Abmelden und löschen“/„Abbrechen“); „Kein Vorrat auf diesem Gerät. Mit Netz wird er beim Start geladen.“; „Zum Startbildschirm hinzufügen, damit der Vorrat bleibt.“; „Speicher: dauerhaft“ / „Speicher: kann vom Gerät geleert werden“.
- **Was wegfällt oder schlechter wird:** Ändern-Knöpfe ohne Netz gesperrt; Abmelden löscht den Vorrat immer, auch bei Fehlschlag.

## Definition of Done

Im Flugmodus startet die App und zeigt Heute, Überblick, Eingang und Unterhaltungen; Vorrat löschen und Abmelden leeren den Vorrat nach Rückfrage.

## Wie geprüft wird

Automatische Tests in drei Browsern samt je einem Test pro Löschfall und Simulator-Durchlauf; nicht auf Hennings Geräten.

## Kritische Anmerkungen

- Die neuen sichtbaren Texte sind nur Entwurf und noch nicht freigegeben.
- Hinweis Startbildschirm und Zeile „Speicher: dauerhaft“ haben keinen eigenen Test, nur Katalogprüfung.
- Ohne Netz bleiben Personen, Termine und Suche leer (Paket 4f-4); eine Verfallsfrist des Vorrats fehlt.

## Freigabe-Frage

Sind die neuen Texte für Löschen, Abmelden, leeren Vorrat, Startbildschirm und Speicher-Anzeige so freigegeben?

## Ampel

Ampel: rot
