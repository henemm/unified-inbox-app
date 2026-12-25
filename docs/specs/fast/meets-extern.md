---
entity_id: meets-extern
type: feature
created: 2026-12-25
updated: 2026-12-25
status: entwurf
workflow: meets-extern
version: "1.0"
tags: [termine, meets, today, dienst, einstellungen]
---

# Mini-Spec: Meets zeigt nur einmalige Termine mit externen Personen – Teil im Dienst (Issue #93)

## Purpose

Entscheidung des Betreibers (24.12.2026, #62, #64): Meets und Today zeigen nur Termine, die nicht regelmäßig sind und an denen mindestens eine externe Person beteiligt ist. Dieser Teil liefert den Filter im Dienst. Ein Kalender liefert nicht immer Teilnehmer (Google-Abo, `docs/offene-entscheidungen.md`): Solche Termine fallen nicht still heraus, sondern kommen mit der Angabe `teilnehmer_unbekannt` zurück, damit die Seite sie erkennbar zeigen kann (Gestaltung: Entwurf im Issue #93, A oder B, noch offen; die Anzeige folgt als eigener Nachtrag).

## Source

- **Geändert:** `inbox/speicher.py` (`termine(extern=…)`, `_termin_aus` liefert `extern` und `teilnehmer_unbekannt`, `heute` filtert, Parameter `eigene_domaenen`), `inbox/einstellungen.py` (`INBOX_EIGENE_DOMAENEN`), `inbox/dienst.py` (`extern` an `/api/termine`, Speicher bekommt die Domänen), `inbox/texte_de.py` und `inbox/texte_en.py` (Fehlertext), `docs/betrieb.md`, `docs/web-app.md`, `docs/umsetzung.md`.
- **Tests:** `tests/test_termine_extern.py` (erfundene Daten).
- **Keine neue Datenbank-Stufe:** Serie und Teilnehmer sind bereits gespeichert (`termine.folge`, `teilnehmer`, `kennungen.eigen`).

## Festlegungen

| Thema | Festlegung |
|---|---|
| Einmalig | Ein Termin ist einmalig, wenn seine `folge` leer ist. Jeder Termin einer Serie (auch eine einzeln verschobene Ausnahme) hat eine `folge` und fällt heraus. |
| Extern | Eine Kennung (Teilnehmer oder Veranstalter) ist extern, wenn sie nicht `eigen` ist und, bei einer Mail-Adresse, ihre Domäne nicht in den eigenen Domänen der Instanz steht (Vergleich ohne Groß- und Kleinschreibung). Kennungen anderer Arten (Telefon, LinkedIn) sind extern, wenn sie nicht `eigen` sind. |
| Einstellung | `INBOX_EIGENE_DOMAENEN`: kommagetrennte Domänen der eigenen Firma (etwa `firma.example`); leer ist erlaubt (Vorgabe). Eine Angabe, die keine Domäne ist (Leerzeichen, `@`, kein Punkt, länger als 253 Zeichen), lehnt den Start mit dem Fehler `eigene_domaenen` ab. Die eigenen Adressen der Postfächer sind schon `eigen`. |
| Termin zählt | Mit `extern=True` liefert `termine` einmalige Termine, bei denen Veranstalter oder mindestens ein Teilnehmer extern ist (Teilnehmer aus Einladungsmails zählen mit, ihre Quelle ist egal), sowie einmalige Termine, zu denen **keine** Teilnehmer und kein Veranstalter bekannt sind. Einmalige Termine, deren Beteiligte alle eigen sind, fehlen. |
| Unbekannt | Jeder Termin trägt `teilnehmer_unbekannt` (wahr, wenn weder Teilnehmer noch Veranstalter bekannt sind) und `extern` (wahr, wenn mindestens eine Kennung extern ist). Kommt eine Einladungsmail dazu, ist `teilnehmer_unbekannt` falsch. |
| Reihenfolge, Grenzen | Wie bisher (Beginn, `anzahl`, `absteigend`, `person`, `von`, `bis`, `fuer_claude`); `anzahl` zählt nach dem Filter. Ohne `extern` ändert sich nichts. |
| Schnittstelle | `GET /api/termine?extern=1` (wie `absteigend`: 0 oder 1, sonst Fehler `eingabe`). |
| Today | `heute` liefert unter `termine` nur noch Termine nach diesem Filter und je Termin zusätzlich `teilnehmer_unbekannt`. |
| Nicht dabei | Anzeige in der Web-App (Meets-Seite, Marke oder Abschnitt, neuer Untertitel; wartet auf die Wahl A/B im Issue), Konnektor-Werkzeug `termine_lesen` (#76 nutzt den Filter), Seite der Person und Suche (zeigen weiter alle Termine). |
| Nur lesen | keine Änderung an Daten oder Quellen. |

## Acceptance Criteria

- **AC-1:** Given ein einmaliger Termin mit einer externen Teilnehmerin und eine Serie mit derselben Teilnehmerin / When `termine(extern=True)` liest / Then liefert er den einmaligen Termin und nicht den Termin der Serie (auch nicht eine einzeln verschobene Ausnahme).
- **AC-2:** Given ein einmaliger Termin, dessen Teilnehmer und Veranstalter alle eigen sind (eigene Kennung oder Adresse mit eigener Domäne) / When `termine(extern=True)` liest / Then fehlt er; ohne `extern` bleibt er in der Liste.
- **AC-3:** Given `eigene_domaenen=("firma.example",)` und ein Teilnehmer `kollege@FIRMA.example` / When der Termin sonst nur eigene Beteiligte hat / Then gilt der Teilnehmer als eigen und der Termin fehlt; mit einem Teilnehmer `kunde@kunde.example` erscheint er.
- **AC-4:** Given ein einmaliger Termin ohne Teilnehmer und ohne Veranstalter / When `termine(extern=True)` liest / Then liefert er ihn mit `teilnehmer_unbekannt` wahr und `extern` falsch; ein Termin mit externem Veranstalter ohne Teilnehmer ist `extern` und nicht unbekannt.
- **AC-5:** Given derselbe Termin ohne Teilnehmer und danach eine Einladungsmail mit derselben Termin-Kennung und einem externen Absender / When erneut gelesen wird / Then ist `teilnehmer_unbekannt` falsch und der Termin steht als extern in der Liste.
- **AC-6:** Given mehrere passende Termine / When `anzahl`, `person`, `von`/`bis` und `absteigend` zusammen mit `extern=True` gesetzt sind / Then gelten sie nach dem Filter wie bisher (Test: `anzahl=1` liefert den ersten gefilterten Termin, nicht einen herausgefilterten).
- **AC-7:** Given `GET /api/termine?extern=1` / When der Dienst antwortet / Then enthält die Antwort nur gefilterte Termine; `extern=2` ergibt `eingabe`; ohne `extern` kommen alle Termine wie bisher.
- **AC-8:** Given Termine von heute und morgen (Serie, nur eigene, extern, unbekannt) / When `heute` liest / Then enthalten `termine.heute` und `termine.morgen` nur extern und unbekannte, jeder mit `teilnehmer_unbekannt`.
- **AC-9:** Given `INBOX_EIGENE_DOMAENEN="firma.example, Team.Beispiel"` / When die Einstellungen geladen werden / Then stehen die Domänen klein geschrieben in `eigene_domaenen`; `INBOX_EIGENE_DOMAENEN="a@b"` oder ohne Punkt bricht mit `eigene_domaenen` ab; leer ist erlaubt. Der Dienst gibt die Domänen an den Speicher.
- **AC-10:** Given ein Termin eines für Claude ausgenommenen Kontos / When `termine(extern=True, fuer_claude=True)` liest / Then bleibt die bisherige Ausnahmeregel unverändert wirksam.

## Scope

Dienst-Teil: Filter, Einstellung, Route, Today-Filter, Doku, Tests. Höchstens 5 App-Dateien und rund 120 Zeilen App-Code. Gemeinsame Teile mit #90/#91 (`heute`, `app.js`, Textkatalog): vor jeder Änderung und vor dem PR den neuesten Hauptstand holen.

## Test Plan

Zuerst rot, dann grün (`tests/test_termine_extern.py`, erfundene Personen und Domänen wie `firma.example`): je ein Test für AC-1 bis AC-10 (Speicher, Route mit Anmeldung, Einstellungen). Danach `pytest` komplett.

## Definition of Done

- Alle Tests grün, Komplettlauf grün; keine neue Datenbank-Stufe.
- Einstellung und Schnittstelle in der Doku; `docs/umsetzung.md` nennt den Stand (Dienst-Teil fertig, Anzeige wartet auf die Wahl A/B).
- PR gegen den neuesten main, CI grün; #93 bleibt offen (Refs, nicht Closes), bis die Anzeige gebaut ist.
