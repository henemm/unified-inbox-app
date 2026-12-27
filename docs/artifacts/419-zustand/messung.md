# Messung „wer ist am Zug“ (#419), 27.12.2026

Bestand: zwölf erfundene Mail-Fäden (`tests/messlauf_zustand.py`), je ein Vorgang; die letzte eingehende Nachricht ist neu, bei zwei Fäden hat der Betreiber danach schon geantwortet. Wahrheit von Hand nach dem Sinn der Nachrichten. Aufruf: `python tests/messlauf_zustand.py regel claude`. Claude: `claude -p`, Abo, im Eingangslauf mit `vorgang_zustand_setzen` und `vorgang_erledigt_fragen`.

| Spalte | wer am Zug richtig (von 10) | „Erledigt?“ richtig gefragt (von 2) | unnötig gefragt |
|---|---|---|---|
| Regel (letzte Nachricht vom Betreiber → andere sind dran; Nulllinie) | 6 | 0 | 0 |
| Claude | 10 | 2 | 0 |

Befund: Die Regel kennt nur die Richtung der letzten Nachricht. Sie trifft, wo der Betreiber zuletzt geschrieben hat oder eine Frage an ihn kommt, und verfehlt Zusagen („ich schicke es bis Freitag“, „mein Kollege meldet sich“), Urlaub („bis 20. Januar“) und Abschlüsse. „Ohne Modell geht es nicht, weil“ die Regel diese vier von zehn Fäden nicht erkennt; Claude erkennt sie ohne falschen Treffer. Die Regel bleibt als Absicherung, solange Claude nichts gesetzt hat, und als Nulllinie. Claude hat „erledigt“ nie gesetzt (es gibt dafür kein Werkzeug), nur die Frage abgelegt. Kosten des Claude-Laufs etwa 0,76 USD für zwölf Fäden. Zwei frühere Läufe zeigten 7 von 10; der Grund war der Messaufbau, nicht Claude: Seine Zusagen waren gesetzt, galten aber sofort als überholt, weil die Uhr auf Dezember 2026 stand und die erfundenen Nachrichten im Januar 2027 liegen. Seitdem stellt der Messlauf die Uhr auf den Messtag. Kleine Stichprobe (zehn Fäden, ein Lauf je Spalte), also ein Hinweis, kein Beweis.
