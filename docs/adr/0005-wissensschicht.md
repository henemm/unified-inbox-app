# 0005 Wissensschicht in der Datenbank

Stand: 26.12.2026, aus Bauschritt 6 von #287 (#295, gebaut in #306 bis #310, #315, #321; Doku mit #311). Grundlage sind die Messung im Konzept (`docs/specs/feature/claude-beim-eingang.md`, Abschnitt „Ablage: Datenbank oder Markdown“) und `0004-assistenz-mit-sprachmodell.md`. Dieser Eintrag lässt sich unabhängig von 0004 ändern.

## Entscheidung

Was Claude über Nachrichten, Personen und Vorgänge weiß, liegt **in der Datenbank des Dienstes**, nicht in einem Ordner mit Dateien. Es besteht aus drei Dingen, jedes mit Verweis aufs Original:

1. **Extrakt je Nachricht:** ein bis zwei Sätze, dazu Person und Vorgang. Der Beleg ist die Nachricht selbst.
2. **Akte je Person und je Vorgang:** ein Text in Markdown (Stand, Offenes, Zusagen, Zeitleiste). Jede Aussage nennt die Nachrichten, auf die sie sich stützt; die Nummern stehen im Text und in einer Verweistabelle (Akte → Nachricht).
3. **Fassungen:** Eine Akte wird nie überschrieben, sondern ersetzt; die frühere Fassung bleibt lesbar (wie bei den Bewertungen aus 0004, Stand `ersetzt`).

Geschrieben wird nur über enge Werkzeuge des Konnektors (Extrakt schreiben, Akte schreiben; Akten auflisten, suchen, lesen). Der Dienst prüft beim Schreiben: Jede Nummer ist eine Nachricht, die Claude sehen darf, sonst `beleg_unbekannt`; ohne Beleg `beleg_fehlt`; Längen sind begrenzt. Fremder Text (Extrakte, Akten) kommt beim Lesen zwischen den festen Marken des Konnektors und ist wie jede Nachricht Daten, nie Anweisung. Der Anlagezeitpunkt von Akten und Vorgängen wird mitgeliefert, damit Claude „neu“ von „alt“ unterscheiden kann.

## Vorgänge

Vorgänge (Themen über mehrere Unterhaltungen und Kanäle) legt Claude selbst an (0004, Grundsatz 9). Gemessen legte Claude zu schnell neue an (11 bis 13 statt 6). Deshalb gilt: **Ein neuer Vorgang entsteht erst, wenn er sich auf mindestens zwei verschiedene Nachrichten stützt oder mit ausdrücklichem Anlass** (ein kurzer Text, warum schon eine Nachricht reicht); sonst lehnt der Dienst ab. Umbenennen, Zusammenlegen und Lösen bleibt dem Betreiber vorbehalten (Seite Vorgänge, #296).

## „Nicht für Claude“ gilt rückwirkend

Wird ein Konto, eine Person oder eine Unterhaltung nachträglich ausgenommen, finden sich über die Verweistabelle alle Extrakte und Akten, die sich darauf stützen. Sie sind für Claude sofort unsichtbar und stehen zum **Neuschreiben ohne die ausgenommenen Belege** an (der Eingangslauf erledigt das, oder die Akte wird geleert). Der Betreiber sieht sie weiter. Das Gleiche gilt für Belege, die gelöscht werden.

## Alternative, die verworfen wurde

**Markdown-Ordner** (eine Datei je Person und Vorgang, von Claude frei beschrieben). Gemessen gleiche Güte, aber der doppelte Verbrauch je Lauf (55.541 gegen 29.573 Token), Belege erst nachträglich prüfbar, Listen („Am Zug: du“ über alle Vorgänge) müssten aus Text zerlegt werden, Umbenennen und Zusammenlegen schreiben Verweise in allen Dateien um, und ein freier Schreibzugriff ließe eingeschleusten Text im nächsten Lauf als Akte wiederkehren. **Sie würde gewählt**, wenn der Betreiber die Akten selbst als Dateien lesen oder bearbeiten will oder Claude-Code-Sitzungen am Server frei darin suchen sollen; dann kippt Grundsatz 7 aus 0001 (eine Stelle für den Zustand) für die Wissensschicht, und die Datenbank spiegelt nur noch. Eine nur lesende Spiegelung der Akten als Dateien bleibt jederzeit nachrüstbar.

## Folgen

- Gebaut sind die Schema-Stufen 38 bis 43 (Extrakte und Vorgänge, Akten und Verweise, Akten bei Zusammenführung, gelöschte Belege, Feld `hinweis` der Bewertung); siehe `docs/datenmodell.md`.
- Der Konnektor hat fünf neue Werkzeuge (`akten_liste`, `akten_suchen`, `akte_lesen`, `extrakt_schreiben`, `akte_schreiben`) und `vorgang_anlegen` (`docs/konnektor.md`). `akte_leeren` gibt es nur im Speicher: Der Eingangslauf leert eine Akte selbst, wenn sie ohne die ausgenommenen Belege nicht neu zu schreiben ist.
- Der Eingangslauf (0004) pflegt die Wissensschicht mit (Extrakt je neuer eingehender Nachricht, Akte nur bei Änderung, neuer Vorgang nur nach der Regel oben); ein Pflegelauf schreibt Akten und Extrakte neu, die auf Ausgenommenes oder Gelöschtes zurückgehen.
- Der Dienst liefert Marke „Vorgang“ und Auszüge (✦) an die Web-App (#310). Die Seiten Vorgänge und Person-Akte folgen in #296.
- Gelöschte Belege wirken wie Ausnahmen: Akte oder Vorgang werden für Claude unsichtbar und stehen zum Neuschreiben an (Stufen 41 und 43).
