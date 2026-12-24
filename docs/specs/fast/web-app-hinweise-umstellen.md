# Web-App: Hinweise auf die gemeinsamen Bausteine umstellen (#130, Teil B zu #86)

Alle Hinweisstellen in `inbox/oberflaeche/app.js` nutzen die Bausteine aus `hinweise.js`:

- Aktionsfehler und Erfolg am Ort: `ort()` (eine Zeile je Stelle; Live-Region `role=status` bleibt am Element).
- Seite lädt nicht (Heute, Überblick, Termine): `karten()` mit „{Seite} lädt gerade nicht“ und „Noch einmal“.
- Hinweise: „Heute ohne Überblick“ und „Vermutete Termine“ als Hinweiskarte, gestörte Quelle im Überblick als Achtungskarte.
- Leerstellen: `leerstelle()`; Suche ohne Treffer nennt das Wort und gibt einen Tipp.
- Rückfragen (Person vergessen, Gruppe abwählen, Gerät entziehen, Zugang widerrufen): `rueckfrage()`; sie schließt nach gelungener Aktion und bleibt bei einem Fehler offen.
- Härtung in `hinweise.js`: Vorsatz ohne Katalogtext bleibt leer, unbekannter Anlass bei `mitteilungText` liefert ''.
- Alte Regeln `.fehler`, `.karte.warnung`, `.vermutung-hinweis` entfallen.

Nachweis: `tests/test_oberflaeche*.py` in drei Browsern.
