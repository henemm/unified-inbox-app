bump: patch

### Vorschläge für Regeln im Dienst
- #270: Der Dienst kennt jetzt Vorschläge für Regeln (Domain oder Anfang eines Betreffs). Ein Vorschlaggeber aus festen Regeln und Claude über den Konnektor können sie machen; wirksam wird nichts, bevor der Betreiber übernimmt, und ein Nein gilt auch später. Noch ohne Oberfläche (kommt mit #272). Neu: Tabellen `regel_vorschlaege` und `regel_vorschlag_belege` (Schema-Stufe 32), `GET /api/regel-vorschlaege`, `POST /api/regel-vorschlaege/ermitteln`, `…/{id}/uebernehmen`, `…/{id}/nein`, Konnektor-Werkzeuge `korrekturen_lesen` und `regel_vorschlagen`.
