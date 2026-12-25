# Mini-Spec: Handgriff Wichtig im Eingang (#207)

Teil 3 von #193, Epic #168. Entwurf und Texte: Kommentare in #193; Betreiber-Entscheidung 25.12.2026: Eine als wichtig markierte Person steht mit grüner Kante und der Marke „wichtig“ ganz oben in ihrem Bereich, auch bei künftigen Nachrichten (Variante a; verworfen: nur Marke bei gleichbleibender Zeitfolge). Später (#206) ist nicht dabei; nichts wird automatisch umsortiert, ausgeblendet oder beantwortet.

## Acceptance Criteria
- **AC-1:** Given eine Unterhaltung mit einem Gegenüber / When der Handgriff art "wichtig" über POST /api/unterhaltungen/{id}/handgriff ausgeführt wird / Then entsteht genau ein Protokolleintrag mit wirkung 1, solange der Absender noch keinen geltenden (nicht zurückgenommenen) Eintrag "wichtig" hat; sonst entsteht kein neuer Eintrag und der geltende wird zurückgegeben; eine Unterhaltung ohne Gegenüber wird mit handgriff_ohne_absender abgelehnt.
- **AC-2:** Given ein Handgriff "wichtig" / When er über POST /api/handgriffe/{id}/zurueck zurückgenommen wird / Then gilt der Absender nicht mehr als wichtig (Eintrag bleibt als zurückgenommen stehen), und eine zweite Rücknahme wird mit handgriff_zurueck abgelehnt.
- **AC-3:** Given ein geltender Eintrag "wichtig" zu einem Absender / When eine Unterhaltung dieses Absenders (auch eine neue oder künftige) abgerufen wird / Then trägt sie in Eingang und Bereichen das Feld wichtig = wahr; das Feld erscheint nie in dem, was Claude über den Konnektor sieht.
- **AC-4:** Given Bereiche mit wichtigen und anderen Unterhaltungen / When bereiche() sie liefert / Then stehen wichtige Unterhaltungen in jedem Bereich zuerst (untereinander nach Zeit, neueste zuerst), die übrigen unverändert danach; auch eine ältere wichtige Unterhaltung steht vor einer neueren anderen.
- **AC-5:** Given die Leiste einer Unterhaltung mit Gegenüber / When sie geöffnet wird / Then zeigt sie die Handgriffe in der Reihenfolge "Erledigt", "Wichtig", "Nicht persönlich" bzw. "Doch persönlich"; "Wichtig" ruft den Handgriff-Weg mit art wichtig auf und zeigt den Hinweis "Wichtig · <Name> steht künftig oben" mit "Rückgängig" (8 Sekunden wie bei Erledigt); ist die Person schon wichtig, zeigt die Leiste stattdessen "Nicht mehr wichtig", das über Rückgängig des geltenden Eintrags wirkt.
- **AC-6:** Given die Eingangs-Seite auf dem Rechner / When die Taste W gedrückt wird (nicht in Eingabefeldern) / Then bedeutet sie Wichtig auf die markierte Zeile bzw. offene Unterhaltung, die Hilfe "Tasten im Eingang" nennt sie, S tut weiterhin nichts.
- **AC-7:** Given eine wichtige Unterhaltung in der Liste / When die Zeile gezeigt wird / Then trägt sie die Marke "wichtig" und eine grüne Kante (App-Farbe, auch dunkel lesbar, Bedeutung nicht nur über Farbe), und nach dem Handgriff springt sie ohne Neuladen nach oben bzw. nach Rückgängig an ihren Platz zurück.
- **AC-8:** Given ein fehlgeschlagener Aufruf (Netz, 4xx) / When Wichtig ausgeführt wird / Then bleibt die Zeile unverändert, die Fehlermeldung aus dem Textkatalog erscheint am Ort und es entsteht kein Hinweis mit Rückgängig.
- **AC-9:** Given alle neuen sichtbaren Texte / When die Seite sie zeigt / Then stammen sie aus dem Textkatalog in Deutsch und Englisch, und Bedienung per Tastatur ist ohne Maus möglich.
- **AC-10:** Given Tests mit erfundenen Daten / When sie laufen / Then belegen Speicher-, Dienst- und Browser-Tests (Rechner- und Handybreite) AC-1 bis AC-9, darunter je ein Test für die Texte in Deutsch und Englisch und für die Bedienung per Tastatur (Taste W, Fokus auf Knöpfen), und die bestehenden Tests (auch tests/test_handgriffe.py mit art "wichtig", das bisher nur festhält) bleiben grün bzw. sind angepasst.

## Was darf sich nicht ändern
- Reihenfolge und Inhalt der Bereiche ohne wichtige Unterhaltungen bleiben wie bisher; Erledigt, Nicht persönlich, Doch persönlich und Rückgängig wirken wie bisher.
- Nur lesen an den Quellen; keine neue Tabelle, nur Auswertung des Protokolls (#192); Nachrichtentext steht nie im Protokoll; das Protokoll bleibt für Claude unsichtbar.
- Keine neuen Abhängigkeiten.

## Manuelle Test-Schritte
1. Entfällt: Tests in tests/test_handgriffe.py und den Browser-Tests der Oberfläche beweisen es mit erfundenen Daten.

## Inline-Test (wird während Implementierung geschrieben)
- [ ] Speicher: wichtig, Rücknahme, künftige Nachricht, Sortierung
- [ ] Browser: Leiste, Taste W, Marke und Kante, Rückgängig, Fehlerfall

## Scope
inbox/speicher.py (handgriff, _unterhaltung_aus, bereiche), inbox/oberflaeche/app.js und app.css, Textkatalog de/en, Tests. Vor der Änderung origin/main einarbeiten (parallel #206, #170, #175 in app.js/speicher.py).

## Definition of Done
Alle Tests grün (ganze Reihe), Durchlauf als Nutzer mit hellen Bildern im Issue, PR gemergt, Issue #207 geschlossen.

## Test Plan
Tests zuerst rot, dann grün; danach die ganze Testreihe.

## Klarstellungen
- F002 (Tech Lead, 25.12.2026): wichtig haengt wie alle Handgriffe am Absender der letzten eingehenden Nachricht der Unterhaltung (bestehendes Absender-Modell). Schreibt in einer Gruppe ein anderer, gilt die Zeile fuer diesen. Gruppen-Sonderregeln gehoeren nicht in dieses Paket.
