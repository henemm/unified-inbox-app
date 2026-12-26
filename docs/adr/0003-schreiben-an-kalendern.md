# 0003 Schreiben an Kalendern: zwei enge Ausnahmen von „Nur lesen“

Stand: 26.12.2026 (#76). Entscheidungen des Betreibers in #76. Dieser Eintrag **schränkt Grundsatz 2** aus `0001-kern.md` ein (neben der Kopie in „Gesendet“, siehe `sicherheit.md`).

## Entschieden

| Thema | Entscheidung |
|---|---|
| Wozu | Im Kalender des Betreibers stehen Name, Herkunft und letztes Thema der Person, mit der ein Termin ist. |
| Google (dienstlich) | Ein **stummer Parallel-Termin** im selben Kalender: 15 Minuten ab Terminbeginn, Titel „ⓘ“ mit bis zu zwei Namen, Beschreibung je Person „Name · woher · zuletzt“. Der Originaltermin wird nie berührt. |
| CalDAV (iCloud) | Ein abgegrenzter Abschnitt in den Notizen **einmaliger** Termine (Paket P2); Schalter `_NOTIZ`, Vorgabe nein. Berufliche Termine liegen nicht dort; der Weg bleibt für private Kalender. |
| Gäste, Mitteilungen | Der Parallel-Termin hat keine Gäste, ist `private` und `transparent` (frei), ohne Erinnerungen, Schreiben mit `sendUpdates=none`. |
| Wer sieht ihn | Außer dem Betreiber hat niemand Zugriff auf den dienstlichen Kalender. Eine Ausnahme für interne Termine gibt es nicht; der Betreiber arbeitet allein. |
| Verborgenes Feld am Originaltermin | wird nicht gebaut (Rückfall, falls der Parallel-Termin für Freigaben sichtbar wäre). |
| Berechtigung | `calendar.events.owned` (nur Kalender, die dem Betreiber gehören), statt `calendar.events.readonly`. Einmalige neue Zustimmung. |

## Grenzen (technisch erzwungen, nicht nur Regel)

- **Nie fremde Termine ändern.** `schreiben_google` liest vor jedem Ändern und Löschen den Termin (`events.get`) und verweigert, wenn der private Merker `inbox_parallel=1` fehlt oder `inbox_original` und `inbox_folge` nicht zum Original passen (Grund `sperre`). Die Sperre sitzt im Schreibmodul selbst.
- Das Modul kennt nur GET, POST, PATCH und DELETE, nur für Kalender der Art `google` und nur auf Adressen im Host des Kalenders; ändern darf es nur Titel, Beschreibung und Zeit.
- **Feste Kennung plus Merker** verhindern Dubletten; Verschieben folgt, Absage oder Ablehnung löscht, Serien je Instanz im Fenster von 14 Tagen.
- **Der Betreiber hat das letzte Wort:** Löscht er einen Parallel-Termin, bleibt er gelöscht; ändert er ihn, wird er nicht mehr überschrieben.
- **Schalter je Kalender** (`INBOX_KALENDER_<NAME>_PARALLEL`, Vorgabe nein). Bei „nein“ entfernt der Job alle Parallel-Termine (Suche über den Merker, ohne Zeitgrenze).
- Der Konnektor bindet kein Schreibmodul ein und hat kein Schreibwerkzeug. Der Abruf bleibt nur lesend und übergeht Parallel-Termine.
- „Nicht für Claude“ und „Person vergessen“ gelten auch hier: Solche Personen erscheinen nie; ohne verbleibende Person verschwindet der Parallel-Termin.

## Folgen

- Namen, Herkunft und letztes Thema von Kontakten liegen im dienstlichen Kalender und damit bei dessen Betreiber (Verwaltung, Sicherung). Der Betreiber hat das entschieden.
- Wer volle Bearbeitungsrechte am Kalender hätte, sähe die Angaben. Heute gibt es niemanden außer dem Betreiber; wird das anders, vorher den Schalter auf „nein“ stellen.
- Zeigt der erste echte Lauf, dass die Darstellung in Google Kalender oder im Apple-Kalender nicht taugt, ist der Schalter der Ausweg.

*Alternative, die diese Entscheidung kippen würde:* ein eigener Zweitkalender über `calendar.app.created` (engerer Zugriff, aber getrennt vom Hauptkalender; vom Betreiber verworfen) oder das verborgene Feld am Termin (nirgends in Google Kalender sichtbar).
