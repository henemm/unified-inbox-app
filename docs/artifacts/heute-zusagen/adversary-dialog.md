# Adversary Dialog — heute-zusagen
Spec: docs/specs/feature/heute-zusagen.md
Datum: 2026-12-25 04:35

## Checkliste
- [x] **AC-1:** GIVEN zwei Unterhaltungen, in denen die letzte Nachricht von mir ist und älter als 48 Stunden mit Fragezeichen, und eine, in der sie jünger ist / WHEN `GET /api/heute` / THEN `ich_warte.anzahl` ist 2, `unterhaltungen` nennt genau die beiden, neueste zuerst, `mehr` ist falsch; bei mehr als 10 sind es 10 Einträge und `mehr` ist wahr, `anzahl` bleibt die ganze Zahl.
- [x] **AC-2:** GIVEN offene Zusagen von mir und an mich, eine abgehakte, eine mit `bis` früher und eine ohne `bis` / WHEN `GET /api/heute` / THEN `zusagen.anzahl` zählt nur die offenen, die Einträge stehen erst mit `bis` (früheste zuerst), dann ohne, je mit `richtung`, `text`, `bis` und Bezug; bei mehr als 10 sind es 10 Einträge und `mehr` ist wahr.
- [x] **AC-3:** GIVEN eine Zusage mit Bezug auf eine Unterhaltung mit bekannter Person und eine mit Bezug nur auf eine Person / WHEN `GET /api/heute` / THEN trägt die erste `unterhaltung` und `person {id, name}` des Gegenübers, die zweite `person` und `unterhaltung` null.
- [x] **AC-4:** GIVEN „Nicht für Claude“-Konto mit Wartendem und einer Zusage / WHEN `Speicher.heute(fuer_claude=True)` / THEN fehlen sie in `ich_warte`, `zusagen` und den Zahlen; für den Betreiber (`fuer_claude=False`) stehen sie drin; alle bisherigen Schlüssel der Antwort sind unverändert.
- [x] **AC-5:** GIVEN Wartendes, „Du wartest“, Zusagen und Termine (erfundene Daten) / WHEN die Seite Heute im Browser geöffnet wird / THEN stehen die Abschnitte in der Reihenfolge Überblick, „Wartet auf dich · n“, „Du wartest · n“ (mit Marke „du wartest“), „Zusagen · n“ (Zeilen „Du an {Name}“ und „{Name} an dich“, mit „bis …“ nur wenn vorhanden), „Termine heute und morgen“; Texte wörtlich wie in der Festlegung; fehlende Abschnitte erscheinen nicht.
- [x] **AC-6:** GIVEN eine Zusage auf Heute / WHEN „Erledigt“ getippt wird / THEN geht `POST /api/zusagen/{id}/erledigt` mit `erledigt: true` hin, die Zeile verschwindet, die Zahl sinkt, bei der letzten entfällt der Abschnitt; nach Neuladen bleibt sie weg. Schlägt der Aufruf fehl (z. B. 500), bleibt die Zeile und eine Hinweiskarte erscheint.
- [x] **AC-7:** GIVEN mehr als 10 Wartende / WHEN „Mehr anzeigen“ unter „Wartet auf dich“ getippt wird / THEN öffnet `#/eingang/wartet` mit eingeschaltetem „Wartet auf dich“ und ausgeschaltetem „Persönlich“ (nur wartende Unterhaltungen in der Liste); `#/eingang` allein öffnet weiterhin mit „Persönlich“.
- [x] **AC-8:** GIVEN eine Zeile in „Du wartest“ und eine Zusage mit Unterhaltung, eine nur mit Person / WHEN getippt (auf die Zeile, nicht auf „Erledigt“) / THEN führen sie zu `#/unterhaltung/<Nummer>` bzw. `#/personen/<Nummer>`.
- [x] **AC-9:** GIVEN weder Wartendes noch „Du wartest“, Zusagen oder Termine / WHEN Heute geöffnet wird / THEN steht „Gerade ist nichts offen.“ statt der Abschnitte; sonst nicht. Zusagentexte mit Zeichen wie `<b>` erscheinen als Text, nicht als HTML.
- [x] **AC-11:** GIVEN 12 offene „Du wartest“-Unterhaltungen und 12 offene Zusagen / WHEN `GET /api/heute?alle=ich_warte` bzw. `?alle=zusagen` / THEN liefert die genannte Liste alle 12 mit `mehr` falsch, die andere bleibt bei 10 mit `mehr` wahr; `alle=sonstwas` und doppeltes `alle` ergeben 400; ohne Parameter bleibt alles wie in AC-1/AC-2.
- [x] **AC-12:** GIVEN auf Heute 12 Einträge unter „Du wartest“ (und ebenso unter „Zusagen“), davon 10 sichtbar / WHEN „Mehr anzeigen“ unter dem Abschnitt getippt wird / THEN stehen an Ort und Stelle alle 12 Zeilen, der Knopf ist weg, die übrigen Abschnitte bleiben unverändert (eine zuvor abgehakte Zusage bleibt fort); schlägt der Abruf fehl, bleiben 10 Zeilen und eine Hinweiskarte erscheint; Eintrag Nr. 11 ist erreichbar.
- [x] **AC-10:** GIVEN die Kataloge / WHEN auf Vollständigkeit geprüft / THEN stehen alle neuen `web.heute.*`-Schlüssel in Deutsch und Englisch, und im Code stehen keine sichtbaren Texte.

## Dialog

### Runde 1
**Adversary:** Nachpruefung F001. Temporaerer Test (geloescht): Kette A->B->C ergibt Person C; fuer_claude=True mit Ziel nicht_fuer_claude ergibt leere Zusagen (kein 404), Betreiber sieht Ziel B; Zyklus liefert person None (eigener Test); Zusage mit Unterhaltung geht den unveraenderten ersten Zweig. Funktion _heute_zusage hat 23 Zeilen. Lauf test_heute.py + test_dienst.py: 71 passed.
**Implementierer:** keine Einwaende.

### Runde 2
**Adversary:** Zusage ohne Unterhaltung und ohne Person: _person_zeile wirft Fehler, wird gefangen, person None. Keine Regression AC-1..AC-12 (green-targeted.txt 137 passed).
**Implementierer:** -

## Herkunft der Vorbedingungen

kein Sprachprofil konfiguriert (`precondition_origins.default_lang`)

## Verdict

Confirmation:
  AC: AC-3
  Code reference: inbox/speicher.py:2748
  Evidence: Kette mit Zyklenschutz, Fehler gefangen, person None; Unterhaltungszweig unberuehrt
  Status: CONFIRMED

Confirmation:
  AC: AC-4
  Code reference: inbox/speicher.py:2765
  Evidence: fuer_claude wird an _person_zeile gereicht, kein 404
  Status: CONFIRMED

Confirmation:
  AC: AC-2
  Code reference: tests/test_heute.py:522
  Evidence: neue Tests Zusammenfuehrung und Kreis gruen
  Status: CONFIRMED

Confirmation:
  AC: AC-11
  Code reference: inbox/dienst.py:366
  Evidence: Runde 1 (BROKEN wegen F001, sonst alle ACs belegt); `alle` nur ein Wert, ungueltig oder doppelt gibt 400; im Nachlauf unveraendert
  Status: CONFIRMED

Confirmation:
  AC: AC-6
  Code reference: inbox/oberflaeche/app.js:1086
  Evidence: Runde 1; Abhaken sendet erledigt:true, Fehler laesst die Zeile stehen mit Hinweiskarte; Datei im Nachlauf unveraendert
  Status: CONFIRMED

Confirmation:
  AC: AC-7
  Code reference: inbox/oberflaeche/app.js:1140
  Evidence: Runde 1; Mehr anzeigen fuehrt zu #/eingang/wartet, Vorfilter in app.js:285; unveraendert
  Status: CONFIRMED

Confirmation:
  AC: AC-10
  Code reference: inbox/texte_de.py:300
  Evidence: Runde 1; neun web.heute.*-Schluessel in de (ab Zeile 300) und en (inbox/texte_en.py:300), Katalogtest gruen
  Status: CONFIRMED

VERDICT: VERIFIED
F001 behoben. Tests: 71 passed, 0 failed. Regressionen: keine.

## Geprüfte Dateien

- sha256:f079c9c65b6212901e744db8ba94a708393eb581cbe38eaf7456a9a1d770db7e  inbox/speicher.py
- sha256:e52d217b099f56758733dbbda2405e71eb4e7cf14d8ef6b3a6d30e0fc0292e74  tests/test_heute.py

## Prüfbasis

- base: a5d7aa1ced77bbaa7d11af9091c316bb5eaedf75
- blob:d3f024f2d2395bd487d77a3218444331c5acd9aa  inbox/speicher.py
- blob:9a2b94f877d51ee9dea1f122e2d6202cd3ae4b48  tests/test_heute.py
- fp:78440841e2702d343ed53ab79d6386495a9ea2f2b78d22c6d1fcfc51acdea77d  inbox/speicher.py
- fp:f0a904a9db223fcb9684f3c89694546fdd6db2b129d7840d4b3a056e46ce170f  tests/test_heute.py

## Geprüfte Dateien

- sha256:fd354a6b55ca794e25198270f38c517af7ace0ccff265ab77459c7b6b6411b49  inbox/dienst.py
- sha256:06d3e90cadf8b9dea6451d0b82b84f60db4d3b5b5c5eac6e81e254c63447ae91  inbox/oberflaeche/app.js
- sha256:f079c9c65b6212901e744db8ba94a708393eb581cbe38eaf7456a9a1d770db7e  inbox/speicher.py
- sha256:1b6ade3591f994cec573966b5069bbf9f4047fb91a700ee3299bb2860c03ef39  inbox/texte_de.py
- sha256:e52d217b099f56758733dbbda2405e71eb4e7cf14d8ef6b3a6d30e0fc0292e74  tests/test_heute.py

## Prüfbasis

- base: a5d7aa1ced77bbaa7d11af9091c316bb5eaedf75
- blob:df0682d1bb4cc421291181daa0817f2ffd117429  inbox/dienst.py
- blob:77b93869ca4be8d7a65748227a1cc4d8a6253842  inbox/oberflaeche/app.js
- blob:d3f024f2d2395bd487d77a3218444331c5acd9aa  inbox/speicher.py
- blob:f60cf5a56f868532ac7c653b7f8d58220cb87dd5  inbox/texte_de.py
- blob:9a2b94f877d51ee9dea1f122e2d6202cd3ae4b48  tests/test_heute.py
- fp:112fe2f98305bd3bc10b27bc14eaee4e11c69a4625ed43a7f77e840267af9330  inbox/dienst.py
- fp:86c924c5b9c317111439bac0511634153d2194aa0e6f659170ce3ac08bb34949  inbox/oberflaeche/app.js
- fp:78440841e2702d343ed53ab79d6386495a9ea2f2b78d22c6d1fcfc51acdea77d  inbox/speicher.py
- fp:06521dcf95db9dd993349f767bf3cd9384c931b0674cfdf1ba8ccf554c6094d4  inbox/texte_de.py
- fp:f0a904a9db223fcb9684f3c89694546fdd6db2b129d7840d4b3a056e46ce170f  tests/test_heute.py

## Geprüfte Dateien

- sha256:fd354a6b55ca794e25198270f38c517af7ace0ccff265ab77459c7b6b6411b49  inbox/dienst.py
- sha256:ce19bb311d430e0671c1c6f059789a34f25b00cf4006aeb1b30c419baf9e71fb  inbox/oberflaeche/app.js
- sha256:f079c9c65b6212901e744db8ba94a708393eb581cbe38eaf7456a9a1d770db7e  inbox/speicher.py
- sha256:1b6ade3591f994cec573966b5069bbf9f4047fb91a700ee3299bb2860c03ef39  inbox/texte_de.py
- sha256:e52d217b099f56758733dbbda2405e71eb4e7cf14d8ef6b3a6d30e0fc0292e74  tests/test_heute.py

## Prüfbasis

- base: a5d7aa1ced77bbaa7d11af9091c316bb5eaedf75
- blob:df0682d1bb4cc421291181daa0817f2ffd117429  inbox/dienst.py
- blob:a4f41cf76e9667f541681c9f947b456c6d165ecd  inbox/oberflaeche/app.js
- blob:d3f024f2d2395bd487d77a3218444331c5acd9aa  inbox/speicher.py
- blob:f60cf5a56f868532ac7c653b7f8d58220cb87dd5  inbox/texte_de.py
- blob:9a2b94f877d51ee9dea1f122e2d6202cd3ae4b48  tests/test_heute.py
- fp:112fe2f98305bd3bc10b27bc14eaee4e11c69a4625ed43a7f77e840267af9330  inbox/dienst.py
- fp:ca757e0304c3bd41030826214cec2fb0c0bd084ea65dbfa6cbaa924df78aa49a  inbox/oberflaeche/app.js
- fp:78440841e2702d343ed53ab79d6386495a9ea2f2b78d22c6d1fcfc51acdea77d  inbox/speicher.py
- fp:06521dcf95db9dd993349f767bf3cd9384c931b0674cfdf1ba8ccf554c6094d4  inbox/texte_de.py
- fp:f0a904a9db223fcb9684f3c89694546fdd6db2b129d7840d4b3a056e46ce170f  tests/test_heute.py
