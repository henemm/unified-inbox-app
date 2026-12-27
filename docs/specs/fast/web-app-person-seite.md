---
entity_id: web-app-person-seite
type: feature
created: 2026-12-24
status: draft
version: "1.0"
tags: [web-app, person, termine, oberflaeche]
---

# Web-App: Seite der Person mit Unterhaltungen, Terminen, Merkmalen, Zusammenfassung; Namen verlinkt (Issue #88; Teil von Epic #80)

## Zweck

Die Seite einer Person läuft nach dem freigegebenen Entwurf (#62, Stand cd19402, Freigabe 24.12.2026 13:20; Reihenfolge laut Betreiber in #64 „Ja, 1“) von oben nach unten: Kopf, seit #352 „Woher du sie kennst“, Zusammenfassung und Akte, dann Unterhaltungen, Termine, „Wer ist das?“, Merkmale, dann der bisherige Rest (Notiz, Du wartest, Kennungen, Kontakt, Schalter, Vergessen). Jeder Name eines bekannten Menschen führt zur Person, mit Rückweg dorthin, wo man herkam. Keine neue Gestaltung: Bausteine und Texte aus dem Entwurf.

## Festlegungen

| Thema | Festlegung |
|---|---|
| Unterhaltungen | Kopf „Unterhaltungen · N“ (N = `kontakt.unterhaltungen`), die 3 neuesten als Zeilen wie im Eingang, „Alle anzeigen“ lädt abschnittsweise nach (`GET /api/unterhaltungen?person=<id>&vor=…`, vorhanden). |
| Termine | `GET /api/termine?person=<id>` (neu): Termine, bei denen eine wirksame Kennung der Person Teilnehmer ist; zusätzlich `anzahl` (1–100) und `absteigend` (0/1). Seite zeigt „Kommende“ (ab heute, aufsteigend, bis 5) und „Vergangene“ (bis gestern, absteigend, bis 5), Zeile führt zu `#/termine/<id>`. Unbekannte Person: 404. Für Claude gilt dieselbe Ausnahmeregel wie bei `termine`. |
| Merkmale | Die eigenen Merkmale der Person als Marken; ohne Merkmale entfällt der Abschnitt. |
| Zusammenfassung | `person.zusammenfassungen` (neu, nur für den Betreiber): geltende Einträge von Claude der Art Zusammenfassung mit Text und Belegen; angezeigt mit Marke „von Claude“ und Nachrichten-Zahl; ohne Eintrag entfällt der Abschnitt. |
| Woher du sie kennst | Abschnitt mit „Noch nicht eingetragen.“ (Platz für #69). |
| Namen verlinkt | Link `#/personen/<id>` auf: Kopf und Nachrichten-Absender der Unterhaltung, Teilnehmer-Karte im Termin, Name im Vorschlag „Dieselbe Person?“. Zeilen in Inbox und Today führen über die Unterhaltung/den Termin zur Person (die Zeile selbst bleibt ein einziger Link, keine verschachtelten Links). |
| Rückweg | Die Person-Seite merkt sich die Seite davor (Hash) und zeigt „‹ <Ort>“: Today, Inbox, Unterhaltung, Meets/Termin, People (Vorgabe). Nach Neuladen: People. |
| Grund | Unter „Dieselbe Person?“ zeigt jede Karte den Grund aus `vorschlaege[].grund` (`gleicher_name`, `signatur`, `adresse_aehnlich`, `claude` mit eigenem Text, `getrennt`) als Satz „Warum: …“. |

## Texte

Aus dem Entwurf wörtlich: „Unterhaltungen“, „Termine“, „Alle anzeigen“, „Woher du sie kennst“, „Noch nicht eingetragen.“, „Merkmale“, „Zusammenfassung“, „von Claude“, „Warum: …“. Neue Schlüssel `web.person.*` und `web.personen.grund.*` in Deutsch und Englisch; „Kommende“ und „Vergangene“ vom Tech Lead (umkehrbar).

## Nicht in diesem Schritt

„Wer ist das?“/LinkedIn (#89), Zusagen und eigene Notiz-Bearbeitung (#90), Inhalt von „Woher du sie kennst“ (#69), Sprung zur Nachricht (#99).

## Acceptance Criteria

- **AC-1:** `GET /api/termine?person=<id>` liefert nur Termine mit einer wirksamen Kennung dieser Person als Teilnehmer, sortiert nach Beginn (mit `absteigend=1` umgekehrt, mit `anzahl` begrenzt); fremde Felder oder eine unbekannte Person ergeben 400 bzw. 404.
- **AC-2:** `person()` liefert für den Betreiber `zusammenfassungen` mit Text und Belegen; für Claude fehlt das Feld.
- **AC-3:** Die Seite zeigt in dieser Reihenfolge (Stand #352): Woher du sie kennst, Zusammenfassung, Akte, Unterhaltungen (3, nachladbar bis alle), Termine (kommende, vergangene), „Wer ist das?“, Merkmale, danach den bisherigen Rest.
- **AC-4:** Der Name in Unterhaltung (Kopf, Absender), Termin (Teilnehmer) und im Vorschlag „Dieselbe Person?“ ist ein Link zur Person; von Inbox und Today führt der Weg über Unterhaltung bzw. Termin dorthin.
- **AC-5:** „‹ Zurück“ der Person-Seite führt auf die Seite, von der man kam (Today, Inbox/Unterhaltung, Termin, People).
- **AC-6:** Jede Karte „Dieselbe Person?“ zeigt den Grund als Satz.
- **AC-7:** Alle sichtbaren Texte stehen im Textkatalog (de und en); Text aus Namen und Nachrichten bleibt Text.
- **AC-8:** Je ein Weg Inbox, Unterhaltung, Termin und Today zur Person und zurück ist in Chromium, Firefox und WebKit belegt, am Handy und am Rechner, Kontrast hell und dunkel ohne Befund.

## Scope

Dienst: `speicher.py` (`termine(person, anzahl, absteigend)`, `person().zusammenfassungen`), `dienst.py` (Abfrage `person`, `anzahl`, `absteigend`). Oberfläche: `app.js`, `app.css`, `texte_de.py`, `texte_en.py`. Tests: `test_termine_person.py` (Dienst), `test_oberflaeche_person_seite.py` (Browser). Doku: `docs/web-app.md`, `docs/umsetzung.md`.

## Test Plan

Zuerst rot: Dienst-Tests zu AC-1/AC-2 und Browser-Tests zu AC-3 bis AC-8 in Chromium, Firefox, WebKit (Handy und Rechner, axe hell/dunkel), mit erfundenen Daten aus `tests/beispiel.py`.

## Definition of Done

Alle Acceptance Criteria belegt, bestehende Tests grün, Doku und Issue #88 aktualisiert, PR gemergt, Arbeitsordner entfernt.
