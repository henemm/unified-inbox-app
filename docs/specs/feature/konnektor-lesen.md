---
entity_id: konnektor-lesen
type: feature
created: 2026-12-23
updated: 2026-12-23
status: entwurf
workflow: konnektor-lesen
version: "1.0"
tags: [konnektor, mcp, lesen, sicherheit]
---

# Konnektor für Claude: übrige Lese-Werkzeuge (Issue #52, Paket 5b, Teil von #6)

## Purpose

Der Konnektor aus #51 bekommt die sechs übrigen Lese-Werkzeuge, damit Claude eine einzelne Nachricht vollständig lesen, über alle Kanäle suchen, Personen finden und ansehen, Offenes überblicken und Termine eines Zeitraums nachsehen kann. Wie bisher bleibt Ausgenommenes („Nicht für Claude“) in jedem Werkzeug unsichtbar, auch in Treffern, Zählungen und Namen; fremde Inhalte kommen abgegrenzt an.

## Source

- Issue #6 (Epic), #52 (Teil 6b)
- Die Beschreibungen der Werkzeuge wurden vorab als Entwurf vom Betreiber freigegeben
- Bestand aus #51: `docs/specs/feature/konnektor-grundgeruest.md`, `inbox/konnektor.py`

## Festlegungen

- **Gleiche Mechanik wie in #51**: jedes Werkzeug ist ein Eintrag in `WERKZEUGE` (Beschreibungsschlüssel im Textkatalog, flaches Eingabeschema, Funktion) und ruft nur `Speicher`-Methoden mit `fuer_claude=True`. Fehler, Leseprotokoll (nur Nummern, auch für Suchtreffer ohne Suchwort), Marken und Abgrenzung bleiben unverändert und werden wiederverwendet.
- **`nachricht_lesen(nachricht)`**: eine Nachricht vollständig (nicht gekürzt) mit Konto, Zeit, Richtung, Absender, Empfängern, Namen der Anhänge; Text zwischen den Marken, Betreff darin. Neu im Speicher: `nachricht(nachricht_id, fuer_claude=False)`; für Claude meldet sich eine Nachricht aus ausgenommener Unterhaltung, ausgenommenem Konto oder ausgenommener Person wie eine unbekannte (`unbekannt`).
- **`suchen(text, weiter)`**: ruft `suche` (20 Treffer je Seite, `weiter` blättert). Jeder Treffer: Nachricht, Unterhaltung, Konto, Absender, Zeit, Auszug zwischen den Marken (Betreff darin). Ein leerer Suchtext ergibt den Fehler `suche_leer` aus dem Katalog.
- **`personen_suchen(text)`**: sucht in `personen(fuer_claude=True)` nach Namen (ohne Beachtung von Groß- und Kleinschreibung, Akzenten und Wortreihenfolge über `namensschluessel`, sonst Teilstring) und nach Kennungen (Mailadresse, Nummer, LinkedIn-Profil als Teilstring). Höchstens 25 Personen, nach Namen geordnet; je Person Nummer, Name, Merkmale, Kanäle der Kennungen. Kein Treffer: „leer“, ohne Hinweis, ob etwas ausgenommen ist.
- **`person_lesen(person)`**: eine Person aus `person(..., fuer_claude=True)`: Name, Kennungen, Notiz (steht zwischen den Marken, weil sie auch übernommene Angaben enthalten kann), Merkmale, Kontakt (erster, letzter, Kanäle, Zahl Unterhaltungen), Offenes (Zahlen), Zahl offener Vorschläge. Die Zahlen rechnet der Speicher ohne Ausgenommenes. Eine ausgenommene Person meldet sich wie eine unbekannte. „Was Claude früher eingeordnet hat“ kommt mit #53.
- **`offenes_lesen(wer, person, weiter)`**: `wer` ist `wartet_auf_mich` (Standard) oder `ich_warte`; ruft die gleichnamigen Speicher-Methoden, blättert wie `eingang_lesen`, Ausgabe wie dort (Kopfzeile der Unterhaltung, letzte Nachricht zwischen den Marken). Offene Zusagen kommen mit #53 dazu.
- **`termine_lesen(von, bis)`**: ruft `termine` (Tage als JJJJ-MM-TT, beide eingeschlossen; ohne Angabe ab heute 14 Tage); je Termin Nummer, Konto, Beginn, Ende, Ort und Teilnehmer mit Namen; je Teilnehmer, ob schon Kontakt besteht (Person bekannt und mindestens eine Unterhaltung mit ihr). Titel und Ort sind fremd und stehen zwischen den Marken. Höchstens 50 Termine je Aufruf.
- **Eingabeschema**: bekannte Typen `string`, `integer`, `boolean`; Pflichtangaben erzwungen; Prüfung wie in #51 (`_eingaben`).
- **Texte**: Beschreibungen der sechs Werkzeuge nach dem Entwurf, neue Fehler- und Kopftexte in `texte_de.py` und `texte_en.py`.

## Scope

### In diesem Teil

Sechs Lese-Werkzeuge, `speicher.nachricht`, Texte Deutsch und Englisch, Tests.

### Nicht in diesem Teil

Einordnen und Zusagen (#53), öffentliche Anmeldung (#54), Probe am Server (#55), Seiten der Web-App (#5).

## Affected Files

| Datei | Art | Änderung |
|---|---|---|
| `inbox/konnektor.py` | MODIFY | sechs Werkzeugfunktionen, Einträge in `WERKZEUGE` |
| `inbox/speicher.py` | MODIFY | `nachricht(nachricht_id, fuer_claude)` |
| `inbox/texte_de.py`, `inbox/texte_en.py` | MODIFY | Beschreibungen, Fehler, Kopftexte |
| `tests/test_konnektor.py` | MODIFY | Tests unten, nur erfundene Daten aus `tests/beispiel.py` |

Geschätzt ~200 Zeilen App-Code.

## Acceptance Criteria

- **AC-1:** `tools/list` nennt genau die neun Lese-Werkzeuge `eingang_lesen`, `unterhaltung_lesen`, `quellen_zustand`, `nachricht_lesen`, `suchen`, `personen_suchen`, `person_lesen`, `offenes_lesen`, `termine_lesen`, jedes mit Beschreibung in der Sprache der Instanz und Eingabeschema.
- **AC-2:** `nachricht_lesen` liefert eine Nachricht vollständig mit Absender, Empfängern und Anhangnamen; der Text steht zwischen den Marken, und enthält er selbst die Endmarke, kann er den Bereich nicht vorzeitig schließen.
- **AC-3:** `suchen` findet Nachrichten über alle Kanäle, liefert 20 Treffer je Seite mit `weiter`, zeigt Auszug und Betreff nur zwischen den Marken; ein leerer Suchtext gibt einen Fehler mit Katalogtext.
- **AC-4:** `personen_suchen` findet eine Person über Namen (auch bei anderer Schreibweise oder Reihenfolge), Mailadresse, Nummer oder LinkedIn-Profil; ohne Treffer kommt die Meldung „leer“.
- **AC-5:** `person_lesen` liefert Kennungen, Merkmale, Kontakt (erster und letzter, Kanäle, Zahl der Unterhaltungen) und die Zahlen zu Offenem; die Notiz und alle fremden Angaben stehen zwischen den Marken.
- **AC-6:** `offenes_lesen` liefert „wartet auf mich“ (Standard) und „ich warte“, optional für eine Person, blätternd wie `eingang_lesen`.
- **AC-7:** `termine_lesen` liefert die Termine des Zeitraums mit Ort und Teilnehmern und je Teilnehmer, ob schon Kontakt besteht; Titel und Ort stehen zwischen den Marken.
- **AC-8:** Ausgenommenes erscheint in keinem der neuen Werkzeuge: nicht als Nachricht, Suchtreffer, Person (auch nicht als Name in Kopfzeilen, Teilnehmern oder Empfängern), Termin oder Zahl; der Test läuft über die ganze Werkzeug-Tabelle, und eine ausgenommene Nachricht, Person oder Unterhaltung meldet sich wie eine unbekannte.
- **AC-9:** Jeder erfolgreiche Aufruf der neuen Werkzeuge steht im Leseprotokoll mit den gelieferten Nummern (Nachrichten, Unterhaltungen, Personen, Termine, Konten), ohne Text, Betreff, Namen oder Suchwort.
- **AC-10:** Falsche Eingaben (fehlende Pflichtangabe, falsche Art, unbekannte Angabe, ungültiger Tag) ergeben ein Ergebnis mit `isError: true` und Katalogtext in Deutsch und Englisch.

## Test Plan

Dienst-Tests mit `aiohttp`-Testclient wie in `tests/test_konnektor.py` (Zugang, JSON-RPC), Daten nur aus `tests/beispiel.py`, dazu ein Test auf `speicher.nachricht` mit und ohne `fuer_claude`. Die Prüfung „Ausgenommenes in keinem Werkzeug“ läuft über `WERKZEUGE`. Keine sichtbare Oberfläche; Nachweis „als Nutzer“: Durchlauf mit einem MCP-Client (Skript mit der Abfolge initialize, tools/list, je Werkzeug ein Aufruf) gegen einen lokal gestarteten Dienst mit Beispieldaten.

## Risiken

Namen und Zahlen aus verborgenen Konten (Befund aus Paket 3) in Kopfzeilen, Teilnehmerlisten, Treffern und Zählungen: je Werkzeug ein Test mit Ausgenommenem in jeder Rolle (Absender, Empfänger, Teilnehmer). Untergeschobene Anweisungen in Nachrichten, Betreffs, Terminen, Notizen: Abgrenzung wie in #51 (AC-2, AC-5, AC-7).

## Definition of Done

- Alle Acceptance Criteria durch Tests belegt, zuerst rot, dann grün; gesamte Testreihe grün, auch in der CI.
- Durchlauf mit MCP-Client gegen den lokal gestarteten Dienst belegt.
- `docs/konnektor.md` und `docs/umsetzung.md` auf dem neuen Stand; Ergebnis im Issue #52 und im Epic #6.
