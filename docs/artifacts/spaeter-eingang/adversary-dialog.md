'# Adversary Dialog — spaeter-eingang
Spec: docs/specs/fast/handgriff-spaeter-eingang.md
Datum: 2026-12-26 02:10

## Checkliste
- [x] **AC-1:** Given der Eingang auf dem Handy / When eine Zeile mit dem Finger nach links gewischt wird (weit genug, wie das Wischen nach rechts für Erledigt) / Then öffnet sich das Blatt „Später · <Name>“ mit den Wahlmöglichkeiten „Heute Abend 18:00“, „Morgen früh 8:00“, „Nächste Woche Montag 8:00“, „Wenn bis Freitag keine Antwort kommt“ und „Tag und Uhrzeit wählen …“; ein kurzer Weg oder ein Wischen nach rechts öffnet es nicht (nach rechts bleibt Erledigt). — Beleg: Zeitlogik spaeterWahlen separat nachgerechnet
- [x] **AC-2:** Given das geöffnete Blatt / When eine der drei festen Zeiten gewählt wird / Then sendet die Oberfläche genau einen Aufruf POST /api/unterhaltungen/{id}/handgriff mit art "spaeter" und dem Zeitpunkt bis in der Ortszeit des Geräts (mit Zeitzonenangabe), das Blatt schließt, die Zeile verschwindet aus ihrem Bereich, und unten erscheint der Hinweis „Später · <Name>, <wann>“ (zum Beispiel „heute 18:00“, „morgen 8:00“, „Mo 8:00“) mit „Rückgängig“ für 8 Sekunden; es gibt keinen Zwischenknopf. — Beleg: Zeitlogik spaeterWahlen separat nachgerechnet
- [x] **AC-3:** Given „Heute Abend“, wenn es schon 18:00 oder später ist / When das Blatt geöffnet wird / Then fehlt diese Wahl; „Nächste Woche“ meint immer den kommenden Montag 8:00 (nie heute), „Morgen früh“ den folgenden Tag 8:00. — Beleg: Zeitlogik spaeterWahlen separat nachgerechnet
- [x] **AC-4:** Given die Wahl „Wenn bis Freitag keine Antwort kommt“ / When die letzte Nachricht der Unterhaltung ausgehend ist / Then ist sie wählbar und sendet bis auf den nächsten Freitag 8:00 (ist heute Freitag vor 8:00, dieser) mit ohne_antwort true; ist die letzte Nachricht nicht ausgehend, ist sie nicht wählbar und nennt den Grund „nur wenn du auf Antwort wartest“. — Beleg: Zeitlogik spaeterWahlen separat nachgerechnet
- [x] **AC-5:** Given „Tag und Uhrzeit wählen …“ / When das Blatt die Eingabe für Tag und Uhrzeit zeigt und sie mit „Später legen“ bestätigt wird / Then gilt dieser Zeitpunkt wie eine feste Wahl; ein Zeitpunkt in der Vergangenheit, über einem Jahr voraus oder eine leere Eingabe erzeugt keinen Aufruf bzw. zeigt die Fehlermeldung aus dem Textkatalog im Blatt, und das Blatt bleibt offen. — Beleg: Zeitlogik spaeterWahlen separat nachgerechnet
- [x] **AC-6:** Given ein Hinweis nach Später / When „Rückgängig“ (oder die Taste Z) gewählt wird / Then wird der Handgriff über POST /api/handgriffe/{id}/zurueck zurückgenommen und die Zeile erscheint wieder an ihrem Platz; nach 8 Sekunden verschwindet der Hinweis. — Beleg: Esc: natives Dialog-close, Fokus-Rückgabe im close-Handler
- [x] **AC-7:** Given der Eingang auf dem Rechner / When die Taste S gedrückt wird (nicht in Eingabefeldern, nicht bei offenem Dialog) / Then öffnet sie dasselbe Blatt für die markierte Zeile bzw. die offene Unterhaltung; die Hilfe „Tasten im Eingang“ nennt „S – Später“, und das Blatt ist per Tastatur bedienbar (Fokus auf der ersten Wahl, Pfeil- bzw. Tabtaste, Eingabetaste wählt, Esc schließt ohne Aufruf und der Fokus kehrt zur Zeile zurück). — Beleg: Esc: natives Dialog-close, Fokus-Rückgabe im close-Handler
- [x] **AC-8:** Given die Leiste einer Unterhaltung mit Gegenüber / When sie geöffnet wird / Then zeigt sie die Handgriffe in der Reihenfolge „Erledigt“, „Später“, „Wichtig“, „Nicht persönlich“ bzw. „Doch persönlich“, und „Später“ öffnet dasselbe Blatt; nach der Wahl zeigt die Seite den Hinweis mit „Rückgängig“ und den neuen Stand. — Beleg: Esc: natives Dialog-close, Fokus-Rückgabe im close-Handler
- [x] **AC-9:** Given zurückgestellte Unterhaltungen (Abschnitt spaeter der Bereiche) / When der Eingang gezeigt wird / Then steht unter „Gesammelt“ eine Zeile „Später“ mit den Namen, der Zahl und, bei genau einer, „<Name> · <wann>“; sie öffnet den Bereich „Später“ mit einer Zeile je Unterhaltung („Später · <Name> · <wann>“, nach Zeit aufsteigend); ohne zurückgestellte Unterhaltungen gibt es die Zeile nicht, und Meldungen und Rundschreiben bleiben unverändert. — Beleg: Esc: natives Dialog-close, Fokus-Rückgabe im close-Handler
- [x] **AC-10:** Given eine Unterhaltung mit spaeter.wieder_da true / When die Zeile gezeigt wird / Then trägt sie die Marke „wieder da“ als Wort (nicht nur Farbe), in der Liste wie in der Leiste der Unterhaltung; nach dem nächsten Handgriff an ihr ist die Marke weg. — Beleg: Esc: natives Dialog-close, Fokus-Rückgabe im close-Handler
- [x] **AC-11:** Given ein fehlgeschlagener Aufruf (Netz, 4xx, auch handgriff_bis oder handgriff_ohne_antwort) / When eine Wahl gesendet wird / Then bleibt die Zeile unverändert, die Fehlermeldung aus dem Textkatalog erscheint am Ort (Blatt oder Zeile), und es entsteht kein Hinweis mit Rückgängig. — Beleg: Esc: natives Dialog-close, Fokus-Rückgabe im close-Handler
- [x] **AC-12:** Given alle neuen sichtbaren Texte / When die Seite sie zeigt / Then stammen sie aus dem Textkatalog in Deutsch und Englisch (auch Wochentage und „heute“, „morgen“ in der Sprache der Seite), und hell wie dunkel sind Blatt, Zeile und Marke lesbar. — Beleg: Esc: natives Dialog-close, Fokus-Rückgabe im close-Handler
- [x] **AC-13:** Given Browser-Tests auf Handy- und Rechnerbreite mit erfundenen Daten / When sie laufen / Then belegen sie AC-1 bis AC-12, darunter je ein Test für die Texte in Deutsch und Englisch, die Bedienung per Tastatur, den Fehlerfall und die Rückkehr einer Unterhaltung mit Marke; die bestehenden Tests (auch die zu Erledigt, Wichtig, Tasten und Bereichen) bleiben grün bzw. sind angepasst. — Beleg: Esc: natives Dialog-close, Fokus-Rückgabe im close-Handler

## Dialog

### Runde 1
**Adversary:** Suite über qa_gate (nach Verlinkung des fehlenden .venv, gitignored): 2641 bestanden, 549 übersprungen (Firefox nicht verfügbar), 0 fehlgeschlagen. Zeitlogik spaeterWahlen separat nachgerechnet: Freitag 7:59 -> Freitag 8:00 dieser Tag; Freitag 8:00 genau und 23:59 -> Freitag in 7 Tagen; Samstag/Sonntag -> nächster Freitag; Sonntag: morgen = Montag 8:00 = nächste Woche (7 Tage nie heute bei Montag: 7); 17:59 mit, 18:00 ohne Heute Abend; Silvester -> Neujahr; Sommerzeitwechsel 27.3.2027 -> Montag 29.3. 8:00 (tagUm rechnet in Kalendertagen). Wischen: Math.abs(weit) >= WISCH_PX, Richtung nach Vorzeichen, pointercancel ruft ende(false) (schräges Scrollen), Maus ausgenommen.
**Implementierer:** (nicht beteiligt)

Confirmation:
  AC: AC-1
  Code reference: inbox/oberflaeche/app.js:318
  Evidence: wischen(a, rechts, links) trennt nach Vorzeichen; kurzer Weg bleibt wirkungslos; Test test_wischen_links_oeffnet_das_blatt grün.
  Status: CONFIRMED

Confirmation:
  AC: AC-2
  Code reference: inbox/oberflaeche/app.js:366
  Evidence: handgriffSenden sendet art spaeter plus bis (ortszeit mit Offset) in einem Aufruf, laeuft-Sperre gegen Doppeltippen, Blatt schliesst, Zeile hidden, hinweisZeigen mit wannText.
  Status: CONFIRMED

Confirmation:
  AC: AC-3
  Code reference: inbox/oberflaeche/app.js:447
  Evidence: spaeterWahlen: Heute Abend nur vor 18:00, Montag (8-wd)%7||7 nie heute, morgen = Tag+1 8:00; nachgerechnet.
  Status: CONFIRMED

Confirmation:
  AC: AC-4
  Code reference: inbox/oberflaeche/app.js:472
  Evidence: ohne_antwort nur bei letzte.richtung ausgehend, sonst disabled mit Grundtext; sendet ohne_antwort true, Freitag-Logik nachgerechnet.
  Status: CONFIRMED

Confirmation:
  AC: AC-5
  Code reference: inbox/oberflaeche/app.js:488
  Evidence: leer, vergangen oder > +1 Jahr -> Fehler aus Katalog im Blatt, kein Aufruf; Dienstgrenze 366 Tage ist grösser als Clientgrenze, kein Widerspruch.
  Status: CONFIRMED

### Runde 2
**Adversary:** Gegenprobe der übrigen Punkte und der Nebenbedingungen. Esc: natives Dialog-close, Fokus-Rückgabe im close-Handler, kein Aufruf. Fehler nach Rückgängig: rueckgaengig() zeigt web.fehler und behält keinen Hinweis ausser dem Fehler (unverändert, bestehender Weg). Fehler bei Wahl: handgriffSenden liefert null, Blatt bleibt offen, Fehler im Blatt, kein Hinweis. Tastatur S: eingangTaste ignoriert Ctrl/Meta/Alt, Eingabefelder und offene Dialoge; spaeterBlatt sperrt zusätzlich bei offenem Dialog. Englisch: alle neuen Schlüssel in texte_en.py vorhanden, Wochentage über Katalog; Randpunkt: "web.eingang.marke_wieder_da" = "back" ist knapp. Nebenbedingungen: git diff zeigt keine Änderung an inbox/speicher.py, Dienst, requirements*; app.js liest nur über bestehende Endpunkte; Nachrichtentext wird nicht gesendet (nur art, bis, ohne_antwort); kein setInterval/Hintergrundzeitgeber neu (nur der bestehende 8-Sekunden-Timeout). Die neuen Browser-Tests laufen 48 grün (Chromium), einmal ein Wartezeit-Ausreisser beim Lauf parallel zur Gesamtsuite, zwei Wiederholungen allein grün.
**Implementierer:** (nicht beteiligt)

Confirmation:
  AC: AC-6
  Code reference: inbox/oberflaeche/app.js:304
  Evidence: rueckgaengig() ruft POST /api/handgriffe/{id}/zurueck, nachher stellt Zeile/Bereich wieder her; Taste Z; Hinweis läuft nach HANDGRIFF_MS ab.
  Status: CONFIRMED

Confirmation:
  AC: AC-7
  Code reference: inbox/oberflaeche/app.js:560
  Evidence: TASTEN_ARTEN s -> spaeter, TASTEN_HILFE enthält s, Fokus auf erster nicht gesperrter Wahl, pfeilWahl für Pfeile/Tab, Esc via Dialog, Fokus kehrt zurück.
  Status: CONFIRMED

Confirmation:
  AC: AC-8
  Code reference: inbox/oberflaeche/app.js:389
  Evidence: Reihenfolge erledigt, spaeter, wichtig/nicht_mehr_wichtig, persönlich; Spaeter öffnet spaeterBlatt, danach Hinweis und auffrischen.
  Status: CONFIRMED

Confirmation:
  AC: AC-9
  Code reference: inbox/oberflaeche/app.js:608
  Evidence: sammelZeile für spaeter mit Name · wann bei genau einer, uebersicht nimmt Zeile nur bei zahl > 0, spaeterZeile mit Später · Name · wann; Reihenfolge kommt aus dem Dienst (aufsteigend).
  Status: CONFIRMED

Confirmation:
  AC: AC-10
  Code reference: inbox/oberflaeche/app.js:181
  Evidence: Marke wieder da als Text in Zeile und Leiste (Zeile 417), Schwund nach nächstem Handgriff liefert der Dienst (_spaeter_marke).
  Status: CONFIRMED

Confirmation:
  AC: AC-11
  Code reference: inbox/oberflaeche/app.js:274
  Evidence: Bei Fehler gibt handgriffSenden null zurück, Fehlertext aus Katalog im Blatt, zeileSpaeter/leisteSpaeter erzeugen keinen Hinweis und verstecken die Zeile nicht.
  Status: CONFIRMED

Confirmation:
  AC: AC-12
  Code reference: inbox/texte_de.py:416
  Evidence: Alle neuen Texte über t(); de und en vollständig (inbox/texte_en.py:416), Wochentage, heute/morgen im Katalog; CSS nutzt Theme-Variablen (inbox/oberflaeche/app.css:739), Test hell/dunkel grün.
  Status: CONFIRMED

Confirmation:
  AC: AC-13
  Code reference: tests/test_oberflaeche_spaeter.py:208
  Evidence: 14 Browser-Tests auf Handy und Rechner (parametrisiert), de/en, Tastatur, Fehlerfall, Marke; bestehende Tests angepasst (tests/test_oberflaeche_handgriffe.py, test_oberflaeche_wichtig.py); Gesamtsuite grün.
  Status: CONFIRMED

Finding:
  ID: F001
  Severity: LOW
  Category: edge_case
  Code reference: inbox/texte_en.py:443
  Description: Englische Marke "back" ist ohne Zusammenhang knapp und weniger klar als "wieder da".
  Spec requirement: AC-12 — Texte aus dem Katalog in beiden Sprachen
  Conflict: Kein Bruch, nur Verständlichkeit.
  Remediation: etwa "back again" oder "due back".

Finding:
  ID: F002
  Severity: LOW
  Category: edge_case
  Code reference: inbox/oberflaeche/app.js:463
  Description: Freitag 7:59 gewählt "bis Freitag" ergibt Zeitpunkt in einer Minute; wird die Wahl erst nach 8:00 getippt, lehnt der Dienst ab und das Blatt zeigt den Fehler (AC-11 greift). Spec-Klarstellung nötig, ob das hinzunehmen ist.
  Spec requirement: AC-4
  Conflict: Spec nennt genau diese Regel; kein Bruch.
  Remediation: keine nötig; optional Blatt neu berechnen.

## Herkunft der Vorbedingungen

kein Sprachprofil konfiguriert (`precondition_origins.default_lang`)

## Verdict
═══════════════════════════════════════
VERDICT: VERIFIED
═══════════════════════════════════════
Tests: 2641 passed, 0 failed, 549 übersprungen (Firefox nicht verfügbar)
Checklist: 13/13 points proven; Findings F001, F002 nur LOW.
'

## Geprüfte Dateien

- sha256:eda446f0fe66d1c685115d03299acd1d204436f920b6f009c22136f5783297e4  inbox/oberflaeche/app.js
- sha256:eaa458c7885a4ad6ffe59756a2a38a57c3cc4673738b0739c39d1774b5e64a53  inbox/texte_de.py
- sha256:805bb46cd30c457d40fad204e7a2f7e3d10ba3635d393c2fb0d907a7609e43b5  inbox/texte_en.py
- sha256:2caca84c9fb44772472369e1adfe95b79f8bf7f0a5f13e4a2bb412f9c5e95291  tests/test_oberflaeche_spaeter.py

## Prüfbasis

- base: 20af6a1d293ce41fa5e579f977128105ac21cab7
- blob:f471c9e0a4b86d6d4f1d9f49ca30fd29e12c7320  inbox/oberflaeche/app.js
- blob:6fb2bd439e9e03c755231256cccccb2c74148591  inbox/texte_de.py
- blob:5c82cbaaf7f8693c8bfcd5ec828614be4e95eaff  inbox/texte_en.py
- blob:c5fc79094a31325fa4ffbecc071de35705a9b2ea  tests/test_oberflaeche_spaeter.py
- fp:baa135d45b2b2677ac5ed4760f92f3164312ed41fd9d8b1d3bc922ad4a3aac16  inbox/oberflaeche/app.js
- fp:3e0751abac3b810f2c8a3748c89c23f1a40c27ba4e31e0526794b964f5b5c7a7  inbox/texte_de.py
- fp:cbd2c1715f95fc89495d6a30c0db1d84b795f5b98247ca5894cd55839dc32c8b  inbox/texte_en.py
- fp:b81409f6beff85762886035bb689b192e4de432976dce7e884c332aed199d68a  tests/test_oberflaeche_spaeter.py
