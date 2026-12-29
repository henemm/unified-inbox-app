bump: patch

### Verlässlichere Browser-Tests
- #666: Die Tests zum Auffrischen ändern die Daten erst, wenn die Seite ihren Ausgangsstand gelesen hat. Kam diese erste Antwort unter Last erst nach der Änderung, steckte die Änderung schon im Ausgangsstand, und die Seite frischte zu Recht nichts auf; der Test schlug dann fehl. Eine Variante mit absichtlich langsamer Antwort hält das fest.
