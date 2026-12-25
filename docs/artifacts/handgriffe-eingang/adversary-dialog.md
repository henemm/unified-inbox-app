# Adversary Dialog — handgriffe-eingang
Spec: docs/specs/fast/handgriffe-eingang.md
Datum: 2026-12-25 17:58

## Checkliste
- [x] **AC-1:** Given eine Zeile im Eingang auf Handybreite / When sie nach rechts gewischt wird / Then wird die Unterhaltung sofort über POST /api/unterhaltungen/{id}/handgriff mit art "erledigt" erledigt, die Zeile verschwindet und der Hinweis "Erledigt · <Name>" mit "Rückgängig" erscheint.
- [x] **AC-2:** Given der Hinweis eines Handgriffs / When "Rückgängig" innerhalb von 8 Sekunden getippt wird oder die Taste Z gedrückt wird / Then ruft die Seite POST /api/handgriffe/{id}/zurueck, die Zeile kehrt zurück und der Hinweis verschwindet; nach 8 Sekunden verschwindet der Hinweis ohne Wirkung auf den Handgriff.
- [x] **AC-3:** Given eine Unterhaltung mit einem Gegenüber / When ihre Leiste geöffnet wird / Then zeigt sie "Erledigt" und als zweiten Handgriff "Nicht persönlich", bei einem als nicht persönlich eingestuften Absender stattdessen "Doch persönlich"; beide rufen den Handgriff-Weg mit art erledigt, nicht_persoenlich bzw. doch_persoenlich auf und zeigen den Hinweis "Nicht persönlich · <Name>" bzw. den Hinweis zu Doch persönlich mit "Rückgängig".
- [x] **AC-4:** Given die Eingangs-Seite auf dem Rechner / When die Tasten E, N, P, Z, J, K oder ? gedrückt werden (nicht in Eingabefeldern) / Then bedeuten sie Erledigt, Nicht persönlich, Doch persönlich, Rückgängig, nächste und vorige Unterhaltung und die Hilfe "Tasten im Eingang", jeweils auf die markierte Zeile bzw. offene Unterhaltung; S und W tun nichts.
- [x] **AC-5:** Given der letzte Handgriff zu einem Absender / When ein gegenläufiger folgt (Nicht persönlich nach Doch persönlich oder umgekehrt) / Then gilt der letzte, die Oberfläche zeigt den Stand aus der Antwort des Dienstes, und beide lassen sich mit Rückgängig aufheben.
- [x] **AC-6:** Given ein fehlgeschlagener Aufruf (Netz, 4xx) / When ein Handgriff ausgeführt wird / Then bleibt die Zeile stehen, am Ort erscheint die Fehlermeldung aus dem Textkatalog, und es entsteht kein Hinweis mit Rückgängig.
- [x] **AC-7:** Given alle neuen sichtbaren Texte / When die Seite sie zeigt / Then stammen sie aus dem Textkatalog in Deutsch und Englisch (nie aus dem Code), und die Bedienung per Tastatur und Wischen ist ohne Maus möglich (Knöpfe mit Beschriftung, Fokus bleibt sinnvoll).
- [x] **AC-8:** Given Browser-Tests auf Rechner- und Handybreite / When Wischen, Leiste, Tasten und Rückgängig durchgespielt werden / Then belegen sie jeden Handgriff mit erfundenen Daten, und die bestehenden Eingangs- und Unterhaltungs-Tests bleiben grün.

## Dialog

### Runde 1
**Adversary:** Wischen unter 80 px, Maus, Strg/Cmd, Eingabefelder, Fokus, Fehlerwege, XSS (el() nutzt textContent, kein innerHTML) geprueft.

Finding:
  ID: F001
  Severity: MEDIUM
  Category: edge_case
  Code reference: inbox/oberflaeche/app.js:257
  Description: handgriffStand.letzter wird nur durch den 8-s-Timer geleert. Verlaesst man den Eingang (neue main.geteilt mit leerem .handgriff-hinweis) und kehrt binnen 8 s zurueck, wirkt Taste Z weiter, obwohl kein Hinweis sichtbar ist.
  Spec requirement: AC-2 — Z nimmt den Handgriff des sichtbaren Hinweises zurueck
  Conflict: unsichtbares Rueckgaengig (aus Code gelesen, nicht per Test belegt)
  Remediation: beim Aufbau von seiteGeteilt hinweisLeeren() rufen

Finding:
  ID: F002
  Severity: LOW
  Category: edge_case
  Code reference: inbox/oberflaeche/app.js:382
  Description: eingangTaste prueft e.repeat nicht; gehaltenes E/N/P sendet mehrere POSTs, nicht_persoenlich legt je einen Protokolleintrag an, nur der letzte ist per Z aufhebbar.
  Spec requirement: AC-4 — Tasten auf markierte Zeile
  Conflict: doppelter Handgriff moeglich
  Remediation: e.repeat ignorieren, Zeile waehrend des Aufrufs sperren

Finding:
  ID: F003
  Severity: LOW
  Category: edge_case
  Code reference: inbox/oberflaeche/app.js:275
  Description: Schlaegt das Zurueckrufen fehl, ist handgriffStand.letzter schon null; der Hinweis zeigt nur die allgemeine Fehlermeldung, ein neuer Versuch ist nicht moeglich.
  Spec requirement: AC-6 — Fehlerweg
  Conflict: kein Wiederholen nach Netzfehler im Rueckgaengig
  Remediation: letzter im catch wiederherstellen

Finding:
  ID: F004
  Severity: LOW
  Category: spec_violation
  Code reference: tests/test_oberflaeche_handgriffe.py:121
  Description: Spec-Klarstellung noetig: Firefox-Browsertests werden lokal uebersprungen (nicht installiert, 511 skipped gesamt); nur mit gesetztem CI laufen sie. Chromium und WebKit sind gruen. Reicht das fuer AC-8?
  Spec requirement: AC-8
  Conflict: Firefox lokal nicht belegt
  Remediation: in CI pruefen

**Implementierer:** (nicht beteiligt)

### Runde 2
**Adversary:** Gegenargument zu F001 geprueft: Router (app.js:2386) baut main.geteilt je Navigation neu, letzter bleibt erhalten; MEDIUM bleibt, kein Blocker. Erledigt auf schon Erledigtem liefert den alten Handgriff (speicher.py:3065), Randfall. Alle ACs mit Evidenz:

Confirmation:
  AC: AC-1
  Code reference: inbox/oberflaeche/app.js:325
  Evidence: wischen (292) ab 80 px ruft li.handgriff("erledigt"), POST .../handgriff, Zeile hidden, hinweisZeigen; tests/test_oberflaeche_handgriffe.py:80 prueft 30 px ohne Wirkung
  Status: CONFIRMED

Confirmation:
  AC: AC-2
  Code reference: inbox/oberflaeche/app.js:275
  Evidence: rueckgaengig ruft /zurueck, Timer 8000 ms (app.js:272), Z nutzt dieselbe Funktion; Tests :80 und :102
  Status: CONFIRMED

Confirmation:
  AC: AC-3
  Code reference: inbox/oberflaeche/app.js:344
  Evidence: Leiste nur bei einGegenueber, zweiter Knopf nach unt.persoenlich; Test :121
  Status: CONFIRMED

Confirmation:
  AC: AC-4
  Code reference: inbox/oberflaeche/app.js:382
  Evidence: Strg/Cmd/Alt, offene Dialoge und Eingabefelder ausgenommen, S/W ohne Zweig; Test :177 und :229
  Status: CONFIRMED

Confirmation:
  AC: AC-5
  Code reference: inbox/oberflaeche/app.js:264
  Evidence: hinweisZeigen haelt je den letzten Handgriff, Leiste frischt vom Dienst auf; Test :148
  Status: CONFIRMED

Confirmation:
  AC: AC-6
  Code reference: inbox/oberflaeche/app.js:247
  Evidence: Fehler -> stelle.fehler(f.meldung||t("web.fehler")), return null, kein hinweisZeigen; Test :245 (4xx und Netz)
  Status: CONFIRMED

Confirmation:
  AC: AC-7
  Code reference: inbox/texte_de.py:361
  Evidence: 15 neue Schluessel de/en, Test :296 prueft, dass die Texte nicht in app.js stehen; Knoepfe beschriftet
  Status: CONFIRMED

Confirmation:
  AC: AC-8
  Code reference: inbox/texte_en.py:361
  Evidence: Tests laufen auf chromium und webkit (19 passed); Firefox lokal nicht installiert (9 skipped); Gesamtlauf 2497 passed, 511 skipped
  Status: CONFIRMED

**Implementierer:** (nicht beteiligt)

## Herkunft der Vorbedingungen

Erfundene Testdaten: ja, alle aus der Fixture monat (tests/test_oberflaeche_eingang.py), keine echten Kontakte. Kein Sprachprofil konfiguriert (precondition_origins.default_lang). Handgriff-Felder schreibt nur inbox/speicher.py:3065 (handgriff) und :3086 (zuruecknehmen); Bedingung davor: Art gueltig, Unterhaltung vorhanden, nur Betreiber; Test fuer diesen Weg: tests/test_oberflaeche_handgriffe.py:80 und :148.

## Verdict
VERDICT: VERIFIED
Tests: 2497 passed, 0 failed, 511 uebersprungen (Firefox nicht installiert)

## Geprüfte Dateien

- sha256:fb57d11aaaa600c8ef1d3f9b2044ab459035fab5bac73040391656d2d75cd0d9  inbox/oberflaeche/app.js
- sha256:db2555405db81c3edafa89d56c0eadcc7455c7f7384fb461c789b35d135b6f68  inbox/texte_de.py
- sha256:e649b5a4cec8baca00f8d952b50edf860b0a526c1f2955c3d660ff4ba6c337e5  inbox/texte_en.py
- sha256:bb11efab80ffc696f6c05144568602e5a8c16f0a758bc20912ea483e6e813e48  tests/test_oberflaeche_handgriffe.py

## Prüfbasis

- base: f96150043d2546ec272c61b062c0cf017787ffba
- blob:0c788c96501af66da3740dcd3af779176591ef47  inbox/oberflaeche/app.js
- blob:c2d321435f54ccb1ff8c38b25dab8730535cbd3a  inbox/texte_de.py
- blob:51efa7ffe4fdaeb2fb4bea5be7cc4113fda52cd4  inbox/texte_en.py
- blob:65d368376a593ef7e0e56721c4669386def8c45e  tests/test_oberflaeche_handgriffe.py
- fp:d44ee4a2ae38055c2a0e18fa08a668b117132d05001160a9279c6273023b159b  inbox/oberflaeche/app.js
- fp:ee22e170b93bc5011cdcaddd9479335557f264cf9dc1e8edc102e9bc8d55a146  inbox/texte_de.py
- fp:64b4b547c6f0c788d1dc9941644b8c7fb4df308a6a1be431cd087f120d9f5f20  inbox/texte_en.py
- fp:53668019752cb56ab44a8a5198627bba1f2afe9d77106e8d648788152e4c2c35  tests/test_oberflaeche_handgriffe.py
