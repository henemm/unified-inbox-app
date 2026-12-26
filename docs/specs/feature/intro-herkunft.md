---
entity_id: intro-herkunft
type: feature
created: 2026-12-26
updated: 2026-12-26
status: entwurf
workflow: intro-herkunft
version: "2.0"
tags: [termine, herkunft, woher, claude, erster-kontakt]
---

# Spec: Woher kenne ich die Teilnehmer? Erster Kontakt am Termin zeigen (Issue #235, Paket 1)

## Approval

- [ ] Approved

## Purpose

Der Betreiber will bei jedem Termin mit einer neuen Person sehen, woher er sie kennt (zum Beispiel „Intro durch Lena Muster“). Heute zeigt ein Termin ohne Einladung als Herkunft nur „unbekannt“. Befund am echten Server (nur lesend, nur Zahlen): Es gibt dort **keinen einzigen Woher-Text** (0 von rund 2100 Personen), die Morgen-Sitzung (#24, #69), die Woher-Texte schreibt, läuft dort nicht (kein Zeitgeber eingerichtet), je Lauf sind höchstens 15 Personen vorgesehen und die Auswahl kennt keine Termine, und der Termin liest das Woher seiner Teilnehmer ohnehin nirgends. Von den fünf Terminen am 7.1. hat einer eine sichere Herkunft; vier zeigen „unbekannt“; deren zehn externe Teilnehmer haben alle keinen Woher-Text.

Diese Spec baut auf #69 auf und fügt dazu nichts daneben: (a) Ein Termin mit unbekannter Herkunft zeigt das Woher seiner Teilnehmer. (b) Personen mit bevorstehendem Termin kommen beim Claude-Lauf zuerst dran. (c) Der Woher-Text erkennt Vorstellungen („Intro durch …“). (d) Der Lauf läuft auf dem Server von selbst. Die Regel-Erkennung von Vorstellungs-Mails (bisheriger Entwurf) wird Paket 2 und bleibt Nulllinie und Hinweis an Claude.

## Source

- **Geändert:** `inbox/speicher.py` (`ohne_woher`: Personen mit Termin zuerst, Feld `termin`; `termine`/`heute`: Feld `teilnehmer_woher`), `inbox/konnektor.py` (`_ohne_woher` nennt den Termin), `inbox/morgen.py` (Auftrag: Vorstellungen erkennen, Termin-Personen zuerst), `inbox/oberflaeche/app.js` (Zeile „Woher“ in `terminZeile`), `inbox/texte_de.py`, `inbox/texte_en.py`.
- **Tests:** `tests/test_woher_termin.py` (neu, nur erfundene Daten).
- Vorbilder: `ohne_woher`, `_woher`, `woher_schreiben` (#69), `terminZeile` (Heute).

## Dependencies

| Abhängigkeit | Art | Wirkung |
|---|---|---|
| `Speicher._woher` | Funktion | liefert Text, Herkunft (`ich`/`claude`), Belege; Betreiber-Text wird nie überschrieben |
| `Speicher.termine`, `heute` | Funktion | Termin-Köpfe; bekommen `teilnehmer_woher` |
| `_FUER_CLAUDE`, `_PERSON_FUER_CLAUDE` | Konstanten | Sperre „Nicht für Claude“ gilt unverändert in der Auswahl für Claude |
| `betrieb/inbox-morgen.*`, `betrieb/morgen.beispiel` | Konfiguration | Zeitgeber der Morgen-Sitzung; wird auf dem Server eingerichtet (Einsatz) |

## Scope

### Affected Files

| File | Change Type | Description |
|------|-------------|-------------|
| `inbox/speicher.py` | MODIFY | `ohne_woher`: erst Personen mit bevorstehendem Termin (frühester Termin zuerst), dann wie bisher; je Person `termin` (Nummer, Beginn) oder `None`. `termine` und `heute`: `teilnehmer_woher` = Liste {person, name, text, herkunft} der externen Teilnehmer mit geltendem Woher-Text |
| `inbox/konnektor.py` | MODIFY | `_ohne_woher` zeigt den Termin der Person (Beginn), damit Claude die Reihenfolge nachvollzieht |
| `inbox/morgen.py` | MODIFY | Auftragstext: Personen mit Termin zuerst bearbeiten; eine Vorstellung („X hat uns bekannt gemacht“) als „Intro durch <Name>: …“ festhalten, mit der Vorstellungs-Mail als Beleg |
| `inbox/oberflaeche/app.js` | MODIFY | In `terminZeile` bei unbekannter Herkunft die Zeile „Woher: <Name>: <Text>“ (erste Person, bei mehreren „+N“) |
| `inbox/texte_de.py`, `inbox/texte_en.py` | MODIFY | neue Texte (Katalogpaar) |
| `tests/test_woher_termin.py` | CREATE | Tests zu allen Kriterien |

### Estimated Changes

5 Dateien App-Code (Katalogpaar als eine Änderung), etwa +90 Zeilen (speicher.py ~45, konnektor.py ~5, morgen.py ~10, app.js ~15, Kataloge ~12), dazu 1 Testdatei. Unter der Grenze von 4 bis 5 Dateien und ±250 Zeilen. Der Einsatz (Zeitgeber, Konnektor-Zugang, Einstellungsdatei auf dem Server) ist Betrieb ohne Repo-Änderung.

## Implementation Details

**Entscheidungen (Tech Lead, 2026-12-26; Vorgabe des Betreibers im Issue #235)**

1. **Auf #69 aufbauen, keine neue Tabelle, kein neues Schreibverfahren.** Der Woher-Text bleibt eine Einordnung `woher` mit Beleg; Betreiber-Text wird nie überschrieben. Alternative: Herkunft des Termins selbst mit Grundlage `intro` eintragen (bisheriger Entwurf); verworfen als Hauptweg, weil die Frage des Betreibers „woher kenne ich diese Person“ lautet und der Text für jeden späteren Termin derselben Person weiterhilft. Die Herkunft des Termins bleibt, was sie ist: aus welcher Einladung er kam.
2. **Reihenfolge nach Termin.** `ohne_woher` sortiert zuerst Personen, die Teilnehmer eines nicht abgesagten, bevorstehenden Termins sind (nicht eigen), nach frühestem Beginn; danach die bisherigen Gruppen. Die Obergrenze 15 je Lauf bleibt. Alternative: Grenze anheben; verworfen, weil die Kosten je Lauf begrenzt bleiben sollen und der Termin-Vorrang das Problem löst.
3. **Anzeige nur lesend.** `teilnehmer_woher` kommt aus `_woher` (für den Betreiber ohne Claude-Sperre; für Claude nach den üblichen Regeln). Die Anzeige erscheint nur bei unbekannter Herkunft; sichere und vermutete Herkunft zeigen wie bisher ihren Beleg.
4. **Vorstellungen erkennt Claude im Woher-Text**, nicht der Dienst. Die Regel-Erkennung (Schlüsselwörter, Empfängerkonstellation) wird Paket 2 als Nulllinie und Hinweis; bis dahin ist der Auftragstext die einzige Anleitung. Regeln vor Modell: Die Nulllinie fehlt in diesem Paket bewusst und wird in Paket 2 nachgeliefert, bevor der Betreiber dem Modell-Ergebnis traut (Bericht Regel gegen Modell).
5. **Einsatz gehört zum Abschluss von #235.** Auf dem Server wird der Zeitgeber `inbox-morgen.timer` eingerichtet und eingeschaltet (nach `docs/betrieb.md`), ein Lauf angestoßen und der echte Termin vom 7.1. geprüft. Echte Namen und Mailinhalte kommen nie ins Repo oder Issue.

## Test Plan

### Automated Tests (TDD RED)

Datei `tests/test_woher_termin.py`, zuerst rot, mit erfundenen Personen (Lena Muster, Jonas Beispiel, Adressen auf `beispiel.de`).

- [ ] Test 1: GIVEN ein Termin in der Zukunft mit Jonas Beispiel (extern) und ein geltender Woher-Text zu Jonas WHEN `heute` und `termine` gelesen werden THEN enthält der Termin `teilnehmer_woher` mit Name, Text und Herkunft (AC-1).
- [ ] Test 2: GIVEN Jonas ohne Woher-Text WHEN gelesen THEN ist `teilnehmer_woher` leer (AC-1).
- [ ] Test 3: GIVEN eigene Teilnehmer (Betreiber) WHEN gelesen THEN erscheinen sie nie in `teilnehmer_woher` (AC-1).
- [ ] Test 4: GIVEN 20 Personen ohne Woher-Text, davon eine mit Termin morgen, eine mit Termin in drei Wochen, eine mit abgesagtem Termin, eine mit vergangenem Termin WHEN `ohne_woher` gelesen wird THEN stehen die beiden mit bevorstehendem Termin vorn (früherer zuerst), die übrigen danach in der bisherigen Reihenfolge; Länge höchstens 15 (AC-2).
- [ ] Test 5: GIVEN eine Person mit Termin und „Nicht für Claude“ WHEN `ohne_woher(fuer_claude=True)` THEN fehlt sie (AC-3).
- [ ] Test 6: GIVEN ein geltender Betreiber-Text zu Jonas WHEN `woher_schreiben` von Claude THEN bleibt der Betreiber-Text (AC-4, #69 unverändert).
- [ ] Test 7: GIVEN die Konnektor-Ausgabe von `_ohne_woher` WHEN gelesen THEN nennt sie je Person mit Termin dessen Beginn (AC-2).
- [ ] Test 8: GIVEN der Auftragstext der Morgen-Sitzung WHEN gelesen THEN fordert er Personen mit Termin zuerst und das Festhalten einer Vorstellung als „Intro durch <Name>“ mit der Vorstellungs-Mail als Beleg (AC-5).
- [ ] Test 9: GIVEN die Seite „Heute“ im Browser-Test mit einem Termin ohne Herkunft und einem Teilnehmer mit Woher-Text WHEN gerendert THEN steht die Zeile „Woher: …“ unter dem Termin; bei sicherer Herkunft steht sie nicht da (AC-1, AC-6).
- [ ] Test 10: GIVEN beide Textkataloge WHEN Schlüssel verglichen THEN hat jeder neue Schlüssel einen deutschen und einen englischen Text (AC-6).

## Acceptance Criteria

- **AC-1:** Ein Termin mit unbekannter Herkunft zeigt das Woher der externen Teilnehmer, die einen geltenden Woher-Text haben (Name und Text); eigene Teilnehmer und Teilnehmer ohne Text erscheinen nicht.
- **AC-2:** Beim Claude-Lauf kommen Personen mit bevorstehendem, nicht abgesagtem Termin zuerst dran, früherer Termin zuerst; höchstens 15 je Lauf; die Konnektor-Ausgabe nennt den Termin.
- **AC-3:** Personen und Konten mit „Nicht für Claude“ gelangen weiterhin nie in die Auswahl für Claude.
- **AC-4:** Ein Woher-Text des Betreibers wird nie überschrieben; Claude schreibt nur mit Beleg (#69 unverändert).
- **AC-5:** Der Auftragstext der Morgen-Sitzung verlangt, eine Vorstellung als „Intro durch <Name>“ mit der Vorstellungs-Mail als Beleg festzuhalten.
- **AC-6:** Alle neuen Texte stehen im deutschen und englischen Katalog; keine Schemaänderung, keine neue Bibliothek, keine neue schreibende Web-Adresse.
- **AC-7 (nachgelagert, Einsatz):** Auf dem Server läuft der Zeitgeber der Morgen-Sitzung von selbst. Nach einem angestoßenen Lauf zeigt der echte Termin vom 7.1. das Woher seiner externen Teilnehmer (mindestens eines mit Text; bei Vorstellung „Intro durch“). Beleg nur in Worten, ohne echte Namen und Mailinhalte, mit `workflow.py nachweis AC-7 '<beleg>'`; #235 wird erst danach geschlossen.

## Architektur-Entscheidung (ADR)

- **ADR-Nr.:** keine
- **Rationale:** Die Änderung nutzt vorhandene Tabellen, Auswahl und Anzeige (#69, #24) ohne Schemaänderung. Würde der Betreiber die Herkunft des Termins selbst als „vermutet: Intro“ verlangen, kippt Entscheidung 1 und der bisherige Entwurf (Herkunft-Zeile mit Grundlage `intro`) kehrt zurück.

## Definition of Done

- Alle Tests zuerst rot, dann grün; bestehende Tests grün.
- Jede AC außer AC-7 durch mindestens einen Test belegt; AC-7 nach Einsatz auf dem Server belegt.
- Der Ablauf wird im Simulator-Äquivalent (Web-App im Browser) mit Beispieldaten durchgespielt.
- Issue #235 nennt den Stand; Paket 2 steht als eigenes Issue unter #4.

## Folge-Pakete (eigene Issues unter #4)

- **Paket 2 (#236, angepasst):** Regel-Erkennung von Vorstellungs-Mails (Schlüsselwörter, Empfängerkonstellation, Ausschlüsse) als Nulllinie: Hinweis „Vorstellung vermutet, vorstellende Person, Beleg-Nummer“ in der Auswahl für Claude und Bericht `python -m inbox intro bericht` Regel gegen Woher-Text von Claude. Dateien: `inbox/intro.py` (neu), `speicher.py`, `konnektor.py`, `__main__.py`, Kataloge; etwa +180 Zeilen.

## Known Limitations

- Ohne Paket 2 gibt es keine Regel-Nulllinie; ob Claude Vorstellungen richtig erkennt, wird nur in der Stichprobe des Betreibers sichtbar.
- Neue Woher-Texte erscheinen erst nach dem nächsten Lauf der Morgen-Sitzung (täglich morgens); ein Termin, der später am Tag entsteht, zeigt sie am nächsten Morgen.

## Nicht hier

Regel-Erkennung (Paket 2); Herkunft des Termins selbst aus Vorstellungs-Mails; Änderung der Obergrenze 15; automatisches Bestätigen.

## Changelog

- 2026-12-26: Version 2.0, neu zugeschnitten nach Vorgabe des Betreibers (#235): Woher der Teilnehmer am Termin, Termin-Vorrang im Claude-Lauf, Vorstellungen im Woher-Text; Regel wird Paket 2.
