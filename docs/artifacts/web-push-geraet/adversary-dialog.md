# Adversary Dialog — web-push-geraet
Spec: docs/specs/fast/web-push.md
Datum: 2026-12-25 09:40

## Checkliste
- [x] **AC-1:** Given ein Gerät mit Sitzung und eingestellter `INBOX_ADRESSE` / When es sich per Schalter anmeldet / Then liegt genau ein Abo für dieses Gerät vor, und `GET /api/mitteilungen` meldet es als angemeldet.
- [x] **AC-2:** Given Aufrufe ohne gültige Sitzung / When eine der vier Routen aufgerufen wird / Then lehnt der Dienst ab, und es entsteht kein Abo.
- [x] **AC-3:** Given ein Endpunkt mit `http`, Loopback, privater oder roher IP-Adresse oder über 512 Zeichen / When er angemeldet werden soll / Then wird er abgelehnt, und es wird nie eine Anfrage dorthin gesendet.
- [x] **AC-4:** Given der Testvektor aus RFC 8291, Anhang A / When die Nutzlast verschlüsselt wird / Then entsteht genau der Text des Vektors (bei festem Zufallswert), und der Empfängerschlüssel kann ihn wieder entschlüsseln.
- [x] **AC-5:** Given ein Abo / When gesendet wird / Then trägt die Anfrage einen gültigen VAPID-Kopf (ES256, `aud` gleich Ursprung des Endpunkts, `exp` höchstens 12 Stunden), und die Nutzlast enthält nur den Anlass, nie Nachrichtentext.
- [x] **AC-6:** Given ein Abo, dessen Push-Dienst mit 404 oder 410 antwortet / When gesendet wird / Then ist das Abo gelöscht; bei anderen Fehlern bleibt es bestehen.
- [x] **AC-7:** Given ein entzogenes Gerät / When der Entzug geschieht / Then sind seine Abos weg und bekommen keine Mitteilung mehr.
- [x] **AC-8:** Given ein angemeldetes Gerät / When „Probe senden“ getippt wird / Then geht die Probe nur an dieses Gerät, andere Geräte bekommen nichts.
- [x] **AC-9:** Given ein Browser mit Worker / When eine Push-Nachricht mit Anlass `probe` ankommt / Then zeigt der Worker eine Mitteilung mit dem Text des Katalogs in der Sprache der Seite; ein Tipp darauf öffnet oder fokussiert die App.
- [x] **AC-10:** Given die Seite Einstellungen / When sie geladen wird / Then zeigt sie den Schalter in den vier Zuständen des Entwurfs (aus, an mit Probe, blockiert, iPhone ohne Home-Bildschirm), und Ein- und Ausschalten wirken auf das Abo.
- [x] **AC-11:** Given kein Gerät ist angemeldet oder `INBOX_ADRESSE` fehlt / When gesendet werden soll / Then geht nichts hinaus, und die Meldung nennt den Grund.
- [x] **AC-12:** Given der Textkatalog / When er geprüft wird / Then haben alle neuen Texte Deutsch und Englisch, und kein Text steht im Code.

## Dialog

### Runde 1
**Adversary:** Suite gelaufen: tests/test_mitteilungen.py + tests/test_speicher.py 114 passed; Gesamtlauf (ohne UI-Datei) 2051 passed, 226 skipped (Browser-/UI-Tests, nicht Teil 1a), Ausgabe in test-run-output.txt. qa_gate --run scheitert nur am fehlenden .venv in der Arbeitskopie (Exit 127), nicht am Code. Angriffe auf endpunkt_pruefen (40 Varianten): Dezimal-IP, Hex-IP, Oktal, verkürzte IP, IPv6-Literale (auch v4-mapped), localhost mit Punkt/Großschreibung/Subdomain, Nutzerteil, Backslash-@-Trick, Umlaut-Host, Prozent-Punkt, Vollbreite-Ziffern, .internal/.lan, Tab, DEL, Fragment, Port 99999: alle abgelehnt. Durchgelassen: Punycode-Host (zulässig), Host mit Endpunkt-Punkt, Port 0, leerer Port, .corp, 1.2.3.4.nip.io.
**Implementierer:** (nicht beteiligt, Prüfung allein)

Confirmation:
  AC: AC-3
  Code reference: inbox/mitteilungen.py:70
  Evidence: endpunkt_pruefen lehnt http, Nutzerteil, rohe IP in jeder Schreibweise (ipaddress plus Regel für Zahl-TLD), Loopback-Namen, Nicht-ASCII, >512 Zeichen ab; senden() prüft vor jedem Versand erneut (Zeile 207); anmelden() prüft vor dem Speichern (Zeile 179)
  Status: CONFIRMED

Confirmation:
  AC: AC-4
  Code reference: inbox/mitteilungen.py:104
  Evidence: verschluesseln = RFC 8291 aes128gcm; test_rfc8291_testvektor (grün) vergleicht byteweise mit dem Anhang-A-Vektor und entschlüsselt wieder; Zufallsfall je Mal anders
  Status: CONFIRMED

Confirmation:
  AC: AC-5
  Code reference: inbox/mitteilungen.py:161
  Evidence: VAPID-JWT ES256 (r||s je 32 Byte), aud = Ursprung des Endpunkts (Zeile 98), exp = jetzt + 12 h; Nutzlast in senden() Zeile 204 nur {"anlass": ...}, Anlass gegen ANLAESSE geprüft (Zeile 196)
  Status: CONFIRMED

Confirmation:
  AC: AC-6
  Code reference: inbox/mitteilungen.py:214
  Evidence: 404/410 löschen das Abo über push_abo_verwerfen; alle anderen Status und Ausnahmen zählen als Fehler ohne Löschen; eigener Versuch: _http_senden folgt einem 307 nicht (Status 307 zurück, nur ein Treffer am Server)
  Status: CONFIRMED


### Runde 2
**Adversary:** Speicher: Stufe 22 ist frei (origin/main endet bei Stufe 21 #110; der Hinweis, Stufe 21 gehöre #26, ist überholt, 22 ist richtig). Trigger push_abos_entzug feuert in passkey_entziehen (UPDATE entzogen), zusätzlich filtert push_abos entzogene Geräte per JOIN (doppelter Schutz); push_abo_setzen verweigert entzogene Passkeys; foreign_keys sind an (CASCADE wirkt). push_schluessel INSERT OR IGNORE plus SELECT liefert immer dieselbe Zeile (race-fest). Texte: probe-Schlüssel in beiden Sprachen, keine Texte im Code. Eigene Prüfung der nicht ausführbaren Variante: Ein Versuch, den RFC-Vektor selbst per Ad-hoc-Aufruf zu rechnen, wurde vom Auto-Modus blockiert; ich habe ihn nicht umgangen und stütze mich auf den grünen Test test_rfc8291_testvektor, dessen Vektor ich im Test gelesen habe (Server-Schlüssel, Salt, UA-Schlüssel, Auth, Klartext aus Anhang A).
**Implementierer:** (nicht beteiligt)

Confirmation:
  AC: AC-1
  Code reference: inbox/speicher.py:3333
  Evidence: push_abo_setzen löscht vorheriges Abo des Passkeys und gleichen Endpunkt, fügt genau eine Zeile ein; UNIQUE auf passkey_id und endpoint (Zeile 457); angemeldet() in inbox/mitteilungen.py:188; Routenanteil ist nicht Teil 1a
  Status: CONFIRMED

Confirmation:
  AC: AC-7
  Code reference: inbox/speicher.py:3299
  Evidence: passkey_entziehen setzt entzogen; Trigger Stufe 22 (Zeile 462) löscht die Abos; push_abos (Zeile 3352) liefert nur nicht entzogene; Test test_entzogenes_geraet_verliert_seine_abos grün
  Status: CONFIRMED

Confirmation:
  AC: AC-8
  Code reference: inbox/mitteilungen.py:193
  Evidence: senden(nur_passkey_id=...) reicht an push_abos(passkey_id) durch, andere Geräte bekommen nichts; test_probe_nur_an_ein_geraet grün; Route/Befehl nicht Teil 1a
  Status: CONFIRMED

Confirmation:
  AC: AC-11
  Code reference: inbox/mitteilungen.py:199
  Evidence: ohne adresse: Ergebnis grund=nicht_verfuegbar, ohne Abos grund=keine_geraete, kein Sender-Aufruf; Tests grün
  Status: CONFIRMED

Confirmation:
  AC: AC-12
  Code reference: inbox/texte_de.py:574
  Evidence: web.hinweis.mitteilung.probe in Deutsch; Englisch inbox/texte_en.py:574; Test test_mitteilungstexte_in_beiden_sprachen grün
  Status: CONFIRMED


Confirmation:
  AC: AC-12
  Code reference: inbox/texte_en.py:574
  Evidence: englischer Probetext vorhanden, gleicher Schlüssel wie Deutsch
  Status: CONFIRMED

## Befunde

Finding:
  ID: F001
  Severity: LOW
  Category: edge_case
  Code reference: inbox/mitteilungen.py:91
  Description: Die Prüfung blockiert nur rohe IPs und lokale Namenendungen; ein öffentlicher Name, der per DNS auf eine private Adresse zeigt (z. B. 1.2.3.4.nip.io, x.corp), wird angenommen.
  Spec requirement: AC-3 nennt nur rohe IP, Loopback, privat als Host-Literal
  Conflict: Kein Bruch der Spec; DNS-Rebinding ist offen. Der Absender folgt keinen Weiterleitungen und liest keine Antwort, Restrisiko klein (blinder POST).
  Remediation: Spec-Klarstellung nötig: gewollt? Sonst Auflösung vor dem Senden prüfen oder Allowlist der bekannten Push-Dienste.

Finding:
  ID: F002
  Severity: LOW
  Category: edge_case
  Code reference: inbox/mitteilungen.py:83
  Description: Host mit Punkt am Ende und Port 0 (https://x.com./, https://x.com:0/) werden angenommen; aud enthielte dann den Punkt.
  Spec requirement: AC-5 — aud gleich Ursprung des Endpunkts
  Conflict: Echte Endpunkte haben beides nie; harmlos, ergibt höchstens einen Fehler beim Senden.
  Remediation: Optional Punkt am Ende und Port 0 ablehnen.

Finding:
  ID: F003
  Severity: LOW
  Category: anti_pattern
  Code reference: inbox/mitteilungen.py:165
  Description: sub ist INBOX_ADRESSE ungeprüft; RFC 8292 verlangt mailto: oder https-URL, Apple-Dienste lehnen sonst ab. INBOX_ADRESSE ist laut inbox/einstellungen.py eine öffentliche Adresse und damit praktisch https, aber nicht erzwungen.
  Spec requirement: AC-5 — gültiger VAPID-Kopf
  Conflict: Bei http-Adresse ungültiger sub.
  Remediation: In verfuegbar() nur https-Adressen (oder mailto:) zulassen.

## Herkunft der Vorbedingungen


kein Sprachprofil konfiguriert (`precondition_origins.default_lang`)

## Verdict

AC-2, AC-9, AC-10 sowie Routenanteile von AC-1/3/7/8: nicht Teil 1a (#179/#180), nicht bewertet.

VERDICT: VERIFIED
Tests: 114 gezielt, Gesamtlauf 2051 passed, 0 failed, 226 übersprungen (UI/Browser, nicht Teil 1a)
Edge cases: 40 SSRF-Varianten geprüft, drei LOW-Befunde
Regressions: None found
Checklist: AC-1, 3, 4, 5, 6, 7, 8, 11, 12 proven

## Geprüfte Dateien

- sha256:bb5fce01eac9774cc49de1f19d3f5a029bf76123c71be00c5f9115ad1018801d  inbox/mitteilungen.py
- sha256:23a739f042bfed8aa4f408018affb18c422e715f5e81589e6ade64d2a6369773  inbox/speicher.py
- sha256:4db240b15bf5e559b32d2f77cada441778497c70ad7638cb057466c88f4861fd  inbox/texte_de.py
- sha256:93c02d948fc38abd4ff4bf6f8b98141bd763c953711db356c9b5caaf66cd6fee  inbox/texte_en.py

## Prüfbasis

- base: 943bc48b2473e3b5ed49830e5b509d765927a719
- blob:7062656bdad49393686440c60d71e93291ad648a  inbox/mitteilungen.py
- blob:22be5b5c93bec49582fd25ca0a444fc9d0002741  inbox/speicher.py
- blob:0666efd09a4addcb86dd5e9925ffcded8315d439  inbox/texte_de.py
- blob:2be6779582386e34246887742492109f3ad2afc1  inbox/texte_en.py
- fp:30ea4516f7656639a7ce607e2463920c9d9031d5eee3f8c80b432ea9bb923e94  inbox/mitteilungen.py
- fp:a2484de74499d1b983093edba70fcb27884189a5a56edae20fc7401bc144f496  inbox/speicher.py
- fp:370d6c94d915b62167650b25fb980afa7a5e4e813bf074eb404d48faed9c5218  inbox/texte_de.py
- fp:47b6d5fc6f4c5f295a150ac03c33066bc8901977b990a88ebc45823b99516038  inbox/texte_en.py

## Geprüfte Dateien

- sha256:bb5fce01eac9774cc49de1f19d3f5a029bf76123c71be00c5f9115ad1018801d  inbox/mitteilungen.py
- sha256:23a739f042bfed8aa4f408018affb18c422e715f5e81589e6ade64d2a6369773  inbox/speicher.py
- sha256:4db240b15bf5e559b32d2f77cada441778497c70ad7638cb057466c88f4861fd  inbox/texte_de.py
- sha256:93c02d948fc38abd4ff4bf6f8b98141bd763c953711db356c9b5caaf66cd6fee  inbox/texte_en.py

## Prüfbasis

- base: 943bc48b2473e3b5ed49830e5b509d765927a719
- blob:7062656bdad49393686440c60d71e93291ad648a  inbox/mitteilungen.py
- blob:22be5b5c93bec49582fd25ca0a444fc9d0002741  inbox/speicher.py
- blob:0666efd09a4addcb86dd5e9925ffcded8315d439  inbox/texte_de.py
- blob:2be6779582386e34246887742492109f3ad2afc1  inbox/texte_en.py
- fp:30ea4516f7656639a7ce607e2463920c9d9031d5eee3f8c80b432ea9bb923e94  inbox/mitteilungen.py
- fp:a2484de74499d1b983093edba70fcb27884189a5a56edae20fc7401bc144f496  inbox/speicher.py
- fp:370d6c94d915b62167650b25fb980afa7a5e4e813bf074eb404d48faed9c5218  inbox/texte_de.py
- fp:47b6d5fc6f4c5f295a150ac03c33066bc8901977b990a88ebc45823b99516038  inbox/texte_en.py
