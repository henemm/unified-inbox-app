---
entity_id: stilprofil
type: feature
created: 2026-12-24
updated: 2026-12-24
status: entwurf
workflow: stilprofil
version: "1.0"
tags: [antworten, stil, regeln]
---

# Stilprofil nach Regeln aus „Gesendet“ (Issue #118, Teil von #9 „Antworten“)

## Purpose

Aus den gesendeten Mails des Betreibers wird ein Stilprofil ermittelt, je Person und allgemein: Du oder Sie, Sprache, Anrede, Gruß, Unterschrift und Länge. Spätere Entwürfe (#9) stützen sich darauf. Ermittelt wird **ohne Modell**, nur mit Wortlisten und Zählregeln.

## Source

- **Neu:** `inbox/stil.py` (reine Regeln, ohne Datenbank), `tests/test_stil.py`.
- **Geändert:** `inbox/speicher.py` (Schema-Stufe 14, Methoden `stil`, `stil_ermitteln`, `stil_aendern`, `stil_zuruecksetzen`, `stil_messen`), `inbox/dienst.py` (Web-Schnittstelle), `inbox/konnektor.py` (Werkzeug `stil_lesen`, nur lesen), `inbox/texte_de.py`, `inbox/texte_en.py` (Werkzeugtext), `docs/datenmodell.md`, `docs/umsetzung.md`.
- Vorbilder: `Speicher.person_notiz`/`person_aendern`, `Speicher.einordnung_setzen`, Werkzeug `person_lesen`.

## Festlegungen

| Thema | Festlegung |
|---|---|
| Quelle | Nachrichten mit Richtung `ausgehend` aus dem Ordner „Gesendet“ (Kanal Mail). Je Person die an sie gerichteten (Rolle `an`, Kennung mit wirksamer Zuordnung), allgemein alle. Es zählen die letzten 30 Mails. Zitierter Text (ab `>`-Zeilen, „Am … schrieb“, „On … wrote“) bleibt unberücksichtigt. Mails ohne Text zählen nicht. |
| Du oder Sie | Je Mail: Wörter *du, dir, dich, dein…* gegen *Sie, Ihnen, Ihr…* (groß, nicht am Satzanfang) sowie „Sehr geehrte…“ als Sie. Je Mail ein Wert oder keiner; über die Mails gilt die Mehrheit, bei Gleichstand die jüngere Mail. Ohne Beleg: kein Wert. |
| Sprache | Wortliste deutscher und englischer Funktionswörter; je Mail das häufigere, Mehrheit über die Mails, Werte `de` und `en`. |
| Anrede | Erste Zeile, wenn sie mit einem bekannten Anredewort beginnt (Hallo, Hi, Hey, Liebe/Lieber, Guten Morgen/Tag/Abend, Sehr geehrte/r, Hello, Dear). Je Person: Anredewort samt Namen („Hallo Jonas“), allgemein: nur das Anredewort („Hallo“). Häufigste Form. |
| Gruß, Unterschrift | In den letzten sechs nichtleeren Zeilen die Zeile, die mit einer bekannten Grußformel beginnt (Viele/Beste/Liebe/Herzliche/Freundliche Grüße, Mit freundlichen Grüßen, Gruß, Best/Kind regards, Cheers …), ohne Satzzeichen am Ende; die Zeile danach ist die Unterschrift. Häufigste Form; keine Formel: kein Wert. |
| Länge | Median der Sätze zwischen Anrede und Gruß (Satzende `.`, `!`, `?`). Stufen: `kurz` bis 4, `mittel` bis 8, `lang` darüber. |
| Allgemeiner und persönlicher Stil | Zu jeder Person gehört ihr eigenes Profil und es gibt ein allgemeines. `stil(person)` meldet `gilt` = `person`, sobald der Betreiber der Person mindestens **2 Mails** geschrieben hat, vorher `allgemein`. Die Werte der Person ersetzen dann die allgemeinen, einzeln, wo sie einen Wert hat. |
| Speicherung | Tabelle `stilprofile` (Person oder leer für allgemein, Merkmal, Wert, Herkunft `ermittelt`/`geaendert`, Zahl der Mails, Zeit der letzten Mail, Zeit der Änderung). Löschen einer Person löscht ihr Profil mit. |
| Herkunft | `ermittelt`: „ermittelt aus N Mails, zuletzt …“. `geaendert`: „von dir geändert am …“. Das Ermitteln überschreibt ein geändertes Merkmal **nie**. |
| Ändern | `stil_aendern(person|None, merkmal, wert, wer)` nur durch den Betreiber (`wer="ich"`, sonst Fehler `nur_ich`), geprüft: Du/Sie `du`/`sie`, Sprache `de`/`en`, Länge `kurz`/`mittel`/`lang`, Anrede, Gruß, Unterschrift als Text bis 80 Zeichen. |
| „Wie ermittelt“ | `stil_zuruecksetzen(person|None, merkmal|None, wer)` entfernt die Änderung und ermittelt neu. |
| Wann ermittelt wird | `stil_ermitteln(person|None)` rechnet das Profil neu; `stil_alle()` für alle Personen mit gesendeten Mails und das allgemeine. Der Abruf stößt es nach neuen gesendeten Mails an. |
| Nicht für Claude | Für `fuer_claude=True` liefert `stil` bei einer Person „Nicht für Claude“ (oder verborgen) `unbekannt` wie jede Lesemethode; das allgemeine Profil rechnet nur Mails aus Konten und Unterhaltungen ein, die Claude sehen darf, für den Betreiber zählen alle. |
| Eine Stelle | Web-Schnittstelle (`GET /api/stil`, `GET /api/personen/{id}/stil`, `POST …/stil/aendern`, `POST …/stil/zuruecksetzen`) und Konnektor (`stil_lesen`, nur lesen) rufen dieselben Methoden. |
| Messung | `stil_messen()` geht die gesendeten Mails zeitlich durch; das Profil, das vor der Mail aus den früheren Mails entstanden ist, sagt Anrede (Anredewort), Gruß und Du/Sie dieser Mail voraus; Bericht je Merkmal: Treffer, Versuche, Quote (Nulllinie: Regeln, ohne Modell). Gemessen wird nur, wo das Profil einen Wert hatte; der Bericht nennt keine Inhalte. |

## Scope

Regeln, Speicherung, Lesen und Ändern, Messung. Rund 250 Zeilen App-Code.

**Nicht dabei:** Oberfläche und Textkatalog der Seite (#121), Entwürfe von Claude, Modell, Senden.

## Acceptance Criteria

- **AC-1:** Aus erfundenen gesendeten Mails ermittelt `stil_ermitteln` je Merkmal (Du/Sie, Sprache, Anrede, Gruß, Unterschrift, Länge) den erwarteten Wert; jede Regel hat einen Test mit Gegenfall (Sie statt Du, Englisch statt Deutsch, ohne Gruß, zitierter Text zählt nicht).
- **AC-2:** `stil(person)` meldet `gilt = allgemein` bei weniger als zwei Mails an die Person und `gilt = person` ab der zweiten Mail; das allgemeine Profil entsteht aus allen gesendeten Mails.
- **AC-3:** Eine Änderung des Betreibers (`stil_aendern`) gilt sofort, steht mit Herkunft „geaendert“ und Datum da und wird von einem späteren `stil_ermitteln` nicht überschrieben; ungültige Werte und `wer != "ich"` werden abgelehnt.
- **AC-4:** `stil_zuruecksetzen` („Wie ermittelt“) entfernt die Änderung und stellt den ermittelten Wert wieder her; Herkunft „ermittelt aus N Mails, zuletzt …“ mit richtiger Zahl und Zeit.
- **AC-5:** Für Personen mit „Nicht für Claude“ liefert der Konnektor kein Profil (`unbekannt`), die Web-Schnittstelle schon; Mails aus Konten „Nicht für Claude“ fließen nicht in das allgemeine Profil für Claude ein.
- **AC-6:** Die Web-Schnittstelle liest und ändert, der Konnektor liest nur (kein Werkzeug zum Ändern); beide liefern dieselben Werte.
- **AC-7:** `stil_messen` über einen erfundenen Bestand liefert je Merkmal Treffer, Versuche und Quote; der Bericht steht im Issue, ohne Inhalte aus Mails.
- **AC-8:** Alle Tests nutzen nur erfundene Daten; die bestehende Testsuite bleibt grün.
- **AC-9:** Vor dem Schließen von #118 läuft `stil_messen` einmal auf der Instanz an den echten gesendeten Mails; ins Issue kommen nur Treffer, Versuche und Quote je Merkmal, keine Inhalte, Namen oder Adressen.

## Test Plan

`tests/test_stil.py` mit erfundenen gesendeten Mails (gleiche Bausteine wie `tests/beispiel.py`): reine Regeln in `inbox/stil.py` je Merkmal mit Gegenfall; Speicher: Ermitteln, Wechsel allgemein → Person nach zwei Mails, Ändern, „nie überschreiben“, Zurücksetzen, „Nicht für Claude“; Web und Konnektor lesen dieselben Werte; Messung über einen erfundenen Bestand. Danach die gesamte Testsuite.

## Definition of Done

Alle Acceptance Criteria durch Tests belegt, Testsuite grün, Messbericht (erfundener Bestand) als Kommentar im Issue #118, `docs/datenmodell.md` und `docs/umsetzung.md` aktualisiert, Pull Request gemergt, Issue #118 geschlossen.
