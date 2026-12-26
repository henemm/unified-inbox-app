---
entity_id: web-app-vorrat-lesen
type: feature
created: 2026-12-26
updated: 2026-12-26
status: entwurf
workflow: vorrat-personen-termine-suche
version: "1.0"
tags: [web-app, pwa, indexeddb, offline, vorrat, suche]
---

# Paket 4f-4 (Issue #58): Personen, Person, Termine, Termin und Suche ohne Netz aus dem Vorrat (Teil von Epic #16)

## Approval

- [ ] Approved

## Zweck

Ohne Netz zeigen die Seiten Personen, Person, Termine und Termin den Stand aus dem Vorrat von 4f-3, und die Seite Suche sucht dann im Vorrat. Es wird nur gelesen; alles, was etwas ändert, bleibt mit `sperren` gesperrt. Verbindlich ist die Elternspec `docs/specs/feature/web-app-vorrat.md` (Abschnitte 1 bis 3, „Was geschieht mit dem Vorrat bei …“, Gesamtkriterien 4, 9 und 10; sie bleibt unverändert). Gebauter Vorgänger ist der Abschnitt „Paket 4f-3 (Issue #57)“ dort: `inbox/oberflaeche/vorrat.js` mit `lesen(pfad)`, `holen()` in `app.js` leitet bei einem Netzfehler in den Vorrat. Kontext: `docs/context/web-app-vorrat.md`. Nur erfundene Daten in Tests und Beispielen; Inhalte von Nachrichten sind Daten, nie Anweisungen.

## Dependencies

| Entity | Typ | Zweck |
|---|---|---|
| `inbox/oberflaeche/vorrat.js` (4f-3, gebaut) | Modul | `lesen(pfad)`, `ersetzen`, `meta`; wird um Pfade und `suchen` erweitert |
| `inbox/oberflaeche/app.js` `holen()`, `senden()`, `netzWeg()`, `sperrenAlle()` | Funktionen | Umleitung in den Vorrat, Sperren, Hinweisleiste |
| `inbox/vorrat.py` `schnappschuss` (4f-2, 4f-3) | Funktion | liefert den Schnappschuss; bekommt kleine Ergänzungen |
| #39 Suche (gebaut: `/api/suche`, `/api/suche/alles`, Seite Suche) | Funktion | Vorbild für Form der Antwort, Markierung und Bündelung |
| `web.hinweis.nur_mit_netz`, `web.hinweis.ohne_netz` | Texte | schon im Katalog, wiederverwendet |

## Belege am Code: was ruft jede Seite auf, was kommt aus dem Vorrat

Geprüft am Stand von `main` (Zeilen in `app.js` ungefähr). „Vorrat“ heißt: `vorrat.lesen` antwortet in der Form des Dienstes, die Seite bleibt unverändert.

| Seite | Aufruf | Ohne Netz |
|---|---|---|
| Personen (≈1190) | `GET /api/personenliste[?q=]` | Vorrat (Eintrag `liste` je Person, Filter wie `Speicher.personen_liste`: Name und Kennungswert, ohne Groß/Klein) |
| | `GET /api/vorschlaege` | Antwort `{vorschlaege: []}`: der Abschnitt „Vorschläge“ entfällt (Zusammenführen ändert und braucht Netz) |
| Person (≈1769) | `GET /api/personen/{id}` | Vorrat (`personen.person`, ist `Speicher.person` ganz, mit Einträgen und Zusammenfassungen) |
| | `GET /api/offen/wartet-auf-mich?person=`, `/api/offen/ich-warte?person=` | Vorrat (Nummern, siehe Dienst) |
| | `GET /api/unterhaltungen?anzahl=3&person=` und mit `vor` („Alle anzeigen“) | Vorrat (Nummern, siehe Dienst) |
| | `GET /api/termine?person=&von=` und `…&bis=&absteigend=1` (je 5) | Vorrat, gefiltert nach `teilnehmer[].person.id` |
| | `GET /api/personen/{id}/nachschlagen` | Vorrat (`nachschlagen` je Person, damit „Wer ist das?“ wie mit Netz erscheint; die Knöpfe sind gesperrt) |
| | `GET /api/personen/{id}/stil` | nicht im Vorrat: die Seite fängt das schon ab (`.then(…, () => null)`), der Abschnitt „Stil“ entfällt |
| Termine (≈2298) | `GET /api/termine?von=&bis=&extern=1` | Vorrat, gefiltert wie `Speicher.termine` (Beginn in `[von, bis]`, `extern`: ohne `folge` und `extern` oder `teilnehmer_unbekannt`) |
| Termin (≈2372) | `GET /api/termine/{id}` | Vorrat (Termin samt `kontakt` je Teilnehmer und `offen`, siehe Dienst) |
| Suche (≈1946) | `POST /api/suche`, `POST /api/suche/alles` (`senden`, nie `holen`) | Suche im Vorrat (siehe unten) |

Änderungen dieser Seiten (alle `POST`, alle brauchen Netz): Person ändern, Notiz, Woher-Text, Nachschlagen, Passt/Falsche Person, Stil ändern, Zusagen abhaken, Einordnungen verwerfen, Trennen, Vergessen, „Nicht für Claude“, LinkedIn, Termin-Herkunft bestätigen oder verwerfen. Gesperrt werden sie von `sperrenAlle` (Selektor `SPERRBAR`), mit zwei Anpassungen, die der Code verlangt: (a) `button.schalter` (Schalter „Nicht für Claude“) fehlt im Selektor und kommt hinzu; (b) die lesenden Knöpfe „Weitere Treffer laden“ (Suche) und „weitere Teilnehmer“ (Termin) tragen `class=knopf` und würden mitgesperrt, obwohl sie ohne Netz funktionieren; sie bekommen `data-ohne-netz` (wie die Vorratskarte).

## Reicht der Schnappschuss? Kleine Ergänzung im Dienst

Ja für Personen, Person (Hauptteil), Termine; nein für vier Teile, die der Browser nicht aus den vorhandenen Feldern bilden soll, weil er sonst Regeln des Dienstes nachbaut (wie bei `wartet_auf_dich` in 4f-3). `vorrat.schnappschuss` ergänzt, ohne bestehende Schlüssel zu ändern:

- `format: 2` im Schnappschuss. Grund: Ein Vorrat aus 4f-3 hat dieselbe `stand`-Zahl, würde also nie neu geladen und hätte die neuen Felder nicht. Die App speichert `format` in `meta` und fragt bei anderem Format ohne `?stand=` ab (ein Schnappschuss ersetzt dann den Vorrat). Bis dahin antworten die neuen Pfade wie „nicht im Vorrat“ (kein Absturz).
- Je Person in `personen`: `liste` (`id`, `name`, `kanaele`, `letzter`, `rang`; aus `Speicher.personen_liste()`, `rang` ist die Stelle dort, damit der Browser die Reihenfolge nicht nachbaut), `unterhaltungen` (Nummern aus `Speicher.unterhaltungen(person=)`, exakt wie der Dienst, nicht abgeleitet aus `beteiligte`, das nach 8 Einträgen abschneidet), `offen` (`wartet_auf_mich`, `ich_warte`: Nummern aus `Speicher.wartet_auf_mich/ich_warte(person=)`; hier steckt die Regel `regeln.offen` samt Frage-Erkennung) und `nachschlagen` (`Speicher.nachschlagen_vorschlag`).
- Je Termin statt der Zeile aus `Speicher.termine` das Ergebnis von `Speicher.termin(id, jetzt)` (ein Obermenge-Format: `kontakt` je Teilnehmer, `offen`); `offen` wird auf Nummern verkürzt, damit keine Unterhaltungen doppelt im Schnappschuss stehen.
- `vorrat.js` setzt beim Lesen aus den Nummern die Unterhaltungen aus dem Vorrat ein (Nummern, die nicht im Vorrat liegen, fehlen; sie liegen außerhalb der 30 Tage).

## Suche im Vorrat

**Einfachste Form, die die Seite unverändert nutzen kann:** `senden()` fängt bei einem **Netzfehler** (nie bei einer Antwort des Dienstes) die zwei Pfade `/api/suche` und `/api/suche/alles` ab und ruft `vorrat.suchen(pfad, daten)`, das **dieselbe Form wie der Dienst mit `markiert=True`** liefert. Das Suchwort bleibt im Inhalt der Anfrage und im Arbeitsspeicher, es wird nie in eine Adresse gelegt und nie gespeichert. Ist kein Vorrat da, wirft `senden` den Netzfehler wie bisher. Alle anderen `POST`-Pfade werfen unverändert. Ein gelungener Fallback ruft `netzWeg()` (Leiste „Ohne Netz · Stand von …“) wie `holen()`.

| Teil | Festlegung |
|---|---|
| Normalisierung | `NFKD`, klein geschrieben, Akzente (`\p{M}`) entfernt; Wörter wie `regeln.vergleichswoerter` (an Leerraum und Nicht-Wortzeichen getrennt, alle Wörter müssen vorkommen) |
| Nachrichten | Wortanfänge: Ein Wort trifft, wenn ein Wort (Folge aus Buchstaben und Ziffern) in Betreff oder Text damit beginnt; Reihenfolge und Blättern wie der Dienst (neueste zuerst, Marke `zeit~id`, `vor`, `anzahl`) |
| Auszug | rund um die erste Fundstelle (etwa 24 Wörter wie `snippet` des Dienstes), Fundwörter zwischen U+0002 und U+0003, solche Zeichen aus dem Text entfernt, Leerraum zusammengezogen, `…` an abgeschnittenen Enden; die Seite markiert mit `auszugMarkiert` unverändert |
| Bündelung je Unterhaltung | Die Seite bündelt selbst (`sucheBuendeln`); der Vorrat liefert je Treffer `unterhaltung` {id, titel, art, konto} und `von` wie der Dienst |
| Personen, Termine | **Genau wie der Dienst** (`_personen_treffer`, `_termin_treffer`): Vergleichstext, Teilstück statt Wortanfang, Felder Name, Kennung (Wert, Name), Merkmal bzw. Titel, Ort, Veranstalter, Teilnehmer; `gefunden_in`, `mehr`, Reihenfolge (Personen nach Kontakt, Namenstreffer zuerst; Termine kommende, dann vergangene) |
| Hinweis | Antwort trägt `im_vorrat: true`; die Seite zeigt über den Treffern eine leise Zeile mit `web.suche.im_vorrat` („Suche im Vorrat“, Wortanfänge, mögliche Abweichung zum Volltext der Suche mit Netz) |

**Bekannte Abweichungen zum Dienst (Teil der Aussage „Suche im Vorrat“):** nur 30 Tage Nachrichten und nur Personen aus diesen Unterhaltungen; der Dienst nutzt Volltext (FTS5, `unicode61 remove_diacritics 2`), hier werden Wortanfänge verglichen; Eingaben wie „foo-bar“ sind beim Dienst eine Wortfolge, hier zwei Wörter; Kennungen vergessener Personen zählt der Dienst in Terminen nie (der Vorrat kennt den Stand der Kennung nicht), sie stehen dort aber auch auf der Seite Termin.

**Echte Alternative:** ein Wortindex in IndexedDB, beim Ersetzen mit aufgebaut (schnellere Suche bei großem Vorrat). Kippen würde: die Transaktion von `ersetzen` und die Datenbankversion (Umstellung `onupgradeneeded`), rund 40 Zeilen mehr (Grenze 250 gerissen). Sie gewinnt, sobald die einfache Durchsicht aller Nachrichten im Simulator spürbar langsam ist (Richtwert: Ergebnis später als 300 ms nach dem Tippen); die Durchsicht wird im Durchlauf gemessen, nicht geschätzt.

## Scope

**Gebaut wird (App-Code, Schätzung ≈ 170 Zeilen, nicht gemessen; Grenze 250):**

- `inbox/oberflaeche/vorrat.js` (≈ 105): in `antwort()` die Pfade der Tabelle oben (Personenliste, Vorschläge leer, Person, offen, Unterhaltungen der Person, Termine, Termin, nachschlagen); `suchen`; `FORMAT`; `lesen` antwortet für die neuen Pfade nur bei `meta.format === FORMAT`.
- `inbox/oberflaeche/app.js` (≈ 25): `senden` mit Fallback für die zwei Suchpfade; `abgleichen` fragt ohne `stand`, wenn `m.format !== FORMAT`; `SPERRBAR` um `button.schalter`; `data-ohne-netz` an den zwei lesenden Knöpfen; Hinweiszeile in `seiteSuche`.
- `inbox/vorrat.py` (≈ 35): die Ergänzungen oben.
- `inbox/texte_de.py`, `inbox/texte_en.py` (≈ 4): ein neuer Schlüssel je Sprache.
- Tests: `tests/test_vorrat.py` (erweitert), neu `tests/test_oberflaeche_vorrat_lesen.py`.

**Betroffene Dateien**

| Datei | Änderung |
|---|---|
| inbox/oberflaeche/vorrat.js | ändern |
| inbox/oberflaeche/app.js | ändern |
| inbox/vorrat.py | ändern |
| inbox/texte_de.py, inbox/texte_en.py | ändern (Ende der Gruppe `web.suche.*`) |
| tests/test_vorrat.py | ändern |
| tests/test_oberflaeche_vorrat_lesen.py | neu |
| docs/web-app.md (Abschnitt „Ohne Netz“), docs/umsetzung.md | ändern |

**Passt es nicht in 250 Zeilen:** zuerst entfällt die Suche nach Personen und Terminen ohne Netz (nur Nachrichten, dann zeigt die Seite die Bereiche Personen und Termine leer, mit dem Hinweis „Suche im Vorrat“), danach „Alle anzeigen“ der Unterhaltungen auf der Seite Person. Die Seiten Personen, Person, Termine, Termin und die Löschregeln bleiben.

**Nicht Teil:** Stil der Person und allgemeiner Stil ohne Netz (Abschnitt entfällt); Vorschläge zum Zusammenführen ohne Netz; Personen ohne Unterhaltung der letzten 30 Tage und Termine außerhalb von 30 Tagen zurück bis 14 voraus (so schneidet die Elternspec, Abschnitt 3, den Vorrat; Seiten dazu zeigen die Fehlerzeile `web.fehler`, kein Absturz); Wortindex für die Suche; Einstellungen ohne Netz; Heute, Überblick, Eingang, Unterhaltung (4f-3); **keine neue Löschregel**: die Löschregeln aus 4f-3 gelten unverändert, ihre Tests bleiben grün; Test auf Hennings Geräten.

## Neue sichtbare Texte (Entwurf, mit der Spec zur Freigabe; Englisch vom Tech Lead)

Wiederverwendet: `web.hinweis.ohne_netz`, `web.hinweis.nur_mit_netz`, `web.fehler`, `web.hinweis.suche.keine`. Neu, ein einziger Schlüssel (ans Ende der Gruppe `web.suche.*`):

| Schlüssel | Deutsch | Englisch |
|---|---|---|
| `web.suche.im_vorrat` | „Suche im Vorrat: Es zählen Wortanfänge der letzten 30 Tage. Mit Netz kann die Suche mehr oder anderes finden.“ | “Search in the stored copy: only word beginnings from the last 30 days count. With a connection, the search may find more or different results.” |

## Acceptance Criteria

- **AC-1:** GIVEN ein gefüllter Vorrat mit erfundenen Personen und kein Netz (`set_offline`) / WHEN die Seite Personen geöffnet und danach ein Teil eines Namens oder einer Kennung (ohne Groß/Klein) getippt wird / THEN stehen dieselben Personen in derselben Reihenfolge wie in der Antwort des Dienstes (soweit im Vorrat), das Filtern findet Name und Kennung, der Abschnitt „Vorschläge“ fehlt ohne Fehlermeldung.
- **AC-2:** GIVEN ein gefüllter Vorrat und kein Netz / WHEN die Seite Person einer Person im Vorrat geöffnet wird / THEN zeigt sie Name, Kontakt, Kennungen, Unterhaltungen, kommende und vergangene Termine (je höchstens 5), „Offen“, Notiz, Einträge und „Wer ist das?“ mit demselben sichtbaren Text und derselben Reihenfolge wie mit Netz (Vergleich), der Abschnitt „Stil“ fehlt, und es entsteht kein Seitenfehler.
- **AC-3:** GIVEN ein gefüllter Vorrat mit einmaligen externen Terminen, Folgeterminen und Terminen ohne Beteiligte, und kein Netz / WHEN die Seite Termine geöffnet wird / THEN stehen dieselben Termine in denselben Tagesgruppen wie in der Antwort des Dienstes für die nächsten 14 Tage (`extern=1`), mit dem Hinweis zu vermuteten Terminen wie mit Netz.
- **AC-4:** GIVEN ein gefüllter Vorrat und kein Netz / WHEN die Seite Termin eines Termins mit zwei Teilnehmern geöffnet wird / THEN zeigt sie Kopf, Herkunft, je Teilnehmer den Kontakt (erster und letzter Kontakt, Kanäle, Zahl der Unterhaltungen) und die Marken „wartet“ und „ich warte“ wie mit Netz.
- **AC-5:** GIVEN kein Netz auf den Seiten Personen, Person, Termine, Termin und Suche / WHEN die Knöpfe zum Ändern (Trennen, Vergessen samt Rückfrage, „Nicht für Claude“, Notiz, Woher, Nachschlagen, Stil, Zusagen abhaken, Einordnung verwerfen, Termin-Herkunft bestätigen oder verwerfen) angetippt werden / THEN sind sie mit „Nur mit Netz“ gesperrt und lösen keine Anfrage aus; „Weitere Treffer laden“, „Alle anzeigen“ und „weitere Teilnehmer“ funktionieren; kommt das Netz zurück, sind die Knöpfe frei.
- **AC-6:** GIVEN ein gefüllter Vorrat und kein Netz / WHEN auf der Seite Suche ein Wort mit anderer Groß/Kleinschreibung und ohne Akzent getippt wird, das als Wortanfang in einer Nachricht steht / THEN erscheint die Unterhaltung gebündelt mit Auszug um die Fundstelle, die Fundstelle ist markiert, Personen und Termine stehen in eigenen Bereichen, und über den Treffern steht die Zeile „Suche im Vorrat …“; ein Wort, das nur in der Mitte eines Wortes steht, findet keine Nachricht.
- **AC-7:** GIVEN die Seite Suche ohne Netz / WHEN gesucht und „Weitere Treffer laden“ gewählt wird / THEN kommen die nächsten Treffer in der Reihenfolge des Dienstes (neueste zuerst) ohne doppelte, und in keiner aufgezeichneten Anfrage des Browsers kommt das Suchwort in einer Adresse vor; mit Netz erscheint die Zeile „Suche im Vorrat“ nie und die Antworten kommen vom Dienst wie bisher.
- **AC-8:** GIVEN ein Vorrat, der keine Person, keinen Termin oder keine Unterhaltung zu einer aufgerufenen Adresse enthält, oder ein Vorrat im alten Format / WHEN die Seite Person, Termin, Termine oder Personen ohne Netz geöffnet wird / THEN steht die vorhandene Fehlerzeile (`web.fehler`) statt einer leeren oder abgestürzten Seite; nach einem gelungenen Abgleich mit Netz hat der Vorrat `format: 2` und die Seiten antworten aus dem Vorrat.
- **AC-9:** GIVEN `vorrat.schnappschuss` mit erfundenen Daten (Person mit Unterhaltungen in einer Gruppe mit mehr als 8 Beteiligten, offene und wartende Unterhaltungen, ein Termin mit zwei Teilnehmern) / WHEN er gebaut wird / THEN tragen die Personen `liste`, `unterhaltungen`, `offen` und `nachschlagen` mit denselben Werten wie die Methoden des Speichers, die Termine `kontakt` und `offen` (Nummern), `format` ist 2, alle bisherigen Schlüssel sind unverändert, eine vergessene Person steht nicht darin, und `/api/vorrat` ohne Sitzung antwortet weiter mit 401.
- **AC-10:** GIVEN die Kataloge und Dateien / WHEN auf Vollständigkeit geprüft / THEN steht `web.suche.im_vorrat` in Deutsch und Englisch, im Code stehen keine sichtbaren Texte, die neue Zeile erfüllt Kontrast hell und dunkel, Eingaben sind ≥ 16 px und Tippflächen ≥ 44 px; die Tests AC-1 bis AC-8 laufen grün in Chromium, Firefox und WebKit, die Löschtests aus 4f-3 weiterhin auch.

Zuordnung zur Elternspec: Gesamtkriterium 4 (für diese Seiten) durch AC-1 bis AC-5 und AC-8; Gesamtkriterium 9 durch AC-6 und AC-7; Gesamtkriterium 10 durch AC-10.

## Test Plan

- **Python (`tests/test_vorrat.py`, erweitert):** AC-9, mit erfundenen Daten und einem Vergleich je Feld gegen die Speichermethoden.
- **Browser (neu `tests/test_oberflaeche_vorrat_lesen.py`, Playwright, Chromium, Firefox, WebKit):** AC-1 bis AC-8 und AC-10; Offline mit `context.set_offline(True)`. Für AC-1 bis AC-4 dieselbe Seite einmal mit, einmal ohne Netz und Vergleich von sichtbarem Text und Reihenfolge (Muster aus 4f-3). Für AC-7 werden alle Anfragen aufgezeichnet (`page.on("request")`) und auf das Suchwort in der Adresse geprüft. Für AC-8 ein Vorrat im alten Format (ohne `format`) und eine Adresse außerhalb des Vorrats.
- **TDD:** Alle Tests werden zuerst rot geschrieben (`/40-tdd-red`).
- **Durchlauf im Simulator** (iPhone-Simulator, Safari und abgelegte App) mit dem ausgelieferten Stand: Personen, Person, Termine, Termin und Suche im Flugmodus, dabei die Dauer der Suche über alle Nachrichten ansehen (Entscheid über die Alternative Wortindex); kein Test auf Hennings Geräten.

## Definition of Done

- Build und alle Tests grün (Python und Browser in drei Browsern), auch die Löschtests aus 4f-3.
- Durchlauf im Simulator belegt (Start mit Netz, Flugmodus, die fünf Seiten, Suche).
- Zeilenzahl des App-Codes gemessen und im Pull Request genannt (Grenze 250).
- Entwurfstext vom Betreiber freigegeben und danach als Kommentar im Issue #58 festgehalten.
- Dokumentation aktualisiert (`docs/web-app.md#ohne-netz`, `docs/umsetzung.md`).
- Nebenwirkungen genannt: größerer Schnappschuss (Termine mit Kontakt, Personen mit Nummernlisten; Größe im Simulator ansehen, die Schwelle der Elternspec „über 5 MB oder über 3 s“ gilt weiter), Vorräte aus 4f-3 werden einmal vollständig neu geladen (`format`), `button.schalter` ist nun auch ohne Netz gesperrt (Einstellungen sind ohne Netz ohnehin nicht lesbar), ein neuer Textschlüssel, keine neuen Abhängigkeiten, keine neuen Berechtigungen.

## Vom Tech Lead entschieden (26.12.2026, eingetragen in `docs/offene-entscheidungen.md`)

1. Wortlaut von `web.suche.im_vorrat` wie oben (ohne das Wort „Dienst“).
2. Für „Person, Termin oder Unterhaltung nicht im Vorrat“ bleibt die vorhandene Fehlerzeile (`web.fehler`), kein eigener Text.

## Architektur-Entscheidung (ADR)

- **ADR-Nr.:** keine
- **Rationale:** Der Vorrat in der Datenbank mit Ersetzen statt Nachziehen ist schon in der Elternspec entschieden; dieses Paket erweitert ihn nur um Lesepfade und um eine Suche in den vorhandenen Daten. Der Wortindex wäre eine eigene Entscheidung und ist nur als Alternative genannt.

## Changelog

- 2026-12-26: Erste Fassung der Spec für #58 (Paket 4f-4).
- 2026-12-26: Hinweistext ohne „Dienst“ und Fehlerzeile beibehalten, vom Tech Lead entschieden.

## Klarstellungen

- Tech Lead, 26.12.2026 (Adversary F001): Ist die App schon als „ohne Netz“ erkannt (Leiste sichtbar), sucht `senden` für die zwei Suchpfade sofort im Vorrat, ohne vorher eine Anfrage zu versuchen. Grund: AC-5 verlangt, dass ohne Netz keine ändernde Anfrage ausgelöst wird; jede erfolgreiche Antwort oder das Ereignis „online“ hebt den Zustand auf. Ein Netzfehler bei noch nicht erkanntem Zustand führt wie festgelegt in den Vorrat.
- Der Personenfilter im Vorrat nutzt `toLowerCase` statt `casefold` des Dienstes; Unterschied nur bei Sonderfällen wie ß/SS, bewusst hingenommen.
