# Adversary Dialog — antworten-senden-email
Spec: docs/specs/feature/antworten-senden-email.md
Datum: 2026-12-24 16:17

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
**Adversary:** Nachprüfung von F001/F002 aus adversary-dialog-runde1.md. Vollständiger Lauf (`.venv/bin/python -m pytest`): 1669 passed, 27 übersprungen (alle 27 in tests/test_betrieb.py wegen fehlendem flock auf macOS, Skip-Grund "flock fehlt", vorbestehend und im Hauptstand so vorgesehen), 0 failed. `git diff main` für inbox/abruf_mail.py, inbox/konnektor.py, inbox/dienst.py leer.
Neue Umgehungsversuche gegen Tabelle `ausgang` (Probe im Scratchpad, erfundene Daten), alle mit IntegrityError `ausgang_unveraenderlich`, Eintrag Nr. 1 (gesendet) unverändert danach: INSERT OR REPLACE auf einmal_schluessel; REPLACE INTO mit vorhandener id; INSERT OR REPLACE mit id NULL und vorhandenem Schlüssel; INSERT OR IGNORE; ON CONFLICT(einmal_schluessel) DO UPDATE; ON CONFLICT(id) DO UPDATE; ON CONFLICT DO NOTHING; INSERT OR REPLACE ... SELECT mit doppelten Zeilen; id 1.0 per REPLACE; UPDATE id; UPDATE OR REPLACE; UPDATE OR IGNORE; DELETE. Der Trigger `ausgang_nie_ersetzen` prüft `id = NEW.id OR einmal_schluessel = NEW.einmal_schluessel`; bei id NULL ist der Vergleich falsch, die Nummer wird vergeben und kann nichts treffen, der Schlüsselvergleich fängt den Rest. Bekannte Grenze (wie in der Spec): DROP/ALTER TRIGGER, DROP TABLE, Löschen der Datei.
F002: ValueError aus send_message führt jetzt zu Ergebnis `fehler`, Fehlertext "unerwartet: ValueError" (nur Typname, die Ausnahmemeldung mit "pw=geheim" steht nicht im Protokoll), die Ausnahme wird weitergereicht (inbox/senden.py:146-150). Wiederholung mit gleichem Schlüssel sendet nicht, liefert den Fehler-Eintrag.
Fehlertext ohne Zugangsdaten: SMTPAuthenticationError(535) liefert "535 <Servertext>"; Benutzer und Passwort des Dienstes werden nie eingesetzt (inbox/senden.py:45-52), repr von SmtpZugang ohne Passwort.
**Implementierer:** (nicht beteiligt, Kontextisolation)

### Runde 2
**Adversary:** Regressionssuche: der geänderte Fang in `antwort_senden` (`except sqlite3.IntegrityError`) deckt jetzt auch den Trigger-Abbruch; er gilt nur für das Anlegen und gibt den Eintrag zum Schlüssel zurück (inbox/senden.py:142). Schema-Migration: Datenbank auf Stufe 14 gesetzt und neu geöffnet im ersten Dialog (Stufe 15, Tabelle und alle Trigger angelegt); der neue Trigger steht in derselben Stufe 15, also kein Zwischenzustand. Prüfung der übrigen Schwerpunkte unverändert gegen Runde 1: CR/LF vor Eintrag abgelehnt, Unicode-Trenner im Speicher ersetzt, Empfänger nur Absender, kein Reply-To, abgelehnt/teilweise/fehler ohne Ausnahme, Rückfall auf IMAP-Zugang, keine echten Daten im Repo. Keine neuen Brüche gefunden.
**Implementierer:** (nicht beteiligt)

## Befunde

Keine offenen Befunde. Die Befunde F001 (HIGH) und F002 (MEDIUM) aus Runde 1 sind behoben und nachgeprüft; F003/F004 (LOW) sind durch den Abschnitt „Klarstellungen“ der Spec gedeckt.

## Bestätigungen

Confirmation:
  AC: Input/Output/Side effects
  Code reference: inbox/senden.py:135
  Evidence: Eintrag mit Ergebnis zurück, Mail nur an den Absender, bei gesendet Aufnahme als ausgehend
  Status: CONFIRMED

Confirmation:
  AC: AC-1
  Code reference: inbox/speicher.py:2630
  Evidence: Empfänger allein aus kennungen; test_empfaenger_und_text grün
  Status: CONFIRMED

Confirmation:
  AC: AC-2
  Code reference: inbox/senden.py:149
  Evidence: kein Reply-To gelesen oder gespeichert; test_reply_to_wird_ignoriert grün
  Status: CONFIRMED

Confirmation:
  AC: AC-3
  Code reference: inbox/senden.py:96
  Evidence: In-Reply-To, References, make_msgid(domain) der Absenderadresse; test_kopfzeilen grün
  Status: CONFIRMED

Confirmation:
  AC: AC-4
  Code reference: inbox/senden.py:79
  Evidence: Re-Regel ohne Beachtung der Schreibweise; test_re_regel grün
  Status: CONFIRMED

Confirmation:
  AC: AC-5
  Code reference: inbox/senden.py:62
  Evidence: abgelehnt/teilweise/fehler als Ergebnis; unerwartete Ausnahme setzt fehler (Zeile 146-150)
  Status: CONFIRMED

Confirmation:
  AC: AC-6
  Code reference: inbox/senden.py:139
  Evidence: vorhandener Schlüssel liefert gespeicherten Eintrag, keine zweite Mail
  Status: CONFIRMED

Confirmation:
  AC: AC-7
  Code reference: inbox/speicher.py:2662
  Evidence: Eintrag mit allen Feldern vor dem Senden angelegt; Prüfwert SHA-256
  Status: CONFIRMED

Confirmation:
  AC: AC-8
  Code reference: inbox/speicher.py:370
  Evidence: DELETE, UPDATE jedes Feldes, UPDATE nach Endwert, REPLACE, UPSERT, id NULL: alle brechen ab (Probe oben)
  Status: CONFIRMED

Confirmation:
  AC: AC-9
  Code reference: inbox/speicher.py:361
  Evidence: Tabelle ohne Fremdschlüssel; test_protokoll_ueberlebt_loeschen_von_konto_person_unterhaltung grün
  Status: CONFIRMED

Confirmation:
  AC: AC-10
  Code reference: inbox/senden.py:152
  Evidence: abschnitt_aufnehmen mit rohnachricht(gesendet=True), keine Doppelung beim Abruf
  Status: CONFIRMED

Confirmation:
  AC: AC-11
  Code reference: inbox/einstellungen.py:110
  Evidence: smtp None ohne Host, Rückfall auf IMAP-Benutzer und -Passwort, Fehler vor Eintrag
  Status: CONFIRMED

Confirmation:
  AC: AC-12
  Code reference: inbox/senden.py:83
  Evidence: CR/LF vor Eintrag und Sendung abgelehnt
  Status: CONFIRMED

Code reference: betrieb/einstellungen.beispiel:48
Code reference: tests/test_senden.py:190

## Herkunft der Vorbedingungen

kein Sprachprofil konfiguriert (`precondition_origins.default_lang`)

## Verdict

VERDICT: VERIFIED

## Geprüfte Dateien

- sha256:425cae7826a65c66d79128fc7f69c2b656d858a0de186ef662378abe1e805dff  betrieb/einstellungen.beispiel
- sha256:bbb6bd0d28cd0b3a1b63a68485902c8ded948aee7b1d803a4798d1e160dcdb51  inbox/einstellungen.py
- sha256:b21d8e408f4cec06b746e472007078a98e2df3f878a2fa12226ddf8f8499880b  inbox/senden.py
- sha256:8776634a59139f8aea56f9fc95016441cb31206a8239f09bbe8d8437efdfff2b  inbox/speicher.py
- sha256:c44ceecde111f766b98aae40c847060b0244d527fd878d7df6f8c539f8761acd  tests/test_senden.py

## Prüfbasis

- base: 47c69f25404283848a076431e72a4694b60d5a21
- blob:064f07d1ecd863a09f5e80e8b59f65d09632b155  betrieb/einstellungen.beispiel
- blob:533dd4de27a6d380c868eb709e7847c14ad8ba6a  inbox/einstellungen.py
- blob:177dc5c360151b4a0d888b138366d182419f69dd  inbox/senden.py
- blob:2404055e5abf629a589c17a3ac2be181b315851a  inbox/speicher.py
- blob:6b72189dccc55b8d3a29308d3820f5768f8f7432  tests/test_senden.py
- fp:759b7558a49475081b6f3167a27065435f0295707fd97d870e90b656290e0f23  betrieb/einstellungen.beispiel
- fp:bce9acb61fd8914dc9dc8e0f087e5d187b2bf3b7af58b1c19a1bdddabe5ce367  inbox/einstellungen.py
- fp:204980a903910b9cdcde0737d30519f57376843dbe1ee346a2f57d050a33fb1a  inbox/senden.py
- fp:e7afd2d9deb19d098d1a6de0829af4ab4127a82cb899aee5d2cea1cb7bb054e6  inbox/speicher.py
- fp:823012b1bcc31889c591b384908a0e962a46b5637d2a4750b700068c29cc7d4f  tests/test_senden.py

## Geprüfte Dateien

- sha256:425cae7826a65c66d79128fc7f69c2b656d858a0de186ef662378abe1e805dff  betrieb/einstellungen.beispiel
- sha256:bbb6bd0d28cd0b3a1b63a68485902c8ded948aee7b1d803a4798d1e160dcdb51  inbox/einstellungen.py
- sha256:b21d8e408f4cec06b746e472007078a98e2df3f878a2fa12226ddf8f8499880b  inbox/senden.py
- sha256:8776634a59139f8aea56f9fc95016441cb31206a8239f09bbe8d8437efdfff2b  inbox/speicher.py
- sha256:c44ceecde111f766b98aae40c847060b0244d527fd878d7df6f8c539f8761acd  tests/test_senden.py

## Prüfbasis

- base: 47c69f25404283848a076431e72a4694b60d5a21
- blob:064f07d1ecd863a09f5e80e8b59f65d09632b155  betrieb/einstellungen.beispiel
- blob:533dd4de27a6d380c868eb709e7847c14ad8ba6a  inbox/einstellungen.py
- blob:177dc5c360151b4a0d888b138366d182419f69dd  inbox/senden.py
- blob:2404055e5abf629a589c17a3ac2be181b315851a  inbox/speicher.py
- blob:6b72189dccc55b8d3a29308d3820f5768f8f7432  tests/test_senden.py
- fp:759b7558a49475081b6f3167a27065435f0295707fd97d870e90b656290e0f23  betrieb/einstellungen.beispiel
- fp:bce9acb61fd8914dc9dc8e0f087e5d187b2bf3b7af58b1c19a1bdddabe5ce367  inbox/einstellungen.py
- fp:204980a903910b9cdcde0737d30519f57376843dbe1ee346a2f57d050a33fb1a  inbox/senden.py
- fp:e7afd2d9deb19d098d1a6de0829af4ab4127a82cb899aee5d2cea1cb7bb054e6  inbox/speicher.py
- fp:823012b1bcc31889c591b384908a0e962a46b5637d2a4750b700068c29cc7d4f  tests/test_senden.py
