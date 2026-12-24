---
entity_id: kalender-lesen
type: feature
created: 2026-12-24
updated: 2026-12-24
status: entwurf
workflow: kalender-lesen
version: "1.0"
tags: [kalender, ical, termine]
---

# Kalendertermine aus iCal-Daten lesen (Issue #75, Paket 6a)

## Purpose

Aus Kalenderdaten im iCalendar-Format werden Termine für den Speicher. Damit gibt es Termine, an die später die Herkunft (Einladungs-Mail, #78) geknüpft werden kann.

## Source

- **Neu:** `inbox/kalender.py`, `tests/test_kalender.py`.
- **Geändert:** `inbox/speicher.py` (neue Schema-Stufe, Angabe `abgesagt`), `docs/umsetzung.md`, `docs/offene-entscheidungen.md`.
- Vorbilder: `inbox/mail.py` (`termin_kennung_lesen`), `Speicher.termin_aufnehmen`.

## Festlegungen

| Thema | Festlegung |
|---|---|
| Funktion | `termine_lesen(text, zeitzone)` → `{"termine": [...], "uebergangen": n}`; jeder Eintrag passt unverändert in `termin_aufnehmen`. Ohne Netz, ohne Datenbank, nur Standardbibliothek. |
| Kalenderinhalte | Daten fremder Herkunft: gelesen, gesäubert, gekürzt, nie als Anweisung verstanden. |
| Termin-Kennung | dieselbe Schreibweise wie `termin_kennung_lesen` in der Mail, sonst passt die Einladung später nicht zum Termin |
| Serien | Der Serien-Stamm (mit `RRULE` oder `RDATE`) wird in diesem Schritt ausgelassen (6b, #76) und nicht als übergangen gezählt. Geänderte Einzeltermine (`RECURRENCE-ID`) werden gelesen; `folge` ist ihr ursprünglicher Beginn (UTC `…Z`, ganztägig `JJJJ-MM-TT`). |
| Abgesagt | `STATUS:CANCELLED` wird mit `abgesagt` gespeichert. Der Speicher behält den Termin samt Verknüpfungen, `termine()` liefert ihn nicht. |
| Zeitzonen | `TZID` über `zoneinfo`; Zeit ohne Zone: `X-WR-TIMEZONE` des Kalenders, sonst der Parameter. Unbekannte Zone: Termin übergangen und gezählt, nie geraten. |
| Ganztägig | `VALUE=DATE`; das Ende im Kalender ist ausschließlich, gespeichert wird der letzte Tag selbst |
| Ende | `DTEND`, sonst `DURATION`, sonst wie der Beginn |
| Personen | Adresse aus `mailto:`, sonst aus dem Zusatz `EMAIL=`; Name aus `CN`. Räume, Geräte und Kalender-Adressen (`…calendar.google.com`) sind keine Personen. Ohne Adresse fällt die Person weg, der Termin bleibt. Höchstens 500 Teilnehmer. |
| Doppelte in einem Text | gleiche Kennung und Folge: die höhere `SEQUENCE` gilt, bei Gleichstand der spätere Eintrag |

## Scope

Lesen der Kalenderdaten und die Angabe `abgesagt` im Speicher. Höchstens 250 Zeilen App-Code.

**Nicht dabei:** Wiederholungsregeln und `EXDATE` (#76), Abruf und Einstellungen (#77), Verschwinden an der Quelle (#77), Zusage und Rolle der Teilnehmer, Anzeige abgesagter Termine (#81).

## Abweichungen

Vom Tech Lead entschieden (24.12.2026), umkehrbar, in `docs/offene-entscheidungen.md` vermerkt: Abgesagte Termine werden ausgeblendet, nicht gelöscht.

## Acceptance Criteria

- **AC-1:** Ein erfundener Termin mit Uhrzeit, Ort, Veranstalter und Teilnehmern steht nach Lesen und Aufnehmen mit genau diesen Angaben und UTC-Zeiten im Speicher.
- **AC-2:** Zeiten mit Zeitzone, in UTC und ohne Zone werden richtig umgerechnet, auch über die Sommerzeit; eine unbekannte Zone übergeht nur diesen Termin und zählt ihn.
- **AC-3:** Ein ganztägiger Termin über zwei Tage hat als Ende den zweiten Tag; ohne Ende gilt der Beginn, mit Dauer statt Ende wird das Ende berechnet.
- **AC-4:** Umbrochene Zeilen, maskierte Zeichen in Titel und Ort und eine Erinnerung im Termin verfälschen keine Angabe des Termins.
- **AC-5:** Die Termin-Kennung aus den Kalenderdaten ist zeichengleich mit der, die `termin_kennung_lesen` aus demselben Termin einer Einladungs-Mail gewinnt.
- **AC-6:** Zwei geänderte Einzeltermine derselben Serie stehen nebeneinander im Speicher; der Serien-Stamm wird ausgelassen und nicht als Fehler gezählt.
- **AC-7:** Ein abgesagter Termin, der schon im Speicher steht, erscheint nicht mehr in `termine()`, bleibt aber gespeichert; ohne Absage erscheint er wieder.
- **AC-8:** Räume, Kalender-Adressen und Einträge ohne gültige Adresse werden keine Teilnehmer; die Adresse aus dem Zusatz `EMAIL=` wird übernommen.
- **AC-9:** Ein Eintrag ohne Kennung oder mit kaputtem Datum wird übergangen und gezählt, alle anderen Termine werden gelesen; ein zweiter Lauf ändert nichts.

## Test Plan

`tests/test_kalender.py` mit ausschließlich erfundenen Kalenderdaten, lokal und ohne Netz: je Kriterium AC-1 bis AC-9 mindestens ein Test, zuerst rot. AC-1, AC-6, AC-7 und AC-9 laufen bis in den Speicher (`termin_aufnehmen`, `termine`). Danach die vollständige Testreihe.

## Definition of Done

- Alle Kriterien AC-1 bis AC-9 durch Tests belegt; die vollständige Testreihe ist lokal und auf GitHub grün.
- Eine bestehende Datenbank wird beim Start ohne Verlust auf die neue Schema-Stufe gehoben (Test).
- `docs/umsetzung.md` und `docs/offene-entscheidungen.md` nennen die neue Funktion und die Entscheidung zu Absagen.
