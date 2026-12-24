# Kontext: Antworten 1 – Senden-Weg E-Mail mit Ausgangs-Protokoll (#117)

Teil von Epic #9. Grundlage: freigegebener Entwurf und Freigabe des Betreibers vom 24.12.2026 (Kommentare an #9). Dieses Paket baut nur den Weg im Dienst; Oberfläche, Entwürfe und Stil folgen in eigenen Issues.

## Anforderung (aus #117)

- SMTP-Zugang je E-Mail-Konto aus den Einstellungen der Instanz; ohne Zugang bleibt das Konto „nur lesen“.
- Eine einzige Senden-Methode im Dienst, aufrufbar nur aus der Web-App mit angemeldeter Sitzung. Der Konnektor bekommt kein Werkzeug und kennt den SMTP-Zugang nicht.
- Empfänger setzt der Dienst: Absender der beantworteten Mail. Keine weiteren Empfänger, keine Kopie, kein Anhang.
- `In-Reply-To`, `References`, Betreff mit „Re:“ nach üblicher Regel.
- Ausgangs-Protokoll, nie gelöscht: Zeitpunkt, Konto, An (Name und Adresse), Betreff, Herkunft des Entwurfs (Claude mit Zeitpunkt und Belegen, oder Betreiber), „vor dem Senden geändert“, Gerät, Ergebnis beim Mail-Server, Prüfwert des Texts, Message-ID.
- Kopie in „Gesendet“ per IMAP APPEND, nur zusammen mit dem Senden; je Anbieter prüfen, ob er selbst ablegt.
- Gesendete Mail erscheint in der Unterhaltung.

## Betroffene Stellen im Code

### Einstellungen (`inbox/einstellungen.py`)
- `Postfach` (Zeilen 28–35, frozen dataclass): kurzname, host, benutzer, passwort (`repr=False`), port=993, adressen, bezeichnung, gesendet.
- Umgebungsvariablen `INBOX_POSTFAECHER` und `INBOX_POSTFACH_<NAME>_{HOST,PORT,…}` (Liste `POSTFACH_ANGABEN`, Zeile 18), gelesen in `_postfaecher` (~100–125).
- Vorlage `betrieb/einstellungen.beispiel` Zeilen 31–51; noch keine SMTP-Schlüssel. Hier kommen z. B. `…_SMTP_HOST`, `…_SMTP_PORT`, ggf. eigener Benutzer/Passwort hinzu.

### IMAP (`inbox/abruf_mail.py`, `inbox/mail.py`)
- Docstring Zeilen 1–12: „Nur lesen“, verbietet u. a. APPEND. Diese Regel muss für genau eine neue, eigene Stelle aufgehoben werden (am besten eigenes Modul, damit der Abrufer weiter nur liest).
- `_verbinden` (86–88): `imaplib.IMAP4_SSL` mit Standard-TLS-Kontext; `ImapPostfach.ordner_gesendet` (132) findet „Gesendet“ (SPECIAL-USE, Namensliste 35–37) – wiederverwendbar für APPEND.
- `mail.rohnachricht` (297–367): kennung = Message-ID, verweise = References + In-Reply-To, von, empfaenger, betreff, text, richtung (`ausgehend` nur aus „Gesendet“). `titel_aus` (~278) entfernt Re:/AW:/Fwd:.
- Speichern über `abschnitt_aufnehmen(konto_id, rohnachrichten, marke)`; Fäden über Tabelle `verweise`. Eine gesendete Mail kann als Rohnachricht mit `richtung=ausgehend` in denselben Weg gehen; beim späteren Abruf aus „Gesendet“ verhindert `quelle_kennung` UNIQUE (Message-ID) die Doppelung.

### Speicher (`inbox/speicher.py`, SQLite)
- Schema-Stufen in `SCHEMA` (ab Zeile 47), nur anhängen; letzte Stufe 13 (`erledigt`, 348–353). Neue Stufe 14 für das Ausgangs-Protokoll.
- Es gibt keine Tabelle mit Löschschutz; Löschen ist überall möglich (CASCADE, explizite DELETEs bei Gruppen, Unterhaltungen, Personen). Für „nie gelöscht“ braucht es Trigger mit `RAISE(ABORT)` auf DELETE (und UPDATE außer dem Ergebnisfeld) und keine Fremdschlüssel mit CASCADE auf das Protokoll (sonst reißt ein Löschen der Person/Unterhaltung den Eintrag mit oder scheitert).
- Achtung: Fäden werden vereint, die Nummer einer Unterhaltung kann verschwinden → das Protokoll speichert Werte (Adresse, Betreff, Message-ID), nicht nur Verweise.

### Dienst (`inbox/dienst.py`, aiohttp)
- Einzige Prüfstelle `_zugang` (86–123): Sitzung (`__Host-sitzung`) oder Schlüssel der Instanz; schreibende Aufrufe mit Sitzung brauchen passenden `Origin`. Für Senden zusätzlich: **nur Sitzung, nicht der Instanz-Schlüssel** (der Schlüssel ist ein Programmzugang).
- Routen in `app_bauen` (641–716); Handler rufen `Speicher` direkt. Es gibt keine eigene Handlungsschicht; „eine Stelle“ heißt hier: eine Methode, die Web-Handler aufruft.
- `sitzung_pruefen` liefert die Passkey-Nummer; `geraete()` liefert Name je Passkey → „Gerät“ im Protokoll = Name des Passkeys der Sitzung (z. B. „iPhone“).

### Konnektor (`inbox/konnektor.py`)
- Werkzeuge in `WERKZEUGE` (Zeile 437, 20 Einträge); `tools/list` gibt deren Namen aus. Test: keiner davon sendet; der Konnektor importiert nichts aus dem Senden-Modul und sieht keinen SMTP-Zugang.

### Tests
- `tests/postfach.py`: falscher IMAP-Server (socketserver, ohne TLS), Befehle bis UID STORE; APPEND fehlt und muss für Tests ergänzt werden.
- Kein SMTP-Testserver vorhanden, keine SMTP-Bibliothek in `requirements.in`. Optionen: eigener kleiner Test-SMTP-Server mit socketserver (wie `postfach.py`, keine neue Abhängigkeit) oder `aiosmtpd` (neue Abhängigkeit, Freigabe nötig). Senden selbst mit `smtplib` aus der Standardbibliothek.
- `conftest.py`: `Speicher(":memory:")`.

## Doku, die nachgezogen werden muss
- `docs/sicherheit.md`: Zeile 70 („Claude entwirft, gesendet wird nur durch einen Tipp“) und Zeile 95 („Nur lesen“) – erste Schreibstelle an der Quelle (APPEND) und SMTP-Zugang ergänzen.
- `docs/architektur.md` Zeile 51 (Tabelle Schreiben), 86–88 (Module).
- `docs/datenmodell.md`: neuer Abschnitt Ausgang; „Aufbewahrung“ (155ff.).
- `docs/umsetzung.md`: Zeile 28 und Abschnitt „12 Antworten“ (164–166) nennen #13; Stand nachtragen.

## Ähnliche Lösungen
- Fester Löschschutz fehlt bisher; Muster „nur Prüfwert speichern“ gibt es bei Codes und Schlüsseln (SHA-256, `sicherheit.md` Zeile 43) → Prüfwert des Texts als SHA-256.
- Leseprotokoll des Konnektors (`leseprotokoll`, speicher.py 288–293) ist das nächste Vorbild für einen Protokoll-Eintrag je Vorgang.

## Risiken
- Sicherheit: zweiter Weg zum Senden (Schlüssel der Instanz, Konnektor) muss ausgeschlossen und getestet sein.
- Empfänger-Fälschung: Absender der beantworteten Mail kann gefälscht sein; `Reply-To` ignorieren oder bewusst behandeln (Entscheidung in der Analyse).
- Doppeltes Senden bei Wiederholung (Doppeltipp, Netzabbruch) → Schutz über einen Einmal-Schlüssel je Sendung.
- APPEND nach erfolgreichem SMTP kann scheitern → Ergebnis getrennt protokollieren.
- Mail-Server nimmt an, lehnt aber Empfänger ab (Teilfehler) → Ergebnis im Protokoll.
- Kopfzeilen-Injektion über Betreff/Namen (Zeilenumbrüche) → `email.message.EmailMessage` mit Policy, die das ablehnt.

## Analysis

### Zuschnitt
Alles zusammen wären rund 280 Zeilen App-Code in fünf Dateien, über der Grenze je Änderung. Aufteilung (Tech-Lead-Entscheidung, 24.12.2026):
- **#117 (dieser Workflow):** `inbox/einstellungen.py` (~35, `SmtpZugang`), `inbox/speicher.py` (~70, Stufe 14 `ausgang` mit Triggern, Methoden), `inbox/senden.py` neu (~130, Nachricht bauen, smtplib, Ablauf); `betrieb/einstellungen.beispiel`. Rund 235 Zeilen, 3 App-Dateien.
- **#124 (danach):** Route nur mit Sitzung in `dienst.py`, Gerätename aus Passkey, APPEND in „Gesendet“ (`…_SMTP_ABLEGEN` auto/ja/nein), Konnektor-Test, Fehlertexte, Doku.

### Varianten
| Variante | App-Dateien | Zeilen | Bewertung |
|---|---|---|---|
| A alles in #117 | 5 + Texte | ~280 | über der Grenze |
| **B zwei Schritte** | 3 / 3 | ~150–235 / ~130 | **gewählt**, je Schritt beweisbar |
| C ohne APPEND, ohne Einmal-Schlüssel | 5 | ~200 | erfüllt die Anforderung nicht |
| D Senden in `abruf_mail.py` | 4 | ~250 | bricht „nur lesen“ des Abrufers |

Umkippen würde B, wenn der Betreiber den Senden-Weg nur als Ganzes abnehmen will (dann A mit freigegebener Überschreitung).

### Entscheidungen
- **Empfänger** = Absenderadresse der gespeicherten Nachricht (`absender_id` → `kennungen`). `Reply-To` wird nicht gelesen und nicht gespeichert (kein Umlenken durch gefälschten Kopf). Alternative „Reply-To beachten“ kippt erst bei Listen/Newslettern, die kein Ziel sind.
- **SMTP-Zugang:** eigene optionale Schlüssel `INBOX_POSTFACH_<NAME>_SMTP_HOST`, `_SMTP_PORT` (465 TLS direkt, 587 STARTTLS), `_SMTP_BENUTZER`, `_SMTP_PASSWORT`; Benutzer/Passwort fallen auf den IMAP-Zugang zurück. Ohne `SMTP_HOST`: `Postfach.smtp = None` → „nur lesen“.
- **Absenderadresse:** erste aus `postfach.adressen`, sonst `benutzer`, wenn es eine Adresse ist, sonst Fehler (kein Raten).
- **Protokoll:** Tabelle `ausgang` ohne Fremdschlüssel (Konto-Kurzname, Unterhaltung/Nachricht als lose Zahlen, Werte statt Verweise). Trigger: `BEFORE DELETE` → `RAISE(ABORT)`; `BEFORE UPDATE` nur für Ergebnisfelder und nur, solange `ergebnis = 'offen'`. Grenze: `DROP TABLE` oder Löschen der Datei fängt kein Trigger ab (in #124 in `sicherheit.md` nennen).
- **Ablauf:** Eintrag mit `ergebnis='offen'` und UNIQUE `einmal_schluessel` → senden → Ergebnis (`gesendet`, `abgelehnt`, `teilweise`, `fehler`). Wiederholung mit gleichem Schlüssel liefert den gespeicherten Eintrag, sendet nicht. Absturz bleibt als „offen“ sichtbar.
- **Message-ID** erzeugt der Dienst (`make_msgid(domain=…)` aus der Absenderadresse); die gesendete Mail geht als `rohnachricht(…, gesendet=True)` über `abschnitt_aufnehmen` in die Unterhaltung; der spätere Abruf aus „Gesendet“ dedupliziert über `quelle_kennung`.
- **Kopfzeilen-Injektion:** `EmailMessage(policy=email.policy.SMTP)` lehnt CR/LF in Kopfwerten ab (geprüft: `ValueError`).
- **Prüfwert:** SHA-256 des Texts (Muster wie Codes/Schlüssel).
- **Gerät:** in #117 als Parameter der Methode; die Herkunft aus dem Passkey kommt mit der Route in #124.
- **Test-SMTP-Server:** eigener kleiner `socketserver` in `tests/` wie `tests/postfach.py`, keine neue Abhängigkeit (Alternative `aiosmtpd` bräuchte Freigabe). `senden.py` bekommt einen `verbinden`-Parameter für Tests ohne TLS.

### Risiko
Mittel: erste Stelle, die nach außen schreibt. Gemindert durch eigenes Modul, keine Route in diesem Schritt, Trigger-Schutz und Einmal-Schlüssel, alles gegen Test-Server.
