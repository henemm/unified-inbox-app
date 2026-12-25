# Adversary Dialog — person-linkedin-wer-ist-das
Spec: docs/specs/fast/web-app-wer-ist-das.md
Datum: 2026-12-25 02:14

## Checkliste
- [x] **AC-1:** Der Bereich „Wer ist das?“ steht auf der Seite der Person zwischen „Termine“ und „Woher du sie kennst“.
- [x] **AC-2:** Bei einem vermuteten Treffer stehen Name, „vermutet“, „Verbunden seit {Monat Jahr}“, der Grund als Satz und die Knöpfe „Passt“ und „Falsche Person“; bei mehreren Treffern steht der Hinweis „Mehrere LinkedIn-Kontakte passen zum Namen.“ und keiner ist vorgewählt.
- [x] **AC-3:** „Passt“ verknüpft das Profil (Anzeige „LinkedIn-Profil verknüpft“ mit „von dir bestätigt“, das Profil steht unter Kennungen); „Falsche Person“ lässt den Treffer verschwinden, auch nach Neuladen.
- [x] **AC-4:** Ohne Ergebnis zeigt der Bereich „Noch nichts nachgeschlagen.“ mit den Suchwörtern und dem Satz, was hinausgeht, noch vor dem Tipp; „Ändern“ erlaubt andere Suchwörter, und genau diese gehen hinaus; „Im Internet nachschlagen“ startet die Suche erst auf Tipp.
- [x] **AC-5:** Das Ergebnis steht mit „von Claude“, jeder Angabe mit „Quelle: …“, Unklarem und Datum; bei `ungeprueft` mit „Passt“ und „Falsche Person“, bei `bestaetigt` mit „von dir bestätigt“ und „Stimmt nicht“. „Falsche Person“ und „Stimmt nicht“ führen zurück zu „Noch nichts nachgeschlagen.“; danach ist neues Nachschlagen möglich.
- [x] **AC-6:** `nachschlagen_entscheiden(passt=False)` nimmt auch ein bestätigtes Ergebnis zurück; `passt=True` auf ein bestätigtes oder fehlendes Ergebnis bleibt ein Fehler; Claude darf nicht entscheiden (wie bisher).
- [x] **AC-7:** Bei gesperrter Person („Nicht für Claude“) gibt es keinen Nachschlagen-Knopf und die Meldung steht da; ein Fehler der Suche (z. B. ohne Quelle) erscheint als Meldung im Bereich, ohne dass sich Anzeige oder Daten ändern; der „LinkedIn“-Verweis öffnet nur in neuem Tab (`rel="noopener noreferrer"`), ohne dass die App etwas abruft.
- [x] **AC-8:** Alle Texte stehen im Textkatalog (Deutsch und Englisch); Namen, Angaben und Quellen erscheinen als Text, ein Skript darin läuft nicht; Quellen, die nicht mit `http://` oder `https://` beginnen, sind kein Link.
- [x] **AC-9:** „Passt“, „Falsche Person“ und Nachschlagen (mit Ersatz für die Suche, erfundene Daten) sind in Chromium, Firefox und WebKit durchgespielt, am Handy und am Rechner; Kontrast hell und dunkel ohne Befund (axe).

## Dialog

### Runde 1
**Adversary:** Versuche zu brechen: (a) abgelehnter Treffer neben vermutetem, (b) mehrdeutig, (c) Doppelklick, (d) Suchfehler, (e) gesperrte Person, (f) javascript:-Quelle und XSS, (g) bestaetigtes plus neues ungeprueftes Ergebnis, (h) englische Texte, (i) Quelle ohne Link.
Befunde:
Finding: F001 | Severity: LOW | Category: edge_case
  Code reference: inbox/oberflaeche/app.js:535
  Evidenz: Beschreibung: Hinweis "Mehrere LinkedIn-Kontakte" nur bei mehr als einem sichtbaren Treffer; bleibt nach Ablehnung eines Treffers einer uebrig, entfaellt er (sinnvoll, kein Bruch). Ausserdem sind Passt und Falsche Person je eigener Knopf; ein schneller Klick auf beide sendet zwei Anfragen (nur der geklickte Knopf wird gesperrt, app.js:524). Der Dienst bleibt konsistent, Folgefehler erscheint als Meldung. Nicht blockierend.
Finding: F002 | Severity: LOW | Category: edge_case
  Code reference: inbox/oberflaeche/app.js:517
  Evidenz: Beschreibung: monatJahr(new Date(x.verbunden_am)) ergibt bei ungueltigem Datum "Invalid Date"; Dienst liefert nur gueltige Tage, daher theoretisch.
**Implementierer:** keine Gegenrede noetig.

### Runde 2
**Adversary:** Nachweise geprueft, Tests selbst gelaufen: 125 passed, 0 failed (test_nachschlagen.py, test_oberflaeche_wer_ist_das.py).
Confirmation: AC-1
  Code reference: inbox/oberflaeche/app.js:664
  Evidenz: Reihenfolge Unterhaltungen, Termine, personWer, personEinordnungen (Woher); Test test_bereich_steht_zwischen_terminen_und_woher.
Confirmation: AC-2
  Code reference: inbox/oberflaeche/app.js:535
  Evidenz: Name, vermutet, Verbunden seit, Warum (genau/aehnlich), Passt/Falsche Person; abgelehnt gefiltert (Zeile 534); kein Vorwahl-Element; Test test_mehrere_treffer_mit_hinweis_und_keiner_vorgewaehlt.
Confirmation: AC-3
  Code reference: inbox/oberflaeche/app.js:545
  Evidenz: POST linkedin/passt bzw. falsch mit profil, danach laden(); bestaetigt zeigt verknuepft + von dir bestaetigt.
Confirmation: AC-4
  Code reference: inbox/oberflaeche/app.js:598
  Evidenz: Ohne Ergebnis Leer-Text, Suchwoerter, Hinweis (nur Name / Firma), Aendern-Felder; gesendet werden woerter.name/firma erst auf Tipp (Zeile 618).
Confirmation: AC-5
  Code reference: inbox/oberflaeche/app.js:565
  Evidenz: von Claude, Quelle je Angabe und Unklar, Datum; ungeprueft Passt/Falsch, bestaetigt Stimmt nicht; Neuladen zeigt Leerzustand, da speicher.py:1214 verworfene ausschliesst.
Confirmation: AC-6
  Code reference: inbox/speicher.py:1267
  Evidenz: passt=False sucht ungeprueft, dann bestaetigt; passt=True nur ungeprueft; ohne Zeile Fehler unbekannt; _nur_ich bleibt. Tests test_stimmt_nicht_nimmt_die_bestaetigung_zurueck, test_entscheiden_ohne_ergebnis_ist_unbekannt.
Confirmation: AC-7
  Code reference: inbox/oberflaeche/app.js:599
  Evidenz: gesperrt gibt nur Meldung (Text aus fehler.gesperrt, texte_de.py:521); Fehler: e.meldung aus Dienst (app.js:46, dienst.py:75), Knopf wieder frei, kein laden(); LinkedIn-Link target=_blank rel noopener noreferrer (app.js:631).
Confirmation: AC-8
  Code reference: inbox/texte_de.py:424
  Evidenz: alle 28 genutzten Schluessel in DE und EN vorhanden (geprueft per Skript); el() setzt textContent (app.js:16); werQuelle (app.js:553) macht nur http(s) zum Link.
Confirmation: AC-9
  Code reference: inbox/texte_en.py:424
  Evidenz: Tests laufen parametrisiert ueber BROWSER (chromium, firefox, webkit), HANDY/RECHNER und axe hell/dunkel (test_oberflaeche_wer_ist_das.py:306), alle gruen.
**Implementierer:** n/a

## Herkunft der Vorbedingungen

kein Sprachprofil konfiguriert (`precondition_origins.default_lang`)

## Verdict

VERDICT: VERIFIED
Tests: 125 passed, 0 failed, 0 uebersprungen. Befunde nur LOW (F001, F002), nicht blockierend.

## Geprüfte Dateien

- sha256:ced2abea16c50d425b4008238185459d3e3be9dec057cfc5ee4f4267dc932e33  inbox/oberflaeche/app.js
- sha256:3d134902fd6cbb93c13e1299fab6a43b34ce399b2850fe87ec68f8634a07d0b1  inbox/speicher.py
- sha256:79b4206d915b5e0eecef0f98fae8994f41bfd29def2a7dc7deab5c27f7d7dd8c  inbox/texte_de.py
- sha256:3f898ee0fb54cf977a26780c59e14c0ba761d7d2b6550e14aa55f936ecb3f6af  inbox/texte_en.py

## Prüfbasis

- base: c1dbadde598c8722c445d6b18d1e3bf1d68ccf4f
- blob:10d62f420efac3f967500753f32e15912a8562c8  inbox/oberflaeche/app.js
- blob:54105bd43ed0253241d92094f1cfa16595c1db1a  inbox/speicher.py
- blob:af343307464daf570e7b574804d65bc67b0be708  inbox/texte_de.py
- blob:054d7d7589428aad693e2a2411a0c101ad75e06c  inbox/texte_en.py
- fp:9a3b066c5dcac1e15c7197ad908f24fea0e6cf65b6cf0867f71386e116a25671  inbox/oberflaeche/app.js
- fp:88b3ec275de9bfcc0ab0041ec68757d6a73ce6f26588d94a717af61dfdb92a22  inbox/speicher.py
- fp:be5d9cad44ffc9d7ddc1d424454b884b2c2bce8ef04760499dead4b0a493063b  inbox/texte_de.py
- fp:c083250ad7ca2731d8ed88989df1053ec44f546dfe2572fb3702509f2970d552  inbox/texte_en.py

## Geprüfte Dateien

- sha256:ced2abea16c50d425b4008238185459d3e3be9dec057cfc5ee4f4267dc932e33  inbox/oberflaeche/app.js
- sha256:3d134902fd6cbb93c13e1299fab6a43b34ce399b2850fe87ec68f8634a07d0b1  inbox/speicher.py
- sha256:79b4206d915b5e0eecef0f98fae8994f41bfd29def2a7dc7deab5c27f7d7dd8c  inbox/texte_de.py
- sha256:3f898ee0fb54cf977a26780c59e14c0ba761d7d2b6550e14aa55f936ecb3f6af  inbox/texte_en.py

## Prüfbasis

- base: c1dbadde598c8722c445d6b18d1e3bf1d68ccf4f
- blob:10d62f420efac3f967500753f32e15912a8562c8  inbox/oberflaeche/app.js
- blob:54105bd43ed0253241d92094f1cfa16595c1db1a  inbox/speicher.py
- blob:af343307464daf570e7b574804d65bc67b0be708  inbox/texte_de.py
- blob:054d7d7589428aad693e2a2411a0c101ad75e06c  inbox/texte_en.py
- fp:9a3b066c5dcac1e15c7197ad908f24fea0e6cf65b6cf0867f71386e116a25671  inbox/oberflaeche/app.js
- fp:88b3ec275de9bfcc0ab0041ec68757d6a73ce6f26588d94a717af61dfdb92a22  inbox/speicher.py
- fp:be5d9cad44ffc9d7ddc1d424454b884b2c2bce8ef04760499dead4b0a493063b  inbox/texte_de.py
- fp:c083250ad7ca2731d8ed88989df1053ec44f546dfe2572fb3702509f2970d552  inbox/texte_en.py

## Geprüfte Dateien

- sha256:d5bb57c24ec2b71c3ff1cebbb8957d404f3f782f9d8b7573fa2dae0523776c8d  inbox/oberflaeche/app.js
- sha256:3d134902fd6cbb93c13e1299fab6a43b34ce399b2850fe87ec68f8634a07d0b1  inbox/speicher.py
- sha256:8347a9c1c918ace203d29af7c3687ef1a8b7bf4ee876b16ed31674fa96dabf7c  inbox/texte_de.py
- sha256:1623265643b206e9e6b48a00bdf37821e54328cf3f32ffddac13c7c73ff9a16c  inbox/texte_en.py

## Prüfbasis

- base: e6a5e9e1b1baf34c51b7d534d154e4414049c1d1
- blob:8f8f7fe52b286ac25161e4340b22818398132851  inbox/oberflaeche/app.js
- blob:54105bd43ed0253241d92094f1cfa16595c1db1a  inbox/speicher.py
- blob:b20e702e03f8a42ead3ac27c41377f5dcc94c13f  inbox/texte_de.py
- blob:3313275125ee0fa78e7d3eab5de1a9317945b3f4  inbox/texte_en.py
- fp:9a3b066c5dcac1e15c7197ad908f24fea0e6cf65b6cf0867f71386e116a25671  inbox/oberflaeche/app.js
- fp:88b3ec275de9bfcc0ab0041ec68757d6a73ce6f26588d94a717af61dfdb92a22  inbox/speicher.py
- fp:be5d9cad44ffc9d7ddc1d424454b884b2c2bce8ef04760499dead4b0a493063b  inbox/texte_de.py
- fp:c083250ad7ca2731d8ed88989df1053ec44f546dfe2572fb3702509f2970d552  inbox/texte_en.py
