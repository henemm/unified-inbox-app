---
entity_id: antworten-web-unterhaltung
type: feature
created: 2026-12-25
updated: 2026-12-25
status: entwurf
workflow: antworten-web-unterhaltung
version: "1.0"
tags: [antworten, entwuerfe, web-app, unterhaltung, senden, heute]
---

# Mini-Spec: Unterhaltung mit Entwurfskarte, eigener Antwort und Senden mit Rückfrage (Issue #120, Teil von #9 „Antworten“)

## Purpose

Die Web-App zeigt Antwort-Entwürfe direkt unter der Mail, die sie beantworten (Variante A), und lässt den Betreiber selbst antworten. Gesendet wird nur nach der Rückfrage am Knopf. Grundlage: freigegebener Entwurf (Issue #9, Kommentar 8035417002, `docs/artifacts/antworten/entwurf.html`) und Freigabe vom 24.12.2026 mit allen sichtbaren Texten wörtlich (Kommentar 8035846784). Die Wege im Dienst gibt es seit #119 (Entwürfe), #124 (Senden) und #201 (Web-Routen für Entwürfe); hier kommen die Oberfläche und zwei Lesefelder dazu.

## Source

- **Geändert:** `inbox/oberflaeche/app.js` (Entwurfskarte, Schutzkarte, eigene Antwort, Rückfrage, Zeile „Gesendet“, Today-Marke), `inbox/oberflaeche/app.css`, `inbox/speicher.py` (zwei Lesefelder, siehe unten), `inbox/texte_de.py`, `inbox/texte_en.py` (`web.antwort.*`, `web.heute.marke_entwurf`), Doku (`docs/web-app.md`, `docs/umsetzung.md`).
- **Neu:** `tests/test_oberflaeche_antworten.py` (Browser gegen den Testdienst mit Test-SMTP), Tests der Lesefelder in `tests/test_entwuerfe_web.py`.
- **Unverändert:** alle Routen in `inbox/dienst.py`, `inbox/senden.py`, `inbox/konnektor.py` (kein Senden, kein neues Werkzeug), Schema.

## Festlegungen

| Thema | Festlegung |
|---|---|
| Woher die Seite weiß, wo Entwürfe liegen | `GET /api/unterhaltungen/{id}` trägt für die Sitzung das Feld `entwuerfe`: die Nummern der Mails dieser Unterhaltung mit einem offenen Entwurf (älteste zuerst). Für Claude (`fuer_claude`) fehlt das Feld. Die Seite holt für jede dieser Mails `GET /api/nachrichten/{id}/entwuerfe` und zeigt die offenen Entwürfe unter der Mail. Liegt die Mail nicht im geladenen Abschnitt, entfällt die Karte (Grenze unten). |
| Ort | Die Karte steht im Verlauf direkt unter der beantworteten Mail (Variante A). Mehrere offene Entwürfe unter derselben Mail stehen untereinander, ältester zuerst. |
| Entwurf von Claude | Karte, getönt: „Antwort-Entwurf“ · „von Claude“; Zeilen „An“ (Name · Adresse des Absenders der beantworteten Mail, mit Schloss-Zeichen, nicht änderbar), „Von“ (Bezeichnung des Kontos), „Betreff“ („Re: “ + Betreff, wie der Senden-Weg ihn bildet); Text als reiner Text; je Annahme „Annahme von Claude: {annahme} Stimmt das nicht, ändere den Text.“; Stilzeile; Belege als Knopf „{n} Nachricht(en)“, ein Tipp springt zur ersten belegten Nachricht; Knöpfe „Senden …“ (Hauptknopf), „Bearbeiten“, „Verwerfen“. |
| Stilzeile | Ist der Absender eine bekannte Person: „Im Stil mit {Vorname oder Name}: {du/Sie} · „{Anrede}“ · „{Gruß}“ · {Länge}“ aus `GET /api/personen/{id}/stil` (Werte, die fehlen, entfallen samt Trenner) und der Link „Stil ansehen“ zur Person (`#/personen/{id}`). Ohne bekannte Person entfällt die Zeile. |
| Schutzkarte | Trägt der Entwurf `funde`, steht über den Knöpfen die Karte „Prüfe diesen Entwurf genau“ mit je Fund einem Satz und dem Schluss „Der Empfänger bleibt {Name}.“; „Bearbeiten“ wird Hauptknopf und steht zuerst, „Senden …“ zuletzt. Satz für Adressen wörtlich aus der Freigabe; für Link, Telefonnummer, Kontonummer und Betrag vom Tech Lead im selben Bau (siehe Texte). |
| Veraltet | Ist der Entwurf `veraltet`, steht in der Karte der Hinweis „Seit diesem Entwurf ist eine neue Nachricht gekommen; bitte zuerst lesen.“ (vorhandener Text `fehler.veraltet`); „Senden …“ und „Bearbeiten“ entfallen, „Verwerfen“ bleibt. |
| Entwurf des Betreibers | Ein offener Entwurf mit Herkunft `betreiber` erscheint als Block „Deine Antwort“ (weiß) mit dem gespeicherten Text, sonst wie unten. |
| Eigene Antwort | Unter der jüngsten eingehenden Mail einer direkten Mail-Unterhaltung, wenn darunter kein offener Entwurf liegt: Block „Deine Antwort“ mit „An“, „Von“, „Betreff“ wie oben und einem Textfeld, vorbelegt mit Anrede, zwei Leerzeilen, Gruß und Unterschrift aus dem Stil (der Person, sonst `GET /api/stil`); darunter bei bekannter Person „Anrede und Gruß aus deinem Stil mit {Name}: {du/Sie}. Den Text schreibst du.“; Knöpfe „Senden …“ und „Als Entwurf behalten“. „Als Entwurf behalten“ legt den Entwurf an (`POST /api/nachrichten/{id}/entwuerfe`); „Senden …“ legt ihn an und sendet ihn über die Rückfrage. Kein Claude ist beteiligt. |
| Bearbeiten | „Bearbeiten“ ersetzt den Text durch ein Textfeld mit dem Text und den Knöpfen „Sichern“ und „Abbrechen“; „Sichern“ ruft `POST /api/entwuerfe/{id}/aendern` und zeigt die Karte neu (die Prüfung läuft im Dienst neu, die Schutzkarte folgt dem neuen Stand). |
| Verwerfen | „Verwerfen“ ruft `POST /api/entwuerfe/{id}/verwerfen` und nimmt die Karte weg; ohne Rückfrage (nichts geht hinaus, der Entwurf bleibt im Dienst als verworfen). Danach erscheint „Deine Antwort“, wenn die Regel oben greift. |
| Rückfrage | „Senden …“ klappt am Knopf die Rückfrage auf: „Diese Mail jetzt senden?“ · „An {Adresse}, von {Konto}. Zurückholen geht danach nicht.“ · „Senden“ / „Abbrechen“; der Fokus geht auf „Abbrechen“. „Abbrechen“ schließt sie, nichts geschieht. „Senden“ ruft `POST /api/entwuerfe/{id}/senden` mit einem neuen Einmal-Schlüssel je geöffneter Rückfrage (`crypto.randomUUID`); ein zweiter Tipp während des Aufrufs sendet nicht erneut (Knopf gesperrt, derselbe Schlüssel). |
| Nach dem Senden | Ist das Ergebnis `gesendet`: Die Karte verschwindet, der Verlauf lädt neu (die gesendete Mail steht als eigene Nachricht, sobald der Abruf sie aus „Gesendet“ holt), und an ihrer Stelle steht die Zeile „Gesendet an {Adresse}. Steht im Ausgang.“. Anderes Ergebnis oder Fehler: Die Karte bleibt, die Fehlermeldung des Dienstes steht darunter (`laeuft`, `veraltet`, `nicht_offen`, `nur_lesen`, abgelehnt). |
| Today | An einer Zeile in „Wartet auf dich“ steht die Marke „Antwort-Entwurf liegt bereit“, wenn die Unterhaltung einen offenen, nicht veralteten Entwurf hat. Dafür trägt jede Zeile von `wartet_auf_mich` in `GET /api/heute` für die Sitzung das Feld `entwurf_bereit` (für Claude fehlt es). |
| Reiner Text | Alles aus Antworten des Dienstes mit `textContent`; Entwurfstext mit `white-space: pre-wrap`; nichts wird nachgeladen. |
| Texte | Alle sichtbaren Texte im Textkatalog (Deutsch und Englisch), Schlüssel `web.antwort.*`, nie im Code. |

### Neue Texte (de / en)

Freigegeben (PO, 24.12.2026, wörtlich): „Antwort-Entwurf“, „von Claude“, „An“, „Von“, „Betreff“, „Annahme von Claude: {annahme} Stimmt das nicht, ändere den Text.“, „Im Stil mit {name}: {merkmale}“, „Stil ansehen“, „Senden …“, „Bearbeiten“, „Verwerfen“, „Diese Mail jetzt senden?“, „An {adresse}, von {konto}. Zurückholen geht danach nicht.“, „Senden“, „Abbrechen“, „Gesendet an {adresse}. Steht im Ausgang.“, „Deine Antwort“, „Anrede und Gruß aus deinem Stil mit {name}: {du_sie}. Den Text schreibst du.“, „Als Entwurf behalten“, „Prüfe diesen Entwurf genau“, „Er nennt eine Adresse, die zu niemandem in dieser Unterhaltung gehört: {wert}.“, „Der Empfänger bleibt {name}.“, Today „Antwort-Entwurf liegt bereit“.

Vom Tech Lead ergänzt (nicht im Entwurf, umkehrbar): „Er nennt einen Link, der in dieser Unterhaltung nicht vorkommt: {wert}.“, „Er nennt eine Telefonnummer, die zu niemandem in dieser Unterhaltung gehört: {wert}.“, „Er nennt eine Kontonummer, die in dieser Unterhaltung nicht vorkommt: {wert}.“, „Er nennt einen Betrag, der in dieser Unterhaltung nicht vorkommt: {wert}.“, Beleg „{n} Nachricht“ / „{n} Nachrichten“, „Sichern“ beim Bearbeiten. „Ausgang ansehen“ kommt mit der Seite „Ausgang“ (#181), die es noch nicht gibt; bis dahin steht nur der Satz.

## Acceptance Criteria

- **AC-1:** Given eine Unterhaltung mit offenem Entwurf von Claude unter der jüngsten Mail / When der Betreiber sie öffnet / Then steht direkt unter dieser Mail die Karte „Antwort-Entwurf“ · „von Claude“ mit An (Name und Adresse des Absenders), Von (Konto), Betreff „Re: …“, dem Text als reinem Text, der Annahme, der Stilzeile mit „Stil ansehen“ und den Knöpfen „Senden …“, „Bearbeiten“, „Verwerfen“.
  - Test: `test_entwurf_von_claude_unter_der_mail`
- **AC-2:** Given die Karte / When „Bearbeiten“, Text ändern, „Sichern“ / Then zeigt die Karte den neuen Text, der Dienst hält ihn mit `geaendert` wahr, und nach dem Neuladen steht er weiter da; „Abbrechen“ beim Bearbeiten lässt den alten Text stehen.
  - Test: `test_entwurf_bearbeiten`
- **AC-3:** Given die Karte / When „Verwerfen“ / Then verschwindet sie, der Dienst hält `verworfen`, nach dem Neuladen bleibt sie weg, und unter der Mail steht „Deine Antwort“.
  - Test: `test_entwurf_verwerfen`
- **AC-4:** Given die Karte / When „Senden …“ und dann „Abbrechen“ / Then schließt die Rückfrage, der Test-SMTP-Server empfängt nichts, der Entwurf bleibt offen; die Rückfrage zeigt vorher „Diese Mail jetzt senden?“ und „An {Adresse}, von {Konto}. Zurückholen geht danach nicht.“.
  - Test: `test_rueckfrage_abbrechen`
- **AC-5:** Given die Karte / When „Senden …“ und „Senden“ (auch zweimal schnell hintereinander getippt) / Then empfängt der Test-SMTP-Server genau eine Mail an den Absender der beantworteten Mail mit dem Text des Entwurfs, die Karte ist weg, die Zeile „Gesendet an {Adresse}. Steht im Ausgang.“ steht da, der Entwurf ist `gesendet`.
  - Test: `test_senden_mit_rueckfrage`
- **AC-6:** Given ein Entwurf mit einem Fund (fremde Adresse) / Then steht die Karte „Prüfe diesen Entwurf genau“ mit „Er nennt eine Adresse, die zu niemandem in dieser Unterhaltung gehört: {Adresse}. Der Empfänger bleibt {Name}.“, „Bearbeiten“ ist der erste und hervorgehobene Knopf; nach dem Entfernen der Adresse per „Bearbeiten“ und „Sichern“ ist die Schutzkarte weg.
  - Test: `test_schutzkarte`
- **AC-7:** Given ein Entwurf, nach dem eine neue Nachricht in der Unterhaltung kam / Then zeigt die Karte den Hinweis „Seit diesem Entwurf ist eine neue Nachricht gekommen; bitte zuerst lesen.“ ohne „Senden …“ und „Bearbeiten“; „Verwerfen“ geht.
  - Test: `test_entwurf_veraltet`
- **AC-8:** Given eine direkte Mail-Unterhaltung ohne Entwurf, Absender eine Person mit Stil „Sie“ / Then steht unter der jüngsten eingehenden Mail „Deine Antwort“ mit Textfeld, vorbelegt mit Anrede und Gruß samt Unterschrift aus dem Stil, und „Anrede und Gruß aus deinem Stil mit {Name}: Sie. Den Text schreibst du.“; „Als Entwurf behalten“ legt einen Entwurf mit Herkunft `betreiber` an, der nach dem Neuladen als „Deine Antwort“ mit diesem Text erscheint; „Senden …“ und „Senden“ schicken genau eine Mail.
  - Test: `test_eigene_antwort`
- **AC-9:** Given eine Unterhaltung in „Wartet auf dich“ mit offenem, nicht veraltetem Entwurf und eine ohne / When Today geladen wird / Then trägt nur die erste die Marke „Antwort-Entwurf liegt bereit“; `GET /api/heute` und `GET /api/unterhaltungen/{id}` tragen `entwurf_bereit` bzw. `entwuerfe` für die Sitzung, für Claude über den Konnektor nicht.
  - Test: `test_today_marke`, `test_lesefelder_nur_fuer_sitzung`
- **AC-10:** Given Entwurfstext, Annahme und Fund mit HTML / Then erscheinen sie als Text, es entsteht kein Element; die Seite fragt nur den eigenen Dienst an.
  - Test: `test_entwurf_nur_text`
- **AC-11:** Given beide Kataloge / Then gleiche `web.antwort.*`-Schlüssel mit gleichen Platzhaltern, die freigegebenen Texte wörtlich; `app.js` enthält keinen sichtbaren Text.
  - Test: Katalog-Tests (`test_texte`)
- **AC-12:** Given 390 und 1280 px, hell und dunkel / Then Tippflächen ≥ 44 px, kein Seitwärtsrollen, axe ohne Verstoß auf der Karte, der Schutzkarte, der Rückfrage und „Deine Antwort“; die bestehende Testreihe bleibt grün, alle Tests nutzen nur erfundene Daten.
  - Test: `test_antworten_zugaenglich`

## Was darf sich nicht ändern

- Keine Route nimmt einen Empfänger an; die Oberfläche zeigt ihn nur an.
- Senden nur über `POST /api/entwuerfe/{id}/senden` nach dem Tipp auf „Senden“ in der Rückfrage; der Konnektor bekommt kein Senden.
- Die übrige Unterhaltung (Einschätzungen, Belege, Blättern, Original-App, Knöpfe „Ich warte“/„Erledigt“) verhält sich wie bisher.

## Scope

Rund 210 Zeilen App-Code in 5 Dateien (`app.js` ≈ 160, `app.css` ≈ 25, `speicher.py` ≈ 15, Kataloge je ≈ 25), Tests und Doku. Keine neue Route, kein Schema, keine neue Abhängigkeit.

**Nicht dabei:** Seite „Ausgang“ und „Ausgang ansehen“ (#181), Setup-Abschnitt „Antworten“ samt Anzeige „nur lesen“ (#182), Konnektor-Werkzeug `antwort_entwerfen` (#178), Vorbereiten am Morgen (#122).

## Test Plan

Zuerst rot: `tests/test_oberflaeche_antworten.py` (Playwright, Chromium, Handy und Rechner) gegen den Testdienst mit erfundenen Daten (`tests/beispiel.py`) und dem Test-SMTP-Server aus `tests/postfach.py`; Claude-Entwürfe legt der Test über den Speicher an. Lesefelder in `tests/test_entwuerfe_web.py`. Lauf: die neuen Dateien, `tests/test_oberflaeche_unterhaltung.py`, `tests/test_oberflaeche_heute.py`, `tests/test_entwuerfe_web.py`, Katalog-Tests; danach die ganze Reihe. Durchlauf als Nutzer im Browser am Handy-Format, helle Bilder ins Issue.

## Definition of Done

Alle Kriterien durch Tests belegt (erst rot, dann grün), ganze Testreihe grün, Durchlauf im Browser belegt mit hellen Bildern im Issue, `docs/web-app.md` und `docs/umsetzung.md` nachgezogen, ausgeliefert auf den Hauptstand.

## Known Limitations

- Ein Entwurf unter einer Mail außerhalb des geladenen Abschnitts erscheint erst nach „Frühere Nachrichten anzeigen“.
- Bei einem Konto ohne Senden zeigt die Seite „Deine Antwort“ trotzdem; „Senden“ meldet dann, dass das Postfach nur zum Lesen eingerichtet ist. Die Anzeige „nur lesen“ kommt mit #182.
- Die eigene gesendete Mail steht im Verlauf erst, wenn der Abruf sie aus „Gesendet“ geholt hat; bis dahin zeigt die Zeile „Gesendet an …“ das Ergebnis.
