bump: minor

### Woher du sie kennst
- #69: Zu einer Person wird festgehalten, woher man sie kennt: der erste Kontakt aus Regeln (wann, Kanal, wer zuerst schrieb) und ein Woher-Text von Claude (einmalig, mit Beleg) oder vom Betreiber. Der Abschnitt steht auf der Seite der Person; Claude nutzt `woher_schreiben` und `offenes_lesen` mit `wer=ohne_woher`, die Morgen-Sitzung schreibt höchstens 15 je Lauf. Neu: `POST /api/personen/{id}/woher`.
