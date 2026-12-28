bump: patch

### Änderungsnotiz wird gegen den Hauptstand verlangt
- #541: Die Prüfung der Änderungsnotizen vergleicht jetzt mit dem Hauptstand: Wer die Hülle der Web-App ändert, braucht oben einen neuen Eintrag mit größerer Nummer. Der feste Prüfwert entfällt, parallele Zweige machen sich nicht mehr gegenseitig ungültig.

### Jeder Stand auf main wird vollständig geprüft
- #582: Ein neuer Merge bricht den wartenden Prüflauf auf main nicht mehr ab; nur bei Pull Requests werden ältere Läufe ersetzt.
