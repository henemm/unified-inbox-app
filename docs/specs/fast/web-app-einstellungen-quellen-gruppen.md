---
entity_id: web-app-einstellungen-quellen-gruppen
type: feature
created: 2026-12-24
status: umgesetzt
version: "1.0"
tags: [web-app, einstellungen, gruppen, quellen, oberflaeche]
---

# Web-App: Einstellungen, Quellen und Gruppen (Issue #46, Paket 4e, Teil 1; Teil von #15 und Epic #2)

## Zweck

Der obere Teil der Seite „Einstellungen“ nach dem freigegebenen Entwurf (PO 23.12.2026, Wortlaut als Kommentar in #15): Quellen mit Zustand und Schalter „Nicht für Claude“ je Konto, Gruppen mit „Einlesen“ / „Nicht einlesen“ und Rückfrage vor dem Abwählen. Teil 2 (#47) bringt Geräte, Zugänge von Claude und Abmelden; „Vorrat löschen“, Version und „Auf Neueres prüfen“ gehören zu #16.

## Festlegungen

| Thema | Festlegung |
|---|---|
| Lesen | Die vorhandenen `GET /api/konten` (Zustand, letzter Abruf, Schalter) und `GET /api/gruppen` (neue, noch nicht entschiedene zuerst). |
| Schreiben | `POST /api/gruppen/{id}/waehlen` mit `{ausgewaehlt: bool}` ruft `Speicher.gruppe_waehlen`; `POST /api/konten/{id}/aendern` mit `{nicht_fuer_claude: bool}` ruft das neue `Speicher.konto_nicht_fuer_claude`. Unbekannte oder fehlende Felder: 400, unbekannte Nummer oder keine Gruppe: 404. Schutz gegen fremde Seiten über die bestehende Prüfung des `Origin`. |
| Gleiche Methoden | Seite und Konnektor lesen über dieselben `Speicher`-Methoden mit `fuer_claude`; die Ausnahme je Konto gilt bei jedem Aufruf sofort, in beide Richtungen. |
| Löschen nach 30 Tagen | Die Rückfrage verspricht es, also tut es der Dienst: `Speicher.abgewaehlte_gruppen_loeschen` löscht die Nachrichten jeder Gruppe, die seit 30 Tagen auf „nicht einlesen“ steht, samt Einordnungen, die sich nur auf sie stützen (Einordnung zur Unterhaltung, oder alle Belege waren in der Gruppe). Die Gruppe bleibt als Entscheidung. Lauf beim Start des Dienstes und danach alle 6 Stunden. Ein Ja vor Ablauf nimmt die Abwahl zurück (`abgewaehlt_am` wird leer). |
| Adresse | `#/einstellungen`. |
| Nicht in diesem Teil | Geräte, Zugänge von Claude, Abmelden (#47); Vorrat, Version, Aktualisieren (#16). |

## Neue Texte

Wörtlich aus dem Entwurf: `web.einstellungen.*` („Quellen“, „läuft“, „gestört“, „Zuletzt abgerufen vor {dauer}“, „Gruppen · {n} neu“, „noch nicht entschieden“, „Einlesen“, „Nicht einlesen“, „wird eingelesen“, Abwahl-Rückfrage mit „Nicht mehr einlesen“ und „Abbrechen“), „Nicht für Claude“ aus `web.person.*`.
Vom Tech Lead ergänzt (nicht im Entwurf, umkehrbar): „Noch nicht abgerufen“, „Angehalten“, „Seit {dauer} keine Verbindung“ (Entwurf: „Seit 2 Stunden keine Verbindung“), Überschrift „Gruppen“ ohne neue, „wird nicht eingelesen“ mit „Einlesen“ zum Zurücknehmen.

## Akzeptanzkriterien

1. Die Seite zeigt je Konto Name, Zustand, Zeitangabe und den Schalter; der Schalter ändert das Konto, Claude sieht es danach nirgends mehr (Test über alle Werkzeuge des Konnektors, auch zurück).
2. Neue Gruppen stehen oben mit „noch nicht entschieden“; „Einlesen“ wählt sie.
3. „Nicht einlesen“ fragt zuerst; „Abbrechen“ ändert nichts; „Nicht mehr einlesen“ wählt ab; „Einlesen“ nimmt es zurück.
4. Nach 30 Tagen sind die Nachrichten einer abgewählten Gruppe gelöscht (samt Volltext und allein gestützter Einordnungen); vorher und nach einer Rücknahme nicht; ein zweiter Lauf ändert nichts.
5. Alle Texte deutsch und englisch im Katalog; Handy und Rechner, hell und dunkel, Tippflächen mindestens 44 px, Kontrast geprüft, in Chromium, Firefox und WebKit.

Tests: `tests/test_einstellungen_web.py`, `tests/test_oberflaeche_einstellungen.py`, ein Test in `tests/test_konnektor.py`.
