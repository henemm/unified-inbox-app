# Mini-Spec: Protokoll der Handgriffe im Eingang (#192)

Teil von Epic #168. Nur Speicher und Dienst, keine Oberfläche, keine Regeln daraus.

## Acceptance Criteria
- **AC-1:** Given eine Unterhaltung im Eingang / When einer der sieben Handgriffe (erledigt, spaeter, nicht_persoenlich, doch_persoenlich, wichtig, original_antworten, stimmt_nicht) ausgeführt wird / Then entsteht genau ein Eintrag mit Zeit, Absender, Konto, Kanal, Betreff-Muster und der Angabe, ob geantwortet wurde.
- **AC-2:** Given ein Protokolleintrag / When er gespeichert wird / Then enthält er nie Nachrichtentext, der Betreff nur als Muster (ohne Antwort-Vorsatz, kleingeschrieben, Ziffern als #, höchstens 60 Zeichen).
- **AC-3:** Given Unterhaltungen werden geöffnet, gelesen oder aufgelistet / When keine Handgriff-Aktion erfolgt / Then entsteht kein Eintrag, und eine unbekannte Art wie "oeffnen" wird mit handgriff_art abgelehnt.
- **AC-4:** Given ein Handgriff mit Wirkung (erledigt, doch_persoenlich, nicht_persoenlich) / When er zurückgenommen wird / Then wird die Wirkung aufgehoben und der Eintrag als zurückgenommen markiert, aber nicht gelöscht; eine zweite Rücknahme wird mit handgriff_zurueck abgelehnt.
- **AC-5:** Given das bisherige Abhaken und Aufheben von Hand (unterhaltung_erledigt, absender_persoenlich) / When es benutzt wird / Then protokolliert es selbst und Rückgängig nimmt den alten Eintrag zurück, statt einen neuen anzulegen.
- **AC-6:** Given der Dienst / When POST /api/unterhaltungen/{id}/handgriff, POST /api/handgriffe/{id}/zurueck oder GET /api/handgriffe aufgerufen wird / Then rufen sie dieselben Speicher-Methoden, lehnen Falsches mit 400, Unbekanntes mit 404 und fehlende Sitzung mit 401 ab, und die Liste ist neueste zuerst mit Seitenmarke.
- **AC-7:** Given eine bestehende Datenbank der Vorstufe / When sie geöffnet wird / Then wird sie ohne Verlust auf Stufe 24 migriert und die Tabelle handgriffe ist leer; docs/datenmodell.md beschreibt sie.

## Was darf sich nicht ändern
- Erledigen, Doch persönlich und Aufheben wirken für den Betreiber wie bisher.
- Nur der Betreiber darf Handgriffe machen (nur_ich); Löschen von Unterhaltungen oder Kennungen löscht keine Einträge, setzt nur den Verweis leer.
- Nachrichtentext steht nie im Protokoll.

## Manuelle Test-Schritte
1. Entfällt: tests/test_handgriffe.py beweist es mit erfundenen Daten.

## Inline-Test (wird während Implementierung geschrieben)
- [x] tests/test_handgriffe.py (Speicher, Migration, Dienst)

## Scope
Neue Tabelle handgriffe (Schema-Stufe 24), Speicher-Methoden handgriff, handgriff_zuruecknehmen, handgriffe, regeln.betreff_muster, drei Dienst-Wege, Fehlertexte de/en, docs/datenmodell.md. Keine Oberfläche, keine Regeln.

## Definition of Done
Alle Tests grün (ganze Reihe), Migration belegt, Doku nachgezogen, PR gemergt, Issue #192 geschlossen.

## Test Plan
tests/test_handgriffe.py zuerst rot, dann grün; danach die ganze Testreihe.
