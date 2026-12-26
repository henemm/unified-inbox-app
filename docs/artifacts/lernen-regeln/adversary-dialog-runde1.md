# Adversary Dialog — lernen-regeln
Spec: docs/specs/fast/lernen-regeln.md
Datum: 2026-12-26 10:34

## Checkliste
- [x] **AC-1:** Given ein regelfähiger Absender, auch beim allerersten Mal / When der Betreiber in einer seiner Unterhaltungen „Nicht persönlich“ macht / Then enthält die Antwort des Handgriffs ein Angebot `regel_angebot` {absender (art, wert, name), ziel "rundschreiben", handgriff (ID dieses Handgriffs)}; es entsteht noch keine Regel und keine weitere Unterhaltung wechselt den Bereich. Ist der Absender nicht regelfähig, fehlt das Angebot. — Beleg: Angebot erscheint beim ersten Mal
- [ ] **AC-2:** Given ein geltender Handgriff „Nicht persönlich“ mit Angebot / When POST /api/regeln mit {handgriff, absender} kommt / Then legt der Speicher eine Regel mit Ziel rundschreiben, Zeitpunkt und dem Handgriff als Beleg an, und ab sofort stehen alle Unterhaltungen (außer Gruppen), in denen dieser Absender geschrieben hat, in den Bereichen des Eingangs unter „Rundschreiben“ statt „Persönlich“ oder „Wartet auf dich“, auch frühere und künftige; für Claude gilt dieselbe Einordnung. Ein zweites POST zum selben Absender liefert die schon geltende Regel zurück, ohne eine zweite anzulegen.
- [ ] **AC-3:** Given ein zurückgenommener oder unbekannter Handgriff, ein anderer Handgriff als „Nicht persönlich“, ein Absender, der in dessen Unterhaltung nicht geschrieben hat, oder ein nicht regelfähiger Absender / When POST /api/regeln kommt / Then lehnt der Dienst mit 400 und den Codes regel_ohne_handgriff bzw. regel_absender ab, eine unbekannte Regel mit 404, fehlende Sitzung mit 401; Claude (Konnektor) darf weder Regeln lesen noch anlegen oder aufheben.
- [x] **AC-4:** Given eine geltende Regel / When POST /api/regeln/{id}/zurueck kommt / Then ist die Regel aufgehoben (nicht gelöscht), die Unterhaltungen stehen wieder wie vorher, eine zweite Rücknahme wird mit regel_zurueck abgelehnt, und eine neue Regel entsteht nur durch eine neue Wahl. Dasselbe gilt, wenn der Betreiber den Handgriff zurücknimmt, auf den sich die Regel stützt. — Beleg: Rücknahme von Doch stellt Regel wieder her
- [ ] **AC-5:** Given eine geltende Regel / When der Betreiber beim Absender „Doch persönlich“ macht / Then ist die Regel aufgehoben und die Unterhaltungen sind wieder persönlich; sie lebt ohne neue Wahl nicht wieder auf, außer er nimmt genau dieses „Doch persönlich“ zurück (Rückgängig stellt den Stand davor her).
- [x] **AC-6:** Given bekannte Kontakte und als persönlich festgelegte Absender / When in einer ihrer Unterhaltungen auch ein Regel-Absender geschrieben hat / Then bleibt die Unterhaltung persönlich (Kontakt und Festlegung gehen der Regel vor). — Beleg: Gruppen: regel_bereich schliesst gruppe aus
- [x] **AC-7:** Given Handgriffe und Unterhaltungen der letzten 30 Tage / When GET /api/lernen/messung aufgerufen wird / Then liefert der Dienst nur dem Betreiber {tage: 30, unterhaltungen, korrigiert, anteil_richtig, regeln}: unterhaltungen = Unterhaltungen mit Nachricht im Zeitraum, korrigiert = davon die mit einem geltenden Handgriff nicht_persoenlich, doch_persoenlich oder stimmt_nicht im Zeitraum, anteil_richtig = 1 − korrigiert/unterhaltungen (ohne Unterhaltungen: leer), regeln = Zahl der geltenden Regeln; an erfundenen Daten nachgerechnet. — Beleg: Messung ohne Unterhaltungen: anteil_richtig None, tage 30, regeln 0
- [x] **AC-8:** Given GET /api/regeln / When der Betreiber es aufruft / Then listet es die geltenden Regeln mit Absender, Ziel, Zeitpunkt und Beleg, neueste zuerst. — Beleg: zweites POST liefert dieselbe Regel
- [x] **AC-9:** Given eine Datenbank der Stufe 27 / When sie geöffnet wird / Then wird sie ohne Verlust auf Stufe 28 migriert, die neue Tabelle ist leer, alle Bereiche sind unverändert; docs/datenmodell.md beschreibt sie, und alle neuen Fehlertexte stehen im Textkatalog Deutsch und Englisch. — Beleg: Migration: Stufe-29-Datei user_version 29, danach 30

## Dialog

### Runde 1
**Adversary:** AC-1 bis AC-9 einzeln angegriffen: Angebot beim ersten Mal, Anlegen und zweites POST, Ablehnungen (Eingaben None/Text/Liste/Grossschreibung/Bool-ID), Rücknahme, Doch persönlich samt Rücknahme in Reihenfolgen (N1,R1,D1,undo D1; N1,R1,D1,undo N1,undo D1; D1,N2,R2,undo D1), Kontakt/Festlegung, Messung leer und mit tage 0/True, Migration einer echten Stufe-29-Datei (Schema auf 29 gekürzt, Datei mit Daten geschrieben, dann mit 30 geöffnet), Claude-Sperre.
**Implementierer:** Eigene Probeläufe mit erfundenen Daten (Möbelhaus Brandt, Gartencenter Krumm): Angebot erscheint beim ersten Mal; zweites POST liefert dieselbe Regel (nur eine Zeile); Rücknahme von Doch stellt Regel wieder her (beide Unterhaltungen rundschreiben); Rücknahme des Belegs nach Doch persönlich verhindert die Wiederherstellung (wartet, wartet, keine Regel, erneutes Anlegen mit altem Beleg regel_ohne_handgriff); neue Regel R2 bleibt gültig, wenn D1 zurückgenommen wird (nur R2 geltend). Migration: Stufe-29-Datei user_version 29, danach 30, 2 Nachrichten und 1 Handgriff erhalten, Tabelle leer, Bereiche gleich, danach Angebot möglich. Messung ohne Unterhaltungen: anteil_richtig None, tage 30, regeln 0; tage 0 und True: eingabe; fuer_claude: nur_ich.
Code reference: inbox/speicher.py:3490
Code reference: inbox/speicher.py:3525

### Runde 2
**Adversary:** Rundherum nach Lücken gesucht. (a) Ordnet die Regel nur die Bereiche des Eingangs um, oder auch die anderen Stellen, an denen „Wartet auf dich“ steht (heute, offen/wartet-auf-mich, Konnektor)? (b) Eine Festlegung als persönlich über absender_persoenlich (Personen-Seite) schreibt ebenfalls ein doch_persoenlich ins Protokoll: hebt sie die Regel auf? (c) AC-3 verlangt für einen unbekannten Handgriff 400 regel_ohne_handgriff.
**Implementierer:** (a) Probelauf: Regel für Brandt, beide Unterhaltungen stehen im Eingang unter rundschreiben, aber Speicher.wartet_auf_mich() liefert beide, mit fuer_claude=True ebenfalls, und heute()["wartet_auf_mich"] zeigt dieselben beiden (anzahl 2). Diese Wege lesen nicht _bereich/regel_bereich. (b) Probelauf: Regel geltend, absender_persoenlich(Brandt, True): Regel bleibt geltend (eine Regel in regeln()), Bereiche wartet/wartet nur durch Vorrang der Festlegung; absender_persoenlich(Brandt, False): Regel lebt ohne neue Wahl wieder auf (beide rundschreiben, 1 Regel). (c) regel_anlegen(9999, ...) wirft unbekannt (404), der Test test_dienst_ablehnungen verlangt ausdrücklich 404; Spec AC-3 nennt für einen unbekannten Handgriff 400 regel_ohne_handgriff. Gruppen: regel_bereich schliesst gruppe aus, Gruppen bleiben, wo sie sind.
Code reference: inbox/speicher.py:3256
Code reference: inbox/speicher.py:3161
Code reference: inbox/speicher.py:3535
Code reference: inbox/dienst.py:755
Code reference: inbox/texte_de.py:99
Code reference: inbox/texte_en.py:99

## Herkunft der Vorbedingungen

<!-- vom Prüfer auszufüllen, siehe `precondition_origins.py` -->

kein Sprachprofil konfiguriert (precondition_origins.default_lang); keine Tabelle vom Orchestrator mitgegeben, keine verdächtigen Zeilen.

## Verdict
**BROKEN**

Tests: 3016 passed, 0 failed, 573 übersprungen (qa_gate --run, 997 s). Befunde: F001 Regel wirkt nicht auf Wartet auf dich in Heute, /api/offen/wartet-auf-mich und Konnektor (AC-2). F002 unbekannter Handgriff liefert 404 unbekannt statt 400 regel_ohne_handgriff (AC-3). F003 Festlegung über absender_persoenlich hebt Regel nicht auf, Regel lebt nach Aufheben der Festlegung ohne neue Wahl wieder auf (AC-5).

## Geprüfte Dateien

- sha256:5036950f484c8229e11d9e2f3926b30a5535812ae511e7fbc6a5101c5addf014  inbox/dienst.py
- sha256:3e7c926baba2536bc54b94583dd4e1e5f7b3d6fedfded2e8be6c58f0870d78e2  inbox/speicher.py
- sha256:ef19ec715ff595968fa81f29f4783b3a0b057a75aa681dec2c007d38394e59d0  inbox/texte_de.py
- sha256:ebecbc15d53b8e48d9c452502a699733f58a6061b85964d3e75905bb76c2ad8c  inbox/texte_en.py

## Prüfbasis

- base: c0786c897c35b8eb59b881faa0b80efc3c442eab
- blob:0f4327bc115e8320f7bd3e43aa452f1433a030cc  inbox/dienst.py
- blob:fea95cdad9cc064d5a6d4378dd15e082e3e5e784  inbox/speicher.py
- blob:b610053533249ca81c796f824635d4a3987a7026  inbox/texte_de.py
- blob:7bd994ce0b82d5023beedec9f32b3866739a7c4c  inbox/texte_en.py
- fp:ec63e3514fb5037323c6a28952012a6ad70a488112f75355e7012b49a5e8ba97  inbox/dienst.py
- fp:606598cd92964afe2fc13dd1707fda91a6f62595ac62838f433bc81fa3cbf5f5  inbox/speicher.py
- fp:7f4c902a505d1d5bd6d5b6905128c84c59792dc10edd6eeee4c04c8df49f5647  inbox/texte_de.py
- fp:9c76fd2ea1c2057718ac97db53ca67cb5f55d69b6a3ce8724a3a54901739a2f9  inbox/texte_en.py
