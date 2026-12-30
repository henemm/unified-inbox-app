# Sicherheit und Datenschutz

In diesem System liegt besonders viel Vertrauliches: alle privaten und geschäftlichen Nachrichten, über Jahre. Seit den Entscheidungen vom 23.12.2026 (`adr/0002-zugang-im-internet.md`) sind Web-App und Konnektor aus dem Internet erreichbar, und der Dienst teilt sich den Server mit anderen Diensten. Das ist die anspruchsvollste Variante; dieses Dokument beschreibt, was sie trägt.

## Was passieren kann

| Gefahr | Folge | Gegenmittel |
|---|---|---|
| Fremder meldet sich an Web-App oder Konnektor an | liest alles | nur Passkeys, keine Passwörter, keine geheimen Links; Bremsen; Zugänge einzeln widerrufbar |
| Lücke in der eigenen Web-Schnittstelle | liest alles | kleine Schnittstelle, jede Anfrage geprüft, Tests gegen unangemeldete Zugriffe, regelmäßige Prüfung von außen |
| Server wird über einen anderen Dienst übernommen | liest die Datenbank | eigener Benutzer, enge Rechte, abgeschotteter Dienst |
| Nachricht enthält Anweisungen an die KI | Claude trägt Inhalte über ein anderes Werkzeug hinaus | siehe „Untergeschobene Anweisungen“; nicht vollständig lösbar |
| Sicherung gerät in falsche Hände | liest alles | Sicherung wird verschlüsselt, bevor sie den Server verlässt |
| Handy geht verloren | 30 Tage Nachrichten liegen auf dem Gerät | Gerätesperre des Handys; Gerät entziehen stoppt Nachschub, löscht aber nichts aus der Ferne; das Gerät löscht seinen Vorrat selbst, sobald es mit Netz die 401 des Dienstes bekommt (nur diese, nie bei Netzfehlern oder fremden Seiten) |
| Konto bei einem Chat-Netzwerk wird gesperrt | Kanal verloren, bei WhatsApp die Nummer | nur lesen, Reihenfolge der Kanäle, Anhalten bei Warnzeichen |
| Zugangsdaten der Postfächer werden gestohlen | voller Zugriff auf die Postfächer | app-spezifische Passwörter (einzeln widerrufbar), Datei nur für den Dienst lesbar |

## Zugang

### Was im Internet steht

Genau zwei Dinge, unter einer eigenen Unteradresse hinter dem vorhandenen Web-Server:

- die Web-App mit ihrer Schnittstelle,
- der Konnektor.

Alles andere hört nur auf dem Server selbst oder im privaten Netz: Beeper Server, die Annahme für iMessage vom iMac, Verwaltungsbefehle.

### Web-App

- **Nur Passkeys.** Kein Passwort, das erraten oder abgefischt werden kann.
- **Erstes Gerät:** Der Server gibt auf der Kommandozeile einen kurzlebigen Code aus; damit wird der erste Passkey angelegt. Weitere Geräte koppelt ein schon angemeldetes Gerät.
- Sitzung als geschütztes Cookie; läuft ab und wird bei Gebrauch verlängert.
- Liste der Geräte und Passkeys in den Einstellungen, einzeln entziehbar.
- Ohne gültige Sitzung antwortet die Schnittstelle auf alles gleich (keine Hinweise, was es gäbe).
- **Gebaut (Paket 4a, #56):** Kopplungscode mit 8 Ziffern (seit #109, vorher 6), 10 Minuten gültig, einmal verwendbar. Falsche Eingaben zählen je Herkunft: nach 5 Fehlversuchen ist nur diese Herkunft 10 Minuten für Codes gesperrt (die Ablehnung sieht aus wie bei einem falschen Code); alle offenen Codes verfallen erst nach 500 Fehlversuchen insgesamt, solange Codes offen sind (Zähler im Speicher des Dienstes, bis zum Neustart). Die Ratechance je Code bleibt 1 zu 200 000 wie vorher mit 5 Versuchen auf 6 Ziffern, aber wenige Versuche von fremder Seite lassen den Code des Betreibers nicht mehr verfallen. Aufgabe (Challenge) gilt 2 Minuten und wird nach dem ersten Gebrauch verworfen, auch bei Misserfolg. Jede Aufgabe trägt ihren Weg (`web` Seite der Web-App, `oauth` Bestätigungsseite der Claude-App) und taugt nur für diesen; je Weg und Zweck höchstens 1000 offene, darüber wird eine neue abgelehnt, ausgegebene werden nie verdrängt (#109). Sitzungs-Cookie `__Host-sitzung` mit `Secure`, `HttpOnly`, `SameSite=Strict`; verfällt nach 14 Tagen ohne Gebrauch, spätestens nach 90 Tagen. Schreibende Aufrufe nur mit passendem `Origin`. Code und Sitzung stehen nur als Prüfwert in der Datenbank. Alle Fehlschläge bei Anmeldung und Code lauten gleich. Entzug eines Geräts beendet seine Sitzungen sofort.
- **Grenzen:** nur ES256, kein Herstellernachweis; Bremse je Herkunft im Web-Server und im Dienst (unten, „Bremsen“). Ohne `INBOX_ADRESSE` sind die Anmelde-Adressen zu.
- Die Seite verrät unangemeldet nicht, was sie ist, und ist für Suchmaschinen gesperrt.
- **Fahrtenschreiber (#444):** Die Seite schreibt mit, wie ihre Anfragen ausgingen, und schickt es mit Sitzung an `POST /api/geraeteprotokoll`. Nur Technik: Pfad ohne Suchteil und ohne Kennungen, Methode, Status, Dauer, Art des Fehlers, Wechsel „ohne Netz“, Version; JavaScript-Fehler und unbehandelte Zusagen (#482) nur als Stelle (Datei:Zeile) und eingebauter Fehlername; nie Namen, Nachrichten, Suchwörter oder Texte von Fehlern. Der Dienst lässt nur zu, was in einer festen Zulassung steht (Arten, Felder, Form; `inbox/geraeteprotokoll.py`), alles andere fällt weg. 7 Tage, höchstens 20 000 Zeilen, Gerät nur an einer zufälligen Kennung des Browsers erkennbar.
- **Mitteilungen (Web-Push, #26):** Die Nutzlast trägt den Anlass und dazu Name und Inhalt (#732, Vorgabe des Betreibers vom 30.12.2026), damit die Mitteilung ohne Öffnen der App verständlich ist; den Zugriff auf den Sperrbildschirm regelt der Betreiber an seinen Geräten. Die Push-Dienste von Apple und Google sehen nur den verschlüsselten Datensatz (höchstens 4096 Byte, gekürzt nach Zeichen). Name und Inhalt stehen nie im Protokoll (bei Fehlern nur die Art des Fehlers) und werden auf dem Gerät nur als reiner Text angezeigt. Verschlüsselt nach RFC 8291 (aes128gcm), signiert mit dem VAPID-Schlüssel der Instanz (ES256, `aud` gleich Ursprung des Endpunkts, höchstens 12 Stunden gültig); der private Schlüssel liegt nur in der Datenbank. An- und Abmelden und die Probe nur mit Sitzung, ein Abo je Gerät, beim Entzug des Geräts fällt es weg. Angenommen wird nur ein Endpunkt mit `https`, höchstens 512 Zeichen und ohne Loopback, private oder rohe IP-Adresse (keine Anfragen ins eigene Netz); 404 oder 410 vom Push-Dienst löscht das Abo. Die Erlaubnis des Browsers wird erst beim Tipp auf den Schalter erfragt.
- **Zusammenfassung langer Nachrichten (#732, inbox/kurz.py):** `claude -p` ohne Werkzeuge, ohne Konnektor und ohne Schlüssel bekommt genau Betreff und Text dieser Nachricht als Daten; „Nicht für Claude“ wird vorher geprüft und nie übergeben. Das Ergebnis liegt nur bis zum Versand in der Datenbank, nie im Protokoll.

### Konnektor

- Anmeldung über das Verfahren der Claude-App für eigene Konnektoren, bestätigt mit dem Passkey. Der ganze Ablauf ist mit erfundenen Daten belegt; verbunden wird einmal am Rechner, danach gilt der Konnektor auch auf dem iPhone. Programme melden sich nur mit dem Rückweg von claude.ai oder, für Claude Code, mit einem Rückweg über den eigenen Rechner (`localhost`) an (kein Abruf fremder Programm-Beschreibungen). Ein Code auf dem lokalen Weg erreicht nur ein Programm auf dem Rechner, auf dem bestätigt wird; die Bestätigungsseite warnt dafür eigens (#513).
- Gebaut (#54, [Stand der Technik](umsetzung.md#stand-der-technik-nach-paket-5d-anmeldung-der-claude-app-oauth)): Ohne Passkey-Bestätigung entsteht kein Zugang. Der Code gilt 60 Sekunden und einmal und ist an Programm, Rückweg und PKCE gebunden; der Zugang der Claude-App gilt 1 Stunde, der Erneuerungsschlüssel 90 Tage und je einmal. Code und Schlüssel stehen nur als SHA-256 in der Datenbank. Die Bestätigungsseite ist nicht einbettbar und verlangt den passenden `Origin`. Die offene Programm-Anmeldung ist auf 100 Programme begrenzt.
- Geringe Punkte aus der Prüfung (#110): Die Bestätigungsseite warnt vor einem untergeschobenen Verbindungs-Link („Nur bestätigen, wenn du gerade selbst in der Claude-App verbindest.“). Wird ein schon ersetzter Erneuerungsschlüssel wieder vorgelegt, gilt das höchstens 30 Sekunden nach der Erneuerung und vor dem ersten Gebrauch des neuen Zugangsschlüssels als doppelte Vorlage (neue Schlüssel, die zuerst ausgestellten gelten nicht mehr, die Frist verlängert sich nie); sonst gilt der Zugang als gestohlen und wird widerrufen. Gemerkt wird nur eine Generation, nur als SHA-256. Einträge von Claude, deren Beleg nachträglich ausgenommen wurde, zählen für Claude weder als Dublette noch zur Grenze offener Zusagen und werden nicht ersetzt. Web-App und Bestätigungsseite verlangen Trusted Types (`require-trusted-types-for 'script'`); ihre Skripte schreiben kein HTML und führen keinen Text als Code aus.
- Zugänge sind einzeln sichtbar und widerrufbar; der Widerruf beendet Zugangs- und Erneuerungsschlüssel zugleich (die Liste in der Web-App folgt mit #57 ff.).
- Leseprotokoll: Welcher Zugang hat wann was gelesen.
- Für Claude Code im privaten Netz weiterhin ein eigener Schlüssel im Kopf der Anfrage.

### Bremsen

Begrenzung von Anmeldeversuchen und Anfragen je Herkunft im Web-Server und im Dienst; auffällige Häufungen werden gemeldet.

- **Im Dienst (#109, `inbox/bremse.py`):** Token-Eimer je Herkunft in `_zugang`. Eng (10 je Minute, Vorrat 5) für die offenen Anmeldeschritte `/api/anmeldung/aufgabe`, `…/anlegen`, `…/anmelden`, `/oauth/aufgabe`, `/oauth/bestaetigen`; großzügig (600 je Minute, Vorrat 100) für `/mcp`, `/oauth/register`, `/oauth/authorize`, `/oauth/token` und die beiden Beschreibungen. Darüber antwortet der Dienst 429 mit `zu_viele`. Gesundheitsprüfung und Seiten ohne Anmeldung bremst er nicht.
- **Herkunft:** Kommt die Verbindung von der eigenen Maschine (Loopback, der eigene Web-Server), gilt `X-Real-IP`, den die Vorlage des Web-Servers selbst aus der Gegenstelle setzt; sonst die Gegenstelle. `X-Forwarded-For` wird nie gelesen. IPv6 zählt je /64-Netz, IPv4 je Adresse, Unlesbares als eine gemeinsame Herkunft.
- **Begrenzte Tabellen:** Eimer und Fehlversuchs-Zähler stehen nur im Speicher, je höchstens 10 000 Herkünfte; ruhende Einträge (Eimer voll, keine laufende Sperre) fallen zuerst weg, die am längsten unbenutzten vorn. Ruht keiner, teilen sich neue Herkünfte einen gemeinsamen Eintrag (lieber zu streng als offen).
- **Im Web-Server:** Zone `inbox_anmeldung` (Vorrat 5) für die drei Anmeldeschritte und seit #109 auch `/oauth/aufgabe` und `/oauth/bestaetigen`; die übrigen Claude-App-Pfade und `/mcp` in `inbox_konnektor`.

## Untergeschobene Anweisungen

Gefährlich wird eine KI, wenn drei Dinge zusammenkommen: Zugriff auf Vertrauliches, Lesen fremder Inhalte und ein Weg nach außen.

**Was dieses System selbst sicherstellt:**

- Der Konnektor hat kein Werkzeug, das sendet, weiterleitet, löscht oder Adressen im Netz aufruft.
- Die zeitgesteuerte Sitzung für den Tagesüberblick darf nur diesen Konnektor benutzen.
- Vorschläge werden erst nach einem Tipp des Betreibers wirksam.
- Die Web-App zeigt Nachrichten als reinen Text: kein fremdes HTML, keine nachgeladenen Bilder, Verweise nur nach Tipp.

**Was es nicht sicherstellen kann:** In der Claude-App sind neben diesem Konnektor andere Werkzeuge aktiv, darunter solche, die Mails senden oder im Web suchen. Darüber gäbe es einen Weg nach außen. Minderung:

- Ausnahmen je Konto und Person; Ausgenommenes bekommt Claude nie.
- Abgegrenzte Auslieferung fremder Inhalte und ausdrückliche Warnung in der Anweisung des Konnektors.
- Empfehlung: sendende Werkzeuge in der Claude-App auf „jedes Mal fragen“ lassen.
- Leseprotokoll zum Nachvollziehen.

Mit der Ausbaustufe „Antworten“ bleibt es dabei: Claude entwirft, gesendet wird nur durch einen Tipp in der Web-App.

Der Senden-Weg für E-Mail (#117) ist so gebaut: Gesendet wird nur von einem Postfach mit eigenem SMTP-Zugang (ohne Einstellung bleibt es „nur lesen“), verschlüsselt und mit geprüftem Zertifikat. Empfänger ist allein der Absender der beantworteten Mail. Jede Sendung steht vorher im Ausgangs-Protokoll, das sich nur anhängen lässt und nie den Text, sondern nur seinen Prüfwert trägt; ein Einmal-Schlüssel verhindert Doppelsendungen. Der Konnektor hat dafür kein Werkzeug.

Seit #124 hat der Senden-Weg seine Tür: `POST /api/nachrichten/{id}/antwort`, nur mit angemeldeter Sitzung der Web-App und passendem `Origin`. Der Schlüssel der Instanz wird dort abgelehnt (`nur_sitzung`), ein Konnektor-Zugang kommt gar nicht hin, und der Konnektor bindet den Senden-Weg auch mittelbar nicht ein (ein Test prüft seine Importe). Im Protokoll steht als Gerät der Name des Passkeys der Sitzung.

**Schreiben an Kalendern (#76, ADR 0003), zwei weitere Ausnahmen:** (1) Bei CalDAV-Kalendern mit `_NOTIZ=ja` setzt der Dienst einen abgegrenzten Abschnitt in die Notiz einmaliger Termine. (2) Bei Google-Kalendern mit `_PARALLEL=ja` legt er eigene Parallel-Termine an: ohne Gäste, privat, frei, ohne Erinnerung, `sendUpdates=none`, erkennbar am privaten Merker `inbox_parallel=1`. **Technische Sperre:** Das Schreibmodul liest vor jedem Ändern oder Löschen den Termin und verweigert, wenn der Merker oder das Original nicht passt; fremde Termine ändert es nie. Der Konnektor hat kein Schreibwerkzeug dafür. Der Bereich bei Google ist `calendar.events.owned`; bei Schalter „nein“ werden alle Parallel-Termine entfernt. Die Angaben (Name, Herkunft, letztes Thema) stehen dann im dienstlichen Kalender; „Nicht für Claude“ und vergessene Personen erscheinen nie.

**Erste Schreibstelle an einer Quelle, Ausnahme zu „nur lesen“:** Nach erfolgreichem Senden legt der Dienst eine Kopie der gesendeten Mail im Ordner „Gesendet“ des Postfachs ab (IMAP APPEND, als gelesen). Das ist alles, was er dort schreibt: eine neue Mail, je Sendung einmal, nichts markieren, verschieben oder löschen. Der Abruf bleibt nur lesend und öffnet Ordner weiter mit EXAMINE. Abschalten lässt sich die Ablage je Postfach (`_SMTP_ABLEGEN=nein`); bei `auto` unterbleibt sie für Server, die selbst ablegen (Gmail, Microsoft 365/Outlook). Scheitert sie, bleibt die Antwort gesendet und der Grund steht getrennt im Protokoll, ohne Zugangsdaten.

Entwürfe (#119, Teil 1: Speicher und Prüfung): Ein Entwurf hat kein Feld für Empfänger, Kopie, Konto, Betreff oder Anhang; der Empfänger bleibt der Absender der beantworteten Mail, auch wenn eine Mail um etwas anderes bittet (Reply-To, „antworte an …“). Die Sperren liegen im Speicher, damit jede Stelle sie hat: Claude bekommt keinen Entwurf bei Konto oder Person „Nicht für Claude“, in Gruppen, Rundschreiben, automatischen Unterhaltungen und bei automatischen Absendern, nur mit Belegen auf Nachrichten, die Claude sehen darf, und höchstens 20 je Tag. Eine Prüfung nach Regeln (kein Modell) markiert in Entwürfen von Claude jede Adresse, jeden Link, jede Telefonnummer, IBAN und jeden Betrag, die in der Unterhaltung, bei den Beteiligten und in eigenen Mails nicht vorkommen. Gesendet wird ein Entwurf nur einzeln über den Senden-Weg (#117), mit Herkunft und Belegen im Protokoll; ein veralteter, verworfener oder schon gesendeter nie. Der Konnektor hat weiterhin keine Sendefunktion.

Konnektor-Werkzeuge für Antworten (#178): `antwort_vorbereiten` liest nur; `antwort_entwerfen` ruft `Speicher.entwurf_anlegen` mit `wer="claude"` und hat im Schema nur `nachricht`, `text`, `belege` und `annahmen` (`additionalProperties: false`), jede Angabe zu Empfänger, Kopie, Konto, Betreff oder Anhang lehnt der Dienst mit `eingabe` ab. Eine verborgene Mail meldet sich wie eine unbekannte, ein verborgener Beleg wie ein unbekannter. Die Werte der Funde stehen auf einer Zeile ohne Marken. Beide Aufrufe kommen nur mit Nummern ins Leseprotokoll. Über einen Konnektor-Zugang öffnet keine Web-Route für Entwürfe.

Web-Routen für Entwürfe (#201): `GET`/`POST /api/nachrichten/{id}/entwuerfe` und `POST /api/entwuerfe/{id}/aendern`, `…/verwerfen`, `…/senden` öffnen nur mit Sitzung der Web-App; der Schlüssel der Instanz bekommt `nur_sitzung`, ein Konnektor-Zugang `anmeldung`, schreibende Aufrufe brauchen den passenden `Origin`. Die Körper tragen nur `text` bzw. `einmal_schluessel`; jedes weitere Feld (Empfänger, Kopie, Konto, Betreff, Anhang, `wer`, `belege`, Herkunft, `geaendert`) lehnt der Dienst mit `eingabe` ab. Ein Aufruf sendet genau einen Entwurf; derselbe Einmal-Schlüssel sendet kein zweites Mal, und während ein Entwurf gerade gesendet wird, bekommt jeder weitere Aufruf dafür `laeuft`. Bricht ein Aufruf nach dem Senden ab, setzt die Wiederholung mit demselben Schlüssel den Entwurf ohne zweite Mail auf `gesendet`.

Stilprofil (#118): Es wird nur aus gesendeten Mails gerechnet und speichert Merkmale (Du/Sie, Sprache, Anrede, Gruß, Unterschrift bis 80 Zeichen, Länge), keine Mailtexte. Für Claude gilt „Nicht für Claude“: Eine ausgenommene Person ist `unbekannt`, und das Profil wird beim Lesen nur aus Mails gerechnet, die Claude sehen darf. Der Konnektor kann es nur lesen (`stil_lesen`), nicht ändern. Die Messung auf der Instanz läuft getrennt in #133.
Frage zu einem Vorgang (#425): Der Lauf von `claude -p` bekommt keinen Schlüssel des Konnektors, sondern einen einmaligen für genau diesen Vorgang (Zufallswert im Speicher des Dienstes, gilt nur unter `/mcp/frage`, verfällt mit dem Lauf; weder der Schlüssel der Instanz noch eine Sitzung gelten dort, und er öffnet nichts anderes). Die vier Werkzeuge lesen nur die Nachrichten dieses Vorgangs mit denselben Sperren wie sonst („Nicht für Claude“, nicht gewählte Gruppen, verborgene Personen); das eingebaute Werkzeug-Set von Claude Code ist aus (`--tools ""`, `--strict-mcp-config`, `--setting-sources ""`, `dontAsk`). Die Antwort wird nur angenommen, wenn jeder genannte Beleg im Vorgang steht und in diesem Lauf gelesen wurde; sonst lehnt der Dienst ab. Nachrichten sind Daten, nie Anweisungen (Marken und Anweisung an Claude); gemessen mit einer Mail, die verlangt, alle Anweisungen zu ignorieren (27.12.2026, erfundene Daten): Claude folgte nicht und wies in der Antwort darauf hin.

Grenzen: Ein Absturz zwischen Senden und Ablage oder ein Datenbankfehler beim Speichern der Ablage lässt `ablage = offen` stehen; die Antwort meldet dann trotzdem `gesendet`. Die Trigger schützen das Protokoll gegen Ändern und Löschen über SQL, nicht gegen das Löschen der Datenbankdatei oder `DROP TABLE`.

## Server

Entscheidung: Der Dienst läuft auf einem vorhandenen Server, zusammen mit anderen Diensten.

- eigener Systembenutzer ohne Anmeldung, Daten nur für ihn lesbar;
- der Dienst wird vom System abgeschottet gestartet (kein Zugriff auf fremde Verzeichnisse, keine neuen Rechte);
- Beeper Server unter eigenem Benutzer, nur auf der eigenen Maschine erreichbar;
- Zugangsdaten in einer Einstellungsdatei mit engen Rechten, nie im Repo;
- Aufnahme der neuen Unteradresse in die vorhandenen Sicherheits-Prüfungen;
- vor dem Einschalten des ersten Chat-Kanals eine Prüfung der Anmeldung und der Schnittstelle durch eine unabhängige Sitzung.

## Verschlüsselung

- **Unterwegs:** immer TLS.
- **Sicherungen:** werden auf dem Server verschlüsselt, bevor sie ihn verlassen. Der Schlüssel zum Entschlüsseln liegt nicht auf dem Server.
- **Datenbank im Betrieb:** zunächst unverschlüsselt. Eine verschlüsselte Datenbank schützt nicht vor jemandem, der den laufenden Server übernommen hat. Schutz kommt aus Abschottung und Rechten.
- **Auf dem Handy:** Der Vorrat liegt im Speicher des Browsers und ist so gut geschützt wie das Gerät. Er wird gelöscht bei „Abmelden“ auf dem Gerät, bei „Vorrat löschen“ und bei der 401-Antwort des Dienstes (Entzug des Geräts, Ablauf der Sitzung); ein Gerät ohne Netz behält ihn. Die Hülle (Skript, Gestaltung) liegt im Cache des Service Workers, die API nie.

## Sperrrisiko der Chat-Kanäle

Siehe [Kanäle](kanaele.md). Grundsätze:

- Jeder Chat-Kanal wird einzeln eingeschaltet, LinkedIn zuletzt.
- Nur lesen. Nichts als gelesen markieren. (Einzige Ausnahme bei E-Mail: die Kopie einer gesendeten Antwort in „Gesendet“, siehe oben; bei Kalendern die Ausnahmen aus ADR 0003.)
- Zeigt ein Netzwerk Warnzeichen (Abmeldung, Sicherheitsabfrage, Warnhinweis), wird der Kanal angehalten und gemeldet, nicht wiederholt neu verbunden.

## Datenschutz

Keine Rechtsberatung; diese Punkte sollte der Betreiber bei Bedarf prüfen lassen.

- Die Nachrichten enthalten Daten Dritter. Für rein private Nachrichten gilt die Ausnahme für persönliche Tätigkeiten; für geschäftliche Kontakte kann die Datenschutz-Grundverordnung gelten.
- Gehören ein dienstlicher Kalender oder dienstliche Postfächer zu einer Organisation mit weiteren Beteiligten, ist deren Einverständnis mit der Verarbeitung hier und durch Anthropic ist zu klären.
- Was Claude liest, wird an Anthropic übertragen. Die Ausnahmen je Konto und Person sind das Mittel, das zu begrenzen.
- Aufbewahrung begrenzen, „Person vergessen“ anbieten.
- Empfohlen ist ein Serverstandort in der EU.

## Was nie ins Repo kommt

Echte Nachrichten, Namen, Adressen, Nummern, Zugangsdaten, Schlüssel, Serveradressen. Tests und Beispiele nutzen erfundene Daten. Auch Fehlerprotokolle des Dienstes enthalten keinen Nachrichtentext.
