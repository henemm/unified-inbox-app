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
- **Gebaut (Paket 4a, #56):** Kopplungscode mit 6 Ziffern, 10 Minuten gültig, einmal verwendbar; nach 5 falschen Eingaben verfallen alle offenen Codes (Zähler dienstweit, bis zum Neustart). Aufgabe (Challenge) gilt 2 Minuten und wird nach dem ersten Gebrauch verworfen, auch bei Misserfolg. Sitzungs-Cookie `__Host-sitzung` mit `Secure`, `HttpOnly`, `SameSite=Strict`; verfällt nach 14 Tagen ohne Gebrauch, spätestens nach 90 Tagen. Schreibende Aufrufe nur mit passendem `Origin`. Code und Sitzung stehen nur als Prüfwert in der Datenbank. Alle Fehlschläge bei Anmeldung und Code lauten gleich. Entzug eines Geräts beendet seine Sitzungen sofort.
- **Grenzen:** nur ES256, kein Herstellernachweis; Bremse je Herkunft kommt mit dem Betrieb (Paket 9). Ohne `INBOX_ADRESSE` sind die Anmelde-Adressen zu.
- Die Seite verrät unangemeldet nicht, was sie ist, und ist für Suchmaschinen gesperrt.

### Konnektor

- Anmeldung über das Verfahren der Claude-App für eigene Konnektoren, bestätigt mit dem Passkey. Der ganze Ablauf ist mit erfundenen Daten belegt; verbunden wird einmal am Rechner, danach gilt der Konnektor auch auf dem iPhone. Programme melden sich nur mit dem Rückweg von claude.ai an (kein Abruf fremder Programm-Beschreibungen).
- Gebaut (#54, [Stand der Technik](umsetzung.md#stand-der-technik-nach-paket-5d-anmeldung-der-claude-app-oauth)): Ohne Passkey-Bestätigung entsteht kein Zugang. Der Code gilt 60 Sekunden und einmal und ist an Programm, Rückweg und PKCE gebunden; der Zugang der Claude-App gilt 1 Stunde, der Erneuerungsschlüssel 90 Tage und je einmal. Code und Schlüssel stehen nur als SHA-256 in der Datenbank. Die Bestätigungsseite ist nicht einbettbar und verlangt den passenden `Origin`. Die offene Programm-Anmeldung ist auf 100 Programme begrenzt.
- Zugänge sind einzeln sichtbar und widerrufbar; der Widerruf beendet Zugangs- und Erneuerungsschlüssel zugleich (die Liste in der Web-App folgt mit #57 ff.).
- Leseprotokoll: Welcher Zugang hat wann was gelesen.
- Für Claude Code im privaten Netz weiterhin ein eigener Schlüssel im Kopf der Anfrage.

### Bremsen

Begrenzung von Anmeldeversuchen und Anfragen je Herkunft im Web-Server und im Dienst; auffällige Häufungen werden gemeldet.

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
- Nur lesen. Nichts als gelesen markieren.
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
