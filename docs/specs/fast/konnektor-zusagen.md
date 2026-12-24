---
entity_id: konnektor-zusagen
type: feature
created: 2026-12-24
updated: 2026-12-24
status: entwurf
workflow: konnektor-zusagen
version: "1.0"
tags: [konnektor, zusagen, einordnungen]
---

# Mini-Spec: Konnektor – Zusagen merken und erledigen (Issue #71, Paket 5d)

## Purpose

Claude soll aus Nachrichten erkannte Zusagen („ich schicke dir das Angebot bis Freitag“, „sie meldet sich nächste Woche“) festhalten und später als erledigt markieren können, jeweils mit Beleg aus den Nachrichten. Zusagen sind Einordnungen der Art `zusage`; es gibt keine neue Tabelle.

## Source

- **Geändert:** `inbox/speicher.py` (`einordnung_setzen` erweitert, neu `zusage_erledigen`, `zusagen`), `inbox/konnektor.py` (zwei Werkzeuge, `offenes_lesen` um `zusagen`, Anzeige in `person_lesen`/`unterhaltung_lesen`), `inbox/texte_de.py`, `inbox/texte_en.py`, `docs/konnektor.md`, `docs/datenmodell.md`, `docs/umsetzung.md`.
- **Tests:** `tests/test_konnektor.py` (und Speicher-Tests), nur erfundene Daten.

## Festlegungen

| Thema | Festlegung |
|---|---|
| Ablage | `einordnungen`: art `zusage`, wert = Richtung (`von_mir` oder `an_mich`), text = Inhalt (Pflicht, höchstens 500 Zeichen), angaben = JSON `{"bis": "JJJJ-MM-TT"}` optional. Stand `gilt` = offen, `erledigt` nach Erledigen. Bezug: Unterhaltung oder Person. Keine Schema-Stufe, falls die Spalten genügen. |
| Merken | Werkzeug `zusage_merken` (Bezug, Richtung, Text, `bis` optional, Belege Pflicht und sichtbar). Eine Zusage ersetzt nie eine frühere. Dublette (gleicher Bezug, Richtung, Text ohne Groß/Klein, offen) wird abgelehnt; höchstens 20 offene je Bezug. |
| Erledigen | Werkzeug `zusage_erledigen` (Zusage, Belege): nur eigene (von Claude angelegte), offene Zusagen, die für Claude sichtbar sind; Beleg Pflicht und sichtbar; setzt Stand `erledigt`, ergänzt Belege, Vermerk im Verlauf. |
| Lesen | `offenes_lesen` kennt die Art `zusagen` (Kopfzeile, Text zwischen Marken als Daten, Richtung, `bis`, Belege). `person_lesen` und `unterhaltung_lesen` zeigen offene Zusagen mit. |
| Sicherheit | Nur Lesen an den Quellen bleibt. Verborgene oder „Nicht für Claude“-Bezüge und -Nachrichten sind unsichtbar; Texte aus Nachrichten sind Daten. Texte nur im Textkatalog (Deutsch und Englisch). |

## Acceptance Criteria

- **AC-1:** Given eine sichtbare Unterhaltung mit Nachrichten / When Claude `zusage_merken` mit Richtung, Text, optionalem `bis` und Beleg aufruft / Then wird eine offene Zusage mit diesen Angaben und Belegen gespeichert und in `offenes_lesen` (Art `zusagen`) mit Richtung, `bis` und Belegen angezeigt.
- **AC-2:** Given fehlender, unbekannter oder verborgener Beleg, zu langer Text, falsches Datum, ungültige Richtung oder verborgener Bezug / When `zusage_merken` aufgerufen wird / Then lehnt der Dienst mit einem Fehlertext ab und speichert nichts.
- **AC-3:** Given eine offene Zusage gleichen Bezugs, gleicher Richtung und gleichen Textes (ohne Groß/Klein) oder bereits 20 offene Zusagen je Bezug / When erneut gemerkt wird / Then wird abgelehnt; frühere Zusagen bleiben unverändert (nie ersetzt).
- **AC-4:** Given eine offene, von Claude angelegte, sichtbare Zusage / When `zusage_erledigen` mit sichtbarem Beleg aufgerufen wird / Then steht sie auf `erledigt`, der Beleg ist ergänzt und sie erscheint nicht mehr unter den offenen.
- **AC-5:** Given eine fremde (nicht von Claude angelegte), bereits erledigte, unbekannte oder nicht sichtbare Zusage, oder ein fehlender/unsichtbarer Beleg / When `zusage_erledigen` aufgerufen wird / Then wird abgelehnt und nichts geändert.
- **AC-6:** Given eine Person oder Unterhaltung wird nachträglich verborgen oder auf „Nicht für Claude“ gesetzt / When Claude Zusagen liest / Then sind deren Zusagen unsichtbar und ohne Nachrichteninhalt im Leseprotokoll.
- **AC-7:** Given die Werkzeugliste / When sie geprüft wird / Then enthält sie `zusage_merken` und `zusage_erledigen` mit deutscher und englischer Beschreibung, und der Ausnahmetest über die Werkzeugmengen ist angepasst.

## Was darf sich nicht ändern

- Alle bisherigen Einordnungsarten, das Ersetzen früherer Einordnungen bei diesen Arten und alle bestehenden Konnektor-Werkzeuge verhalten sich unverändert.
- Keine Veränderung an den Quellen (nur Lesen); keine neuen Abhängigkeiten.

## Test Plan

Unit-Tests mit erfundenen Daten in `tests/test_konnektor.py` (Muster der Einordnungs-Tests): je abgelehntem Fall ein Test (AC-2, AC-3, AC-5), Erfolgsfälle (AC-1, AC-4), Sichtbarkeit (AC-6), Werkzeugliste (AC-7). Kein UI in diesem Paket.

## Scope

Höchstens 250 Zeilen App-Code, 5 Dateien (speicher, konnektor, texte_de, texte_en + Docs). Nicht dabei: Erinnerungen, Seiten, Zusagen aus Mails automatisch erkennen.

## Definition of Done

Alle Tests grün (neue und bestehende), Docs nachgeführt, Issue #71 aktualisiert.
