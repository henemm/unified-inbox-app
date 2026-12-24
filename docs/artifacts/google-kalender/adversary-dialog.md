# Adversary Dialog — google-kalender
Spec: docs/specs/fast/google-kalender.md
Datum: 2026-12-24 15:33

## Checkliste
- [x] **AC-1:** Given ein nachgestellter Google-Dienst mit erfundenen Terminen, darunter einer mit drei Teilnehmern, den der Betreiber selbst angelegt hat / When ein Durchgang mit Art `google` läuft / Then stehen die Termine im Speicher, der Termin nennt Veranstalter und Teilnehmer mit Namen und Adresse, Räume fehlen. — Beweis: test_ac1_termine_mit_veranstalter_und_teilnehmern_ohne_raeume (tests/test_google_kalender.py, grün)
- [x] **AC-2:** Given derselbe Termin einmal als Abo-Text und einmal als Antwort der Schnittstelle, auch ein Einzeltermin einer Serie und ein ganztägiger / When beide gelesen werden / Then sind Kennung, Folge, Beginn, Ende und Ganztags gleich, sodass ein Wechsel von `abo` auf `google` unter demselben Kurznamen nichts doppelt anlegt. — Beweis: test_ac2_abo_und_schnittstelle_ergeben_dieselben_termine (tests/test_google_kalender.py, grün)
- [x] **AC-3:** Given eine Antwort über zwei Seiten / When ein Durchgang läuft / Then werden beide Seiten gelesen und ein zweiter Durchgang ändert nichts; was an der Quelle fehlt, verschwindet im Zeitraum. — Beweis: test_ac3_zwei_seiten_werden_gelesen_und_der_abgleich_stimmt, test_ac3_endlose_seiten_sind_eine_kaputte_antwort (tests/test_google_kalender.py, grün)
- [x] **AC-4:** Given ein entzogener Erneuerungsschlüssel (`invalid_grant`, `invalid_client`), 401 oder eine 403 ohne Kontingent-Grund beim Abruf / When ein Durchgang läuft / Then ist das Konto `gestoert` mit Grund `anmeldung` und kein Termin wird gelöscht; 403 mit `rateLimitExceeded`, `userRateLimitExceeded` oder `quotaExceeded` und 429 (Kalender wie Token-Adresse) ergeben `pause`, 5xx an der Token-Adresse und eine kaputte Antwort `antwort`. — Beweis: test_ac4_stoerungen_nennen_den_grund_und_loeschen_nichts; F001/F002-Tests (tests/test_google_kalender.py, grün)
- [x] **AC-5:** Given ein Titel mit Zeilenumbruch und `ATTENDEE:`-Text darin / When er umgesetzt wird / Then entsteht kein zusätzlicher Teilnehmer und der Titel ist einzeilig. — Beweis: test_ac5_zeilenumbruch_im_titel_erzeugt_keine_eigene_zeile (tests/test_google_kalender.py, grün)
- [x] **AC-6:** Given der Abruf läuft / When man die Anfragen am Ersatz-Server zählt / Then gehen an den Kalender nur GET mit `Bearer`-Zeichen, an die Token-Adresse genau ein POST, und eine Weiterleitung zu einem fremden Host wird nicht befolgt. — Beweis: test_ac6_nur_lesend_mit_bearer_und_ein_post_je_durchgang, test_ac6_weiterleitung_zu_fremdem_host_wird_nicht_befolgt (tests/test_google_kalender.py, grün)
- [x] **AC-7:** Given Einstellungen mit Art `google` / When Client-ID, Geheimnis oder Erneuerungsschlüssel fehlen oder die Adresse unverschlüsselt zu einem fremden Host zeigt / Then lehnt das Laden mit dem Kurznamen ab; Geheimnis und Erneuerungsschlüssel stehen weder in `repr` noch in der Fehlermeldung. — Beweis: test_ac7_einstellungen_art_google, test_ac7_unvollstaendige_angaben_werden_mit_dem_kurznamen_abgelehnt (tests/test_google_kalender.py, grün)
- [x] **AC-8:** Given die Anmeldehilfe läuft gegen einen nachgestellten Google-Dienst / When der Browser die Startseite öffnet und mit Code und richtigem `state` zurückkommt / Then steht in der Zieldatei (Rechte 0600) genau die Client-ID, das Geheimnis und der Erneuerungsschlüssel als Einstellungszeilen des Kurznamens, die Startweiterleitung enthält Bereich `calendar.events.readonly`, `code_challenge` und `state`, und die Ausgabe des Programms enthält keinen dieser Werte. — Beweis: test_ac8_anmeldehilfe_schreibt_die_drei_einstellungszeilen; F004-Test (tests/test_google_kalender.py, grün)
- [x] **AC-9:** Given die Anmeldehilfe läuft / When die Rückkehr einen falschen `state` oder einen Fehler von Google bringt / Then wird keine Datei geschrieben und die Seite zeigt den Fehlertext aus dem Textkatalog. — Beweis: test_ac9_falscher_state_oder_fehler_von_google_schreibt_keine_datei; F005-Test (tests/test_google_kalender.py, grün)

## Dialog

Testlauf des Prüfers: 148 bestanden, 0 fehlgeschlagen (gezielte Tests). Prüfskripte im Scratchpad (p1.py bis p5.py), nicht im Repo.

### Runde 1
**Adversary:** Zeileninjektion mit allen Steuerzeichen U+0000–U+001F, U+007F, U+0085, U+2028, U+2029, U+FEFF, U+200B, U+180E, U+2066 in summary, location, iCalUID, email, displayName (eingeschmuggelt ATTENDEE, BEGIN/END:VEVENT, UID). Sonderzeichen in CN und Adresse. Zeiten über den Sommerzeitwechsel, ganztägige Serien mit Einzeltermin, falsche Typen. Weiterleitung an der Token-Adresse, genau ein POST je Durchgang, höchstens 50 Seiten, Fehlerzuordnung nach Spec-Tabelle.
**Implementierer:**
- Injektion: kein zusätzlicher Teilnehmer, Veranstalter oder Termin. Code reference: inbox/google_kalender.py:139 (_rein ersetzt Cc/Zl/Zp durch Leerzeichen), Code reference: inbox/google_kalender.py:146 (_maskiert). Test test_ac5_zeilenumbruch_im_titel_erzeugt_keine_eigene_zeile grün.
- CN in Anführungszeichen, Adressen mit ; : , \ > werden verworfen. Code reference: inbox/google_kalender.py:170
- Abo und Schnittstelle gleich (Kennung, Folge, Beginn, Ende, Ganztags), auch über den Sommerzeitwechsel. Code reference: inbox/abruf_kalender.py:106 (Verzweigung), Code reference: inbox/google_kalender.py:182. Test test_ac2_abo_und_schnittstelle_ergeben_dieselben_termine grün.
- Token-Weiterleitung wird nicht befolgt (antwort, fremder Pfad nie angefragt). Code reference: inbox/google_kalender.py:48
- Ein POST je Durchgang auch bei 50 Seiten; 51 Seiten → antwort. Code reference: inbox/google_kalender.py:122. Test test_ac6_nur_lesend_mit_bearer_und_ein_post_je_durchgang grün.
- Fehlerzuordnung am Ersatz-Server gemessen: Token 400/401 invalid_grant → anmeldung; Token 400 ohne bekannten Code → antwort; Token 429 → pause; Kalender 403 ohne Grund → anmeldung; 403 mit Kontingent-Grund → pause; 404 → kalender; 429 → pause; 5xx → antwort. Code reference: inbox/google_kalender.py:91, Code reference: inbox/google_kalender.py:108
- Einstellungen lehnen fehlende Angaben und unverschlüsselte fremde Adressen ab; repr ohne Geheimnisse. Code reference: inbox/einstellungen.py:49, Code reference: inbox/einstellungen.py:150, Code reference: inbox/einstellungen.py:158. Tests test_ac7_* grün.
- Textkatalog: google.anmeldung_fertig, google.anmeldung_fehler, erweiterter fehler.kalender in beiden Sprachen. Code reference: inbox/texte_de.py:119, Code reference: inbox/texte_de.py:247, Code reference: inbox/texte_en.py:119, Code reference: inbox/texte_en.py:247

### Runde 2
**Adversary:** Bösartige Antwortformen (error/reason als Liste oder Objekt), 200 ohne items, Anmeldehilfe mit Symlink-Ziel, fehlendem Ordner, Datei 0644, doppeltem state, doppeltem Start, error= ohne Wert, stillem Socket, web-Client-Datei, Kurzname ../x.
**Implementierer:**
- error/reason mit falschem Typ → TypeError, Grund intern statt antwort/anmeldung (F001). Code reference: inbox/google_kalender.py:93
- 200 mit {} gilt als leerer Kalender, Abgleich entfernt alle Termine im Zeitraum (F002). Code reference: inbox/google_kalender.py:106
- Symlink-Ziel bleibt unverändert (O_NOFOLLOW greift), aber keine Fehlerseite, nur Verbindungsabbruch (F004). Code reference: inbox/google_kalender.py:209
- state einmalig, zweiter Start macht alten state ungültig, Vergleich zeitkonstant. Code reference: inbox/google_kalender.py:243
- PKCE S256, Bereich calendar.events.readonly, access_type=offline, prompt=consent, state; nur 127.0.0.1; keine Protokollausgabe. Code reference: inbox/google_kalender.py:227, Code reference: inbox/google_kalender.py:269. Tests test_ac8_*, test_ac9_* grün, capsys ohne Werte.
- error= ohne Wert gilt nicht als Fehler (F005); stiller Socket blockiert den einthreadigen Server (F006). Code reference: inbox/google_kalender.py:218
- web-Client-Datei, kaputtes JSON, Kurzname ../x werden abgelehnt. Code reference: inbox/google_kalender.py:275

### Runde 3 (Auto-Nachprüfung der behobenen Befunde)
**Adversary:** Diff der Nachbesserung gelesen, jeden Befund mit Varianten nachgestellt. Gezielter Lauf: 160 bestanden, 0 fehlgeschlagen.
**Implementierer:**
- F001 behoben: error muss Text sein, nur reason-Werte vom Typ Text zählen. Code reference: inbox/google_kalender.py:93, Code reference: inbox/google_kalender.py:111. Test test_f001_fehlerkoerper_vom_falschen_typ_ergeben_den_grund_nach_der_festlegung (4 Fälle) grün, kein Termin gelöscht.
- F002 behoben: 200 ohne items-Liste → antwort. Code reference: inbox/google_kalender.py:106. Test test_f002_antwort_ohne_liste_der_termine_ist_kaputt_und_loescht_nichts ({}, items None, items Objekt) grün.
- F004 behoben: OSError → Fehlerseite google.anmeldung_fehler (500), keine Werte in stdout/stderr. Code reference: inbox/google_kalender.py:257. Test test_f004_zieldatei_nicht_schreibbar_zeigt_die_fehlerseite grün.
- F005 behoben: keep_blank_values. Code reference: inbox/google_kalender.py:226. Test test_f005_leerer_fehler_bei_der_rueckkehr_gilt_als_fehler grün.
- F006 behoben: timeout = 10 je Verbindung. Code reference: inbox/google_kalender.py:220. Test test_f006_stille_verbindung_blockiert_die_anmeldehilfe_nicht grün.
- Unverändert und grün: Code reference: inbox/abruf_kalender.py:106, Code reference: inbox/einstellungen.py:150, Code reference: inbox/texte_de.py:247, Code reference: inbox/texte_en.py:247. Regression AC-1 bis AC-9, caldav/abo grün.

Neuer Befund F008 (LOW, edge_case): leeres code= löst einen Tausch mit leerem Code aus statt sofortiger Fehlerseite (inbox/google_kalender.py:244). Klarstellung Tech Lead: harmlos, Google lehnt ab, es erscheint die Fehlerseite, nichts wird geschrieben oder ausgegeben; bleibt so.

## Code-Belege

Code reference: inbox/google_kalender.py:139
Code reference: inbox/google_kalender.py:146
Code reference: inbox/google_kalender.py:170
Code reference: inbox/abruf_kalender.py:106
Code reference: inbox/google_kalender.py:182
Code reference: inbox/google_kalender.py:48
Code reference: inbox/google_kalender.py:122
Code reference: inbox/google_kalender.py:91
Code reference: inbox/google_kalender.py:108
Code reference: inbox/einstellungen.py:49
Code reference: inbox/einstellungen.py:150
Code reference: inbox/einstellungen.py:158
Code reference: inbox/texte_de.py:119
Code reference: inbox/texte_de.py:247
Code reference: inbox/texte_en.py:119
Code reference: inbox/texte_en.py:247
Code reference: inbox/google_kalender.py:93
Code reference: inbox/google_kalender.py:106
Code reference: inbox/google_kalender.py:209
Code reference: inbox/google_kalender.py:243
Code reference: inbox/google_kalender.py:227
Code reference: inbox/google_kalender.py:269
Code reference: inbox/google_kalender.py:218
Code reference: inbox/google_kalender.py:275
Code reference: inbox/google_kalender.py:111
Code reference: inbox/google_kalender.py:257
Code reference: inbox/google_kalender.py:226
Code reference: inbox/google_kalender.py:220

## Befunde

```json
[
 {"id":"F001","severity":"MEDIUM","category":"edge_case","description":"error/reason vom falschen Typ ergeben Grund intern statt antwort/anmeldung","evidence":"inbox/google_kalender.py:93, 111-112","remediation":"auf str prüfen, Testfälle ergänzen"},
 {"id":"F002","severity":"MEDIUM","category":"edge_case","description":"200 ohne items gilt als leerer Kalender, Abgleich entfernt Termine im Zeitraum","evidence":"inbox/google_kalender.py:106, 127","remediation":"items als Liste verlangen, sonst antwort"},
 {"id":"F003","severity":"LOW","category":"security","description":"beliebige https-Adresse per _ADRESSE erlaubt; Weiterleitung innerhalb googleapis.com erlaubt","evidence":"inbox/einstellungen.py:158; inbox/google_kalender.py:99","remediation":"optional, kein Blocker"},
 {"id":"F004","severity":"LOW","category":"edge_case","description":"Schreibfehler der Zieldatei ohne Fehlerseite","evidence":"inbox/google_kalender.py:212, 253","remediation":"OSError abfangen, Fehlerseite"},
 {"id":"F005","severity":"LOW","category":"edge_case","description":"error= ohne Wert wird verworfen","evidence":"inbox/google_kalender.py:224, 243","remediation":"keep_blank_values=True"},
 {"id":"F006","severity":"LOW","category":"edge_case","description":"kein Zeitlimit je Verbindung in der Anmeldehilfe","evidence":"inbox/google_kalender.py:218, 299-300","remediation":"timeout = 10"},
 {"id":"F007","severity":"LOW","category":"anti_pattern","description":"bestehende Zieldatei wird ersetzt","evidence":"inbox/google_kalender.py:212-215","remediation":"Klarstellung"}
]
```

## Klarstellungen

- F003 (Tech Lead): Die Adresse ist eine Einstellung des Betreibers am eigenen Server; die Spec erlaubt eine optionale Adresse und verlangt nur, dass keine Weiterleitung den Anbieter (googleapis.com) verlässt. Bleibt so.
- F007 (Tech Lead): Die Zieldatei ist eine eigene Datei nur für diese drei Zeilen; Ersetzen ist gewollt, damit eine erneute Anmeldung den alten Erneuerungsschlüssel ablöst.
- F001, F002, F004, F005, F006 werden behoben und in einer Nachprüfung bestätigt.

## Herkunft der Vorbedingungen

Kein Sprachprofil konfiguriert (precondition_origins.default_lang fehlt). Alle Vorbedingungen sind nachgestellt, nicht an echten Google-Diensten beobachtet:

| Vorbedingung | Herkunft | Test |
|---|---|---|
| Google-Antworten (Ereignisse, Seiten, Token, Fehlerkörper) | Ersatz-Server Google in tests/test_google_kalender.py auf 127.0.0.1, erfundene JSON-Körper nach dem Schema der Calendar API v3 und des Token-Endpunkts; Adressen per monkeypatch ersetzt | AC-1 bis AC-6 |
| Abo-Text für AC-2 | ABO_TEXT von Hand, an Googles Abo-Format angelehnt | test_ac2_* |
| Anmeldehilfe | nachgebaute installed-Client-Datei, erfundene Token-Antwort, port=0 | test_ac8_*, test_ac9_* |

Echte Google-Antworten und ob die Organisation die Anwendung zulässt (admin_policy_enforced) zeigt erst die erste echte Anmeldung.

## Verdict

**VERIFIED** (Runde 1 und 2, Nachprüfung der Befunde F001, F002, F004–F006: behoben und VERIFIED; F003, F007, F008 per Klarstellung belassen)

## Geprüfte Dateien

- sha256:b960c3de3f35cb23bcf5b423d6f78775e8bc4dc5637319b39034292e4e1022e9  inbox/abruf_kalender.py
- sha256:d830672d7f57e0781ef126d032378b8667dd6f9244af4bbcfb5c3f896a853f04  inbox/einstellungen.py
- sha256:78933405ee49316d124d2b7fac29e6393cf2f4929413abc6d085fe7a473b66b5  inbox/google_kalender.py
- sha256:ef7c5a1495c3bb116e59d26ca081493bce9dbc212c5f764b552ecf149390d139  inbox/texte_de.py
- sha256:61f7b505ed17b7e0678ebb49e45a8f14f8f70ac6f424db2d086b25de6e3f9ac0  inbox/texte_en.py

## Prüfbasis

- base: 195b3511f9cbd0b58bbaa874e79c3bdda7765a7b
- blob:1f986a699113bd3ca76ec8d9685159c9b0d70748  inbox/abruf_kalender.py
- blob:de8d4536bf0f986f36abf0638ad3737b30dadfc5  inbox/einstellungen.py
- blob:3788017c8a6eeda1715c952eeefa760bb8a3010e  inbox/google_kalender.py
- blob:15b098b7e5c714f1afdd5e5ffdb8338daad80c17  inbox/texte_de.py
- blob:6d6b49add81e6ef60378942d2dec0779b1ea9106  inbox/texte_en.py
- fp:dd0e2241c1aedaed07dc6656dddb5432827b5360447d761a5bd2728ce2cc6a24  inbox/abruf_kalender.py
- fp:1b32d67be8a520e8110776364ec552f9b6036a8c058ae24af2edf15086a81297  inbox/einstellungen.py
- fp:325deb25abf005526a7c793afbd74b8f69481526e41b24d3066645d2fdbc78df  inbox/google_kalender.py
- fp:a28baf946506ac9cae1c98db1f26cbfd4b792a414e61b7d0a77e83903de89673  inbox/texte_de.py
- fp:9c328056e63588300caac7f83350be483473cf7a5ae50f86b4532785cb69ab56  inbox/texte_en.py
