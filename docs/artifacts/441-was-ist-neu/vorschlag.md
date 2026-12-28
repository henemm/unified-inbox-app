# #441 Was ist neu – Vorschlag (Entwurf, noch nicht freigegeben)

Bilder: `entwurf.png` (Quelle `entwurf.html`), nur hell, erfundene Notizen.

## Wörtliche Texte (Textkatalog Deutsch / Englisch)

| Schlüssel | Deutsch | English |
|---|---|---|
| `web.hinweis.neue_version` (besteht) | Neue Version bereit | New version ready |
| `web.neu.mehr` | Was ist neu | What's new |
| `web.neu.weniger` | Weniger | Less |
| `web.neu.mehrere` | {n} Neuerungen auf einmal | {n} changes at once |
| `web.neu.weitere` | und {n} weitere | and {n} more |
| `web.neu.hintergrund` | Kleine Verbesserungen im Hintergrund. | Small improvements behind the scenes. |
| Nur Variante B: `web.neu.titel` | Das ist neu | What's new |
| Nur Variante B: `web.neu.schliessen` | Schließen | Close |

## Wie die Notizen entstehen

- Eine Liste `inbox/aenderungen.py`: je Version eine laufende Nummer (Versionswörter/Prüfwerte haben keine Reihenfolge), ein Satz und null bis vier Punkte, Deutsch und Englisch. Sie wird als `/aenderungen.json` Teil der Hülle und liegt damit im Vorrat jeder Version.
- Die Seite liest die Liste aus dem Vorrat des **wartenden** Workers (sonst käme die alte Liste) und die des laufenden. Gezeigt wird alles zwischen laufender und wartender Nummer; kein Merker je Gerät nötig. Erstinstallation: nichts.
- Schreiben tut sie Claude im selben Pull Request wie die Änderung, in einfacher Sprache für den Betreiber (was kann er jetzt, ohne Technikwörter). Rein Technisches: Eintrag „Kleine Verbesserungen im Hintergrund“, wird bei mehreren Einträgen nicht einzeln gelistet.
- Tests: (1) Ändert sich eine Hüllendatei gegenüber `main`, muss die Liste einen neuen Eintrag mit höherer Nummer haben; (2) jeder Eintrag hat Satz auf Deutsch und Englisch, Satz höchstens 140 Zeichen, keine Technikwörter (Liste); (3) Browser-Test (CI): Hinweis zeigt die Notiz der wartenden Version, zwei verpasste Versionen erscheinen zusammengefasst.

## Stand 28.12.2026 (Korrekturen des Leitstands)

- Bilder: `entwurf.png` (Heute, a), `entwurf-c.png` (c). Navigation wie heute: Inbox, Vorgänge, Meets, People, Suche, Setup.
- Variante b (Blatt von unten) entfällt nach Bedienkonzept (keine neue Oberflächenart, wo die Karte reicht).
- **c = a plus bleibende Liste „Was ist neu“** im Abschnitt Version der Einstellungen: die letzten fünf Versionen mit Versionswort, Datum, Satz und Punkten, die laufende markiert, „Ältere anzeigen“ / „Weniger“. Vorbild Paula (`event-planer:paula/web/app.js#wasNeu`: alle Notizen, neueste zuerst, nach Tag gruppiert). Kotoba-Line hat die Notizen nur im Hinweis („Mehr erfahren“, `update-sheet.js`) und nach dem Update, keine Liste in den Einstellungen.
- Neue Texte c: `web.neu.titel` „Was ist neu“ / „What's new“; `web.neu.aelter` „Ältere anzeigen“ / „Show older“; `web.neu.laeuft` „läuft“ / „running“; „Weniger“ wie bei a. Datum als „28. Dezember“ in der Sprache der Seite.
