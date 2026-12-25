---
spec_file: docs/specs/fast/web-app-claude-eintraege.md
spec_sha256: 16a8d2963c688b4b2192b8a1d46712055681b0999b652bc9710d3a3b3727a0b8
spec_frozen_sha256: fe781e57186ce9e354784b996ad4104a4a3b1da12050e138a24a3b845e939b2d
---

# PO-Briefing: web-app-claude-eintraege

- **Spec:** docs/specs/fast/web-app-claude-eintraege.md
- **Issue:** #90
- **Erstellt:** 2026-12-25

## Was gebaut wird

Die Web-App zeigt Claudes Zusagen, Notizen und Merkmale mit Quelle, erlaubt „Stimmt nicht“, eigene Notiz und Abhaken von Zusagen.

## Sichtbare Änderung

- **Heute:** Person und Unterhaltung zeigen Claudes Zusagen, Notizen und Merkmale nicht; die Zusammenfassung nennt nur eine Zahl.
- **Danach:** Jeder Eintrag trägt „von Claude“ und Verweise „Nachricht · Zeit“. Beispiel: Zusage „Angebot schicken, bis Freitag“ mit „Erledigt“ und „Stimmt nicht“. Die eigene Notiz trägt „von dir“.
- **Was wegfällt oder schlechter wird:** Die bloße Zahl der Belege in der Personen-Zusammenfassung wird durch Verweise ersetzt; sonst nichts.

## Definition of Done

Im Browser sind Einträge von Claude mit Kennzeichnung und Nachrichten sichtbar, „Stimmt nicht“, eigene Notiz und Abhaken funktionieren und bleiben nach Neuladen bestehen.

## Wie geprüft wird

Automatische Browser-Tests in drei Browsern, Handy und Rechner, mit erfundenen Daten belegen jedes Kriterium; echte Daten und Gestaltungsgeschmack bleiben ungeprüft.

## Kritische Anmerkungen

- Neue Wörter („von dir“, „Erledigt“, „Wieder öffnen“) stammen vom Tech Lead, nicht aus dem Entwurf; umkehrbar.
- „Stimmt nicht“ löscht ohne Rückfrage dauerhaft; Claude legt Verworfenes nicht neu an.

## Freigabe-Frage

Keine – Ampel gruen.

## Ampel

Ampel: gruen
