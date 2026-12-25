# Adversary Dialog — web-app-installierbar
Spec: docs/specs/feature/web-app-installierbar.md
Datum: 2026-12-25 01:09

## Checkliste
- [x] **AC-1:** `/manifest.webmanifest` ist ohne Sitzung als `application/manifest+json` abrufbar und enthält Name, Kurzname, `display: standalone`, `start_url`, `scope` sowie die Symbole 192 und 512 px; alle Symbole sind ohne Sitzung erreichbar, `index.html` verweist auf Manifest, Apple-Symbol und `theme-color`.
- [x] **AC-2:** Die Inhaltsrichtlinie enthält `manifest-src 'self'` und `worker-src 'self'` und sonst nur die bisherigen Quellen (kein Inline-Code, nichts Fremdes); ohne Sitzung liefern die neuen Wege nur die Hülle, nie Daten.
- [x] **AC-3:** `sw.js` trägt die Version der Hülle im Text, kommt mit `Cache-Control: no-cache` und gleichen Bytes bei unveränderter Hülle (zwei Aufrufe, auch nach Neustart des Dienstes); ändert sich eine Datei der Hülle, ändert sich die Version.
- [x] **AC-4:** Erstinstallation, Neuladen mit gleicher Version und ein Prüflauf ohne Änderung zeigen in Chromium, Firefox und WebKit nie „Neue Version bereit“.
- [x] **AC-5:** Nach geänderter Hülle zeigt die Leiste genau einmal „Neue Version bereit“ mit „Aktualisieren“; Tippen wechselt zum neuen Worker und lädt die Seite genau einmal neu; danach ist kein Hinweis mehr da.
- [x] **AC-6:** Ohne Netz startet die App nach einem ersten Besuch mit Hülle und Texten (Test mit `context.set_offline`); `/api/` außer `/api/texte` geht nie durch den Worker-Cache und Nicht-GET-Anfragen werden nie vom Worker beantwortet.
- [x] **AC-7:** Einstellungen zeigen den Abschnitt Version: „Version {v} · aktuell“ und „Auf Neueres prüfen“; die Prüfung antwortet bei Gleichstand „aktuell“, bei Neuem „Neue Version bereit“ mit „Aktualisieren“; ohne Worker steht nur „Version {v}“ ohne Prüfknopf. Alle Texte in Deutsch und Englisch mit gleichen Schlüsseln und Platzhaltern; Tippflächen ≥ 44 px, Kontrast hell und dunkel.
- [x] **AC-8:** Die Vorlage `nginx-inbox.conf` lässt `/sw.js`, `/manifest.webmanifest`, `/version.js`, `/hinweise.js` und die Symbole mit derselben Drosselung durch; der Test in `test_betrieb.py` prüft sie.
- [x] **AC-9:** Tests laufen in Chromium, Firefox und WebKit grün; die bestehenden Tests bleiben grün.

## Dialog

### Runde 1
**Adversary:** Versuche Phantom-Update, Worker-Übergriffe, Sofort-Übernehmen, Mehrfach-Neuladen, CSP-Lockerung, offene Wege mit Daten, nginx, Textschlüssel. Gesamtlauf mit .venv des Hauptrepos: 1912 passed, 30 skipped (alle 30: `flock fehlt` in test_betrieb.py, macOS, nicht diese Änderung); gezielt test_oberflaeche_version/installierbar/texte/betrieb/seiten: 41 passed, 30 skipped, in Chromium, Firefox, WebKit.
**Implementierer:** (Spec und Code gelesen, nicht befragt.)

Befunde Runde 1 (Code gelesen):
- Phantom: `version_berechnen` (inbox/seiten.py:75) hasht nur Pfad, Länge, Inhalt, sortiert; kein Zeitstempel, kein Zufall. sw.js-Bytes hängen nur von Version und HUELLE ab (seiten.py:100-103). Test test_sw_version_stabil... belegt Gleichheit nach Neustart und Änderung bei neuer app.css.
- Worker (sw.js:64-73): Nicht-GET und fremde Herkunft: `return` ohne respondWith. `respondWith` nur für `/api/texte`, `/` und Pfade in HUELLE. Alles andere unter /api/ wird nicht angefasst. skipWaiting nur in der Nachricht `uebernehmen` (sw.js:27), kein clients.claim (Datei enthält keines), kein skipWaiting in install.
- Neuladen: version.js:99-103 Merker `neugeladen`; controllerchange lädt nur bei `hatteSteuernden || gewuenscht` (version.js:110); `aktualisieren` ist durch `gewuenscht` einmalig.
- CSP: seiten.py:22-23 nur um manifest-src und worker-src erweitert.
- Offene Wege: OFFEN (seiten.py:47) liefert nur Hülle/Manifest/Worker/Texte, GET-only (dienst.py:103); POST wird in Test mit 401/404/405 geprüft.
- nginx: sieben `location =`-Zeilen mit gleicher Drosselung; Test prüft pro Pfad.
- Texte: de/en gleiche fünf Schlüssel und Platzhalter {v}; test_texte prüft Gleichheit der Kataloge.

### Runde 2
**Adversary:** Bewertung der bekannten Abweichungen und Randfälle.
**Implementierer:** (nicht befragt.)

1. Version-Regel ohne steuernden Worker (version.js:66-69): Vergleich neuester Worker gegen Meta-Wert der Seite. Notwendig, weil eine Seite ohne Steuerung (Erstbesuch, Hard-Reload) sonst nie Neues erkennt. Phantom nur möglich, wenn die Seite ein veraltetes index.html trägt; index.html kommt mit `Cache-Control: no-store` (dienst.py:43), also nicht. Erstinstallation: aktiver Worker = Meta, kein Hinweis. Akzeptiert, jedoch Abweichung von der Spec-Zeile "wartender Worker und steuernder Worker"; Spec-Klarstellung nötig (LOW, F001).
2. texte.text() ohne Angaben formatiert nicht (texte.py:15): im Katalog kein `{{` (grep leer), keine Aufrufer mit literalen Klammern ohne Angaben; Verhalten gleich zu /api/texte. Unbedenklich.
3. app.js zeigen() (app.js:1233): leere Adresse wird nicht mehr überschrieben; ziel kommt aus `erlaubt[0]`, Anzeige unverändert; Nachteil nur, dass die Adresszeile leer bleibt. Alle bestehenden Oberflächentests grün. Unbedenklich.
4. Testhelfer seite(worker=True) mit service_workers=block in drei Tests: nötig, damit alte Tests nicht vom Worker beeinflusst werden; die Worker-Tests laufen mit Worker. Unbedenklich.
5. sw.js-Vorlage fließt in die Version ein (seiten.py:100): richtig, sonst bliebe eine Änderung am Worker ohne Versionswechsel unbemerkt; bleibt deterministisch.

Lücken in den Tests (keine Fehler im Code):
- F002 (LOW): AC-6 Offline-Test läuft nur in Chromium; der Prüfpunkt "/api/stand offline = Netzfehler" würde auch ohne Worker bestehen, beweist also nicht, dass der Worker nichts beantwortet. Der Code (sw.js:64-73) erfüllt es.
- F003 (LOW): Tippfläche des Knopfes "Aktualisieren" und ein eigener Kontrast-Test des Abschnitts Version fehlen in test_oberflaeche_version.py; abgedeckt nur durch die vorhandenen axe-Prüfungen der Einstellungen und CSS min-height 44 px (app.css, `.version-satz + .knoepfe .knopf`).

Findings:
  F001: Spec-Klarstellung nötig (LOW)
    Code reference: inbox/oberflaeche/version.js:66
    Description: ohne steuernden Worker vergleicht der Code den neuesten Worker mit dem Meta-Wert; die Spec nennt "steuernder Worker da" als Bedingung. Frage: Soll die Spec diesen Fall (Seite ohne Steuerung) ausdrücklich so festlegen?
  F002: Severity LOW, Category edge_case
    Code reference: tests/test_oberflaeche_version.py:112
    Description: AC-6-Test nur Chromium, Beweis zu Nicht-GET/api schwach.
  F003: Severity LOW, Category edge_case
    Code reference: tests/test_oberflaeche_version.py:125
    Description: kein Test für Größe von "Aktualisieren" und eigenen Kontrast.

Confirmation:
  AC: AC-1
    Code reference: inbox/seiten.py:40
    Evidence: Manifest mit standalone, start_url, scope, vier Symbolen; index.html (inbox/oberflaeche/index.html:7-12) verweist auf Manifest, Apple-Symbol, theme-color; test_manifest_und_symbole_ohne_sitzung grün.
    Status: CONFIRMED
  AC: AC-2
    Code reference: inbox/seiten.py:22
    Evidence: nur manifest-src und worker-src ergänzt; OFFEN nur GET, Test grün.
    Status: CONFIRMED
  AC: AC-3
    Code reference: inbox/seiten.py:75
    Evidence: SHA-256/12 ohne Zeit/Zufall; dienst.py:71 setzt no-cache; Test mit Neustart und Änderung grün.
    Status: CONFIRMED
  AC: AC-4
    Code reference: inbox/oberflaeche/version.js:54
    Evidence: Erstinstallation, Neuladen, Prüflauf ohne Hinweis in drei Browsern grün.
    Status: CONFIRMED
  AC: AC-5
    Code reference: inbox/oberflaeche/version.js:89
    Evidence: genau ein Hinweis, ein Neuladen, danach kein Hinweis; drei Browser grün.
    Status: CONFIRMED
  AC: AC-6
    Code reference: inbox/oberflaeche/sw.js:64
    Evidence: respondWith nur GET, /api/texte und Hülle; Offline-Start grün (Chromium).
    Status: CONFIRMED
  AC: AC-7
    Code reference: inbox/texte_de.py:468
    Evidence: fünf Schlüssel de/en gleich; Abschnitt mit und ohne Worker getestet.
    Status: CONFIRMED
  AC: AC-8
    Code reference: betrieb/nginx-inbox.conf:45
    Evidence: sieben Wege mit burst=60 nodelay; Test grün.
    Status: CONFIRMED
  AC: AC-9
    Code reference: inbox/texte_en.py:468
    Evidence: Gesamtlauf 1912 passed, 30 skipped (flock, macOS), 0 failed.
    Status: CONFIRMED
  AC: Datei
    Code reference: inbox/dienst.py:71
    Evidence: Cache-Control no-cache nur für /sw.js bei 200.
    Status: CONFIRMED
  AC: Datei
    Code reference: inbox/oberflaeche/app.js:1233
    Evidence: Hash-Umschreiben nur bei nicht leerer Adresse; Version-Abschnitt app.js:1138.
    Status: CONFIRMED
  AC: Datei
    Code reference: inbox/texte.py:15
    Evidence: Formatierung nur mit Angaben.
    Status: CONFIRMED

## Herkunft der Vorbedingungen

kein Sprachprofil konfiguriert (`precondition_origins.default_lang`)

## Verdict
VERDICT: VERIFIED
Alle neun Punkte belegt; 0 Fehlschläge; nur drei LOW-Hinweise (Spec-Klarstellung, zwei Testlücken).

## Geprüfte Dateien

- sha256:3e52db2dca323497cc0a7d57e8576d9bd8af58d720d6a982537963f5e13671a0  betrieb/nginx-inbox.conf
- sha256:76c48fa3220d539de38f7690d5a6b4dd628098e286523de505b13966fc90add5  inbox/dienst.py
- sha256:987e3c9eaa47e3d7a93cadf1e909ce3666740321b0bf90a6edf8a16bd3c68773  inbox/oberflaeche/app.js
- sha256:b10e53fcc8c95d439cf2016a44558b2c533037ea891019b427910d9a387ecd01  inbox/oberflaeche/sw.js
- sha256:267861cda5ce9a2635ed73ce127ab602df0963090d8b8f84fba2ada762b98e83  inbox/oberflaeche/version.js
- sha256:7a14a2d5c8bd98c4a0a1b56ac6c2ae7e80db8160cf760c61f49009b24357232b  inbox/seiten.py
- sha256:8c147239933d1013f475143c9e6fe3892921ae28b05c44aacd73d4a7f44188b1  inbox/texte.py
- sha256:1bd48145f98b83004e917dcc55a98bb17a93d7efc355259166a88f75b5ad543e  inbox/texte_de.py
- sha256:1703489c03bd052464855ebf09a2db194d8ecad044cb8305fe5ca822a31827fa  inbox/texte_en.py
- sha256:39dce5094ef7c75beff4e4daa16a46268a352bc84ee224ce7f406dd2465f2380  tests/test_oberflaeche_version.py

## Prüfbasis

- base: 8f22088b63741a8d821c081b3b3f99430a1bffdc
- blob:a5db5afbc82323195ac1cbb7c31eb447d64dcd0f  betrieb/nginx-inbox.conf
- blob:b67a4bdddb1507d3567e2c49d533a35fcfbbab77  inbox/dienst.py
- blob:22aeb595825cd654bd9fa071bbf75fe19d622ca9  inbox/oberflaeche/app.js
- blob:cffb88cb70c271edcd0cb317a5b96328a3478ee1  inbox/oberflaeche/sw.js
- blob:ec9ad9c2fe238a306d7b6cbb4d8ddbbb2e8cc50a  inbox/oberflaeche/version.js
- blob:08d9ef1f64b8020b0bf08d32e746d0978fb255cb  inbox/seiten.py
- blob:20fd77097c973d4f9cb25b2130d2a704fc070a2c  inbox/texte.py
- blob:94c010d9f38a5e2d4407f2dc37e2e5c7ef8a86ce  inbox/texte_de.py
- blob:21d4e3728ac09687d3c69eff28ef71f28cd45a60  inbox/texte_en.py
- blob:dc4d3970ad38712cb28f2d22812f625d79141d4d  tests/test_oberflaeche_version.py
- fp:f1c6e3e5e132f024890e4310e6906ae87198a4a3ba645bdecec2171991f0217d  betrieb/nginx-inbox.conf
- fp:8f9ab4f52f58bb50e515bfa3b6e1e502e11836bc18de2cd19bab662da1ac2fd1  inbox/dienst.py
- fp:d692f29cb56c106646e0d30fdc373d1b6de31f4dddc9e4c2333a91049cf5017b  inbox/oberflaeche/app.js
- fp:1a3e3f71feb94cc2f8f4f647dc4ff7332eaf07c1568d36dc2f29ea1ee8ead910  inbox/oberflaeche/sw.js
- fp:f4c28665ffd1778c270e3848e00756f5f611adc56bdd27bb21464d9d122bd849  inbox/oberflaeche/version.js
- fp:f6843a26b1fd093c7a2a105fb5ea23ab9dc78fc5aebb1f95515fb473e7d78883  inbox/seiten.py
- fp:f1f9b8d9d9a9d9046c8e6c9105a61f188e89b45ce4d249ee445bb7131f5d9be3  inbox/texte.py
- fp:23d9461567ed5878aef1771902c70f5607b439e68c61f383355071f807425a2b  inbox/texte_de.py
- fp:8fd34cac65cb16e1e20a8c2e54393654d7c3c789d25844dd7e495d72e85a0908  inbox/texte_en.py
- fp:f4e17833816d677e07e3a33a272bb93f1f0cc10fb7033c9a3d94152488b94d50  tests/test_oberflaeche_version.py

## Geprüfte Dateien

- sha256:3e52db2dca323497cc0a7d57e8576d9bd8af58d720d6a982537963f5e13671a0  betrieb/nginx-inbox.conf
- sha256:76c48fa3220d539de38f7690d5a6b4dd628098e286523de505b13966fc90add5  inbox/dienst.py
- sha256:987e3c9eaa47e3d7a93cadf1e909ce3666740321b0bf90a6edf8a16bd3c68773  inbox/oberflaeche/app.js
- sha256:b10e53fcc8c95d439cf2016a44558b2c533037ea891019b427910d9a387ecd01  inbox/oberflaeche/sw.js
- sha256:267861cda5ce9a2635ed73ce127ab602df0963090d8b8f84fba2ada762b98e83  inbox/oberflaeche/version.js
- sha256:7a14a2d5c8bd98c4a0a1b56ac6c2ae7e80db8160cf760c61f49009b24357232b  inbox/seiten.py
- sha256:8c147239933d1013f475143c9e6fe3892921ae28b05c44aacd73d4a7f44188b1  inbox/texte.py
- sha256:1bd48145f98b83004e917dcc55a98bb17a93d7efc355259166a88f75b5ad543e  inbox/texte_de.py
- sha256:1703489c03bd052464855ebf09a2db194d8ecad044cb8305fe5ca822a31827fa  inbox/texte_en.py
- sha256:39dce5094ef7c75beff4e4daa16a46268a352bc84ee224ce7f406dd2465f2380  tests/test_oberflaeche_version.py

## Prüfbasis

- base: 8f22088b63741a8d821c081b3b3f99430a1bffdc
- blob:a5db5afbc82323195ac1cbb7c31eb447d64dcd0f  betrieb/nginx-inbox.conf
- blob:b67a4bdddb1507d3567e2c49d533a35fcfbbab77  inbox/dienst.py
- blob:22aeb595825cd654bd9fa071bbf75fe19d622ca9  inbox/oberflaeche/app.js
- blob:cffb88cb70c271edcd0cb317a5b96328a3478ee1  inbox/oberflaeche/sw.js
- blob:ec9ad9c2fe238a306d7b6cbb4d8ddbbb2e8cc50a  inbox/oberflaeche/version.js
- blob:08d9ef1f64b8020b0bf08d32e746d0978fb255cb  inbox/seiten.py
- blob:20fd77097c973d4f9cb25b2130d2a704fc070a2c  inbox/texte.py
- blob:94c010d9f38a5e2d4407f2dc37e2e5c7ef8a86ce  inbox/texte_de.py
- blob:21d4e3728ac09687d3c69eff28ef71f28cd45a60  inbox/texte_en.py
- blob:dc4d3970ad38712cb28f2d22812f625d79141d4d  tests/test_oberflaeche_version.py
- fp:f1c6e3e5e132f024890e4310e6906ae87198a4a3ba645bdecec2171991f0217d  betrieb/nginx-inbox.conf
- fp:8f9ab4f52f58bb50e515bfa3b6e1e502e11836bc18de2cd19bab662da1ac2fd1  inbox/dienst.py
- fp:d692f29cb56c106646e0d30fdc373d1b6de31f4dddc9e4c2333a91049cf5017b  inbox/oberflaeche/app.js
- fp:1a3e3f71feb94cc2f8f4f647dc4ff7332eaf07c1568d36dc2f29ea1ee8ead910  inbox/oberflaeche/sw.js
- fp:f4c28665ffd1778c270e3848e00756f5f611adc56bdd27bb21464d9d122bd849  inbox/oberflaeche/version.js
- fp:f6843a26b1fd093c7a2a105fb5ea23ab9dc78fc5aebb1f95515fb473e7d78883  inbox/seiten.py
- fp:f1f9b8d9d9a9d9046c8e6c9105a61f188e89b45ce4d249ee445bb7131f5d9be3  inbox/texte.py
- fp:23d9461567ed5878aef1771902c70f5607b439e68c61f383355071f807425a2b  inbox/texte_de.py
- fp:8fd34cac65cb16e1e20a8c2e54393654d7c3c789d25844dd7e495d72e85a0908  inbox/texte_en.py
- fp:f4e17833816d677e07e3a33a272bb93f1f0cc10fb7033c9a3d94152488b94d50  tests/test_oberflaeche_version.py
