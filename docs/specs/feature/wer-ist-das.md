---
entity_id: wer-ist-das
type: feature
created: 2026-12-23
updated: 2026-12-23
status: entwurf
workflow: wer-ist-das
version: "1.0"
tags: [personen, nachschlagen, quellenpruefung, linkedin]
---

# Spec: „Wer ist das?“ – Suchwörter, Quellenprüfung, Bestätigen und Verlauf (Issue #37, Paket 14a)

## Approval

- [ ] Approved

## Purpose

Auf Tipp des Betreibers kann zu einer Person im Internet nachgeschlagen werden. Dieser Schritt (14a) baut alles, was ohne echten Aufruf der Claude-Schnittstelle geht: Suchwörter, Prüfung per Regel, Speichern, „Passt“ und „Falsche Person“, Verlauf und Anzeige. Die Suche selbst ist eine übergebene Funktion, in Tests ein Ersatz. Der echte Aufruf, die Einstellungen für Schlüssel und Modell und der Probelauf sind 14b (#44).

## Source

- **Geändert:** `inbox/regeln.py` (Firma aus Adresse, Suchwörter, Suchverweis, Ergebnisprüfung, Verlaufsarten), `inbox/speicher.py` (Schema-Stufe 6, `nachschlagen_vorschlag`, `nachschlagen`, `nachschlagen_entscheiden`, Anzeige in `person()`), `inbox/texte_de.py`, `inbox/texte_en.py`.
- **Tests:** `tests/test_nachschlagen.py` (neu, nur erfundene Daten).
- Vorbilder: `docs/specs/fast/linkedin-abgleich.md` (Entscheiden nur `wer="ich"`, Anzeige über `person()`), `docs/specs/feature/personen.md` (Person, Verlauf, „Nicht für Claude“).

## Dependencies

| Entity | Type | Purpose |
|--------|------|---------|
| `speicher.person()`, `_vermerken`, `_nur_ich`, `_schreiben` | Funktion | Anzeige, Verlauf, Prüfung von `wer`, Schreiben in einer Änderung |
| `linkedin_entscheiden` | Funktion | Muster für Bestätigen und Verwerfen |
| `verborgene_personen`, `_PERSON_FUER_CLAUDE` | Ansicht, Konstante | Sperre für Personen mit „Nicht für Claude“ und im Zweifel verborgene |
| `regeln.text_lesen`, `Fehler` | Funktion, Klasse | Prüfung von Texten, fachliche Ablehnung mit Code |
| `inbox/nachschlagen.py` (14b, #44) | Modul | liefert später die echte Suchfunktion; hier nicht gebaut |

## Scope

### Affected Files

| File | Change Type | Description |
|------|-------------|-------------|
| `inbox/regeln.py` | MODIFY | `firma_aus_adresse`, `suchwoerter_lesen`, `linkedin_suchverweis`, `ergebnis_pruefen`, Verlaufsarten |
| `inbox/speicher.py` | MODIFY | Stufe 6, drei neue Methoden, Felder in `person()` |
| `inbox/texte_de.py` | MODIFY | neue Texte, Fehler, Verlaufsarten |
| `inbox/texte_en.py` | MODIFY | dieselben Schlüssel auf Englisch |
| `tests/test_nachschlagen.py` | CREATE | Tests zu allen Kriterien |

### Estimated Changes

- Dateien App-Code: 4 (Grenze: höchstens 4), dazu 1 Testdatei.
- Zeilen App-Code: etwa +170 (Grenze: höchstens etwa 170).

## Implementation Details

**Regeln (`regeln.py`)**

- `firma_aus_adresse(adresse)`: Domain der Mailadresse ohne Endung und Unterdomänen als Firmenname (`mail.beispiel.de` ergibt „beispiel“); steht die Domain in einer Liste allgemeiner Anbieter (gmail, googlemail, web.de, gmx, icloud, me, outlook, hotmail, live, yahoo, t-online, freenet, posteo, proton), ist die Firma leer.
- `suchwoerter_lesen(name, firma)`: Name nicht leer, Name und Firma je höchstens 120 Zeichen, keine Zeilenumbrüche oder Steuerzeichen; sonst `Fehler("eingabe")`. Die Firma darf leer sein.
- `linkedin_suchverweis(name, firma)`: `https://www.linkedin.com/search/results/people/?keywords=` plus URL-kodierte Suchwörter. Er wird nur angezeigt, nie abgerufen.
- `ergebnis_pruefen(ergebnis, gelieferte_urls)`: Das Ergebnis hat die Angaben Rolle, Firma, Hintergrund und Unklar (Liste); jede Angabe nennt eine Quelle. Die Quelle muss genau unter den URLs der tatsächlich gelieferten Suchergebnisse stehen und darf nicht auf `linkedin.com` oder einer Unterdomäne liegen; sonst `Fehler("ohne_quelle")`. Fehlt eine Angabe ganz, ist sie leer und braucht keine Quelle; Unklares gilt als Angabe und braucht eine.
- `VERLAUF_PERSON` wächst um `nachgeschlagen`, `nachschlagen_bestaetigt`, `nachschlagen_verworfen`.

**Speicher (`speicher.py`)**

- Schema-Stufe 6: Tabelle `nachschlagen (id, person_id, am, name, firma, stand, ergebnis, wer)`; `stand` ist `laeuft`, `ungeprueft`, `bestaetigt` oder `verworfen`; `ergebnis` ist JSON. Eine Zeile je Suche.
- `nachschlagen_vorschlag(person_id)`: Name der Person, Firma aus der ersten geschäftlichen Mailadresse, Suchverweis, Angabe `gesperrt`. Schreibt nichts.
- `nachschlagen(person_id, name, firma, suche, wer="ich")`: nur `wer="ich"`; Person mit „Nicht für Claude“ oder im Zweifel verborgen: Ablehnung `gesperrt`; läuft für die Person schon eine Suche: Ablehnung `laeuft`. Dann Suchwörter prüfen, Zeile mit Stand `laeuft` und Verlaufseintrag `nachgeschlagen` (mit Suchwörtern) schreiben, `suche(name, firma)` aufrufen, das Ergebnis mit `ergebnis_pruefen` prüfen. Bei Erfolg Stand `ungeprueft` mit Ergebnis; bei Ablehnung oder Fehler der Suche wird die Zeile verworfen (Stand `verworfen`), die Ablehnung weitergegeben. Die Suche erhält genau zwei Werte, Name und Firma, und liefert Ergebnis und gelieferte URLs.
- `nachschlagen_entscheiden(person_id, passt, wer="ich")`: nur `wer="ich"`; wirkt auf die neueste Zeile mit Stand `ungeprueft`; „Passt“ ergibt `bestaetigt`, „Falsche Person“ ergibt `verworfen`; je ein Verlaufseintrag. Ohne solche Zeile: `Fehler("unbekannt")`.
- `person()` bekommt `nachgeschlagen` (neueste nicht verworfene Zeile: Stand, Datum, Angaben mit Quellen, Unklares, Suchwörter; sonst `None`) und `linkedin_suche` (der Suchverweis; bei gesperrten Personen nur der Verweis ohne `nachgeschlagen`-Ergebnis für Claude). Es gibt keine neue Web-Adresse; `GET /api/personen/<id>` zeigt die Felder über `person()`.

**Texte** (wörtlich aus #25, in beiden Katalogen): „Wer ist das?“ · „Gesucht wird nach:“ · „Die Firma stammt aus der Mailadresse. Sonst geht nichts hinaus.“ · „Im Internet nachschlagen“ · „Ändern“ · „nachgeschlagen, nicht bestätigt“ · „Quelle: …“ · „Unklar: …“ · „Nachgeschlagen am 23. Dezember“ · „Passt“ · „Falsche Person“ · „Auf LinkedIn nach dem Namen suchen“. Dazu Fehlertexte `ohne_quelle`, `laeuft`, `gesperrt` und die drei Verlaufsarten.

## Test Plan

### Automated Tests (TDD RED)

Datei `tests/test_nachschlagen.py`, zuerst rot, mit erfundenen Personen (zum Beispiel „Erika Musterfrau“, `erika@beispiel.de`) und einer Ersatz-Suche, die ihre Aufrufe aufzeichnet.

- [ ] Test 1: GIVEN Ersatz-Suche WHEN `nachschlagen` THEN hat die Suche genau zwei Werte erhalten (Name, Firma), sonst nichts.
- [ ] Test 2: GIVEN Person mit Nachrichten WHEN nur `nachschlagen_vorschlag` und `person()` aufgerufen werden THEN kein Aufruf der Suche, keine neue Zeile, kein Verlaufseintrag, `stand()` unverändert.
- [ ] Test 3: GIVEN Ergebnisse mit Angabe ohne Quelle, mit LinkedIn-Quelle, mit URL außerhalb der gelieferten WHEN `nachschlagen` THEN Ablehnung `ohne_quelle`, nichts gespeichert außer verworfener Zeile.
- [ ] Test 4: GIVEN Adressen von gmail.com, web.de und `beispiel.de` WHEN `firma_aus_adresse` THEN leer, leer, „beispiel“.
- [ ] Test 5: GIVEN Person „Nicht für Claude“ und eine im Zweifel verborgene WHEN `nachschlagen` THEN `gesperrt`, Suche nicht aufgerufen, Suchverweis bleibt in `person()`.
- [ ] Test 6: GIVEN ungeprüftes Ergebnis WHEN `nachschlagen_entscheiden` mit Passt und mit Falsche Person THEN `bestaetigt` bzw. `verworfen`.
- [ ] Test 7: GIVEN mehrere Aktionen WHEN `verlauf` der Person gelesen THEN stehen `nachgeschlagen` mit Suchwörtern, `nachschlagen_bestaetigt`, `nachschlagen_verworfen` mit Zeit und `wer`.
- [ ] Test 8: GIVEN `wer="claude"` WHEN `nachschlagen` und `nachschlagen_entscheiden` THEN `nur_ich`, nichts geändert.
- [ ] Test 9: GIVEN Zeile mit Stand `laeuft` WHEN zweites `nachschlagen` THEN `laeuft`, Suche nicht zweimal aufgerufen.
- [ ] Test 10: GIVEN leerer Name, Name über der Längengrenze, Zeilenumbruch WHEN `suchwoerter_lesen` THEN `eingabe`; Suchverweis ist URL-kodiert.
- [ ] Test 11: GIVEN Datenbank der Stufe 5 WHEN geöffnet THEN Stufe 6 mit Tabelle `nachschlagen`, vorhandene Daten unverändert; `person()` zeigt Stand, Datum, Angaben mit Quellen und Unklares.
- [ ] Test 12: GIVEN beide Textkataloge WHEN Schlüssel verglichen THEN haben alle neuen Schlüssel einen Text in Deutsch und Englisch.

## Acceptance Criteria

- **AC-1:** Beim Nachschlagen erhält die übergebene Suchfunktion genau Name und Firma und keinen weiteren Wert (keine Nachrichten, Kennungen, Notizen oder Merkmale der Person).
- **AC-2:** Ohne Aufruf von `nachschlagen` geschieht nichts: `nachschlagen_vorschlag` und `person()` rufen die Suche nie auf und ändern weder Tabellen noch Verlauf noch den Zähler `stand()`.
- **AC-3:** Ein Ergebnis mit einer Angabe ohne Quelle wird mit Grund `ohne_quelle` abgelehnt und nicht als Ergebnis der Person gespeichert.
- **AC-4:** Eine Angabe, deren Quelle auf linkedin.com (auch Unterdomäne) liegt, wird mit Grund `ohne_quelle` abgelehnt, auch wenn die Adresse unter den gelieferten Suchergebnissen steht.
- **AC-5:** Eine Angabe mit einer Quelle, die nicht unter den URLs der tatsächlich gelieferten Suchergebnisse liegt (fremde URL), wird mit Grund `ohne_quelle` abgelehnt; Unklares braucht ebenfalls eine Quelle.
- **AC-6:** Die Firma kommt per Regel aus der Mailadresse; bei allgemeinen Anbietern (gmail.com, web.de, gmx.de, icloud.com, outlook.com, t-online.de) ist sie leer, bei `erika@beispiel.de` ist sie „beispiel“.
- **AC-7:** Die Suchwörter werden geprüft: leerer Name, zu lange Wörter (über 120 Zeichen) und Zeilenumbrüche werden mit Grund `eingabe` abgelehnt; der LinkedIn-Suchverweis hat die Form `https://www.linkedin.com/search/results/people/?keywords=…` mit URL-kodierten Suchwörtern und wird nie abgerufen.
- **AC-8:** Bei einer Person mit „Nicht für Claude“ oder einer im Zweifel verborgenen Person wird `nachschlagen` mit Grund `gesperrt` abgelehnt, die Suche nicht aufgerufen; der Suchverweis bleibt sichtbar.
- **AC-9:** „Passt“ setzt die neueste ungeprüfte Zeile auf `bestaetigt`, „Falsche Person“ auf `verworfen`; ein verworfenes Ergebnis erscheint danach nicht mehr in `nachgeschlagen` der Person.
- **AC-10:** Jede Suche und jede Entscheidung steht im Verlauf der Person mit Zeit und `wer`: `nachgeschlagen` mit den Suchwörtern, `nachschlagen_bestaetigt`, `nachschlagen_verworfen`.
- **AC-11:** `nachschlagen` und `nachschlagen_entscheiden` mit `wer` ungleich „ich“ werden mit Grund `nur_ich` abgelehnt und ändern nichts.
- **AC-12:** Läuft für eine Person schon eine Suche (Stand `laeuft`), wird ein zweites `nachschlagen` mit Grund `laeuft` abgelehnt und die Suche nicht erneut aufgerufen.
- **AC-13:** Ein gespeichertes Ergebnis hat den Stand `ungeprueft` und wird in `person()` unter `nachgeschlagen` mit Stand, Datum, Angaben mit Quellen und Unklarem angezeigt; `linkedin_suche` enthält den Suchverweis.
- **AC-14:** Alle neuen Texte (die freigegebenen Wortlaute, Fehlertexte, Verlaufsarten) stehen im deutschen und englischen Katalog; es gibt keine neue schreibende Web-Adresse und keine neue Bibliothek.

## Architektur-Entscheidung (ADR)

- **ADR-Nr.:** keine
- **Rationale:** Das Muster (Entscheiden nur `wer="ich"`, Anzeige über `person()`, Verlauf) folgt 13b; die Aufteilung in 14a und 14b ist im Kontext-Dokument entschieden (23.12.2026), eine neue Grundsatzentscheidung entsteht hier nicht.

## Definition of Done

- Alle Tests aus dem Test-Plan zuerst rot, dann grün; die bestehenden Tests bleiben grün.
- Jede AC ist durch mindestens einen Test belegt; die Suche ist in allen Tests ein Ersatz, es geht nichts nach außen.
- App-Code höchstens 4 Dateien und rund 170 Zeilen; keine neue Bibliothek, keine schreibende Web-Adresse.
- Texte in beiden Katalogen; `docs/umsetzung.md` und Issue #37 nennen den Stand, #44 ist der Folgeschritt.

## Known Limitations

- Stürzt der Dienst während einer Suche hart ab, bleibt die Zeile mit Stand `laeuft` stehen und sperrt die Person (AC-12, `test_haengende_zeile_sperrt`). Wie eine solche Zeile wieder frei wird, regelt 14b (#44). (Tech Lead, 2026-12-23, nach Gegenprüfung.)
- Präzisierung zu AC-4 (Tech Lead, 2026-12-23): Quellen gelten nur mit Schema http oder https, mit Host und ohne Backslash, Leerraum oder Steuerzeichen. Der Host wird vor dem LinkedIn-Vergleich klein geschrieben und von Punkten am Ende befreit.

## Nicht hier

Aufruf der Claude-Schnittstelle, Einstellungen für Schlüssel und Modell, Probelauf mit Namensgleichen (alles 14b, #44); schreibende Web-Adressen und Seiten (#5).

## Changelog

- 2026-12-23: Initial spec created
