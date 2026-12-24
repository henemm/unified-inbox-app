---
entity_id: terminserien
type: feature
created: 2026-12-24
updated: 2026-12-24
status: gebaut
workflow: terminserien
version: "1.0"
tags: [kalender, ical, serien, rrule]
---

# Terminserien in Einzeltermine auflösen (Issue #17, Paket 6b)

## Purpose

Ein Serien-Termin im Kalender („jeden Montag 9 Uhr“) steht dort als eine Regel. Für den Speicher werden daraus die einzelnen Termine im Rückblick-Zeitraum, auch über die Zeitumstellung. Geänderte oder abgesagte Einzeltermine ersetzen den regulären.

## Source

- **Neu:** `inbox/serien.py` (reine Rechenfunktion, nur Standardbibliothek), `tests/test_serien.py`.
- **Geändert:** `inbox/kalender.py` (`termine_lesen` bekommt den Zeitraum), `docs/umsetzung.md`, `changes/17-terminserien.md`.
- Vorbild und Vertrag: `docs/specs/fast/kalender-lesen.md` (6a).

## Festlegungen

| Thema | Festlegung |
|---|---|
| Aufruf | `termine_lesen(text, zeitzone, von=None, bis=None)`; `von`/`bis` sind Zeitpunkte mit Zone. Ohne Zeitraum bleibt es wie in 6a: Serien-Stämme werden ausgelassen. |
| Zeitraum | Ein Einzeltermin zählt, wenn er sich mit `[von, bis)` überschneidet. Ganztägige Termine zählen nach Tagen. |
| Wandzeit | Die Uhrzeit des Stamms bleibt in seiner Zone gleich; über die Zeitumstellung wandert die UTC-Zeit. Gespeichert wird UTC. Fällt eine Zeit in die Lücke der Umstellung, gilt der Versatz vor der Lücke (wie RFC 5545 und `zoneinfo`). Doppelte Uhrzeit im Herbst: die erste. |
| Dauer | wie beim Stamm (Ende − Beginn); Einzeltermine behalten Titel, Ort, Veranstalter und Teilnehmer des Stamms. |
| `folge` | ursprünglicher Beginn des Einzeltermins (UTC `…Z`, ganztägig `JJJJ-MM-TT`), derselbe Schlüssel wie bei `RECURRENCE-ID`. |
| Unterstützte Regeln | `FREQ` DAILY, WEEKLY, MONTHLY, YEARLY; `INTERVAL`, `COUNT`, `UNTIL`; `BYDAY` (bei MONTHLY/YEARLY mit Zahl, etwa `-1FR`), `BYMONTHDAY` (auch negativ), `BYMONTH`, `BYSETPOS`, `WKST`; `RDATE` (Zeitpunkte und Tage) und `EXDATE` (mehrere Zeilen, Listen, mit Zone). |
| Nicht unterstützt | Stündliche oder feinere Wiederholung, `BYWEEKNO`, `BYYEARDAY`, `BYHOUR` u. ä., `RDATE` als Zeitspanne. Der Stamm wird übergangen und gezählt, nie geraten. |
| Geänderte Einzeltermine | `RECURRENCE-ID` ersetzt den regulären Einzeltermin mit gleicher `folge`; auch wenn der geänderte Termin außerhalb des Zeitraums liegt, fällt der reguläre weg. Ein geänderter Termin mit `STATUS:CANCELLED` wird als abgesagt gespeichert. |
| Grenzen | Höchstens 1000 Einzeltermine je Serie und 100 000 Rechenschritte; darüber wird der Stamm übergangen und gezählt. |
| Bibliothek | Keine neue. `python-dateutil` kann das alles, wäre aber eine zusätzliche Abhängigkeit für Daten fremder Herkunft; die oben genannte Teilmenge deckt die gängigen Anbieter ab und braucht nur `datetime`, `calendar` und `zoneinfo`. Kippt sich das (etwa durch häufig gemeldete nicht unterstützte Regeln), ist `dateutil.rrule` der Ersatz hinter derselben Funktion. |

## Scope

Auflösen im Text eines Kalenders. Höchstens 250 Zeilen App-Code.

**Nicht dabei:** Abruf aus den Kalendern und Wahl des Zeitraums (#18), Zusage und Rolle der Teilnehmer, Anzeige (#22).

## Acceptance Criteria

- **AC-1:** Eine wöchentliche Serie (Mo 09:00, Berlin) ergibt im Zeitraum die richtigen Einzeltermine; nach der Umstellung auf Sommerzeit liegt der Beginn eine Stunde früher in UTC, die Uhrzeit vor Ort bleibt gleich.
- **AC-2:** `COUNT`, `UNTIL` (UTC, Tag und mit Zone), `INTERVAL` begrenzen die Serie richtig; Beginn im Stamm zählt mit.
- **AC-3:** `EXDATE` (mehrere Zeilen, Liste, mit und ohne Zone, auch für ganztägige) nimmt genau diese Einzeltermine heraus; `RDATE` fügt welche hinzu.
- **AC-4:** Ein geänderter Einzeltermin (`RECURRENCE-ID`) ersetzt den regulären; ein abgesagter wird als abgesagt gespeichert; der Stamm selbst bleibt mit den übrigen Terminen.
- **AC-5:** Monatlich: am Tag des Monats, `BYMONTHDAY=-1`, `BYDAY=2TU`, `-1FR`, letzter Werktag über `BYSETPOS=-1`; Tage, die es im Monat nicht gibt (31.), entfallen. Jährlich mit `BYMONTH`.
- **AC-6:** Tägliche Serie und Wochen mit mehreren Tagen (`BYDAY=MO,WE`) über die Umstellung im Frühjahr und im Herbst: Wandzeit bleibt, Lücke und Doppelstunde wie festgelegt.
- **AC-7:** Ganztägige Serien liefern Tage ohne Zeitzone-Verschiebung; mehrtägige behalten ihre Länge.
- **AC-8:** Nicht unterstützte oder kaputte Regeln, zu viele Einzeltermine und Serien ohne Zeitraum: nur dieser Stamm fällt weg (übergangen gezählt bzw. in 6a-Weise ausgelassen), alle anderen Termine werden gelesen.
- **AC-9:** Die Einzeltermine passen unverändert in `termin_aufnehmen`; ein zweiter Lauf ändert nichts, die Serie steht mit allen Einzelterminen nebeneinander im Speicher.

## Test Plan

`tests/test_serien.py` mit ausschließlich erfundenen Kalenderdaten, lokal, ohne Netz; je Kriterium mindestens ein Test, zuerst rot. AC-4 und AC-9 laufen bis in den Speicher. Danach die vollständige Testreihe.

## Definition of Done

AC-1 bis AC-9 durch Tests belegt; vollständige Testreihe lokal und auf GitHub grün; `docs/umsetzung.md` nennt 6b; Issue #17 geschlossen.
