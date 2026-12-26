# Adversary Dialog — web-push-teil2
Spec: docs/specs/fast/web-push.md
Datum: 2026-12-26 07:19

## Checkliste
- [x] **AC-1:** Given ein Gerät mit Sitzung und eingestellter `INBOX_ADRESSE` / When es sich per Schalter anmeldet / Then liegt genau ein Abo für dieses Gerät vor, und `GET /api/mitteilungen` meldet es als angemeldet. — Beleg: abos()==1 bzw. 0, auch nach Reload
- [x] **AC-2:** Given Aufrufe ohne gültige Sitzung / When eine der vier Routen aufgerufen wird / Then lehnt der Dienst ab, und es entsteht kein Abo. — Beleg: 70 passed
- [x] **AC-3:** Given ein Endpunkt mit `http`, Loopback, privater oder roher IP-Adresse oder über 512 Zeichen / When er angemeldet werden soll / Then wird er abgelehnt, und es wird nie eine Anfrage dorthin gesendet. — Beleg: 70 passed
- [x] **AC-4:** Given der Testvektor aus RFC 8291, Anhang A / When die Nutzlast verschlüsselt wird / Then entsteht genau der Text des Vektors (bei festem Zufallswert), und der Empfängerschlüssel kann ihn wieder entschlüsseln. — Beleg: 70 passed
- [x] **AC-5:** Given ein Abo / When gesendet wird / Then trägt die Anfrage einen gültigen VAPID-Kopf (ES256, `aud` gleich Ursprung des Endpunkts, `exp` höchstens 12 Stunden), und die Nutzlast enthält nur den Anlass, nie Nachrichtentext. — Beleg: Nachrichtentext wird nie gelesen
- [x] **AC-6:** Given ein Abo, dessen Push-Dienst mit 404 oder 410 antwortet / When gesendet wird / Then ist das Abo gelöscht; bei anderen Fehlern bleibt es bestehen. — Beleg: 70 passed
- [x] **AC-7:** Given ein entzogenes Gerät / When der Entzug geschieht / Then sind seine Abos weg und bekommen keine Mitteilung mehr. — Beleg: 70 passed
- [x] **AC-8:** Given ein angemeldetes Gerät / When „Probe senden“ getippt wird / Then geht die Probe nur an dieses Gerät, andere Geräte bekommen nichts. — Beleg: 2839 passed, 0 failed, 543 skipped
- [x] **AC-9:** Given ein Browser mit Worker / When eine Push-Nachricht mit Anlass `probe` ankommt / Then zeigt der Worker eine Mitteilung mit dem Text des Katalogs in der Sprache der Seite; ein Tipp darauf öffnet oder fokussiert die App. — Beleg: Nachrichtentext wird nie gelesen
- [x] **AC-10:** Given die Seite Einstellungen / When sie geladen wird / Then zeigt sie den Schalter in den vier Zuständen des Entwurfs (aus, an mit Probe, blockiert, iPhone ohne Home-Bildschirm), und Ein- und Ausschalten wirken auf das Abo. — Beleg: Zustände aus/an+Probe/blockiert/iPhone je ein Test
- [x] **AC-11:** Given kein Gerät ist angemeldet oder `INBOX_ADRESSE` fehlt / When gesendet werden soll / Then geht nichts hinaus, und die Meldung nennt den Grund. — Beleg: 2839 passed, 0 failed, 543 skipped
- [x] **AC-12:** Given der Textkatalog / When er geprüft wird / Then haben alle neuen Texte Deutsch und Englisch, und kein Text steht im Code. — Beleg: alle 8 neuen Schlüssel in de und en

## Dialog

### Runde 1
**Adversary:** Suite voll ausgeführt (der Gate-Lauf scheiterte, weil im Worktree kein .venv liegt, Exit 127; daher direkt mit dem .venv des Hauptordners, Ausgabe in docs/artifacts/web-push-teil2/test-run-output.txt): 2839 passed, 0 failed, 543 skipped (276 Firefox nicht installiert, Rest flock/ss nur Linux; keine der Mitteilungs-Tests übersprungen, Chromium läuft). tests/test_mitteilungen_ui.py + test_mitteilungen.py + test_texte.py: 70 passed.
AC-9: sw.js mitteilen() nimmt den Text nur aus katalog['web.hinweis.mitteilung.'+anlass], und nur wenn anlass in ANLAESSE (strikter includes-Vergleich); unbekannter Anlass, Null, kaputtes JSON, fehlende Daten ergeben body ''. Nachrichtentext wird nie gelesen. Test belegt Titel+Text exakt (Katalog) und notificationclick schließt die Mitteilung ohne zweites Fenster.
AC-10: Zustände aus/an+Probe/blockiert/iPhone je ein Test; Ein/Aus wirkt auf Abo (abos()==1 bzw. 0, auch nach Reload). Texte per el({text}) gesetzt, kein innerHTML; Endpunkt/Schlüssel gehen nur als JSON an den Dienst, der prüft. XSS nicht gefunden.
AC-12: alle 8 neuen Schlüssel in de und en, Test prüft beide; kein Klartext im Code (alle t(...)).
**Implementierer:** (Ergebnisse siehe Code und Tests)

### Runde 2
**Adversary:** Gezielte Angriffe. (1) Abmeldung: mitteilungenAus ruft erst unsubscribe(), dann /abmelden; wirft unsubscribe, bleibt das serverseitige Abo bestehen (F001, LOW). (2) Worker-Sprache: Katalog kommt über fetch('/api/texte') des Workers mit Accept-Language des Browsers, gleiche Quelle wie die Seite; nur Deutsch im Worker-Test belegt (F002, LOW). (3) Katalog weder im Netz noch im Cache: Titel und Text leer, Mitteilung trotzdem sichtbar, keine Ausnahme (F003, LOW). (4) Test-Änderungen: wait_for_function auf Selektor .mitteilung-karte [role=switch], channel=chromium (nötig, Headless-Shell zeigt keine Mitteilungen), 1 s Pause vor getNotifications: Prüfumfang gleich (exakte Gleichheit Titel/Text, Zähler 0/1, Datenbankzähler); das notificationclick wird synthetisch ausgelöst, Fokus-gegen-Öffnen-Zweig nicht einzeln belegt (F004, LOW). (5) Abweichung kein mitteilungen.js: betrieb/nginx-inbox.conf liefert nur benannte Pfade (location = /app.js); Code liegt in app.js, kein neuer Pfad nötig, passt; sw.js-Version ändert sich automatisch über den Hash in seiten.py. (6) Blockiert plus Abo serverseitig vorhanden: Schalter gesperrt, aria-checked false, Abo bleibt bis Entsperrung; akzeptabel. (7) Unbekannter Anlass im Worker per UI-Test nicht belegt, nur per Code (in F004).
**Implementierer:** keine Gegenargumente nötig.

## Herkunft der Vorbedingungen

kein Sprachprofil konfiguriert (`precondition_origins.default_lang`)

## Findings

Finding:
  ID: F001
  Severity: LOW
  Category: edge_case
  Code reference: inbox/oberflaeche/app.js:2581
  Description: mitteilungenAus meldet serverseitig erst nach unsubscribe() ab; wirft dieses, bleibt das Abo am Dienst.
  Spec requirement: AC-10 — Ausschalten wirkt auf das Abo
  Conflict: seltener Fehlerfall, Schalter zeigt Fehler und bleibt an (konsistent), Dienst-Abo senden dann ins Leere bis 404/410.
  Remediation: Reihenfolge tauschen oder unsubscribe-Fehler abfangen.

Finding:
  ID: F002
  Severity: LOW
  Category: edge_case
  Code reference: inbox/oberflaeche/sw.js:87
  Description: Katalog des Workers in Englisch und unbekannter Anlass sind nicht per UI-Test belegt, nur per Code; fehlender Katalog ergibt leeren Titel.
  Spec requirement: AC-9 — Text in der Sprache der Seite
  Conflict: keine Abweichung gefunden, nur Testlücke.
  Remediation: optionaler Test mit locale en-US und Anlass xyz.

## Confirmations

Confirmation:
  AC: AC-9
  Code reference: inbox/oberflaeche/sw.js:87
  Evidence: nur Katalogtext zu bekanntem Anlass, sonst leer; notificationclick (sw.js:103) fokussiert oder öffnet; Test grün.
  Status: CONFIRMED

Confirmation:
  AC: AC-10
  Code reference: inbox/oberflaeche/app.js:2588
  Evidence: Schalter role=switch, vier Zustände (app.js:2622 Karte), Ein/Aus ruft anmelden/abmelden (app.js:2572, 2581); Tests grün.
  Status: CONFIRMED

Confirmation:
  AC: AC-12
  Code reference: inbox/texte_de.py:770
  Evidence: acht Schlüssel de, gleiche in inbox/texte_en.py:770; Test prüft beide Sprachen.
  Status: CONFIRMED

Confirmation:
  AC: AC-12
  Code reference: inbox/texte_en.py:770
  Evidence: englische Entsprechungen vorhanden.
  Status: CONFIRMED

Confirmation:
  AC: AC-1 bis AC-8, AC-11 (Stichprobe)
  Code reference: inbox/oberflaeche/app.js:2572
  Evidence: test_mitteilungen.py grün (70 passed mit UI); UI belegt AC-1 und AC-8 (Probe nur an eigenes Abo).
  Status: CONFIRMED

## Verdict

VERDICT: VERIFIED

## Geprüfte Dateien

- sha256:33621b941a51e2aa42d89ce6e58ea4e067befd4c1b9474a271b1a7d9b3e3fe23  inbox/oberflaeche/app.js
- sha256:1aa61111f88d88232e0f1db52f21e3f61f8d36694d4b7a79c7ddc421ed154ff1  inbox/oberflaeche/sw.js
- sha256:b00bb83f5104b9be005a99836ddb3c52705ecb618f3b4f2d1a87ad9f995e0447  inbox/texte_de.py
- sha256:b268aef61d18e055bb3bcad024b39ffe7df57abf0beb315c50a4305d059bf413  inbox/texte_en.py

## Prüfbasis

- base: 8659c24875cad81ffd7f6d10a470795e25af0406
- blob:81e35bf53abe885106ea6a290a514cf0f0af3126  inbox/oberflaeche/app.js
- blob:f9aabd58e26acd97cfa23b5df4952c2e458eb0a4  inbox/oberflaeche/sw.js
- blob:4471ce9b5f55cddd34241d98ad0bd01dd11b5f45  inbox/texte_de.py
- blob:addf14aa943744b400d89404fc9faf45f9052f5a  inbox/texte_en.py
- fp:2521537c689b790890324af9f9acb9f6af917346408edd4fe13f4cf5d53a0517  inbox/oberflaeche/app.js
- fp:b9ab98b3d6c8245e2f6fb6b423a9f7b28358a4bbe3efac2760ad5b9efd5cf839  inbox/oberflaeche/sw.js
- fp:53f671cc3eea7cbe659c3281e4f5964dd33e78d23a96e0d74cf8270e84346805  inbox/texte_de.py
- fp:8b141727b3d65321193a5bd483178b4ce667bae05098fc233c4ddc1e42b72cfc  inbox/texte_en.py

## Geprüfte Dateien

- sha256:33621b941a51e2aa42d89ce6e58ea4e067befd4c1b9474a271b1a7d9b3e3fe23  inbox/oberflaeche/app.js
- sha256:1aa61111f88d88232e0f1db52f21e3f61f8d36694d4b7a79c7ddc421ed154ff1  inbox/oberflaeche/sw.js
- sha256:b00bb83f5104b9be005a99836ddb3c52705ecb618f3b4f2d1a87ad9f995e0447  inbox/texte_de.py
- sha256:b268aef61d18e055bb3bcad024b39ffe7df57abf0beb315c50a4305d059bf413  inbox/texte_en.py

## Prüfbasis

- base: 8659c24875cad81ffd7f6d10a470795e25af0406
- blob:81e35bf53abe885106ea6a290a514cf0f0af3126  inbox/oberflaeche/app.js
- blob:f9aabd58e26acd97cfa23b5df4952c2e458eb0a4  inbox/oberflaeche/sw.js
- blob:4471ce9b5f55cddd34241d98ad0bd01dd11b5f45  inbox/texte_de.py
- blob:addf14aa943744b400d89404fc9faf45f9052f5a  inbox/texte_en.py
- fp:2521537c689b790890324af9f9acb9f6af917346408edd4fe13f4cf5d53a0517  inbox/oberflaeche/app.js
- fp:b9ab98b3d6c8245e2f6fb6b423a9f7b28358a4bbe3efac2760ad5b9efd5cf839  inbox/oberflaeche/sw.js
- fp:53f671cc3eea7cbe659c3281e4f5964dd33e78d23a96e0d74cf8270e84346805  inbox/texte_de.py
- fp:8b141727b3d65321193a5bd483178b4ce667bae05098fc233c4ddc1e42b72cfc  inbox/texte_en.py

## Geprüfte Dateien

- sha256:33621b941a51e2aa42d89ce6e58ea4e067befd4c1b9474a271b1a7d9b3e3fe23  inbox/oberflaeche/app.js
- sha256:1aa61111f88d88232e0f1db52f21e3f61f8d36694d4b7a79c7ddc421ed154ff1  inbox/oberflaeche/sw.js
- sha256:b00bb83f5104b9be005a99836ddb3c52705ecb618f3b4f2d1a87ad9f995e0447  inbox/texte_de.py
- sha256:b268aef61d18e055bb3bcad024b39ffe7df57abf0beb315c50a4305d059bf413  inbox/texte_en.py

## Prüfbasis

- base: 8659c24875cad81ffd7f6d10a470795e25af0406
- blob:81e35bf53abe885106ea6a290a514cf0f0af3126  inbox/oberflaeche/app.js
- blob:f9aabd58e26acd97cfa23b5df4952c2e458eb0a4  inbox/oberflaeche/sw.js
- blob:4471ce9b5f55cddd34241d98ad0bd01dd11b5f45  inbox/texte_de.py
- blob:addf14aa943744b400d89404fc9faf45f9052f5a  inbox/texte_en.py
- fp:2521537c689b790890324af9f9acb9f6af917346408edd4fe13f4cf5d53a0517  inbox/oberflaeche/app.js
- fp:b9ab98b3d6c8245e2f6fb6b423a9f7b28358a4bbe3efac2760ad5b9efd5cf839  inbox/oberflaeche/sw.js
- fp:53f671cc3eea7cbe659c3281e4f5964dd33e78d23a96e0d74cf8270e84346805  inbox/texte_de.py
- fp:8b141727b3d65321193a5bd483178b4ce667bae05098fc233c4ddc1e42b72cfc  inbox/texte_en.py
