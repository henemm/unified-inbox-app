# Mini-Spec: Handgriff Später im Eingang, Oberfläche (#213)

Teil 3 von #193, Epic #168; baut auf #206 (Wiedervorlage in Speicher und Dienst) und #207 (Wichtig) auf. Entwurf und Texte: Kommentar in #193 (Variante A, Bild „Später“); Betreiber-Entscheidung 25.12.2026: Wischen führt sofort aus, Rückgängig 8 Sekunden, kein Zwischenknopf. Die Kurzfassung in der Eingangszeile ist #175 und nicht dabei. Es ändert sich nur die Oberfläche (app.js, app.css, Textkatalog); Speicher und Dienst bleiben unverändert. Alle Beispiele und Tests nutzen erfundene Daten.

## Acceptance Criteria
- **AC-1:** Given der Eingang auf dem Handy / When eine Zeile mit dem Finger nach links gewischt wird (weit genug, wie das Wischen nach rechts für Erledigt) / Then öffnet sich das Blatt „Später · <Name>“ mit den Wahlmöglichkeiten „Heute Abend 18:00“, „Morgen früh 8:00“, „Nächste Woche Montag 8:00“, „Wenn bis Freitag keine Antwort kommt“ und „Tag und Uhrzeit wählen …“; ein kurzer Weg oder ein Wischen nach rechts öffnet es nicht (nach rechts bleibt Erledigt).
- **AC-2:** Given das geöffnete Blatt / When eine der drei festen Zeiten gewählt wird / Then sendet die Oberfläche genau einen Aufruf POST /api/unterhaltungen/{id}/handgriff mit art "spaeter" und dem Zeitpunkt bis in der Ortszeit des Geräts (mit Zeitzonenangabe), das Blatt schließt, die Zeile verschwindet aus ihrem Bereich, und unten erscheint der Hinweis „Später · <Name>, <wann>“ (zum Beispiel „heute 18:00“, „morgen 8:00“, „Mo 8:00“) mit „Rückgängig“ für 8 Sekunden; es gibt keinen Zwischenknopf.
- **AC-3:** Given „Heute Abend“, wenn es schon 18:00 oder später ist / When das Blatt geöffnet wird / Then fehlt diese Wahl; „Nächste Woche“ meint immer den kommenden Montag 8:00 (nie heute), „Morgen früh“ den folgenden Tag 8:00.
- **AC-4:** Given die Wahl „Wenn bis Freitag keine Antwort kommt“ / When die letzte Nachricht der Unterhaltung ausgehend ist / Then ist sie wählbar und sendet bis auf den nächsten Freitag 8:00 (ist heute Freitag vor 8:00, dieser) mit ohne_antwort true; ist die letzte Nachricht nicht ausgehend, ist sie nicht wählbar und nennt den Grund „nur wenn du auf Antwort wartest“.
- **AC-5:** Given „Tag und Uhrzeit wählen …“ / When das Blatt die Eingabe für Tag und Uhrzeit zeigt und sie mit „Später legen“ bestätigt wird / Then gilt dieser Zeitpunkt wie eine feste Wahl; ein Zeitpunkt in der Vergangenheit, über einem Jahr voraus oder eine leere Eingabe erzeugt keinen Aufruf bzw. zeigt die Fehlermeldung aus dem Textkatalog im Blatt, und das Blatt bleibt offen.
- **AC-6:** Given ein Hinweis nach Später / When „Rückgängig“ (oder die Taste Z) gewählt wird / Then wird der Handgriff über POST /api/handgriffe/{id}/zurueck zurückgenommen und die Zeile erscheint wieder an ihrem Platz; nach 8 Sekunden verschwindet der Hinweis.
- **AC-7:** Given der Eingang auf dem Rechner / When die Taste S gedrückt wird (nicht in Eingabefeldern, nicht bei offenem Dialog) / Then öffnet sie dasselbe Blatt für die markierte Zeile bzw. die offene Unterhaltung; die Hilfe „Tasten im Eingang“ nennt „S – Später“, und das Blatt ist per Tastatur bedienbar (Fokus auf der ersten Wahl, Pfeil- bzw. Tabtaste, Eingabetaste wählt, Esc schließt ohne Aufruf und der Fokus kehrt zur Zeile zurück).
- **AC-8:** Given die Leiste einer Unterhaltung mit Gegenüber / When sie geöffnet wird / Then zeigt sie die Handgriffe in der Reihenfolge „Erledigt“, „Später“, „Wichtig“, „Nicht persönlich“ bzw. „Doch persönlich“, und „Später“ öffnet dasselbe Blatt; nach der Wahl zeigt die Seite den Hinweis mit „Rückgängig“ und den neuen Stand.
- **AC-9:** Given zurückgestellte Unterhaltungen (Abschnitt spaeter der Bereiche) / When der Eingang gezeigt wird / Then steht unter „Gesammelt“ eine Zeile „Später“ mit den Namen, der Zahl und, bei genau einer, „<Name> · <wann>“; sie öffnet den Bereich „Später“ mit einer Zeile je Unterhaltung („Später · <Name> · <wann>“, nach Zeit aufsteigend); ohne zurückgestellte Unterhaltungen gibt es die Zeile nicht, und Meldungen und Rundschreiben bleiben unverändert.
- **AC-10:** Given eine Unterhaltung mit spaeter.wieder_da true / When die Zeile gezeigt wird / Then trägt sie die Marke „wieder da“ als Wort (nicht nur Farbe), in der Liste wie in der Leiste der Unterhaltung; nach dem nächsten Handgriff an ihr ist die Marke weg.
- **AC-11:** Given ein fehlgeschlagener Aufruf (Netz, 4xx, auch handgriff_bis oder handgriff_ohne_antwort) / When eine Wahl gesendet wird / Then bleibt die Zeile unverändert, die Fehlermeldung aus dem Textkatalog erscheint am Ort (Blatt oder Zeile), und es entsteht kein Hinweis mit Rückgängig.
- **AC-12:** Given alle neuen sichtbaren Texte / When die Seite sie zeigt / Then stammen sie aus dem Textkatalog in Deutsch und Englisch (auch Wochentage und „heute“, „morgen“ in der Sprache der Seite), und hell wie dunkel sind Blatt, Zeile und Marke lesbar.
- **AC-13:** Given Browser-Tests auf Handy- und Rechnerbreite mit erfundenen Daten / When sie laufen / Then belegen sie AC-1 bis AC-12, darunter je ein Test für die Texte in Deutsch und Englisch, die Bedienung per Tastatur, den Fehlerfall und die Rückkehr einer Unterhaltung mit Marke; die bestehenden Tests (auch die zu Erledigt, Wichtig, Tasten und Bereichen) bleiben grün bzw. sind angepasst.

## Was darf sich nicht ändern
- Wischen nach rechts (Erledigt), Taste E, W, N, P, Z, J, K, ? und die Leiste mit Erledigt, Wichtig, Nicht persönlich wirken wie bisher; Reihenfolge und Inhalt der Bereiche ohne zurückgestellte Unterhaltungen bleiben gleich.
- Nur lesen an den Quellen; nichts wird automatisch zurückgestellt, ausgeblendet oder beantwortet; Zurückstellen entsteht allein durch einen Tipp oder Wisch des Betreibers. Speicher, Dienst und Protokoll bleiben unverändert; Nachrichtentext kommt nie ins Protokoll; die Marke und der Abschnitt spaeter bleiben für Claude über den Konnektor unsichtbar.
- Keine neuen Abhängigkeiten, kein Zeitgeber im Hintergrund.

## Entscheidungen (Tech Lead)
- Zeiten rechnet die Oberfläche in der Ortszeit des Geräts und sendet sie mit Zeitzonenangabe; der Dienst prüft sie (#206).
- „Wenn bis Freitag keine Antwort kommt“ meint Freitag 8:00 wie die übrigen Morgenzeiten; „Heute Abend“ entfällt ab 18:00 statt in die Vergangenheit zu zeigen.
- Das Blatt ist ein modaler Dialog wie die Tastenhilfe (Tastatur, Esc, Fokus); die Wahl im Blatt führt sofort aus.
- Kein Knopf „Zurückholen“ je Zeile: Er steht nicht im freigegebenen Entwurf (Leitstand: Folge-Issue #222, Entwurf zuerst). Ein Versehen geht nicht verloren, die Unterhaltung kommt zum gewählten Zeitpunkt zurück.

## Manuelle Test-Schritte
1. Entfällt: Browser-Tests (Handy- und Rechnerbreite) und der Durchlauf als Nutzer mit hellen Bildern im Issue belegen es.

## Inline-Test (wird während Implementierung geschrieben)
- [ ] Browser: Wischen links, Blatt, feste Zeiten, Freitag mit und ohne Antwort, freie Zeit, Hinweis und Rückgängig
- [ ] Browser: Taste S, Esc, Hilfe, Leiste, Zeile unter „Gesammelt“, Marke „wieder da“, Fehlerfall, Texte de/en

## Scope
inbox/oberflaeche/app.js und app.css, Textkatalog inbox/texte_de.py und texte_en.py, neue Tests (tests/test_oberflaeche_spaeter.py), Doku in docs/umsetzung.md. Vor der Änderung origin/main einarbeiten (parallel #175 in app.js).

## Definition of Done
Alle Tests grün (ganze Reihe), Durchlauf als Nutzer mit hellen Bildern im Issue, PR gemergt, Issue #213 geschlossen.

## Test Plan
Tests zuerst rot, dann grün; danach die ganze Testreihe.
