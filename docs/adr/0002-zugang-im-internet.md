# 0002 Zugang im offenen Internet und weitere Entscheidungen

Stand: 23.12.2026. Entscheidungen des Betreibers im Gespräch. Dieser Eintrag **ersetzt Grundsatz 6** aus `0001-kern.md` und **schränkt Grundsatz 5 ein**.

## Entschieden

| Thema | Entscheidung | Empfohlen war |
|---|---|---|
| Konnektor für die Claude-App | im offenen Internet, lesen und einordnen | zunächst nur privates Netz |
| Web-App | im offenen Internet | nur privates Netz |
| Server | bleibt auf dem vorhandenen Server | eigener kleiner Server |
| LinkedIn | voll über Beeper | zuerst nur Benachrichtigungs-Mails |
| Gruppen-Chats | nur ausgewählte Gruppen werden eingelesen | einlesen und ausblenden |
| Ohne Netz auf dem Handy | die letzten 30 Tage | wenig |
| Löschen an der Quelle | wird nicht nachvollzogen | so empfohlen |
| Ausnahmen für Claude | je Konto und je Person | so empfohlen |
| Postfächer | alle, Rückblick 24 Monate | 24 Monate |
| Kalender | ein privater (iCloud) und ein dienstlicher (Google); alle Termine werden verknüpft | – |
| iMessage | über den iMac | – |

## Neuer Grundsatz 6: Im Internet erreichbar, aber nur mit starker Anmeldung

Web-App und Konnektor sind aus dem Internet erreichbar. Dafür gilt:

- **Web-App:** Anmeldung ausschließlich mit Passkey. Kein Passwort, kein geheimer Link. Das erste Gerät wird über einen kurzlebigen Code gekoppelt, den nur der Server ausgibt.
- **Konnektor:** Anmeldung über das Verfahren, das die Claude-App für eigene Konnektoren vorsieht (OAuth), bestätigt mit demselben Passkey. Zugänge sind einzeln widerrufbar.
- **Alles andere bleibt zu:** Beeper Server, Datenbank, die Annahme für iMessage und die Verwaltung sind nur auf dem Server selbst oder im privaten Netz erreichbar.
- **Bremsen** gegen Ausprobieren von Anmeldungen, strenge Köpfe, eigene Unteradresse.

## Einschränkung von Grundsatz 5

Der Konnektor selbst kann weiterhin nichts senden, löschen oder im Netz aufrufen, und die morgendliche Sitzung benutzt nur ihn.

**Neu und ungelöst:** In der Claude-App sind neben diesem Konnektor andere Werkzeuge aktiv (etwa Mail-Versand, Web-Suche, weitere Konnektoren). Liest Claude dort eine Nachricht mit untergeschobenen Anweisungen, könnte es über ein **anderes** Werkzeug Inhalte nach außen tragen. Das kann dieses System nicht verhindern. Was es mindert:

- Ausnahmen je Konto und Person: Ausgenommenes bekommt Claude nie.
- Fremde Inhalte werden deutlich abgegrenzt geliefert; die Anweisung des Konnektors warnt ausdrücklich.
- Empfehlung an den Betreiber: Werkzeuge, die senden oder veröffentlichen, in der Claude-App auf „jedes Mal fragen“ lassen und Freigaben in Gesprächen über Nachrichten genau lesen.
- Der Konnektor führt ein Protokoll, was wann gelesen wurde.

## Folgen

### Für die Sicherheit

Die Kombination „im Internet erreichbar“ und „Server mit anderen öffentlichen Diensten“ ist die riskanteste der möglichen Varianten. Sie wird getragen durch: Passkeys, Abschottung des Dienstes auf dem Server, enge Rechte, Bremsen, die vorhandenen Sicherheits-Prüfungen des Servers und verschlüsselte Sicherungen. Einzelheiten in `docs/sicherheit.md`.

### Für die Kanäle

- **LinkedIn** (am 23.12.2026 geändert, siehe #25: amtliche Schnittstelle zuerst, Beeper zurückgestellt) wird wie WhatsApp und Signal über Beeper angebunden, weiterhin als letzter Kanal und erst nach einer ruhigen Zeit mit den anderen.
- **Gruppen:** Der Abruf sieht die Liste der Gruppen, speichert aber Nachrichten nur aus Gruppen, die in der Web-App ausgewählt wurden. Neue Gruppen erscheinen als „noch nicht entschieden“.

### Für das Datenmodell

- Unterhaltung: Kennzeichen „Gruppe ausgewählt“.
- Konto und Person: Kennzeichen „nicht für Claude“. Der Konnektor liefert solche Nachrichten, Personen und Termine nicht aus, auch nicht in Suche und Zählungen.
- Passkeys, Sitzungen und Konnektor-Zugänge als eigene Tabellen; Leseprotokoll des Konnektors.

### Für die Arbeitspakete

- **Erkundung:** zusätzlich Passkey-Anmeldung mit den vorhandenen Mitteln, Anmeldung eines eigenen Konnektors in der Claude-App, Kalender-Zugang zum dienstlichen Google-Konto (Freigabe durch das Konto nötig) und iCloud.
- **Web-App:** Passkey-Anmeldung statt Kopplung im privaten Netz; Vorrat für 30 Tage in der Datenbank des Browsers.
- **Konnektor:** OAuth-Anmeldung, Ausnahmen, Leseprotokoll.
- **Betrieb:** öffentliche Unteradresse über den vorhandenen Web-Server, Bremsen, Aufnahme in die Sicherheits-Prüfungen.
- **LinkedIn:** kein Entscheidungsvorbehalt mehr.

## Weiter offen

- **Name:** „Unified Inbox“ bleibt Arbeitstitel.
- **Liste der Postfächer:** „alle“; die einzelnen Konten werden bei der Einrichtung erfasst und stehen nur in den Einstellungen der Instanz.
