---
entity_id: ueberblick-ablegen
type: feature
created: 2026-12-24
updated: 2026-12-24
status: entwurf
workflow: ueberblick-ablegen
version: "1.0"
tags: [ueberblick, konnektor, belege]
---

# Überblick ablegen und lesen mit Belegpflicht (Issue #84, Paket 8b)

## Purpose

Claude legt den Tagesüberblick über den Konnektor ab und liest ihn wieder. Jede Aussage nennt die Nachrichten, auf die sie sich stützt; ohne Beleg lehnt der Dienst ab. Was die Person von Claude ausgenommen hat („Nicht für Claude“), erscheint nur als Anzahl.

## Source

- **Geändert:** `inbox/speicher.py` (neue Schema-Stufe, `ueberblick_setzen`, `ueberblick`), `inbox/konnektor.py` (zwei Werkzeuge), `inbox/texte_de.py`, `inbox/texte_en.py`, `tests/test_speicher.py`, `tests/test_konnektor.py`, `docs/umsetzung.md`.
- Vorbild: `Speicher.einordnung_setzen` / `einordnungen` (Belegprüfung, Ausnahmen für Claude). Der Überblick liegt als Einordnung der Art `ueberblick` (Tag im Feld `wert`); die Aussagen sind eigene Zeilen mit eigenen Belegen.

## Festlegungen

| Thema | Festlegung |
|---|---|
| Form | Ein Überblick gehört zu einem Tag (`JJJJ-MM-TT`) und besteht aus 1 bis 30 Aussagen. Jede Aussage hat Text (höchstens 500 Zeichen), 1 bis 20 Belege (Nummern von Nachrichten, die Claude sehen darf) und einen optionalen Abschnitt (höchstens 80 Zeichen). Ohne Abschnitt steht die Aussage lose; so tragen gegliederte und kurze Form (#84 offen beim PO) dasselbe Schema. |
| Schreiben | `ueberblick_schreiben(tag, aussagen)`: gilt sofort und ersetzt den früheren Überblick von Claude für denselben Tag. Eine Aussage ohne Beleg, mit unbekanntem oder ausgenommenem Beleg lehnt den ganzen Überblick ab, nichts wird gespeichert. |
| Lesen | `ueberblick_lesen(tag)`; ohne Tag der neueste. Reihenfolge der Aussagen wie geschrieben, Abschnitte in der Reihenfolge ihres ersten Auftretens. Jede Aussage zeigt ihre Belege. |
| Ausnahmen | Ist ein Beleg einer Aussage nachträglich ausgenommen (Konto, Unterhaltung, Person oder Gruppe), fehlt die ganze Aussage beim Lesen für Claude; sie zählt nur in der Anzahl „n Aussagen fehlen wegen Ausnahmen“. Ein Abschnitt ohne sichtbare Aussage erscheint nicht. |
| Fremder Inhalt | Aussagetexte stehen beim Lesen zwischen den Marken für fremden Inhalt (sie können aus Nachrichten stammen). |
| Verlauf | Setzen und Ersetzen werden im Verlauf vermerkt wie bei Einordnungen. |
| Schema | Neue Stufe: Tabellen `ueberblick_aussagen` und `ueberblick_belege`. Zahl der Stufe = nächste freie zum Zeitpunkt des Zusammenführens (#71 baut parallel an Zusagen); vor dem Zusammenführen wird auf `main` gebracht. |

## Scope

Speicher und Konnektor, keine Seiten (Anzeige, Mitteilung und zeitgesteuerte Sitzung sind spätere Pakete). Höchstens 250 Zeilen App-Code.

**Nicht dabei:** Seite „Heute“, Mitteilung aufs Handy, zeitgesteuerter Lauf, die endgültige Form des Überblicks (der Betreiber entscheidet).

## Acceptance Criteria

- **AC-1:** Ein Überblick mit zwei Abschnitten und einer losen Aussage, jede mit Belegen, wird abgelegt und über `ueberblick_lesen` wieder mit denselben Aussagen, Abschnitten und Belegen geliefert.
- **AC-2:** Ein Überblick, in dem eine Aussage keinen Beleg hat, wird abgelehnt (`beleg_fehlt`); ebenso bei unbekannter oder ausgenommener Nachricht als Beleg (`beleg_unbekannt`); danach steht nichts davon im Speicher, auch nicht die belegten Aussagen.
- **AC-3:** Wird ein Konto, eine Unterhaltung oder eine Person nach dem Ablegen ausgenommen, fehlt die betroffene Aussage beim Lesen für Claude; die Antwort nennt nur die Anzahl der fehlenden Aussagen, und kein Text, keine Nummer und kein Abschnittsname daraus steht in der Antwort.
- **AC-4:** Ein zweiter Überblick für denselben Tag ersetzt den ersten; Überblicke anderer Tage bleiben; ohne Angabe liefert das Lesen den neuesten Tag, ohne vorhandenen Überblick eine verständliche Meldung.
- **AC-5:** Eingaben werden geprüft: Tag keine echte Datumsangabe, keine oder mehr als 30 Aussagen, zu langer Text oder Abschnitt, mehr als 20 Belege, leerer Text lehnen den Überblick ab (`eingabe`).
- **AC-6:** Die zwei Werkzeuge stehen in `tools/list` mit Beschreibung in Deutsch und Englisch; Aussagetexte stehen beim Lesen zwischen den Marken für fremden Inhalt.
- **AC-7:** Eine bestehende Datenbank wird beim Start ohne Verlust auf die neue Schema-Stufe gehoben.

## Test Plan

Tests im Speicher (`tests/test_speicher.py`) und über das Protokoll (`tests/test_konnektor.py`) mit ausschließlich erfundenen Daten, lokal und ohne Netz: je Kriterium mindestens ein Test, zuerst rot. Danach die vollständige Testreihe.

## Definition of Done

- Alle Kriterien AC-1 bis AC-7 durch Tests belegt; die vollständige Testreihe lokal grün.
- Auf `main` gebracht, nächste freie Schema-Stufe genommen, Tests danach noch grün.
- `docs/umsetzung.md` nennt den Stand von Paket 8b.
