# Mini-Spec: Regeln aus dreimal „Nicht persönlich“, Dienst und Speicher (#245)

Teil von Epic #168, Konzept #176 Abschnitt 4 „Lernen“. Nur Speicher, Dienst und Messung; die Frage im Eingang ist #250, das sofortige Wegsortieren der einen Mail #251, die Unterscheidung Meldungen/Rundschreiben #252. Entscheidungen des Leitstands vom 26.12.2026 (Kommentar in #245): nur „Nicht persönlich“ lernt, Ziel immer Rundschreiben, „Nur diese“ legt keine Regel an, nie bei bekannten Kontakten, Gegenbelegen oder Antworten, Rücknahme über Rückgängig und „Doch persönlich“, Messung vorerst nur im Dienst. Nur feste Regeln, kein Modell.

## Begriffe
- **Zählender Handgriff:** geltender (nicht zurückgenommener) Eintrag `nicht_persoenlich` im Protokoll (#192) zu einer fremden Kennung als Absender. Gezählt wird je verschiedener Unterhaltung, nie zweimal dieselbe; nur Einträge nach der letzten Entscheidung zu diesem Absender.
- **Gegenbeleg:** zum Absender gilt ein Eintrag `doch_persoenlich` oder `wichtig`, er ist als persönlich festgelegt, er gehört zu einem bekannten Kontakt (Kennung mit Person, #191), er ist eine eigene Kennung, oder in einer Unterhaltung, in der er geschrieben hat, gibt es eine ausgehende Nachricht (geantwortet).
- **Vorschlag:** ein Absender mit mindestens drei zählenden Handgriffen, ohne Gegenbeleg und ohne geltende Regel.

## Acceptance Criteria
- **AC-1:** Given ein fremder Absender ohne Gegenbeleg mit zwei zählenden Handgriffen in zwei Unterhaltungen / When der Betreiber in einer dritten Unterhaltung dieses Absenders „Nicht persönlich“ macht / Then enthält die Antwort des Handgriffs einen Vorschlag {absender (art, wert, name), ziel "rundschreiben", belege: Zeitpunkte und Unterhaltungen der zählenden Handgriffe}, und GET /api/regeln/vorschlaege listet ihn; nach zwei Handgriffen oder bei dreimal derselben Unterhaltung gibt es keinen Vorschlag.
- **AC-2:** Given ein Absender mit Gegenbeleg (geltendes Doch persönlich oder Wichtig, Festlegung, bekannter Kontakt, eigene Kennung, Antwort an ihn) oder mit zurückgenommenen Handgriffen / When die Zahl der Handgriffe sonst reichen würde / Then entsteht kein Vorschlag; zurückgenommene Handgriffe zählen nie.
- **AC-3:** Given ein offener Vorschlag / When POST /api/regeln mit absender und entscheidung "ja" kommt / Then legt der Speicher eine Regel mit Ziel rundschreiben, Zeitpunkt und Belegen an, und ab sofort stehen alle Unterhaltungen (außer Gruppen), in denen dieser Absender geschrieben hat, in den Bereichen des Eingangs unter „Rundschreiben“ statt „Persönlich“ oder „Wartet auf dich“, auch frühere und künftige; für Claude gilt dieselbe Einordnung.
- **AC-4:** Given ein offener Vorschlag / When entscheidung "nur_diese" kommt / Then entsteht keine Regel, keine Unterhaltung wechselt den Bereich, und ein neuer Vorschlag zu diesem Absender entsteht erst nach drei weiteren zählenden Handgriffen in anderen Unterhaltungen als den bisherigen Belegen.
- **AC-5:** Given kein offener Vorschlag zum Absender oder eine ungültige Entscheidung / When POST /api/regeln kommt / Then lehnt der Dienst mit 400 und den Codes regel_ohne_vorschlag bzw. regel_entscheidung ab, Unbekanntes mit 404, fehlende Sitzung mit 401; Claude (Konnektor) darf weder Vorschläge lesen noch Regeln anlegen oder aufheben.
- **AC-6:** Given eine geltende Regel / When POST /api/regeln/{id}/zurueck kommt (Rückgängig) / Then ist die Regel aufgehoben (nicht gelöscht), die Unterhaltungen stehen wieder wie vorher, und eine zweite Rücknahme wird mit regel_zurueck abgelehnt; ein neuer Vorschlag braucht danach wie bei „Nur diese“ drei weitere Handgriffe.
- **AC-7:** Given eine geltende Regel / When der Betreiber beim Absender „Doch persönlich“ macht / Then ist die Regel aufgehoben und die Unterhaltungen sind wieder persönlich; nimmt er dieses Doch persönlich zurück, gilt die Regel wieder.
- **AC-8:** Given bekannte Kontakte und als persönlich festgelegte Absender / When für eine ihrer Unterhaltungen auch ein Regel-Absender geschrieben hat / Then bleibt die Unterhaltung persönlich (Kontakt und Festlegung gehen der Regel vor).
- **AC-9:** Given Handgriffe und Unterhaltungen der letzten 30 Tage / When GET /api/lernen/messung aufgerufen wird / Then liefert der Dienst nur dem Betreiber {tage: 30, unterhaltungen, korrigiert, anteil_richtig, regeln}: unterhaltungen = Unterhaltungen mit Nachricht im Zeitraum, korrigiert = davon die mit einem geltenden Handgriff nicht_persoenlich, doch_persoenlich oder stimmt_nicht im Zeitraum, anteil_richtig = 1 − korrigiert/unterhaltungen (ohne Unterhaltungen: leer), regeln = Zahl der geltenden Regeln; an erfundenen Daten nachgerechnet.
- **AC-10:** Given GET /api/regeln / When der Betreiber es aufruft / Then listet es die geltenden Regeln mit Absender, Ziel, Zeitpunkt und Belegen, neueste zuerst.
- **AC-11:** Given eine Datenbank der Stufe 27 / When sie geöffnet wird / Then wird sie ohne Verlust auf Stufe 28 migriert, die neue Tabelle ist leer, alle Bereiche sind unverändert; docs/datenmodell.md beschreibt sie, und alle neuen Fehlertexte stehen im Textkatalog Deutsch und Englisch.

## Was darf sich nicht ändern
- Ohne Ja des Betreibers entsteht keine Regel und nichts wird weggesortiert; der Handgriff „Nicht persönlich“ selbst wirkt wie bisher (das sofortige Wegsortieren ist #251).
- Doch persönlich und Wichtig wirken wie bisher; ihr Protokoll und ihre Rücknahme bleiben gleich.
- Nachrichtentext steht nie in Regeln oder Belegen; nur lesen an den Quellen.
- Bestehende Tests für Bereiche, Handgriffe und Persönlich bleiben grün.

## Manuelle Test-Schritte
1. Entfällt: tests/test_lernen_regeln.py beweist es mit erfundenen Daten (Möbelhaus Brandt, angebote@moebelhaus-brandt.example).

## Inline-Test (wird während Implementierung geschrieben)
- [ ] tests/test_lernen_regeln.py: Speicher (Zählen, Gegenbelege, Ja, Nur diese, Rücknahme, Doch persönlich, Vorrang), Bereiche, Messung, Migration, Dienst-Wege und Claude-Sperre

## Scope
inbox/speicher.py (Schema-Stufe 28 Tabelle absender_regeln mit Entscheidung ja/nur_diese, Belegen und aufgehoben; Vorschlag nach dem Handgriff; Methoden regel_vorschlaege, regel_entscheiden, regel_zuruecknehmen, regeln, lernen_messung; Regel-Absender in _BEREICH_SPALTEN mit Vorrang von Festlegung und Kontakt), inbox/dienst.py (vier Wege), inbox/texte_de.py und inbox/texte_en.py (Fehlertexte), docs/datenmodell.md, Test. Geschätzt rund 180 Zeilen App-Code. Keine Oberfläche, kein Konnektor-Werkzeug, keine neuen Abhängigkeiten.

## Definition of Done
Alle Tests grün (ganze Reihe), Migration belegt, Doku nachgezogen, PR gemergt, Issue #245 geschlossen, Leitstand benachrichtigt (Weiterarbeit #250).

## Test Plan
tests/test_lernen_regeln.py zuerst rot, dann grün; danach die ganze Testreihe.
