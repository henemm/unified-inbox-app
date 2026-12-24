# Adversary Dialog — heute-regeln
Spec: docs/specs/fast/heute-regeln.md
Datum: 2026-12-24 09:04

## Checkliste
- [x] **AC-1:** `Speicher.heute` liefert im Beispielmonat die Anzahl der Unterhaltungen, die auf mich warten, und höchstens 10 davon, neueste zuerst; `mehr` zeigt, ob es weitere gibt.
- [x] **AC-2:** Ein Termin steht unter jedem der beiden Tage, den er berührt (auch wenn er früher begann oder später endet), nach Beginn geordnet; Termine, die vorher enden (Ende zählt ausschließlich, ganztägig bis einschließlich letzter Tag), Termine anderer Tage und abgesagte fehlen.
- [x] **AC-3:** Konten im Zustand gestört oder angehalten erscheinen unter `quellen` mit Zustand, Beginn und Grund; laufende und neue Konten fehlen.
- [x] **AC-4:** Mit `fuer_claude` fehlen Unterhaltungen, Termine und Konten aus ausgenommenen Konten vollständig, auch in der Anzahl, und die Belegnummern der Herkunft aus verborgenen Unterhaltungen; ohne `fuer_claude` sind sie enthalten.
- [x] **AC-5:** `GET /api/heute` verlangt Anmeldung wie die übrigen Wege und liefert dieselben Angaben wie `Speicher.heute`; Parameter werden abgelehnt.
- [x] **AC-6:** Das Werkzeug `heute_lesen` steht in `tools/list` mit deutscher und englischer Beschreibung, liefert die vier Abschnitte, setzt Titel und Orte zwischen die Marken für fremden Inhalt und nennt nichts Verborgenes.
- [x] **AC-7:** Ein ungültiger `tag` lehnt `heute` mit dem Fehler `datum` ab.
- [x] **AC-8:** Tag und Tagesgrenzen richten sich nach der eingestellten Zeitzone: kurz nach Mitternacht Ortszeit (in UTC noch der Vortag) gilt schon der neue Tag; am Tag der Zeitumstellung (23 und 25 Stunden) landet jeder Termin unter dem richtigen Tag; eine ungültige `INBOX_ZEITZONE` verhindert den Start.
- [x] **AC-9:** Ein Termin ohne Herkunft kommt mit Stufe `unbekannt`; `heute_lesen` nennt ihn mit „Herkunft: unbekannt“, einen mit Herkunft mit Stufe und Belegnummern.

## Dialog

### Runde 1
**Adversary (Runde 1):** Alle ACs gegen Code und Probeläufe geprüft (118 Tests grün). Befunde: F001 LOW (tag 9999-12-31/0001-01-01 wirft OverflowError statt datum; von außen nicht erreichbar, da /api/heute keine Parameter nimmt und heute_lesen kein tag hat), F002 LOW (leere INBOX_ZEITZONE = Vorgabe).
**Implementierer:** F001 nicht erreichbar, außerhalb des Scopes, bleibt. F002: leer gilt wie bei den übrigen Einstellungen als Vorgabe Europe/Berlin (Tech-Lead-Auslegung).


### Runde 2
**Adversary (Runde 2, Beweise):**
Code reference: inbox/speicher.py:2262
Code reference: inbox/regeln.py:224
Code reference: inbox/speicher.py:2268
Code reference: inbox/speicher.py:2269
Code reference: inbox/dienst.py:261
Code reference: inbox/konnektor.py:293
Code reference: inbox/speicher.py:2260
Code reference: inbox/regeln.py:217
Code reference: inbox/konnektor.py:258
Code reference: inbox/einstellungen.py:212
Code reference: inbox/texte_de.py:229
Code reference: inbox/texte_en.py:229
**Implementierer:** Beweise bestätigt, Mitternacht, Zeitumstellung 29.03. und 25.10., mehrtägig, ganztägig, abgesagt, ungültige Zeitzone geprüft.


## Herkunft der Vorbedingungen

Alle Vorbedingungen aus erfundenen Testdaten (tests/test_heute.py), keine externe Herkunft.

## Verdict

**VERIFIED**

## Geprüfte Dateien

- sha256:092954f035c4fecbd37550794365b9f7a2c4f261d3e26646506781a331ded312  inbox/dienst.py
- sha256:779ef6d1c6bbe29cf146956733c421b7be284eec4d744601ddab35ee6004a687  inbox/einstellungen.py
- sha256:309eec61fe94ef9aa16a8cbbc8af8fda590306c57fc58b51f34841d40afee517  inbox/konnektor.py
- sha256:132809c5b6a07dea74d81c3c0b42b47281d6f1d27f47d2832330d62621f6efbd  inbox/regeln.py
- sha256:049bff799ecf020f8b40b66c7daceed2046f82efbf1ad4a54600ba20fbfd614a  inbox/speicher.py
- sha256:b754d56470680a4f1ccc6e3a669a8a20e2fd0eef138884e21fdc6f924963efe4  inbox/texte_de.py
- sha256:b548b77729d770b6087e9f77c303c3c58f4081f27e9006a0821b2e952af77fdb  inbox/texte_en.py

## Prüfbasis

- base: 543a2be3d70eb388324d969181ddf9cbdc27ec83
- blob:667999825cc91f4c71f90ae14a536a3452d448ee  inbox/dienst.py
- blob:afdfd45f15a4e4c6a45138c84c201755a65866de  inbox/einstellungen.py
- blob:db92e2c347fb69ce2db6a2084d2ec9c75dba266a  inbox/konnektor.py
- blob:f5415ee9381254d2c6f49232fe030f7647aca75c  inbox/regeln.py
- blob:a8ef842ebc60222dfcb18873213725ef3dbcff76  inbox/speicher.py
- blob:a2b6c63dee9abf49ea9963ea6387d9dd2f5bf88c  inbox/texte_de.py
- blob:57b31c9f1127a4374506e8b09c76939610ec8163  inbox/texte_en.py
- fp:80487e906ff0f161be2d3aae70d37380a26c555b76f52552b81f66c8834f5054  inbox/dienst.py
- fp:d4c27cf8b166f93201f08fef593c58e7bd2df92c8d5fd840ea6aae04b33a357e  inbox/einstellungen.py
- fp:2c1511affcf5db73effb338e7683b3152890a1db860580e78c782ebca7f162e8  inbox/konnektor.py
- fp:8468ab104d4e2992bbe932f018cdf450fa14096cdef8ae5dc7d9e9c056527ef6  inbox/regeln.py
- fp:5d2346523a3c2dc38352abf78fa52ba41394091f4c1b67ad1670df4c6b157df6  inbox/speicher.py
- fp:5b18b212ec8b923564eacae5851b56955cae3042f5bc95e8c7d08d5627421b4e  inbox/texte_de.py
- fp:62fe12f0941837e3a8fe298fe4af523cd6828b63dd0aa02d4f79784747157bbd  inbox/texte_en.py
