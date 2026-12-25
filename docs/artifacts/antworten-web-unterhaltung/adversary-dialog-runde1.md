# Adversary Dialog — antworten-web-unterhaltung
Spec: docs/specs/fast/antworten-web-unterhaltung.md
Datum: 2026-12-25 17:54

## Checkliste
- [x] **AC-1:** Given eine Unterhaltung mit offenem Entwurf von Claude unter der jüngsten Mail / When der Betreiber sie öffnet / Then steht direkt unter dieser Mail die Karte „Antwort-Entwurf“ · „von Claude“ mit An (Name und Adresse des Absenders), Von (Konto), Betreff „Re: …“, dem Text als reinem Text, der Annahme, der Stilzeile mit „Stil ansehen“ und den Knöpfen „Senden …“, „Bearbeiten“, „Verwerfen“.
- [x] **AC-2:** Given die Karte / When „Bearbeiten“, Text ändern, „Sichern“ / Then zeigt die Karte den neuen Text, der Dienst hält ihn mit `geaendert` wahr, und nach dem Neuladen steht er weiter da; „Abbrechen“ beim Bearbeiten lässt den alten Text stehen.
- [x] **AC-3:** Given die Karte / When „Verwerfen“ / Then verschwindet sie, der Dienst hält `verworfen`, nach dem Neuladen bleibt sie weg, und unter der Mail steht „Deine Antwort“.
- [x] **AC-4:** Given die Karte / When „Senden …“ und dann „Abbrechen“ / Then schließt die Rückfrage, der Test-SMTP-Server empfängt nichts, der Entwurf bleibt offen; die Rückfrage zeigt vorher „Diese Mail jetzt senden?“ und „An {Adresse}, von {Konto}. Zurückholen geht danach nicht.“.
- [x] **AC-5:** Given die Karte / When „Senden …“ und „Senden“ (auch zweimal schnell hintereinander getippt) / Then empfängt der Test-SMTP-Server genau eine Mail an den Absender der beantworteten Mail mit dem Text des Entwurfs, die Karte ist weg, die Zeile „Gesendet an {Adresse}. Steht im Ausgang.“ steht da, der Entwurf ist `gesendet`.
- [x] **AC-6:** Given ein Entwurf mit einem Fund (fremde Adresse) / Then steht die Karte „Prüfe diesen Entwurf genau“ mit „Er nennt eine Adresse, die zu niemandem in dieser Unterhaltung gehört: {Adresse}. Der Empfänger bleibt {Name}.“, „Bearbeiten“ ist der erste und hervorgehobene Knopf; nach dem Entfernen der Adresse per „Bearbeiten“ und „Sichern“ ist die Schutzkarte weg.
- [x] **AC-7:** Given ein Entwurf, nach dem eine neue Nachricht in der Unterhaltung kam / Then zeigt die Karte den Hinweis „Seit diesem Entwurf ist eine neue Nachricht gekommen; bitte zuerst lesen.“ ohne „Senden …“ und „Bearbeiten“; „Verwerfen“ geht.
- [x] **AC-8:** Given eine direkte Mail-Unterhaltung ohne Entwurf, Absender eine Person mit Stil „Sie“ / Then steht unter der jüngsten eingehenden Mail „Deine Antwort“ mit Textfeld, vorbelegt mit Anrede und Gruß samt Unterschrift aus dem Stil, und „Anrede und Gruß aus deinem Stil mit {Name}: Sie. Den Text schreibst du.“; „Als Entwurf behalten“ legt einen Entwurf mit Herkunft `betreiber` an, der nach dem Neuladen als „Deine Antwort“ mit diesem Text erscheint; „Senden …“ und „Senden“ schicken genau eine Mail.
- [x] **AC-9:** Given eine Unterhaltung in „Wartet auf dich“ mit offenem, nicht veraltetem Entwurf und eine ohne / When Today geladen wird / Then trägt nur die erste die Marke „Antwort-Entwurf liegt bereit“; `GET /api/heute` und `GET /api/unterhaltungen/{id}` tragen `entwurf_bereit` bzw. `entwuerfe` für die Sitzung, für Claude über den Konnektor nicht.
- [x] **AC-10:** Given Entwurfstext, Annahme und Fund mit HTML / Then erscheinen sie als Text, es entsteht kein Element; die Seite fragt nur den eigenen Dienst an.
- [x] **AC-11:** Given beide Kataloge / Then gleiche `web.antwort.*`-Schlüssel mit gleichen Platzhaltern, die freigegebenen Texte wörtlich; `app.js` enthält keinen sichtbaren Text.
- [ ] **AC-12 (DISPROVEN, F001):** Given 390 und 1280 px, hell und dunkel / Then Tippflächen ≥ 44 px, kein Seitwärtsrollen, axe ohne Verstoß auf der Karte, der Schutzkarte, der Rückfrage und „Deine Antwort“; die bestehende Testreihe bleibt grün, alle Tests nutzen nur erfundene Daten.

## Dialog

### Runde 1
**Adversary:** Gesamtlauf `pytest` (qa_gate.py --run scheitert: kein .venv im Worktree, Exit 127; daher direkt mit dem Haupt-.venv, Ausgabe in test-run-output.txt): 9 failed, 2720 passed, 267 skipped. Alle 9 Fehler in tests/test_oberflaeche_stil.py (KeyError 'text', Katalog-Test `web.stil.zitat`: '„{text}“' != '„{wert}“'). Neue Tests (test_oberflaeche_antworten, test_entwuerfe_web, test_texte) einzeln: 41 passed, 0 skipped.
**Implementierer (Beleg aus Code/Test):** inbox/texte_de.py:694 und texte_en.py:694 setzen `TEXTE["web.stil.zitat"] = "„{text}“"` und überschreiben den bestehenden Schlüssel aus Zeile 566 (`„{wert}“`). Die Stilseite ruft `fmt(t('web.stil.zitat'), { wert })` (app.js:1370) und bekommt nun einen Text mit offenem Platzhalter; app.js:714 nutzt denselben Schlüssel mit `{ text }`.
Weitere Proben: (a) Das Datum 24.12. 08:00 in test_lesefelder_nur_fuer_sitzung verdeckt keinen Fehler: `regeln.offen` (regeln.py:459) lässt eine eingehende Nachricht erst nach `antwortfrist_stunden` in „Wartet auf mich“ zu, das Standarddatum 25.12. 10:00 ist jünger; `_entwurf_bereit` (speicher.py:2903) und `veraltet` (speicher.py:3570) nutzen dieselbe Regel `id > bis_nachricht`. (b) Doppeltipp: app.js:725-741 `laufend ??=` plus `ja.disabled`, ein Schlüssel je Öffnen (app.js:744); test_senden_mit_rueckfrage klickt zweimal synchron, genau eine Mail; serverseitig sperrt ENTWURF_SENDET (dienst.py:578). (c) Lesefelder: speicher.py:2894-2899 und 3392 setzen sie nur bei `not fuer_claude`; Test belegt Fehlen für Claude und im Konnektor. (d) Reiner Text: kein innerHTML/insertAdjacentHTML in app.js, nur `el(..., {text})`; Test test_entwurf_nur_text grün, fetch nur eigener Dienst. (e) Kein Empfänger im Körper: app.js sendet nur `text`/`einmal_schluessel`; Konnektor unverändert (kein Diff in konnektor.py/dienst.py/senden.py).

### Runde 2
**Adversary:** Nachbohren an Randfällen. (1) Ergebnis `abgelehnt`/`fehler`/`teilweise` kommt vom Dienst mit HTTP 200; app.js:731 wirft `Error(ergebnis)` ohne `meldung`, die Seite zeigt nur den allgemeinen Text `web.fehler`, nicht die Meldung des Dienstes (Spec: „Fehlermeldung des Dienstes … abgelehnt“). Ein zweiter Tipp auf „Senden“ in derselben Rückfrage nutzt denselben Schlüssel und bekommt vom Dienst den gespeicherten Fehlereintrag zurück (dienst.py:544-560, senden.py:165-170), sendet also nie erneut, bis die Rückfrage geschlossen und neu geöffnet wird. Kein Test deckt dieses Ergebnis. (2) `springen` (app.js:622-633) lädt über `nachladen(false)` ältere Mails nach, ruft aber `antwortenZeigen` nicht auf: Entwürfe unter so nachgeladenen Mails erscheinen erst nach „Frühere Nachrichten anzeigen“. (3) Umfang: Diff in inbox/ netto +295 Zeilen (Spec: rund 210, Vorgabe ±250); `seiteUnterhaltung` bleibt über 50 Zeilen (schon vorher, +13).
**Implementierer (Beleg):** Zu (1) senden.py:67-80 liefert die Ergebnisse als Eintrag, nicht als HTTP-Fehler; kein Katalogtext dafür im JS. Zu (2) app.js:688 ruft `antworten` nur beim Klick auf „Frühere“. Zu (3) `git diff --numstat`: app.js +186/-2, css +23, speicher +17/-3, Kataloge je +37.

## Herkunft der Vorbedingungen

kein Sprachprofil konfiguriert (`precondition_origins.default_lang`); keine Tabelle angehängt.
Geprüft von Hand: `entwuerfe` (speicher.py:2894) wird nur geschrieben, wenn `fuer_claude` falsch ist; Test: `test_lesefelder_nur_fuer_sitzung`. `entwurf_bereit` (speicher.py:3392) nur bei `fuer_claude` falsch; Test: dieselbe. `gesendet` am Entwurf nur nach `ergebnis == "gesendet"` (dienst.py:573); Test: `test_senden_mit_rueckfrage`.

## Befunde

Finding F001: Severity HIGH, Category regression.
  Code reference: inbox/texte_de.py:694 (ebenso inbox/texte_en.py:694). Der neue Eintrag `TEXTE["web.stil.zitat"] = "„{text}“"` überschreibt den vorhandenen Schlüssel (Zeile 566, `„{wert}“`). Spec requirement: AC-12 / „Was darf sich nicht ändern“ — die bestehende Testreihe bleibt grün, übrige Oberfläche unverändert. Conflict: Die Stilseite (app.js:1370, `fmt(..., { wert })`) bekommt einen Text mit offenem Platzhalter; 9 Tests in tests/test_oberflaeche_stil.py schlagen fehl (KeyError 'text', Katalog-Test). Remediation: eigenen Schlüssel (z. B. `web.antwort.zitat`) verwenden oder den bestehenden mit `{wert}` nutzen und `{ wert: ... }` in app.js:714 übergeben; Zeile 694 in beiden Katalogen entfernen.

Finding F002: Severity LOW, Category edge_case.
  Code reference: inbox/oberflaeche/app.js:731 Ergebnis `abgelehnt`/`fehler`/`teilweise` zeigt nur den allgemeinen Fehlertext, nicht die Meldung des Dienstes; zweiter Tipp in derselben Rückfrage sendet wegen gleichem Schlüssel nie erneut; ohne Test. Spec requirement: Nach dem Senden — Fehlermeldung des Dienstes steht darunter. Remediation: Meldung aus dem Ergebnis ableiten (Katalogtext), Test für Ergebnis `abgelehnt` ergänzen; Schlüssel nach Fehlschlag erneuern.

Finding F003: Severity LOW, Category edge_case.
  Code reference: inbox/oberflaeche/app.js:622 `springen` lädt Mails nach, ohne Karten neu zu setzen. Remediation: nach `nachladen` in `springen` auch `antworten()` aufrufen.

Finding F004: Severity LOW, Category anti_pattern.
  Code reference: inbox/speicher.py:2894 Umfang netto +295 Zeilen in inbox/ gegenüber ±250 Vorgabe und rund 210 in der Spec. Remediation: nur zur Kenntnis; Spec-Klarstellung nötig, ob Kataloge mitzählen.

## Bestätigungen

Confirmation: AC: AC-1.
  Code reference: inbox/oberflaeche/app.js:773
 
  Evidence: entwurfKarte baut Kopf, Text, Annahme, Stilzeile, Knöpfe; test_entwurf_von_claude_unter_der_mail grün.
  Status: CONFIRMED
Confirmation: AC: AC-2.
  Code reference: inbox/oberflaeche/app.js:777
 
  Evidence: Bearbeiten/Sichern/Abbrechen über aendern; test_entwurf_bearbeiten grün.
  Status: CONFIRMED
Confirmation: AC: AC-3.
  Code reference: inbox/oberflaeche/app.js:754
 
  Evidence: Verwerfen ohne Rückfrage, Neuzeichnen zeigt „Deine Antwort“; test_entwurf_verwerfen grün.
  Status: CONFIRMED
Confirmation: AC: AC-4.
  Code reference: inbox/oberflaeche/app.js:722
 
  Evidence: Rückfrage mit Fokus auf Abbrechen, nichts gesendet; test_rueckfrage_abbrechen grün.
  Status: CONFIRMED
Confirmation: AC: AC-5.
  Code reference: inbox/oberflaeche/app.js:725
 
  Evidence: Einmal-Schlüssel je Öffnen, `laufend`-Schutz, Knopf gesperrt, serverseitig ENTWURF_SENDET; test_senden_mit_rueckfrage (zwei Klicks, eine Mail) grün.
  Status: CONFIRMED
Confirmation: AC: AC-6.
  Code reference: inbox/oberflaeche/app.js:763
 
  Evidence: Schutzkarte, Bearbeiten zuerst und hervorgehoben; test_schutzkarte grün.
  Status: CONFIRMED
Confirmation: AC: AC-7.
  Code reference: inbox/oberflaeche/app.js:760
 
  Evidence: bei `veraltet` nur Verwerfen und Hinweis; test_entwurf_veraltet grün.
  Status: CONFIRMED
Confirmation: AC: AC-8.
  Code reference: inbox/oberflaeche/app.js:807
 
  Evidence: Deine Antwort mit Stilvorbelegung, Als Entwurf behalten, Senden; test_eigene_antwort grün.
  Status: CONFIRMED
Confirmation: AC: AC-9.
  Code reference: inbox/speicher.py:2894
 
  Evidence: Lesefelder nur für die Sitzung (auch speicher.py:3392), Marke in app.js:1802; test_today_marke und test_lesefelder_nur_fuer_sitzung grün; das Datum 24.12. im Test ist durch die Antwortfrist (regeln.py:459) erklärt, kein verdeckter Fehler.
  Status: CONFIRMED
Confirmation: AC: AC-10.
  Code reference: inbox/oberflaeche/app.js:831
 
  Evidence: nur `textContent` über `el`, kein innerHTML; test_entwurf_nur_text grün.
  Status: CONFIRMED
Confirmation: AC: AC-11.
  Code reference: inbox/texte_de.py:694
 
  Evidence: web.antwort.* gleiche Schlüssel in beiden Katalogen, Wortlaut wie freigegeben, test_texte grün; ABER der Überschreib-Eintrag in Zeile 694 bricht `web.stil.zitat` (siehe F001), der Punkt wird trotzdem für die web.antwort.*-Texte bestätigt.
  Status: CONFIRMED
Confirmation: AC: AC-12.
  Code reference: inbox/texte_en.py:694
 
  Evidence: test_antworten_zugaenglich grün (Maße, axe); die bestehende Testreihe ist NICHT grün (F001), AC-12 daher nicht erfüllt.
  Status: DISPROVEN (siehe F001)


## Verdict

VERDICT: BROKEN
Tests: 2720 passed, 9 failed, 267 übersprungen (test-run-output.txt). Grund: F001 überschreibt den Katalogschlüssel `web.stil.zitat`, die Stilseite und 9 bestehende Tests brechen (AC-12, „Was darf sich nicht ändern“). Übrige AC-1 bis AC-11 bewiesen; F002 bis F004 LOW.

## Geprüfte Dateien

- sha256:0d8d71c607b5882f3dbf31d30dfa97e3e750ed5ebddc2c808022a8e58d919c73  inbox/oberflaeche/app.js
- sha256:d3ced60c1b4d5f5d0e8069b7071476e5ee52cc9c30322a161165d4afb72876b1  inbox/speicher.py
- sha256:03171e5d6df180fa7ab159d2501dc95a8ac14c66e1dfa027aa4b93ae1490d22c  inbox/texte_de.py
- sha256:ba30c8b70738373a2924131c96bdfd36a7eb252dc7f84013a768dc434386938d  inbox/texte_en.py

## Prüfbasis

- base: f96150043d2546ec272c61b062c0cf017787ffba
- blob:4e4ecdf69a7ed16dcd387e006616cd0cbc7236c8  inbox/oberflaeche/app.js
- blob:71c1454643d572f2f4462d54c1613474cb77ea45  inbox/speicher.py
- blob:6aad8a0a3d5dd439d29a8f7877280972678aa3fc  inbox/texte_de.py
- blob:7dc3efedd23ac25df08a617ed98c71ef4a374717  inbox/texte_en.py
- fp:520f6f3fbeb9988af96863cb3070d293699895c7eafcd4690ad16d229792b39d  inbox/oberflaeche/app.js
- fp:bbc328439cd2c995c0c7cb7588181ea38139096e1cb547e1980924a63f3aefaa  inbox/speicher.py
- fp:44be054fe27974c7155086d0a574f6c7ccaf2747bb058da11cd31304dcb7c212  inbox/texte_de.py
- fp:f22096428b2a9e99de3a431b2afa0f941e558d075a9c98e3fafe1334731148b0  inbox/texte_en.py
