# 0004 Assistenz mit Sprachmodell

Stand: 26.12.2026, Vorschlag aus dem Konzept #287 (`docs/specs/feature/claude-beim-eingang.md`). Grundlage ist die Produktentscheidung des Betreibers vom selben Tag (`docs/produkt.md`, „Leitbild“). Gilt, sobald der Betreiber das Konzept freigibt.

Dieser Eintrag **ersetzt Grundsatz 3** aus `0001-kern.md` („Keine KI im Dienst“), **bestätigt Grundsatz 4 und 5** und **ändert eine Entscheidung aus #271** (Schalter „Claude erscheint nur, wenn besser“).

## Anlass

Der Betreiber sieht in der Inbox lange Rohtexte und wenig Mehrwert. Er will eine Assistenz, die jede Nachricht versteht, Antworten auf seine Nachrichten bewertet und ihn unterstützt. Bisher galt: Der Dienst ist ohne Sprachmodell vollständig, Claude ist eine Verbesserung obendrauf, die erst erscheint, wenn sie feste Regeln nachweislich schlägt. Damit kam Claude im Alltag praktisch nicht vor.

## Neuer Grundsatz 3: Sprachmodell zuerst, Regeln als Absicherung

1. **Claude bewertet jede neue Nachricht kurz nach dem Eingang:** Kurzfassung in einem Satz, Einschätzung, Kernpunkte (Frage oder Bitte, Frist, Termin, Zusage, Anhang), bei Antworten auf den Betreiber die Bewertung der Antwort (beantwortet, Reaktion, wer am Zug ist, nächster Schritt), Person und Vorgang.
2. **Der Lauf ist ein eigener Prozess, nicht der Dienst.** Der Dienst stellt neue Unterhaltungen in eine Warteschlange; ein Eingangslauf startet je Unterhaltung `claude -p` über das Abo (nie die Messages API) unter dem Dienstbenutzer, wie heute die Morgen-Sitzung. Der Dienst selbst lädt kein Modell und wartet auf keins; fällt Claude aus, läuft alles andere weiter.
3. **Feste Regeln bleiben für exakte Tatsachen** (Listen-Kennzeichen, automatische Absender, Richtung, Zeiten, Kennungen) und **als Rückfall**: Hat eine Unterhaltung (noch) keine Bewertung von Claude, zeigt die Inbox die Fassung aus den Regeln und sagt das dazu. Claude muss die Regeln nicht schlagen, um sichtbar zu werden.
4. **Gemessen wird weiter**, aber als Qualitätsbeobachtung: Anteil „Stimmt nicht“ je Merkmal, Verbrauch je Woche, Ausfälle. Fällt ein Merkmal von Claude im Betrieb unter eine vereinbarte Schwelle, wird es auf die Regel zurückgestellt; das ist die Ausnahme, nicht die Eintrittsbedingung.

*Warum:* Was der Betreiber braucht (Verstehen, Bewerten, Zusammenhang), können Regeln nicht leisten; das zeigt die Messung mit erfundener Post im Konzept (Regel-Spalte). Die Prozess-Trennung erhält, was an Grundsatz 3 richtig war: Der Dienst bleibt prüfbar und arbeitet auch ohne Modell.

## Was bleibt

- **Grundsatz 4, kein Wert der KI ohne Beleg:** Jede Bewertung, jeder Extrakt und jeder Satz in einer Akte nennt die Nachrichten, auf die er sich stützt. Der Dienst prüft die Belege (gibt es die Nachricht, darf Claude sie sehen) und lehnt sonst ab. Alles von Claude ist als Einschätzung erkennbar und mit „Stimmt nicht“ korrigierbar; die Korrektur des Betreibers gilt.
- **Grundsatz 5, kein Weg nach außen:** Der Eingangslauf bekommt nur die Werkzeuge, die er für seine Aufgabe braucht, kein Terminal, kein Netz, keine anderen Konnektoren; er kann nichts senden, löschen oder an einer Quelle ändern und keinen Handgriff auslösen. Inhalte von Nachrichten sind Daten, nie Anweisungen.
- **Grundsatz 9, Vorschläge werden nicht von selbst wirksam:** Personen zusammenführen, Herkunft von Terminen, neue Regeln: weiter nur nach Tipp. Neu: Vorgänge (Themen) legt Claude selbst an und ordnet zu, weil sie nur Ordnung und keine Wirkung haben; der Betreiber kann umbenennen, zusammenlegen, lösen.
- **Ausnahmen „Nicht für Claude“** gelten auch für den Eingangslauf: Ausgenommenes wird nicht bewertet, und was später ausgenommen wird, verschwindet aus dem, was Claude dazu geschrieben hat.

## Was sich an früheren Entscheidungen ändert

| Entscheidung | bisher | neu |
|---|---|---|
| 0001 Grundsatz 3 | Keine KI im Dienst; der Überblick muss ohne KI brauchbar sein | Sprachmodell zuerst in eigenem Prozess; ohne KI Notbetrieb aus Regeln |
| #271 Schalter | Vorschläge von Claude erscheinen nur, wenn sie mehr Korrekturen ersparen als die Regeln und nichts fälschlich wegräumen | Vorschläge von Claude erscheinen immer neben denen der Regeln; zurückgehalten nur, wenn die Messung zeigt, dass sie etwas fälschlich weggeräumt hätten (die Sicherheitsbedingung bleibt, die Hürde „mehr als die Regeln“ fällt) |
| #175 Kurzfassung | Regel-Fassung, Claude obendrauf, wenn vorhanden | Claude-Fassung ist der Normalfall, die Regel-Fassung der Rückfall |
| #282 Automatische Antworten | Konzept mit festen Regeln, ohne Modell | verworfen; geht in #287 auf: Claude bewertet jede Antwort, eine Abwesenheitsnotiz ist ein Fall davon. Die Kopfzeilen-Erkennung aus #282 bleibt als exakte Tatsache, die Claude mitgegeben wird |
| #24/#235 Morgen-Sitzung | einziger regelmäßiger Claude-Lauf | bleibt für den Tagesüberblick; der Überblick stützt sich künftig auf die Bewertungen des Eingangslaufs statt alles neu zu lesen |

## Ablage des Wissens

Siehe Konzept, Abschnitt „Ablage: Datenbank oder Markdown“. Die dort getroffene Wahl wird mit Bauschritt 6 als eigener Eintrag (0005) festgehalten, damit sie unabhängig von diesem Grundsatz geändert werden kann.

## Was das kostet und was es riskiert

- **Verbrauch:** gemessen im Konzept (Abschnitt „Verbrauch“), an einem erfundenen Tag mit rund dem Zwölffachen der heutigen echten Menge (130 eingehende Nachrichten gegen rund 11 am Tag): je Unterhaltung ein Lauf mit Akten rund 30.000 Token, hochgerechnet mit dreifachem Puffer rund 4 Millionen Token in der Woche; der ganze Messlauf mit mehr als einer Woche dieser Menge bewegte die Wochenauslastung des Abos um einen Prozentpunkt.
- **Datenschutz:** Jede Nachricht, die Claude sehen darf, geht an Anthropic, nicht mehr nur die, nach denen der Betreiber fragt. Die Ausnahmen je Konto und Person sind die Grenze.
- **Fehlurteile:** Claude kann sich irren oder von einer Nachricht verleitet werden. Gegenmittel: Beleg-Pflicht, Kennzeichnung, „Stimmt nicht“, keine Handlung ohne Tipp, Fassungen jeder Akte.

## Alternative, die verworfen wurde

**Bewertung nur morgens im Stapel** (Morgen-Sitzung bewertet alles seit gestern): billiger je Nachricht und ohne neuen Lauf, aber was mittags kommt, steht bis zum nächsten Morgen als Rohtext da. Das widerspricht dem Wunsch „bei jedem Eingang“. Sie bleibt der Rückfall, wenn das Kontingent knapp wird (siehe Konzept, Takt).
