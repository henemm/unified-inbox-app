bump: minor

### Konnektor für Claude Teil (a): Grundgerüst
- #51, #6: Der Dienst hat einen Konnektor-Endpunkt (`/mcp`, MCP über HTTP) mit eigenem Schlüssel je Zugang, der sich anlegen, auflisten und widerrufen lässt (`python -m inbox zugang …`). Dazu kommen erste Lese-Werkzeuge und ein Leseprotokoll, das 90 Tage aufbewahrt wird.
