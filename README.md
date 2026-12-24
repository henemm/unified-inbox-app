# Unified Inbox (Arbeitstitel)

Alle Eingangskanäle an einem Ort: E-Mail (Google, iCloud, IMAP), WhatsApp, Signal, iMessage und LinkedIn. Dazu ein Mini-CRM, das aus den Nachrichten selbst entsteht, eine Web-App fürs Handy (PWA) und ein Konnektor, über den Claude mitliest, einordnet und den Überblick hält.

**Stand:** Das Grundgerüst steht (23.12.2026): Dienst, Datenbank, erste Handlungen und ein erfundener Beispielmonat. Der erste Kanal ist gebaut: E-Mail über IMAP, nur lesend, getestet gegen ein nachgestelltes Postfach. Echte Postfächer werden erst am Server eingerichtet; Stand und Reihenfolge stehen in der [Umsetzung](docs/umsetzung.md).

## Die Idee in fünf Sätzen

1. Ein Dienst auf dem eigenen Server holt die Nachrichten aller Kanäle ab (aus Gruppen-Chats nur die ausgewählten Gruppen) und legt sie einheitlich in einer Datenbank ab.
2. Aus Absendern und Empfängern entstehen Personen; eine Person bündelt alle ihre Nummern, Adressen und Profile.
3. Termine aus dem Kalender werden mit Nachrichten und Personen verknüpft: Woher kommt der Termin, hatte ich mit der Person schon Kontakt?
4. Die Web-App zeigt Eingang, Personen, Termine und einen Tagesüberblick, auch unterwegs.
5. Auf dem Server läuft keine KI. Claude arbeitet über den Konnektor: lesen, einordnen, zusammenfassen, immer mit Beleg. Über diesen Konnektor kann Claude nichts senden.

## Dokumente

| Dokument | Inhalt |
|---|---|
| [Produktbild](docs/produkt.md) | Was das Programm kann, für wen, was bewusst nicht |
| [Architektur](docs/architektur.md) | Aufbau, Bausteine, technische Grundentscheidungen |
| [Datenmodell](docs/datenmodell.md) | Nachrichten, Unterhaltungen, Personen, Termine, Herkunft |
| [Kanäle](docs/kanaele.md) | Wie jeder Kanal angebunden wird, mit Risiken |
| [Konnektor und Claude](docs/konnektor.md) | Werkzeuge, Belegpflicht, Morgenüberblick |
| [Web-App](docs/web-app.md) | Seiten, Bedienung, ohne Netz, Mitteilungen |
| [Sicherheit und Datenschutz](docs/sicherheit.md) | Zugang, Schutz vor untergeschobenen Anweisungen, Sperrrisiko |
| [Betrieb](docs/betrieb.md) | Server, Mac zu Hause, Sicherung, Überwachung |
| [Umsetzung](docs/umsetzung.md) | Arbeitspakete und Reihenfolge |
| [Entscheidungen](docs/offene-entscheidungen.md) | Was der Betreiber entschieden hat und was noch offen ist |
| [Kern-Entscheidungen](docs/adr/0001-kern.md) | Die Grundsätze, an denen alles hängt |
| [Zugang im Internet](docs/adr/0002-zugang-im-internet.md) | Entscheidungen vom 23.12.2026; ersetzt Grundsatz 6 und schränkt Grundsatz 5 ein |

## Aufbau

Ein Python-Dienst mit SQLite, ein Konnektor von Hand, eine Web-App ohne Bauschritt, ein Textkatalog, Mitteilungen und Sicherung. Einzelheiten stehen in der [Architektur](docs/architektur.md).

## Lizenz und Daten

Copyright HENEMM GmbH. Lizenz: GNU Affero General Public License, Version 3 ([LICENSE](LICENSE)).

Alle Beispieldaten sind erfunden.

## Aufgabennummern

Nummern bis #93, die am 24.12.2026 oder früher in Texten, Kommentaren und Tests standen, gehören zum nicht öffentlichen Vorgänger dieses Projekts. Wo eine alte Aufgabe hier weitergeführt wird, nennt die neue Aufgabe die alte Nummer („früher #…“).
