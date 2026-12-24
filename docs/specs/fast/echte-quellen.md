---
entity_id: echte-quellen
type: feature
created: 2026-12-24
updated: 2026-12-24
status: entwurf
workflow: echte-quellen
version: "1.0"
tags: [betrieb, quellen, nur-lesen, probe]
---

# Mini-Spec: Echte Quellen in Stufen anschließen, Gelesen-Zustand belegen (Issue #107)

## Purpose

Die echten Postfächer, Kalender und LinkedIn sollen am Server in Stufen in den Dienst kommen (erst ein Postfach, dann die übrigen), und je Stufe soll belegt sein, dass an der Quelle nichts verändert wurde. Dafür fehlen zwei Werkzeuge: eines, das den Zustand eines Postfachs vor und nach dem Abruf festhält und vergleicht (nur Zahlen), und eines, das die schon geschützt am Server liegenden Zugänge für genau die gewählten Quellen in die Einstellungen der Instanz überträgt, ohne dass ein Wert sichtbar wird. Die Läufe an echten Quellen selbst geschehen erst mit dem Ja des Betreibers.

## Source

- **Neu:** `docs/context/proben/gelesen.py` (Probe, kein Teil des Dienstes): Stand festhalten und vergleichen.
- **Neu:** `betrieb/zugaenge_uebernehmen.py`: Zugänge gewählter Quellen in die Einstellungen der Instanz übertragen.
- **Tests:** `tests/test_proben_gelesen.py`, `tests/test_zugaenge_uebernehmen.py` (nur erfundene Daten, nachgestelltes Postfach aus `tests/postfach.py`).
- Vorbilder: `docs/context/proben/quellen.py` (Form einer Probe, nur Zahlen), `inbox/abruf_mail.py` (`ImapPostfach`: Anmeldung, EXAMINE), `inbox/einstellungen.py` (Namen der Angaben), `docs/context/proben/zugaenge_seite.py` (Form der Zugangsdatei).

## Festlegungen

| Thema | Festlegung |
|---|---|
| Aufruf Stand | `python docs/context/proben/gelesen.py stand <Datei> [--name kurz ...]`. Die Zugänge kommen aus der Umgebung wie beim Dienst (`einstellungen.laden()`, am Server über `systemd-run -p EnvironmentFile=…`); ohne `--name` alle Postfächer. |
| Am Postfach | nur LOGIN, LIST, EXAMINE, `UID FETCH 1:* (UID FLAGS)`, LOGOUT. Kein SELECT, kein STORE, kein Inhalt, kein Kopf. Ordner mit `\\Noselect` werden übersprungen, leere Ordner ohne FETCH gezählt. |
| Inhalt der Stand-Datei | je Postfach (Kurzname) und Ordner (Name nur als Prüfsumme, nie im Klartext): Gültigkeits-Kennung, nächste Nummer, Zahl, und je Nummer die Kennzeichen als Prüfsumme. Rechte 600. Keine Namen, Adressen, Betreffe. |
| Aufruf Vergleich | `python docs/context/proben/gelesen.py vergleich <vorher> <nachher>`. Je Postfach: Ordner, Nachrichten vorher, davon mit geänderten Kennzeichen, verschwunden, neu hinzugekommen, Ordner neu nummeriert, Ordner fehlen; dazu die Zahl ungelesener vorher und nachher unter den Nachrichten von vorher. Urteil `GLEICH` (Ende mit 0) nur, wenn geändert, verschwunden, neu nummeriert und fehlend alle 0 sind; sonst `ABWEICHUNG` (Ende mit 1). Neue Nachrichten zählen nicht als Abweichung. |
| Ausgabe | nur Zahlen und Kurznamen der Postfächer; keine Ordnernamen, Anmeldenamen, Passwörter oder Kennzeichen-Wörter. Ein gestörtes Postfach erscheint mit dem Grund aus `abruf_mail.Gestoert`. |
| Aufruf Übernehmen | `python betrieb/zugaenge_uebernehmen.py <Zugangsdatei> <Einstellungen> --postfach kurz ... --kalender kurz ... [--linkedin]`; läuft am Server als root. |
| Was übertragen wird | je gewähltem Postfach nur die Angaben zum Lesen (HOST, PORT, BENUTZER, PASSWORT, ADRESSEN, BEZEICHNUNG, GESENDET), nie SMTP-Angaben; je Kalender die Angaben aus `einstellungen.KALENDER_ANGABEN`; LinkedIn nur `INBOX_LINKEDIN_TOKEN`. Der Kurzname kommt in `INBOX_POSTFAECHER` bzw. `INBOX_KALENDER` dazu (ohne Doppel, Reihenfolge bleibt). Alle übrigen Zeilen der Einstellungen bleiben Byte für Byte gleich; vorhandene Angaben derselben Quelle werden ersetzt. |
| Schreiben | erst prüfen: Die neue Fassung muss sich mit `einstellungen.laden()` laden lassen und die gewählten Quellen enthalten, sonst bleibt die alte Datei unberührt (Ende mit 1). Dann Sicherung der alten Datei daneben (`.vorher-<Zeit>`, Rechte 600) und Ersetzen in einem Schritt, Rechte 600, Besitzer wie vorher. |
| Ausgabe Übernehmen | nur, welche Kurznamen übertragen wurden und wie viele Angaben je Quelle; kein Wert. Ein Kurzname, der in der Zugangsdatei fehlt, beendet mit 1 ohne Schreiben. |

## Scope

Nur die zwei Werkzeuge, ihre Tests und die Anleitung in `docs/betrieb.md` (Abschnitt „Echte Quellen anschließen“, mit dem Ablauf je Stufe). Der Dienst bleibt unverändert. Zusammen höchstens 250 Zeilen Code.

## Acceptance Criteria

- **AC-1:** Given ein nachgestelltes Postfach mit Eingang, Gesendet, einem leeren und einem nicht wählbaren Ordner / When `stand` läuft / Then zeigt das Protokoll des Postfachs nur LOGIN, LIST, EXAMINE, UID FETCH mit FLAGS und LOGOUT, und der Zustand des Postfachs ist danach gleich.
- **AC-2:** Given zwei Stände ohne Änderung dazwischen, aber mit einer neu eingegangenen Mail / When `vergleich` läuft / Then lautet das Urteil `GLEICH`, das Ende ist 0 und „neu“ zählt 1.
- **AC-3:** Given zwischen den Ständen wird eine Mail als gelesen markiert, eine zweite gelöscht / When `vergleich` läuft / Then lautet das Urteil `ABWEICHUNG`, das Ende ist 1, „geändert“ zählt 1, „verschwunden“ zählt 1, und die Zahl ungelesener sinkt um 1.
- **AC-4:** Given ein echter Abruf des Dienstes (`abruf_mail.abrufen`) zwischen zwei Ständen / When `vergleich` läuft / Then lautet das Urteil `GLEICH`; derselbe Ablauf mit einem Abruf, der mit SELECT und FETCH ohne PEEK liest, ergibt `ABWEICHUNG`.
- **AC-5:** Given ein Ordner, dessen Gültigkeits-Kennung sich ändert, und ein Ordner, der wegfällt / When `vergleich` läuft / Then zählen „neu nummeriert“ und „Ordner fehlen“ je 1, und das Urteil ist `ABWEICHUNG`.
- **AC-6:** Given Ordnernamen, Anmeldename und Kennzeichen-Wörter aus erfundenen Daten / When `stand` und `vergleich` laufen / Then kommt keines davon in der Ausgabe oder in der Stand-Datei vor, und die Stand-Datei hat die Rechte 600.
- **AC-7:** Given eine Zugangsdatei mit zwei Postfächern (eines mit SMTP-Angaben), zwei Kalendern und LinkedIn, und Einstellungen mit eigenen Zeilen / When `zugaenge_uebernehmen` ein Postfach und einen Kalender wählt / Then enthalten die Einstellungen danach genau deren Lese-Angaben und Kurznamen, keine SMTP-Angabe, die übrigen Zeilen unverändert, Rechte 600, und daneben liegt die Sicherung der alten Fassung.
- **AC-8:** Given ein zweiter Lauf mit dem nächsten Postfach / When `zugaenge_uebernehmen` läuft / Then stehen beide Postfächer ohne Doppel in `INBOX_POSTFAECHER`, und ein erneuter Lauf mit demselben Postfach ändert nichts außer der Sicherung.
- **AC-9:** Given ein Kurzname, der in der Zugangsdatei fehlt, oder eine Angabe, an der `einstellungen.laden()` scheitert / When `zugaenge_uebernehmen` läuft / Then endet es mit 1, und die Einstellungen sind Byte für Byte unverändert.
- **AC-10:** Given beliebige Werte in der Zugangsdatei / When `zugaenge_uebernehmen` läuft / Then kommt kein Wert (Passwort, Anmeldename, Adresse, Schlüssel) in seiner Ausgabe vor.

## Was darf sich nicht ändern

- Der Dienst: keine Datei unter `inbox/` wird geändert.
- Das Postfach, das gemessen wird (nur EXAMINE, nur Kennzeichen).
- Die übrigen Zeilen der Einstellungen der Instanz.

## Test Plan

Inline beim Bauen (Fast Track), je Kriterium mindestens ein Test, zuerst rot. `tests/test_proben_gelesen.py` startet das nachgestellte Postfach, ruft `stand` und `vergleich` als Funktionen auf und vergleicht `Postfach.zustand()` und `Postfach.befehle()`; AC-4 nutzt den echten `abruf_mail.abrufen` mit einem `Speicher` in `tmp_path`. `tests/test_zugaenge_uebernehmen.py` arbeitet nur mit Dateien in `tmp_path`. Dazu der Lauf der Proben- und Abruf-Tests.

## Definition of Done

- Alle Kriterien durch Tests belegt, betroffene Tests grün.
- Beide Werkzeuge an erfundenen Daten von der Befehlszeile ausgeführt, Ausgabe nur Zahlen.
- `docs/betrieb.md` beschreibt den Ablauf je Stufe (Stand vorher, Übernehmen, Neustart, erster Abruf abwarten, Stand nachher, Vergleich); `docs/umsetzung.md` nennt den Stand.
- Im Issue steht, was für Stufe 1 an echten Quellen fehlt (Ja des Betreibers über den Leitstand).

## Nicht hier

Die Läufe an echten Quellen (je Stufe mit dem Ja des Betreibers), die Stichprobe mit dem Betreiber, das Nachbessern der Regeln, der Google-Kalender über die Schnittstelle (#106), Beeper.
