# Adversary Dialog — person-seite
Spec: docs/specs/fast/web-app-person-seite.md
Datum: 2026-12-24 23:13

## Checkliste
- [x] **AC-1:** `GET /api/termine?person=<id>` liefert nur Termine mit einer wirksamen Kennung dieser Person als Teilnehmer, sortiert nach Beginn (mit `absteigend=1` umgekehrt, mit `anzahl` begrenzt); fremde Felder oder eine unbekannte Person ergeben 400 bzw. 404.
- [x] **AC-2:** `person()` liefert für den Betreiber `zusammenfassungen` mit Text und Belegen; für Claude fehlt das Feld.
- [x] **AC-3:** Die Seite zeigt in dieser Reihenfolge: Unterhaltungen (3, nachladbar bis alle), Termine (kommende, vergangene), Woher du sie kennst, Merkmale, Zusammenfassung, danach den bisherigen Rest.
- [x] **AC-4:** Der Name in Unterhaltung (Kopf, Absender), Termin (Teilnehmer) und im Vorschlag „Dieselbe Person?“ ist ein Link zur Person; von Inbox und Today führt der Weg über Unterhaltung bzw. Termin dorthin.
- [x] **AC-5:** „‹ Zurück“ der Person-Seite führt auf die Seite, von der man kam (Today, Inbox/Unterhaltung, Termin, People).
- [x] **AC-6:** Jede Karte „Dieselbe Person?“ zeigt den Grund als Satz.
- [x] **AC-7:** Alle sichtbaren Texte stehen im Textkatalog (de und en); Text aus Namen und Nachrichten bleibt Text.
- [x] **AC-8:** Je ein Weg Inbox, Unterhaltung, Termin und Today zur Person und zurück ist in Chromium, Firefox und WebKit belegt, am Handy und am Rechner, Kontrast hell und dunkel ohne Befund.

## Dialog

### Runde 1
**Adversary:** Suite gelaufen: 1840 passed, 30 skipped (Skips liegen ausserhalb der Person-Seite; test_oberflaeche_person_seite.py: 33 passed, nichts uebersprungen). Randfaelle direkt gegen den Speicher geprobt: verworfene Kennung ergibt []; anzahl 0/101/True/"5"/-1 und absteigend=1 (int) ergeben Fehler eingabe; Person mit nicht_fuer_claude: Claude sieht ihre Termine nicht und auch Termin 2 der Nachbarperson mit ihr als Teilnehmer nicht.
**Implementierer:** (entfaellt, Pruefung ohne Rueckfrage)

### Runde 2
**Adversary:** Datenschutz: der Konnektor ruft termine nie mit person= auf (inbox/konnektor.py:285), also keine Claude-Oberflaeche fuer den neuen Filter. Zusammenfassungen nur im Zweig `not fuer_claude`. Texte nur ueber el(text:) bzw. t(); keine innerHTML-Stelle im Diff. Testdaten-Aenderung (Ida bei Papas 70.) bricht keinen Test (Suite gruen).
**Implementierer:** (entfaellt)

## Findings
Finding:
  ID: F001
  Severity: LOW
  Category: edge_case
  Code reference: inbox/speicher.py:2567
  Description: `termine(person=<verborgene Person>, fuer_claude=True)` prueft die Person ohne fuer_claude (_person_zeile ohne True) und liefert [] statt 404, unterscheidbar von einer unbekannten Nummer.
  Spec requirement: AC-1 — 404 bei unbekannter Person; "dieselbe Ausnahmeregel wie bei termine"
  Conflict: Haette Existenz einer verborgenen Person verraten koennen; derzeit nicht erreichbar, da kein Claude-Weg (Konnektor, Web nur Betreiber) person= nutzt.
  Remediation: Bei kuenftiger Claude-Nutzung `_person_zeile(person, fuer_claude)` verwenden.

Finding:
  ID: F002
  Severity: LOW
  Category: edge_case
  Code reference: inbox/oberflaeche/app.js:503
  Description: Ein mehrtaegiger Termin, der vor heute begann und heute noch laeuft, erscheint weder unter Kommende (von=heute) noch Vergangene (bis=gestern), da beide nach Beginn filtern.
  Spec requirement: AC-3 — Kommende ab heute, Vergangene bis gestern
  Conflict: Spec definiert beides nach Beginn; Verhalten spec-konform, nur Spec-Klarstellung nötig (Frage: laufende Termine?).
  Remediation: Spec klaeren; sonst nichts.

## Confirmations
Confirmation:
  AC: AC-1
  Code reference: inbox/speicher.py:2557
  Evidence: person-Filter ueber wirksame Kennungen (_WIRKSAM), anzahl 1-100, absteigend nur bool, 404 ueber _person_zeile; dienst.py:364 erlaubt nur von/bis/person/anzahl/absteigend, sonst 400; Tests test_termine_person.py bestanden, eigene Probe bestaetigt.
  Status: CONFIRMED
Confirmation:
  AC: AC-2
  Code reference: inbox/speicher.py:810
  Evidence: zusammenfassungen nur im Betreiberzweig, mit Text und Belegen (speicher.py:812); Claude-Antwort ohne Feld (Test).
  Status: CONFIRMED
Confirmation:
  AC: AC-3
  Code reference: inbox/oberflaeche/app.js:510
  Evidence: Reihenfolge Unterhaltungen (3, nachladbar, app.js:481), Termine (503), Woher, Merkmale, Zusammenfassung (510), danach Rest; Browser-Tests gruen (33).
  Status: CONFIRMED
Confirmation:
  AC: AC-4
  Code reference: inbox/oberflaeche/app.js:472
  Evidence: personLink an Kopf, Absender, Teilnehmerkarte (933) und Vorschlag (399); Zeilen bleiben ein Link; ohne Person nur Text.
  Status: CONFIRMED
Confirmation:
  AC: AC-5
  Code reference: inbox/oberflaeche/app.js:464
  Evidence: rueckweg() ordnet vorigeSeite per Muster Today/Inbox/Unterhaltung/Meets/Termin zu, sonst People; nach Neuladen leer, also People.
  Status: CONFIRMED
Confirmation:
  AC: AC-6
  Code reference: inbox/oberflaeche/app.js:399
  Evidence: je Paar werden alle Gruende gesammelt und als "Warum: ..." Absaetze angezeigt, Claude-Grund mit eigenem Text als Text.
  Status: CONFIRMED
Confirmation:
  AC: AC-7
  Code reference: inbox/texte_de.py:349
  Evidence: alle web.person.* und web.personen.grund.* Schluessel in de und en (texte_en.py:349); Namen/Nachrichten ueber text:/textContent, kein innerHTML.
  Status: CONFIRMED
Confirmation:
  AC: AC-8
  Code reference: inbox/dienst.py:364
  Evidence: Browser-Tests (33 passed, kein Skip) decken Chromium/Firefox/WebKit, Handy/Rechner, axe hell/dunkel ab; dienst.py liefert die Termine je Person.
  Status: CONFIRMED

Confirmation:
  AC: AC-7
  Code reference: inbox/texte_en.py:349
  Evidence: englische Schluessel spiegeln die deutschen (web.person.*, web.personen.grund.*).
  Status: CONFIRMED

## Herkunft der Vorbedingungen
kein Sprachprofil konfiguriert (`precondition_origins.default_lang`)

## Verdict
VERDICT: VERIFIED
Tests: 1840 passed, 0 failed, 30 uebersprungen (ausserhalb dieses Features)

## Geprüfte Dateien

- sha256:5a7176b280e29c99bbec384aa98bbf84f51efb76d7c5d222ab0518031c973ae0  inbox/dienst.py
- sha256:8aa5c878730e5728835f6352aa3ed408c374496b38e005b71623cb9cd09e3b38  inbox/oberflaeche/app.js
- sha256:8c8f3baba3a6c5d3d893600f05b6dc71645d83114192cb15789b9740bf1ca675  inbox/speicher.py
- sha256:d0078ea6b408a5e12b3ecdb7f1e4a8be4ebe4439ffe248a8d694d099fc063515  inbox/texte_de.py
- sha256:7801846d4f8116087412a33dac3f952e469095e86a438ae8715bedc0b4057ddb  inbox/texte_en.py

## Prüfbasis

- base: bb57fe3078c4bf1f64ad38a5ad2ab9e417d6ebf3
- blob:2c9a2d7942da99dc3b824c46ce2aad99b7074aa2  inbox/dienst.py
- blob:8e4d21db9769c1c76afadbfabfcd5f5d57c0b758  inbox/oberflaeche/app.js
- blob:7ed1568efe68d350a12dcd12fbf171311dbe322c  inbox/speicher.py
- blob:365b3c228eda892e888ffef7c2633334612a115c  inbox/texte_de.py
- blob:882eac198c8152e98535c743eb86d43c2d30dcfa  inbox/texte_en.py
- fp:baf9f43f3e817ee8b9debbfdbc0c8d158a2a3320f61b516aad62d42bc5a52c60  inbox/dienst.py
- fp:270febfa3171358ab0fa09a6c4115eab8764d80f3fb5fbff3312f771ce9e899b  inbox/oberflaeche/app.js
- fp:f61c462b7faf0ebcb1da418edf702cbb2d581b77f390d7abc099f6a2955b9c07  inbox/speicher.py
- fp:abfa6eb552798184eb1c2f2d00d97d8a4fcc098b8d301b0d3030e63417e8bb66  inbox/texte_de.py
- fp:326830b9c25ae07a020d5cadefb8760c6b88b06be721950351f461b7c70f2cfa  inbox/texte_en.py

## Geprüfte Dateien

- sha256:5a7176b280e29c99bbec384aa98bbf84f51efb76d7c5d222ab0518031c973ae0  inbox/dienst.py
- sha256:8aa5c878730e5728835f6352aa3ed408c374496b38e005b71623cb9cd09e3b38  inbox/oberflaeche/app.js
- sha256:8c8f3baba3a6c5d3d893600f05b6dc71645d83114192cb15789b9740bf1ca675  inbox/speicher.py
- sha256:d0078ea6b408a5e12b3ecdb7f1e4a8be4ebe4439ffe248a8d694d099fc063515  inbox/texte_de.py
- sha256:7801846d4f8116087412a33dac3f952e469095e86a438ae8715bedc0b4057ddb  inbox/texte_en.py

## Prüfbasis

- base: bb57fe3078c4bf1f64ad38a5ad2ab9e417d6ebf3
- blob:2c9a2d7942da99dc3b824c46ce2aad99b7074aa2  inbox/dienst.py
- blob:8e4d21db9769c1c76afadbfabfcd5f5d57c0b758  inbox/oberflaeche/app.js
- blob:7ed1568efe68d350a12dcd12fbf171311dbe322c  inbox/speicher.py
- blob:365b3c228eda892e888ffef7c2633334612a115c  inbox/texte_de.py
- blob:882eac198c8152e98535c743eb86d43c2d30dcfa  inbox/texte_en.py
- fp:baf9f43f3e817ee8b9debbfdbc0c8d158a2a3320f61b516aad62d42bc5a52c60  inbox/dienst.py
- fp:270febfa3171358ab0fa09a6c4115eab8764d80f3fb5fbff3312f771ce9e899b  inbox/oberflaeche/app.js
- fp:f61c462b7faf0ebcb1da418edf702cbb2d581b77f390d7abc099f6a2955b9c07  inbox/speicher.py
- fp:abfa6eb552798184eb1c2f2d00d97d8a4fcc098b8d301b0d3030e63417e8bb66  inbox/texte_de.py
- fp:326830b9c25ae07a020d5cadefb8760c6b88b06be721950351f461b7c70f2cfa  inbox/texte_en.py
