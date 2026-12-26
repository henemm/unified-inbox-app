---
entity_id: buchungstermine-extern
type: feature
created: 2026-12-25
updated: 2026-12-25
status: entwurf
workflow: buchungstermine-extern
version: "1.0"
tags: [termine, meets, buchungslinks, einstellungen]
---

# Mini-Spec: Meets erkennt Termine aus Buchungslinks immer als extern (Issue #166)

## Purpose

Entscheidung des Betreibers (25.12.2026): Der Google-Kalender ist über vier Buchungslinks (Terminplaner) extern freigegeben. Termine, die so entstehen, sind der Fokus von Meets. Sie gelten **immer als extern**, auch wenn der Kalender keine Teilnehmer liefert oder nur eigene nennt, und tragen nie die Marke „Teilnehmer unbekannt“. Erkannt werden sie am Anfang des Titels; die Anfänge stehen in einer Einstellung der Instanz, nichts Instanzspezifisches im Repo. Aufbau auf dem Filter aus #93 (`termine(extern=…)`, `heute`).

## Source

- **Geändert:** `inbox/speicher.py` (Parameter `buchungstitel`, SQL-Funktion `ist_buchung`, `_EXTERN_TERMIN` und `_termin_aus`), `inbox/einstellungen.py` (`INBOX_BUCHUNGSTITEL`), `inbox/dienst.py` (Speicher bekommt die Anfänge), `inbox/texte_de.py` und `inbox/texte_en.py` (Fehlertext `fehler.buchungstitel`), `docs/betrieb.md`, `betrieb/einstellungen.beispiel`, `docs/umsetzung.md`.
- **Tests:** `tests/test_termine_buchung.py` (erfundene Daten).
- **Keine neue Datenbank-Stufe, keine Änderung der Anzeige:** die Seite liest `extern` und `teilnehmer_unbekannt` schon.

## Festlegungen

| Thema | Festlegung |
|---|---|
| Einstellung | `INBOX_BUCHUNGSTITEL`: kommagetrennte Titelanfänge der Buchungslinks (etwa `Erstgespräch:`). Leerzeichen am Rand und leere Einträge fallen weg, Schreibweise wird klein geschrieben gespeichert; leer ist erlaubt (Vorgabe, dann ändert sich nichts). Ein Eintrag über 200 Zeichen lehnt den Start mit dem Fehler `buchungstitel` ab. |
| Erkennung | Ein Termin ist ein Buchungstermin, wenn sein Titel mit einem der Anfänge beginnt (ohne Groß- und Kleinschreibung, nur am Anfang, nicht mittendrin). |
| Wirkung | Ein einmaliger Buchungstermin hat `extern` wahr und `teilnehmer_unbekannt` falsch, egal welche Beteiligten der Kalender nennt, und kommt mit `extern=True` in `termine` und in `heute`. |
| Serien | Eine Serie (`folge` nicht leer) bleibt ausgeschlossen, auch mit passendem Titel. |
| Sonst | Alle übrigen Regeln aus #93 gelten unverändert (Reihenfolge, Grenzen, `fuer_claude`, Schnittstelle). Seite der Person und Suche zeigen weiter alle Termine. |
| Nur lesen | keine Änderung an Daten oder Quellen. |
| Echte Anfänge | Die vier echten Titelanfänge der Instanz ermittelt Claude lesend aus den Terminen und trägt sie am Server in die Einstellungen der Instanz ein (nie ins Repo); danach Neustart des Dienstes. |

## Acceptance Criteria

- **AC-1:** Given Anfang `Erstgespräch:` und ein Termin „Erstgespräch:… (Kim)“ ohne Teilnehmer und Veranstalter / When `termine(extern=True)` liest / Then steht er in der Liste mit `extern` wahr und `teilnehmer_unbekannt` falsch.
- **AC-2:** Given derselbe Titel, aber Veranstalter und Teilnehmer sind nur eigene Kennungen / When `termine(extern=True)` liest / Then steht er in der Liste und ist `extern`.
- **AC-3:** Given Anfang `Erstgespräch:` / When Termine „ERSTGESPRÄCH:… (Kim)“ (Großschreibung) und „Gespräch, Erstgespräch: Kim“ (nur eigene Beteiligte, Anfang nicht am Titelbeginn) vorliegen / Then erscheint nur der erste in `termine(extern=True)`.
- **AC-4:** Given zwei Anfänge `Erstgespräch:`, `Kennenlernen:` / When Termine mit beiden Anfängen und nur eigenen Beteiligten vorliegen / Then erscheinen beide; ohne Einstellung erscheint keiner und `extern` bleibt falsch.
- **AC-5:** Given ein Termin mit passendem Titel und gesetzter `folge` (Serie) / When `termine(extern=True)` liest / Then fehlt er.
- **AC-6:** Given `INBOX_BUCHUNGSTITEL=" Erstgespräch: , Kennenlernen: ,, "` / When die Einstellungen geladen werden / Then ist `buchungstitel` `("erstgespräch:", "kennenlernen:")`; ohne Angabe leer; ein Eintrag mit 201 Zeichen bricht mit `buchungstitel` ab.
- **AC-7:** Given Einstellungen mit `buchungstitel=("Erstgespräch:",)` / When der Dienst gebaut wird / Then bekommt der Speicher diese Anfänge.
- **AC-8:** Given ein Buchungstermin von heute / When `heute` liest / Then steht er unter `termine.heute` mit `teilnehmer_unbekannt` falsch (gleicher Filter wie `termine`).
- **AC-9:** Given ein ausgenommenes Konto / When `termine(extern=True, fuer_claude=True)` liest / Then bleibt die Ausnahmeregel wirksam, auch für Buchungstermine.
- **AC-10 (nachgelagert):** (erst nach dem Ausliefern belegbar) Given die echten Titelanfänge sind in den Einstellungen der Instanz eingetragen und der Dienst neu gestartet / When der laufende Dienst die Termine mit `extern=1` liefert / Then erscheinen die Buchungstermine als extern ohne Marke „Teilnehmer unbekannt“; Beleg nur als Zahlen im Issue (Beleg per `workflow.py nachweis`).

## Scope

Dienst-Teil allein; höchstens 5 App-Dateien (ohne Texte, Doku, Vorlage) und rund 60 Zeilen App-Code. Vor dem PR den neuesten Hauptstand holen (gemeinsame Teile mit #93/#90/#91).

## Test Plan

Zuerst rot, dann grün (`tests/test_termine_buchung.py`, erfundene Personen und Titel): je ein Test für AC-1 bis AC-9 (AC-10 per Beleg im laufenden Dienst); AC-8 und AC-9 ergänzen in derselben Datei. Danach `pytest` komplett.

## Definition of Done

- Alle Tests grün, Komplettlauf grün; keine neue Datenbank-Stufe.
- Einstellung in `docs/betrieb.md` und der Vorlage; `docs/umsetzung.md` nennt den Stand.
- Echte Anfänge am Server eingetragen, Dienst neu gestartet, AC-10 im laufenden Dienst belegt (nur Zahlen im Issue).
- PR gegen den neuesten main, CI grün; #166 schließt erst nach Ausliefern und Beleg im laufenden Dienst.
