# Adversary Dialog — google-kalender
Spec: docs/specs/fast/google-kalender.md
Datum: 2026-12-24 15:33

## Checkliste
- [ ] **AC-1:** Given ein nachgestellter Google-Dienst mit erfundenen Terminen, darunter einer mit drei Teilnehmern, den der Betreiber selbst angelegt hat / When ein Durchgang mit Art `google` läuft / Then stehen die Termine im Speicher, der Termin nennt Veranstalter und Teilnehmer mit Namen und Adresse, Räume fehlen.
- [ ] **AC-2:** Given derselbe Termin einmal als Abo-Text und einmal als Antwort der Schnittstelle, auch ein Einzeltermin einer Serie und ein ganztägiger / When beide gelesen werden / Then sind Kennung, Folge, Beginn, Ende und Ganztags gleich, sodass ein Wechsel von `abo` auf `google` unter demselben Kurznamen nichts doppelt anlegt.
- [ ] **AC-3:** Given eine Antwort über zwei Seiten / When ein Durchgang läuft / Then werden beide Seiten gelesen und ein zweiter Durchgang ändert nichts; was an der Quelle fehlt, verschwindet im Zeitraum.
- [ ] **AC-4:** Given ein entzogener Erneuerungsschlüssel (`invalid_grant`, `invalid_client`), 401 oder eine 403 ohne Kontingent-Grund beim Abruf / When ein Durchgang läuft / Then ist das Konto `gestoert` mit Grund `anmeldung` und kein Termin wird gelöscht; 403 mit `rateLimitExceeded`, `userRateLimitExceeded` oder `quotaExceeded` und 429 (Kalender wie Token-Adresse) ergeben `pause`, 5xx an der Token-Adresse und eine kaputte Antwort `antwort`.
- [ ] **AC-5:** Given ein Titel mit Zeilenumbruch und `ATTENDEE:`-Text darin / When er umgesetzt wird / Then entsteht kein zusätzlicher Teilnehmer und der Titel ist einzeilig.
- [ ] **AC-6:** Given der Abruf läuft / When man die Anfragen am Ersatz-Server zählt / Then gehen an den Kalender nur GET mit `Bearer`-Zeichen, an die Token-Adresse genau ein POST, und eine Weiterleitung zu einem fremden Host wird nicht befolgt.
- [ ] **AC-7:** Given Einstellungen mit Art `google` / When Client-ID, Geheimnis oder Erneuerungsschlüssel fehlen oder die Adresse unverschlüsselt zu einem fremden Host zeigt / Then lehnt das Laden mit dem Kurznamen ab; Geheimnis und Erneuerungsschlüssel stehen weder in `repr` noch in der Fehlermeldung.
- [ ] **AC-8:** Given die Anmeldehilfe läuft gegen einen nachgestellten Google-Dienst / When der Browser die Startseite öffnet und mit Code und richtigem `state` zurückkommt / Then steht in der Zieldatei (Rechte 0600) genau die Client-ID, das Geheimnis und der Erneuerungsschlüssel als Einstellungszeilen des Kurznamens, die Startweiterleitung enthält Bereich `calendar.events.readonly`, `code_challenge` und `state`, und die Ausgabe des Programms enthält keinen dieser Werte.
- [ ] **AC-9:** Given die Anmeldehilfe läuft / When die Rückkehr einen falschen `state` oder einen Fehler von Google bringt / Then wird keine Datei geschrieben und die Seite zeigt den Fehlertext aus dem Textkatalog.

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

VERIFIED (Runde 1 und 2; Befunde F001, F002, F004–F006 als Verbesserung behoben, siehe Nachprüfung)
