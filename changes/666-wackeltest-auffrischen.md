bump: patch

### Verlässlichere Browser-Tests
- #666: Die Tests zum Auffrischen ändern die Daten erst, wenn die Seite ihren Ausgangsstand gelesen hat. Kam diese erste Antwort unter Last erst nach der Änderung, steckte die Änderung schon im Ausgangsstand, und die Seite frischte zu Recht nichts auf; der Test schlug dann fehl. Eine Variante mit absichtlich langsamer Antwort hält das fest.
- #666: Der einmalige Hänger beim Öffnen der Sammelzeile in WebKit ließ sich nicht nachstellen. Schlägt der Klick wieder fehl, nennt der Test jetzt den Zustand des Knopfs und die letzten Meldungen der Seite.
- #666: Das Warten auf den Ausgangsstand zählt nur eine fertig geladene Antwort der neu geladenen Seite und hat eine Zeitgrenze; zuvor konnte es an einer abgebrochenen Frage der alten Seite ohne Ende hängen.
