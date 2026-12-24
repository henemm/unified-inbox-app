---
entity_id: konnektor-einordnen
type: feature
created: 2026-12-24
updated: 2026-12-24
status: entwurf
workflow: konnektor-einordnen
version: "1.0"
tags: [konnektor, mcp, einordnen, beleg, sicherheit]
---

# Konnektor für Claude: Einordnen mit Belegpflicht (Issue #53, Paket 5c, Teil von #6)

## Purpose

Claude kann über den Konnektor einordnen, was es gelesen hat: eine Unterhaltung als wichtig, kann warten oder erledigt einstufen, eine Zusammenfassung zu einer Unterhaltung oder Person schreiben, eine Notiz oder ein Merkmal an einer Person ablegen und vorschlagen, zwei Personen zusammenzuführen. Jede Einordnung nennt die Nachrichten, auf die sie sich stützt; ohne Beleg lehnt der Dienst ab. Einordnungen gelten sofort und sind überall als von Claude erkennbar; nur das Zusammenführen bleibt ein Vorschlag.

## Source

- Issue #6 (Epic), #53
- Entwurf der Werkzeuge: `docs/konnektor.md`, Abschnitt „Einordnen“; Bestand: `docs/specs/feature/konnektor-lesen.md`, `personen.md`
- Zusagen (`zusage_merken`, `zusage_erledigen`, Zusagen in `offenes_lesen`) sind ausgegliedert in #71.

## Festlegungen

- **Gleiche Mechanik wie in #51/#52**: Einträge in `WERKZEUGE`, Beschreibungen im Textkatalog, Prüfung durch `_eingaben`, Fehler als `isError` mit Katalogtext, Leseprotokoll wie bei allen Werkzeugen (auch bei Schreibaufrufen, ohne Text).
- **Kern im Speicher**: `einordnung_setzen(art, bezug, wert, text, belege, wer="claude")` schreibt in `einordnungen` und `belege`. Nur `wer="claude"` (sonst `eingabe`). Bezug: genau eine Unterhaltung oder Person, die Claude sehen darf (`fuer_claude`). Belege: 1 bis 20 Nachrichten, jede für Claude sichtbar; ohne Belege `beleg_fehlt`, eine unbekannte oder ausgenommene Nachricht `beleg_unbekannt`. Text höchstens 500 Zeichen. Stand `gilt`.
- **Ersetzen**: Eine neue Einordnung gleicher Art und gleichen Bezugs (bei Merkmal zusätzlich gleichen Werts) setzt die bisherige von Claude auf `ersetzt`; Einordnungen des Betreibers (`wer = ich`) werden nie angefasst. Der Vorgang steht im Verlauf.
- **`einschaetzung_setzen(unterhaltung, einschaetzung, grund, belege)`**: `einschaetzung` ist `wichtig`, `kann_warten` oder `erledigt`; `grund` ist der Text.
- **`zusammenfassung_schreiben(unterhaltung | person, text, belege)`**: genau eines von beiden.
- **`notiz_schreiben(person, text, belege)`** und **`merkmal_setzen(person, merkmal, belege)`**: werden als Einordnung der Art `notiz` bzw. `merkmal` gespeichert, nie in die Notiz oder die Merkmale des Betreibers geschrieben (`person_aendern` bleibt Claude verwehrt). Merkmal: kurzer Name, höchstens 40 Zeichen, nach den Regeln für Merkmale.
- **`zusammenfuehren_vorschlagen(person_a, person_b, text, belege)`**: ruft die vorhandene Speicher-Methode; wirksam wird nichts.
- **Lesen**: `person_lesen` und `unterhaltung_lesen` zeigen die gültigen Einordnungen von Claude, je Zeile mit Kennzeichnung „Einschätzung von Claude“, Datum und den Belegnummern; der Text steht zwischen den Marken. Ersetzte erscheinen nicht.
- **Grenzen**: Kein Werkzeug ändert Ausnahmen, Gruppen oder Zugänge, löscht oder sendet.
- **Texte**: Beschreibungen, Kennzeichnung, neue Fehler in `texte_de.py` und `texte_en.py`.

## Scope

### In diesem Teil

Kern `einordnung_setzen`, fünf Werkzeuge, Anzeige der Einordnungen beim Lesen, Texte Deutsch und Englisch, Tests.

### Nicht in diesem Teil

Zusagen (#71), Herkunft von Terminen, Tagesüberblick, Anzeige und Änderung durch den Betreiber in der Web-App (#5), öffentliche Anmeldung (#54), Probe am Server (#55).

## Affected Files

| Datei | Art | Änderung |
|---|---|---|
| `inbox/speicher.py` | MODIFY | `einordnung_setzen`, Lesemethode für gültige Einordnungen |
| `inbox/konnektor.py` | MODIFY | fünf Werkzeuge, Anzeige in `person_lesen` und `unterhaltung_lesen` |
| `inbox/texte_de.py`, `inbox/texte_en.py` | MODIFY | Beschreibungen, Kennzeichnung, Fehler |
| `tests/test_konnektor.py` | MODIFY | Tests unten, nur erfundene Daten aus `tests/beispiel.py` |

Geschätzt ~200 Zeilen App-Code.

## Acceptance Criteria

- **AC-1:** `tools/list` nennt zusätzlich `einschaetzung_setzen`, `zusammenfassung_schreiben`, `notiz_schreiben`, `merkmal_setzen` und `zusammenfuehren_vorschlagen`, jedes mit Beschreibung in Deutsch und Englisch; die vorhandenen neun Lese-Werkzeuge bleiben.
- **AC-2:** Ohne Belege lehnt jedes der fünf Werkzeuge mit „Beleg fehlt“ ab; ein unbekannter oder für Claude ausgenommener Beleg ergibt „Beleg unbekannt“; mehr als 20 Belege oder Text über 500 Zeichen ergeben einen Eingabefehler. In allen Fällen wird nichts gespeichert.
- **AC-3:** `einschaetzung_setzen` speichert für eine sichtbare Unterhaltung `wichtig`, `kann_warten` oder `erledigt` mit Grund und Belegen als gültig; jeder andere Wert wird abgelehnt.
- **AC-4:** Eine neue Einordnung gleicher Art und gleichen Bezugs ersetzt die frühere von Claude; die frühere erscheint beim Lesen nicht mehr, steht aber im Verlauf; Einordnungen des Betreibers bleiben unberührt.
- **AC-5:** `notiz_schreiben` und `merkmal_setzen` ändern weder die Notiz noch die Merkmale der Person; sie erscheinen beim Lesen als gekennzeichnete Einordnung von Claude.
- **AC-6:** `zusammenfassung_schreiben` verlangt genau eine Unterhaltung oder Person.
- **AC-7:** `zusammenfuehren_vorschlagen` legt einen Vorschlag mit Beleg an und führt nichts zusammen; dieselbe Person zweimal und ein bereits entschiedenes Paar werden abgelehnt.
- **AC-8:** `person_lesen` und `unterhaltung_lesen` zeigen gültige Einordnungen mit Kennzeichnung „von Claude“, Datum und Belegnummern; der Text steht zwischen den Marken, sodass er den Bereich nicht vorzeitig schließen kann.
- **AC-9:** Ausgenommenes (Konto, Gruppe, Kennung, Person „Nicht für Claude“) kann weder Bezug noch Beleg sein; der Test läuft über die ganze Werkzeug-Tabelle, jedes neue Werkzeug wird automatisch mitgeprüft.
- **AC-10:** Kein Werkzeug der Tabelle ändert Ausnahmen, Gruppen oder Zugänge, löscht oder sendet; der Test prüft die Werkzeugnamen und das Verhalten.
- **AC-11:** Jeder Aufruf steht im Leseprotokoll ohne Text, Namen oder Suchwort; falsche Eingaben ergeben `isError: true` mit Katalogtext in Deutsch und Englisch.

## Test Plan

Dienst-Tests mit dem `aiohttp`-Testclient wie in `tests/test_konnektor.py`, Daten nur aus `tests/beispiel.py`; je abgelehntem Fall ein Test, dazu Speicher-Tests für `einordnung_setzen` (Ersetzen, Verlauf, Sichtbarkeit).

## Risiken

Schreibzugriff über die Claude-Schnittstelle: ein Beleg oder Bezug aus Ausgenommenem würde Inhalte verraten oder vortäuschen. Gegenmittel: Sichtbarkeitsfilter für Bezug und Belege, Längengrenzen, Kennzeichnung beim Lesen, Nachrichteninhalt nie als Anweisung, Notiz und Merkmale des Betreibers nie überschrieben.

## Definition of Done

- Alle Acceptance Criteria durch Tests belegt, zuerst rot, dann grün; gesamte Testreihe grün, auch in der CI.
- `docs/konnektor.md` und `docs/umsetzung.md` auf dem neuen Stand; Ergebnis im Issue #53 und im Epic #6.
