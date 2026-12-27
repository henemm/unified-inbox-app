# Messung der Zuordnung (#418), 27.12.2026

Bestand: erfundener Korpus aus #287 (`docs/artifacts/claude-beim-eingang/korpus.json`). Je Thema liegt ein Vorgang mit der ersten Unterhaltung samt kurzer Akte; neu sind 26 Unterhaltungen der sechs Themen (Wahrheit: Feld „thema“) und 4 ähnlich klingende ohne Thema (müssen leer bleiben). Aufruf: `python tests/messlauf_zuordnung.py regel regel-locker heute neu`. Claude: `claude -p`, Abo, wie im Alltag (je Unterhaltung ein Lauf).

| Spalte | richtig | falsch zugeordnet | verpasst | zu Recht leer | Nordlicht (von 5) | Umzug (von 5) |
|---|---|---|---|---|---|---|
| Regel (gleiche Person + Bezug auf Betreff/Anhang) | 0 | 0 | 26 | 4 | 1 | 1 |
| Regel locker (nur zum Vergleich, nicht im Dienst: gemeinsames Wort) | 2 | 0 | 24 | 4 | 3 | 1 |
| Heute (Eingangslauf ohne Zuordnung) | 6 | 0 | 20 | 4 | 4 | 2 |
| Neu, Lauf A (Zuordnung, Hinweise, Regelvorschläge) | 19 | 0 | 7 | 4 | 5 | 5 |
| Neu, Lauf B | 20 | 0 | 6 | 4 | 5 | 4 |

Befund: Die Regel ist ohne Fehlgriff, aber fast blind: Folgenachrichten haben meist einen anderen Betreff und keinen gleichen Anhang (Nordlicht: Vertrag, Grundriss, LinkedIn-Antwort; Umzug: WhatsApp, Signal). „Ohne Modell geht es nicht, weil“ die Regel bei 26 Unterhaltungen 0 trifft. Claude trifft 19 bis 20 ohne einen falschen Treffer. Die Regel bleibt als Vorschlag in `bewertung_lesen` und als Nulllinie. Nicht gefunden wurden vor allem Rundschreiben- und Gruppenfälle (Kita-Eltern, Familie) und die Zustellfehler-Mail des Umzugs in Lauf B. Kosten je Lauf etwa 1,9 USD für 26 Unterhaltungen (Abo). Davor (ohne die Liste der noch nicht zugeordneten Nachrichten und der offenen Vorgänge in `bewertung_lesen`) trafen 0 bis 3 von 26.
