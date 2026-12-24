# Adversary Dialog — echte-quellen
Spec: docs/specs/fast/echte-quellen.md
Datum: 2026-12-24 23:17

## Checkliste
- [ ] **AC-1:** Given ein nachgestelltes Postfach mit Eingang, Gesendet, einem leeren und einem nicht wählbaren Ordner / When `stand` läuft / Then zeigt das Protokoll des Postfachs nur LOGIN, LIST, EXAMINE, UID FETCH mit FLAGS und LOGOUT, und der Zustand des Postfachs ist danach gleich.
- [ ] **AC-2:** Given zwei Stände ohne Änderung dazwischen, aber mit einer neu eingegangenen Mail / When `vergleich` läuft / Then lautet das Urteil `GLEICH`, das Ende ist 0 und „neu“ zählt 1.
- [ ] **AC-3:** Given zwischen den Ständen wird eine Mail als gelesen markiert, eine zweite gelöscht / When `vergleich` läuft / Then lautet das Urteil `ABWEICHUNG`, das Ende ist 1, „geändert“ zählt 1, „verschwunden“ zählt 1, und die Zahl ungelesener sinkt um 1.
- [ ] **AC-4:** Given ein echter Abruf des Dienstes (`abruf_mail.abrufen`) zwischen zwei Ständen / When `vergleich` läuft / Then lautet das Urteil `GLEICH`; derselbe Ablauf mit einem Abruf, der mit SELECT und FETCH ohne PEEK liest, ergibt `ABWEICHUNG`.
- [ ] **AC-5:** Given ein Ordner, dessen Gültigkeits-Kennung sich ändert, und ein Ordner, der wegfällt / When `vergleich` läuft / Then zählen „neu nummeriert“ und „Ordner fehlen“ je 1, und das Urteil ist `ABWEICHUNG`.
- [ ] **AC-6:** Given Ordnernamen, Anmeldename und Kennzeichen-Wörter aus erfundenen Daten / When `stand` und `vergleich` laufen / Then kommt keines davon in der Ausgabe oder in der Stand-Datei vor, und die Stand-Datei hat die Rechte 600.
- [ ] **AC-7:** Given eine Zugangsdatei mit zwei Postfächern (eines mit SMTP-Angaben), zwei Kalendern und LinkedIn, und Einstellungen mit eigenen Zeilen / When `zugaenge_uebernehmen` ein Postfach und einen Kalender wählt / Then enthalten die Einstellungen danach genau deren Lese-Angaben und Kurznamen, keine SMTP-Angabe, die übrigen Zeilen unverändert, Rechte 600, und daneben liegt die Sicherung der alten Fassung.
- [ ] **AC-8:** Given ein zweiter Lauf mit dem nächsten Postfach / When `zugaenge_uebernehmen` läuft / Then stehen beide Postfächer ohne Doppel in `INBOX_POSTFAECHER`, und ein erneuter Lauf mit demselben Postfach ändert nichts außer der Sicherung.
- [ ] **AC-9:** Given ein Kurzname, der in der Zugangsdatei fehlt, oder eine Angabe, an der `einstellungen.laden()` scheitert / When `zugaenge_uebernehmen` läuft / Then endet es mit 1, und die Einstellungen sind Byte für Byte unverändert.
- [ ] **AC-10:** Given beliebige Werte in der Zugangsdatei / When `zugaenge_uebernehmen` läuft / Then kommt kein Wert (Passwort, Anmeldename, Adresse, Schlüssel) in seiner Ausgabe vor.

## Dialog

### Runde 1
**Adversary:**
**Implementierer:**

### Runde 2
**Adversary:**
**Implementierer:**

## Herkunft der Vorbedingungen

<!-- vom Prüfer auszufüllen, siehe `precondition_origins.py` -->

## Verdict
