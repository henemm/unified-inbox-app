---
entity_id: heute-zusagen
type: feature
created: 2026-12-25
updated: 2026-12-25
status: entwurf
workflow: heute-zusagen
version: "1.0"
tags: [web-app, heute, zusagen, du-wartest, oberflaeche]
---

# Heute: „Du wartest“ und Zusagen in beide Richtungen (Issue #91, Teil von Vorhaben #80)

## Purpose

Die Startseite „Heute“ zeigt neben „Wartet auf dich“ jetzt auch, worauf der Betreiber wartet („Du wartest“), und die offenen Zusagen in beide Richtungen („Du an …“, „… an dich“). Zusagen lassen sich dort abhaken; „Du wartest“ und „Zusagen“ klappen bei mehr als 10 Einträgen mit „Mehr anzeigen“ auf. „Mehr anzeigen“ unter „Wartet auf dich“ öffnet den Eingang mit dem Filter „Wartet auf dich“ statt „Persönlich“. Maßgeblich ist der freigegebene Entwurf (Ablauf-Entwurf, Karte „Today“, Block „neu“; Entscheidung des Betreibers 24.12.2026 in #64: „… auch noch weitere Zusagen … beidseitig, auch wenn etwas von mir versendet wurde und noch nicht beantwortet wurde“). Nur feste Regeln, keine KI.

## Source

- **Geändert:** `inbox/speicher.py` (`heute` liefert zusätzlich `ich_warte` und `zusagen`), `inbox/oberflaeche/app.js` (Heute-Seite, Eingang-Vorfilter), `app.css`, `inbox/texte_de.py`, `texte_en.py` (`web.heute.*`), `docs/web-app.md`, `docs/umsetzung.md`.
- **Tests:** `tests/test_heute.py`, `tests/test_dienst.py`, `tests/test_oberflaeche_heute.py` (Browser), nur erfundene Daten.
- Baut auf: `Speicher.ich_warte`/`_offen_zeilen` (#81), `Speicher.zusagen` und `POST /api/zusagen/{id}/erledigt` (#71, #82), Seite Heute (#25), Eingang-Filter `wartet`.

## Festlegungen

| Thema | Festlegung |
|---|---|
| Schnittstelle | `GET /api/heute` bekommt den optionalen Parameter `alle` mit genau einem der Werte `ich_warte` oder `zusagen` (anderer Wert oder doppelt: 400 `eingabe`). Mit `alle=…` ist die Obergrenze 10 für diese eine Liste aufgehoben (alle Einträge, `mehr` falsch); die andere Liste und alles Übrige bleiben wie ohne Parameter. Die Antwort bekommt die zwei Schlüssel `ich_warte` und `zusagen` dazu, alle bisherigen bleiben unverändert. `Speicher.heute(alle=None)` ist dieselbe Methode für Web und Konnektor. |
| `ich_warte` | Wie `wartet_auf_mich`: `{anzahl, unterhaltungen, mehr}`, höchstens 10 (`HEUTE_WARTET`), neueste zuerst, nach denselben Regeln wie `Speicher.ich_warte` (48 Stunden, Fragezeichen oder von Hand markiert, 90 Tage Grenze). |
| `zusagen` | `{anzahl, eintraege, mehr}`: die offenen Zusagen (Stand `gilt`) in beide Richtungen, `anzahl` = alle offenen, `eintraege` höchstens 10 (neue Konstante `HEUTE_ZUSAGEN = 10`), `mehr` = es gibt weitere. Reihenfolge: zuerst die mit `bis` (früheste zuerst), dann die ohne `bis`, jeweils die älteren Nummern zuerst. |
| Eintrag | `{id, richtung (von_mir/an_mich), text, bis (JJJJ-MM-TT oder null), unterhaltung, person}`: bei Bezug auf eine Unterhaltung `unterhaltung` = ihre Kurzform wie in `wartet_auf_mich` und `person` = die Person des Gegenübers `{id, name}` oder null; bei Bezug auf eine Person `person` = `{id, name}` und `unterhaltung` null. |
| Ausnahmen | Mit `fuer_claude` fehlt alles von „Nicht für Claude“ in beiden Listen und in den Zahlen; für den Betreiber ungefiltert (wie `wartet_auf_mich`). Der Konnektor (`heute_lesen`) bleibt unverändert und zeigt die neuen Schlüssel nicht. |
| Abhaken | Nur Zusagen: Knopf „Erledigt“ ruft `POST /api/zusagen/{id}/erledigt` mit `erledigt: true`; die Zeile verschwindet, die Zahl in der Überschrift sinkt, ist es die letzte, entfällt der Abschnitt. Schlägt der Aufruf fehl, bleibt die Zeile und eine Hinweiskarte (`ladefehler`-Art) erscheint. Kein neuer Speicher-Schlüssel, keine neue Methode. |
| Reihenfolge der Seite | Überschrift mit Datum, Überblick, „Wartet auf dich · n“, „Du wartest · n“, „Zusagen · n“, „Termine heute und morgen“. Abschnitte ohne Einträge fehlen. |
| „Du wartest“-Zeile | Wie die Karten im Eingang (Name, Betreff, Anriss, Zeit), dazu die Marke „du wartest“; ein Tipp öffnet die Unterhaltung (`#/unterhaltung/<Nummer>`). |
| Zusagen-Zeile | Links Richtungszeichen („→“ von mir, „←“ an mich), Haupttext die Zusage, darunter „Du an {Name}“ bzw. „{Name} an dich“ und, wenn vorhanden, „ · bis {Kurztag}“ (z. B. „Fr 11.12.“), rechts „Erledigt“. Ein Tipp auf die Zeile (nicht auf den Knopf) führt zur Unterhaltung, bei Bezug nur auf eine Person zu `#/personen/<Nummer>`; ohne Namen steht „jemandem“ (de) bzw. „someone“ (en). |
| „Mehr anzeigen“ | Unter „Wartet auf dich“ (wenn `mehr`) führt zu `#/eingang/wartet`: der Eingang öffnet mit eingeschaltetem „Wartet auf dich“ und ausgeschaltetem „Persönlich“; beide bleiben umschaltbar. Die Adresse `#/eingang` ohne Zusatz öffnet unverändert mit „Persönlich“. Unter „Du wartest“ und „Zusagen“ steht, wenn `mehr` wahr ist, ein „Mehr anzeigen“ (vorhandener Textschlüssel `web.eingang.mehr`, kein neuer Text): Es klappt die Liste an Ort und Stelle auf, indem die Seite `GET /api/heute?alle=ich_warte` bzw. `?alle=zusagen` abruft und nur diesen Abschnitt durch die ganze Liste ersetzt; der Knopf verschwindet, die übrige Seite bleibt unberührt (Stand von Abhakungen bleibt). Schlägt der Abruf fehl, bleibt die gekürzte Liste und eine Hinweiskarte erscheint. Die Überschrift nennt immer die ganze Zahl. |
| Leerer Zustand | Hat die Heute-Seite weder Wartendes, noch „Du wartest“, Zusagen oder Termine, steht an ihrer Stelle die Leerzeile „Gerade ist nichts offen.“ (Vorschlag des Tech Leads, keine Vorgabe aus dem Entwurf). Hinweiskarten (gestörte Quelle, ohne Überblick) bleiben davon unberührt. |
| Texte | Neue Schlüssel in beiden Katalogen: `web.heute.ich_warte` („Du wartest · {n}“ / „You are waiting · {n}“), `web.heute.zusagen` („Zusagen · {n}“ / „Commitments · {n}“), `web.heute.marke_ich_warte` („du wartest“ / „you are waiting“), `web.heute.zusage_von_mir` („Du an {name}“ / „You to {name}“), `web.heute.zusage_an_mich` („{name} an dich“ / „{name} to you“), `web.heute.zusage_bis` („bis {tag}“ / „by {tag}“), `web.heute.jemand` („jemandem“ / „someone“), `web.heute.erledigt` („Erledigt“ / „Done“), `web.heute.leer` („Gerade ist nichts offen.“ / „Nothing is open right now.“). Kein Text im Code. |
| Reiner Text | Zusagentexte und Namen sind fremde Daten: nur als Text, nie als HTML; nichts nachgeladen. Nur angemeldet. |

## Scope

Etwa 150 Zeilen App-Code in 5 Dateien (`speicher.py`, `app.js`, `app.css`, zwei Kataloge); Doku zusätzlich. Keine neuen Abhängigkeiten, Berechtigungen, Speicher-Schlüssel oder Schema-Stufen.

**Nicht dabei:** Abhaken von „Wartet auf dich“ und „Du wartest“ auf Heute (Entscheidung des Tech Leads: das geschieht in der Unterhaltung, Knöpfe aus #87), „Du wartest“ von Hand markieren, Zusagen merken (nur Claude), Ausgabe im Konnektor, Anzeige der Zusagen an Person und Unterhaltung (#88).

## Acceptance Criteria

- **AC-1:** GIVEN zwei Unterhaltungen, in denen die letzte Nachricht von mir ist und älter als 48 Stunden mit Fragezeichen, und eine, in der sie jünger ist / WHEN `GET /api/heute` / THEN `ich_warte.anzahl` ist 2, `unterhaltungen` nennt genau die beiden, neueste zuerst, `mehr` ist falsch; bei mehr als 10 sind es 10 Einträge und `mehr` ist wahr, `anzahl` bleibt die ganze Zahl.
- **AC-2:** GIVEN offene Zusagen von mir und an mich, eine abgehakte, eine mit `bis` früher und eine ohne `bis` / WHEN `GET /api/heute` / THEN `zusagen.anzahl` zählt nur die offenen, die Einträge stehen erst mit `bis` (früheste zuerst), dann ohne, je mit `richtung`, `text`, `bis` und Bezug; bei mehr als 10 sind es 10 Einträge und `mehr` ist wahr.
- **AC-3:** GIVEN eine Zusage mit Bezug auf eine Unterhaltung mit bekannter Person und eine mit Bezug nur auf eine Person / WHEN `GET /api/heute` / THEN trägt die erste `unterhaltung` und `person {id, name}` des Gegenübers, die zweite `person` und `unterhaltung` null.
- **AC-4:** GIVEN „Nicht für Claude“-Konto mit Wartendem und einer Zusage / WHEN `Speicher.heute(fuer_claude=True)` / THEN fehlen sie in `ich_warte`, `zusagen` und den Zahlen; für den Betreiber (`fuer_claude=False`) stehen sie drin; alle bisherigen Schlüssel der Antwort sind unverändert.
- **AC-5:** GIVEN Wartendes, „Du wartest“, Zusagen und Termine (erfundene Daten) / WHEN die Seite Heute im Browser geöffnet wird / THEN stehen die Abschnitte in der Reihenfolge Überblick, „Wartet auf dich · n“, „Du wartest · n“ (mit Marke „du wartest“), „Zusagen · n“ (Zeilen „Du an {Name}“ und „{Name} an dich“, mit „bis …“ nur wenn vorhanden), „Termine heute und morgen“; Texte wörtlich wie in der Festlegung; fehlende Abschnitte erscheinen nicht.
- **AC-6:** GIVEN eine Zusage auf Heute / WHEN „Erledigt“ getippt wird / THEN geht `POST /api/zusagen/{id}/erledigt` mit `erledigt: true` hin, die Zeile verschwindet, die Zahl sinkt, bei der letzten entfällt der Abschnitt; nach Neuladen bleibt sie weg. Schlägt der Aufruf fehl (z. B. 500), bleibt die Zeile und eine Hinweiskarte erscheint.
- **AC-7:** GIVEN mehr als 10 Wartende / WHEN „Mehr anzeigen“ unter „Wartet auf dich“ getippt wird / THEN öffnet `#/eingang/wartet` mit eingeschaltetem „Wartet auf dich“ und ausgeschaltetem „Persönlich“ (nur wartende Unterhaltungen in der Liste); `#/eingang` allein öffnet weiterhin mit „Persönlich“.
- **AC-8:** GIVEN eine Zeile in „Du wartest“ und eine Zusage mit Unterhaltung, eine nur mit Person / WHEN getippt (auf die Zeile, nicht auf „Erledigt“) / THEN führen sie zu `#/unterhaltung/<Nummer>` bzw. `#/personen/<Nummer>`.
- **AC-9:** GIVEN weder Wartendes noch „Du wartest“, Zusagen oder Termine / WHEN Heute geöffnet wird / THEN steht „Gerade ist nichts offen.“ statt der Abschnitte; sonst nicht. Zusagentexte mit Zeichen wie `<b>` erscheinen als Text, nicht als HTML.
- **AC-11:** GIVEN 12 offene „Du wartest“-Unterhaltungen und 12 offene Zusagen / WHEN `GET /api/heute?alle=ich_warte` bzw. `?alle=zusagen` / THEN liefert die genannte Liste alle 12 mit `mehr` falsch, die andere bleibt bei 10 mit `mehr` wahr; `alle=sonstwas` und doppeltes `alle` ergeben 400; ohne Parameter bleibt alles wie in AC-1/AC-2.
- **AC-12:** GIVEN auf Heute 12 Einträge unter „Du wartest“ (und ebenso unter „Zusagen“), davon 10 sichtbar / WHEN „Mehr anzeigen“ unter dem Abschnitt getippt wird / THEN stehen an Ort und Stelle alle 12 Zeilen, der Knopf ist weg, die übrigen Abschnitte bleiben unverändert (eine zuvor abgehakte Zusage bleibt fort); schlägt der Abruf fehl, bleiben 10 Zeilen und eine Hinweiskarte erscheint; Eintrag Nr. 11 ist erreichbar.
- **AC-10:** GIVEN die Kataloge / WHEN auf Vollständigkeit geprüft / THEN stehen alle neuen `web.heute.*`-Schlüssel in Deutsch und Englisch, und im Code stehen keine sichtbaren Texte.

## Test Plan

- **Unit (zuerst rot):** `tests/test_heute.py` prüft `ich_warte` und `zusagen` mit festem `jetzt` (AC-1 bis AC-4 und AC-11: Zählung, Grenze 10, Parameter `alle`, Reihenfolge, Bezug, `fuer_claude`); `tests/test_dienst.py` prüft `GET /api/heute` mit und ohne Sitzung.
- **Browser (UI-Test, zuerst rot):** `tests/test_oberflaeche_heute.py` mit erfundenen Daten: Reihenfolge und Texte (AC-5), Abhaken samt Fehlerfall (AC-6), `#/eingang/wartet` (AC-7), Wege (AC-8), Leerzustand und Text statt HTML (AC-9), Aufklappen mit „Mehr anzeigen“ samt Fehlerfall (AC-12).
- **Katalog:** bestehende Vollständigkeitsprüfung der Textkataloge (AC-10).
- **Durchlauf:** App starten, Heute mit erfundenen Daten als Nutzer durchspielen (Abhaken, „Mehr anzeigen“), in drei Browsern (Chromium, Firefox, WebKit) belegen.

## Definition of Done

- Alle ACs durch Tests belegt, Tests erst rot, dann grün; Build und Gesamtlauf grün.
- Ablauf in drei Browsern belegt (Artefakt des Werkzeugs).
- `docs/web-app.md` und `docs/umsetzung.md` aktualisiert; Issue #91 mit Nachweis kommentiert und erst bei vollständiger Erledigung geschlossen.
