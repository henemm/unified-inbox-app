# Produktbild

## Wozu

Nachrichten kommen heute über sechs Wege: E-Mail (mehrere Konten), WhatsApp, Signal, iMessage und LinkedIn. Jeder Weg hat seine eigene App und sein eigenes Gedächtnis. Drei Dinge gehen dabei verloren:

- **Der Überblick:** Was ist heute wesentlich, wer wartet auf eine Antwort, was habe ich zugesagt? Er steht als kurze Karte oben in der Inbox; eine Seite „Today“ gibt es nicht.
- **Der Zusammenhang:** Dieselbe Person schreibt per Mail, WhatsApp und LinkedIn. Die Geschichte mit ihr liegt in drei Apps.
- **Die Herkunft von Terminen:** Im Kalender steht ein Termin. Woher kommt er, wer hat ihn vorgeschlagen, was wurde dazu besprochen?

## Für wen

Für genau eine Person: den Betreiber. Kein Mehrbenutzer-Betrieb, kein Produkt für andere. Daraus folgt vieles (einfacher Zugang, keine Rollen, Sperrrisiko trägt nur er selbst).

## Leitbild: Assistenz mit Sprachmodell

Produktentscheidung des Betreibers vom 26.12.2026 (#287, #282): „Ich möchte eine Software, die wirklich als Assistenz arbeitet und Antworten bewertet, inhaltlich zusammenfasst und mich unterstützt. Daher noch einmal, nutze das LLM.“

Daraus folgt:

- **Sprachmodell zuerst.** Claude liest jede neue Nachricht kurz nach dem Eingang, fasst sie in einem Satz zusammen, bewertet sie (wartet auf dich, Antwort auf deine Nachricht, zur Kenntnis, Rundschreiben, Meldung), zieht die Kernpunkte heraus (Frage oder Bitte an den Betreiber, Frist, Termin, Zusage, Anhang) und verknüpft sie mit Person und Vorgang.
- **Antworten werden grundsätzlich bewertet.** Kommt eine Antwort auf eine Nachricht des Betreibers, sagt Claude, ob sie seine Frage beantwortet, ob sie zusagt, absagt oder zurückfragt, was offen ist, wer am Zug ist und was der nächste Schritt wäre, und bietet passende Unterstützung bis zum Antwortentwurf an. Eine Abwesenheitsnotiz ist nur ein Fall davon.
- **Feste Regeln sind Absicherung, keine Hürde.** Sie bleiben für exakte Tatsachen (Kopfzeilen, Listen-Kennzeichen, Richtung, Zeiten) und als Rückfall, wenn Claude ausfällt. Claude muss die Regeln nicht erst schlagen, um sichtbar zu werden; gemessen wird weiter, um Fehler zu finden.
- **Gleich bleiben:** Kein Wert der KI ohne Beleg, Inhalte von Nachrichten sind Daten und nie Anweisungen, Claude löst keine Handlung aus und sendet nichts; der Betreiber entscheidet mit einem Tipp.

## Was es kann

### 1. Ein Eingang für alles

- Alle Nachrichten aller Kanäle in einer Liste, neueste zuerst, als Unterhaltungen gebündelt. Aus Gruppen-Chats nur die Gruppen, die der Betreiber ausgewählt hat.
- Filter: Kanal, Person, Zeitraum, „nur Persönliches“ (ohne Rundschreiben und automatische Mails), „wartet auf mich“.
- Volltextsuche über alles.
- Der Kanal bleibt sichtbar: Jede Nachricht zeigt, woher sie kommt, und führt mit einem Tipp in die Original-App.

### 2. Mini-CRM

- **Personen entstehen von selbst** aus Absendern und Empfängern.
- Eine Person bündelt ihre **Kennungen**: Mailadressen, Telefonnummern, Profile je Netzwerk.
- Sichere Zuordnungen (gleiche Adresse, gleiche Nummer) macht der Dienst selbst. Unsichere werden vorgeschlagen und vom Betreiber bestätigt oder verworfen.
- **Kontakt-Geschichte** je Person: erster und letzter Kontakt, Kanäle, alle Unterhaltungen in einer Zeitleiste.
- **Notizen** je Person (frei) und **Merkmale**, die sich im Gebrauch ergeben (etwa „Gründerin“, „Investor“, „Familie“). Kein fester Katalog.
- **Offenes** je Person: wartet auf meine Antwort, ich warte auf ihre Antwort, Zusagen in beide Richtungen.

### 3. Termine mit Herkunft

- Beide Kalender (privat und dienstlich) werden mitgelesen, nur lesend.
- Zu jedem Termin zeigt das Programm:
  - **Woher er kommt:** die Einladung oder die Nachricht, in der er verabredet wurde, als Beleg zum Antippen.
  - **Wer dabei ist** und ob es zu jeder Person schon Kontakt gab: seit wann, über welche Kanäle, zuletzt wann und worüber.
  - **Was offen ist:** unbeantwortete Nachrichten und Zusagen rund um den Termin.
- Herkunft hat drei Stufen: **sicher** (Einladung gehört nachweislich zum Termin), **vermutet** (von Claude mit Beleg vorgeschlagen), **bestätigt** (vom Betreiber abgenickt). Ohne Fund steht ehrlich „Herkunft unbekannt“.

### 4. Tagesüberblick

- Oben in der Inbox steht „Heute dran“ (#576): höchstens drei Zeilen, berechnet bei jedem Laden aus Fristen, Zusagen mit Datum und dem nächsten Termin von heute; die Zahl im Kopf nennt alle, der Rest klappt auf. Ohne Anlass gibt es keine Karte. Die zwei Sätze „Überblick von heute früh“ entfallen (Entscheidung des Betreibers, 28.12.2026).
- Jede Zeile führt zum Beleg. Nichts ohne Quelle.
- Mitteilungen aufs Handy, jedes Ereignis sofort (Wahl B, #523): neue Nachricht von einer Person, wichtige Nachricht (von Claude eingestuft oder von Personen mit „Sofort melden“), ein Vorgang wartet auf dich, Nachfassen fällig, jeder Termin 30 Minuten vorher, Überblick fertig, eine Quelle fällt länger als 30 Minuten aus. Je Anlass ein Schalter unter Setup › Mitteilungen, eingeschaltet wird nur dort. Ruhezeiten regelt das Gerät (iPhone: Fokus), nicht die Inbox. Mitteilungen zeigen, wer etwas will und was (#732); ein Tipp öffnet die Unterhaltung, den Vorgang oder den Termin. Was auf dem Sperrbildschirm steht, stellt man am Gerät ein.

### 5. Im Gespräch mit Claude

- „Was ist seit gestern Abend Wichtiges gekommen?“
- „Hatte ich mit der Person aus dem Termin am Donnerstag schon Kontakt?“
- „Wem schulde ich noch eine Antwort?“
- „Fass mir den Austausch mit dieser Firma im letzten halben Jahr zusammen.“
- Claude schreibt Einordnungen und Notizen zurück, sodass sie in der Web-App sichtbar sind.

### 6. Später: Antworten

Erst nur lesen. Antworten kommt als eigene Ausbaustufe: Claude oder der Betreiber entwirft, **gesendet wird nur nach einem Tipp in der Web-App**, je Kanal einzeln freigeschaltet, zuerst E-Mail.

## Was „wesentlich“ heißt

Seit dem Leitbild vom 26.12.2026 entscheidet zuerst Claude, die Regeln sichern ab:

1. **Einschätzung von Claude** für jede neue Nachricht: worum es geht, ob jemand auf den Betreiber wartet, ob eine Antwort seine Frage beantwortet, wer am Zug ist, wie wichtig es ist. Immer mit Beleg und immer als Einschätzung erkennbar, vom Betreiber mit einem Tipp änderbar.
2. **Feste Regeln des Dienstes** für das, was exakt feststeht (Rundschreiben an Listen-Kennzeichen, automatische Absender, Richtung, „letzte Nachricht kommt von der anderen Seite“), und als Rückfall: Fällt Claude aus, zeigt die Inbox die Fassung aus den Regeln und sagt das dazu.

## Bewusst nicht

- Kein Ersatz für die Original-Apps: geschrieben wird dort (bis zur Ausbaustufe „Antworten“).
- Kein Verändern an den Quellen: nichts wird als gelesen markiert, verschoben oder gelöscht.
- Kein Team-CRM, keine Verkaufs-Pipeline, keine Massen-Nachrichten.
- Keine automatischen Antworten, nie.
- Kein Produkt für Dritte: Das Sperrrisiko der Chat-Kanäle wäre für fremde Konten nicht vertretbar.

## Woran man merkt, dass es gelungen ist

- Morgens reicht ein Blick auf eine Seite statt sechs Apps.
- Vor einem Termin ist in zehn Sekunden klar, woher er kommt und was mit der Person bisher war.
- Keine Nachricht einer wichtigen Person bleibt länger als gewollt unbeantwortet.
- Fällt eine Quelle aus, steht das sichtbar da, statt dass still Nachrichten fehlen.
- Die Web-App verhält sich bei der Verbindung wie die erprobten Web-Apps des Betreibers (Kotoba, Gregor): Ohne Netz zeigt sie den Vorrat und prüft im Hintergrund, ob der Dienst wieder antwortet; ist er da, geht es ohne Neuladen weiter (#435, Einzelheiten in [Web-App](web-app.md#ohne-netz)).
