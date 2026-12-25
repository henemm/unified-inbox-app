bump: minor

### Meldung bei gehäuften Fehlanmeldungen und neuen Zugängen
- #177: Scheitern von derselben Herkunft fünf Anmeldungen innerhalb von zehn Minuten (falsche Kopplungs-Codes, abgewiesene Schritte beim Verbinden mit Claude) oder entsteht ein neuer Zugang für die Claude-App, zeigt „Heute“ eine Achtungskarte, etwa „Viele fehlgeschlagene Anmeldungen: 5 Versuche von derselben Herkunft, zuletzt um 14:32 Uhr MEZ“ oder „„Claude Beispiel-App“ wurde am 25.12. verbunden“. „Gesehen“ blendet sie aus. Gespeichert wird nur ein Kurzwert der Herkunft, nie die Adresse; Claude sieht die Meldungen nicht.
- Ein von Claude verworfener Eintrag, dessen Beleg später für Claude ausgenommen wurde, verhindert ein neues Anlegen nicht mehr.
