# Adversary Dialog — handgriff-wichtig-eingang
Spec: docs/specs/fast/handgriff-wichtig-eingang.md
Datum: 2026-12-25 21:06

## Checkliste
- [x] **AC-1:** Given eine Unterhaltung mit einem Gegenüber / When der Handgriff art "wichtig" über POST /api/unterhaltungen/{id}/handgriff ausgeführt wird / Then entsteht genau ein Protokolleintrag mit wirkung 1, solange der Absender noch keinen geltenden (nicht zurückgenommenen) Eintrag "wichtig" hat; sonst entsteht kein neuer Eintrag und der geltende wird zurückgegeben; eine Unterhaltung ohne Gegenüber wird mit handgriff_ohne_absender abgelehnt. — Beleg: Runde 1
- [x] **AC-2:** Given ein Handgriff "wichtig" / When er über POST /api/handgriffe/{id}/zurueck zurückgenommen wird / Then gilt der Absender nicht mehr als wichtig (Eintrag bleibt als zurückgenommen stehen), und eine zweite Rücknahme wird mit handgriff_zurueck abgelehnt. — Beleg: Runde 1
- [x] **AC-3:** Given ein geltender Eintrag "wichtig" zu einem Absender / When eine Unterhaltung dieses Absenders (auch eine neue oder künftige) abgerufen wird / Then trägt sie in Eingang und Bereichen das Feld wichtig = wahr; das Feld erscheint nie in dem, was Claude über den Konnektor sieht. — Beleg: Runde 1
- [x] **AC-4:** Given Bereiche mit wichtigen und anderen Unterhaltungen / When bereiche() sie liefert / Then stehen wichtige Unterhaltungen in jedem Bereich zuerst (untereinander nach Zeit, neueste zuerst), die übrigen unverändert danach; auch eine ältere wichtige Unterhaltung steht vor einer neueren anderen. — Beleg: Runde 1
- [x] **AC-5:** Given die Leiste einer Unterhaltung mit Gegenüber / When sie geöffnet wird / Then zeigt sie die Handgriffe in der Reihenfolge "Erledigt", "Wichtig", "Nicht persönlich" bzw. "Doch persönlich"; "Wichtig" ruft den Handgriff-Weg mit art wichtig auf und zeigt den Hinweis "Wichtig · <Name> steht künftig oben" mit "Rückgängig" (8 Sekunden wie bei Erledigt); ist die Person schon wichtig, zeigt die Leiste stattdessen "Nicht mehr wichtig", das über Rückgängig des geltenden Eintrags wirkt. — Beleg: Runde 1
- [x] **AC-6:** Given die Eingangs-Seite auf dem Rechner / When die Taste W gedrückt wird (nicht in Eingabefeldern) / Then bedeutet sie Wichtig auf die markierte Zeile bzw. offene Unterhaltung, die Hilfe "Tasten im Eingang" nennt sie, S tut weiterhin nichts. — Beleg: Runde 1
- [x] **AC-7:** Given eine wichtige Unterhaltung in der Liste / When die Zeile gezeigt wird / Then trägt sie die Marke "wichtig" und eine grüne Kante (App-Farbe, auch dunkel lesbar, Bedeutung nicht nur über Farbe), und nach dem Handgriff springt sie ohne Neuladen nach oben bzw. nach Rückgängig an ihren Platz zurück. — Beleg: Runde 1
- [x] **AC-8:** Given ein fehlgeschlagener Aufruf (Netz, 4xx) / When Wichtig ausgeführt wird / Then bleibt die Zeile unverändert, die Fehlermeldung aus dem Textkatalog erscheint am Ort und es entsteht kein Hinweis mit Rückgängig. — Beleg: Runde 1
- [x] **AC-9:** Given alle neuen sichtbaren Texte / When die Seite sie zeigt / Then stammen sie aus dem Textkatalog in Deutsch und Englisch, und Bedienung per Tastatur ist ohne Maus möglich. — Beleg: Runde 1
- [x] **AC-10:** Given Tests mit erfundenen Daten / When sie laufen / Then belegen Speicher-, Dienst- und Browser-Tests (Rechner- und Handybreite) AC-1 bis AC-9, darunter je ein Test für die Texte in Deutsch und Englisch und für die Bedienung per Tastatur (Taste W, Fokus auf Knöpfen), und die bestehenden Tests (auch tests/test_handgriffe.py mit art "wichtig", das bisher nur festhält) bleiben grün bzw. sind angepasst. — Beleg: Lauf test_personen, test_speicher, test_handgriff_wichtig, test_handgriffe: 133 passed

## Dialog

### Runde 1
**Adversary:** Beweise je Punkt. Gesamtlauf (.venv des Hauptrepos, da der Worktree kein .venv hat; qa_gate --run scheiterte mit Exit 127): 1 failed, 2531 passed, 522 skipped. Die Uebersprungenen sind Firefox/WebKit-Varianten (firefox nicht verfuegbar), Chromium laeuft (tests/test_oberflaeche_wichtig.py: 24 passed, 11 skipped).
- AC-1: Speicher.handgriff (inbox/speicher.py:3095-3099): art wichtig ohne absender -> handgriff_ohne_absender; alt = _handgriff_offen(..., mit_wirkung=True); wirkung = alt is None. tests/test_handgriff_wichtig.py::test_wichtig_hat_wirkung_und_gilt_je_absender und ::test_dienst_wichtig_ohne_gegenueber gruen. Gegenprobe: ein altes wichtig-Protokoll mit wirkung 0 (aus #192) gilt nicht; neuer Druck legt neuen Eintrag mit Wirkung an (eigene Probe, gruen).
- AC-2: handgriff_zuruecknehmen (inbox/speicher.py:3103) lehnt zweite Ruecknahme mit handgriff_zurueck ab; Eintrag bleibt mit zurueckgenommen; Test test_ruecknahme_hebt_wichtig_auf_und_bleibt_stehen und Dienst-Test gruen.
- AC-3: _unterhaltung_aus(z, fuer_claude) setzt wichtig nur ohne fuer_claude (inbox/speicher.py:2702); alle 7 Aufrufer reichen fuer_claude durch (grep). Eigene Gegenprobe: bereiche(fuer_claude=True), heute, offenes und konnektor.heute_lesen/offenes_lesen sind vor und nach wichtig identisch, kein Schluessel "wichtig" in Claude-Antworten.
- AC-4: bereiche sortiert je Teil stabil nach "nicht wichtig" vor dem Kuerzen (inbox/speicher.py:2832); Tests inkl. erstem Abschnitt und Ruecknahme gruen. Eingang (eingang()) wird nicht umsortiert; die Spec nennt nur bereiche().
- AC-5/6/7/9: app.js:353 Leistenreihenfolge erledigt, wichtig|nicht_mehr_wichtig, persoenlich; nicht_mehr_wichtig ruft art wichtig (liefert geltenden Eintrag) und dann /zurueck, ohne Hinweis; TASTEN_ARTEN w; S bleibt ohne Wirkung. Texte in texte_de.py/texte_en.py. Browser-Tests (Chromium, Desktop und Handy) gruen.
- AC-8: handgriffSenden faengt Fehler, zeigt Katalogtext am Ort, liefert null; bei nicht_mehr_wichtig faengt der zweite Aufruf ebenfalls und setzt h = null; kein Hinweis. test_fehler_bei_wichtig_bleibt_am_ort gruen.
- AC-10: DISPROVEN. tests/test_personen.py::test_fuer_claude_fehlt_bei_personen_alles_verborgene schlaegt deterministisch fehl (tests/test_personen.py:738): "u not in claude" vergleicht Betreiber- und Claude-Listen als ganze Dictionaries; seit dem Feld wichtig unterscheiden sich ALLE Eintraege, "fehlt" enthaelt jetzt alles, der Folgesatz prueft nur Helene/Karin und scheitert. Der Implementierer hat denselben Mechanismus nur in tests/test_speicher.py angepasst, diese Stelle uebersehen.
**Implementierer:** (nicht beteiligt, Kontextisolation)

### Runde 2
**Adversary:** Tiefere Gegenproben.
- Absender ohne Gegenueber, Fehlerfall und zweite Ruecknahme: siehe Runde 1, keine Luecke gefunden.
- Mehrere Absender in einer Unterhaltung (eigene Probe): Anna ist wichtig; schreibt Bernd danach in dieselbe Unterhaltung, verliert die Zeile wichtig (Absender der letzten eingehenden Nachricht zaehlt, inbox/speicher.py:3023), und der Knopf Wichtig markiert nun Bernd (zweiter Eintrag). Konsistent mit dem bestehenden Absender-Modell, aber die Spec sagt nichts zu Gruppen: Spec-Klarstellung noetig (LOW).
- Nur lesen an den Quellen: Diff beruehrt keinen Abruf- oder Konnektor-Pfad; Schreiben nur ins lokale Protokoll (handgriffe). Keine echten Daten: Tests nutzen example-Adressen.
- Sortierung in jedem Bereich: wartet, persoenlich_neu, rundschreiben, braucht_dich, nichts_zu_tun werden alle in der Schleife (speicher.py:2832) sortiert; Test deckt wartet, persoenlich_neu, nichts_zu_tun, braucht_dich/rundschreiben unveraendert.
- Pro Zeile eine Abfrage-Kette (_wichtig je Zeile, 2 Sortierlaeufe plus Aufbau): Leistungsrisiko bei sehr vielen Zeilen, nicht belegt, kein Befund.
**Implementierer:** (nicht beteiligt)

### Runde 3 (Nachpruefung)
**Adversary:** F001 behoben: tests/test_personen.py:737-739 blendet wichtig vor dem Vergleich aus, gleiches Muster wie tests/test_speicher.py:428; weitere Vergleiche "not in claude" gibt es nur an diesen beiden Stellen. Lauf test_personen, test_speicher, test_handgriff_wichtig, test_handgriffe: 133 passed. F002 ist in der Spec unter Klarstellungen entschieden (Absender der letzten eingehenden Nachricht), das deckt das geprueft Verhalten. Gesamtlauf davor: nur dieser eine Test rot, jetzt gruen. Bestehende Tests gruen.

## Findings

Finding:
  ID: F001
  Severity: HIGH
  Category: regression
  Code reference: tests/test_personen.py:738
  Description: Der Test vergleicht Betreiber- und Claude-Eintraege als ganze Dicts; durch das neue Feld wichtig (nur beim Betreiber) ist jeder Eintrag verschieden, der Test schlaegt fehl (Lauf: 1 failed, 2531 passed).
  Spec requirement: AC-10 — bestehende Tests bleiben gruen bzw. sind angepasst
  Conflict: Ganze Reihe nicht gruen; Anpassung nur in tests/test_speicher.py, nicht hier.
  Remediation: In tests/test_personen.py:738 "wichtig" vor dem Vergleich ausblenden wie in tests/test_speicher.py (und weitere Vergleiche dieser Art per grep pruefen), Reihe neu laufen lassen.

Finding:
  ID: F002
  Severity: LOW
  Category: edge_case
  Code reference: inbox/speicher.py:3023
  Description: wichtig haengt am Absender der letzten eingehenden Nachricht; in Gruppenunterhaltungen wechselt das Feld mit dem letzten Schreiber.
  Spec requirement: AC-3 — Spec-Klarstellung noetig: gilt wichtig je Unterhaltung mit mehreren Gegenueber?
  Conflict: Spec schweigt zu Gruppen.
  Remediation: In der Spec festhalten (Absender der letzten Nachricht) oder bewusst anders loesen.

Confirmation:
  AC: AC-1
  Code reference: inbox/speicher.py:3095
  Evidence: wirkung genau einmal, ohne Gegenueber handgriff_ohne_absender; Tests gruen.
  Status: CONFIRMED

Confirmation:
  AC: AC-3
  Code reference: inbox/speicher.py:2702
  Evidence: Feld nur ohne fuer_claude; Gegenprobe Konnektor unveraendert.
  Status: CONFIRMED

Confirmation:
  AC: AC-5
  Code reference: inbox/oberflaeche/app.js:353
  Evidence: Reihenfolge der Leiste, Nicht mehr wichtig ueber Rueckgaengig des geltenden Eintrags; Browser-Tests gruen.
  Status: CONFIRMED

Confirmation:
  AC: AC-9
  Code reference: inbox/texte_de.py:376
  Evidence: neue Texte im Katalog de und en (texte_en.py:376), Test fuer beide Sprachen gruen.
  Status: CONFIRMED

Confirmation:
  AC: AC-9
  Code reference: inbox/texte_en.py:376
  Evidence: englische Entsprechungen vorhanden, Marke "important".
  Status: CONFIRMED

## Herkunft der Vorbedingungen

kein Sprachprofil konfiguriert (`precondition_origins.default_lang`)

## Verdict

VERDICT: VERIFIED
F001 behoben und geprueft, F002 in der Spec geklaert. Tests: Gesamtlauf 2531 passed, 1 failed (F001, jetzt behoben, Nachlauf 133 passed), 522 skipped (Firefox/WebKit nicht verfuegbar)

## Geprüfte Dateien

- sha256:ceb2fabee67af94afd68ae1e5550d075bf619958b729d863d859c6403c69e2f6  inbox/oberflaeche/app.js
- sha256:3c84571b182f0dce93fab292dc99abbfae37b488c14e89920b4a43523bf046dd  inbox/speicher.py
- sha256:0b7ee82593fa2d632593c089fdb0a0576a4ad238c2f727acb2adac46d026f85d  inbox/texte_de.py
- sha256:8fbb61d457330a8f3c9303e8cf0af48b7f289eb66dcf860ab6bdc76490b4f8d6  inbox/texte_en.py
- sha256:377ea57a8f9be34fa41462651e96c3f541cd90d0b927d93f1eced5ea7776d854  tests/test_personen.py

## Prüfbasis

- base: 0be7ad6bffde638b92dde1d3705d9c1531c83503
- blob:d2349b52167bccf35ec6dba6efb68810878bbdc5  inbox/oberflaeche/app.js
- blob:db51c754eb8315344f1bd066058479cc60ca44b5  inbox/speicher.py
- blob:c18be2a037183984a39d02a29a3ce4edfdf03094  inbox/texte_de.py
- blob:9feeda4e324056ec8ab4b54a68b46e2ca958002f  inbox/texte_en.py
- blob:d82577429690a3474e837004965217a0b8e64b34  tests/test_personen.py
- fp:f21c2112433c5be576ce47a11e2b0954e2d228fe540ee6683b6c73902666e7f8  inbox/oberflaeche/app.js
- fp:7efa4e6c16c91ef86612e7e5aee25d6c6090bfa1fa657fd91bc1f4af4dc7958e  inbox/speicher.py
- fp:f1575356a9f50468893872b2685771f849f264042152b5b18a751c18c01534b2  inbox/texte_de.py
- fp:d4367f0f9440cb4357dfb00537925aa96b56cb0a00e75997a257daf15f1ce0a1  inbox/texte_en.py
- fp:e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855  tests/test_personen.py

## Geprüfte Dateien

- sha256:ceb2fabee67af94afd68ae1e5550d075bf619958b729d863d859c6403c69e2f6  inbox/oberflaeche/app.js
- sha256:3c84571b182f0dce93fab292dc99abbfae37b488c14e89920b4a43523bf046dd  inbox/speicher.py
- sha256:0b7ee82593fa2d632593c089fdb0a0576a4ad238c2f727acb2adac46d026f85d  inbox/texte_de.py
- sha256:8fbb61d457330a8f3c9303e8cf0af48b7f289eb66dcf860ab6bdc76490b4f8d6  inbox/texte_en.py
- sha256:7cefd0bf83df557c2c61c9673bba34a572f9b443e0272df281d023b3940cf06c  tests/test_personen.py

## Prüfbasis

- base: 0be7ad6bffde638b92dde1d3705d9c1531c83503
- blob:d2349b52167bccf35ec6dba6efb68810878bbdc5  inbox/oberflaeche/app.js
- blob:db51c754eb8315344f1bd066058479cc60ca44b5  inbox/speicher.py
- blob:c18be2a037183984a39d02a29a3ce4edfdf03094  inbox/texte_de.py
- blob:9feeda4e324056ec8ab4b54a68b46e2ca958002f  inbox/texte_en.py
- blob:f4e9a8fdeeac0b116bdacc6c69ac8479d1576645  tests/test_personen.py
- fp:f21c2112433c5be576ce47a11e2b0954e2d228fe540ee6683b6c73902666e7f8  inbox/oberflaeche/app.js
- fp:7efa4e6c16c91ef86612e7e5aee25d6c6090bfa1fa657fd91bc1f4af4dc7958e  inbox/speicher.py
- fp:f1575356a9f50468893872b2685771f849f264042152b5b18a751c18c01534b2  inbox/texte_de.py
- fp:d4367f0f9440cb4357dfb00537925aa96b56cb0a00e75997a257daf15f1ce0a1  inbox/texte_en.py
- fp:bcf2eac1a3bd3af1c0fe789145074037bb9b219c10149976ccb1024ed1578ba3  tests/test_personen.py

## Geprüfte Dateien

- sha256:ceb2fabee67af94afd68ae1e5550d075bf619958b729d863d859c6403c69e2f6  inbox/oberflaeche/app.js
- sha256:3c84571b182f0dce93fab292dc99abbfae37b488c14e89920b4a43523bf046dd  inbox/speicher.py
- sha256:0b7ee82593fa2d632593c089fdb0a0576a4ad238c2f727acb2adac46d026f85d  inbox/texte_de.py
- sha256:8fbb61d457330a8f3c9303e8cf0af48b7f289eb66dcf860ab6bdc76490b4f8d6  inbox/texte_en.py
- sha256:7cefd0bf83df557c2c61c9673bba34a572f9b443e0272df281d023b3940cf06c  tests/test_personen.py

## Prüfbasis

- base: 0be7ad6bffde638b92dde1d3705d9c1531c83503
- blob:d2349b52167bccf35ec6dba6efb68810878bbdc5  inbox/oberflaeche/app.js
- blob:db51c754eb8315344f1bd066058479cc60ca44b5  inbox/speicher.py
- blob:c18be2a037183984a39d02a29a3ce4edfdf03094  inbox/texte_de.py
- blob:9feeda4e324056ec8ab4b54a68b46e2ca958002f  inbox/texte_en.py
- blob:f4e9a8fdeeac0b116bdacc6c69ac8479d1576645  tests/test_personen.py
- fp:f21c2112433c5be576ce47a11e2b0954e2d228fe540ee6683b6c73902666e7f8  inbox/oberflaeche/app.js
- fp:7efa4e6c16c91ef86612e7e5aee25d6c6090bfa1fa657fd91bc1f4af4dc7958e  inbox/speicher.py
- fp:f1575356a9f50468893872b2685771f849f264042152b5b18a751c18c01534b2  inbox/texte_de.py
- fp:d4367f0f9440cb4357dfb00537925aa96b56cb0a00e75997a257daf15f1ce0a1  inbox/texte_en.py
- fp:bcf2eac1a3bd3af1c0fe789145074037bb9b219c10149976ccb1024ed1578ba3  tests/test_personen.py
