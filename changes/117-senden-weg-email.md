bump: minor

### Antworten: Senden-Weg für E-Mail mit Ausgangs-Protokoll
- #117, #13: Der Dienst kann eine Antwort auf eine Mail über den SMTP-Zugang des Postfachs senden. Jede Sendung wird vorher im Ausgangs-Protokoll festgehalten (ohne Text, nur mit Prüfwert) und geht nie doppelt hinaus. Ohne eingestellten SMTP-Zugang bleibt ein Postfach „nur lesen“.
