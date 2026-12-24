bump: minor

### Seite der Person
- #88: Die Seite einer Person zeigt Unterhaltungen, Termine (kommende und vergangene), „Woher du sie kennst“, Merkmale und die Zusammenfassung von Claude vor dem bisherigen Rest. Namen in Unterhaltung, Termin und im Vorschlag „Dieselbe Person?“ führen zur Person, „‹ Zurück“ zur Seite davor; jede Vorschlagskarte nennt den Grund. Neu: `GET /api/termine?person=` mit `anzahl` und `absteigend`, `person().zusammenfassungen` (nur für den Betreiber).
