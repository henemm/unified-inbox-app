# Adversary Dialog — anmelde-code-claude-verbinden
Spec: docs/specs/fast/anmelde-code-claude-verbinden.md
Datum: 2026-12-25 05:27

## Checkliste
- [x] **AC-1:** Auf „Anmelden“ führt der Link „Ich habe einen Code“ per Tipp zur Seite „Erstes Gerät einrichten“; der Link ist per Tastatur erreichbar und mindestens 44 px hoch.
- [x] **AC-2:** Auf „Erstes Gerät einrichten“ steht der Satz mit beiden Wegen zum Code (Server und angemeldetes Gerät, Setup › Angemeldete Geräte › Gerät hinzufügen) in Deutsch und Englisch aus dem Textkatalog.
- [x] **AC-3:** In Setup zeigt „Zugänge von Claude“ immer die Schaltfläche „Claude verbinden“, auch wenn es noch keinen Zugang gibt; die Anleitung ist zunächst zu (`aria-expanded="false"`) und öffnet und schließt per Tipp.
- [x] **AC-4:** Die aufgeklappte Anleitung hat die fünf Schritte in der freigegebenen Reihenfolge; Schritt 2 zeigt die eingestellte Adresse der Instanz (vom Dienst geliefert) mit `/mcp` am Ende, ohne dass eine Adresse im Repo (Quelltext, Katalog) steht.
- [x] **AC-5:** „Kopieren“ legt genau diese Adresse in die Zwischenablage und zeigt danach „Kopiert.“; misslingt das Kopieren, erscheint der allgemeine Fehlertext statt „Kopiert.“.
- [x] **AC-6:** Alle neuen sichtbaren Texte stehen im Katalog auf Deutsch und Englisch (Test der Kataloge gleich vollständig), Seiten ohne Verstöße der Barrierefreiheitsprüfung (axe) und ohne waagerechtes Scrollen bei 390 px.
- [x] **AC-7:** Beide Wege sind in den drei Browsern (Chromium, Firefox, WebKit) durchgespielt.

## Dialog

### Runde 1
**Adversary:** Diff gelesen. qa_gate --run scheitert zunächst (kein .venv im Worktree, mit Link danach Timeout 600 s bei 73 %, Maschine belegt). Ersatz: Suite ohne neue Datei einzeln (1992 Punkte, 0 F/E, ca. 30 s alte Skips) und neue Datei (34 passed, Chromium/Firefox/WebKit).
- (a) Keine Adresse im Quelltext: app.js hat nur `adresse + '/mcp'` aus der API; Katalog ohne Host. test_keine_adresse_im_repo grün.
- (b) Leere Adresse: app.js:1356 gibt nur den Satz zurück, kein Knopf; Test mit `adresse: ""` grün.
- (c) Kopieren: app.js:1362 `writeText(ziel)`, Fehler -> `t('web.fehler')`; Tests mit Stub prüfen exakten Text und Fehlerfall.
- (d) aria-expanded startet "false", wird umgeschaltet; echte button/a-Elemente (Tastatur); min-height 44 px (app.css:64); Test misst 44 px, Tastatur, axe.
- (e) DE/EN je 13 neue Schlüssel; EN-Verweise "Claude connections", "Signed-in devices" stimmen mit den Titeln überein.
- (f) `el()` setzt `text` per textContent (app.js:14-21); die Adresse wird nie als HTML eingesetzt.
- (g) /api/zugaenge: nur Feld `adresse` ergänzt (dienst.py:509), `zugaenge` unverändert; öffentliche INBOX_ADRESSE, keine Geheimnisse.
- (h) Gegenproben in Kopie im Scratchpad (Worktree unberührt): M1 falscher Text kopiert, M2 Leer-Pfad entfernt, M3 aria-expanded nicht umgeschaltet, M4 Dienst liefert leere Adresse, M5 Fehlerfall zeigt "Kopiert.", M6 Adresse mit Zusatz, M7 EN-Schlüssel fehlt, M8 Link 20 px hoch: jeweils rot.
**Implementierer:** keine Rückmeldung nötig.

### Runde 2
**Adversary:** Nachprüfung der Gegenproben: alle 8 Mutationen ließen den jeweiligen Test rot werden (`1 failed`); Originale zurückgespielt, git status des Worktrees nur die erwarteten Dateien. Eine 9. Mutation (html statt text) wäre vom Test nicht als XSS erkannt, aber der Code nutzt textContent: kein Befund. Link-Tastaturtest vorhanden (Tab, Alt+Tab in WebKit, Enter). Kein Regress: übrige Suite 0 Fehlschläge.
**Implementierer:** keine Rückmeldung nötig.

### Confirmations
- AC-1 CONFIRMED: Code reference: inbox/oberflaeche/app.js:116 (Link auf #/erstes-geraet, app.css:64 44 px).
- AC-2 CONFIRMED: Code reference: inbox/texte_de.py:274 (und texte_en.py:274).
- AC-3 CONFIRMED: Code reference: inbox/oberflaeche/app.js:1370 (aria-expanded false, Abschnitt immer gerendert, Zeile 1421).
- AC-4 CONFIRMED: Code reference: inbox/dienst.py:509 (Feld adresse), app.js:1355 (Adresse + /mcp).
- AC-5 CONFIRMED: Code reference: inbox/oberflaeche/app.js:1362 (writeText(ziel), Fehler t('web.fehler')).
- AC-6 CONFIRMED: Code reference: inbox/texte_en.py:493 (Katalog gleich; axe und 390 px grün).
- AC-7 CONFIRMED: Code reference: tests/test_oberflaeche_anmelden_code.py:1 (34 passed in chromium, firefox, webkit).
- Dateiabdeckung: Code reference: inbox/texte_de.py:487 und inbox/texte_en.py:487

### Findings
Finding:
  ID: F001
  Severity: LOW
  Category: anti_pattern
  Code reference: tests/test_oberflaeche_anmelden_code.py:131
  Description: test_keine_adresse_im_repo prüft nur app.js und neue Katalogtexte, nicht dienst.py u. a.
  Spec requirement: AC-4 — keine Adresse im Repo (Quelltext, Katalog)
  Conflict: Abdeckung enger als der Wortlaut; Code selbst ist sauber.
  Remediation: Optional Suche auf alle Dateien unter inbox/ ausweiten.

Finding:
  ID: F002
  Severity: LOW
  Category: edge_case
  Code reference: inbox/oberflaeche/app.js:1355
  Description: qa_gate.py --run scheitert in dieser Umgebung (Worktree ohne .venv, danach Timeout 600 s bei 73 %). Kein Codefehler.
  Spec requirement: Definition of Done — alle Tests grün
  Conflict: Run-Stempel nicht erzeugt; Hauptsitzung muss qa_gate erneut anstoßen.
  Remediation: .venv-Link im Worktree und größere Zeitgrenze, oder gezielten Lauf nutzen.

## Code-Belege je Datei
Code reference: inbox/dienst.py:509
Code reference: inbox/oberflaeche/app.js:116
Code reference: inbox/oberflaeche/app.js:1370
Code reference: inbox/texte_de.py:274
Code reference: inbox/texte_en.py:274

## Herkunft der Vorbedingungen

kein Sprachprofil konfiguriert (`precondition_origins.default_lang`)

## Verdict

VERDICT: VERIFIED

## Geprüfte Dateien

- sha256:9025da63df6a8b157b8d70aa2f0019650317c2e0b64398f9741da2b33cfd357a  inbox/dienst.py
- sha256:a8fc045ac0dfdee7e851c16279e16e7ae21cefe45c822701be74b7e69d7bf143  inbox/oberflaeche/app.js
- sha256:a1710fdc0b0e05eedf1869b1f01349d94973373355cb49fcb9fdf38cd5cefe93  inbox/texte_de.py
- sha256:f473a8d4470aaa691e39004d22ea47aff3964a1f03df1595eede2cbcc6d6724e  inbox/texte_en.py
- sha256:9b2922a7f2a5941618ae50ff1708d7e5d215d729ac3d8ea78b2e70cee97200a2  tests/test_oberflaeche_anmelden_code.py

## Prüfbasis

- base: a5d7aa1ced77bbaa7d11af9091c316bb5eaedf75
- blob:c4eb6497403f80249057295ff402b031e573311e  inbox/dienst.py
- blob:091ca32809032994485b4c41b9f7fa1608a656ef  inbox/oberflaeche/app.js
- blob:94909df678abcd6c504744626b2fffafe605e788  inbox/texte_de.py
- blob:25c6a78ea145ddbb8458da08883c6c19dc5a0723  inbox/texte_en.py
- blob:f2de51923921cc530572e4dfbe3b9aca53439267  tests/test_oberflaeche_anmelden_code.py
- fp:741351631df5eca59979b729c74e8ebaa494af785d5c1f2621a903050399a43e  inbox/dienst.py
- fp:244d25011fd5d4f08376d981cb5c85b51853ee74a2c446378d663a235e8b3caa  inbox/oberflaeche/app.js
- fp:0f6978360bc1f2393bab0e2a1753e4ad70fd78b8cc9ce69a40ad48cde3def27f  inbox/texte_de.py
- fp:0daa7cf24282e1916482ea2d2fa47ca5a93fcfe5bad794399c124117d4a7296a  inbox/texte_en.py
- fp:9fe5af54df21b9889a33724c3914d59e65a5bbff59d48bcfb6d7e984217836ae  tests/test_oberflaeche_anmelden_code.py

## Geprüfte Dateien

- sha256:9025da63df6a8b157b8d70aa2f0019650317c2e0b64398f9741da2b33cfd357a  inbox/dienst.py
- sha256:a8fc045ac0dfdee7e851c16279e16e7ae21cefe45c822701be74b7e69d7bf143  inbox/oberflaeche/app.js
- sha256:a1710fdc0b0e05eedf1869b1f01349d94973373355cb49fcb9fdf38cd5cefe93  inbox/texte_de.py
- sha256:f473a8d4470aaa691e39004d22ea47aff3964a1f03df1595eede2cbcc6d6724e  inbox/texte_en.py
- sha256:9b2922a7f2a5941618ae50ff1708d7e5d215d729ac3d8ea78b2e70cee97200a2  tests/test_oberflaeche_anmelden_code.py

## Prüfbasis

- base: a5d7aa1ced77bbaa7d11af9091c316bb5eaedf75
- blob:c4eb6497403f80249057295ff402b031e573311e  inbox/dienst.py
- blob:091ca32809032994485b4c41b9f7fa1608a656ef  inbox/oberflaeche/app.js
- blob:94909df678abcd6c504744626b2fffafe605e788  inbox/texte_de.py
- blob:25c6a78ea145ddbb8458da08883c6c19dc5a0723  inbox/texte_en.py
- blob:f2de51923921cc530572e4dfbe3b9aca53439267  tests/test_oberflaeche_anmelden_code.py
- fp:741351631df5eca59979b729c74e8ebaa494af785d5c1f2621a903050399a43e  inbox/dienst.py
- fp:244d25011fd5d4f08376d981cb5c85b51853ee74a2c446378d663a235e8b3caa  inbox/oberflaeche/app.js
- fp:0f6978360bc1f2393bab0e2a1753e4ad70fd78b8cc9ce69a40ad48cde3def27f  inbox/texte_de.py
- fp:0daa7cf24282e1916482ea2d2fa47ca5a93fcfe5bad794399c124117d4a7296a  inbox/texte_en.py
- fp:9fe5af54df21b9889a33724c3914d59e65a5bbff59d48bcfb6d7e984217836ae  tests/test_oberflaeche_anmelden_code.py
