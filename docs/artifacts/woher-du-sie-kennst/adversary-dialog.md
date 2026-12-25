# Adversary Dialog — woher-du-sie-kennst
Spec: docs/specs/fast/woher-du-sie-kennst.md
Datum: 2026-12-25 09:07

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
**Adversary:** Konfliktmarker gesucht (keine), personWoher/personEinordnungen/personNotiz vorhanden, app.css-Diff nur Woher-Block angehängt, #90-Notiz-CSS erhalten. Doppelanzeige: Woher-Eintrag wird von eintraege() nicht geliefert. Gezielte Läufe: 735 passed (inkl. test_woher, test_oberflaeche_person_seite, #90-Tests, Browser chromium/firefox/webkit). Rest der Suite ohne Browser-Dateien: 1613 passed, 41 skipped (flock fehlt, nur Linux). Der qa_gate-Gesamtlauf wurde wegen Rechnerlast mit abgeschnittener Ausgabe beendet, daher die zwei Teilläufe.
**Implementierer:** n/a (automatische Nachprüfung)

### Runde 2
**Adversary:** Zweite Runde: Randfälle geprüft: Notiz-Karte und Woher-Karte teilen keine data-eintrag-Ids (Woher nutzt id der Einordnung über verwerfen, nicht data-eintrag); leerer Text gibt Feld frei (speicher.py:1522 ff.); Katalog-Test de/en grün. Keine Regression gefunden.
**Implementierer:** n/a

Confirmation:
  AC: AC-1
  Code reference: inbox/speicher.py:910
  Evidence: _woher() liefert erster aus der Nulllinie (wer ich/person); tests/test_woher.py grün
  Status: CONFIRMED

Confirmation:
  AC: AC-2
  Code reference: inbox/speicher.py:926
  Evidence: Nulllinie nur eigene Nachrichten in Gruppen, ohne Nachricht leer; Tests grün
  Status: CONFIRMED

Confirmation:
  AC: AC-3
  Code reference: inbox/konnektor.py:418
  Evidence: woher_schreiben reicht Text und Belege an den Speicher; Belegpflicht über einordnung_setzen (speicher.py:1518)
  Status: CONFIRMED

Confirmation:
  AC: AC-4
  Code reference: inbox/speicher.py:1500
  Evidence: schon_da bei geltendem Text, Test grün
  Status: CONFIRMED

Confirmation:
  AC: AC-5
  Code reference: inbox/speicher.py:1477
  Evidence: verworfen_bekannt bei gleichem Beleg, anderer Beleg angenommen
  Status: CONFIRMED

Confirmation:
  AC: AC-6
  Code reference: inbox/dienst.py:502
  Evidence: POST /api/personen/{id}/woher (Route dienst.py:863) ruft speicher.woher_setzen (speicher.py:1522): ersetzt, leer verwirft
  Status: CONFIRMED

Confirmation:
  AC: AC-7
  Code reference: inbox/speicher.py:930
  Evidence: ohne_woher: max 15, neue zuerst, Text/ausgenommene fehlen; konnektor-Beschreibung texte_de.py:191
  Status: CONFIRMED

Confirmation:
  AC: AC-8
  Code reference: inbox/morgen.py:30
  Evidence: WERKZEUGE enthält woher_schreiben, Anweisung morgen.py:42 nennt 15 je Lauf
  Status: CONFIRMED

Confirmation:
  AC: AC-9
  Code reference: inbox/oberflaeche/app.js:899
  Evidence: personWoher zeigt Zeile, Karten, Editor; Texte in inbox/texte_de.py:240 und inbox/texte_en.py:240 (Katalog de/en vollständig, Tests grün); Browser-Tests der Personen-Seite in chromium/firefox/webkit grün
  Status: CONFIRMED

Confirmation:
  AC: AC-9
  Code reference: inbox/oberflaeche/app.js:928
  Evidence: Konfliktauflösung: personEinordnungen beginnt mit personWoher, #90-Merkmale/Zusammenfassungen unverändert; personNotiz (app.js:961) separat eingebunden (app.js:1032-1033); keine Konfliktmarker in app.js/app.css
  Status: CONFIRMED

Confirmation:
  AC: AC-9
  Code reference: inbox/speicher.py:1661
  Evidence: eintraege liest nur zusage/notiz/merkmal, daher kein Woher-Text doppelt
  Status: CONFIRMED


Confirmation:
  AC: AC-9
  Code reference: inbox/texte_de.py:240
  Evidence: deutsche Woher-Texte im Katalog
  Status: CONFIRMED

Confirmation:
  AC: AC-9
  Code reference: inbox/texte_en.py:240
  Evidence: englische Woher-Texte, Katalogtest de/en grün
  Status: CONFIRMED

## Herkunft der Vorbedingungen

kein Sprachprofil konfiguriert (`precondition_origins.default_lang`)

## Verdict

VERDICT: VERIFIED
Tests: 2348 passed (Teilläufe), 0 failed, 41 übersprungen (flock, nur Linux)
Checklist: 9/9 points proven

## Geprüfte Dateien

- sha256:4bf1d7ebde16b9f9b3d7d13447262460bdb2e4304f7b5961d81b739c46554ba7  inbox/dienst.py
- sha256:d361ad0b47ace78501b1d22c8b9f8f76a1839c894b113bfb5919ce1d5fd472c5  inbox/konnektor.py
- sha256:167c5d245bf1dd9715e44509b011aa3c03aabedb91f3053a0441fc7ff78f6032  inbox/morgen.py
- sha256:cbb12f5ace6222e75f5d219cce324e4873f69bfc99b0180224903fc26ebb0c47  inbox/oberflaeche/app.js
- sha256:e84af1c4f1f1e38da2ddb2667a741bef546146a9309c75bed833b15f6c30796d  inbox/speicher.py

## Prüfbasis

- base: bdb1c7f0a1ce7f97ff0550461c3b8e5a5c160ee6
- blob:face3fec1d7f5af3d02a0b56692713b3aa1bbb3f  inbox/dienst.py
- blob:c0dd2391c404142f46c350d32ed58722db65609c  inbox/konnektor.py
- blob:7974d70a040b034afca980303cced00904d8242f  inbox/morgen.py
- blob:bb629f028d2dd057b57754c8e6939cd027bd3bcb  inbox/oberflaeche/app.js
- blob:613f1fefa8ba75d51f3d6a837b421e1bfd2089db  inbox/speicher.py
- fp:2f9d9b255d86ad25a198a312a9cab857a79f58904ad2ff232cf435019b632403  inbox/dienst.py
- fp:8192a752f8f4d15e60dd2d321122944272dbb7c1d043fb6d6701eec0830a05d6  inbox/konnektor.py
- fp:5a989bb48e9306551f688672404d53031d7cb7058793dbf22f3e27bdf2c899cf  inbox/morgen.py
- fp:44c9fa52002821b1dabefc706a7e58c4f9fc14e405f6a61573100275a670d1c6  inbox/oberflaeche/app.js
- fp:ea482fbbaa0897e665c0b9c037d79b714f9b08d9861fb4c9d79ceff506bd0f27  inbox/speicher.py

## Geprüfte Dateien

- sha256:4bf1d7ebde16b9f9b3d7d13447262460bdb2e4304f7b5961d81b739c46554ba7  inbox/dienst.py
- sha256:d361ad0b47ace78501b1d22c8b9f8f76a1839c894b113bfb5919ce1d5fd472c5  inbox/konnektor.py
- sha256:167c5d245bf1dd9715e44509b011aa3c03aabedb91f3053a0441fc7ff78f6032  inbox/morgen.py
- sha256:cbb12f5ace6222e75f5d219cce324e4873f69bfc99b0180224903fc26ebb0c47  inbox/oberflaeche/app.js
- sha256:e84af1c4f1f1e38da2ddb2667a741bef546146a9309c75bed833b15f6c30796d  inbox/speicher.py
- sha256:67e2a1b1503c863a7015d3bfbe83558c755e7bc31931d96b55245c39f89e5679  inbox/texte_de.py
- sha256:9df219ad39a80adc748b58222fee5a9b7cab5cf86c1452fd545fc71413b0c0d0  inbox/texte_en.py

## Prüfbasis

- base: bdb1c7f0a1ce7f97ff0550461c3b8e5a5c160ee6
- blob:face3fec1d7f5af3d02a0b56692713b3aa1bbb3f  inbox/dienst.py
- blob:c0dd2391c404142f46c350d32ed58722db65609c  inbox/konnektor.py
- blob:7974d70a040b034afca980303cced00904d8242f  inbox/morgen.py
- blob:bb629f028d2dd057b57754c8e6939cd027bd3bcb  inbox/oberflaeche/app.js
- blob:613f1fefa8ba75d51f3d6a837b421e1bfd2089db  inbox/speicher.py
- blob:7100f3419c136160e2fba6eabd9fd0048bd28445  inbox/texte_de.py
- blob:e91097eae08b6560eba597e85a994ac8e7fd3a86  inbox/texte_en.py
- fp:2f9d9b255d86ad25a198a312a9cab857a79f58904ad2ff232cf435019b632403  inbox/dienst.py
- fp:8192a752f8f4d15e60dd2d321122944272dbb7c1d043fb6d6701eec0830a05d6  inbox/konnektor.py
- fp:5a989bb48e9306551f688672404d53031d7cb7058793dbf22f3e27bdf2c899cf  inbox/morgen.py
- fp:44c9fa52002821b1dabefc706a7e58c4f9fc14e405f6a61573100275a670d1c6  inbox/oberflaeche/app.js
- fp:ea482fbbaa0897e665c0b9c037d79b714f9b08d9861fb4c9d79ceff506bd0f27  inbox/speicher.py
- fp:046364d0d3a34e606c38f848de5bb7801fb686a66ba1b77a7d25da9d86548e76  inbox/texte_de.py
- fp:140b54fed6f0ba72564757dda87585b458b9e5a032f2a0a268602a6a7da73f12  inbox/texte_en.py

## Geprüfte Dateien

- sha256:4bf1d7ebde16b9f9b3d7d13447262460bdb2e4304f7b5961d81b739c46554ba7  inbox/dienst.py
- sha256:d361ad0b47ace78501b1d22c8b9f8f76a1839c894b113bfb5919ce1d5fd472c5  inbox/konnektor.py
- sha256:167c5d245bf1dd9715e44509b011aa3c03aabedb91f3053a0441fc7ff78f6032  inbox/morgen.py
- sha256:cbb12f5ace6222e75f5d219cce324e4873f69bfc99b0180224903fc26ebb0c47  inbox/oberflaeche/app.js
- sha256:e84af1c4f1f1e38da2ddb2667a741bef546146a9309c75bed833b15f6c30796d  inbox/speicher.py
- sha256:67e2a1b1503c863a7015d3bfbe83558c755e7bc31931d96b55245c39f89e5679  inbox/texte_de.py
- sha256:9df219ad39a80adc748b58222fee5a9b7cab5cf86c1452fd545fc71413b0c0d0  inbox/texte_en.py

## Prüfbasis

- base: bdb1c7f0a1ce7f97ff0550461c3b8e5a5c160ee6
- blob:face3fec1d7f5af3d02a0b56692713b3aa1bbb3f  inbox/dienst.py
- blob:c0dd2391c404142f46c350d32ed58722db65609c  inbox/konnektor.py
- blob:7974d70a040b034afca980303cced00904d8242f  inbox/morgen.py
- blob:bb629f028d2dd057b57754c8e6939cd027bd3bcb  inbox/oberflaeche/app.js
- blob:613f1fefa8ba75d51f3d6a837b421e1bfd2089db  inbox/speicher.py
- blob:7100f3419c136160e2fba6eabd9fd0048bd28445  inbox/texte_de.py
- blob:e91097eae08b6560eba597e85a994ac8e7fd3a86  inbox/texte_en.py
- fp:2f9d9b255d86ad25a198a312a9cab857a79f58904ad2ff232cf435019b632403  inbox/dienst.py
- fp:8192a752f8f4d15e60dd2d321122944272dbb7c1d043fb6d6701eec0830a05d6  inbox/konnektor.py
- fp:5a989bb48e9306551f688672404d53031d7cb7058793dbf22f3e27bdf2c899cf  inbox/morgen.py
- fp:44c9fa52002821b1dabefc706a7e58c4f9fc14e405f6a61573100275a670d1c6  inbox/oberflaeche/app.js
- fp:ea482fbbaa0897e665c0b9c037d79b714f9b08d9861fb4c9d79ceff506bd0f27  inbox/speicher.py
- fp:046364d0d3a34e606c38f848de5bb7801fb686a66ba1b77a7d25da9d86548e76  inbox/texte_de.py
- fp:140b54fed6f0ba72564757dda87585b458b9e5a032f2a0a268602a6a7da73f12  inbox/texte_en.py

## Geprüfte Dateien

- sha256:4bf1d7ebde16b9f9b3d7d13447262460bdb2e4304f7b5961d81b739c46554ba7  inbox/dienst.py
- sha256:d361ad0b47ace78501b1d22c8b9f8f76a1839c894b113bfb5919ce1d5fd472c5  inbox/konnektor.py
- sha256:167c5d245bf1dd9715e44509b011aa3c03aabedb91f3053a0441fc7ff78f6032  inbox/morgen.py
- sha256:cbb12f5ace6222e75f5d219cce324e4873f69bfc99b0180224903fc26ebb0c47  inbox/oberflaeche/app.js
- sha256:e84af1c4f1f1e38da2ddb2667a741bef546146a9309c75bed833b15f6c30796d  inbox/speicher.py
- sha256:67e2a1b1503c863a7015d3bfbe83558c755e7bc31931d96b55245c39f89e5679  inbox/texte_de.py
- sha256:9df219ad39a80adc748b58222fee5a9b7cab5cf86c1452fd545fc71413b0c0d0  inbox/texte_en.py

## Prüfbasis

- base: bdb1c7f0a1ce7f97ff0550461c3b8e5a5c160ee6
- blob:face3fec1d7f5af3d02a0b56692713b3aa1bbb3f  inbox/dienst.py
- blob:c0dd2391c404142f46c350d32ed58722db65609c  inbox/konnektor.py
- blob:7974d70a040b034afca980303cced00904d8242f  inbox/morgen.py
- blob:bb629f028d2dd057b57754c8e6939cd027bd3bcb  inbox/oberflaeche/app.js
- blob:613f1fefa8ba75d51f3d6a837b421e1bfd2089db  inbox/speicher.py
- blob:7100f3419c136160e2fba6eabd9fd0048bd28445  inbox/texte_de.py
- blob:e91097eae08b6560eba597e85a994ac8e7fd3a86  inbox/texte_en.py
- fp:2f9d9b255d86ad25a198a312a9cab857a79f58904ad2ff232cf435019b632403  inbox/dienst.py
- fp:8192a752f8f4d15e60dd2d321122944272dbb7c1d043fb6d6701eec0830a05d6  inbox/konnektor.py
- fp:5a989bb48e9306551f688672404d53031d7cb7058793dbf22f3e27bdf2c899cf  inbox/morgen.py
- fp:44c9fa52002821b1dabefc706a7e58c4f9fc14e405f6a61573100275a670d1c6  inbox/oberflaeche/app.js
- fp:ea482fbbaa0897e665c0b9c037d79b714f9b08d9861fb4c9d79ceff506bd0f27  inbox/speicher.py
- fp:046364d0d3a34e606c38f848de5bb7801fb686a66ba1b77a7d25da9d86548e76  inbox/texte_de.py
- fp:140b54fed6f0ba72564757dda87585b458b9e5a032f2a0a268602a6a7da73f12  inbox/texte_en.py

## Geprüfte Dateien

- sha256:4bf1d7ebde16b9f9b3d7d13447262460bdb2e4304f7b5961d81b739c46554ba7  inbox/dienst.py
- sha256:d361ad0b47ace78501b1d22c8b9f8f76a1839c894b113bfb5919ce1d5fd472c5  inbox/konnektor.py
- sha256:167c5d245bf1dd9715e44509b011aa3c03aabedb91f3053a0441fc7ff78f6032  inbox/morgen.py
- sha256:cbb12f5ace6222e75f5d219cce324e4873f69bfc99b0180224903fc26ebb0c47  inbox/oberflaeche/app.js
- sha256:e84af1c4f1f1e38da2ddb2667a741bef546146a9309c75bed833b15f6c30796d  inbox/speicher.py
- sha256:67e2a1b1503c863a7015d3bfbe83558c755e7bc31931d96b55245c39f89e5679  inbox/texte_de.py
- sha256:9df219ad39a80adc748b58222fee5a9b7cab5cf86c1452fd545fc71413b0c0d0  inbox/texte_en.py

## Prüfbasis

- base: bdb1c7f0a1ce7f97ff0550461c3b8e5a5c160ee6
- blob:face3fec1d7f5af3d02a0b56692713b3aa1bbb3f  inbox/dienst.py
- blob:c0dd2391c404142f46c350d32ed58722db65609c  inbox/konnektor.py
- blob:7974d70a040b034afca980303cced00904d8242f  inbox/morgen.py
- blob:bb629f028d2dd057b57754c8e6939cd027bd3bcb  inbox/oberflaeche/app.js
- blob:613f1fefa8ba75d51f3d6a837b421e1bfd2089db  inbox/speicher.py
- blob:7100f3419c136160e2fba6eabd9fd0048bd28445  inbox/texte_de.py
- blob:e91097eae08b6560eba597e85a994ac8e7fd3a86  inbox/texte_en.py
- fp:2f9d9b255d86ad25a198a312a9cab857a79f58904ad2ff232cf435019b632403  inbox/dienst.py
- fp:8192a752f8f4d15e60dd2d321122944272dbb7c1d043fb6d6701eec0830a05d6  inbox/konnektor.py
- fp:5a989bb48e9306551f688672404d53031d7cb7058793dbf22f3e27bdf2c899cf  inbox/morgen.py
- fp:44c9fa52002821b1dabefc706a7e58c4f9fc14e405f6a61573100275a670d1c6  inbox/oberflaeche/app.js
- fp:ea482fbbaa0897e665c0b9c037d79b714f9b08d9861fb4c9d79ceff506bd0f27  inbox/speicher.py
- fp:046364d0d3a34e606c38f848de5bb7801fb686a66ba1b77a7d25da9d86548e76  inbox/texte_de.py
- fp:140b54fed6f0ba72564757dda87585b458b9e5a032f2a0a268602a6a7da73f12  inbox/texte_en.py
