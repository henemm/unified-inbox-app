# Adversary Dialog — antworten-web-unterhaltung
Spec: docs/specs/fast/antworten-web-unterhaltung.md
Datum: 2026-12-25 18:29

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
- [x] **AC-12:** Given 390 und 1280 px, hell und dunkel / Then Tippflächen ≥ 44 px, kein Seitwärtsrollen, axe ohne Verstoß auf der Karte, der Schutzkarte, der Rückfrage und „Deine Antwort“; die bestehende Testreihe bleibt grün, alle Tests nutzen nur erfundene Daten.

## Dialog

### Runde 1
**Adversary:** Nachprüfung von Commit 88c78a5 gegen a68ee08 (Diff: app.js +9/-2 mit Dateizeilen, texte_de/en je -1, ein neuer Test). Unveränderte Punkte siehe adversary-dialog-runde1.md. Gesamtlauf `.venv/bin/python -m pytest tests/`: 1 failed, 2729 passed, 267 skipped (1:03 h). Der eine Fehler: test_oberflaeche_heute.py::test_masse_und_barrierefreiheit_mit_daten[/#/heute-groesse1-light] mit `Page.goto: net::ERR_CONNECTION_RESET` (Verbindungsabbruch beim Laden, kein Assertion-Fehler). Gezielte Wiederholung dieses Tests samt allen Stil-Tests und dem neuen Test: 54 passed.
**Implementierer (Beleg):** F001: `grep web.stil.zitat` findet nur noch texte_de.py:566 und texte_en.py:566 (`{wert}`); app.js:716 übergibt `{ wert }`, app.js:1375 unverändert. Doppelte Katalogschlüssel (Zeilen `"…":` und `TEXTE["…"]`) in beiden Katalogen: keine. Alle 9 früheren Stil-Fehler sind weg. F002: app.js:733-736 wirft bei Ergebnis != gesendet einen Fehler mit `meldung` aus `ausgang.fehlertext`; test_senden_abgelehnt_zeigt_meldung prüft Ergebnis `abgelehnt` in der Datenbank, den Fehlertext in `.ortzeile.fehler`, keine Zeile „Gesendet“, Karte bleibt, Entwurf `offen`. F003: app.js:624-629 ruft nach dem Nachladen `antworten()` auf.

### Runde 2
**Adversary:** Gegenproben. (1) Die Zeile `teilweise`/`fehler` nutzt denselben Zweig wie `abgelehnt` (app.js:733), nur `abgelehnt` ist durch einen Test belegt; `fehlertext` ist für alle drei von senden.py:73-82 gefüllt. Leerer Fehlertext fällt auf den allgemeinen Text zurück (`meldung: ''`, app.js:736 und `f.meldung || t('web.fehler')`). (2) Restpunkt aus Runde 1: Nach einem Fehler sendet ein zweiter Tipp in derselben Rückfrage wegen gleichem Schlüssel nicht erneut (bleibt, Dienst-Verhalten laut Spec „derselbe Schlüssel“); der Fehlertext macht den Zustand jetzt sichtbar. (3) F003-Pfad `springen` ist ohne eigenen Test; Code geprüft: `nachgeladen` wird vor der Schleife bestimmt, `antworten()` läuft nach der Schleife, nicht bei bereits geladenem Ziel (kein doppeltes Zeichnen). (4) Der einzelne Fehlschlag im Gesamtlauf ist ein Verbindungsabbruch des Test-Browsers unter Last (ERR_CONNECTION_RESET), die Wiederholung ist grün; kein Zusammenhang mit der Änderung (Diff berührt weder Heute-Seite noch Maße).
**Implementierer (Beleg):** siehe oben; Gesamtlauf-Ausgabe in test-run-output.txt.

## Herkunft der Vorbedingungen

kein Sprachprofil konfiguriert (`precondition_origins.default_lang`); keine Tabelle angehängt. Neue Schreibstelle seit Runde 1: `meldung` im Sendefehler (app.js:736), nur bei Ergebnis != gesendet; Test: test_senden_abgelehnt_zeigt_meldung. Übrige Herkunft unverändert, siehe adversary-dialog-runde1.md.

## Klarstellungen

F004 (Umfang): Klarstellung des Tech Leads: Katalogzeilen sind Textdaten, nicht App-Code; App-Code ohne Kataloge rund 235 Zeilen (app.js ~184, app.css 23, speicher.py ~14 netto), innerhalb ±250. Befund F004 damit erledigt.

## Bestätigungen

Confirmation: AC: AC-1 bis AC-11 unverändert aus adversary-dialog-runde1.md, Neu geprüft:
Confirmation: AC: AC-5
  Code reference: inbox/oberflaeche/app.js:733
  Evidence: Ergebnis abgelehnt/teilweise/fehler zeigt den Fehlertext des Dienstes; test_senden_abgelehnt_zeigt_meldung grün
  Status: CONFIRMED
Confirmation: AC: AC-9
  Code reference: inbox/speicher.py:2894
  Evidence: unverändert seit Runde 1, Tests grün
  Status: CONFIRMED
Confirmation: AC: AC-11
  Code reference: inbox/texte_de.py:566
  Evidence: web.stil.zitat nur noch einmal (`{wert}`), ebenso inbox/texte_en.py:566; keine doppelten Schlüssel
  Status: CONFIRMED
Confirmation: AC: AC-12
  Code reference: inbox/texte_en.py:566
  Evidence: bestehende Reihe grün bis auf einen Verbindungsabbruch im Browser unter Last (ERR_CONNECTION_RESET), Wiederholung grün
  Status: CONFIRMED
Confirmation: AC: F003
  Code reference: inbox/oberflaeche/app.js:629
  Evidence: springen ruft antworten() nach dem Nachladen
  Status: CONFIRMED

## Verdict

VERDICT: VERIFIED
F001 bis F003 behoben, F004 laut Klarstellung erledigt. Gesamtlauf 2729 passed, 1 failed (ERR_CONNECTION_RESET im Browser, gezielte Wiederholung grün), 267 übersprungen. Restbefund: LOW, kein Test für `teilweise`/`fehler` und `springen`.

## Geprüfte Dateien

- sha256:676d864acd8a2894f7fb1583dfca910729445407ce2c1890d1027ec163e26e09  inbox/oberflaeche/app.js
- sha256:d3ced60c1b4d5f5d0e8069b7071476e5ee52cc9c30322a161165d4afb72876b1  inbox/speicher.py
- sha256:4cf049857745a42b7dc2fc1ad3f01b3ebaca9c30f52d4a8ec0be8cc47e61d11b  inbox/texte_de.py
- sha256:789356fb0689b904d8acaf6f2b43535a4d7ce42593cca10aa55dbfa919b8593a  inbox/texte_en.py

## Prüfbasis

- base: f96150043d2546ec272c61b062c0cf017787ffba
- blob:2510d5588458f14718730dbaef0667cff5ae91c0  inbox/oberflaeche/app.js
- blob:71c1454643d572f2f4462d54c1613474cb77ea45  inbox/speicher.py
- blob:18654a70d71e1a5069e8633a14f7e45a76a01529  inbox/texte_de.py
- blob:48da99a936db15c120b813229fa777f700154e7b  inbox/texte_en.py
- fp:9eae53c344246819487e86ee358dc5dfe5efd758332c5afef15184a3b577cccf  inbox/oberflaeche/app.js
- fp:bbc328439cd2c995c0c7cb7588181ea38139096e1cb547e1980924a63f3aefaa  inbox/speicher.py
- fp:fd08a75f07060a1ca9f32f105664d01b2c029de955dd65d71a90a332750bcfcf  inbox/texte_de.py
- fp:ae1ce1b9794fc1480f75db7b72147f4703aa8902b405a33a4dfcd64d50a8fff2  inbox/texte_en.py

## Geprüfte Dateien

- sha256:676d864acd8a2894f7fb1583dfca910729445407ce2c1890d1027ec163e26e09  inbox/oberflaeche/app.js
- sha256:d3ced60c1b4d5f5d0e8069b7071476e5ee52cc9c30322a161165d4afb72876b1  inbox/speicher.py
- sha256:4cf049857745a42b7dc2fc1ad3f01b3ebaca9c30f52d4a8ec0be8cc47e61d11b  inbox/texte_de.py
- sha256:789356fb0689b904d8acaf6f2b43535a4d7ce42593cca10aa55dbfa919b8593a  inbox/texte_en.py

## Prüfbasis

- base: f96150043d2546ec272c61b062c0cf017787ffba
- blob:2510d5588458f14718730dbaef0667cff5ae91c0  inbox/oberflaeche/app.js
- blob:71c1454643d572f2f4462d54c1613474cb77ea45  inbox/speicher.py
- blob:18654a70d71e1a5069e8633a14f7e45a76a01529  inbox/texte_de.py
- blob:48da99a936db15c120b813229fa777f700154e7b  inbox/texte_en.py
- fp:9eae53c344246819487e86ee358dc5dfe5efd758332c5afef15184a3b577cccf  inbox/oberflaeche/app.js
- fp:bbc328439cd2c995c0c7cb7588181ea38139096e1cb547e1980924a63f3aefaa  inbox/speicher.py
- fp:fd08a75f07060a1ca9f32f105664d01b2c029de955dd65d71a90a332750bcfcf  inbox/texte_de.py
- fp:ae1ce1b9794fc1480f75db7b72147f4703aa8902b405a33a4dfcd64d50a8fff2  inbox/texte_en.py
