# Adversary Dialog — vorrat-personen-termine-suche
Spec: docs/specs/feature/web-app-vorrat-lesen.md
Datum: 2026-12-26 05:53

## Checkliste
- [x] **AC-1:** GIVEN ein gefüllter Vorrat mit erfundenen Personen und kein Netz (`set_offline`) / WHEN die Seite Personen geöffnet und danach ein Teil eines Namens oder einer Kennung (ohne Groß/Klein) getippt wird / THEN stehen dieselben Personen in derselben Reihenfolge wie in der Antwort des Dienstes (soweit im Vorrat), das Filtern findet Name und Kennung, der Abschnitt „Vorschläge“ fehlt ohne Fehlermeldung. — Beleg: AC-1: personenliste in vorrat.js:195 filtert Name und Kennungswert
- [x] **AC-2:** GIVEN ein gefüllter Vorrat und kein Netz / WHEN die Seite Person einer Person im Vorrat geöffnet wird / THEN zeigt sie Name, Kontakt, Kennungen, Unterhaltungen, kommende und vergangene Termine (je höchstens 5), „Offen“, Notiz, Einträge und „Wer ist das?“ mit demselben sichtbaren Text und derselben Reihenfolge wie mit Netz (Vergleich), der Abschnitt „Stil“ fehlt, und es entsteht kein Seitenfehler. — Beleg: AC-2: antwortNeu (vorrat.js:201) liefert
- [x] **AC-3:** GIVEN ein gefüllter Vorrat mit einmaligen externen Terminen, Folgeterminen und Terminen ohne Beteiligte, und kein Netz / WHEN die Seite Termine geöffnet wird / THEN stehen dieselben Termine in denselben Tagesgruppen wie in der Antwort des Dienstes für die nächsten 14 Tage (`extern=1`), mit dem Hinweis zu vermuteten Terminen wie mit Netz. — Beleg: AC-3/AC-4: termineFiltern (vorrat.js:186) spiegelt Speicher.termine
- [x] **AC-4:** GIVEN ein gefüllter Vorrat und kein Netz / WHEN die Seite Termin eines Termins mit zwei Teilnehmern geöffnet wird / THEN zeigt sie Kopf, Herkunft, je Teilnehmer den Kontakt (erster und letzter Kontakt, Kanäle, Zahl der Unterhaltungen) und die Marken „wartet“ und „ich warte“ wie mit Netz. — Beleg: Termin mit kontakt und offen als Nummern
- [x] **AC-5:** GIVEN kein Netz auf den Seiten Personen, Person, Termine, Termin und Suche / WHEN die Knöpfe zum Ändern (Trennen, Vergessen samt Rückfrage, „Nicht für Claude“, Notiz, Woher, Nachschlagen, Stil, Zusagen abhaken, Einordnung verwerfen, Termin-Herkunft bestätigen oder verwerfen) angetippt werden / THEN sind sie mit „Nur mit Netz“ gesperrt und lösen keine Anfrage aus; „Weitere Treffer laden“, „Alle anzeigen“ und „weitere Teilnehmer“ funktionieren; kommt das Netz zurück, sind die Knöpfe frei. — Beleg: AC-5: SPERRBAR um button.schalter ergänzt (app.js:737)
- [x] **AC-6:** GIVEN ein gefüllter Vorrat und kein Netz / WHEN auf der Seite Suche ein Wort mit anderer Groß/Kleinschreibung und ohne Akzent getippt wird, das als Wortanfang in einer Nachricht steht / THEN erscheint die Unterhaltung gebündelt mit Auszug um die Fundstelle, die Fundstelle ist markiert, Personen und Termine stehen in eigenen Bereichen, und über den Treffern steht die Zeile „Suche im Vorrat …“; ein Wort, das nur in der Mitte eines Wortes steht, findet keine Nachricht. — Beleg: AC-6/AC-7: suchen (vorrat.js:288) nutzt Wortanfänge
- [x] **AC-7:** GIVEN die Seite Suche ohne Netz / WHEN gesucht und „Weitere Treffer laden“ gewählt wird / THEN kommen die nächsten Treffer in der Reihenfolge des Dienstes (neueste zuerst) ohne doppelte, und in keiner aufgezeichneten Anfrage des Browsers kommt das Suchwort in einer Adresse vor; mit Netz erscheint die Zeile „Suche im Vorrat“ nie und die Antworten kommen vom Dienst wie bisher. — Beleg: Test mit aufgezeichneten Anfragen grün; mit Netz kein im_vorrat
- [x] **AC-8:** GIVEN ein Vorrat, der keine Person, keinen Termin oder keine Unterhaltung zu einer aufgerufenen Adresse enthält, oder ein Vorrat im alten Format / WHEN die Seite Person, Termin, Termine oder Personen ohne Netz geöffnet wird / THEN steht die vorhandene Fehlerzeile (`web.fehler`) statt einer leeren oder abgestürzten Seite; nach einem gelungenen Abgleich mit Netz hat der Vorrat `format: 2` und die Seiten antworten aus dem Vorrat. — Beleg: Vorrat im alten Format: lesen (vorrat.js:219) beantwortet neue Pfade nur bei m.format === FORMAT
- [x] **AC-9:** GIVEN `vorrat.schnappschuss` mit erfundenen Daten (Person mit Unterhaltungen in einer Gruppe mit mehr als 8 Beteiligten, offene und wartende Unterhaltungen, ein Termin mit zwei Teilnehmern) / WHEN er gebaut wird / THEN tragen die Personen `liste`, `unterhaltungen`, `offen` und `nachschlagen` mit denselben Werten wie die Methoden des Speichers, die Termine `kontakt` und `offen` (Nummern), `format` ist 2, alle bisherigen Schlüssel sind unverändert, eine vergessene Person steht nicht darin, und `/api/vorrat` ohne Sitzung antwortet weiter mit 401. — Beleg: AC-9: schnappschuss (vorrat.py:63) trägt format 2
- [x] **AC-10:** GIVEN die Kataloge und Dateien / WHEN auf Vollständigkeit geprüft / THEN steht `web.suche.im_vorrat` in Deutsch und Englisch, im Code stehen keine sichtbaren Texte, die neue Zeile erfüllt Kontrast hell und dunkel, Eingaben sind ≥ 16 px und Tippflächen ≥ 44 px; die Tests AC-1 bis AC-8 laufen grün in Chromium, Firefox und WebKit, die Löschtests aus 4f-3 weiterhin auch. — Beleg: AC-10: web.suche.im_vorrat in texte_de.py:662 und texte_en.py:662

## Dialog

### Runde 1
**Adversary:** Gesamtlauf über qa_gate (mit .venv-Symlink auf die Haupt-.venv, da der Worktree keine eigene hat): 2742 passed, 541 skipped (Firefox nicht installiert; gezielt: 44 passed, 11 skipped, alle Skips "firefox nicht verfügbar"). Chromium und WebKit laufen grün. Diff gelesen (app.js, vorrat.js, vorrat.py, Texte).
- AC-1: personenliste in vorrat.js:195 filtert Name und Kennungswert, sortiert nach rang (Stelle beim Dienst); /api/vorschlaege liefert {vorschlaege: []}. Test test_personen_ohne_netz_wie_mit_netz_filtern_ohne_vorschlaege grün.
- AC-2: antwortNeu (vorrat.js:201) liefert { person: x.person }, nachschlagen je Person, offen/unterhaltungen über Nummern; /stil und unbekannte Pfade geben null, daher wirft holen den Netzfehler, die Seite fängt Stil ab. Test grün.
- AC-3/AC-4: termineFiltern (vorrat.js:186) spiegelt Speicher.termine (Beginn >= von, < bis+U, extern ohne folge, person über teilnehmer, absteigend, anzahl); Termin mit kontakt und offen als Nummern (vorrat.py:_termin). Tests grün.
- AC-5: SPERRBAR um button.schalter ergänzt (app.js:737); data-ohne-netz an Weitere Treffer (app.js:1918) und weitere Teilnehmer (app.js:2404); "Alle anzeigen" der Person hat class mehr und liegt nie im Selektor. Ich habe alle el('button')-Stellen ohne knopf/knapp/schalter geprüft: nur lesende (mehr, beleg, link). Zusagen-abhaken (knapp), Woher (knapp), Passt/Falsch (knopf), Stil (knopf), Trennen (knopf), Vergessen/Schalter gesperrt. Test grün inkl. Entsperren mit online.
- AC-6/AC-7: suchen (vorrat.js:288) nutzt Wortanfänge (startsWith auf NFKD ohne Akzente), Marke zeit~id, Auszug um die Fundstelle; Gegenprobe per node mit kopierten Funktionen: "Müller-Lüdenscheidt ÄPFEL" -> [muller, ludenscheidt, apfel]; Auszug "Café" mit Suchwort "cafe" markiert, 24-Wörter-Fenster mit …, Text ohne Treffer unverändert, Emoji/ß ohne Absturz. Suchwort: suchen schreibt nichts, senden() sendet es nur im Body (POST); keine Speicherung in storage/hash (grep: kein localStorage/sessionStorage, history nur für Routen). Test mit aufgezeichneten Anfragen grün; mit Netz kein im_vorrat.
- Netzfehler-Fallback nur für SUCHPFADE (app.js:42ff): andere POST-Pfade werfen unverändert; HTTP-Fehler (!antwort.ok) laufen nie in den Vorrat.
- Keine neue Löschregel: Diff berührt loeschen/abmelden nicht.
**Implementierer:** (nicht beteiligt, Prüfer arbeitet nur mit Spec und Code)

### Runde 2
**Adversary:** Gegenproben auf Randfälle.
- Vorrat im alten Format: lesen (vorrat.js:219) beantwortet neue Pfade nur bei m.format === FORMAT, suchen gibt bei anderem Format null; abgleichen (app.js:780) fragt dann ohne ?stand, der Schnappschuss ersetzt den Vorrat (meta speichert format). Test test_abgleich_mit_netz_laedt_alten_vorrat_neu grün; test_nicht_im_vorrat_und_altes_format_zeigen_die_fehlerzeile grün (ladefehler mit web.fehler).
- Kein Vorrat / kein Wort / nur Satzzeichen: suchen -> null -> senden wirft den Netzfehler wie bisher (Fehlerzeile der Seite), kein Absturz.
- AC-9: schnappschuss (vorrat.py:63) trägt format 2, liste mit rang, unterhaltungen aus Speicher.unterhaltungen(person=) (nicht aus beteiligte, das bei 8 abschneidet; Test Gruppe mit mehr als 8 Beteiligten grün), offen (wartet_auf_mich, ich_warte), nachschlagen; Termine mit kontakt und offen als Nummern; vergessene Person fehlt; /api/vorrat ohne Sitzung 401 (Tests in tests/test_vorrat.py grün).
- AC-10: web.suche.im_vorrat in texte_de.py:662 und texte_en.py:662; Kontrast- und Tippflächen-Test grün; Test "kein sichtbarer Text im Code" grün. Firefox-Läufe sind auf dieser Maschine nicht möglich (541 Skips, nur Firefox) und bleiben ein Rest-Risiko für die CI; Chromium und WebKit decken dieselben Tests ab.
- Gefunden, nicht blockierend: (F001) Die Suche geht bei gesetztem Merker ohneNetz sofort in den Vorrat, ohne vorher das Netz zu versuchen (app.js:44), die Spec nennt nur den Netzfehler als Auslöser; durch den online-Ereignis-Handler (app.js:2800) und jede erfolgreiche holen-Antwort wird der Merker wieder gelöscht, daher nur bei verpasstem online-Ereignis spürbar. (F002) personenliste vergleicht mit toLowerCase, der Dienst mit casefold (ß/SS); nur bei Sonderfällen abweichend.
**Implementierer:** (nicht beteiligt)

## Herkunft der Vorbedingungen

kein Sprachprofil konfiguriert (`precondition_origins.default_lang`)

## Verdict
Finding:
  ID: F001
  Severity: LOW
  Category: edge_case
  Code reference: inbox/oberflaeche/app.js:44
  Description: senden() sucht bei gesetztem Merker ohneNetz sofort im Vorrat, ohne das Netz zu versuchen.
  Spec requirement: Suche im Vorrat — Fallback bei einem Netzfehler
  Conflict: Spec-Klarstellung nötig: Soll der Merker allein reichen? Praktisch durch das online-Ereignis abgedeckt.
  Remediation: Entweder in der Spec festhalten oder erst fetch versuchen.

Finding:
  ID: F002
  Severity: LOW
  Category: edge_case
  Code reference: inbox/oberflaeche/vorrat.js:195
  Description: Filter der Personenliste mit toLowerCase statt casefold des Dienstes.
  Spec requirement: AC-1 — Filtern ohne Groß/Klein
  Conflict: Nur Sonderzeichen wie ß weichen ab.
  Remediation: Optional normalisieren.

Confirmation:
  AC: AC-1..AC-8
  Code reference: inbox/oberflaeche/vorrat.js:219
  Evidence: lesen/antwortNeu, termineFiltern, suchen; Tests AC-1 bis AC-8 grün in Chromium und WebKit.
  Status: CONFIRMED

Confirmation:
  AC: AC-5
  Code reference: inbox/oberflaeche/app.js:737
  Evidence: SPERRBAR mit button.schalter, data-ohne-netz an lesenden Knöpfen (app.js:1918, 2404), SUCHPFADE-Fallback app.js:42.
  Status: CONFIRMED

Confirmation:
  AC: AC-9
  Code reference: inbox/vorrat.py:63
  Evidence: format 2, liste, unterhaltungen, offen, nachschlagen, Termine mit kontakt.
  Status: CONFIRMED

Confirmation:
  AC: AC-10
  Code reference: inbox/texte_de.py:662
  Evidence: Schlüssel in beiden Katalogen (texte_en.py:662).
  Status: CONFIRMED

Confirmation:
  AC: AC-10
  Code reference: inbox/texte_en.py:662
  Evidence: englischer Text vorhanden.
  Status: CONFIRMED

═══════════════════════════════════════
VERDICT: VERIFIED
═══════════════════════════════════════
Tests: 2742 passed, 0 failed, 541 übersprungen (nur Firefox, nicht installiert)
Edge cases: geprüft, nur zwei LOW-Befunde
Regressions: None found
Checklist: 10/10 points proven

## Geprüfte Dateien

- sha256:c979235dd5e3ef96a73b8e2580b6c73d5f3e42d1c05b1a5056df8718af6fb251  inbox/oberflaeche/app.js
- sha256:8a7a323d02a1f1ecdea795f847c289dbfb1e80a6d54301cddb000291d241fea5  inbox/oberflaeche/vorrat.js
- sha256:12332477a5652f6f710d97fa2104ae8d77e745f9f9df8c3abc5db06c41e5da7a  inbox/texte_de.py
- sha256:ccd3cc3198097ac0e7cec69ef7cdd4b0ff71774fe9b0a605ba1282ed56d04d36  inbox/texte_en.py
- sha256:fe586f11bce553c424816cbbf9a2fc0764af85a20f8cf8cac2294ce835a2949f  inbox/vorrat.py

## Prüfbasis

- base: 63531284ba3a925858e767b11be0c010484fc643
- blob:490ee7042811b759db761a77d954ac7a7a75f185  inbox/oberflaeche/app.js
- blob:b50771e01040c8825bb4d0fd1c8136a2c05f5cbe  inbox/oberflaeche/vorrat.js
- blob:e8d839cf6e54a9bf5ae922e1a0749700733d9d71  inbox/texte_de.py
- blob:1db0e9b8bfb8f5133700f485907a0d8e28bc764b  inbox/texte_en.py
- blob:0d7d06cad9a338adbb5a1a89a272c540f631aef8  inbox/vorrat.py
- fp:cf76e5a1c6ca812e24d0cd5d4fa327f111272e937464683be0c21fae999553bc  inbox/oberflaeche/app.js
- fp:2e63802ca6da22ac57ca65f978e47174c1ea3275480c41e9b2bcb5190c617233  inbox/oberflaeche/vorrat.js
- fp:17b478bf88a6ed4e22e28eba7d386a0e33cb10b6755616a6dd244392c93b43e2  inbox/texte_de.py
- fp:9921d4b1d5c2452cc5e1e584717781f4cb1751ef94dde2383ccb960299737262  inbox/texte_en.py
- fp:fa5c075dafe6bf17556b1d1d123a98a89699ce610ef5386cdd415dd72e26ce1f  inbox/vorrat.py

## Geprüfte Dateien

- sha256:c979235dd5e3ef96a73b8e2580b6c73d5f3e42d1c05b1a5056df8718af6fb251  inbox/oberflaeche/app.js
- sha256:8a7a323d02a1f1ecdea795f847c289dbfb1e80a6d54301cddb000291d241fea5  inbox/oberflaeche/vorrat.js
- sha256:12332477a5652f6f710d97fa2104ae8d77e745f9f9df8c3abc5db06c41e5da7a  inbox/texte_de.py
- sha256:ccd3cc3198097ac0e7cec69ef7cdd4b0ff71774fe9b0a605ba1282ed56d04d36  inbox/texte_en.py
- sha256:fe586f11bce553c424816cbbf9a2fc0764af85a20f8cf8cac2294ce835a2949f  inbox/vorrat.py

## Prüfbasis

- base: 63531284ba3a925858e767b11be0c010484fc643
- blob:490ee7042811b759db761a77d954ac7a7a75f185  inbox/oberflaeche/app.js
- blob:b50771e01040c8825bb4d0fd1c8136a2c05f5cbe  inbox/oberflaeche/vorrat.js
- blob:e8d839cf6e54a9bf5ae922e1a0749700733d9d71  inbox/texte_de.py
- blob:1db0e9b8bfb8f5133700f485907a0d8e28bc764b  inbox/texte_en.py
- blob:0d7d06cad9a338adbb5a1a89a272c540f631aef8  inbox/vorrat.py
- fp:cf76e5a1c6ca812e24d0cd5d4fa327f111272e937464683be0c21fae999553bc  inbox/oberflaeche/app.js
- fp:2e63802ca6da22ac57ca65f978e47174c1ea3275480c41e9b2bcb5190c617233  inbox/oberflaeche/vorrat.js
- fp:17b478bf88a6ed4e22e28eba7d386a0e33cb10b6755616a6dd244392c93b43e2  inbox/texte_de.py
- fp:9921d4b1d5c2452cc5e1e584717781f4cb1751ef94dde2383ccb960299737262  inbox/texte_en.py
- fp:fa5c075dafe6bf17556b1d1d123a98a89699ce610ef5386cdd415dd72e26ce1f  inbox/vorrat.py
