# Adversary Dialog — handgriffe-protokoll
Spec: docs/specs/fast/handgriffe-protokoll.md
Datum: 2026-12-25 13:24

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
**Adversary:** Nachprüfung nach Aufsetzen auf Hauptstand (Commit 2912018; Entwürfe #119 belegen Stufe 24, Handgriffe jetzt Stufe 25; "Stufe 24" der Spec gelesen als "nächste freie Stufe"). Skripte im Scratchpad /private/tmp/claude-501/s/348826453879/scratchpad (mig2.py, nach.py, probe2/3/4.py, dienst.py).
1. Migration mit echtem Code: Stufe-24-Datei mit git archive a1af689 (origin/main) erzeugt (Konto, Kennungen, 3 Nachrichten, Abhaken, persönlicher Absender), mit neuem Code geöffnet: user_version 25, alle bisherigen Tabellen unverändert (verlust: []), einzige neue Tabelle handgriffe, leer; entwuerfe unberührt und leer; foreign_key_check leer, integrity ok; altes Abhaken wirkt, Aufheben legt keinen Eintrag an; zweites Öffnen stabil. Stufe-23-Datei (git archive 1ae634b) bis 25: user_version 25, verlust [], neue Tabellen entwuerfe und handgriffe, beide leer, gleiche Ergebnisse.
2. AC-1 bis AC-7 neu belegt: nach.py (F002 bis F004 weiter behoben), probe3/4 und dienst.py unverändert ohne Fehler (400/401/404, Seitenmarke, Zusammenlegen); probe2 bricht nur an der Stelle ab, an der die Rücknahme des veralteten Eintrags jetzt richtig mit handgriff_zurueck abgelehnt wird (gewolltes Verhalten nach F002). Verzahnung: pytest tests/test_handgriffe.py tests/test_entwuerfe.py tests/test_nachschlagen.py tests/test_speicher.py tests/test_dienst.py -> 263 passed; tests/test_senden.py tests/test_senden_schnittstelle.py tests/test_entwurf_pruefung.py -> 55 passed. Die Gesamtreihe läuft der Auftraggeber über das Gate.
Kein neuer Befund.

Confirmation:
  AC: AC-1
  Code reference: inbox/speicher.py:3011
  Evidence: handgriff() schreibt genau einen Eintrag mit allen Merkmalen; nach Rebase unverändert belegt.
  Status: CONFIRMED

Confirmation:
  AC: AC-2
  Code reference: inbox/regeln.py:75
  Evidence: betreff_muster unverändert; kein Nachrichtentext im Protokoll.
  Status: CONFIRMED

Confirmation:
  AC: AC-3
  Code reference: inbox/speicher.py:3011
  Evidence: Whitelist der Arten, Lesen erzeugt keine Zeile.
  Status: CONFIRMED

Confirmation:
  AC: AC-4
  Code reference: inbox/speicher.py:3032
  Evidence: Rücknahme markiert, zweite abgelehnt; veralteter Eintrag wird nicht mehr zurückgenommen (F002).
  Status: CONFIRMED

Confirmation:
  AC: AC-5
  Code reference: inbox/speicher.py:3000
  Evidence: Hand-Weg schließt Gegenteil mit Wirkung, sonst neuer Eintrag (F004).
  Status: CONFIRMED

Confirmation:
  AC: AC-6
  Code reference: inbox/dienst.py:553
  Evidence: 401/400/404, Seitenmarke, neueste zuerst; dienst.py ohne Fehler.
  Status: CONFIRMED

Confirmation:
  AC: AC-7
  Code reference: inbox/speicher.py:501
  Evidence: Migration 23 und 24 auf Stufe 25 ohne Verlust, handgriffe leer; docs/datenmodell.md:188 beschreibt Stufe 25.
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

**Implementierer:** n/a

### Runde 2
**Adversary:** Gegenprobe der riskantesten Punkte (Migration und Rücknahme). Migration beider Ausgangsstufen zweimal geöffnet, stabil, Stufe 25. Rücknahme: veralteter Eintrag -> handgriff_zurueck, geltender Eintrag hebt die Wirkung auf (nach.py). Entwurf- und Senden-Tests (263 und 55) grün, keine Wechselwirkung mit dem Protokoll. Kein Befund widerlegt oder neu.
**Implementierer:** keine Antwort (Prüfung ohne Rückfrage).

## Herkunft der Vorbedingungen

kein Sprachprofil konfiguriert (`precondition_origins.default_lang`)

Handgriffe-Spalten: Bedingung davor: Eintrag nur in handgriff() und _von_hand() innerhalb _schreiben(); Test für diesen Weg: tests/test_handgriffe.py::test_jeder_handgriff_erzeugt_genau_einen_eintrag_mit_den_merkmalen und test_altes_abhaken_von_hand_wird_ebenfalls_protokolliert_und_zurueckgenommen.


## Verdict
═══════════════════════════════════════
VERDICT: VERIFIED
═══════════════════════════════════════
Migration Stufe 24 und 23 auf 25 ohne Verlust, handgriffe leer; AC-1 bis AC-7 gelten weiter; Entwürfe und Senden brechen nicht (263 und 55 passed). Gesamtreihe: Gate durch den Auftraggeber. Checkliste 7/7.

## Geprüfte Dateien

- sha256:188b4f9128b654a97b5337449f614aa390117fd28027fafe5882b357b0b2e468  inbox/dienst.py
- sha256:c246c7345baf3d47a574cf11e70ffa3a5a79e56fa53bd18f388e045a58153026  inbox/regeln.py
- sha256:e37b0b36186d806a8839b02496a671e3f6f0410758ca51cb22102775b7d52090  inbox/speicher.py
- sha256:6d888b514a2aa0e0cb3f2191b4638f44760546feb79223da3f3fdb6274241db4  inbox/texte_de.py
- sha256:a9a5f629e712560a7faed29ef1c19eabc43e5e5a7536225cf116169eb421dd50  inbox/texte_en.py

## Prüfbasis

- base: a1af689d2c5f667607a13d07ac352186e02cda14
- blob:70a835f67f0239cb61b79deee0624961780a45b3  inbox/dienst.py
- blob:c9c683c05c8057a58bf19735cf9cd0b5c6229c82  inbox/regeln.py
- blob:5e9bde890c619eda98c47b3a372b7ef23b4983b5  inbox/speicher.py
- blob:74540afeb93413adf26280a8047ee160f6a2dfd8  inbox/texte_de.py
- blob:0c10ddc66de777d35bc13314505adada8a952989  inbox/texte_en.py
- fp:30ac53e61c8b04b2857f962dc07ed8456d1a7b1cf652327201dcba7eced31f3d  inbox/dienst.py
- fp:31c91ea0278c632489dd648585db98be268602086e4f4366deef7bb74aef5d80  inbox/regeln.py
- fp:08a7739cabd00606a865bc367e48c363b7cede8bc1f20e9f6026a06b8940c3ba  inbox/speicher.py
- fp:dd45624deedcf1b6edfcb47e00c0dee8825b0dcaf4c654e1bed88fc8de2e4d7e  inbox/texte_de.py
- fp:21ee9e07970327296980f2b45c6da71bbd8f615d43ca58f237d6b64ef08d2b88  inbox/texte_en.py

## Geprüfte Dateien

- sha256:188b4f9128b654a97b5337449f614aa390117fd28027fafe5882b357b0b2e468  inbox/dienst.py
- sha256:c246c7345baf3d47a574cf11e70ffa3a5a79e56fa53bd18f388e045a58153026  inbox/regeln.py
- sha256:e37b0b36186d806a8839b02496a671e3f6f0410758ca51cb22102775b7d52090  inbox/speicher.py
- sha256:6d888b514a2aa0e0cb3f2191b4638f44760546feb79223da3f3fdb6274241db4  inbox/texte_de.py
- sha256:a9a5f629e712560a7faed29ef1c19eabc43e5e5a7536225cf116169eb421dd50  inbox/texte_en.py

## Prüfbasis

- base: a1af689d2c5f667607a13d07ac352186e02cda14
- blob:70a835f67f0239cb61b79deee0624961780a45b3  inbox/dienst.py
- blob:c9c683c05c8057a58bf19735cf9cd0b5c6229c82  inbox/regeln.py
- blob:5e9bde890c619eda98c47b3a372b7ef23b4983b5  inbox/speicher.py
- blob:74540afeb93413adf26280a8047ee160f6a2dfd8  inbox/texte_de.py
- blob:0c10ddc66de777d35bc13314505adada8a952989  inbox/texte_en.py
- fp:30ac53e61c8b04b2857f962dc07ed8456d1a7b1cf652327201dcba7eced31f3d  inbox/dienst.py
- fp:31c91ea0278c632489dd648585db98be268602086e4f4366deef7bb74aef5d80  inbox/regeln.py
- fp:08a7739cabd00606a865bc367e48c363b7cede8bc1f20e9f6026a06b8940c3ba  inbox/speicher.py
- fp:dd45624deedcf1b6edfcb47e00c0dee8825b0dcaf4c654e1bed88fc8de2e4d7e  inbox/texte_de.py
- fp:21ee9e07970327296980f2b45c6da71bbd8f615d43ca58f237d6b64ef08d2b88  inbox/texte_en.py
