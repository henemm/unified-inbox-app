bump: minor

### Absender-Regel „Immer für diesen Absender“
- #245: Nach „Nicht persönlich“ bietet die Antwort bei einem regelfähigen Absender die Regel „Immer für diesen Absender“ an. Eine Regel entsteht nur durch ausdrückliche Wahl, schiebt die Unterhaltungen des Absenders nach „Rundschreiben“ und lässt sich zurücknehmen. Neu: Tabelle `absender_regeln` (Schema-Stufe 30), `GET`/`POST /api/regeln`, `POST /api/regeln/{id}/zurueck` und `GET /api/lernen/messung`. Für Claude und den Konnektor gesperrt.
