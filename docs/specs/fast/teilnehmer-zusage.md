---
entity_id: teilnehmer-zusage
type: feature
created: 2026-12-24
updated: 2026-12-24
status: entwurf
workflow: teilnehmer-zusage
version: "1.0"
tags: [kalender, termine, teilnehmer, datenbank]
---

# Mini-Spec: Kalender – Zusage der Teilnehmer speichern (Issue #111)

## Purpose

Kalender liefern zu jedem Teilnehmer eines Termins die Zusage mit (`PARTSTAT` am `ATTENDEE`; der Google-Weg setzt sie schon, #106). Bisher verwirft das Einlesen sie. Künftig wird sie je Teilnehmer gespeichert, bei jedem Abruf mit dem Kalender abgeglichen und mit den Termindaten geliefert, für alle Kalender-Arten gleich.

## Source

- **Geändert:** `inbox/kalender.py` (`_person`/`_teilnehmer`: Zusage aus `PARTSTAT`), `inbox/speicher.py` (Datenbank-Stufe 16, `termin_aufnehmen` speichert und vergleicht die Zusage, `_termin_aus` liefert sie), `docs/datenmodell.md`, `docs/umsetzung.md`.
- **Tests:** `tests/test_kalender.py`, `tests/test_herkunft.py`, `tests/test_google_kalender.py`, nur erfundene Daten.

## Festlegungen

| Thema | Festlegung |
|---|---|
| Werte | `zusage` je Teilnehmer: `zugesagt` (ACCEPTED), `abgesagt` (DECLINED), `vielleicht` (TENTATIVE), `offen` (NEEDS-ACTION); `null` = unbekannt. Groß-/Kleinschreibung von `PARTSTAT` egal. |
| Unbekannt | Fehlt `PARTSTAT` oder hat es einen anderen Wert (etwa DELEGATED), gilt die Zusage als unbekannt (`null`), nicht als `offen`: viele Kalender lassen die Angabe weg. |
| Einlesen | `kalender.termine_lesen` liefert je Teilnehmer `{art, wert, name, zusage}`. Bei doppelter Adresse gilt wie bisher der erste Eintrag, samt dessen Zusage. Veranstalter bekommt keine Zusage. |
| Ablage | Datenbank-Stufe 16: Spalte `teilnehmer.zusage` (TEXT, NULL oder einer der vier Werte, per CHECK abgesichert). Bestehende Zeilen bleiben unverändert mit NULL; der nächste Abruf füllt sie. |
| Abgleich | `termin_aufnehmen` nimmt `zusage` in den Teilnehmer-Angaben an (unbekannter Wert → Fehler `eingabe`). Ändert sich nur eine Zusage, ist der Termin `geaendert` (Zeitpunkt `geaendert` wird neu gesetzt); gleiche Zusagen ergeben `unveraendert`. |
| Einladungs-Teilnehmer | Teilnehmer aus Einladungs-Mails (`quelle` `einladung`) haben die Zusage `null`. Steht dieselbe Person auch im Kalender, wird ihre Zeile wie bisher zu `kalender` und trägt die Zusage des Kalenders. |
| Lesen | `termine` und `termin` liefern je Teilnehmer zusätzlich `zusage` (Wert oder `null`); alle anderen Felder bleiben gleich. |
| Nicht dabei | Anzeige in der Web-App (kommt mit den Seiten #88, #93 und eigenem Entwurf) und in den Texten des Konnektors. Keine neuen sichtbaren Texte. |

## Acceptance Criteria

- **AC-1:** Given ein Kalendertext mit Teilnehmern mit PARTSTAT ACCEPTED, DECLINED, TENTATIVE und NEEDS-ACTION (auch klein geschrieben) / When `kalender.termine_lesen` ihn liest / Then trägt jeder Teilnehmer die Zusage `zugesagt`, `abgesagt`, `vielleicht` bzw. `offen`.
- **AC-2:** Given ein Teilnehmer ohne PARTSTAT oder mit einem anderen Wert (etwa DELEGATED) / When der Kalendertext gelesen wird / Then ist seine Zusage `null` (unbekannt) und der Teilnehmer bleibt sonst unverändert erhalten.
- **AC-3:** Given ein neu abgerufener Termin mit Zusagen / When er gespeichert und danach mit `termine` oder `termin` gelesen wird / Then liefert jeder Teilnehmer seine Zusage, Teilnehmer ohne Angabe liefern `null`.
- **AC-4:** Given ein gespeicherter Termin / When derselbe Termin erneut abgerufen wird und sich nur die Zusage eines Teilnehmers geändert hat / Then lautet das Ergebnis `geaendert` und gelesen wird die neue Zusage; ist alles gleich geblieben, lautet es `unveraendert`.
- **AC-5:** Given ein Termin mit einem Teilnehmer aus einer Einladungs-Mail / When der Kalender den Termin ohne diesen Teilnehmer liefert / Then bleibt dieser Teilnehmer mit Zusage `null` erhalten; liefert der Kalender ihn mit Zusage, trägt er diese Zusage.
- **AC-6:** Given eine Datenbank mit Stufe 15 und gespeicherten Teilnehmern / When der Dienst auf Stufe 16 hochstuft / Then bleiben alle Teilnehmer erhalten mit Zusage `null`, und ein ungültiger Wert lässt sich nicht speichern (`termin_aufnehmen` lehnt mit `eingabe` ab).
- **AC-7:** Given ein Termin aus dem dienstlichen Google-Kalender (#106) mit `responseStatus` je Teilnehmer / When er abgerufen wird / Then steht die Zusage gespeichert und gelesen beim jeweiligen Teilnehmer.

## Was darf sich nicht ändern

- Alle bisherigen Felder der Termine und Teilnehmer, die Regeln zu Räumen, Geräten und Kalender-Adressen, die Obergrenzen und das Verhalten der Einladungs-Teilnehmer bleiben gleich.
- Keine Veränderung an den Quellen (nur Lesen), keine neuen Abhängigkeiten, keine neuen sichtbaren Texte.

## Test Plan

Unit-Tests mit erfundenen Daten: Einlesen in `tests/test_kalender.py` (AC-1, AC-2), Speichern, Abgleich und Lesen (AC-3, AC-4, AC-6), Einladungs-Teilnehmer in `tests/test_herkunft.py` (AC-5), Google-Weg in `tests/test_google_kalender.py` (AC-7). Stufenwechsel mit einer Datenbank auf der Stufe vor der neuen (Muster der bestehenden Stufen-Tests; der Test sucht die Stufe mit der neuen Spalte, statt eine feste Nummer zu nennen). Kein UI in diesem Paket.

## Scope

Etwa 40 Zeilen App-Code in 2 Code-Dateien plus Doku. Nicht dabei: Anzeige in Web-App und Konnektor, Zusage des Betreibers selbst als eigene Angabe, Zusagen aus Einladungs-Mails auswerten.

## Implementation Details

- **Stufennummer:** Seit der Freigabe ist Stufe 16 durch das Ausgangs-Protokoll (#117) belegt. Die neue Spalte kommt darum in **Stufe 17**; „Stufe 16“ in Source und Festlegungen und „Stufe 15 → 16“ in AC-6 meinen die neue Stufe bzw. die bisher letzte Stufe davor. Inhaltlich ändert sich nichts.
- **Veranstalter (Klarstellung aus dem Adversary-Dialog):** „Veranstalter bekommt keine Zusage“ meint das Feld `veranstalter`. Steht der Veranstalter zusätzlich als `ATTENDEE` im Kalendertext, trägt diese Teilnehmer-Zeile ihre Zusage wie jeder andere Teilnehmer.

## Definition of Done

Alle Tests grün (neue und bestehende), Doku nachgeführt, Issue #111 aktualisiert.
