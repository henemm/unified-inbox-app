bump: minor

### Ausgang in der Web-App
- #181: In den Einstellungen zeigt der Abschnitt „Antworten“ die letzten 3 Sendungen mit „Ganzen Ausgang ansehen“. Dazu gibt es eine Listenseite und eine Eintragsseite mit dem gesendeten Text. In der Unterhaltung führt „Gesendet an …“ mit „Ausgang ansehen“ zum Eintrag.
- Neue Lese-Routen `GET /api/ausgang` und `GET /api/ausgang/{id}`, nur mit Sitzung; für Claude und den Konnektor gibt es sie nicht.
