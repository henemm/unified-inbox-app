# Adversary Dialog — antworten-web-unterhaltung
Spec: docs/specs/fast/antworten-web-unterhaltung.md
Datum: 2026-12-25 19:46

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
**Adversary:** Nachprüfung nach Aufsetzen auf neuen Hauptstand. Angriffe: (1) doppelte Handgriff-Leiste: `leiste` wird einmal erzeugt (app.js:748-ish `el('div',{class:'handgriffe'})`) und nur einmal in `wurzel.append(zurueckLink, kopf, leiste, karten, fehler, frueher, verlauf, offen, original)` (app.js:872) angehängt; `handgriffLeiste(leiste, unt, auffrischen)` füllt sie (app.js:858) - Antwortkarten liegen dagegen in `verlauf` unter den Mails, die Reihenfolge ist also Leiste vor Verlauf, kein Überschreiben. (2) Antwortkarte nach „früher“: app.js:871 `nachladen(false).then(antworten)`; `daten` wird vorher gesetzt (app.js:864). (3) nowrap in app.css:725 trifft nur `.knopf` in `.knoepfe`; app.css:722 setzt `flex-wrap: wrap` auf den Behälter, daher bricht die Reihe statt den Text, kein Seitwärtsrollen. (4) Katalogschlüssel `web.antwort.*` in texte_de.py:336 und texte_en.py:336 vorhanden, Server-Felder `entwuerfe`/`entwurf_bereit` in speicher.py:2895-2898 bzw. :3393 unverändert.
**Implementierer:** Gezielter Lauf `pytest tests/test_oberflaeche_antworten.py tests/test_oberflaeche_handgriffe.py tests/test_oberflaeche_unterhaltung.py tests/test_oberflaeche_stil.py tests/test_texte.py`: 121 passed in 223 s (enthält 390/1280 px, hell/dunkel, axe, Handgriffe). Working tree danach sauber (tests/__pycache__ zurückgesetzt).

### Runde 2
**Adversary:** Gegenprobe: Handgriffe-Tests (#193) und Antworten-Tests (#120) laufen im selben Lauf grün, also keine gegenseitige Beschädigung. `git status` zeigt außer dem Protokoll keine Änderung. Kein App-Code geändert. Rest-Risiko: Es gibt keinen Test, der Leiste UND Antwortkarte in einer Unterhaltung nach „früher“ gemeinsam prüft; Code-Lesung (app.js:871-872) zeigt aber getrennte Elemente, kein Befund.
**Implementierer:** keine Gegenrede.

## Herkunft der Vorbedingungen

kein Sprachprofil konfiguriert (`precondition_origins.default_lang`); keine Tabelle angehängt. Keine neue Schreibstelle durch das Aufsetzen.

## Bestätigungen

Confirmation:
  AC: AC-1 bis AC-8
  Code reference: inbox/oberflaeche/app.js:872
  Evidence: Karte in verlauf unter der Mail, Leiste getrennt; test_oberflaeche_antworten grün
  Status: CONFIRMED
Confirmation:
  AC: AC-9
  Code reference: inbox/speicher.py:2895
  Evidence: entwuerfe/entwurf_bereit nur für Sitzung, Tests grün
  Status: CONFIRMED
Confirmation:
  AC: AC-10
  Code reference: inbox/oberflaeche/app.js:871
  Evidence: früher-Zweig ruft antworten() nach nachladen; Textknoten statt HTML
  Status: CONFIRMED
Confirmation:
  AC: AC-11
  Code reference: inbox/texte_de.py:336
  Evidence: web.antwort.* gleiche Schlüssel in texte_en.py:336, test_texte grün
  Status: CONFIRMED
Confirmation:
  AC: AC-12
  Code reference: inbox/texte_en.py:336
  Evidence: nowrap mit flex-wrap (app.css:722,725); 390/1280 px und axe im Lauf grün (121 passed)
  Status: CONFIRMED

## Verdict

VERDICT: VERIFIED
Tests: 121 passed, 0 failed, 0 übersprungen (gezielter Lauf)
Regressions: keine; #193 und #120 beschädigen sich nicht

## Geprüfte Dateien

- sha256:e0d9dc4a277d0bfad5b6203eac820528ba3ec53cb3ff0054c27e30cffb702974  inbox/oberflaeche/app.js
- sha256:d3ced60c1b4d5f5d0e8069b7071476e5ee52cc9c30322a161165d4afb72876b1  inbox/speicher.py
- sha256:592689d287803f11029b3cb568987ff092421ef4e17fbff06d0bebc0231521d7  inbox/texte_de.py
- sha256:67baf52ea6ef0724db16cacb8591991a74caa1f86174a1ad355a1550726cb35b  inbox/texte_en.py

## Prüfbasis

- base: 0be7ad6bffde638b92dde1d3705d9c1531c83503
- blob:8de63c3b57236876f1468354cea75c37060d7968  inbox/oberflaeche/app.js
- blob:71c1454643d572f2f4462d54c1613474cb77ea45  inbox/speicher.py
- blob:fe294c5ddbac286aa85ae80ae916f6d893e67f47  inbox/texte_de.py
- blob:f7e8079f267792f683a79b7148fbe9869736254a  inbox/texte_en.py
- fp:9eae53c344246819487e86ee358dc5dfe5efd758332c5afef15184a3b577cccf  inbox/oberflaeche/app.js
- fp:bbc328439cd2c995c0c7cb7588181ea38139096e1cb547e1980924a63f3aefaa  inbox/speicher.py
- fp:fd08a75f07060a1ca9f32f105664d01b2c029de955dd65d71a90a332750bcfcf  inbox/texte_de.py
- fp:ae1ce1b9794fc1480f75db7b72147f4703aa8902b405a33a4dfcd64d50a8fff2  inbox/texte_en.py

## Geprüfte Dateien

- sha256:e0d9dc4a277d0bfad5b6203eac820528ba3ec53cb3ff0054c27e30cffb702974  inbox/oberflaeche/app.js
- sha256:d3ced60c1b4d5f5d0e8069b7071476e5ee52cc9c30322a161165d4afb72876b1  inbox/speicher.py
- sha256:592689d287803f11029b3cb568987ff092421ef4e17fbff06d0bebc0231521d7  inbox/texte_de.py
- sha256:67baf52ea6ef0724db16cacb8591991a74caa1f86174a1ad355a1550726cb35b  inbox/texte_en.py

## Prüfbasis

- base: 0be7ad6bffde638b92dde1d3705d9c1531c83503
- blob:8de63c3b57236876f1468354cea75c37060d7968  inbox/oberflaeche/app.js
- blob:71c1454643d572f2f4462d54c1613474cb77ea45  inbox/speicher.py
- blob:fe294c5ddbac286aa85ae80ae916f6d893e67f47  inbox/texte_de.py
- blob:f7e8079f267792f683a79b7148fbe9869736254a  inbox/texte_en.py
- fp:9eae53c344246819487e86ee358dc5dfe5efd758332c5afef15184a3b577cccf  inbox/oberflaeche/app.js
- fp:bbc328439cd2c995c0c7cb7588181ea38139096e1cb547e1980924a63f3aefaa  inbox/speicher.py
- fp:fd08a75f07060a1ca9f32f105664d01b2c029de955dd65d71a90a332750bcfcf  inbox/texte_de.py
- fp:ae1ce1b9794fc1480f75db7b72147f4703aa8902b405a33a4dfcd64d50a8fff2  inbox/texte_en.py
