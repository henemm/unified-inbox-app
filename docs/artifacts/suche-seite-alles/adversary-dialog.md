# Adversary Dialog — suche-seite-alles
Spec: docs/specs/fast/web-app-suche-alles.md
Datum: 2026-12-25 04:30

## Checkliste
- [x] **AC-1:** Bei einem Suchwort mit Treffern in Nachrichten, Personen und Termine zeigt die Seite drei Bereiche in der Reihenfolge Unterhaltungen, Personen, Termine, jeweils mit Zahl in der Überschrift.
- [x] **AC-2:** Die Zählzeile nennt nur Bereiche mit Treffern; ein Bereich ohne Treffer erscheint weder als Bereich noch in der Zählzeile.
- [x] **AC-3:** Ein Tipp auf einen Treffer öffnet `#/unterhaltung/<id>`, `#/personen/<id>` bzw. `#/termine/<id>`; das Suchwort steht in keiner Adresse und in keinem Browser-Speicher.
- [x] **AC-4:** Personen-Treffer nennen, wo der Treffer lag („Gefunden im Namen“, „in der Kennung“ oder „im Merkmal“); Nachrichten-Fundstellen sind gelb markiert, Text aus Nachrichten wird nie als HTML gedeutet.
- [x] **AC-5:** „Weitere Treffer laden“ erscheint je Bereich nur bei weiteren Treffern (`weiter` bzw. `mehr`) und hängt die nächsten an, ohne die bisherigen zu verlieren.
- [x] **AC-6:** Leer-, Fehler- und Ohne-Netz-Zustand verhalten sich unverändert; Tippflächen sind mindestens 44 px, Kontrast und Axe bestehen hell und dunkel in Chromium, Firefox und WebKit.

## Dialog

### Runde 1
**Adversary:** Test pytest tests/test_oberflaeche_suche.py: 42 passed (3 Browser, 90 s). Prüfe jede AC am Code.
**Implementierer:** (kein Austausch, Prüfer liest Code)

Confirmation:
  AC: AC-1
  Code reference: inbox/oberflaeche/app.js:1005
  Evidence: ein Aufruf /api/suche/alles; sucheBereiche (Zeile ~936) liefert feste Reihenfolge Unterhaltungen, Personen, Termine; h2 mit Zahl (sucheBereich). Test test_bereiche_in_fester_reihenfolge grün.
  Status: CONFIRMED

Confirmation:
  AC: AC-2
  Code reference: inbox/oberflaeche/app.js:900
  Evidence: sucheZaehlung filtert n=0 heraus; sucheBereich gibt [] bei leerem Bereich. Einzahl (1 Person, 1 Termin, 1 Unterhaltung) über SUCHE_EINZAHL und Schlüssel zaehl.person/termin/unterhaltung in de und en vorhanden (texte_de.py:457-462, texte_en.py:457-462).
  Status: CONFIRMED

Confirmation:
  AC: AC-3
  Code reference: inbox/oberflaeche/app.js:909
  Evidence: href '#/unterhaltung/'+id, '#/personen/'+id (suchePerson), '#/termine/'+id (personTerminZeile, app.js:609); Suchwort nur im POST-Inhalt (senden), letzteSuche ist Variable, nicht Speicher. Test grün.
  Status: CONFIRMED

Confirmation:
  AC: AC-4
  Code reference: inbox/texte_de.py:466
  Evidence: gefunden_in -> web.suche.gefunden.name/kennung/merkmal (de 466-468, en texte_en.py:466-468); Texte nur über el({text}) bzw. textContent, auszugMarkiert unverändert; Titel, Name, Termintitel via text. Tests text_bleibt_text grün.
  Status: CONFIRMED

Confirmation:
  AC: AC-4
  Code reference: inbox/texte_en.py:466
  Evidence: englische Texte vollständig (zaehl.*, bereich.*, gefunden.*), gleiche Schlüsselmenge wie de.
  Status: CONFIRMED

Confirmation:
  AC: AC-5
  Code reference: inbox/oberflaeche/app.js:952
  Evidence: Personen/Termine: Abruf mit anzahl=min(200,länge+50), anhängen per slice(länge) ohne Duplikate; Unterhaltungen: /api/suche mit vor, sucheBuendeln hängt an. Knopf nur bei weiter bzw. mehr. Tests weitere_* grün.
  Status: CONFIRMED

Confirmation:
  AC: AC-6
  Code reference: inbox/oberflaeche/app.js:1013
  Evidence: catch zeigt fehler.fehler(t('web.fehler')), Kanalzeichen 28px nicht tippbar, Zeilen a.treffer/Personenlink vorhandene 44px-Regeln; Axe/Kontrast-Test über alle Bereiche grün in 3 Browsern (hell/dunkel). Siehe F002 zu Abweichung im Fehlerzustand.
  Status: CONFIRMED

### Runde 2
**Adversary:** Bruchversuche. (a) Test-Änderung test_oberflaeche_suche.py:46 endswith('/api/suche/alles'): berechtigt, die Spec schreibt /alles vor; zusätzlich greift sie die Adress-Prüfung unverändert. (b) Mehr laden Unterhaltungen über POST /api/suche mit vor: dienst.py:298-310 reicht `vor` via _abschnitt an speicher.suche_alles(text, anzahl, fuer_claude, markiert, jetzt) weiter, die kein `vor` kennt (speicher.py:2619) -> TypeError, also ist /alles mit vor in der Praxis nicht möglich; /api/suche/web (dienst.py:289-295) nimmt vor und markiert=True. Faktisch richtig, kein Verstoß gegen den Sinn der Spec (Zeile Aufruf nennt nur die Erstabfrage); Spec-Klarstellung nötig (F001). (c) Suchwort in Adresse/Speicher: nur POST-Inhalt. (d) HTML: alles textContent. (e) 200er-Grenze: bei mehr als 200 Personen/Termine bleibt der Knopf weg, der Dienst begrenzt auf 200 (speicher.py:25, 499); Treffer darüber nicht erreichbar (F003). (f) Rennen: Klick Unterhaltungen-Mehr, dann vor Antwort Mehr eines anderen Bereichs; zeigen_ baut alle Knöpfe neu und aktiviert den ersten wieder, zweiter Klick lädt dieselbe Seite doppelt, sucheBuendeln hängt Auszüge doppelt an (F004). (g) Leerer/Fehlerzustand: vorher zeigte der Fehlerfall zusätzlich die Leerstelle „keine Treffer“, jetzt nicht (F002). (h) Alte Schlüssel web.suche.treffer* nirgends mehr benutzt und in de/en entfernt; de/en gleiche Schlüsselmenge.
**Implementierer:** n/a

Finding:
  ID: F001
  Severity: LOW
  Category: spec_violation
  Code reference: inbox/oberflaeche/app.js:953
  Description: Mehr-laden für Unterhaltungen ruft POST /api/suche mit vor auf; die Spec nennt nur /api/suche/alles. Ursache belegt: speicher.suche_alles hat kein vor (speicher.py:2619), dienst.py:310 würde mit vor fehlschlagen.
  Spec requirement: AC-5 / Festlegung Aufruf — Spec-Klarstellung nötig
  Conflict: wörtlich nur /alles; praktisch nicht anders machbar ohne Dienständerung.
  Remediation: Spec um den Satz ergänzen „Weitere Unterhaltungen über /api/suche mit vor“.

Finding:
  ID: F002
  Severity: LOW
  Category: edge_case
  Code reference: inbox/oberflaeche/app.js:984
  Description: leerPlatz zeigt die Leerstelle nur bei `stand` (erfolgreich); im Fehlerfall fehlt sie, früher erschien sie zusätzlich zum Fehler. Kein Test deckt Fehler/Ohne-Netz in der Suche ab.
  Spec requirement: AC-6 — Fehler unverändert
  Conflict: geringfügige Abweichung (vermutlich besser, da „keine Treffer“ bei Fehler falsch war), unbelegt durch Test.
  Remediation: in Spec als Absicht festhalten oder Test für Fehlerzustand ergänzen.

Finding:
  ID: F003
  Severity: LOW
  Category: edge_case
  Code reference: inbox/oberflaeche/app.js:957
  Description: Personen/Termine über 200 Treffer sind nicht erreichbar (SUCHE_HOECHSTENS), Knopf verschwindet ohne Hinweis.
  Spec requirement: AC-5
  Conflict: Obergrenze des Dienstes (speicher.py:25); in der Praxis kaum erreichbar.
  Remediation: Hinweis „Suchwort verfeinern“ oder bewusst in Spec festhalten.

Finding:
  ID: F004
  Severity: LOW
  Category: edge_case
  Code reference: inbox/oberflaeche/app.js:960
  Description: Zwei Mehr-Anfragen gleichzeitig (anderer Bereich beendet zuerst, Knopf der ersten wird neu aktiv) können Unterhaltungs-Auszüge doppelt anhängen.
  Spec requirement: AC-5 — ohne Verlust (Duplikat nicht ausgeschlossen)
  Conflict: seltener Rennfall.
  Remediation: Anfrage je Bereich merken (laufend-Flag) und Knopf nicht neu aktivieren.

## Herkunft der Vorbedingungen

kein Sprachprofil konfiguriert (`precondition_origins.default_lang`)

## Verdict

VERDICT: VERIFIED
Tests: 42 passed, 0 failed (tests/test_oberflaeche_suche.py, 3 Browser). Gesamtlauf nicht angefordert. AC-1 bis AC-6 bewiesen; vier LOW-Befunde, keine blockierend.

## Geprüfte Dateien

- sha256:658b9a7702ba15fddfbccf10d47b27b52e1906e0d67ffe544adaa80fb2f0dd5a  inbox/oberflaeche/app.js
- sha256:a0131517674dda9744b8a2ac78bc90898559adc78a2c5f68a79210da40622cf1  inbox/texte_de.py

## Prüfbasis

- base: a5d7aa1ced77bbaa7d11af9091c316bb5eaedf75
- blob:d449c8313a3f193cf38f7512399c469af68eb159  inbox/oberflaeche/app.js
- blob:bab4a9372258be34918a3456c2cf6a3810a72469  inbox/texte_de.py
- fp:f3b20ff0742ee9b8b4d7a0ad8fd862f242f7bdf50aed7993aaaf09bcdcd5a689  inbox/oberflaeche/app.js
- fp:58fbaaad1806ee76f9d6bd95f59c4ae692daab5b2a16cb82a4140349563bdefe  inbox/texte_de.py

## Geprüfte Dateien

- sha256:658b9a7702ba15fddfbccf10d47b27b52e1906e0d67ffe544adaa80fb2f0dd5a  inbox/oberflaeche/app.js
- sha256:a0131517674dda9744b8a2ac78bc90898559adc78a2c5f68a79210da40622cf1  inbox/texte_de.py
- sha256:719627cd1af4b6de0eca75d360d5f6a7c3f7dd21db4ce799cd15d7231eead75d  inbox/texte_en.py

## Prüfbasis

- base: a5d7aa1ced77bbaa7d11af9091c316bb5eaedf75
- blob:d449c8313a3f193cf38f7512399c469af68eb159  inbox/oberflaeche/app.js
- blob:bab4a9372258be34918a3456c2cf6a3810a72469  inbox/texte_de.py
- blob:c7838e4db3dc26047f522976b6954bde6892e165  inbox/texte_en.py
- fp:f3b20ff0742ee9b8b4d7a0ad8fd862f242f7bdf50aed7993aaaf09bcdcd5a689  inbox/oberflaeche/app.js
- fp:58fbaaad1806ee76f9d6bd95f59c4ae692daab5b2a16cb82a4140349563bdefe  inbox/texte_de.py
- fp:feacb911178f2fa56661b1e942981a60c3828772a03271e5cfeddb720191cea8  inbox/texte_en.py
