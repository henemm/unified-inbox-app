# Adversary Dialog — antworten-senden-schnittstelle
Spec: docs/specs/fast/antworten-senden-schnittstelle.md
Datum: 2026-12-24 19:07

## Checkliste
- [x] **AC-1:** Given der Schlüssel der Instanz / When `POST /api/nachrichten/{id}/antwort` / Then Antwort `nur_sitzung`, der Test-SMTP-Server empfängt nichts, kein Protokoll-Eintrag. Ohne jeden Zugang: `anmeldung`.
- [x] **AC-2:** Given ein Konnektor-Zugang (Bearer) / When dieselbe Route / Then abgelehnt, nichts gesendet; die Werkzeugliste des Konnektors enthält kein Senden und `konnektor.py` importiert `senden` auch mittelbar nicht.
- [x] **AC-3:** Given eine Sitzung mit falschem oder fehlendem `Origin` / When die Route / Then abgelehnt, nichts gesendet.
- [x] **AC-4:** Given eine Sitzung mit Origin / When gesendet wird / Then empfängt der Test-SMTP-Server die Mail, das Ergebnis ist `gesendet`, und das Gerät im Protokoll ist der Name des Passkeys der Sitzung.
- [x] **AC-5:** Given Ablage `auto` bei einem eigenen Server / When erfolgreich gesendet / Then liegt die Kopie (gleiche Message-ID, Text) im Test-IMAP-Ordner „Gesendet“, `ablage` ist `abgelegt`; ein späterer Abruf legt keine zweite Nachricht an.
- [x] **AC-6:** Given der Test-IMAP-Server lehnt das Ablegen ab, oder es gibt keinen Ordner „Gesendet“ / When gesendet wird / Then bleibt `ergebnis = gesendet`, `ablage = fehler` mit Text; die Antwort ist erfolgreich.
- [x] **AC-7:** Given `_SMTP_ABLEGEN=nein`, oder `auto` bei `smtp.gmail.com` / When gesendet wird / Then kein APPEND, `ablage = keine`; bei `ja` immer APPEND. Ein ungültiger Wert lehnt die Einstellungen mit `postfach` ab.
- [x] **AC-8:** Given Senden scheitert (Server lehnt ab) / When die Route antwortet / Then `ablage = keine`, kein APPEND.
- [x] **AC-9:** Given Konto ohne SMTP, unbekannte Nachricht, fehlender Text / When die Route / Then Fehler `nur_lesen`, `unbekannt`, `eingabe` mit Text in Deutsch und Englisch; Kataloge decken beide Sprachen.
- [x] **AC-10:** Given ein Protokoll-Eintrag / When Ablagefelder geändert werden, nachdem `ablage` nicht mehr `offen` ist, oder Ergebnisfelder nach dem Ergebnis / Then bricht der Speicher ab (Eintrag unverändert); Löschen bleibt unmöglich.
- [x] **AC-11:** Given zweimal derselbe Einmal-Schlüssel über die Route / When gesendet / Then genau eine Mail, ein Eintrag.

## Dialog

### Runde 1
**Adversary:** (Auszug, wörtlich aus dem Bericht der Prüferin) VERDICT: VERIFIED (kein Befund über LOW; zwei LOW-Hinweise). Lauf: 151 passed. Code reference: inbox/dienst.py:397 (Sitzungspflicht, nur_sitzung 403). Code reference: inbox/speicher.py:391 (Trigger, Migration Stufe 16→17 an echter Altdatenbank geprüft). Code reference: inbox/senden.py:141 (kopie_ablegen). Code reference: inbox/senden.py:161 (_beginnen).
- F-A: Löst `ausgang_ablage` in `antwort_senden_async` selbst eine Ausnahme aus, etwa durch einen Datenbankfehler, steht die Ablage auf `offen`. Die Route antwortet dann mit 500, obwohl gesendet wurde.
- F-B: Der Trigger erlaubt eine Änderung der Ablage auch bei `ergebnis = 'offen'`. Über die Python-API nicht erreichbar, nur mit rohem SQL.
**Implementierer:** F-A und F-B behoben (Entwickler-Agent): F-A mit try/except um ausgang_ablage in inbox/senden.py, Test test_ablage_speichern_scheitert_route_meldet_gesendet; F-B Trigger verlangt jetzt ablage offen und ergebnis nicht mehr offen, Test test_ablage_nur_nach_ergebnis; beide Tests vorher rot. Gezielter Lauf: 304 bestanden.

### Runde 2
**Adversary:** (wörtlich, Datei runde2-adversary.md)

# Gegenprüfung Runde 2 – antworten-senden-schnittstelle (#124)

Tests: Zielauf (test_senden_schnittstelle, test_senden, test_speicher, test_konnektor) 153 bestanden, 0 fehlgeschlagen.
Gesamtlauf: 1801 bestanden, 0 fehlgeschlagen, 27 übersprungen (Skips vorbestehend, nicht aus dieser Änderung; Ausgabe im Scratchpad full.txt).

## (1) Behebungen

F-A (Ausnahme in ausgang_ablage nach erfolgtem Senden): WIRKSAM.
- inbox/senden.py:244-250: try/except um speicher.ausgang_ablage; Log nur mit type(fehler).__name__ (Zeile 250), keine Meldung, keine Zugangsdaten. Rückgabe ist der Eintrag aus _ergebnis (gesendet/offen).
- Beleg: tests/test_senden_schnittstelle.py:284 (Route 200, gesendet, ablage offen, genau 1 Mail). Eigener Probelauf: Route mit gestopptem IMAP liefert 200, ergebnis gesendet, ablage fehler, ablage_text "unerwartet: AttributeError" (Artefakt des Probe-Aufbaus, kein Produktionsfehler); kein Geheimnis in Antwort, Log (DEBUG) oder Protokollzeile.
- Nebenwirkung: Die Antwort meldet Erfolg, wenn das Senden erfolgte; ein anschließender Wiederholungsaufruf mit gleichem Schlüssel liefert den gespeicherten Eintrag, sendet nicht erneut. Keine negative Nebenwirkung gefunden.

F-B (Trigger ausgang_nur_ergebnis): WIRKSAM.
- inbox/speicher.py:403-409 (Stufe 17): Ablagefelder nur änderbar, wenn OLD.ablage='offen' und NEW.ergebnis != 'offen'.
- inbox/speicher.py:2711-2720: ausgang_ergebnis setzt bei Nicht-gesendet im selben UPDATE ablage='keine' (CASE), bei gesendet bleibt ablage offen. Das UPDATE besteht den Trigger, weil NEW.ergebnis != 'offen'.
- Migration 16->17 mit echter Stufe-16-Datenbank (Scratchpad mig.py, SCHEMA[0:16] aufgebaut, Zeilen gesendet/offen/fehler eingefügt, dann Speicher() geöffnet): user_version 17; alle Altzeilen ablage='keine'; Alt-gesendet: Ablage nachträglich ändern -> ABORT; Alt-offen: Ablage ohne Ergebnis -> ABORT; Alt-offen später per API auf fehler -> ablage bleibt 'keine'. Neuer Eintrag: Ablage vor Ergebnis -> ABORT; nach Ergebnis gesendet ablage offen; ausgang_ablage('fehler') ok; zweite Ablage (abgelegt/keine/offen) abgelehnt; Ergebnis nachträglich ändern -> ABORT; DELETE -> ABORT; ablage zurück auf offen -> ABORT.

## (2) ACs 1-11

- AC-1 (nur Sitzung; Schlüssel der Instanz 403 nur_sitzung, ohne Zugang 401): PROVEN. inbox/dienst.py:397-402 (antwort_senden, nur_sitzung); tests/test_senden_schnittstelle.py:89. Probe: falsche Sitzung -> 401 anmeldung, keine Mail.
- AC-2 (Konnektor sendet nicht): PROVEN. Test :117; Konnektor erreicht die Route nicht (dienst.py Zugangsprüfung, Zeile 786 Route).
- AC-3 (fremder Origin abgelehnt): PROVEN. Test :135; Route mit expect_handler/_erwartung registriert (dienst.py:789).
- AC-4 (Gerät = Passkey-Name der Sitzung): PROVEN. dienst.py:408-410; Test :145 (Geraet "Telefon Dachs" im Protokoll).
- AC-5 (Kopie in Gesendet): PROVEN. senden.py:151-170 kopie_ablegen, 240-243; Test :157.
- AC-6 (Ablage scheitert, Senden bleibt erfolgt): PROVEN. senden.py:164-168; Test :176 (zwei Ursachen).
- AC-7 (_SMTP_ABLEGEN auto/ja/nein, gmail/office365 selbst): PROVEN. senden.py:34 und 143-148 ablegen_noetig; Tests :194, :202.
- AC-8 (ohne erfolgtes Senden keine Ablage): PROVEN. senden.py:238-243 (Ablage nur bei ablage 'offen' nach Ergebnis gesendet); Probe: abgelehnt -> ablage keine, 0 APPEND.
- AC-9 (Fehlertexte nur_lesen/unbekannt/eingabe, de+en): PROVEN. senden.py:127 nur_lesen; dienst.py:_STATUS; Test :224; Probe: unbekannte Nummer 404, nicht numerische Nummer 404.
- AC-10 (Protokoll unveränderlich): PROVEN. speicher.py:403-409; Test :248, :296; Probe Migration siehe oben.
- AC-11 (Einmal-Schlüssel): PROVEN. senden.py:164-186 _beginnen; Test :274. Eigener Angriff: 4 gleichzeitige Aufrufe mit gleichem Schlüssel bei künstlich langsamem SMTP -> 4 x HTTP 200, genau 1 Mail, 1 Eintrag, 1 APPEND.

## (3) Eigene Angriffe

- Doppelter Einmal-Schlüssel während laufendem Senden: eine Mail, ein Eintrag (s. AC-11). Die drei Parallel-Aufrufe sehen den Eintrag im Zustand ergebnis offen/ablage offen (HTTP 200), also kein Endergebnis. Siehe F-1.
- Unerwartete Ausnahme in uebermitteln: HTTP 500 generisch ("intern"), Eintrag ergebnis fehler, ablage keine, Fehlertext nur "unerwartet: RuntimeError"; die Ausnahmemeldung (mit Passwort in der Probe) taucht weder in Antwort noch Protokoll noch Log auf (dienst.py:93 loggt nur den Typnamen). Wiederholung mit gleichem Schlüssel: 200, kein zweites Senden.
- Logausgabe: bei DEBUG-Log, gescheiterter Ablage: weder SMTP-Passwort noch IMAP-Passwort noch Schlüssel der Instanz in Log, Antwort oder Protokollzeilen.
- Sitzungspflicht: ohne/ungültige Sitzung 401; Schlüssel der Instanz 403; senden.py/dienst.py prüfen SITZUNG_WERT vor dem Lesen des Körpers.
- Reihenfolge Ergebnis/Ablage: direkte UPDATE auf Ablage vor Ergebnis blockiert; Ergebnis+Ablage zugleich erlaubt (siehe F-2).

## Befunde

F-1 (LOW, edge_case, Code reference: inbox/senden.py:164-172): Ein gleichzeitiger Wiederholungsaufruf mit gleichem Einmal-Schlüssel, während das erste Senden noch läuft, bekommt HTTP 200 mit dem Eintrag im Zustand ergebnis "offen" (kein Endergebnis, keine Fehlermeldung). Spec AC-11 verlangt nur eine Mail und einen Eintrag; erfüllt. Spec-Klarstellung nötig: Soll ein Aufrufer bei "offen" auf Wiederholung verwiesen werden? Kein Blocker.

F-2 (LOW, anti_pattern, Code reference: inbox/speicher.py:403-409): Der Trigger prüft nicht, dass die Ablage zum Ergebnis passt. Mit rohem SQL lässt sich ein offener Eintrag in einem UPDATE auf ergebnis 'abgelehnt' mit ablage 'abgelegt' setzen (Probe: OK). Über die Programmwege (ausgang_ergebnis setzt 'keine') nicht erreichbar; nur direkter Datenbankzugriff. Kein Blocker.

Keine Befunde der Schwere MEDIUM oder höher. Geprüfte Dateien: inbox/senden.py, inbox/speicher.py, inbox/dienst.py, inbox/einstellungen.py, tests/test_senden_schnittstelle.py, tests/postfach.py.

VERDICT: VERIFIED


**Implementierer:** F-1 und F-2 (beide LOW) sind keine Verletzung der Spec und über die Programmwege nicht erreichbar bzw. von AC-11 gedeckt; abgelegt als eigenes Issue #143, nicht liegen gelassen.

Belege der Prüferin je Datei (aus Runde 1 und 2):

Code reference: inbox/dienst.py:397
Code reference: inbox/senden.py:141
Code reference: inbox/speicher.py:391
Code reference: inbox/einstellungen.py:118
Code reference: inbox/texte_de.py:56
Code reference: inbox/texte_en.py:56

## Herkunft der Vorbedingungen

Keine Standardwerte mit Vorbedingung: `_SMTP_ABLEGEN` Vorgabe `auto` ist in der Spec festgelegt; Texte de und en im Katalog.

## Verdict

VERIFIED (Runde 2). Basis: base_commit 69cd1584f745fbc99ef62e63f7497a233854a440

## Geprüfte Dateien

- sha256:3c279054ee269ad3f2e9056f033ec8f8add36ef48a26b5cbe3170d48f06c0900  inbox/dienst.py
- sha256:961aa6b7fc1662189fb75743aa93b4037f2a04bb7284184188bcb0f344a4faa9  inbox/einstellungen.py
- sha256:0f68662cefacddd7702d2cb2fac03819174150347f22d6b0c4dd098d4a257291  inbox/senden.py
- sha256:fc8ed4f792add5f08f21edb0e8c8447c474305d372397b8feec7622c4aa0250e  inbox/speicher.py
- sha256:7064a048f84a04de8c06be3bc4188297dc16dca6c4b6e9f0397a863c17dec463  inbox/texte_de.py
- sha256:54bebd93d8882e6b6c0df954aa4a8408cac3c72cec7cc319c6c8f8cc1c81340f  inbox/texte_en.py

## Prüfbasis

- base: 69cd1584f745fbc99ef62e63f7497a233854a440
- blob:1dc3642af2247192cb62e8f4bef0667428df49ef  inbox/dienst.py
- blob:095e40fd367dac5ecd4bf4ba087fe44c0b0e8020  inbox/einstellungen.py
- blob:0e5116278a5db6af0cb4c25e94258fcc272b569d  inbox/senden.py
- blob:edbfe2395a166d4e2f02c74f663c870dbbcd1f22  inbox/speicher.py
- blob:e8d86add9639ead876a558a59ca77fa83fb0dffc  inbox/texte_de.py
- blob:b5225cec5616d27908b9c21a8a662b081bd39905  inbox/texte_en.py
- fp:492ee0dad90a5f18889b4c84103661889599bbfa3cdabd5ad3e4bf62765d5040  inbox/dienst.py
- fp:97a2affda0f5d98d3903822161a3de304f23fd9eaf8037ccf5701e98802a8d79  inbox/einstellungen.py
- fp:ec74a64614a8c56818c84d8bd6ccee41a7efd2f77daab8205de56ece0951d1e1  inbox/senden.py
- fp:7d5868a271864274fad2f9e9039ad3c84dd67c4551e2d584d8ad4a086f636cab  inbox/speicher.py
- fp:c3b86e003009362b13514fd8f0e3f522efec4df4bbdf857341e714443769f902  inbox/texte_de.py
- fp:68352fcee260bc171566816cf9fac70c7a5ca881d9b4c4489f4966403ec12407  inbox/texte_en.py
