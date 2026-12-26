bump: minor

### Mitteilungen zu Überblick, Person und Quelle
- #27: Das Gerät meldet sich bei drei Anlässen: der Überblick des Tages ist fertig, eine ausgewählte Person hat geschrieben, eine Quelle fällt länger als 30 Minuten aus. Unter Setup gibt es dafür drei Schalter (Vorgabe an), an der Person die Zeile „Sofort melden“ (Vorgabe: niemand).
- Mitteilungen nennen keinen Namen und keinen Nachrichtentext. Neue Gruppen und Termine melden sich nicht.
- Neue Route `POST /api/mitteilungen/anlaesse`; `GET /api/mitteilungen` nennt die Schalter. Datenbank: Schema-Stufe 29.
