---
entity_id: kalender-abruf
type: feature
created: 2026-12-24
updated: 2026-12-24
status: gebaut
workflow: kalender-abruf
version: "1.0"
tags: [kalender, caldav, abruf]
---

# Kalender nur lesend abrufen (Issue #18, Paket 6c)

## Purpose

Der Dienst holt die Termine eines privaten Kalenders (iCloud, CalDAV) und eines Kalenders mit geheimer Adresse (Google-Privatadresse) in den Speicher: 24 Monate zurück, dazu eine Vorschau. Er liest nur; was an der Quelle verschwindet, verschwindet auch hier.

## Source

- **Neu:** `inbox/abruf_kalender.py`, `tests/test_abruf_kalender.py`.
- **Geändert:** `inbox/einstellungen.py` (Einstellungen je Kalender), `inbox/dienst.py` (Konto und Schleife je Kalender), `inbox/speicher.py` (`termine_abgleichen`), `inbox/regeln.py` und Texte (Störungsgrund `kalender`), `betrieb/einstellungen.beispiel`, `docs/umsetzung.md`, `changes/18-kalender-abruf.md`.
- Bausteine: `kalender.termine_lesen` (6a), `serien` (6b), `abruf_mail.lauf` und `schleife` (Zustand, Pausen, Protokoll).

## Festlegungen

| Thema | Festlegung |
|---|---|
| Arten | `caldav`: Anmeldung mit Benutzer und Passwort, ein Kalender des Kontos nach Titel (PROPFIND, REPORT). `abo`: GET auf die geheime Adresse. |
| Nur lesend | Erlaubt sind GET, PROPFIND, REPORT; jede andere Methode wirft vor dem Senden. |
| Zugangsdaten | Nur verschlüsselt und nur an den Anbieter des Kalenders (gleicher Stamm der Domain; iCloud verweist auf eigene Unterdomains). Eine Weiterleitung woandershin wird nicht befolgt. Unverschlüsselt nur zum eigenen Rechner (Tests). |
| Zeitraum | `jetzt` − Rückblick bis `jetzt` + Vorschau, Standard 24 und 12 Monate. Serien werden darin aufgelöst (6b). |
| Abgleich | Termine des Kontos, die im Zeitraum beginnen und im Durchgang nicht mehr vorkommen, werden gelöscht (samt Teilnehmern und Verknüpfungen). Außerhalb des Zeitraums bleibt alles. Bei einem Fehler wird nichts gelöscht. |
| Zeitzone | Je Kalender einstellbar für Zeiten ohne Zone (Standard UTC). |
| Zustand | Wie bei Postfächern: `laeuft` oder `gestoert` mit Grund (`anmeldung`, `verbindung`, `antwort`, `pause`, neu `kalender` = Titel nicht gefunden oder Adresse unbekannt). |
| Takt | Standard 900 Sekunden. |

## Acceptance Criteria

- **AC-1:** Gegen einen nachgestellten CalDAV-Kalender mit erfundenen Daten stehen die Termine im Speicher, auch ältere.
- **AC-2:** Ein zweiter Durchgang ändert nichts; geänderte Termine werden aktualisiert.
- **AC-3:** An der Quelle entfernte Termine verschwinden im Speicher.
- **AC-4:** Termine außerhalb des Zeitraums bleiben stehen.
- **AC-5:** Serien erscheinen als Einzeltermine.
- **AC-6:** Nur GET, PROPFIND, REPORT; Zugangsdaten gehen nicht an fremde Hosts und nicht über Weiterleitungen.
- **AC-7:** Eine Abo-Adresse liefert ihre Termine; eine Antwort ohne Kalenderdaten ist eine Störung und löscht nichts.
- **AC-8:** Falsches Passwort und unbekannter Titel setzen das Konto auf `gestoert` mit dem Grund, ohne Termine zu löschen; danach `laeuft`.
- **AC-9:** Einstellungen je Kalender werden geprüft; Fehler nennen den Kurznamen, nie Adresse oder Passwort; nichts davon steht in `repr`.
- **AC-10:** Der Dienst legt je Kalender ein Konto an und ruft im Hintergrund ab.

## Test Plan

`tests/test_abruf_kalender.py` gegen einen lokalen Ersatz-Server (CalDAV und Abo), nur erfundene Daten, keine echten Konten. Danach die vollständige Testreihe.

## Definition of Done

AC-1 bis AC-10 durch Tests belegt; Testreihe lokal und auf GitHub (`tests`, `gitleaks`) grün; `docs/umsetzung.md` nennt 6c; Issue #18 geschlossen.
