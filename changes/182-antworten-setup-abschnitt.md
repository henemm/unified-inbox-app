bump: minor

### Setup-Abschnitt „Antworten“
- #182: Die Einstellungsseite hat direkt nach „Gruppen“ den Abschnitt „Antworten“. Der Schalter „Claude bereitet Antworten vor“ (Vorgabe: an) bleibt über einen Neustart erhalten. Je Mail-Konto steht „Senden eingerichtet“ oder „nur lesen“, mit Verweis auf „Senden einrichten“ im Betriebshandbuch; die Seite erfährt nie Zugangsdaten. Dazu zeigt der Abschnitt den allgemeinen Stil („Für neue Kontakte“) und die Unterschrift mit „Ändern“.
- Neue Schema-Stufe 27 (Tabelle `app_einstellungen`); neue Routen `GET /api/antworten` und `POST /api/antworten/aendern`.
