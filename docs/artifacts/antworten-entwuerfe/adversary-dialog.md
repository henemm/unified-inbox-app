# Adversary Dialog — antworten-entwuerfe
Spec: docs/specs/fast/antworten-entwuerfe.md
Datum: 2026-12-25 10:38

## Checkliste
- [x] **AC-1:** Ein Entwurf des Betreibers wird unter der beantworteten Mail angelegt und gelesen; Claude-Entwürfe ohne gültige Belege werden mit `beleg_fehlt` abgelehnt, ebenso Belege auf Nachrichten, die Claude nicht sehen darf.
- [x] **AC-2:** Ein Entwurf hat keinen Empfänger-, Kopie-, Konto-, Betreff- oder Anhangsfeld; Eingaben mit solchen Feldern werden abgelehnt, und der Empfänger beim Senden bleibt der Absender der Bezugsmail, auch wenn der Text der Mail etwas anderes verlangt (Reply-To, „antworte an …“).
- [x] **AC-3:** Jede Sperre greift einzeln für Claude: Konto „Nicht für Claude“, Person „Nicht für Claude“, Gruppe, Rundschreiben, automatische Unterhaltung; der Betreiber kann in denselben Fällen (außer fehlendem Absender) weiterhin Entwürfe anlegen.
- [x] **AC-4:** Die Höchstzahl von 20 Claude-Entwürfen je Kalendertag greift (der 21. wird mit `tageshoechstzahl` abgelehnt, am Folgetag geht es wieder); ein neuer Entwurf ersetzt den früheren offenen Entwurf derselben Mail und Herkunft.
- [x] **AC-5:** Nach einer neuen Nachricht in der Unterhaltung meldet das Lesen den Entwurf als `veraltet`, ohne dass der Einlese-Pfad etwas setzt; ein veralteter, verworfener oder gesendeter Entwurf lässt sich nicht senden.
- [x] **AC-6:** Bearbeiten setzt `geaendert=1` nur bei geändertem Text und prüft neu; Verwerfen setzt `verworfen`; beides nur durch den Betreiber, für Claude abgelehnt.
- [x] **AC-7:** Jede Fundart (Adresse, Link, Telefonnummer, IBAN, Betrag) löst bei einem fremden Wert die Markierung mit Fund aus; derselbe Wert, wenn er bei Beteiligten, in der Unterhaltung oder in eigenen Mails steht (auch in anderer Schreibweise), löst nichts aus; eine IBAN mit falscher Prüfsumme und Zahlen ohne Währung lösen keinen Fund aus.
- [x] **AC-8:** Senden eines Claude-Entwurfs übergibt Herkunft `claude` mit Belegen an den Senden-Weg (#117) und trägt `ausgang_id` ein; ein zweites Senden desselben Entwurfs erzeugt keine zweite Mail.
- [x] **AC-9:** Das Konnektor-Werkzeugverzeichnis enthält weiterhin keine Sendefunktion (bestehender Test bleibt grün); Die nächste freie Schema-Stufe (voraussichtlich 22, beim Rebase auf den neuesten Hauptstand festgelegt) hängt nur an, eine bestehende Datenbank wird ohne Verlust migriert.
- [x] **AC-10:** Alle Tests nutzen nur erfundene Daten; die bestehende Testsuite bleibt grün; `datenmodell.md` und `sicherheit.md` sind für Teil 1 nachgezogen.

## Dialog

### Runde 1
**Adversary:**
- id: F001 | severity: HIGH | category: edge_case | Schutz der Funde umgehbar.
  description: Die Regeln erkennen nur die Standardschreibweise. Per Probeskript nicht erkannt (keinerlei Fund): Adresse mit Zero-Width-Zeichen (`ev\u200bil@fremd.example`), Vollbreit-@ und „[at]“; Link ohne Schema/`www.` (`evil.example/login`); Telefonnummer mit Punkten (`0170.123.4567`); IBAN mit geschütztem Leerzeichen (NBSP). Kleinbuchstaben-IBAN und IBAN mit Bindestrichen werden nur als Fund „telefon“ mit Teilwert gemeldet, nicht als IBAN. Währungen nur EUR/Euro/€/USD/$/CHF/GBP/£ (also „50 Euros“, „20 Dollar“, „500k EUR“ ohne Fund). Claude kann so einen fremden Empfänger/Konto im Text unmarkiert unterbringen.

Code reference: inbox/entwurf_pruefung.py:13 (_ADRESSE), :15 (_IBAN), :20 (_TELEFON), :12 (_LINK), :17 (_WAEHRUNG); keine Vorab-Normalisierung (NFKC, Entfernen von U+200B/NBSP) in `_werte`.
  remediation: Text vor dem Matchen NFKC-normalisieren, Zero-Width-/Formatzeichen entfernen, NBSP wie Leerzeichen behandeln, Telefon mit `.` zulassen, IBAN case-insensitiv, nackte Domains (`\w+\.\w{2,}/`) als Link werten.
- id: F002 | severity: MEDIUM | category: spec_violation | Veraltet-Berechnung hängt an der Date-Kopfzeile.
  description: `sp.zeit > e.zeit` vergleicht die (vom Absender gesetzte) Nachrichtenzeit. (a) Eine Bezugsmail mit Date in der Zukunft macht den Entwurf sofort und dauerhaft `veraltet` (bewiesen, Date 2099: veraltet=True, Senden `veraltet`): ein Absender kann Antworten auf seine Mail sperren. (b) Eine nach dem Entwurf eingegangene Mail mit älterem Date (2024) lässt den Entwurf NICHT veraltet erscheinen (bewiesen: veraltet=False), obwohl eine neue Nachricht in der Unterhaltung ist; Senden bleibt möglich.

Code reference: inbox/speicher.py:3240
  remediation: Nach Aufnahmereihenfolge (nachrichten.id > Bezugsnachricht/Entwurfsanlage-Zeitpunkt der Aufnahme) oder Eingangszeit vergleichen, Bezugsmail ausnehmen.
- id: F003 | severity: LOW | category: edge_case | `entwurf_gesendet` prüft nur die Nachricht des Protokolleintrags.
  description: Ein Ausgang mit Ergebnis `abgelehnt` (bewiesen) oder ein früherer Ausgang zur selben Mail setzt den Entwurf auf `gesendet`; Doppel-Vorbereiten vor `entwurf_gesendet` ist nicht gesperrt (zwei Aufrufe liefern beide die Daten, Schutz liegt allein am Idempotenzschlüssel von #117 in Teil 2).

Code reference: inbox/speicher.py:3370
  remediation: Ergebnis auf `gesendet`/`teilweise` und Zugehörigkeit (herkunft/Zeit) prüfen oder Hinweis in #178 festhalten.
- id: F004 | severity: LOW | category: edge_case | Belege `[n, n]` (Duplikate) und NUL im Text werden angenommen; Fehlertext `fehler.gesperrt` spricht von „Person nicht nachschlagen“ (passt nicht zu Entwürfen); `gesperrt` vs `unbekannt` verrät Claude, dass eine ID zu einer verborgenen Mail gehört (spec-gewollt, wie Nachschlagen).

Code reference: inbox/speicher.py:3265, inbox/texte_de.py:157, inbox/texte_en.py:157
  remediation: Duplikate zusammenfassen, Steuerzeichen entfernen, eigener Text.
**Implementierer:** Beweise selbst erbracht (Skripte im Scratchpad). Kein Code geändert. Nicht gebrochen und belegt: Sperren Konto/Person/Gruppe/Rundschreiben/automatisch greifen auch beim Ersetzen (`gesperrt`, alter Entwurf bleibt offen); Claude kann nicht bearbeiten/verwerfen/senden (`eingabe`, `nur_ich`); Tageshöchstzahl 21. abgelehnt; Betreiber-Entwurf ohne Funde, Belege dort `eingabe`; Typtricks (Bool, Strings, Dict, None, 20001 Zeichen) abgelehnt.

### Runde 2
**Adversary:** Zweite Runde gezielt auf Umgehung der Sperren und Empfänger-Injection.
- Sperren: Konto versteckt nach Anlage -> neuer Claude-Entwurf `gesperrt`, alter bleibt offen, `entwuerfe(fuer_claude)` -> `unbekannt` (belegt). Person verborgen -> `gesperrt`, Betreiber `OK`. Gruppe/Rundschreiben/automatisch über Tests `test_sperre_unterhaltungsart` und `_entwurf_ziel` (
Code reference: inbox/speicher.py:3294).
- Empfänger: `entwurf_anlegen(..., an=/cc=/reply_to=...)` -> `unbekannt`-Felder werden über `**unbekannt` abgelehnt; keine Spalte; `entwurf_senden_vorbereiten` liefert nur Nachricht-ID, Empfänger bestimmt antwort_bezug (Reply-To-Test grün).
- Tagesgrenze: Instanzzeit-Test grün, Ersetzen zählt (verworfene Zeilen bleiben); nur Löschung der Mail (ON DELETE CASCADE) senkt den Zähler (LOW, durch Aufbewahrung begrenzt).
- Normalisierung: Groß/Klein Adresse, +49/0, 00-Vorwahl, Dezimalkomma/Tausenderpunkt, http/https, Link mit userinfo-Trick (`https://beispiel.example@evil.example/` -> Fund), fremde Subdomain-Erweiterung -> Fund; falsche IBAN und Zahl ohne Währung -> kein Fund. Pfad-Groß/Klein wird gleichgesetzt (LOW).
- Migration: Test `test_neue_stufe_haengt_nur_an_und_verliert_nichts` grün; Stufe 23 hängt nur an.
**Implementierer:** F001 bis F004 bestehen weiter; keine weiteren Brüche gefunden. Tests: `pytest tests/test_entwuerfe.py tests/test_entwurf_pruefung.py tests/test_speicher.py` -> 126 passed.


### Runde 3
**Adversary (Nachprüfung F002, PO-Entscheidung: F001 -> Known Limitation #190, F003/F004 Known Limitations, zählen nicht als Bruch):**
- F002 behoben: `_ENTWURF` vergleicht nicht mehr `zeit`, sondern `sp.id > e.bis_nachricht` (Aufnahmereihenfolge); `bis_nachricht` wird beim Anlegen/Ersetzen als `MAX(id)` der Unterhaltung gesetzt. Probeskript: Bezugsmail Date 2099 -> `veraltet=False`, Senden geht; danach Mail mit Date 2024 eingegangen -> `veraltet=True`, Senden `veraltet`. Ersetzen setzt `bis_nachricht` neu (= MAX(id)), neuer Entwurf nicht veraltet, alter `verworfen`.
- Migration: Datenbank auf Stufe 22 mit Konto -> Stufe 23, Konto erhalten, alle alten Schemaobjekte unverändert, nur `entwuerfe` und Indizes neu. `git diff origin/main -- inbox/speicher.py`: eine entfernte Zeile (Import erweitert), Stufen <= 22 unberührt; Einlese-Pfad (INSERT INTO nachrichten) nicht im Diff.
- Regression: `pytest tests/test_entwuerfe.py tests/test_entwurf_pruefung.py tests/test_speicher.py tests/test_nachschlagen.py` -> 216 passed. Produktivcode im Diff 250 Zeilen (Grenze 250 eingehalten).
- Neue Brüche: keine. Beobachtung (nicht neu, LOW, kein Befund): beim Zusammenführen von Unterhaltungen (speicher.py:2286) werden Entwürfe der verschwindenden Unterhaltung per CASCADE gelöscht; `nachrichten.id` ohne AUTOINCREMENT könnte nach Löschen der neuesten Mail eine Nummer wiederverwenden (Löschen nur über Aufbewahrung/Konto).
**Implementierer:** F002 durch `bis_nachricht` (Stufe 23) behoben; Tests `test_datum_in_der_zukunft_macht_nicht_veraltet` und `test_spaeter_eingegangene_mail_mit_altem_datum_macht_veraltet` belegen es; keine weiteren Brüche.

## Confirmations
Confirmation: AC: AC-1
Code reference: inbox/speicher.py:3265 | Evidence: Betreiber/Claude, beleg_fehlt, beleg_unbekannt belegt | Status: CONFIRMED
Confirmation: AC: AC-2
Code reference: inbox/speicher.py:3354 | Evidence: **unbekannt lehnt Felder ab, keine Spalten, Empfänger aus antwort_bezug | Status: CONFIRMED
Confirmation: AC: AC-3
Code reference: inbox/speicher.py:3294 | Evidence: Sperren einzeln, auch beim Ersetzen | Status: CONFIRMED
Confirmation: AC: AC-4
Code reference: inbox/speicher.py:3308 | Evidence: 21. abgelehnt, Instanzzeit, Ersetzen zählt | Status: CONFIRMED
Confirmation: AC: AC-5
Code reference: inbox/speicher.py:3240 | Evidence: Runde 3: Veraltet beim Lesen über id > bis_nachricht (Spalte Stufe 23, gesetzt bei :3288), unabhängig von Date; F002 behoben und per Skript belegt | Status: CONFIRMED
Confirmation: AC: AC-6
Code reference: inbox/speicher.py:3333 | Evidence: nur wer=ich, geaendert nur bei Abweichung, Prüfung neu | Status: CONFIRMED
Confirmation: AC: AC-7
Code reference: inbox/entwurf_pruefung.py:13 | Evidence: alle Fundarten und Gegenfälle; Umgehungen siehe F001 | Status: CONFIRMED für Standardschreibweise; F001 bewusst in #190 (Known Limitation)
Confirmation: AC: AC-8
Code reference: inbox/speicher.py:3366 | Evidence: zweites Senden nicht_offen (F003 Known Limitation, #178) | Status: CONFIRMED
Confirmation: AC: AC-9
Code reference: inbox/texte_de.py:159 | Evidence: Migration 22 -> 23 verlustfrei (inbox/speicher.py:473), Konnektor ohne Senden, Texte de | Status: CONFIRMED
Confirmation: AC: AC-10
Code reference: inbox/texte_en.py:159 | Evidence: Texte en; docs im Diff, 126 Tests grün | Status: CONFIRMED

## Herkunft der Vorbedingungen

kein Sprachprofil konfiguriert (`precondition_origins.default_lang`); das Werkzeug meldet „Kein Profil 'python'“. Verdächtige Zeilen entfallen. Von Hand: `entwuerfe.zustand`/`geaendert`/`funde` werden nur in `entwurf_anlegen`/`entwurf_aendern`/`entwurf_verwerfen`/`entwurf_gesendet` geschrieben (Bedingung davor: wer=ich bzw. offener Zustand; Tests: test_entwuerfe.py, je Weg vorhanden).

## Verdict

VERDICT: VERIFIED

Begründung: F002 ist behoben (Veraltet über Aufnahmereihenfolge `bis_nachricht`, nicht über Date; Zukunfts-Date nicht veraltet, späte Mail mit Date 2024 veraltet, Senden danach `veraltet`; Spalte beim Anlegen/Ersetzen korrekt; Migration 22 -> 23 verlustfrei, Stufen <= 22 unverändert, Einlese-Pfad unverändert). 216 Tests grün, keine Regression, keine neuen Brüche. Known Limitations laut PO-Entscheidung, nicht gewertet: F001 (getarnte Werte, wird in #190 geschlossen, vor #178), F003, F004 (#178).
Code reference: inbox/entwurf_pruefung.py:78, inbox/speicher.py:3240, inbox/texte_de.py:159, inbox/texte_en.py:159

## Geprüfte Dateien

- sha256:3e288c96325c2bed7b665477520359741973f584a61717039c2a7c0fdc18dec8  inbox/entwurf_pruefung.py
- sha256:598f44acaeff56040f445c3cbcc347b084450072d9f05b61bd09af54cd666537  inbox/speicher.py
- sha256:4e2dd38ca758d33146e9f249dd67876f9a6a2abf573c1db303ec60c2445ca70d  inbox/texte_de.py
- sha256:d78a5e479e4fca023dbb166232178d7a1dee31b8301bca792a2f961fe3104f2f  inbox/texte_en.py

## Prüfbasis

- base: b7df60ed4cfd81c9d340541fd721b5f340bcd608
- blob:066ef48e65adc8cdc4faa38c7a9eff5e3b468c95  inbox/entwurf_pruefung.py
- blob:cd474290a50f0a71ba93cd6b8729a90ec6c848b1  inbox/speicher.py
- blob:425b74a18fb6e30c73bf85cf9a90759e44f3c81d  inbox/texte_de.py
- blob:30a97826f1362ea941ac3046904f017cb9217f9a  inbox/texte_en.py
- fp:76ade5c44c04bcf4ab0a531fe435e685bd8bd929df16112ad1f995b3c0994b98  inbox/entwurf_pruefung.py
- fp:18d742c7a398875d0936c7ae85f8d5ecfc5071045f4c9dc76cc5aa833d5d0a04  inbox/speicher.py
- fp:429dd4d0d731557155f28bc900a893b43d47d7aaa1ea3721f6a4843d2c938615  inbox/texte_de.py
- fp:4d4ed2584e0bc5f0e8d27181ddc34dc8015ae0708a798eca08fbc058be0eae9c  inbox/texte_en.py

## Geprüfte Dateien

- sha256:3e288c96325c2bed7b665477520359741973f584a61717039c2a7c0fdc18dec8  inbox/entwurf_pruefung.py
- sha256:598f44acaeff56040f445c3cbcc347b084450072d9f05b61bd09af54cd666537  inbox/speicher.py
- sha256:4e2dd38ca758d33146e9f249dd67876f9a6a2abf573c1db303ec60c2445ca70d  inbox/texte_de.py
- sha256:d78a5e479e4fca023dbb166232178d7a1dee31b8301bca792a2f961fe3104f2f  inbox/texte_en.py

## Prüfbasis

- base: b7df60ed4cfd81c9d340541fd721b5f340bcd608
- blob:066ef48e65adc8cdc4faa38c7a9eff5e3b468c95  inbox/entwurf_pruefung.py
- blob:cd474290a50f0a71ba93cd6b8729a90ec6c848b1  inbox/speicher.py
- blob:425b74a18fb6e30c73bf85cf9a90759e44f3c81d  inbox/texte_de.py
- blob:30a97826f1362ea941ac3046904f017cb9217f9a  inbox/texte_en.py
- fp:76ade5c44c04bcf4ab0a531fe435e685bd8bd929df16112ad1f995b3c0994b98  inbox/entwurf_pruefung.py
- fp:18d742c7a398875d0936c7ae85f8d5ecfc5071045f4c9dc76cc5aa833d5d0a04  inbox/speicher.py
- fp:429dd4d0d731557155f28bc900a893b43d47d7aaa1ea3721f6a4843d2c938615  inbox/texte_de.py
- fp:4d4ed2584e0bc5f0e8d27181ddc34dc8015ae0708a798eca08fbc058be0eae9c  inbox/texte_en.py
