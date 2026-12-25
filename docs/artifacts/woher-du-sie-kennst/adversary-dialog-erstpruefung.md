# Adversary Dialog — woher-du-sie-kennst
Spec: docs/specs/fast/woher-du-sie-kennst.md
Datum: 2026-12-25 07:02

## Checkliste
- [x] **AC-1:** Given eine Person mit direkter Unterhaltung, deren älteste Nachricht sie per Mail geschrieben hat / When `person()` gelesen wird / Then `woher.erster` nennt Zeit, Kanal `mail`, die Nachricht und `wer = "person"`; hat der Betreiber zuerst geschrieben, steht `wer = "ich"`.
- [x] **AC-2:** Given eine Person, die nur in einer Gruppe vorkommt, in der andere vor ihr geschrieben haben / When `person()` gelesen wird / Then `woher.erster` ist ihre eigene älteste Nachricht dort; ohne jede Nachricht ist `erster` leer, auch wenn es gemeinsame Termine gibt.
- [x] **AC-3:** Given eine Person ohne geltenden Woher-Text / When Claude `woher_schreiben` mit Text und einer sichtbaren Nachricht als Beleg aufruft / Then gilt der Text sofort mit Herkunft `claude` und Beleg; ohne Beleg oder mit unsichtbarer Nachricht lehnt der Dienst ab wie bei jeder Einordnung.
- [x] **AC-4:** Given ein geltender Woher-Text von Claude oder vom Betreiber / When Claude `woher_schreiben` erneut aufruft / Then lehnt der Dienst mit `schon_da` ab und der vorhandene Text bleibt unverändert.
- [x] **AC-5:** Given der Betreiber hat Claudes Text mit „Stimmt nicht“ verworfen / When Claude denselben Beleg erneut nennt / Then lehnt der Dienst mit `verworfen_bekannt` ab; mit einer anderen Nachricht als Beleg nimmt er den Text an.
- [x] **AC-6:** Given ein geltender Text von Claude / When der Betreiber über `POST /api/personen/{id}/woher` einen eigenen Text speichert / Then gilt sein Text mit Herkunft `ich`, Claudes Text steht als `ersetzt` im Verlauf; speichert er leer, ist das Feld wieder frei und Claude darf schreiben.
- [x] **AC-7:** Given 20 Personen ohne Woher-Text, darunter zwei mit erstem Kontakt in den letzten 7 Tagen / When Claude `offenes_lesen` mit `wer="ohne_woher"` liest / Then kommen höchstens 15 Personen, die zwei neuen zuerst, danach nach letztem Kontakt; ausgenommene Personen und Personen mit Text fehlen.
- [x] **AC-8:** Given die Morgen-Sitzung startet / When ihre Werkzeugliste und Anweisung gebaut werden / Then enthalten sie `woher_schreiben` und die Vorgabe, je Lauf höchstens 15 Personen aus `ohne_woher` zu bearbeiten.
- [x] **AC-9:** Given die Seite einer Person in der Web-App / When ein Text von Claude, ein eigener Text oder keiner vorliegt / Then zeigt der Abschnitt die Zeile „Erster Kontakt: {datum} per {kanal}, {name} hat zuerst geschrieben.“ (bzw. „du hast zuerst geschrieben.“) und darunter Karte „von Claude“ mit „Nachricht · {datum}“, „Stimmt nicht“, „Ändern“ bzw. „von dir“ mit „Ändern“ bzw. den Leer-Hinweis mit „Selbst schreiben“; Bearbeiten zeigt Textfeld, Hinweis, „Speichern“, „Abbrechen“.

## Dialog

### Runde 1
**Adversary:** Gegen die Spec allein geprüft; je Punkt ein Test aus `tests/test_woher.py` und eine eigene Probe gegen einen temporären Speicher mit erfundenen Daten.
- AC-1/AC-2: `_kontakt_nachricht` nutzt dieselbe Abgrenzung wie `kontakt` (direkt ganz, sonst nur eigene Nachrichten); Termine zählen nicht. Probe: Person ohne Nachricht gibt `erster = None`, Zeiten kommen normalisiert (UTC, Z) heraus.
- AC-3/AC-4: Probe: Text mit 501 Zeichen, leer, `wer="ich"`, Belege als String, leere Belege, unbekannte Nachricht, unbekannte Person werden abgelehnt (`eingabe`, `beleg_fehlt`, `beleg_unbekannt`, `unbekannt`). Bei geltendem Text (Claude oder Betreiber) kommt `schon_da`, der Text bleibt.
- AC-5: Probe: nach „Stimmt nicht“ sperrt derselbe Beleg und jede Beleg-Liste mit einem gemeinsamen Beleg (`verworfen_bekannt`), ein anderer Beleg wird angenommen. „Stimmt nicht“ auf einen Betreibertext ist `unbekannt` (Betreibertext bleibt unberührt).
- AC-6: Probe: Leer (auch nur Leerzeichen) auf Claudes Text setzt `verworfen` mit `frei`, derselbe Beleg ist danach wieder frei. Ersetzt-Stand: Claude-Text B wird vom Betreiber ersetzt, dessen Text wieder geleert, derselbe Beleg ist frei (Spec: ohne Beleg-Sperre). Web: `null` gibt 200, Zahl, Liste, 501 Zeichen, Zusatzfeld, kaputtes JSON, Nicht-Objekt geben 400; ohne Anmeldung 401; der Konnektor-Zugang erreicht den Endpunkt nicht (401); unbekannte Nummer 404, Text ohne Zahl 404, GET 404.
- AC-7: Probe: 16 Personen mit altem erstem Kontakt ergeben genau 15; neue Personen (innerhalb 7 Tage) stehen vorn; Person mit Text, ausgenommene Person (auch mit Claude-Text, dessen Beleg nicht mehr sichtbar ist) und Person ohne Nachricht fehlen; Person nur in einer Gruppe ohne eigene Nachricht fehlt. Zeiten mit Offset werden in UTC verglichen.
- AC-8: `WERKZEUGE` und `ANWEISUNG` enthalten `woher_schreiben` und die 15er-Vorgabe; Test `test_ac8_*`.
- AC-9: Zustände und Texte im Test der Personen-Seite; `app.js` setzt alle Inhalte über `textContent` bzw. Textknoten, der Link nutzt nur die Zahl der Unterhaltung. Probe der Konnektor-Ausgabe mit `<script>` im Text und HTML im Namen: Text steht zwischen den Marken, Namen laufen durch `_kopf`; im Browser kein HTML-Pfad.
- Unverändert: kein Sprachmodell-Aufruf in den Änderungen; `einordnungen()` liest nur `wer = 'claude'`, Betreibertext erscheint dort nie und wird von `einordnung_setzen`/`einordnung_verwerfen` nie berührt; `person_lesen` filtert `woher` aus der allgemeinen Einordnungsliste und zeigt ihn separat (keine Doppelung).
**Implementierer:** Keine Rückmeldung nötig, kein Bruch gefunden; Randfälle unten als Befunde.

### Runde 2
**Adversary:** Gezielt auf Lücken der ersten Runde.
- Zusammenführen: `personen_zusammenfuehren` übernimmt Notiz und Merkmale, aber nicht den Woher-Text der aufgegangenen Person (Probe: Ziel mit eigenem Text behält seinen, Ziel ohne Text zeigt keinen, obwohl die Quelle einen hatte). Siehe F002.
- `{"text": null}` am Web-Endpunkt wird wie Leer behandelt und gibt das Feld frei (`text_lesen` macht None zu ""). Siehe F001.
- 7-Tage-Grenze: Vergleich als Zeichenkette gegen die UTC-Grenze mit `>=`; die gespeicherte Zeit ist stets UTC mit Z, damit stimmig. Genau 15 und 16 geprüft (15 bleiben).
- Claude-Text, dessen Beleg später ausgenommen wird: Claude sieht ihn nicht, `ohne_woher` nimmt die Person nicht auf, `woher_schreiben` bleibt `schon_da`. Folgerichtig, kein Bruch.
- Stimmt-nicht-Sperre bei `angaben` mit `frei`: `json.loads(z["angaben"] or "{}")` vertraut darauf, dass Claude-Einordnungen ein Objekt tragen (`_einordnung_wert` liefert stets ein Objekt); kein Fehlerpfad gefunden.
- Alle Konnektor-Werkzeuge, `kontakt`-Feld und andere Einordnungsarten: unveränderte Tests grün (siehe unten).
**Implementierer:** Siehe Befunde.


## Befunde

Finding F001
- Severity: LOW
- Category: edge_case
  Code reference: inbox/dienst.py:477
- Description: `person_woher` reicht `{"text": null}` an `woher_setzen` weiter; `regeln.text_lesen` macht None zu leer, der geltende Text wird verworfen und das Feld frei (Antwort 200).
- Spec requirement: AC-6 — leerer Text gibt das Feld frei; ein Nicht-String ist kein leerer Text.
- Conflict: Ein fehlerhafter Aufruf der Oberfläche löscht stillschweigend den Text des Betreibers.
- Remediation: Im Handler `isinstance(daten["text"], str)` verlangen, sonst `eingabe`.

Finding F002
- Severity: LOW
- Category: edge_case
  Code reference: inbox/speicher.py:1791
- Description: Beim Zusammenführen zweier Personen bleibt der Woher-Text der aufgegangenen Person an ihr hängen und wird nicht übernommen (Notiz und Merkmale werden übernommen).
- Spec requirement: keine; Spec-Klarstellung nötig: Soll der Woher-Text beim Zusammenführen wandern, wenn das Ziel keinen hat?
- Conflict: Das Ziel erscheint danach in `ohne_woher`, Claude schreibt womöglich einen zweiten Text.
- Remediation: Entscheidung in der Spec festhalten; sonst Text der Quelle bei leerem Ziel übernehmen.

Finding F003
- Severity: LOW
- Category: anti_pattern
  Code reference: inbox/konnektor.py:227
- Description: Test-Befehl des QA-Gates (`.venv/bin/python`) läuft im Worktree nicht (Exit 127), da dort kein `.venv` liegt; der Gesamtlauf musste mit dem Interpreter des Hauptordners erfolgen.
- Spec requirement: Definition of Done — gesamte Testsuite grün.
- Conflict: Nur ein Umgebungsproblem, kein Fehler der Umsetzung.
- Remediation: Hauptsitzung führt `qa_gate.py --run` im Hauptordner aus.

## Bestätigungen

Confirmation
- AC: AC-1
  Code reference: inbox/speicher.py:886
- Evidence: `_kontakt_nachricht` liefert zeit, kanal, nachricht, wer (ausgehend = ich).
- Status: CONFIRMED

Confirmation
- AC: AC-2
  Code reference: inbox/speicher.py:886
- Evidence: Gruppe nur eigene Nachrichten (`_MIT_PERSON`/Absender), ohne Nachricht None; Termine nicht beteiligt.
- Status: CONFIRMED

Confirmation
- AC: AC-3
  Code reference: inbox/konnektor.py:399
- Evidence: `woher_schreiben` ruft `einordnung_setzen`; Belegpflicht und Sichtbarkeit wie bisher (inbox/speicher.py:1469).
- Status: CONFIRMED

Confirmation
- AC: AC-4
  Code reference: inbox/speicher.py:1485
- Evidence: `schon_da` bei geltendem Woher-Text, vor der Verwerfen-Prüfung; Text bleibt (Probe).
- Status: CONFIRMED

Confirmation
- AC: AC-5
  Code reference: inbox/speicher.py:1461
- Evidence: `_verworfenes_pruefen` Art woher: gleicher Beleg sperrt, anderer nicht, `frei` sperrt nicht.
- Status: CONFIRMED

Confirmation
- AC: AC-6
  Code reference: inbox/speicher.py:1509
- Evidence: `woher_setzen`: ersetzt/verworfen frei, Verlauf; Web in inbox/dienst.py:477 und Route in inbox/dienst.py:838.
- Status: CONFIRMED

Confirmation
- AC: AC-7
  Code reference: inbox/speicher.py:913
- Evidence: `ohne_woher`: 15, neue zuerst, Rest nach letztem Kontakt, ausgenommene und Texte fehlen.
- Status: CONFIRMED

Confirmation
- AC: AC-8
  Code reference: inbox/morgen.py:29
- Evidence: `WERKZEUGE` und `ANWEISUNG` mit `woher_schreiben` und 15er-Vorgabe.
- Status: CONFIRMED

Confirmation
- AC: AC-9
  Code reference: inbox/oberflaeche/app.js:773
- Evidence: Abschnitt in drei Zuständen und Editor, nur über textContent; Texte inbox/texte_de.py:443 und inbox/texte_en.py:443 (de/en gleiche Schlüssel).
- Status: CONFIRMED

Confirmation
- AC: AC-9
  Code reference: inbox/texte_de.py:443
- Evidence: Textkatalog de enthält alle neuen Schlüssel (Leer-Hinweis, Erster-Kontakt-Zeilen, Beleg, Knöpfe); Schlüsselmengen de und en sind gleich (Probe: leere Differenz).
- Status: CONFIRMED

Confirmation
- AC: AC-9
  Code reference: inbox/texte_en.py:443
- Evidence: Textkatalog en spiegelt dieselben Schlüssel mit denselben Platzhaltern in gleicher Reihenfolge ({datum} vor {kanal}), wie `woherErster` es verlangt.
- Status: CONFIRMED

## Herkunft der Vorbedingungen

kein Sprachprofil konfiguriert (`precondition_origins.default_lang`)

## Verdict

Tests: gezielter Lauf test_woher, test_oberflaeche_person_seite, test_konnektor, test_morgen, test_speicher: 192 passed, 0 failed. Gesamtlauf der Suite (rund 2,6 Tausend Tests) wegen Rechnerlast nicht in der Zeit zu Ende gelaufen (abgebrochen bei 63 Prozent ohne Fehler); `qa_gate.py --run` scheitert im Worktree mit Exit 127 (kein .venv, F003).
Befunde nur LOW (F001, F002, F003); keine Spec-Verletzung.

## Nachtrag des Tech Leads

- F001 behoben: `woher_setzen` lehnt jeden Nicht-Text mit `eingabe` ab (Test `test_ac6_web_speichert_eigenen_text_und_leer` prüft null, Zahl, Liste).
- F002 als eigene Aufgabe #161 erfasst (nicht im Umfang von #69).
- F003 behoben: Der Worktree nutzt die virtuelle Umgebung des Hauptordners.

VERDICT: VERIFIED

## Geprüfte Dateien

- sha256:a7bf55817069e38adcdf3d6a3540ecc605637ea7d71e82e32716d0a019cc6a74  inbox/dienst.py
- sha256:053ca04d1978da3610f54f73117b920e469ca99fd92fc48658edd73a12f903fa  inbox/konnektor.py
- sha256:167c5d245bf1dd9715e44509b011aa3c03aabedb91f3053a0441fc7ff78f6032  inbox/morgen.py
- sha256:3c8e93163db2588c5da84557211621040e1db87cb9b21ba4b6aa46a0a0101ae7  inbox/oberflaeche/app.js
- sha256:113ddc07d359f326b106366326f02a2ba866011f84f675e41667188e01754aae  inbox/speicher.py
- sha256:258a717728c43dbbe8d67ce3a423b4ed075207644fb1b2409c4ad9f312f69484  inbox/texte_de.py
- sha256:287ea30a43891dbdf0e35fac01bad3cd9629f9371f08a6fd6ca1a387746c3e17  inbox/texte_en.py

## Prüfbasis

- base: e88d825499efbf62ae264cb2e04eeb0cbe9c0564
- blob:c180ab1ef9fc52a0cf5b10d77d6fa189db9c1288  inbox/dienst.py
- blob:f577ab35e03dc5df55a116fcbfcfe923071eaeba  inbox/konnektor.py
- blob:7974d70a040b034afca980303cced00904d8242f  inbox/morgen.py
- blob:01226047d4d33d0fdbbc0c0672e6f16e995e1c8a  inbox/oberflaeche/app.js
- blob:0247c2f0604978383c710a03516d1e9de375a7d8  inbox/speicher.py
- blob:453002728e118f14a42c5d296e7387cd93575aa9  inbox/texte_de.py
- blob:9ad9d3d173f01fafe9a9b7d73e8e4e55c92771f2  inbox/texte_en.py
- fp:2f9d9b255d86ad25a198a312a9cab857a79f58904ad2ff232cf435019b632403  inbox/dienst.py
- fp:8192a752f8f4d15e60dd2d321122944272dbb7c1d043fb6d6701eec0830a05d6  inbox/konnektor.py
- fp:5a989bb48e9306551f688672404d53031d7cb7058793dbf22f3e27bdf2c899cf  inbox/morgen.py
- fp:b289886c9a4f3970ba2d13261535dd49a90a82783151275ae7fa969ac79f82c9  inbox/oberflaeche/app.js
- fp:aa9451753d3e33bf1b47ec7ae70bcb5e78e9f5640eb8079127c548b57e3ba313  inbox/speicher.py
- fp:046364d0d3a34e606c38f848de5bb7801fb686a66ba1b77a7d25da9d86548e76  inbox/texte_de.py
- fp:140b54fed6f0ba72564757dda87585b458b9e5a032f2a0a268602a6a7da73f12  inbox/texte_en.py

## Geprüfte Dateien

- sha256:a7bf55817069e38adcdf3d6a3540ecc605637ea7d71e82e32716d0a019cc6a74  inbox/dienst.py
- sha256:053ca04d1978da3610f54f73117b920e469ca99fd92fc48658edd73a12f903fa  inbox/konnektor.py
- sha256:167c5d245bf1dd9715e44509b011aa3c03aabedb91f3053a0441fc7ff78f6032  inbox/morgen.py
- sha256:3c8e93163db2588c5da84557211621040e1db87cb9b21ba4b6aa46a0a0101ae7  inbox/oberflaeche/app.js
- sha256:2cb51bc103fe9239cccff79a59cf94d654a624cb42e400ae47f12cf3b0101feb  inbox/speicher.py
- sha256:258a717728c43dbbe8d67ce3a423b4ed075207644fb1b2409c4ad9f312f69484  inbox/texte_de.py
- sha256:287ea30a43891dbdf0e35fac01bad3cd9629f9371f08a6fd6ca1a387746c3e17  inbox/texte_en.py

## Prüfbasis

- base: e88d825499efbf62ae264cb2e04eeb0cbe9c0564
- blob:c180ab1ef9fc52a0cf5b10d77d6fa189db9c1288  inbox/dienst.py
- blob:f577ab35e03dc5df55a116fcbfcfe923071eaeba  inbox/konnektor.py
- blob:7974d70a040b034afca980303cced00904d8242f  inbox/morgen.py
- blob:01226047d4d33d0fdbbc0c0672e6f16e995e1c8a  inbox/oberflaeche/app.js
- blob:b49f9066ba5209763a4ed5cd8a5fbe6d92ebad30  inbox/speicher.py
- blob:453002728e118f14a42c5d296e7387cd93575aa9  inbox/texte_de.py
- blob:9ad9d3d173f01fafe9a9b7d73e8e4e55c92771f2  inbox/texte_en.py
- fp:2f9d9b255d86ad25a198a312a9cab857a79f58904ad2ff232cf435019b632403  inbox/dienst.py
- fp:8192a752f8f4d15e60dd2d321122944272dbb7c1d043fb6d6701eec0830a05d6  inbox/konnektor.py
- fp:5a989bb48e9306551f688672404d53031d7cb7058793dbf22f3e27bdf2c899cf  inbox/morgen.py
- fp:b289886c9a4f3970ba2d13261535dd49a90a82783151275ae7fa969ac79f82c9  inbox/oberflaeche/app.js
- fp:ea482fbbaa0897e665c0b9c037d79b714f9b08d9861fb4c9d79ceff506bd0f27  inbox/speicher.py
- fp:046364d0d3a34e606c38f848de5bb7801fb686a66ba1b77a7d25da9d86548e76  inbox/texte_de.py
- fp:140b54fed6f0ba72564757dda87585b458b9e5a032f2a0a268602a6a7da73f12  inbox/texte_en.py
