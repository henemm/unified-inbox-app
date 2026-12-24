# Adversary Dialog — antworten-senden-email
Spec: docs/specs/feature/antworten-senden-email.md
Datum: 2026-12-24 16:04

## Checkliste
- [x] **Input:** Konto mit SMTP-Zugang, Nummer der beantworteten Nachricht, Antworttext, Herkunft des Entwurfs, Angabe „geändert“, Gerätename, Einmal-Schlüssel.
- [x] **Output:** Der Protokoll-Eintrag mit Ergebnis.
- [x] **Side effects:** Eine Mail geht an den Absender der beantworteten Nachricht; ein Protokoll-Eintrag entsteht und bleibt für immer; bei Erfolg liegt die gesendete Mail als ausgehende Nachricht in der Unterhaltung.
- [x] **AC-1:** Given ein Konto mit SMTP-Zugang und eine gespeicherte Nachricht von „Anna Beispiel“ (`anna@beispiel.example`) / When die Senden-Methode eine Antwort sendet / Then empfängt der Test-SMTP-Server genau einen Empfänger, nämlich `anna@beispiel.example`, ohne Kopie und ohne Anhang, und der Text der Mail ist der übergebene Antworttext.
- [x] **AC-2:** Given die beantwortete Nachricht trägt einen `Reply-To` auf eine fremde Adresse / When die Antwort gesendet wird / Then geht sie weiter nur an die Absenderadresse, und der Speicher enthält keinen `Reply-To`-Wert.
- [x] **AC-3:** Given eine beantwortete Nachricht mit Kennung `<a1@beispiel.example>` und Verweisen / When die Antwort gesendet wird / Then trägt die empfangene Mail `In-Reply-To: <a1@beispiel.example>`, `References` mit den früheren Verweisen und dieser Kennung, und eine vom Dienst erzeugte `Message-ID` mit der Domain der Absenderadresse.
- [x] **AC-4:** Given ein Betreff „Termin“ und ein Betreff „RE: Termin“ / When je eine Antwort gesendet wird / Then lautet der Betreff der Mail „Re: Termin“ beziehungsweise bleibt „RE: Termin“ (kein „Re: Re:“).
- [x] **AC-5:** Given der Test-SMTP-Server lehnt den Empfänger ab, lehnt nur einen von mehreren Empfängern ab oder antwortet mit einem Fehlercode / When gesendet wird / Then steht im Protokoll das Ergebnis `abgelehnt`, `teilweise` beziehungsweise `fehler`, und der Aufruf wirft keine unbehandelte Ausnahme.
- [x] **AC-6:** Given eine gelungene Sendung mit Einmal-Schlüssel „k-1“ / When die Methode mit „k-1“ erneut aufgerufen wird / Then sendet der Test-SMTP-Server keine zweite Mail, es gibt genau einen Protokoll-Eintrag, und der Aufruf liefert den gespeicherten Eintrag zurück.
- [x] **AC-7:** Given eine gesendete Antwort / When der Protokoll-Eintrag gelesen wird / Then enthält er Zeitpunkt, Konto, An-Name, An-Adresse, Betreff, Herkunft des Entwurfs (Claude mit Zeitpunkt und Belegen, oder Betreiber), „vor dem Senden geändert“, Gerät, Ergebnis, den SHA-256-Prüfwert des Texts und die Message-ID, und der Eintrag war schon `offen` vorhanden, bevor der Server die Mail empfing.
- [x] **AC-8:** Given ein Protokoll-Eintrag / When er gelöscht wird oder eines seiner Felder außer dem Ergebnis geändert wird, oder das Ergebnis geändert wird, obwohl es nicht mehr `offen` ist / Then bricht der Speicher mit einem Fehler ab, und der Eintrag bleibt unverändert; das Ergebnis von `offen` auf einen Endwert zu setzen bleibt möglich.
- [x] **AC-9:** Given ein Protokoll-Eintrag zu einer Unterhaltung, einer Person und einem Konto / When die Unterhaltung, die Person oder das Konto gelöscht oder Unterhaltungen vereint werden / Then bleibt der Eintrag mit allen seinen Werten erhalten und das Löschen reißt ihn nicht mit.
- [x] **AC-10:** Given eine erfolgreiche Sendung / When die Unterhaltung der beantworteten Nachricht gelesen wird / Then enthält sie die gesendete Mail als Nachricht mit Richtung `ausgehend`, mit der erzeugten Message-ID als Kennung; ein späterer Abruf derselben Mail aus „Gesendet“ legt keine zweite Nachricht an.
- [x] **AC-11:** Given ein Postfach ohne `_SMTP_HOST` / When die Einstellungen gelesen werden und die Senden-Methode für dieses Konto aufgerufen wird / Then ist `Postfach.smtp` leer, die Methode lehnt mit einem klaren Fehler ab, es entsteht kein Protokoll-Eintrag, und ein Postfach mit `_SMTP_HOST` ohne eigenen Benutzer und eigenes Passwort verwendet die des IMAP-Zugangs.
- [x] **AC-12:** Given ein Betreff oder ein Name mit Zeilenumbruch (CR oder LF) / When gesendet werden soll / Then wird die Sendung vor dem Senden abgelehnt, der Test-SMTP-Server empfängt nichts, und es entsteht kein eingeschleuster Kopf.

## Dialog

### Runde 1
**Adversary:** Testlauf: gesamte Suite ohne tests/test_betrieb.py (flock fehlt auf macOS): 1657 passed, 0 failed, 0 übersprungen (Ausgabe in test-run-output.txt). `git diff main` für inbox/abruf_mail.py, inbox/konnektor.py, inbox/dienst.py: leer. Keine absoluten Home-Pfade, keine echten Daten in senden.py, Tests, Beispiel.
Proben (Scratchpad, erfundene Daten):
- Unicode-Zeilentrenner (U+2028, U+0085, VT, FS) und NUL in Betreff/Name aus der Datenbank: der Speicher ersetzt sie schon beim Aufnehmen; auf dem Draht kein eingeschleuster Kopf. CR/LF direkt: `nachricht_bauen` lehnt mit Fehler `eingabe` ab (inbox/senden.py:83-85), vor dem Eintrag.
- Trigger: DELETE bricht ab, UPDATE auf `ergebnis` nach Endwert bricht ab, UPSERT (ON CONFLICT DO UPDATE) auf geänderte Felder bricht ab.
- **`INSERT OR REPLACE` / `REPLACE INTO` auf `einmal_schluessel` oder `id` umgeht den Schutz**: `PRAGMA recursive_triggers` ist 0, daher feuert der DELETE-Trigger bei der Konfliktauflösung nicht. Ergebnis der Probe: der gesendete Eintrag (Nr. 1, an anna@..., gesendet) wurde durch einen neuen mit anderer Adresse und Ergebnis `offen` ersetzt; danach ließ sich per `UPDATE OR REPLACE` das Ergebnis weiterschreiben. Der alte Eintrag ist weg.
- Einmal-Schlüssel nach `fehler` (Verbindung scheitert): zweiter Aufruf mit gleichem Schlüssel sendet nicht und liefert den Fehler-Eintrag (spec-konform, aber ein Wiederholen braucht einen neuen Schlüssel).
- Unerwartete Ausnahme im Sendeweg (z. B. ValueError aus `send_message`): `uebermitteln` fängt nur SMTPException und OSError (inbox/senden.py:68-73); der Aufruf wirft, der Eintrag bleibt `offen`.
- repr von Postfach/SmtpZugang enthält kein Passwort. SMTP-Passwort/Benutzer fallen auf IMAP zurück (Tests 261/267 grün). Leere/zu lange Texte: Fehler `eingabe` vor dem Eintrag.
- Migration: Datenbank auf Stufe 14 gestellt (Tabelle und Trigger entfernt), erneut geöffnet: Stufe 15, Tabelle und beide Trigger angelegt, erneutes Öffnen ohne Fehler.
**Implementierer:** (nicht beteiligt, Kontextisolation)

### Runde 2
**Adversary:** Nachsuche: Gibt es im App-Code einen REPLACE auf `ausgang`? Nein (grep: `ausgang` nur in speicher.py und senden.py, dort nur INSERT/UPDATE), die Lücke ist also nur über rohes SQL erreichbar, aber genau diese Umgehung nennt der Auftrag und die Spec ("bleibt für immer"). Empfänger: nur `bezug["von"]["wert"]`, kein Reply-To im Code (inbox/senden.py:149). Ergebnisse abgelehnt/teilweise/fehler: eigener Zweig je Fall (inbox/senden.py:62-73), Test grün. `message_id` ist im Trigger bewusst änderbar solange `offen` (Spec "Implementation Details" Punkt 2), AC-8 sagt dagegen wörtlich "alle Felder außer Ergebnis": Spec-Klarstellung nötig (LOW).
**Implementierer:** (nicht beteiligt)

## Befunde

- {id: F001, severity: HIGH, category: edge_case, description: "Der Löschschutz des Ausgangs-Protokolls lässt sich mit INSERT OR REPLACE / REPLACE INTO umgehen: SQLite feuert DELETE-Trigger bei Konfliktauflösung nur mit recursive_triggers=ON. Ein bestehender Eintrag (auch mit Endwert) wird überschrieben bzw. ersetzt, sein Ergebnis zurück auf offen.", evidence: "Code reference: inbox/speicher.py:370 (Trigger ausgang_nie_loeschen, nur BEFORE DELETE); Probe p2: Eintrag 1 gesendet -> nach INSERT OR REPLACE nur noch Eintrag 2 mit evil-Adresse, offen", remediation: "BEFORE INSERT-Trigger, der bei vorhandenem einmal_schluessel oder id mit RAISE(ABORT) abbricht (blockiert auch REPLACE), oder recursive_triggers=ON je Verbindung; Test dazu."}
- {id: F002, severity: MEDIUM, category: edge_case, description: "Unerwartete Ausnahme (nicht SMTPException/OSError) beim Senden wird nicht behandelt: der Aufruf wirft und der Eintrag bleibt offen, ohne Ergebnis fehler.", evidence: "Code reference: inbox/senden.py:68 (except nur SMTPException/OSError); Probe: ValueError aus send_message -> Ausnahme, ergebnis offen", remediation: "Im Sendeblock zusätzlich Exception fangen und als fehler eintragen."}
- {id: F003, severity: LOW, category: spec_violation, description: "Spec-Klarstellung nötig: AC-8 verlangt Unveränderlichkeit aller Felder außer ergebnis, Trigger und Implementation Details erlauben auch fehlertext und message_id (solange offen). Frage: AC-8 auf drei Felder präzisieren?", evidence: "Code reference: inbox/speicher.py:378", remediation: "Spec präzisieren."}
- {id: F004, severity: LOW, category: edge_case, description: "Nach Ergebnis fehler lässt sich dieselbe Antwort nur mit neuem Einmal-Schlüssel wiederholen (gleicher Schlüssel liefert den Fehler-Eintrag). Spec-konform; für #124 vermerken.", evidence: "Code reference: inbox/senden.py:139", remediation: "In #124 festlegen, dass die Oberfläche bei Wiederholung einen neuen Schlüssel erzeugt."}

## Bestätigungen

Confirmation: AC: Input/Output/Side effects | Code reference: inbox/senden.py:135 | Evidence: Protokoll-Eintrag zurückgegeben, Mail nur an den Absender, bei gesendet Aufnahme als ausgehend | Status: CONFIRMED
Confirmation: AC: AC-1, AC-2 | Code reference: inbox/speicher.py:2630 | Evidence: Empfänger allein aus kennungen, kein Reply-To im Speicher; Tests test_empfaenger_und_text, test_reply_to_wird_ignoriert grün | Status: CONFIRMED
Confirmation: AC: AC-3, AC-4 | Code reference: inbox/senden.py:96 | Evidence: In-Reply-To, References, make_msgid(domain), Re-Regel; Tests grün | Status: CONFIRMED
Confirmation: AC: AC-5 | Code reference: inbox/senden.py:62 | Evidence: abgelehnt/teilweise/fehler ohne Ausnahme für SMTP-Fehler (siehe F002 für Fremdausnahmen) | Status: CONFIRMED
Confirmation: AC: AC-6, AC-7 | Code reference: inbox/senden.py:139 | Evidence: Schlüssel vorhanden liefert Eintrag; Eintrag vor dem Senden angelegt; Felder vollständig | Status: CONFIRMED
Confirmation: AC: AC-8 | Code reference: inbox/speicher.py:370 | Evidence: DELETE, UPDATE Felder und UPDATE nach Endwert brechen ab; aber siehe F001 (REPLACE) | Status: DISPROVEN in Teilen (F001)
Confirmation: AC: AC-9 | Code reference: inbox/speicher.py:361 | Evidence: ausgang ohne Fremdschlüssel; Test grün | Status: CONFIRMED
Confirmation: AC: AC-10 | Code reference: inbox/senden.py:149 | Evidence: abschnitt_aufnehmen mit rohnachricht(gesendet=True); Test grün | Status: CONFIRMED
Confirmation: AC: AC-11 | Code reference: inbox/einstellungen.py:110 | Evidence: smtp None ohne Host, Rückfall auf IMAP-Benutzer und -Passwort, Fehler vor Eintrag (inbox/senden.py:117) | Status: CONFIRMED
Confirmation: AC: AC-12 | Code reference: inbox/senden.py:83 | Evidence: CR/LF vor Eintrag abgelehnt; Unicode-Trenner schon im Speicher ersetzt | Status: CONFIRMED
Dateien: Code reference: inbox/einstellungen.py:110; Code reference: betrieb/einstellungen.beispiel:48; Code reference: tests/test_speicher.py:1; Code reference: tests/test_nachschlagen.py:1; Code reference: tests/test_senden.py:190

## Belege

Code reference: inbox/senden.py:83

Code reference: inbox/speicher.py:370

Code reference: inbox/einstellungen.py:110

Code reference: inbox/senden.py:68

## Herkunft der Vorbedingungen

kein Sprachprofil konfiguriert (`precondition_origins.default_lang`)

## Verdict

VERDICT: BROKEN

## Geprüfte Dateien

- sha256:bbb6bd0d28cd0b3a1b63a68485902c8ded948aee7b1d803a4798d1e160dcdb51  inbox/einstellungen.py
- sha256:72f1741f2f639d9f6acac5494265d9d1594e447656196939209d686e1ad847e9  inbox/senden.py
- sha256:b7923a6fd64157a9285b522eda75e414285f50736e71e674d5cb3e14ebe6b355  inbox/speicher.py

## Prüfbasis

- base: 195b3511f9cbd0b58bbaa874e79c3bdda7765a7b
- blob:533dd4de27a6d380c868eb709e7847c14ad8ba6a  inbox/einstellungen.py
- blob:df58949de33a56870232269fcb54cb2678cd78fb  inbox/senden.py
- blob:558d7e409a784a97da909e9a035690ae0c3e40dc  inbox/speicher.py
- fp:bce9acb61fd8914dc9dc8e0f087e5d187b2bf3b7af58b1c19a1bdddabe5ce367  inbox/einstellungen.py
- fp:36ae2b4a1462cdf4b4179361f9e8a51a3fb6fb3445f05e9dcb05a99f6e6dc170  inbox/senden.py
- fp:724025b5427ebcd31cba90698116aa161e6eca0bb06db7c53f19fe73256fda19  inbox/speicher.py

## Geprüfte Dateien

- sha256:bbb6bd0d28cd0b3a1b63a68485902c8ded948aee7b1d803a4798d1e160dcdb51  inbox/einstellungen.py
- sha256:72f1741f2f639d9f6acac5494265d9d1594e447656196939209d686e1ad847e9  inbox/senden.py
- sha256:b7923a6fd64157a9285b522eda75e414285f50736e71e674d5cb3e14ebe6b355  inbox/speicher.py

## Prüfbasis

- base: 195b3511f9cbd0b58bbaa874e79c3bdda7765a7b
- blob:533dd4de27a6d380c868eb709e7847c14ad8ba6a  inbox/einstellungen.py
- blob:df58949de33a56870232269fcb54cb2678cd78fb  inbox/senden.py
- blob:558d7e409a784a97da909e9a035690ae0c3e40dc  inbox/speicher.py
- fp:bce9acb61fd8914dc9dc8e0f087e5d187b2bf3b7af58b1c19a1bdddabe5ce367  inbox/einstellungen.py
- fp:36ae2b4a1462cdf4b4179361f9e8a51a3fb6fb3445f05e9dcb05a99f6e6dc170  inbox/senden.py
- fp:724025b5427ebcd31cba90698116aa161e6eca0bb06db7c53f19fe73256fda19  inbox/speicher.py

## Geprüfte Dateien

- sha256:bbb6bd0d28cd0b3a1b63a68485902c8ded948aee7b1d803a4798d1e160dcdb51  inbox/einstellungen.py
- sha256:72f1741f2f639d9f6acac5494265d9d1594e447656196939209d686e1ad847e9  inbox/senden.py
- sha256:b7923a6fd64157a9285b522eda75e414285f50736e71e674d5cb3e14ebe6b355  inbox/speicher.py

## Prüfbasis

- base: 195b3511f9cbd0b58bbaa874e79c3bdda7765a7b
- blob:533dd4de27a6d380c868eb709e7847c14ad8ba6a  inbox/einstellungen.py
- blob:df58949de33a56870232269fcb54cb2678cd78fb  inbox/senden.py
- blob:558d7e409a784a97da909e9a035690ae0c3e40dc  inbox/speicher.py
- fp:bce9acb61fd8914dc9dc8e0f087e5d187b2bf3b7af58b1c19a1bdddabe5ce367  inbox/einstellungen.py
- fp:36ae2b4a1462cdf4b4179361f9e8a51a3fb6fb3445f05e9dcb05a99f6e6dc170  inbox/senden.py
- fp:724025b5427ebcd31cba90698116aa161e6eca0bb06db7c53f19fe73256fda19  inbox/speicher.py
