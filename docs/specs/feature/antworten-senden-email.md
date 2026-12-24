---
entity_id: antworten-senden-email
type: feature
created: 2026-12-24
updated: 2026-12-24
status: draft
workflow: antworten-senden-email
version: "1.0"
tags: [antworten, senden, smtp, ausgang, protokoll, einstellungen]
---

# Antworten 1: Senden-Methode E-Mail mit Ausgangs-Protokoll (Issue #117)

## Approval

- [ ] Approved

## Purpose

Der Dienst bekommt eine einzige Methode, die eine Antwort auf eine E-Mail über den SMTP-Zugang des Kontos versendet. Vor jedem Senden entsteht ein unlöschbarer Protokoll-Eintrag, ein Einmal-Schlüssel verhindert doppeltes Senden, und die gesendete Mail erscheint als ausgehende Nachricht in der Unterhaltung. Dieses Paket baut nur den Weg im Dienst (Teil von Epic #9); Route, Gerät aus Passkey, Ablage in „Gesendet“, Konnektor-Test und Doku folgen in #124.

## Source

- **Neu:** `inbox/senden.py` (Nachricht bauen, über SMTP senden, Ablauf mit Protokoll), `tests/smtp_server.py` (kleiner Test-SMTP-Server auf Basis von `socketserver`), `tests/test_senden.py`.
- **Geändert:** `inbox/einstellungen.py` (`SmtpZugang`, `Postfach.smtp`), `inbox/speicher.py` (Schema-Stufe 14, Tabelle `ausgang`, Trigger, Methoden), `betrieb/einstellungen.beispiel` (SMTP-Schlüssel).
- **Unverändert:** `inbox/abruf_mail.py` bleibt „nur lesen“; `inbox/konnektor.py` und `inbox/dienst.py` werden nicht angefasst.
- **Grundlage:** `docs/context/antworten-senden-email.md` (Abschnitt „Analysis“, Entscheidungen des Tech-Leads vom 24.12.2026).
- **Identifier:** `senden.antwort_senden`, `einstellungen.SmtpZugang`, `Speicher.ausgang_anlegen`, `Speicher.ausgang_ergebnis`, `Speicher.ausgang_holen`.

## Dependencies

| Entity | Type | Purpose |
|--------|------|---------|
| `inbox/speicher.py` | module | Schema-Stufen, `abschnitt_aufnehmen`, Nachrichten und Kennungen lesen |
| `inbox/mail.py` | module | `rohnachricht(…, gesendet=True)` für die gesendete Mail als ausgehende Rohnachricht |
| `inbox/einstellungen.py` | module | Postfächer aus Umgebungsvariablen, IMAP-Zugang als Rückfall |
| `smtplib`, `email.message`, `email.policy`, `email.utils`, `hashlib` | stdlib | Senden, Nachricht bauen (Policy SMTP), `make_msgid`, SHA-256 |
| `socketserver` | stdlib | eigener Test-SMTP-Server, keine neue Abhängigkeit |
| `tests/conftest.py` | test | `Speicher(":memory:")` |

## Festlegungen

| Thema | Festlegung |
|---|---|
| Empfänger | Absenderadresse der beantworteten Nachricht (`absender_id` zu `kennungen`). `Reply-To` wird weder gelesen noch gespeichert. Keine weiteren Empfänger, keine Kopie, kein Anhang. |
| SMTP-Zugang | Optionale Schlüssel `INBOX_POSTFACH_<NAME>_SMTP_HOST`, `_SMTP_PORT` (465 = TLS direkt, 587 = STARTTLS), `_SMTP_BENUTZER`, `_SMTP_PASSWORT`. Benutzer und Passwort fallen auf den IMAP-Zugang zurück. Ohne `_SMTP_HOST` ist `Postfach.smtp` leer, das Konto bleibt „nur lesen“. Das Passwort steht nie in `repr`. |
| Absenderadresse | Erste Adresse aus `postfach.adressen`, sonst `benutzer`, wenn es eine Adresse ist, sonst Fehler (kein Raten). |
| Kopfzeilen | `In-Reply-To` = Kennung der beantworteten Nachricht, `References` = deren Verweise plus diese Kennung. Betreff: „Re: “ voranstellen, außer er beginnt schon mit „Re:“ (ohne Beachtung der Groß-/Kleinschreibung). |
| Injektion | `EmailMessage(policy=email.policy.SMTP)`; Zeilenumbruch (CR/LF) in einem Kopfwert führt zu einer Ablehnung vor dem Senden. |
| Message-ID | vom Dienst mit `make_msgid(domain=…)` aus der Domain der Absenderadresse. |
| Prüfwert | SHA-256 des Antworttexts, als Hexwert im Protokoll. Der Text selbst steht nur in der Unterhaltung. |
| Protokoll | Tabelle `ausgang` ohne Fremdschlüssel; gespeichert werden Werte (Kontoname, Adresse, Name, Betreff, Message-ID), keine bloßen Verweise. |
| Schutz | Trigger `BEFORE DELETE` mit `RAISE(ABORT)`; Trigger `BEFORE UPDATE` erlaubt nur die Ergebnisfelder und nur, solange `ergebnis = 'offen'`. |
| Ablauf | Eintrag `offen` anlegen, dann senden, dann Ergebnis setzen: `gesendet`, `abgelehnt`, `teilweise` oder `fehler`. Ein Absturz dazwischen bleibt als `offen` sichtbar. |
| Einmal-Schlüssel | `einmal_schluessel` ist UNIQUE. Ein zweiter Aufruf mit demselben Schlüssel sendet nicht und liefert den gespeicherten Eintrag. |
| Gerät | Parameter der Methode; die Herkunft aus dem Passkey kommt mit der Route in #124. |
| Tests ohne TLS | `senden.py` nimmt einen Parameter `verbinden`, mit dem Tests eine Verbindung zum Test-SMTP-Server ohne TLS übergeben. |

Feldliste von `ausgang`: Nummer, `einmal_schluessel`, Zeitpunkt, Konto (Kurzname), An-Name, An-Adresse, Betreff, Herkunft des Entwurfs (`claude` mit Zeitpunkt und Belegen, oder `betreiber`), „vor dem Senden geändert“, Gerät, Ergebnis, Fehlertext, Prüfwert des Texts, Message-ID, lose Zahlen für Unterhaltung und Nachricht.

## Scope

### Affected Files

| File | Change Type | Description |
|------|-------------|-------------|
| `inbox/einstellungen.py` | MODIFY | `SmtpZugang`, `Postfach.smtp`, Einlesen der SMTP-Schlüssel mit Rückfall (~35 Zeilen) |
| `inbox/speicher.py` | MODIFY | Schema-Stufe 14, Tabelle `ausgang`, Trigger, drei Methoden (~70 Zeilen) |
| `inbox/senden.py` | CREATE | Nachricht bauen, smtplib, Ablauf mit Protokoll und Aufnahme in die Unterhaltung (~130 Zeilen) |
| `betrieb/einstellungen.beispiel` | MODIFY | SMTP-Schlüssel mit erfundenen Beispielwerten (~10 Zeilen) |
| `tests/smtp_server.py` | CREATE | Test-SMTP-Server mit `socketserver` (~90 Zeilen) |
| `tests/test_senden.py` | CREATE | Tests zu allen Kriterien (~250 Zeilen) |

### Estimated Changes

- Files: 6 (3 App-Dateien, 1 Vorlage, 2 Testdateien)
- LoC: App-Code rund +235, Tests rund +340, keine Zeile entfällt

### Nicht in diesem Paket (#124 und später)

Route und Sitzungsprüfung in `dienst.py`, Gerät aus dem Passkey, IMAP-APPEND in „Gesendet“, Prüfung, dass der Konnektor kein Sendewerkzeug hat, Doku-Nachzug (`sicherheit.md`, `architektur.md`, `datenmodell.md`, `umsetzung.md`), Oberfläche, Entwürfe, Stil.

## Implementation Details

1. `einstellungen.py`: Frozen Dataclass `SmtpZugang` (host, port, benutzer, passwort mit `repr=False`). `_postfaecher` liest die vier SMTP-Schlüssel; ist `_SMTP_HOST` leer oder fehlt, ist `smtp = None`. Fehlen Benutzer oder Passwort, gelten die des IMAP-Zugangs. Der Port ist vorgabegemäß 465.
2. `speicher.py`: Neue Stufe 14 hängt an `SCHEMA` an. Die Trigger verhindern jedes DELETE; ein UPDATE ist nur erlaubt, wenn alle Spalten außer `ergebnis`, `fehlertext`, `message_id` gleich bleiben und der alte Wert von `ergebnis` `offen` ist. Da keine Fremdschlüssel bestehen, reißt das Löschen eines Kontos, einer Person oder einer Unterhaltung den Eintrag nicht mit.
3. `senden.py`: `antwort_senden(speicher, postfach, nachricht_nr, text, herkunft, geaendert, geraet, einmal_schluessel, verbinden=None)`. Reihenfolge: Schlüssel schon vorhanden, dann gespeicherten Eintrag zurückgeben; Empfänger und Kopfzeilen bestimmen; Nachricht bauen und dabei auf Injektion prüfen (ein Fehler hier legt keinen Eintrag an und sendet nicht); Eintrag `offen` anlegen; senden; Ergebnis setzen (Annahme = `gesendet`; alle Empfänger abgelehnt = `abgelehnt`; einige abgelehnt = `teilweise`; Verbindungs-, TLS- oder Anmeldefehler = `fehler`); bei `gesendet` die Mail als `rohnachricht(…, gesendet=True)` über `abschnitt_aufnehmen` aufnehmen. Der spätere Abruf aus „Gesendet“ legt sie wegen `quelle_kennung` (Message-ID) nicht doppelt an.
4. Ein Konto ohne `smtp` führt zu einem klaren Fehler vor dem Eintrag.
5. `tests/smtp_server.py`: Spricht `EHLO`, `MAIL FROM`, `RCPT TO`, `DATA`, `QUIT`; hält die empfangenen Mails zur Prüfung vor; lässt sich so einstellen, dass er den Empfänger ablehnt, nur einen von mehreren Empfängern ablehnt oder mit einem Fehlercode antwortet.

## Expected Behavior

- **Input:** Konto mit SMTP-Zugang, Nummer der beantworteten Nachricht, Antworttext, Herkunft des Entwurfs, Angabe „geändert“, Gerätename, Einmal-Schlüssel.
- **Output:** Der Protokoll-Eintrag mit Ergebnis.
- **Side effects:** Eine Mail geht an den Absender der beantworteten Nachricht; ein Protokoll-Eintrag entsteht und bleibt für immer; bei Erfolg liegt die gesendete Mail als ausgehende Nachricht in der Unterhaltung.

## Known Limitations

- Ein Löschen der Datenbankdatei oder `DROP TABLE` fängt kein Trigger ab; das wird in #124 in `docs/sicherheit.md` benannt.
- Die Kopie in „Gesendet“ per IMAP APPEND fehlt bis #124. Bis dahin liegt die Mail nur in der Unterhaltung der App.
- Ein Absturz nach „offen“ lässt den Eintrag offen; er wird nicht von selbst nachgetragen.
- Die Methode ist nur im Dienst aufrufbar, noch nicht über eine Route.

## Definition of Done

Fertig ist diese Änderung, wenn:

- [ ] Jede Acceptance Criterion unten ist durch einen automatischen Test belegt
- [ ] Eine Antwort lässt sich gegen den Test-SMTP-Server senden, steht danach im Protokoll und als ausgehende Nachricht in der Unterhaltung
- [ ] Ein Löschen oder Ändern von Protokoll-Einträgen scheitert, auch über das Löschen von Konto, Person oder Unterhaltung
- [ ] Keine bestehende Funktion ist dabei kaputtgegangen (Regressionslauf grün, `abruf_mail.py` unverändert)

## Acceptance Criteria

- **AC-1:** Given ein Konto mit SMTP-Zugang und eine gespeicherte Nachricht von „Anna Beispiel“ (`anna@beispiel.example`) / When die Senden-Methode eine Antwort sendet / Then empfängt der Test-SMTP-Server genau einen Empfänger, nämlich `anna@beispiel.example`, ohne Kopie und ohne Anhang, und der Text der Mail ist der übergebene Antworttext.
  - Test: `tests/test_senden.py::test_empfaenger_und_text`
- **AC-2:** Given die beantwortete Nachricht trägt einen `Reply-To` auf eine fremde Adresse / When die Antwort gesendet wird / Then geht sie weiter nur an die Absenderadresse, und der Speicher enthält keinen `Reply-To`-Wert.
  - Test: `tests/test_senden.py::test_reply_to_wird_ignoriert`
- **AC-3:** Given eine beantwortete Nachricht mit Kennung `<a1@beispiel.example>` und Verweisen / When die Antwort gesendet wird / Then trägt die empfangene Mail `In-Reply-To: <a1@beispiel.example>`, `References` mit den früheren Verweisen und dieser Kennung, und eine vom Dienst erzeugte `Message-ID` mit der Domain der Absenderadresse.
  - Test: `tests/test_senden.py::test_kopfzeilen`
- **AC-4:** Given ein Betreff „Termin“ und ein Betreff „RE: Termin“ / When je eine Antwort gesendet wird / Then lautet der Betreff der Mail „Re: Termin“ beziehungsweise bleibt „RE: Termin“ (kein „Re: Re:“).
  - Test: `tests/test_senden.py::test_re_regel`
- **AC-5:** Given der Test-SMTP-Server lehnt den Empfänger ab, lehnt nur einen von mehreren Empfängern ab oder antwortet mit einem Fehlercode / When gesendet wird / Then steht im Protokoll das Ergebnis `abgelehnt`, `teilweise` beziehungsweise `fehler`, und der Aufruf wirft keine unbehandelte Ausnahme.
  - Test: `tests/test_senden.py::test_server_fehler_als_ergebnis`
- **AC-6:** Given eine gelungene Sendung mit Einmal-Schlüssel „k-1“ / When die Methode mit „k-1“ erneut aufgerufen wird / Then sendet der Test-SMTP-Server keine zweite Mail, es gibt genau einen Protokoll-Eintrag, und der Aufruf liefert den gespeicherten Eintrag zurück.
  - Test: `tests/test_senden.py::test_gleicher_einmal_schluessel_sendet_nicht`
- **AC-7:** Given eine gesendete Antwort / When der Protokoll-Eintrag gelesen wird / Then enthält er Zeitpunkt, Konto, An-Name, An-Adresse, Betreff, Herkunft des Entwurfs (Claude mit Zeitpunkt und Belegen, oder Betreiber), „vor dem Senden geändert“, Gerät, Ergebnis, den SHA-256-Prüfwert des Texts und die Message-ID, und der Eintrag war schon `offen` vorhanden, bevor der Server die Mail empfing.
  - Test: `tests/test_senden.py::test_protokoll_hat_alle_felder`
- **AC-8:** Given ein Protokoll-Eintrag / When er gelöscht wird oder eines seiner Felder außer dem Ergebnis geändert wird, oder das Ergebnis geändert wird, obwohl es nicht mehr `offen` ist / Then bricht der Speicher mit einem Fehler ab, und der Eintrag bleibt unverändert; das Ergebnis von `offen` auf einen Endwert zu setzen bleibt möglich.
  - Test: `tests/test_senden.py::test_protokoll_unveraenderlich`
- **AC-9:** Given ein Protokoll-Eintrag zu einer Unterhaltung, einer Person und einem Konto / When die Unterhaltung, die Person oder das Konto gelöscht oder Unterhaltungen vereint werden / Then bleibt der Eintrag mit allen seinen Werten erhalten und das Löschen reißt ihn nicht mit.
  - Test: `tests/test_senden.py::test_protokoll_ueberlebt_loeschen_von_konto_person_unterhaltung`
- **AC-10:** Given eine erfolgreiche Sendung / When die Unterhaltung der beantworteten Nachricht gelesen wird / Then enthält sie die gesendete Mail als Nachricht mit Richtung `ausgehend`, mit der erzeugten Message-ID als Kennung; ein späterer Abruf derselben Mail aus „Gesendet“ legt keine zweite Nachricht an.
  - Test: `tests/test_senden.py::test_gesendete_mail_in_unterhaltung`
- **AC-11:** Given ein Postfach ohne `_SMTP_HOST` / When die Einstellungen gelesen werden und die Senden-Methode für dieses Konto aufgerufen wird / Then ist `Postfach.smtp` leer, die Methode lehnt mit einem klaren Fehler ab, es entsteht kein Protokoll-Eintrag, und ein Postfach mit `_SMTP_HOST` ohne eigenen Benutzer und eigenes Passwort verwendet die des IMAP-Zugangs.
  - Test: `tests/test_senden.py::test_ohne_smtp_nur_lesen_und_rueckfall`
- **AC-12:** Given ein Betreff oder ein Name mit Zeilenumbruch (CR oder LF) / When gesendet werden soll / Then wird die Sendung vor dem Senden abgelehnt, der Test-SMTP-Server empfängt nichts, und es entsteht kein eingeschleuster Kopf.
  - Test: `tests/test_senden.py::test_zeilenumbruch_im_kopf_abgelehnt`

## Test Plan

Automatische Tests (jeweils an eine AC oben gebunden), alle gegen den eigenen Test-SMTP-Server in `tests/smtp_server.py` und `Speicher(":memory:")`, ohne Netz nach außen:

- `pytest tests/test_senden.py`
- Regressionslauf: `pytest` (gesamt), darin muss `tests/test_abruf_mail.py` unverändert grün bleiben.

GIVEN/WHEN/THEN-Fälle stehen je Kriterium in den Acceptance Criteria.

## Architektur-Entscheidung (ADR)

- **ADR-Nr.:** keine
- **Rationale:** Die Entscheidungen (eigenes Modul, Zuschnitt in zwei Schritte, Protokoll ohne Fremdschlüssel mit Triggern, Test-Server ohne neue Abhängigkeit) sind im Abschnitt „Analysis“ der Kontextdatei festgehalten und ändern keine bestehende Architekturregel; die Doku-Anpassung zu „nur lesen“ kommt mit #124.

## Changelog

- 2026-12-24: Initial spec created

## Klarstellungen

- 2026-12-24 (Tech Lead): Stufe 14 ist bereits vergeben (`persoenliche_absender`, früher #83); die Tabelle `ausgang` kommt als Schema-Stufe 15. Gemeint ist „die nächste freie Stufe“.
- 2026-12-24 (Tech Lead): Für das Lesen von Empfänger, Kennung, Betreff und Verweisen der beantworteten Nachricht kommt die lesende Methode `Speicher.antwort_bezug` hinzu, damit `senden.py` nicht direkt auf die Datenbank zugreift. `References` setzt sich aus den gespeicherten Verweisen der Unterhaltung bis zur beantworteten Nachricht zusammen, weil die Verweise einer einzelnen Nachricht nicht gespeichert sind.
- 2026-12-24 (Tech Lead): Fehler nutzen bis #124 die vorhandenen Fehlercodes (`postfach`, `eingabe`, `unbekannt`, `beleg_fehlt`); eigene Texte folgen mit der Route.
- 2026-12-24 (Tech Lead): AC-8 meint mit „Ergebnis“ die drei Ergebnisfelder `ergebnis`, `fehlertext` und `message_id`; nur sie sind änderbar, und nur solange `ergebnis = 'offen'`. Auch ein Ersetzen über `INSERT OR REPLACE`/`REPLACE` darf keinen Eintrag entfernen.
- 2026-12-24 (Tech Lead): Jede unerwartete Ausnahme beim Senden setzt das Ergebnis auf `fehler`, bevor sie weitergereicht wird; ein Eintrag bleibt nur bei einem Absturz des Prozesses `offen`. Nach `fehler` braucht ein neuer Versuch einen neuen Einmal-Schlüssel.
- 2026-12-24 (Tech Lead): Zwei bestehende Wächter-Tests (Liste schreibender Methoden, Tabellen späterer Stufen) bekommen je einen Eintrag für die neue Tabelle und Methoden, wie bei früheren Stufen.
