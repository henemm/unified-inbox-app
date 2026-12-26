# Adversary Dialog — termin-angaben-zur-person
Spec: docs/specs/feature/termin-angaben-zur-person.md
Datum: 2026-12-26 06:11

## Checkliste
- [ ] **AC-1:** Ein einmaliger Termin mit externer Person trägt nach dem Lauf genau einen abgegrenzten Abschnitt mit Name, Herkunft und letztem Thema; der übrige Termin (alle Eigenschaften außer DESCRIPTION, Teilnehmer, SEQUENCE) ist nachweislich unverändert.
- [x] **AC-2:** Vorhandener Notiztext vor und nach dem Abschnitt bleibt unverändert; ein zweiter Lauf ohne neue Angaben schreibt nichts (kein PUT, gleicher ETag). — Beleg: Idempotenz: einsetzen zweimal gleich einmal (leer, Text, LF, CRLF)
- [x] **AC-3:** Ändern sich die Angaben (neue Herkunft, neues Thema), wird nur der Bereich zwischen den Marken ersetzt, nie doppelt eingefügt. — Beleg: entfernen liefert den Nutzertext mit der Marke zurück und löscht nur den echten Abschnitt
- [ ] **AC-4:** Serientermine, abgesagte Termine und Termine ohne externe Person werden nicht beschrieben; ein vorhandener eigener Abschnitt in einem solchen Termin wird entfernt.
- [ ] **AC-5:** Ist die Person oder das Konto „Nicht für Claude“ oder die Person „vergessen“, steht ihr Name in keinem Abschnitt; ein Abschnitt, der nur sie trug, wird entfernt.
- [ ] **AC-6:** Der Schalter steht ohne Einstellung auf nein; bei nein wird nie geschrieben. Wird er auf nein gesetzt, verschwinden alle eigenen Abschnitte, übriger Text bleibt, und der Schreibzustand wird gelöscht.
- [ ] **AC-7:** Das Schreiben nutzt PUT nur mit If-Match; bei 412 wird einmal neu gelesen und erneut versucht, danach bleibt der Termin unberührt und der Fehler steht im Schreibzustand. Der Abruf läuft in jedem Fall weiter.
- [x] **AC-8:** Der Abschnitt enthält nur Tatsachen aus dem Speicher, bereinigt: Eine Nachricht mit Anweisungstext, Marken, Links oder Zeilenumbrüchen im Thema erscheint nie unverändert und kann die Marken nicht fälschen; Länge und Personenzahl sind begrenzt. — Beleg: Marken in Name oder Thema werden entschärft
- [x] **AC-9:** Der Abgleich `termin_aufnehmen` wertet eine Änderung nur am eigenen Abschnitt nicht als Terminänderung (Test über Abruf, Schreiben, Abruf). — Beleg: test_ac9 und test_ac11 grün
- [ ] **AC-10:** Der Konnektor hat kein Schreibwerkzeug und importiert das Schreibmodul nicht; Schreib-Verben außer GET und PUT und fremde Hosts lehnt das Modul ab.
- [x] **AC-11:** Die sichtbaren Texte (Marken, Zeilenmuster) stehen im Textkatalog auf Deutsch und Englisch, nicht im Code. — Beleg: test_ac9 und test_ac11 grün
- [ ] **AC-12:** Die Probe P0 ist mit Ergebnis an den Betreiber berichtet und im Issue festgehalten, bevor `schreiben_kalender.py` an einem echten Kalender eingeschaltet wird; ADR 0003 und die vier Regeltexte nennen genau die zwei Ausnahmen von „nur lesen“.

## Dialog

### Runde 1
**Adversary:** Neulauf P1. Volle Suite: 2710 passed, 530 skipped (vorbestehend), 0 failed. Eigene Sonden gegen inbox/termin_notiz.py: F001 behoben, verwaiste Anfangs-Marke vor vollständigem Abschnitt, entfernen liefert den Nutzertext mit der Marke zurück und löscht nur den echten Abschnitt; nur verwaiste Marke, Ende vor Anfang und Marke mitten in der Zeile lassen den Text unverändert; zwei Abschnitte, entfernen löscht beide. F002 behoben, CRLF-Notiz wird erkannt, entfernen liefert vor, Leerzeile, nach. F003 behoben, NUL, ESC, DEL, VT entfernt, fehlende Herkunft ergibt Zeile ohne Herkunftsteil, Marken in Name oder Thema werden entschärft. Idempotenz: einsetzen zweimal gleich einmal (leer, Text, LF, CRLF).
**Implementierer:** Fixes in _bereich, bereinigen, _zeile (laut Auftrag der Hauptsitzung).

### Runde 2
**Adversary:** Gezielte Tests (test_termin_notiz, test_texte, test_speicher, test_nachschlagen, test_antworten_einstellungen): 200 passed. test_ac9 und test_ac11 grün. Restbefunde F005 LOW (entfernen setzt den Trenner als LF, auch in CRLF-Notiz) und F006 LOW (einsetzen ersetzt bei zwei vollständigen Abschnitten nur den ersten). AC-1 ganz erst mit P2 prüfbar; AC-4 bis AC-7, AC-10, AC-12 gehören zu P2/P3.
**Implementierer:** keine weiteren Änderungen.

## Herkunft der Vorbedingungen

kein Sprachprofil konfiguriert (`precondition_origins.default_lang`)

## Verdict

Confirmation:
  AC: AC-8
  Code reference: inbox/termin_notiz.py:26
  Evidence: bereinigen entfernt Umbrüche, Steuerzeichen, Links, Adressen, Nummern; abschnitt (Zeile 47) begrenzt Personen und Zeichen.
  Status: CONFIRMED

Confirmation:
  AC: AC-3
  Code reference: inbox/termin_notiz.py:63
  Evidence: _bereich findet nur vollständigen Abschnitt, einsetzen (Zeile 90) ersetzt nur diesen Bereich.
  Status: CONFIRMED

Confirmation:
  AC: AC-2
  Code reference: inbox/termin_notiz.py:90
  Evidence: einsetzen idempotent, Text davor und danach bleibt (Sonde).
  Status: CONFIRMED

Confirmation:
  AC: AC-9
  Code reference: inbox/abruf_kalender.py:177
  Evidence: _quelle_merken schreibt nur den Schreibzustand; test_ac9 grün.
  Status: CONFIRMED

Confirmation:
  AC: AC-11
  Code reference: inbox/texte_de.py:747
  Evidence: Marken und Zeilenmuster im Katalog de und en (texte_en.py:747); test_ac11 grün.
  Status: CONFIRMED

Confirmation:
  AC: P1-Speicher
  Code reference: inbox/speicher.py:2752
  Evidence: schreibzustand, setzen, löschen; Test grün.
  Status: CONFIRMED

Confirmation:
  AC: P1-Texte-en
  Code reference: inbox/texte_en.py:747
  Evidence: englische Marken, Sonde erkennt sie.
  Status: CONFIRMED

Finding:
  ID: F005
  Severity: LOW
  Category: edge_case
  Code reference: inbox/termin_notiz.py:81
  Description: entfernen setzt beim Zusammenfügen den Trenner als LF, auch in CRLF-Notiz.
  Spec requirement: AC-2 — übriger Text unverändert
  Conflict: Betrifft nur den Trenner, kein Nutzertext.
  Remediation: Zeilenende der Notiz übernehmen.

Finding:
  ID: F006
  Severity: LOW
  Category: edge_case
  Code reference: inbox/termin_notiz.py:90
  Description: einsetzen ersetzt bei zwei vollständigen Abschnitten nur den ersten.
  Spec requirement: AC-3 — nie doppelt einfügen
  Conflict: Fremd eingefügter Zweitabschnitt bleibt bis zum Entfernen.
  Remediation: Spec-Klarstellung nötig, ggf. weitere entfernen.

═══════════════════════════════════════
VERDICT: VERIFIED
═══════════════════════════════════════
F001-F003 behoben, keine neue Regression; F005/F006 LOW.
Tests: 2710 passed, 0 failed, 530 übersprungen (vorbestehend)
Checklist: AC-2, AC-3, AC-8, AC-9, AC-11 proven; AC-1 teilweise (Schreiben erst P2); AC-4..7, 10, 12 gehören zu P2/P3.

## Geprüfte Dateien

- sha256:d832be2712e13dc89045e06e8ba4cc5f8960af8f8fcc30073f005f6ca062bea7  inbox/abruf_kalender.py
- sha256:8453345990e70c57cc828a2f04990f5662bdf2a8c6b2ebbc687a706e4bbf0124  inbox/speicher.py
- sha256:054f6554e7763bd40f749b945a87fd7ba2cf775cec04f7c5fdce984e5bbfb67a  inbox/termin_notiz.py
- sha256:f48fc8b5fd01259fa95a9d24b7817126e1682e559d86e2bdbc227fdd651dfde2  inbox/texte_de.py
- sha256:ab110890210b3f0cb555233aade57da4f027c72f4c9252f8102d1011c962a45c  inbox/texte_en.py

## Prüfbasis

- base: 1a6cd6e1c93d8ef80dce6b569c1451d8ac6e47c8
- blob:7cb3712621fe41286dd5d6cc2d6a9e4fff2ddc45  inbox/abruf_kalender.py
- blob:2497c9443c34881eb79077b4ce577080003e459f  inbox/speicher.py
- blob:7997f1a2941b386b97de9a530dbf99974c9ebc06  inbox/termin_notiz.py
- blob:ecdc3fdf4c1cfc51561d9c046a8dfef00213a55c  inbox/texte_de.py
- blob:e3ce3e9fd5dfd4f64183e0986cdfebdf679acbfc  inbox/texte_en.py
- fp:ed9d4d7bb69672ae36ed15aac129d99c9edb30238ff633be55bce56d63b7166d  inbox/abruf_kalender.py
- fp:93e76c69e7918f69f5dd671728eb6eb25c04d9286c91b58d5ff2cec5e06df5bb  inbox/speicher.py
- fp:083a6072c3036e5aa1adc315f2e99801ae7c4cd3f82e0b4a9a1dd1f166a175a0  inbox/termin_notiz.py
- fp:98794a248abfec6f1b67919f23d8a99590b3adecec0d4d86442d09c271bfcdf1  inbox/texte_de.py
- fp:659362b2ffaf18c65fbbb4d89c713c7fe66e4196dc342e7bde462f3a489b6971  inbox/texte_en.py

## Geprüfte Dateien

- sha256:d832be2712e13dc89045e06e8ba4cc5f8960af8f8fcc30073f005f6ca062bea7  inbox/abruf_kalender.py
- sha256:8453345990e70c57cc828a2f04990f5662bdf2a8c6b2ebbc687a706e4bbf0124  inbox/speicher.py
- sha256:054f6554e7763bd40f749b945a87fd7ba2cf775cec04f7c5fdce984e5bbfb67a  inbox/termin_notiz.py
- sha256:f48fc8b5fd01259fa95a9d24b7817126e1682e559d86e2bdbc227fdd651dfde2  inbox/texte_de.py
- sha256:ab110890210b3f0cb555233aade57da4f027c72f4c9252f8102d1011c962a45c  inbox/texte_en.py

## Prüfbasis

- base: 1a6cd6e1c93d8ef80dce6b569c1451d8ac6e47c8
- blob:7cb3712621fe41286dd5d6cc2d6a9e4fff2ddc45  inbox/abruf_kalender.py
- blob:2497c9443c34881eb79077b4ce577080003e459f  inbox/speicher.py
- blob:7997f1a2941b386b97de9a530dbf99974c9ebc06  inbox/termin_notiz.py
- blob:ecdc3fdf4c1cfc51561d9c046a8dfef00213a55c  inbox/texte_de.py
- blob:e3ce3e9fd5dfd4f64183e0986cdfebdf679acbfc  inbox/texte_en.py
- fp:ed9d4d7bb69672ae36ed15aac129d99c9edb30238ff633be55bce56d63b7166d  inbox/abruf_kalender.py
- fp:93e76c69e7918f69f5dd671728eb6eb25c04d9286c91b58d5ff2cec5e06df5bb  inbox/speicher.py
- fp:083a6072c3036e5aa1adc315f2e99801ae7c4cd3f82e0b4a9a1dd1f166a175a0  inbox/termin_notiz.py
- fp:98794a248abfec6f1b67919f23d8a99590b3adecec0d4d86442d09c271bfcdf1  inbox/texte_de.py
- fp:659362b2ffaf18c65fbbb4d89c713c7fe66e4196dc342e7bde462f3a489b6971  inbox/texte_en.py
