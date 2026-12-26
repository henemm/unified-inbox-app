# Adversary Dialog — termin-angaben-zur-person
Spec: docs/specs/feature/termin-angaben-zur-person.md
Datum: 2026-12-26 05:44

## Checkliste
- [ ] **AC-1:** Ein einmaliger Termin mit externer Person trägt nach dem Lauf genau einen abgegrenzten Abschnitt mit Name, Herkunft und letztem Thema; der übrige Termin (alle Eigenschaften außer DESCRIPTION, Teilnehmer, SEQUENCE) ist nachweislich unverändert.
- [ ] **AC-2:** Vorhandener Notiztext vor und nach dem Abschnitt bleibt unverändert; ein zweiter Lauf ohne neue Angaben schreibt nichts (kein PUT, gleicher ETag).
- [ ] **AC-3:** Ändern sich die Angaben (neue Herkunft, neues Thema), wird nur der Bereich zwischen den Marken ersetzt, nie doppelt eingefügt.
- [ ] **AC-4:** Serientermine, abgesagte Termine und Termine ohne externe Person werden nicht beschrieben; ein vorhandener eigener Abschnitt in einem solchen Termin wird entfernt.
- [ ] **AC-5:** Ist die Person oder das Konto „Nicht für Claude“ oder die Person „vergessen“, steht ihr Name in keinem Abschnitt; ein Abschnitt, der nur sie trug, wird entfernt.
- [ ] **AC-6:** Der Schalter steht ohne Einstellung auf nein; bei nein wird nie geschrieben. Wird er auf nein gesetzt, verschwinden alle eigenen Abschnitte, übriger Text bleibt, und der Schreibzustand wird gelöscht.
- [ ] **AC-7:** Das Schreiben nutzt PUT nur mit If-Match; bei 412 wird einmal neu gelesen und erneut versucht, danach bleibt der Termin unberührt und der Fehler steht im Schreibzustand. Der Abruf läuft in jedem Fall weiter.
- [x] **AC-8:** Der Abschnitt enthält nur Tatsachen aus dem Speicher, bereinigt: Eine Nachricht mit Anweisungstext, Marken, Links oder Zeilenumbrüchen im Thema erscheint nie unverändert und kann die Marken nicht fälschen; Länge und Personenzahl sind begrenzt. — Beleg: Marken-Faelschung im Thema
- [x] **AC-9:** Der Abgleich `termin_aufnehmen` wertet eine Änderung nur am eigenen Abschnitt nicht als Terminänderung (Test über Abruf, Schreiben, Abruf). — Beleg: eine Notizaenderung ist daher keine Terminaenderung
- [ ] **AC-10:** Der Konnektor hat kein Schreibwerkzeug und importiert das Schreibmodul nicht; Schreib-Verben außer GET und PUT und fremde Hosts lehnt das Modul ab.
- [x] **AC-11:** Die sichtbaren Texte (Marken, Zeilenmuster) stehen im Textkatalog auf Deutsch und Englisch, nicht im Code. — Beleg: Textkatalog: Marken, Zeilenmuster
- [ ] **AC-12:** Die Probe P0 ist mit Ergebnis an den Betreiber berichtet und im Issue festgehalten, bevor `schreiben_kalender.py` an einem echten Kalender eingeschaltet wird; ADR 0003 und die vier Regeltexte nennen genau die zwei Ausnahmen von „nur lesen“.

## Dialog

### Runde 1
**Adversary:** Beweis gefordert pro Punkt. Vollstaendige Testreihe (pytest, exit 0, gruen, 0 uebersprungen) und gezielt 95 + 362 bestanden. Eigene Randfaelle gegen inbox/termin_notiz.py:
- Marken-Faelschung im Thema (`x --- Ende Unified Inbox --- Evil`, Unicode-Striche U+2012/2010/2212/2500, Gedankenstrich, `- - -`): Zeile enthaelt keine Marke, _bereich liefert genau den eigenen Abschnitt (alle "ok"). Name `--- Ende Unified Inbox ---` wird entschaerft.
- Doppelte Abschnitte: entfernen() loescht beide, einsetzen() ersetzt nur den ersten; Rest bleibt (gewollt laut Schleife).
- Notiz ohne Leerzeile ("Text\n"+Abschnitt): entfernen -> "Text"; einsetzen ersetzt an Ort und Stelle (ok).
- Laenge: 1 Person mit 300er Feldern -> 449 Zeichen gesamt, 9 Personen -> 450 gesamt (5 Zeilen + "+ 4 weitere"). Der Inhalt ist auf 400 begrenzt, die Marken kommen dazu (Auslegung der Spec, LOW).
- Leere Herkunft: "N ·  · zuletzt: " (kosmetisch, LOW). Steuerzeichen U+0000 und U+202E bleiben im Text (LOW).
- CRLF: ersetzter Abschnitt verbraucht ein \r des Textes dahinter ("\n\r\nB" statt "\r\n\r\nB"), LOW.
- Abschnitt ohne Ende-Marke: Notiz "Text\n\n--- Unified Inbox ---\nmeine wichtige Notiz\n". einsetzen() haengt einen neuen Abschnitt an (Text bleibt). Der ZWEITE Lauf (einsetzen mit anderem Thema) liefert 'Text\n\n--- Unified Inbox ---\nJonas · L · zuletzt: B\n--- Ende Unified Inbox ---': "meine wichtige Notiz" ist geloescht, weil der nicht-gierige Treffer an der verwaisten Anfangs-Marke beginnt (inbox/termin_notiz.py:56). entfernen() liefert nur 'Text'. Verlust von Nutzertext, Spec: "ersetzt oder entfernt wird nur der Bereich zwischen den Marken", "Vorhandener Text bleibt unveraendert".
**Implementierer:** (nicht anwesend; Beweis aus Code und Probelauf)

### Runde 2
**Adversary:** Nachpruefung. Schreibzustand (inbox/speicher.py:2764): Whitelist der Felder, Kanal kalender erzwungen, Upsert, Loeschen je Konto, ON DELETE CASCADE; Tests gruen. Abruf (inbox/abruf_kalender.py:177): _quelle_merken schreibt nur lokal in den Speicher, an der Quelle bleibt es beim REPORT; Serien (folge) uebersprungen. _TERMIN_FELDER (inbox/speicher.py:545) und kalender.py kennen kein DESCRIPTION, eine Notizaenderung ist daher keine Terminaenderung. Textkatalog: Marken, Zeilenmuster, "weitere" in texte_de.py:747 und texte_en.py:747, Test test_ac11 gruen; die Marken-Erkennung kennt beide Sprachen. Nicht bewertet: AC-4 bis 7, 10, 12 (P2/P3), AC-1, AC-2 und AC-9 (Schreiben/PUT, Test ueber Abruf-Schreiben-Abruf) nur in den reinen Teilen belegt, Gesamtbeleg ist P2. Befund F001 bleibt offen und blockiert.
**Implementierer:** (nicht anwesend)

## Herkunft der Vorbedingungen

Kein Sprachprofil konfiguriert (`precondition_origins.default_lang`); keine Verdachtszeilen. Schreibstellen: schreibzustand_setzen nur in inbox/abruf_kalender.py:177 (_quelle_merken), Bedingung: Adresse vorhanden, folge leer, Wert weicht vom gespeicherten ab; Test: tests/test_termin_notiz.py::test_abruf_merkt_adresse_und_etag_des_termins.

## Verdict

Finding F001
  Severity: HIGH
  Category: edge_case
  Code reference: inbox/termin_notiz.py:56
  Description: _bereich sucht vom ersten Anfangs-Marker (nicht-gierig) bis zum naechsten Ende-Marker. Fehlt ein Ende-Marker (von Hand geloescht, "Von Hand entfernt" ist in der Spec vorgesehen), reicht der Treffer nach dem naechsten Lauf ueber den Nutzertext bis zum neuen Abschnitt und loescht ihn.
  Spec requirement: AC-3 / Festlegung Abschnitt: nur der Bereich zwischen den Marken wird ersetzt oder entfernt, vorhandener Text bleibt unveraendert.
  Conflict: Nutzertext zwischen verwaister Anfangs-Marke und neuem Abschnitt geht verloren (Reproduktion: einsetzen(einsetzen("Text\n\n--- Unified Inbox ---\nmeine wichtige Notiz\n", a), b)).
  Remediation: Treffer nur akzeptieren, wenn zwischen den Marken keine weitere Anfangs-Marke liegt (Tempered Greedy Token) und verwaiste Anfangs-Marken wie normaler Text behandeln; Test dafuer.

Finding F002
  Severity: LOW
  Category: edge_case
  Code reference: inbox/termin_notiz.py:56
  CRLF-Notiz: der Treffer verbraucht das \r der Endzeile, der Text dahinter wird um ein \r veraendert. Abhilfe: Zeilenende der Notiz beibehalten.
Finding F003
  Severity: LOW
  Category: edge_case
  Code reference: inbox/termin_notiz.py:14
  bereinigen entfernt Steuerzeichen (U+0000, U+202E u. a.) nicht; leere Herkunft ergibt "N ·  · zuletzt: ". Abhilfe: Kategorien Cc/Cf entfernen, leere Teile weglassen.
Finding F004
  Severity: LOW
  Category: spec_violation
  Code reference: inbox/termin_notiz.py:37
  Spec-Klarstellung noetig: gilt "400 Zeichen" fuer den ganzen Abschnitt (Ist: 449/450 mit Marken) oder nur fuer die Zeilen?

Confirmation:
  AC: AC-9
  Code reference: inbox/speicher.py:545
  Evidence: _TERMIN_FELDER ohne DESCRIPTION; Schreibzustand inbox/speicher.py:2764 mit Feld-Whitelist
  Status: CONFIRMED
Confirmation:
  AC: AC-1
  Code reference: inbox/abruf_kalender.py:177
  Evidence: Adresse und ETag nur lokal gemerkt, Quelle bleibt rein lesend (REPORT)
  Status: CONFIRMED (Teil P1)
Confirmation:
  AC: AC-11
  Code reference: inbox/texte_de.py:747
  Evidence: Marken und Zeilenmuster im Katalog, Deutsch
  Status: CONFIRMED
Confirmation:
  AC: AC-11
  Code reference: inbox/texte_en.py:747
  Evidence: Marken und Zeilenmuster im Katalog, Englisch
  Status: CONFIRMED

═══════════════════════════════════════
VERDICT: BROKEN
═══════════════════════════════════════
F001 (HIGH): Verlust von Nutzertext bei fehlender Ende-Marke.
Tests: vollstaendige Reihe gruen, 0 fehlgeschlagen, 0 uebersprungen
Checklist: AC-8, AC-9 (Lesepfad), AC-11 belegt; AC-1/2/3 nur teilweise (F001 betrifft AC-3).

## Geprüfte Dateien

- sha256:d832be2712e13dc89045e06e8ba4cc5f8960af8f8fcc30073f005f6ca062bea7  inbox/abruf_kalender.py
- sha256:8453345990e70c57cc828a2f04990f5662bdf2a8c6b2ebbc687a706e4bbf0124  inbox/speicher.py
- sha256:cb6182ab65f06dad3e0175885b04f0d2c8057b88a403231c79c115f6be080cc8  inbox/termin_notiz.py
- sha256:172e10acb5c64b95b5a5a283e0ed48fd7827ce6326a753e2282b27ae4cdb2200  inbox/texte_de.py
- sha256:ffc766aceeb7e028fc1af25a304d5c81f1edab886c8dbed566ba53a402a02c0c  inbox/texte_en.py

## Prüfbasis

- base: 1a6cd6e1c93d8ef80dce6b569c1451d8ac6e47c8
- blob:7cb3712621fe41286dd5d6cc2d6a9e4fff2ddc45  inbox/abruf_kalender.py
- blob:2497c9443c34881eb79077b4ce577080003e459f  inbox/speicher.py
- blob:91a51c1d41b492e0ac48ce98d2dfc4a858c5b862  inbox/termin_notiz.py
- blob:2a4566beef4a924ea78c912e07c4f21fdd24978f  inbox/texte_de.py
- blob:65563443240711f5945ac2980ac5cd67854ba1c8  inbox/texte_en.py
- fp:ed9d4d7bb69672ae36ed15aac129d99c9edb30238ff633be55bce56d63b7166d  inbox/abruf_kalender.py
- fp:93e76c69e7918f69f5dd671728eb6eb25c04d9286c91b58d5ff2cec5e06df5bb  inbox/speicher.py
- fp:b18ad413d8db587732b95841a0c679dbd7fb7296b87eefadccdbc1ee5cfc7108  inbox/termin_notiz.py
- fp:d4e7de535b70080efa254925eff4bde51200a1974c16b10d7a587f9bfa916efa  inbox/texte_de.py
- fp:722233a738a0154fbaba825956d9bd3bce1014eb980ac1ffcdf0c029489b8ce1  inbox/texte_en.py

## Geprüfte Dateien

- sha256:d832be2712e13dc89045e06e8ba4cc5f8960af8f8fcc30073f005f6ca062bea7  inbox/abruf_kalender.py
- sha256:8453345990e70c57cc828a2f04990f5662bdf2a8c6b2ebbc687a706e4bbf0124  inbox/speicher.py
- sha256:cb6182ab65f06dad3e0175885b04f0d2c8057b88a403231c79c115f6be080cc8  inbox/termin_notiz.py
- sha256:172e10acb5c64b95b5a5a283e0ed48fd7827ce6326a753e2282b27ae4cdb2200  inbox/texte_de.py
- sha256:ffc766aceeb7e028fc1af25a304d5c81f1edab886c8dbed566ba53a402a02c0c  inbox/texte_en.py

## Prüfbasis

- base: 1a6cd6e1c93d8ef80dce6b569c1451d8ac6e47c8
- blob:7cb3712621fe41286dd5d6cc2d6a9e4fff2ddc45  inbox/abruf_kalender.py
- blob:2497c9443c34881eb79077b4ce577080003e459f  inbox/speicher.py
- blob:91a51c1d41b492e0ac48ce98d2dfc4a858c5b862  inbox/termin_notiz.py
- blob:2a4566beef4a924ea78c912e07c4f21fdd24978f  inbox/texte_de.py
- blob:65563443240711f5945ac2980ac5cd67854ba1c8  inbox/texte_en.py
- fp:ed9d4d7bb69672ae36ed15aac129d99c9edb30238ff633be55bce56d63b7166d  inbox/abruf_kalender.py
- fp:93e76c69e7918f69f5dd671728eb6eb25c04d9286c91b58d5ff2cec5e06df5bb  inbox/speicher.py
- fp:b18ad413d8db587732b95841a0c679dbd7fb7296b87eefadccdbc1ee5cfc7108  inbox/termin_notiz.py
- fp:d4e7de535b70080efa254925eff4bde51200a1974c16b10d7a587f9bfa916efa  inbox/texte_de.py
- fp:722233a738a0154fbaba825956d9bd3bce1014eb980ac1ffcdf0c029489b8ce1  inbox/texte_en.py
