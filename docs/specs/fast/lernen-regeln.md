# Mini-Spec: Absender-Regel „Immer für diesen Absender“, Dienst und Speicher (#245)

Teil von Epic #168, Konzept #176 Abschnitt 4 „Lernen“. Nur Speicher, Dienst und Messung; der Knopf im Hinweis unten ist #250, das sofortige Wegsortieren der einen Mail #251, die Unterscheidung Meldungen/Rundschreiben #252. Nur feste Regeln, kein Modell.

## Änderung 26.12.2026 (PO-Entscheidung, über den Leitstand)
Die erste Fassung (freigegeben am selben Tag) ließ den Dienst nach dreimal „Nicht persönlich“ beim selben Absender eine Regel vorschlagen, mit „Ja“ oder „Nur diese … erneut nach drei weiteren“. Der PO hat endgültig anders entschieden (Branchenstandard): **Eine Absender-Regel entsteht nur durch ausdrückliche Wahl.** Schon beim ersten „Nicht persönlich“ steht im Hinweis neben „Rückgängig“ der Knopf „Immer für diesen Absender“; ohne Tipp gilt der Handgriff nur für diese Mail. Entfallen sind: Zählen der Handgriffe, die Schwelle 3, die Frage nach dem dritten Mal, „Nur diese“ und GET /api/regeln/vorschlaege. Die Zählung wird nicht als Vorschlagsgrundlage behalten: #246 zeigt Vorschläge erst aus #247, und #247 leitet sie von Claude aus dem Protokoll der Handgriffe (#192) ab, das unverändert bleibt. Ziel bleibt Rundschreiben, auch für ältere Mails des Absenders.

## Begriffe
- **Absender eines Handgriffs:** die Kennung der neuesten eingehenden Nachricht der Unterhaltung, auf die sich der Handgriff „Nicht persönlich“ bezieht (bei Mail ihr Absender).
- **Regelfähig:** der Absender ist keine eigene Kennung, gehört zu keinem bekannten Kontakt (Kennung mit Person, #191), ist nicht als persönlich festgelegt, und für ihn gilt noch keine Regel.
- **Gegenbeleg:** ein geltendes „Doch persönlich“ beim Absender, das nach der Regel kam.

## Acceptance Criteria
- **AC-1:** Given ein regelfähiger Absender, auch beim allerersten Mal / When der Betreiber in einer seiner Unterhaltungen „Nicht persönlich“ macht / Then enthält die Antwort des Handgriffs ein Angebot `regel_angebot` {absender (art, wert, name), ziel "rundschreiben", handgriff (ID dieses Handgriffs)}; es entsteht noch keine Regel und keine weitere Unterhaltung wechselt den Bereich. Ist der Absender nicht regelfähig, fehlt das Angebot.
- **AC-2:** Given ein geltender Handgriff „Nicht persönlich“ mit Angebot / When POST /api/regeln mit {handgriff, absender} kommt / Then legt der Speicher eine Regel mit Ziel rundschreiben, Zeitpunkt und dem Handgriff als Beleg an, und ab sofort stehen alle Unterhaltungen (außer Gruppen), in denen dieser Absender geschrieben hat, in den Bereichen des Eingangs unter „Rundschreiben“ statt „Persönlich“ oder „Wartet auf dich“, auch frühere und künftige; für Claude gilt dieselbe Einordnung. Ein zweites POST zum selben Absender liefert die schon geltende Regel zurück, ohne eine zweite anzulegen.
- **AC-3:** Given ein zurückgenommener oder unbekannter Handgriff, ein anderer Handgriff als „Nicht persönlich“, ein Absender, der in dessen Unterhaltung nicht geschrieben hat, oder ein nicht regelfähiger Absender / When POST /api/regeln kommt / Then lehnt der Dienst mit 400 und den Codes regel_ohne_handgriff bzw. regel_absender ab, eine unbekannte Regel mit 404, fehlende Sitzung mit 401; Claude (Konnektor) darf weder Regeln lesen noch anlegen oder aufheben.
- **AC-4:** Given eine geltende Regel / When POST /api/regeln/{id}/zurueck kommt / Then ist die Regel aufgehoben (nicht gelöscht), die Unterhaltungen stehen wieder wie vorher, eine zweite Rücknahme wird mit regel_zurueck abgelehnt, und eine neue Regel entsteht nur durch eine neue Wahl. Dasselbe gilt, wenn der Betreiber den Handgriff zurücknimmt, auf den sich die Regel stützt.
- **AC-5:** Given eine geltende Regel / When der Betreiber beim Absender „Doch persönlich“ macht / Then ist die Regel aufgehoben und die Unterhaltungen sind wieder persönlich; sie lebt ohne neue Wahl nicht wieder auf, außer er nimmt genau dieses „Doch persönlich“ zurück (Rückgängig stellt den Stand davor her).
- **AC-6:** Given bekannte Kontakte und als persönlich festgelegte Absender / When in einer ihrer Unterhaltungen auch ein Regel-Absender geschrieben hat / Then bleibt die Unterhaltung persönlich (Kontakt und Festlegung gehen der Regel vor).
- **AC-7:** Given Handgriffe und Unterhaltungen der letzten 30 Tage / When GET /api/lernen/messung aufgerufen wird / Then liefert der Dienst nur dem Betreiber {tage: 30, unterhaltungen, korrigiert, anteil_richtig, regeln}: unterhaltungen = Unterhaltungen mit Nachricht im Zeitraum, korrigiert = davon die mit einem geltenden Handgriff nicht_persoenlich, doch_persoenlich oder stimmt_nicht im Zeitraum, anteil_richtig = 1 − korrigiert/unterhaltungen (ohne Unterhaltungen: leer), regeln = Zahl der geltenden Regeln; an erfundenen Daten nachgerechnet.
- **AC-8:** Given GET /api/regeln / When der Betreiber es aufruft / Then listet es die geltenden Regeln mit Absender, Ziel, Zeitpunkt und Beleg, neueste zuerst.
- **AC-9:** Given eine Datenbank der Stufe 27 / When sie geöffnet wird / Then wird sie ohne Verlust auf Stufe 28 migriert, die neue Tabelle ist leer, alle Bereiche sind unverändert; docs/datenmodell.md beschreibt sie, und alle neuen Fehlertexte stehen im Textkatalog Deutsch und Englisch.

## Was darf sich nicht ändern
- Ohne ausdrückliche Wahl des Betreibers entsteht keine Regel und nichts wird weggesortiert; der Handgriff „Nicht persönlich“ selbst wirkt wie bisher (das sofortige Wegsortieren der einen Mail ist #251).
- Doch persönlich und Wichtig wirken wie bisher; ihr Protokoll und ihre Rücknahme bleiben gleich.
- Das Protokoll der Handgriffe (#192) bleibt unverändert.
- Nachrichtentext steht nie in Regeln oder Belegen; nur lesen an den Quellen.
- Bestehende Tests für Bereiche, Handgriffe und Persönlich bleiben grün.

## Manuelle Test-Schritte
1. Entfällt: tests/test_lernen_regeln.py beweist es mit erfundenen Daten (Möbelhaus Brandt, angebote@moebelhaus-brandt.example).

## Inline-Test (wird während Implementierung geschrieben)
- [ ] tests/test_lernen_regeln.py: Angebot, Anlegen, Ablehnungen, Rücknahme, Doch persönlich, Vorrang, Bereiche (auch für Claude), Messung, Liste, Migration, Dienst-Wege und Claude-Sperre

## Scope
inbox/speicher.py (Schema-Stufe 28 Tabelle absender_regeln mit Kennung, Ziel, Zeit, Beleg-Handgriff, aufgehoben, aufgehoben_durch; Angebot in der Antwort von handgriff(); eigene Methode zum Anlegen, die nur den Beleg prüft, damit jede ausdrückliche Wahl sie nutzen kann; regel_anlegen, regel_zuruecknehmen, regeln, lernen_messung; Regel-Absender in _BEREICH_SPALTEN mit Vorrang von Festlegung und Kontakt), inbox/dienst.py (vier Wege), inbox/texte_de.py und inbox/texte_en.py (Fehlertexte), docs/datenmodell.md, Test. Geschätzt rund 140 Zeilen App-Code. Keine Oberfläche, kein Konnektor-Werkzeug, keine neuen Abhängigkeiten.

## Definition of Done
Alle Tests grün (ganze Reihe), Migration belegt, Doku nachgezogen, PR gemergt, Issue #245 geschlossen, Leitstand benachrichtigt (Weiterarbeit #250).

## Klarstellungen
- Schema-Stufe: Seit #243 belegt `schreibzustaende` auf main schon Stufe 28. Die Tabelle `absender_regeln` kommt deshalb als Stufe 29; AC-9 und Scope meinen „die Vorstufe wird auf die neue Stufe migriert“ (28 → 29).
- Nachtrag 26.12.2026: #27 belegt auf main Stufe 29; absender_regeln ist Stufe 30 (Vorstufe 29).

- Bekannter Kontakt (Tech Lead, 26.12.2026): Der Dienst legt zu jedem fremden Absender von selbst eine Person an (Stand `sicher`). Für Regelfähigkeit und Vorrang (AC-1, AC-3, AC-6) zählt deshalb nur eine vom Betreiber bestätigte Person (Stand `bestaetigt`) als bekannter Kontakt; sonst wäre kein Absender regelfähig. Die Bedeutung „bekannt“ aus #191 bleibt unverändert.
- Meldungen (Art `automatisch` oder `an_mich`) bleiben, wo sie sind; die Trennung Meldungen/Rundschreiben ist #252.
- Wiederherstellung nach Festlegung (Tech Lead, 26.12.2026, Befund F004): Rückgängig stellt eine aufgehobene Regel nur her, wenn die Aufhebung durch einen tatsächlich geschriebenen Eintrag „Doch persönlich“ kam. Nimmt eine Festlegung bloß ein früheres „Nicht persönlich“ zurück, ohne neuen Eintrag, bleibt die Regel aufgehoben und kommt nur durch eine neue Wahl zurück.

## Test Plan
tests/test_lernen_regeln.py zuerst rot, dann grün; danach die ganze Testreihe.
