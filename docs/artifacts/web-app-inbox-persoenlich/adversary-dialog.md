# Adversary Dialog — web-app-inbox-persoenlich
Spec: docs/specs/fast/web-app-inbox-persoenlich.md
Datum: 2026-12-25 03:17

## Checkliste
- [x] **AC-1:** GIVEN angemeldet, Beispielmonat mit Rundschreiben, automatischen Mails und gewählter Gruppe / WHEN `#/eingang` / THEN „Persönlich“ ist an, die Liste zeigt genau `eingang(persoenlich=True)` (direkte, gewählte Gruppen, festgelegte Absender), kein Rundschreiben.
- [x] **AC-2:** GIVEN Ausgeblendete vorhanden / THEN steht unter der Liste „{n} ausgeblendet“ mit n aus dem Dienst, auch mit Kanal, Zeitraum und „Wartet auf dich“; ohne Ausgeblendete oder bei „Persönlich“ aus fehlt der Knopf.
- [x] **AC-3:** GIVEN der Knopf / WHEN getippt / THEN erscheinen die Ausgeblendeten (genau `eingang(persoenlich=False)`, mit „Mehr anzeigen“ bei mehr als 20), `aria-expanded` wechselt, ein zweiter Tipp schließt.
- [x] **AC-4:** GIVEN eine ausgeblendete Unterhaltung eines Absenders / WHEN „Doch persönlich“ / THEN verschwindet sie dort, die Zahl sinkt um die Unterhaltungen des Absenders, nach Neuladen der Seite steht er in der Hauptliste, und die Festlegung steht im Dienst (`absender_persoenlich_liste`).
- [x] **AC-5:** GIVEN „Doch persönlich“ eben getippt / WHEN „Zurücknehmen“ / THEN ist der Absender wieder ausgeblendet, die Zahl stimmt wieder, die Festlegung ist aufgehoben.
- [x] **AC-6:** GIVEN eine ausgeblendete Gruppe / THEN trägt ihre Zeile keinen „Doch persönlich“-Knopf; Titel mit HTML-Zeichen erscheinen als Text.
- [x] **AC-7:** GIVEN eine direkte Unterhaltung, deren letzte Nachricht von mir ist / WHEN „Ich warte auf Antwort“ / THEN steht sie im Dienst als wartend (`wartend` wahr), der Knopf heißt „Nicht mehr warten“ und hebt es auf; bei eingehender letzter Nachricht und bei Gruppen fehlt der Knopf.
- [x] **AC-8:** GIVEN eine direkte Unterhaltung, deren letzte Nachricht an mich ging / WHEN „Erledigt, keine Antwort nötig“ / THEN gilt sie als abgehakt (`erledigt` wahr, `wartet_auf_dich` falsch), der Knopf heißt „Wieder offen“ und nimmt es zurück; bei ausgehender letzter Nachricht fehlt der Knopf.
- [x] **AC-9:** GIVEN beide Kataloge / THEN haben sie dieselben neuen Schlüssel mit denselben Platzhaltern; `app.js` enthält keinen neuen sichtbaren Text.
- [x] **AC-10:** GIVEN 390 und 1280 px, hell und dunkel / THEN Tippflächen ≥ 44 px, kein Seitwärtsrollen, axe ohne Verstoß, auch mit geöffneten Ausgeblendeten.
- [x] **AC-11:** GIVEN Chromium, Firefox und WebKit / THEN laufen AC-1 bis AC-8 und AC-10 in allen drei Browsern; der Ablauf „ausgeblendete öffnen, Doch persönlich, neu laden, Absender steht in der Inbox“ ist durchgespielt.

## Dialog

### Runde 1
**Adversary:** Eigenständige Prüfung gegen die Spec (nur Spec gelesen, Code in `git diff`). Gezielter Lauf der drei Testdateien (tests/test_oberflaeche_eingang.py, test_oberflaeche_unterhaltung.py, test_texte.py): 93 passed, 0 skipped (Ausgabe: docs/artifacts/web-app-inbox-persoenlich/adversary-lauf-gezielt.txt). Die Browser-Tests sind per `parametrize("browser", BROWSER)` mit BROWSER = (chromium, firefox, webkit) (tests/test_oberflaeche.py:26) gebaut; gesammelt 29 Fälle je Browser (3x29 = 87) plus 6 Katalogtests = 93; kein Browser wurde übersprungen (Skip nur bei nicht verfügbarem Browser, test_oberflaeche.py:78).
Angriffspunkte: (1) Filter bei Zahl und Liste identisch? eingangFilter() (app.js:162) speist Hauptliste, Ausgeblendete und Zählung. (2) Bei Persönlich aus kein Zähler: zaehlen() ruft bei `!filter.persoenlich` zeigen(0) (app.js:255-257). (3) Veraltete Antworten: Zähler- und Listenzähler `zahlNummer`/`nummer` verwerfen späte Antworten. (4) Doppelklick: doch.disabled. (5) Gruppen: einGegenueber() liefert null bei art gruppe oder mehr als einem Gegenüber (app.js:198). (6) Fehlerpfad: festlegen() setzt Fehler am Ort und gibt false zurück. (7) Wartend/erledigt: OFFEN_KNOEPFE nur bei art direkt und richtung ausgehend/eingehend (app.js:381-398). (8) Katalog: Schlüsselgleichheit und Platzhalter, Wächtertest gegen sichtbare Texte im Code. (9) Rest-Hinweis: bei n=0 und offener Karte ist der Zählknopf versteckt, Schließen erst nach Neuladen oder Filterwechsel; die Spec verlangt den Knopf nur bei n>0, daher kein Bruch.
**Implementierer:** (nicht beteiligt)

### Runde 2
**Adversary:** Nachprüfung der Befunde F001 und F002: app.js zeigen() (Z.246-251), zeileMitDoch (Z.205-225), Test test_letzter_absender_doch_persoenlich_und_zuruecknehmen (Z.306); gezielter Lauf tests/test_seiten.py + tests/test_oberflaeche_eingang.py: 54 passed. Wächter grün, Klasse als Array ['knapp','zahl']. In Runde 1 dieses Laufs erneut gelaufen und grün (93 passed).
**Implementierer:** (nicht beteiligt)

## Findings

Finding:
  ID: F001
  Severity: HIGH
  Category: edge_case
  Code reference: inbox/oberflaeche/app.js:246
  Description: Beim letzten ausgeblendeten Absender sank die Zahl auf 0, die Karte wurde geschlossen und der Hinweis mit „Zurücknehmen“ ging verloren.
  Spec requirement: AC-5 — „Zurücknehmen“ nach „Doch persönlich“ muss möglich sein.
  Conflict: Rücknahme beim letzten Absender nicht erreichbar (früherer Befund).
  Remediation: Karte offen lassen, solange ein .festgelegt-Hinweis steht.
  Status: BEHOBEN und verifiziert (app.js:246-251, Test test_letzter_absender_doch_persoenlich_und_zuruecknehmen in 3 Browsern grün).

Finding:
  ID: F002
  Severity: MEDIUM
  Category: anti_pattern
  Code reference: inbox/oberflaeche/app.js:229
  Description: Wächtertest für sichtbare Texte im Code schlug an bzw. Klassenangabe als Text; Klasse jetzt als Array ['knapp','zahl'].
  Spec requirement: AC-9 — app.js enthält keinen neuen sichtbaren Text.
  Conflict: Wächter meldete Verstoß (früherer Befund).
  Remediation: Klasse als Array übergeben.
  Status: BEHOBEN und verifiziert (test_keine_sichtbaren_texte_im_code / test_texte_der_inbox_persoenlich_nur_im_katalog grün).

## Herkunft der Vorbedingungen

kein Sprachprofil konfiguriert (`precondition_origins.default_lang`)

## Verdict

Confirmation:
  AC: AC-1
  Code reference: inbox/oberflaeche/app.js:286
  Evidence: Hauptliste sendet persoenlich=1 (Vorgabe an, kein art=direkt mehr); test_vorgabe_zeigt_nur_persoenliches vergleicht mit dem Dienst eingang(persoenlich=True), kein Rundschreiben; 3 Browser grün.
  Status: CONFIRMED
Confirmation:
  AC: AC-2
  Code reference: inbox/oberflaeche/app.js:257
  Evidence: Zahl aus /api/eingang/ausgeblendet mit denselben Filtern (eingangFilter, Z.162); Knopf hidden bei n=0, bei Persönlich aus zeigen(0); test_zahl_der_ausgeblendeten_mit_filtern grün in 3 Browsern.
  Status: CONFIRMED
Confirmation:
  AC: AC-3
  Code reference: inbox/oberflaeche/app.js:241
  Evidence: setzen() wechselt aria-expanded und hidden, lädt persoenlich=0 mit Abschnitt 20 und eigenem Mehr anzeigen (Z.237); test_ausgeblendete_zeigen_mit_mehr_anzeigen grün.
  Status: CONFIRMED
Confirmation:
  AC: AC-4
  Code reference: inbox/oberflaeche/app.js:264
  Evidence: festlegen() POST /api/absender/persoenlich, danach Zahl und Hauptliste neu (nachher), Zeile verschwindet, weitere Zeilen desselben Absenders entfernt (Z.216); test_doch_persoenlich_und_zuruecknehmen prüft Zahl, Neuladen und absender_persoenlich_liste; grün.
  Status: CONFIRMED
Confirmation:
  AC: AC-5
  Code reference: inbox/oberflaeche/app.js:220
  Evidence: Hinweis mit Zurücknehmen ruft festlegen(false) und lädt Liste und Zahl neu; F001 für den Sonderfall behoben; Tests grün.
  Status: CONFIRMED
Confirmation:
  AC: AC-6
  Code reference: inbox/oberflaeche/app.js:198
  Evidence: einGegenueber() gibt für Gruppen null, zeileMitDoch liefert dann keine Schaltfläche (Z.207-208); Zeilen per el() mit textContent; test_ausgeblendete_gruppe_ohne_doch_persoenlich und HTML-Test grün.
  Status: CONFIRMED
Confirmation:
  AC: AC-7
  Code reference: inbox/oberflaeche/app.js:381
  Evidence: OFFEN_KNOEPFE ausgehend: wartend/warten/nicht_mehr_warten, nur art direkt (Z.387); POST .../wartend; Knopf wechselt aus der Antwort; test_ich_warte_auf_antwort grün (eingehend und Gruppe ohne Knopf).
  Status: CONFIRMED
Confirmation:
  AC: AC-8
  Code reference: inbox/oberflaeche/app.js:386
  Evidence: eingehend: erledigt/abhaken/wieder_offen, POST .../erledigt, Stand aus der Antwort; test_erledigt_keine_antwort_noetig prüft erledigt wahr und wartet_auf_dich falsch; grün.
  Status: CONFIRMED
Confirmation:
  AC: AC-9
  Code reference: inbox/texte_de.py:317
  Evidence: Alle neuen Schlüssel in de und en (texte_en.py:317-321, 343-345) mit gleichen Platzhaltern {n}/{name}; Katalogtest und Wächter test_texte der drei Dateien grün (6 passed); Zusatztexte stimmen wörtlich mit der Spec überein.
  Status: CONFIRMED
Confirmation:
  AC: AC-10
  Code reference: inbox/oberflaeche/app.js:229
  Evidence: Knopf mit Klasse knapp (min-height 44px in app.css) und Karte; test_masse_im_eingang und test_barrierefreiheit_im_eingang (axe, hell/dunkel, 390/1280) öffnen die Ausgeblendeten (ausgeblendete_oeffnen) und sind in 3 Browsern grün.
  Status: CONFIRMED
Confirmation:
  AC: AC-11
  Code reference: inbox/texte_en.py:317
  Evidence: Alle 93 Tests liefen in chromium, firefox und webkit (je 29 Fälle), 0 übersprungen; der Ablauf öffnen, Doch persönlich, neu laden, Absender in der Hauptliste ist in test_doch_persoenlich_und_zuruecknehmen durchgespielt.
  Status: CONFIRMED
Confirmation:
  AC: AC-9
  Code reference: inbox/texte_de.py:343
  Evidence: de-Katalog der neuen Schlüssel vollständig (Z.317-321, 343-345).
  Status: CONFIRMED

Übersprungene Tests der Gesamtsuite: 30 skipped stammen aus tests/test_betrieb.py (flock fehlt auf macOS, Skip-Grund laut -rs, 30 Fälle bei 28 passed in test_betrieb + test_sicherung) und haben nichts mit dieser Änderung zu tun; die drei betroffenen Testdateien liefen mit 0 übersprungen. Die Zahl 1938 passed + 30 skipped = 1968 gesammelt.

Rest-Hinweis (kein Befund): bei n=0 und offener Karte ist der Zählknopf versteckt, Schließen erst nach Neuladen/Filterwechsel.

VERDICT: VERIFIED
AC-1 bis AC-11 bewiesen (11/11); gezielt 93 passed, 0 failed, 0 übersprungen; Gesamtsuite laut Auftrag 1938 passed, 30 skipped (flock, fremd). F001 und F002 behoben. Keine Regressionen gefunden.

## Geprüfte Dateien

- sha256:53ca4730abb261eb4c9a33b515d161661b6d2938b534fe5ea246ce64e682b6b9  inbox/oberflaeche/app.js
- sha256:123475e40ee93ae171a0e9a79466df7297859663c79541b64e77198d11ca0416  inbox/texte_de.py
- sha256:7302de051f0f29f5442d10ff3e62803e166f0cf3bc37ea844e417cfddbc6b31b  inbox/texte_en.py

## Prüfbasis

- base: c1dbadde598c8722c445d6b18d1e3bf1d68ccf4f
- blob:119178386f0be78d4b17e177ace5304c6b1c448f  inbox/oberflaeche/app.js
- blob:5a0e820f5cb25abfe09539760905bb0d44e999ca  inbox/texte_de.py
- blob:f4c5358ee68276bee27dd6e1edc33096e8c395d2  inbox/texte_en.py
- fp:7da9ad9cd4cae70cf8b96feb709e17f093c152fce7be93dcfa438385907c2c7b  inbox/oberflaeche/app.js
- fp:076b85c5dcaf1b53fe32bebe38482c2db1e82a8ef881ca2a323dbbc0d26249a3  inbox/texte_de.py
- fp:7334a2d6ef0a4dcd3d0c40651a0b220668c3707365e3b73f8204c6aafe4413bd  inbox/texte_en.py
