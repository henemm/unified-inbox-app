# Mini-Spec: Handgriffe im Eingang, Teil 1 (#193)

Teil von Epic #168. Web-App-Oberfläche für Erledigt, Nicht persönlich und Doch persönlich auf dem Protokoll aus #192. Später (#206) und Wichtig (#207) sind nicht dabei; das Links-Wischen kommt mit #206. Entwurf und Texte: Kommentare im Issue #193 (Betreiber-Entscheidung 25.12.2026: Wischen führt sofort aus, Rückgängig 8 Sekunden, kein Zwischenknopf).

## Acceptance Criteria
- **AC-1:** Given eine Zeile im Eingang auf Handybreite / When sie nach rechts gewischt wird / Then wird die Unterhaltung sofort über POST /api/unterhaltungen/{id}/handgriff mit art "erledigt" erledigt, die Zeile verschwindet und der Hinweis "Erledigt · <Name>" mit "Rückgängig" erscheint.
- **AC-2:** Given der Hinweis eines Handgriffs / When "Rückgängig" innerhalb von 8 Sekunden getippt wird oder die Taste Z gedrückt wird / Then ruft die Seite POST /api/handgriffe/{id}/zurueck, die Zeile kehrt zurück und der Hinweis verschwindet; nach 8 Sekunden verschwindet der Hinweis ohne Wirkung auf den Handgriff.
- **AC-3:** Given eine Unterhaltung mit einem Gegenüber / When ihre Leiste geöffnet wird / Then zeigt sie "Erledigt" und als zweiten Handgriff "Nicht persönlich", bei einem als nicht persönlich eingestuften Absender stattdessen "Doch persönlich"; beide rufen den Handgriff-Weg mit art erledigt, nicht_persoenlich bzw. doch_persoenlich auf und zeigen den Hinweis "Nicht persönlich · <Name>" bzw. den Hinweis zu Doch persönlich mit "Rückgängig".
- **AC-4:** Given die Eingangs-Seite auf dem Rechner / When die Tasten E, N, P, Z, J, K oder ? gedrückt werden (nicht in Eingabefeldern) / Then bedeuten sie Erledigt, Nicht persönlich, Doch persönlich, Rückgängig, nächste und vorige Unterhaltung und die Hilfe "Tasten im Eingang", jeweils auf die markierte Zeile bzw. offene Unterhaltung; S und W tun nichts.
- **AC-5:** Given der letzte Handgriff zu einem Absender / When ein gegenläufiger folgt (Nicht persönlich nach Doch persönlich oder umgekehrt) / Then gilt der letzte, die Oberfläche zeigt den Stand aus der Antwort des Dienstes, und beide lassen sich mit Rückgängig aufheben.
- **AC-6:** Given ein fehlgeschlagener Aufruf (Netz, 4xx) / When ein Handgriff ausgeführt wird / Then bleibt die Zeile stehen, am Ort erscheint die Fehlermeldung aus dem Textkatalog, und es entsteht kein Hinweis mit Rückgängig.
- **AC-7:** Given alle neuen sichtbaren Texte / When die Seite sie zeigt / Then stammen sie aus dem Textkatalog in Deutsch und Englisch (nie aus dem Code), und die Bedienung per Tastatur und Wischen ist ohne Maus möglich (Knöpfe mit Beschriftung, Fokus bleibt sinnvoll).
- **AC-8:** Given Browser-Tests auf Rechner- und Handybreite / When Wischen, Leiste, Tasten und Rückgängig durchgespielt werden / Then belegen sie jeden Handgriff mit erfundenen Daten, und die bestehenden Eingangs- und Unterhaltungs-Tests bleiben grün.

## Was darf sich nicht ändern
- Das bisherige "Doch persönlich" in Zeilen der gesammelten Bereiche und "Erledigt, keine Antwort nötig" wirken für den Betreiber weiter (sie laufen künftig über denselben Handgriff-Weg, Ergebnis unverändert).
- Nur lesen an den Quellen; nichts wird automatisch weggesortiert oder geantwortet.
- Keine Änderung am Dienst oder am Speicher (#192 reicht aus), keine neuen Abhängigkeiten.

## Manuelle Test-Schritte
1. Entfällt: Browser-Tests in tests/test_oberflaeche_eingang.py und tests/test_oberflaeche_unterhaltung.py beweisen es mit erfundenen Daten.

## Inline-Test (wird während Implementierung geschrieben)
- [ ] Browser-Tests Wischen, Leiste, Tasten, Rückgängig, Fehlerfall

## Scope
inbox/oberflaeche/app.js und app.css (Wischen, Leiste, Tasten, Hinweis mit Rückgängig), Textkatalog de/en, Browser-Tests. Vor der Änderung origin/main einarbeiten (parallel Antwort-Entwürfe in app.js).

## Definition of Done
Alle Tests grün (ganze Reihe), Durchlauf als Nutzer mit hellen Bildern im Issue #193, PR gemergt, Issue #193 geschlossen (Später und Wichtig bleiben in #206, #207).

## Test Plan
Browser-Tests zuerst rot, dann grün; danach die ganze Testreihe.
