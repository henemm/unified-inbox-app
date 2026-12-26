bump: patch

### Bewertung im Dienst (Claude beim Eingang, Schritt 2)
- #291 (Teil von #287): Der Dienst kann Bewertungen von Claude speichern und ausliefern: Kurzfassung (ein Satz), Einschätzung, wichtig, Grund, Kernpunkte und bei Antworten auf den Betreiber die Bewertung der Antwort, je mit Belegen. Noch keine sichtbare Änderung in der Web-App. Neu: Tabellen `bewertungen` und `bewertung_belege` (Schema-Stufe 35), Konnektor-Werkzeuge `bewertung_lesen` und `bewertung_schreiben`, `GET /api/unterhaltungen/{id}/bewertung`.
