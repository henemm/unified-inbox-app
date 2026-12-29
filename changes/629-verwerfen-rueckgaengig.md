bump: patch

### Antwort-Entwurf: Verwerfen mit Rückgängig, Antwortfeld erst auf Tipp
- #629: „Verwerfen“ wirkt sofort, unten steht „Entwurf verworfen · Rückgängig“; Rückgängig stellt denselben Entwurf wieder her (Dienst: `entwurf_wiederherstellen`, Route `POST /api/entwuerfe/{id}/wiederherstellen`, mit Protokoll).
- Ohne offenen Entwurf steht nur „Noch keine Antwort. Antworten“; das Feld öffnet auf Tipp, „Abbrechen“ schließt es ohne Spur.
- Bearbeiten in der Karte: „Abbrechen“ | „Sichern“ | „Senden …“; die Textfelder haben keinen Größengriff mehr.
