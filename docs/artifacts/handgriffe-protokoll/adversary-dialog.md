# Adversary Dialog — handgriffe-protokoll
Spec: docs/specs/fast/handgriffe-protokoll.md
Datum: 2026-12-25 12:48

## Checkliste
- [x] **AC-1:** Given eine Unterhaltung im Eingang / When einer der sieben Handgriffe (erledigt, spaeter, nicht_persoenlich, doch_persoenlich, wichtig, original_antworten, stimmt_nicht) ausgeführt wird / Then entsteht genau ein Eintrag mit Zeit, Absender, Konto, Kanal, Betreff-Muster und der Angabe, ob geantwortet wurde.
- [x] **AC-2:** Given ein Protokolleintrag / When er gespeichert wird / Then enthält er nie Nachrichtentext, der Betreff nur als Muster (ohne Antwort-Vorsatz, kleingeschrieben, Ziffern als #, höchstens 60 Zeichen).
- [x] **AC-3:** Given Unterhaltungen werden geöffnet, gelesen oder aufgelistet / When keine Handgriff-Aktion erfolgt / Then entsteht kein Eintrag, und eine unbekannte Art wie "oeffnen" wird mit handgriff_art abgelehnt.
- [x] **AC-4:** Given ein Handgriff mit Wirkung (erledigt, doch_persoenlich, nicht_persoenlich) / When er zurückgenommen wird / Then wird die Wirkung aufgehoben und der Eintrag als zurückgenommen markiert, aber nicht gelöscht; eine zweite Rücknahme wird mit handgriff_zurueck abgelehnt.
- [x] **AC-5:** Given das bisherige Abhaken und Aufheben von Hand (unterhaltung_erledigt, absender_persoenlich) / When es benutzt wird / Then protokolliert es selbst und Rückgängig nimmt den alten Eintrag zurück, statt einen neuen anzulegen.
- [x] **AC-6:** Given der Dienst / When POST /api/unterhaltungen/{id}/handgriff, POST /api/handgriffe/{id}/zurueck oder GET /api/handgriffe aufgerufen wird / Then rufen sie dieselben Speicher-Methoden, lehnen Falsches mit 400, Unbekanntes mit 404 und fehlende Sitzung mit 401 ab, und die Liste ist neueste zuerst mit Seitenmarke.
- [x] **AC-7:** Given eine bestehende Datenbank der Vorstufe / When sie geöffnet wird / Then wird sie ohne Verlust auf Stufe 24 migriert und die Tabelle handgriffe ist leer; docs/datenmodell.md beschreibt sie.

## Dialog

### Runde 1
**Adversary:** **Adversary:** Gesamtlauf (Python aus Haupt-.venv, da die Arbeitskopie kein .venv hat, deshalb scheiterte qa_gate --run mit Exit 127): 1 failed, 2245 passed, 481 skipped (docs/artifacts/handgriffe-protokoll/test-run-output.txt). Probe-Skripte in /private/tmp/claude-501/s/348826453879/scratchpad (probe2/3/4.py, mig.py, dienst.py).

Finding:
  ID: F001
  Severity: HIGH
  Category: regression
  Code reference: tests/test_nachschlagen.py:429
  Description: test_stufe_6_kommt_zu_einer_vorhandenen_datei_der_stufe_5 schliesst spaetere, leer angelegte Tabellen aus; handgriffe fehlt in der Ausnahmemenge (Zeile 429-431), die Datei ist nicht angepasst.
  Spec requirement: Definition of Done — alle Tests gruen (ganze Reihe)
  Conflict: AssertionError "Left contains 1 more item: {'handgriffe': []}". Isoliert reproduziert (Runde 2).
  Remediation: "handgriffe" in die Menge in tests/test_nachschlagen.py:429-431 aufnehmen.

Finding:
  ID: F002
  Severity: MEDIUM
  Category: edge_case
  Code reference: inbox/speicher.py:3004
  Description: handgriff_zuruecknehmen hebt bei art=erledigt die Wirkung per DELETE FROM erledigt WHERE unterhaltung_id (Zeile 3013-3015), ohne zu pruefen, dass der Eintrag noch der geltende ist. Ein veralteter Eintrag e1 bleibt nach neuer eingehender Nachricht offen (zurueck NULL, _handgriff_offen/handgriff Zeile 2983ff legt fuer das neue Abhaken e2 an).
  Spec requirement: AC-4 — Wirkung des zurueckgenommenen Handgriffs aufheben
  Conflict: Repro (probe2.py): erledigt (e1), neue Nachricht, erledigt (e2), Rücknahme e1 -> erledigt wird False, e2 bleibt im Protokoll als geltend (zurueck NULL). Rücknahme des alten Eintrags hebt die Wirkung des neuen auf, Protokoll und Zustand laufen auseinander.
  Remediation: Beim neuen Abhaken geltende, abgelaufene Eintraege der Art als zurueckgenommen schliessen oder Rücknahme nur wirken lassen, wenn der Eintrag der juengste offene ist bzw. erledigt-Zeile zu seiner Nachricht gehoert.

Finding:
  ID: F003
  Severity: LOW
  Category: edge_case
  Code reference: inbox/speicher.py:2947
  Description: absender_persoenlich fuer eine Kennung ohne Nachrichten schreibt Eintrag mit unterhaltung=NULL, konto=NULL, kanal='' (Zeile 2947-2962).
  Spec requirement: AC-1 — Eintrag mit Konto und Kanal
  Conflict: Kanal und Konto leer (probe3.py: [('doch_persoenlich', None, "''", None)]); Kanal liesse sich aus der Kennungsart ableiten.
  Remediation: Kanal aus kennungen.art ableiten oder Fall in der Spec festhalten.

Finding:
  ID: F004
  Severity: LOW
  Category: edge_case
  Code reference: inbox/speicher.py:2972
  Description: _von_hand behandelt jeden offenen Eintrag des Gegenteils als Rückgängig, auch wenn er ohne Wirkung war (nicht_persoenlich bei nicht persoenlichem Absender, wirkung 0). Festlegen von Hand markiert ihn nur als zurueckgenommen und legt keinen doch_persoenlich-Eintrag an (probe2.py: [('nicht_persoenlich', True), ('doch_persoenlich', True)] bei festlegen).
  Spec requirement: AC-5 — Rückgängig nimmt den alten Eintrag zurueck
  Conflict: Spec-Klarstellung noetig: Soll ein Festlegen nach wirkungslosem Gegenteil als eigener Handgriff zaehlen?
  Remediation: Spec klaeren; sonst nur Eintraege mit wirkung = 1 zurücknehmen.

Beweise je Punkt (Runde 1):
- AC-2: probe1 (betreff_muster): 'Re: Re: Fwd: Plan 2026' -> 'plan #'; 'RE[2]: Foo' -> 'foo'; 'ÄÖÜ ß STRASSE 12' -> 'äöü ß strasse #'; arabisch-indische und Vollbreite-Ziffern -> #; 100x 'x' -> 60 Zeichen; Zeilenumbruch/Tabs zusammengefasst; SQL-Text als Datenwert. Zeile mit Text 'GEHEIMTEXT quark 4711': kein Treffer in allen Spalten (dump aller 7 Zeilen).
- AC-3: unterhaltung(), unterhaltungen(), wartet_auf_mich, heute, ueberblick: Zeilenzahl 7 vorher/nachher; Arten 'oeffnen', None, 5, Liste, dict, '', bytes, 'ERLEDIGT', ' erledigt' -> handgriff_art.
- AC-4: Rücknahme erledigt -> erledigt False, Eintrag bleibt (zurueck gesetzt); zweite -> handgriff_zurueck; 9999/0/-1/'x'/True -> unbekannt; wichtig ohne Wirkung zuruecknehmbar; doch_persoenlich -> Absender wieder nicht persoenlich; Claude -> nur_ich. Nach Loeschen von Unterhaltung/Konto bleibt Eintrag (Verweis NULL), Rücknahme ok; nach Zusammenlegen zweier Faden-Unterhaltungen zeigen alle Eintraege auf die bleibende, Rücknahme wirkt.
- AC-5: 2x Abhaken -> 1 Eintrag; Aufheben markiert ihn; nochmal Abhaken -> neuer Eintrag; Handgriff erledigt bei bereits erledigt -> derselbe Eintrag (kein Doppel); doch_persoenlich 2x -> derselbe Eintrag.
- AC-6: probe dienst.py: ohne/falscher Schluessel 401 auf allen drei Wegen und 0 Eintraege; art oeffnen/Liste/None/1/leer/Zusatzfeld/kaputtes JSON -> 400; Nummern 9999/0/abc/-1/1.5/SQL/zu lang -> 404; Liste anzahl=2 -> [5,4] weiter, Folgeseite [3,2]; anzahl 0/-1/abc/1000, vor=x, art-Injektion, unterhaltung-Injektion, doppelte Parameter -> 400; Tabelle danach intakt (5 Zeilen).
- AC-7: mig.py: echte Stufe-23-Datei mit dem Code von HEAD (git archive) erzeugt, mit neuem Code geoeffnet: user_version 24, alle 23-Stufen-Tabellen identisch (verlust: []), handgriffe leer, foreign_key_check leer, integrity ok, zweites Oeffnen stabil, Abhaken aus alter Zeit wirkt, Aufheben ohne Alt-Eintrag legt keinen an. docs/datenmodell.md:176 beschreibt die Tabelle.
- AC-1: alle sieben Arten je genau ein Eintrag mit Zeit, Absender (nie eigene), Konto, Kanal, Muster, geantwortet (False/True nach eigener Antwort).
- Nur lesende Quellen: git diff beruehrt keine Quellen-/Konnektor-Dateien; grep handgriff nur in speicher, dienst, texte_de/en.
**Implementierer:** n/a

### Runde 2
**Adversary:** Gegenprobe. F001 isoliert (pytest tests/test_nachschlagen.py::test_stufe_6...): reproduziert, 1 failed, 79 passed bei test_handgriffe + test_speicher; grep -c handgriffe tests/test_nachschlagen.py = 0. F002 mit Zusatzkontrolle: nach Rücknahme von e1 Liste zeigt (2 erledigt offen, 1 zurueckgenommen) bei erledigt=False. Migration (riskantester Punkt) zweimal geoeffnet, stabil. Rücknahme-Randfaelle (doppelt, unbekannt, nach Loeschen, nach Zusammenlegen, Claude) erneut ohne weiteren Befund. Kein Befund aus Runde 1 widerlegt.
**Implementierer:** keine Antwort (Prüfung ohne Rückfrage).

### Nachprüfung (nach Behebung F001 bis F004)
**Adversary:** Probe-Skript /private/tmp/claude-501/s/348826453879/scratchpad/nach.py, Ausgabe:
- F001: tests/test_nachschlagen.py:431 enthält jetzt "handgriffe" in der Ausnahmemenge; Ergebnis des Gesamtlaufs siehe Verdict.
- F002 behoben: erledigt (e1), neue Nachricht, erledigt (e2) -> Liste [(2, erledigt, offen), (1, erledigt, zurückgenommen)]; Rücknahme von e1 -> handgriff_zurueck, erledigt bleibt True; Rücknahme von e2 -> erledigt False. Gleiches Bild auf dem Hand-Weg (unterhaltung_erledigt zweimal mit Nachricht dazwischen). Handgriff erledigt bei Hand-Abhaken legt keinen Doppeleintrag an (id 1, 1 Eintrag). Code: inbox/speicher.py _handgriff_eintragen schliesst ältere geltende erledigt-Einträge.
- F003 behoben: absender_persoenlich ohne Nachrichten ergibt kanal 'mail' (unterhaltung/konto bleiben leer, wie erlaubt).
- F004 behoben: wirkungsloses nicht_persoenlich, dann Festlegen von Hand -> neuer doch_persoenlich-Eintrag, der alte bleibt offen und unberührt; Aufheben schliesst den doch-Eintrag. Mit Wirkung: Festlegen -> nicht_persoenlich zurückgenommen (Rückgängig), danach Aufheben schliesst doch_persoenlich. Kein Befund.

## Herkunft der Vorbedingungen

kein Sprachprofil konfiguriert (`precondition_origins.default_lang`)

Handgriffe-Spalten: Bedingung davor: Eintrag nur in handgriff()/_von_hand() innerhalb _schreiben(); Test für diesen Weg: tests/test_handgriffe.py::test_jeder_handgriff_erzeugt_genau_einen_eintrag_mit_den_merkmalen und test_altes_abhaken_von_hand_wird_ebenfalls_protokolliert_und_zurueckgenommen.


## Bestätigungen

Confirmation:
  AC: AC-1
  Code reference: inbox/speicher.py:2983
  Evidence: handgriff() schreibt genau einen Eintrag mit allen Merkmalen; belegt durch probe2 und sieben Arten.
  Status: CONFIRMED

Confirmation:
  AC: AC-2
  Code reference: inbox/regeln.py:75
  Evidence: betreff_muster nach Probelauf mit Unicode/Ziffern/>60 Zeichen korrekt; kein Nachrichtentext in handgriffe.
  Status: CONFIRMED

Confirmation:
  AC: AC-3
  Code reference: inbox/speicher.py:2983
  Evidence: Whitelist HANDGRIFF_ARTEN lehnt jede unbekannte Art mit handgriff_art ab; Lesen erzeugt keine Zeile.
  Status: CONFIRMED

Confirmation:
  AC: AC-4
  Code reference: inbox/speicher.py:3004
  Evidence: Rücknahme markiert statt zu loeschen, zweite -> handgriff_zurueck. Einschraenkung F002 (veralteter Eintrag).
  Status: CONFIRMED

Confirmation:
  AC: AC-5
  Code reference: inbox/speicher.py:2972
  Evidence: _von_hand schliesst Gegenteil statt Neueintrag; Einschraenkung F004.
  Status: CONFIRMED

Confirmation:
  AC: AC-6
  Code reference: inbox/dienst.py:553
  Evidence: 401/400/404 und Seitenmarke im Probelauf belegt; dieselben Speicher-Methoden.
  Status: CONFIRMED

Confirmation:
  AC: AC-7
  Code reference: inbox/speicher.py:483
  Evidence: Migration Stufe 23 -> 24 ohne Verlust belegt (mig.py); docs/datenmodell.md:176.
  Status: CONFIRMED

Confirmation:
  AC: Texte
  Code reference: inbox/texte_de.py:93
  Evidence: Fehlertexte de vorhanden.
  Status: CONFIRMED

Confirmation:
  AC: Texte
  Code reference: inbox/texte_en.py:93
  Evidence: Fehlertexte en vorhanden.
  Status: CONFIRMED

## Verdict
═══════════════════════════════════════
VERDICT: VERIFIED
═══════════════════════════════════════
Nachprüfung: F001 bis F004 behoben und belegt (siehe Nachprüfung). Gesamtlauf mit .venv der Arbeitskopie: 2249 passed, 0 failed, 481 übersprungen (Ausgabe unter docs/artifacts/handgriffe-protokoll/test-run-output.txt nach qa_gate --run). Regressionen: keine. Checkliste: 7/7 bewiesen. Die frühere Runde-1-Feststellung (BROKEN) ist durch die Nachprüfung überholt.

## Geprüfte Dateien

- sha256:188b4f9128b654a97b5337449f614aa390117fd28027fafe5882b357b0b2e468  inbox/dienst.py
- sha256:c246c7345baf3d47a574cf11e70ffa3a5a79e56fa53bd18f388e045a58153026  inbox/regeln.py
- sha256:559e8a13d348a354adf50187e9d77050660f2c022dfa8ddecdd453cbd532843e  inbox/speicher.py
- sha256:1a60ed4c5cc3ade4b57041b61c68e3b8b10f921502e263c208c8fc902c5afb91  inbox/texte_de.py
- sha256:67a31aa173ed3882be08f6bb724815c45a692cc661d24a30d5a2c58c85a7403d  inbox/texte_en.py
- sha256:ef83613c8f63c70ea41a217c2ec90dc423e3a9f01932f43a368190c7ff64b44a  tests/test_nachschlagen.py

## Prüfbasis

- base: 1ae634b08fbf08c24035d0b0a973e70800d76a08
- blob:70a835f67f0239cb61b79deee0624961780a45b3  inbox/dienst.py
- blob:c9c683c05c8057a58bf19735cf9cd0b5c6229c82  inbox/regeln.py
- blob:b0e3dbe16c35d00ce3642bff6ac53b840e9f978d  inbox/speicher.py
- blob:66eb347880486a1b0588acc37a46ae7c96e7dab6  inbox/texte_de.py
- blob:6ce4f02adc20617d2383100bde1053510201c0e7  inbox/texte_en.py
- blob:eecb6142c21ad4d09dd6cd89ee3949fa6ff53e86  tests/test_nachschlagen.py
- fp:30ac53e61c8b04b2857f962dc07ed8456d1a7b1cf652327201dcba7eced31f3d  inbox/dienst.py
- fp:31c91ea0278c632489dd648585db98be268602086e4f4366deef7bb74aef5d80  inbox/regeln.py
- fp:57fbd9d0c07efc7df37212555368339bad575eea293660da431bdcc6364dc45e  inbox/speicher.py
- fp:dd45624deedcf1b6edfcb47e00c0dee8825b0dcaf4c654e1bed88fc8de2e4d7e  inbox/texte_de.py
- fp:21ee9e07970327296980f2b45c6da71bbd8f615d43ca58f237d6b64ef08d2b88  inbox/texte_en.py
- fp:4e24380e35877c854059feebb508a4bef0c35c3895a98b3e2f0336f44f52f249  tests/test_nachschlagen.py

## Geprüfte Dateien

- sha256:188b4f9128b654a97b5337449f614aa390117fd28027fafe5882b357b0b2e468  inbox/dienst.py
- sha256:c246c7345baf3d47a574cf11e70ffa3a5a79e56fa53bd18f388e045a58153026  inbox/regeln.py
- sha256:559e8a13d348a354adf50187e9d77050660f2c022dfa8ddecdd453cbd532843e  inbox/speicher.py
- sha256:1a60ed4c5cc3ade4b57041b61c68e3b8b10f921502e263c208c8fc902c5afb91  inbox/texte_de.py
- sha256:67a31aa173ed3882be08f6bb724815c45a692cc661d24a30d5a2c58c85a7403d  inbox/texte_en.py
- sha256:ef83613c8f63c70ea41a217c2ec90dc423e3a9f01932f43a368190c7ff64b44a  tests/test_nachschlagen.py

## Prüfbasis

- base: 1ae634b08fbf08c24035d0b0a973e70800d76a08
- blob:70a835f67f0239cb61b79deee0624961780a45b3  inbox/dienst.py
- blob:c9c683c05c8057a58bf19735cf9cd0b5c6229c82  inbox/regeln.py
- blob:b0e3dbe16c35d00ce3642bff6ac53b840e9f978d  inbox/speicher.py
- blob:66eb347880486a1b0588acc37a46ae7c96e7dab6  inbox/texte_de.py
- blob:6ce4f02adc20617d2383100bde1053510201c0e7  inbox/texte_en.py
- blob:eecb6142c21ad4d09dd6cd89ee3949fa6ff53e86  tests/test_nachschlagen.py
- fp:30ac53e61c8b04b2857f962dc07ed8456d1a7b1cf652327201dcba7eced31f3d  inbox/dienst.py
- fp:31c91ea0278c632489dd648585db98be268602086e4f4366deef7bb74aef5d80  inbox/regeln.py
- fp:57fbd9d0c07efc7df37212555368339bad575eea293660da431bdcc6364dc45e  inbox/speicher.py
- fp:dd45624deedcf1b6edfcb47e00c0dee8825b0dcaf4c654e1bed88fc8de2e4d7e  inbox/texte_de.py
- fp:21ee9e07970327296980f2b45c6da71bbd8f615d43ca58f237d6b64ef08d2b88  inbox/texte_en.py
- fp:4e24380e35877c854059feebb508a4bef0c35c3895a98b3e2f0336f44f52f249  tests/test_nachschlagen.py
