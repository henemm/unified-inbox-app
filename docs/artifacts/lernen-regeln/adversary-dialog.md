# Adversary Dialog — lernen-regeln
Spec: docs/specs/fast/lernen-regeln.md
Datum: 2026-12-26 10:46

## Checkliste
- [x] **AC-1:** Given ein regelfähiger Absender, auch beim allerersten Mal / When der Betreiber in einer seiner Unterhaltungen „Nicht persönlich“ macht / Then enthält die Antwort des Handgriffs ein Angebot `regel_angebot` {absender (art, wert, name), ziel "rundschreiben", handgriff (ID dieses Handgriffs)}; es entsteht noch keine Regel und keine weitere Unterhaltung wechselt den Bereich. Ist der Absender nicht regelfähig, fehlt das Angebot. — Beleg: AC-1 Angebot mit absender, ziel rundschreiben und handgriff-ID
- [x] **AC-2:** Given ein geltender Handgriff „Nicht persönlich“ mit Angebot / When POST /api/regeln mit {handgriff, absender} kommt / Then legt der Speicher eine Regel mit Ziel rundschreiben, Zeitpunkt und dem Handgriff als Beleg an, und ab sofort stehen alle Unterhaltungen (außer Gruppen), in denen dieser Absender geschrieben hat, in den Bereichen des Eingangs unter „Rundschreiben“ statt „Persönlich“ oder „Wartet auf dich“, auch frühere und künftige; für Claude gilt dieselbe Einordnung. Ein zweites POST zum selben Absender liefert die schon geltende Regel zurück, ohne eine zweite anzulegen. — Beleg: AC-2 zweites POST liefert dieselbe Regel (eine Zeile)
- [x] **AC-3:** Given ein zurückgenommener oder unbekannter Handgriff, ein anderer Handgriff als „Nicht persönlich“, ein Absender, der in dessen Unterhaltung nicht geschrieben hat, oder ein nicht regelfähiger Absender / When POST /api/regeln kommt / Then lehnt der Dienst mit 400 und den Codes regel_ohne_handgriff bzw. regel_absender ab, eine unbekannte Regel mit 404, fehlende Sitzung mit 401; Claude (Konnektor) darf weder Regeln lesen noch anlegen oder aufheben. — Beleg: AC-3 400 regel_ohne_handgriff und regel_absender, 404 für unbekannte Regel
- [x] **AC-4:** Given eine geltende Regel / When POST /api/regeln/{id}/zurueck kommt / Then ist die Regel aufgehoben (nicht gelöscht), die Unterhaltungen stehen wieder wie vorher, eine zweite Rücknahme wird mit regel_zurueck abgelehnt, und eine neue Regel entsteht nur durch eine neue Wahl. Dasselbe gilt, wenn der Betreiber den Handgriff zurücknimmt, auf den sich die Regel stützt. — Beleg: AC-4 Rücknahme der Regel und des Belegs hebt auf, zweite Rücknahme regel_zurueck
- [x] **AC-5:** Given eine geltende Regel / When der Betreiber beim Absender „Doch persönlich“ macht / Then ist die Regel aufgehoben und die Unterhaltungen sind wieder persönlich; sie lebt ohne neue Wahl nicht wieder auf, außer er nimmt genau dieses „Doch persönlich“ zurück (Rückgängig stellt den Stand davor her). — Beleg: AC-5 Doch persönlich hebt auf und belebt nicht wieder
- [x] **AC-6:** Given bekannte Kontakte und als persönlich festgelegte Absender / When in einer ihrer Unterhaltungen auch ein Regel-Absender geschrieben hat / Then bleibt die Unterhaltung persönlich (Kontakt und Festlegung gehen der Regel vor). — Beleg: AC-6 bestätigter Kontakt und Festlegung gehen vor, Gruppen bleiben
- [x] **AC-7:** Given Handgriffe und Unterhaltungen der letzten 30 Tage / When GET /api/lernen/messung aufgerufen wird / Then liefert der Dienst nur dem Betreiber {tage: 30, unterhaltungen, korrigiert, anteil_richtig, regeln}: unterhaltungen = Unterhaltungen mit Nachricht im Zeitraum, korrigiert = davon die mit einem geltenden Handgriff nicht_persoenlich, doch_persoenlich oder stimmt_nicht im Zeitraum, anteil_richtig = 1 − korrigiert/unterhaltungen (ohne Unterhaltungen: leer), regeln = Zahl der geltenden Regeln; an erfundenen Daten nachgerechnet. — Beleg: AC-7 Messung ohne Unterhaltungen: anteil_richtig None, tage 30, regeln 0
- [x] **AC-8:** Given GET /api/regeln / When der Betreiber es aufruft / Then listet es die geltenden Regeln mit Absender, Ziel, Zeitpunkt und Beleg, neueste zuerst. — Beleg: AC-8 Liste neueste zuerst mit Absender, Ziel, Zeit, Beleg
- [x] **AC-9:** Given eine Datenbank der Stufe 27 / When sie geöffnet wird / Then wird sie ohne Verlust auf Stufe 28 migriert, die neue Tabelle ist leer, alle Bereiche sind unverändert; docs/datenmodell.md beschreibt sie, und alle neuen Fehlertexte stehen im Textkatalog Deutsch und Englisch. — Beleg: AC-9 Stufe-29-Datei wird ohne Verlust auf 30 migriert

## Dialog

### Runde 1
**Adversary:** Nachprüfung der drei früheren Befunde im Stand 7d732f8. F001: steht eine Regel-Unterhaltung noch in Wartet auf dich (Speicher, Heute, Offen-Liste, Claude)? F002: unbekannter Handgriff 400 regel_ohne_handgriff, unbekannte Regel 404? F003: hebt die Festlegung per absender_persoenlich die Regel auf, belebt das Aufheben der Festlegung sie nicht, stellt das Rückgängig genau dieses Protokolleintrags sie wieder her? Dazu Nebenwirkungen: Ich warte, Gruppen, Vorrang.
**Implementierer:** F001 behoben: Regel für Möbelhaus Brandt (zwei Unterhaltungen): bereiche zeigt beide unter rundschreiben, wartet_auf_mich() leer, mit fuer_claude=True leer, heute()["wartet_auf_mich"] leer (auch für Claude); GET /api/offen/wartet-auf-mich liefert [] und GET /api/heute anzahl 0; eine andere Unterhaltung (Gartencenter Krumm) bleibt in Wartet auf dich. Ich warte unverändert: eine ausgehende, als wartend markierte Unterhaltung mit Brandt steht weiter in ich_warte (Speicher und Claude), Bereich persoenlich_neu. F002 behoben: POST /api/regeln mit handgriff 9999, 0, -1, "a", None, true, 1.5 und 10**30 liefert jeweils 400 regel_ohne_handgriff; POST /api/regeln/9999/zurueck liefert 404; ohne Sitzung 401. F003 behoben: absender_persoenlich(Brandt, True) hebt die Regel auf (regeln() leer, aufgehoben_durch = Eintrag des doch_persoenlich), die Unterhaltungen stehen in wartet; absender_persoenlich(Brandt, False) belebt sie nicht (regeln() bleibt leer); handgriff_zuruecknehmen(doch-Eintrag) stellt die Regel wieder her (Regel 1 geltend, beide rundschreiben, wartet leer, keine Festlegung mehr).
Code reference: inbox/speicher.py:3231
Code reference: inbox/speicher.py:3170
Code reference: inbox/speicher.py:3550
Code reference: inbox/dienst.py:755

### Runde 2
**Adversary:** Vollständige Gegenprobe AC-1 bis AC-9 und Randfälle: Angebot beim ersten Mal; zweites POST; Ablehnungen; Rücknahme der Regel und des Belegs; Doch persönlich und dessen Rücknahme; Regel plus bestätigter Kontakt oder Festlegung; Messung; Liste; Migration einer Stufe-29-Datei; Claude-Sperre; Sonderfall absender_persoenlich, wenn das „Nicht persönlich“ des Belegs selbst eine Wirkung hatte.
**Implementierer:** Gezielter Testlauf (test_lernen_regeln, test_eingang_bereiche, test_handgriffe, test_handgriff_wichtig, test_heute, test_persoenlich): 148 passed, 0 failed; dazu test_speicher und test_nachschlagen: 217 passed. Eigene Probeläufe mit erfundenen Daten: AC-1 Angebot mit absender, ziel rundschreiben und handgriff-ID, keine Regel und kein Bereichswechsel vor der Wahl. AC-2 zweites POST liefert dieselbe Regel (eine Zeile), frühere und künftige Unterhaltungen unter rundschreiben, auch für Claude. AC-3 400 regel_ohne_handgriff und regel_absender, 404 für unbekannte Regel, 401 ohne Sitzung oder mit Claude-Schlüssel. AC-4 Rücknahme der Regel und des Belegs hebt auf, zweite Rücknahme regel_zurueck. AC-5 Doch persönlich hebt auf und belebt nicht wieder, Rückgängig genau dieses Doch stellt wieder her; Reihenfolgen Doch, Rücknahme Beleg, Rücknahme Doch: keine Wiederherstellung; neue Regel bleibt bei Rücknahme eines älteren Doch gültig. AC-6 bestätigter Kontakt und Festlegung gehen vor, Gruppen bleiben, wo sie sind. AC-7 Messung ohne Unterhaltungen: anteil_richtig None, tage 30, regeln 0. AC-8 Liste neueste zuerst mit Absender, Ziel, Zeit, Beleg. AC-9 Stufe-29-Datei wird ohne Verlust auf 30 migriert, Tabelle leer, Bereiche gleich; Fehlertexte regel_ohne_handgriff, regel_absender, regel_zurueck in Deutsch und Englisch. Sonderfall: Hatte das Beleg-Handgriff „Nicht persönlich“ selbst Wirkung (Festlegung wurde dadurch aufgehoben), nimmt absender_persoenlich(True) dieses Handgriff als Rückgängig zurück statt einen neuen Eintrag zu schreiben; die Regel ist aufgehoben, aufgehoben_durch bleibt leer, und ein Rückgängig gibt es dafür nicht. Das ist eine Auslegungsfrage der Spec, kein Bruch.

Finding:
  ID: F004
  Severity: LOW
  Category: edge_case
  Code reference: inbox/speicher.py:3172
  Description: Wenn das „Nicht persönlich“, das die Regel belegt, selbst Wirkung hatte (Absender war vorher festgelegt), nimmt absender_persoenlich(True) es per _von_hand als Rückgängig zurück und liefert keine Eintragsnummer; _regel_doch hebt die Regel mit aufgehoben_durch gleich NULL auf.
  Spec requirement: AC-5 — Regel lebt ohne neue Wahl nicht wieder auf, außer genau dieses „Doch persönlich“ wird zurückgenommen.
  Conflict: In diesem Sonderfall gibt es keinen Doch-Eintrag, dessen Rücknahme die Regel wiederherstellen könnte; die Regel kommt nur durch neue Wahl zurück. Das Aufheben ist richtig, die Wiederherstellung fehlt. Spec-Klarstellung nötig: Ist das gewollt?
  Remediation: In der Spec festhalten, dass die Wiederherstellung nur für ein tatsächlich geschriebenes Doch persönlich gilt; keine Codeänderung nötig.

Code reference: inbox/speicher.py:3161
Code reference: inbox/speicher.py:3542
Code reference: inbox/dienst.py:757
Code reference: inbox/texte_de.py:101
Code reference: inbox/texte_en.py:101

## Herkunft der Vorbedingungen

<!-- vom Prüfer auszufüllen, siehe `precondition_origins.py` -->

kein Sprachprofil konfiguriert (precondition_origins.default_lang); keine Tabelle vom Orchestrator mitgegeben, keine verdächtigen Zeilen.

## Verdict
**VERIFIED**

F001 bis F003 behoben und gegengeprüft, nichts anderes kaputt; gezielte Tests 148 und 217 grün, 0 fehlgeschlagen. Nur F004 (LOW, Spec-Klarstellung), kein Bruch. Die ganze Reihe läuft danach das Gate.

## Geprüfte Dateien

- sha256:fba444ba8c4bb12ccaa2ab2816d2aaab1f6a32e126ab239454138b8a69470266  inbox/dienst.py
- sha256:3308e373492a7b0ba2df7a776686facf6955c4d8ea996bd4ee6a5efca60c68c8  inbox/speicher.py
- sha256:ef19ec715ff595968fa81f29f4783b3a0b057a75aa681dec2c007d38394e59d0  inbox/texte_de.py
- sha256:ebecbc15d53b8e48d9c452502a699733f58a6061b85964d3e75905bb76c2ad8c  inbox/texte_en.py

## Prüfbasis

- base: c0786c897c35b8eb59b881faa0b80efc3c442eab
- blob:7a0c1bdf7b154d8df023ba0f6db188ee71809d85  inbox/dienst.py
- blob:f3f3575950fdfedbf71bf7c10831d0e7c6f22f76  inbox/speicher.py
- blob:b610053533249ca81c796f824635d4a3987a7026  inbox/texte_de.py
- blob:7bd994ce0b82d5023beedec9f32b3866739a7c4c  inbox/texte_en.py
- fp:d06ae80aa053421b4ce56cccd7b0f4d39a53c18ffe060ffb61c7916d625f09dc  inbox/dienst.py
- fp:ad5b8efc3fa2e0797558cc6f04f056a959ad4d65a405378c10b08536264c65d9  inbox/speicher.py
- fp:7f4c902a505d1d5bd6d5b6905128c84c59792dc10edd6eeee4c04c8df49f5647  inbox/texte_de.py
- fp:9c76fd2ea1c2057718ac97db53ca67cb5f55d69b6a3ce8724a3a54901739a2f9  inbox/texte_en.py
