# Adversary Dialog — woher-du-sie-kennst
Spec: docs/specs/fast/woher-du-sie-kennst.md
Datum: 2026-12-25 08:34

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
**Adversary:** Nachprüfung nach Rebase auf neuen Hauptstand (#118 stil_lesen). Diff gegen origin/main gelesen: in inbox/konnektor.py bleibt stil_lesen (Funktion Zeile 230, Eintrag im Verzeichnis Zeile 532, je 2 Treffer wie auf main) und kommt woher_schreiben (Zeile 533) hinzu; Reihenfolge STIL dann WOHER stimmt mit den Listen in tests/test_konnektor.py überein. Morgen-Sitzung: WERKZEUGE enthält woher_schreiben, stil_lesen wurde nicht verändert, Anweisung nennt höchstens 15 Personen. Textkatalog: Werkzeugtexte stil_lesen und woher_schreiben in de und en vorhanden, test_texte grün. person_lesen/offenes_lesen (ohne_woher) unverändert gegenüber der ersten Prüfung. Lauf der sechs Testdateien: 179 bestanden, 0 fehlgeschlagen, 0 übersprungen.
**Implementierer:** Keine Gegenrede; kein Befund. Keine Wechselwirkung #118 und #69 gefunden: stil_lesen ist nur lesend und steht nicht in der Morgen-Liste, woher_schreiben berührt das Stilprofil nicht.

### Runde 2
**Adversary:** Nicht nötig (niedriges Risiko, eine Runde laut Auftrag); jede AC mit Beleg unten.
**Implementierer:** -

Confirmation: AC-1 / AC-2
  Code reference: inbox/speicher.py:926
  Evidence: erster Kontakt und ohne_woher unverändert, tests/test_woher.py grün.
  Status: CONFIRMED
Confirmation: AC-3 / AC-4 / AC-5
  Code reference: inbox/speicher.py:1518
  Evidence: woher_schreiben mit Ablehnungen, Tests grün.
  Status: CONFIRMED
Confirmation: AC-3
  Code reference: inbox/konnektor.py:418
  Evidence: Werkzeug woher_schreiben neben stil_lesen (Zeile 230, 533 Verzeichnis); Konfliktauflösung verliert nichts.
  Status: CONFIRMED
Confirmation: AC-7
  Code reference: inbox/konnektor.py:266
  Evidence: _ohne_woher und OFFEN_ARTEN mit ohne_woher erhalten.
  Status: CONFIRMED
Confirmation: AC-6
  Code reference: inbox/dienst.py:502
  Evidence: POST /api/personen/{id}/woher vorhanden, Route registriert.
  Status: CONFIRMED
Confirmation: AC-8
  Code reference: inbox/morgen.py:30
  Evidence: woher_schreiben in WERKZEUGE, Anweisung mit 15er-Grenze.
  Status: CONFIRMED
Confirmation: AC-9
  Code reference: inbox/oberflaeche/app.js:778
  Evidence: woherErster und Karte vorhanden, test_oberflaeche_person_seite grün.
  Status: CONFIRMED
Confirmation: AC-9
  Code reference: inbox/texte_de.py:239
  Evidence: Katalog de vollständig (web.person.woher_*, woher_schreiben).
  Status: CONFIRMED
Confirmation: AC-9
  Code reference: inbox/texte_en.py:239
  Evidence: Katalog en deckungsgleich, test_texte grün.
  Status: CONFIRMED

Befunde: keine (F-Liste leer).

## Herkunft der Vorbedingungen

kein Sprachprofil konfiguriert (`precondition_origins.default_lang`)

## Verdict

VERDICT: VERIFIED

## Geprüfte Dateien

- sha256:4bf1d7ebde16b9f9b3d7d13447262460bdb2e4304f7b5961d81b739c46554ba7  inbox/dienst.py
- sha256:d361ad0b47ace78501b1d22c8b9f8f76a1839c894b113bfb5919ce1d5fd472c5  inbox/konnektor.py
- sha256:167c5d245bf1dd9715e44509b011aa3c03aabedb91f3053a0441fc7ff78f6032  inbox/morgen.py
- sha256:8988b7bf1004a78eadf07e221c445c1f55a04fadc1c6196f19366c4f6f89e741  inbox/oberflaeche/app.js
- sha256:419fdae70efc168e355c804fa672c23705b41837b7aac0d389ee6ac733666359  inbox/speicher.py
- sha256:f7d324711ad58996bf2466865ef907033785145c50c8d762ab1ebf9f732ad850  inbox/texte_de.py
- sha256:3cccce002e295419486d796342a771fb36c003ea6af4bad6d80610418d1fb839  inbox/texte_en.py

## Prüfbasis

- base: 54ad63ca763b0fa1b6198b00bc7f625b9790777a
- blob:face3fec1d7f5af3d02a0b56692713b3aa1bbb3f  inbox/dienst.py
- blob:c0dd2391c404142f46c350d32ed58722db65609c  inbox/konnektor.py
- blob:7974d70a040b034afca980303cced00904d8242f  inbox/morgen.py
- blob:3fe92102aa6f23c63b4fcb1d05f648f08d04f7f4  inbox/oberflaeche/app.js
- blob:169813f6b21d04014a01734f4124205e61845323  inbox/speicher.py
- blob:7c2927ace858d3dbcc04863d2063bdc43fa95bef  inbox/texte_de.py
- blob:3d95b9794de7ce19350392f6f74b55fbdc352fdb  inbox/texte_en.py
- fp:2f9d9b255d86ad25a198a312a9cab857a79f58904ad2ff232cf435019b632403  inbox/dienst.py
- fp:8192a752f8f4d15e60dd2d321122944272dbb7c1d043fb6d6701eec0830a05d6  inbox/konnektor.py
- fp:5a989bb48e9306551f688672404d53031d7cb7058793dbf22f3e27bdf2c899cf  inbox/morgen.py
- fp:b289886c9a4f3970ba2d13261535dd49a90a82783151275ae7fa969ac79f82c9  inbox/oberflaeche/app.js
- fp:ea482fbbaa0897e665c0b9c037d79b714f9b08d9861fb4c9d79ceff506bd0f27  inbox/speicher.py
- fp:046364d0d3a34e606c38f848de5bb7801fb686a66ba1b77a7d25da9d86548e76  inbox/texte_de.py
- fp:140b54fed6f0ba72564757dda87585b458b9e5a032f2a0a268602a6a7da73f12  inbox/texte_en.py
