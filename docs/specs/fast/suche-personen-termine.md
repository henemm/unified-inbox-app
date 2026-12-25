---
entity_id: suche-personen-termine
type: feature
created: 2026-12-25
updated: 2026-12-25
status: entwurf
workflow: suche-personen-termine
version: "1.0"
tags: [suche, personen, termine, dienst]
---

# Mini-Spec: Ein Suchfeld für Unterhaltungen, Personen und Termine – Teil im Dienst (Issue #92)

## Purpose

Heute findet `Speicher.suche` nur Nachrichten. Der Betreiber hat in #64 („Ja, M1“) entschieden: ein Suchfeld für alles. Dieser Teil liefert die Abfrage im Dienst: eine Anfrage gibt Nachrichten (wie bisher), Personen und Termine nach Art gegliedert zurück. Die Seite in der Web-App (`app.js`) folgt erst, wenn die Seite der Person (#88) auf main ist; #92 bleibt bis dahin offen.

## Source

- **Geändert:** `inbox/speicher.py` (neue Methode `suche_alles`), `inbox/dienst.py` (Route `/api/suche/alles`, GET und POST), `inbox/regeln.py` (Vergleichstext ohne Groß- und Kleinschreibung und Akzente), `docs/konnektor.md` oder `docs/architektur.md` (Schnittstelle).
- **Tests:** `tests/test_suche_alles.py` (erfundene Daten aus `tests/beispiel.py`).
- **Keine neue Datenbank-Stufe:** Personen und Termine werden mit den vorhandenen Tabellen gesucht (Namen, Kennungen, Merkmale, Titel, Ort, Teilnehmer). Es gibt keine neuen sichtbaren Texte, Fehler nutzen die vorhandenen Codes.

## Festlegungen

| Thema | Festlegung |
|---|---|
| Schnittstelle | `GET /api/suche/alles?q=…` (Schlüssel) und `POST /api/suche/alles` mit `q` im Inhalt (Web-App, Suchwort nie in der Adresse), wie `/api/suche`. Weitere Angaben: `anzahl` (je Art, Vorgabe 20). |
| Antwort | `{"nachrichten": {treffer, weiter}, "personen": {treffer, mehr}, "termine": {treffer, mehr}}`. `nachrichten` ist genau das Ergebnis von `Speicher.suche` (ab der ersten Seite; Blättern wie bisher über `/api/suche`). |
| Suchwort | wie bei `suche`: Wörter, alle müssen vorkommen, `regeln.suchanfrage` prüft Länge und Leere (gleiche Fehler `suche_leer`, `suche_lang`). Personen und Termine: jedes Wort muss als Wortanfang oder Teil in einem der durchsuchten Felder stehen, ohne Groß- und Kleinschreibung und ohne Akzente. |
| Personen | durchsucht Name, Kennungen (Wert und Name) und Merkmale; ohne in anderen aufgegangene Personen. Treffer: `id`, `name`, `kanaele`, `letzter` (wie `personen_liste`) und `gefunden_in` (`name`, `kennung`, `merkmal`). Sortierung: Namenstreffer zuerst, dann nach letztem Kontakt. |
| Termine | durchsucht Titel, Ort, Veranstalter und Teilnehmer (Name und Wert); abgesagte fehlen. Treffer in der Form der Termin-Liste (`termine`). Sortierung: ab jetzt nach Beginn aufsteigend, dann die vergangenen, neueste zuerst. |
| Vergessen und verborgen | Vergessene Personen gibt es nicht mehr; ihre Kennungen (`stand = vergessen`) zählen nie als Treffer, auch nicht über einen Termin. Für Claude (`fuer_claude`) fehlen Personen „Nicht für Claude“ und verborgene, ebenso Termine mit verborgenem Teilnehmer oder ausgenommenem Konto (wie in `personen` und `termine`). |
| Nur lesen | keine Änderung an Daten oder Quellen. |

## Acceptance Criteria

- **AC-1:** Ein Name findet in einer Anfrage die Person, die Nachrichten mit diesem Namen und die Termine, in denen die Person Teilnehmer ist; die Antwort ist nach `nachrichten`, `personen` und `termine` gegliedert.
- **AC-2:** Personen werden über Namen, Kennungen und Merkmale gefunden; Groß- und Kleinschreibung und Akzente spielen keine Rolle; mehrere Wörter müssen alle vorkommen; Namenstreffer stehen vor Treffern in Kennungen und Merkmalen.
- **AC-3:** Termine werden über Titel, Ort, Veranstalter und Teilnehmer gefunden; abgesagte Termine fehlen; kommende stehen vor vergangenen.
- **AC-4:** Eine vergessene Person und ihre Kennungen werden weder als Person noch über einen Termin gefunden.
- **AC-5:** Für Claude fehlen Personen „Nicht für Claude“ sowie Termine und Nachrichten, die einen verborgenen Teilnehmer oder ein ausgenommenes Konto haben; für den Betreiber bleiben sie sichtbar.
- **AC-6:** `anzahl` begrenzt jede Art einzeln; gibt es mehr Treffer, steht `mehr` auf wahr. Leeres oder zu langes Suchwort liefert dieselben Fehler wie `/api/suche`.
- **AC-7:** `GET` und `POST /api/suche/alles` sind erreichbar wie `/api/suche` (Anmeldung nötig, bei POST das Suchwort im Inhalt); eine Änderung an Daten geschieht nicht (Test: Stand der Datenbank unverändert).
- **AC-8:** Es entsteht keine neue Datenbank-Stufe; die Schnittstelle steht in der Doku.

## Scope

Dienst-Teil: Abfrage, Route, Doku, Tests. Höchstens 250 Zeilen App-Code, 5 Dateien. Nicht dabei: die Seite in `app.js` und ihre Texte (nach #88), „Suche ohne Netz“ (#58), Konnektor-Werkzeug für die Gesamtsuche.

## Test Plan

Zuerst rot, dann grün (`tests/test_suche_alles.py`, Beispielmonat und eigene erfundene Personen): ein Test je AC-1 bis AC-7 (Speicher und Route mit Anmeldung); AC-8 durch Prüfung der Stufenzahl und der Doku. Danach `pytest` im ganzen Repo.

## Definition of Done

- Alle Tests grün, Komplettlauf grün; keine neue Datenbank-Stufe.
- Schnittstelle in der Doku beschrieben; `docs/umsetzung.md` nennt den Stand (Dienst-Teil fertig, Seite wartet auf #88).
- PR gegen den neuesten main, CI grün, gemergt; #92 bleibt offen mit Kommentar zum Stand.
