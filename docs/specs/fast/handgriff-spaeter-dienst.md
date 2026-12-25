# Mini-Spec: Handgriff Später, Wiedervorlage im Speicher und Dienst (#206)

Teil 2a von #193, Epic #168. Nur Speicher und Dienst; die Oberfläche (Wischen, Blatt, Taste S, Zeile unter „Gesammelt“) ist #213. Grundlage: Protokoll der Handgriffe (#192), Eingang in Bereichen (#191), Entwurf und Entscheidung des Betreibers in #193 (Variante A). Alle Beispiele und Tests nutzen erfundene Daten.

## Acceptance Criteria
- **AC-1:** Given eine Unterhaltung / When `POST /api/unterhaltungen/{id}/handgriff` mit `art` "spaeter" und `bis` (Zeitpunkt in der Zukunft, höchstens ein Jahr voraus) kommt / Then legt der Speicher einen Protokolleintrag mit Wirkung an, der `bis` und `ohne_antwort` trägt, und die Unterhaltung zeigt `spaeter` mit `bis`, `ohne_antwort`, `wieder_da` false und der Nummer des Handgriffs.
- **AC-2:** Given "spaeter" ohne `bis`, mit `bis` in der Vergangenheit, über einem Jahr oder in unlesbarer Form, oder `bis` bei einer anderen Art / When der Handgriff kommt / Then lehnt der Speicher mit dem Fehler `handgriff_bis` ab und es entsteht kein Eintrag.
- **AC-3:** Given `ohne_antwort` true / When die letzte Nachricht der Unterhaltung nicht ausgehend ist / Then lehnt der Speicher mit `handgriff_ohne_antwort` ab; ist sie ausgehend, wird der Handgriff angenommen.
- **AC-4:** Given eine zurückgestellte Unterhaltung (bis in der Zukunft, keine neue eingehende Nachricht seit dem Setzen) / When der Eingang in Bereichen gelesen wird / Then fehlt sie in allen bisherigen Bereichen und steht im neuen Abschnitt `spaeter` (`zahl`, `unterhaltungen`, nach `bis` aufsteigend); sie zählt auch in „Wartet auf dich“ (Eingang, Heute, Konnektor) nicht mehr mit.
- **AC-5:** Given `bis` ist erreicht oder es kam seit dem Setzen eine neue eingehende Nachricht / When der Eingang gelesen wird / Then steht die Unterhaltung wieder in ihrem gewöhnlichen Bereich (bei einer Wartenden wieder unter „Wartet auf dich“) und trägt `spaeter.wieder_da` true.
- **AC-6:** Given eine Unterhaltung mit `wieder_da` / When ein weiterer Handgriff (erledigt oder erneut spaeter) folgt / Then gilt der ältere Eintrag als abgelöst (`zurueck` gesetzt) und die Marke ist weg; ein erneutes Später ersetzt das alte.
- **AC-7:** Given ein geltendes Später / When es über `POST /api/handgriffe/{id}/zurueck` zurückgenommen wird / Then ist die Unterhaltung wieder im gewöhnlichen Bereich ohne Marke; eine zweite Rücknahme lehnt der Dienst mit `handgriff_zurueck` ab.
- **AC-8:** Given das Protokoll / When es gelesen wird / Then liefert `GET /api/handgriffe` bei jedem Eintrag `bis` und `ohne_antwort` (leer bzw. false bei anderen Arten); Nachrichtentext steht nie darin.
- **AC-9:** Given die neuen Fehler `handgriff_bis` und `handgriff_ohne_antwort` / When der Dienst sie meldet / Then stammen die Texte aus dem Textkatalog in Deutsch und Englisch; eine bestehende Datenbank wird ohne Verlust auf Stufe 26 migriert.
- **AC-10:** Given die bisherigen Tests des Protokolls (#192) und des Eingangs / When die ganze Reihe läuft / Then sind alle grün; Aufrufe von "spaeter" in älteren Tests tragen jetzt ein `bis`.

## Was darf sich nicht ändern
- Erledigt, Nicht persönlich, Doch persönlich, Wichtig und die übrigen Arten wirken wie bisher; nur lesen an den Quellen, nichts wird automatisch weggesortiert oder beantwortet.
- Öffnen, Lesen und Auflisten erzeugen weiter keinen Protokolleintrag; Nachrichtentext kommt nie ins Protokoll.
- Keine neuen Abhängigkeiten, kein Zeitgeber im Hintergrund: Rückkehr wird beim Lesen berechnet.

## Entscheidungen (Tech Lead, im Leitstand bestätigt)
- Eine neue eingehende Nachricht holt die Unterhaltung vor der Zeit zurück; die Marke bleibt, bis ein weiterer Handgriff folgt. Eingetragen in `docs/offene-entscheidungen.md`.

## Manuelle Test-Schritte
1. Entfällt: Tests in tests/test_handgriffe.py und tests/test_eingang_bereiche.py belegen es mit erfundenen Daten.

## Inline-Test (wird während Implementierung geschrieben)
- [ ] Speicher- und Dienst-Tests Später setzen, ablehnen, Rückkehr, Rücknahme, Bereiche, Migration

## Scope
inbox/speicher.py (Stufe 26, Handgriff, Rücknahme, Bereiche), inbox/dienst.py (Felder `bis`, `ohne_antwort`), inbox/texte_de.py und texte_en.py (zwei Fehlertexte), Tests; Doku in docs/datenmodell.md, docs/umsetzung.md, docs/offene-entscheidungen.md.

## Definition of Done
Alle Tests grün (ganze Reihe), Durchlauf über die Web-Schnittstelle mit erfundenen Daten belegt, PR gemergt, #206 geschlossen (Oberfläche bleibt in #213).

## Test Plan
Tests zuerst rot, dann grün; danach die ganze Testreihe.
