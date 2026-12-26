# Adversary Dialog — mitteilungen-anlaesse
Spec: docs/specs/fast/mitteilungen-anlaesse.md
Datum: 2026-12-26 08:11

## Checkliste
- [x] **AC-1:** Given ein geltender Überblick von Claude für heute, ein angemeldetes Gerät und der Schalter „Überblick“ an / When der Wächter läuft / Then geht genau eine Mitteilung mit Anlass `ueberblick` hinaus; ersetzt Claude den Überblick desselben Tags, kommt keine zweite. — Beleg: ersetzter Überblick desselben Tags
- [x] **AC-2:** Given eine Person mit `sofort_melden` und eine neue eingehende Nachricht von ihr / When der Wächter läuft / Then geht eine Mitteilung mit Anlass `person` hinaus, in der weder Name noch Betreff noch Text vorkommen; bei mehreren neuen Nachrichten im selben Lauf bleibt es bei einer. — Beleg: Nutzlast hat genau den Schlüssel
- [x] **AC-3:** Given eine Person ohne `sofort_melden`, eine ausgehende Nachricht oder eine Nachricht, die schon vor dem Setzen da war / When der Wächter läuft / Then geht keine Mitteilung hinaus. — Beleg: Ausgehende Nachricht einer Person
- [x] **AC-4:** Given ein Konto, das 31 Minuten gestört ist / When der Wächter mehrmals läuft / Then geht genau eine Mitteilung mit Anlass `quelle` hinaus; bei 29 Minuten keine; ein angehaltenes Konto löst nie eine aus. — Beleg: 29 Minuten gestört
- [x] **AC-5:** Given die Störung endet und später beginnt eine neue, die länger als 30 Minuten dauert / When der Wächter läuft / Then geht für die neue Störung wieder genau eine Mitteilung hinaus. — Beleg: zweite `quelle`
- [x] **AC-6:** Given ein Schalter eines Anlasses steht auf aus / When dessen Anlass eintritt und der Schalter später eingeschaltet wird / Then ging beim Eintreten nichts hinaus und nach dem Einschalten auch nichts nachträglich, erst der nächste neue Anlass meldet. — Beleg: kein Nachholen
- [x] **AC-7:** Given ein frisch aktualisierter Dienst mit vorhandenen Überblicken, Nachrichten und gestörten Konten / When der Wächter zum ersten Mal läuft / Then melden Überblick und Person nichts für Altes; eine bereits länger gestörte Quelle meldet einmal. — Beleg: erster Lauf `['quelle']`
- [x] **AC-8:** Given Mitteilungen sind nicht verfügbar (`INBOX_ADRESSE` fehlt) oder kein Gerät ist angemeldet / When ein Anlass eintritt / Then geht nichts hinaus, und der Dienst läuft ohne Fehler weiter. — Beleg: `pruefen` gibt sonst
- [x] **AC-9:** Given die Schnittstelle / When `POST /api/mitteilungen/anlaesse` mit einem bekannten Anlass und `an` als Wahrheitswert kommt, mit Sitzung / Then gilt der Schalter, `GET /api/mitteilungen` nennt ihn; ein unbekannter Anlass oder ein Nicht-Wahrheitswert wird mit `eingabe` abgelehnt, ohne Sitzung lehnt der Dienst ab. — Beleg: lehnt Nicht-str
- [x] **AC-10:** Given `POST /api/personen/{id}/aendern` mit `sofort_melden` / When der Betreiber es setzt / Then steht es an der Person, ist im Verlauf vermerkt und bleibt bei einer Zusammenführung an, wenn es an einer der beiden stand; für Claude ist das Feld nicht änderbar. — Beleg: übernimmt `sofort_melden`
- [x] **AC-11:** Given die Oberfläche / When Person und Setup geladen werden / Then zeigt die Person die Zeile „Sofort melden“ mit Schalter, Setup zeigt die drei Schalter mit den Wortlauten des Entwurfs; Umschalten wirkt auf den Dienst; ohne verfügbare Mitteilungen fehlt der Block unter Setup. — Beleg: UI-Tests (Chromium)
- [x] **AC-12:** Given der Textkatalog / When er geprüft wird / Then haben alle neuen Texte Deutsch und Englisch, und kein Text steht im Code. — Beleg: je 8 neue Schlüssel

## Dialog

### Runde 1
**Adversary:** Testlauf: `qa_gate.py --run` scheitert an `.venv/bin/python` (im Worktree fehlt die venv, Exit 127); stattdessen `/Users/hem/Developer/unified-inbox-app/.venv/bin/python -m pytest -q` gesamt: 0 F, 0 E, 2882 bestanden, 543 übersprungen (übersprungene gehören älteren Browser-Tests, nicht diesem Auftrag); Ausgabe in test-run-output.txt. Eigene Tests dieses Auftrags (tests/test_mitteilungen_anlaesse.py, tests/test_oberflaeche_mitteilungen_anlaesse.py): 50 bestanden, 0 übersprungen.
Eigene Proben (Datei im Scratchpad, `pruefen()` von Hand, Uhr/Sender ausgetauscht):
- AC-4: 29 Minuten gestört, 3 Läufe: nichts. 90 Minuten `angehalten`, 2 Läufe: nichts. Danach angehalten -> gestört (neue Störung, 31 Min.), 3 Läufe: genau eine `quelle`. Ende (`laeuft`), neue Störung 31 Min., 2 Läufe: zweite `quelle` (AC-5). Ergebnis `['quelle','quelle']`.
- AC-2/3/6 Person: Schalter `person` aus, zwei neue Nachrichten, Lauf, Schalter an, Lauf: nichts gesendet (kein Nachholen). Danach zwei neue Nachrichten, zwei Läufe: genau eine `person`. Entschlüsselte Nutzlast hat genau den Schlüssel `anlass` (kein Name, Betreff, Text). Ausgehende Nachricht einer Person mit sofort_melden: nichts.
- AC-7: vor dem ersten Lauf Überblick, Person mit sofort_melden + Nachricht, 90 Minuten gestörtes Konto: erster Lauf `['quelle']`, zweiter `[]`, Überblick ersetzt: `[]`.
- AC-1: erster Lauf leer, Überblick -> `['ueberblick']`, ersetzter Überblick desselben Tags -> `[]`.
- Code: Merker wird in `pruefen` (inbox/mitteilungen.py:230ff.) vor dem Senden fortgeschrieben und ist vom Schalter unabhängig (AC-6, Merken bei „aus“); `senden(anlass)` bekommt nur den Anlass. `mitteilung_anlass_setzen` (inbox/speicher.py:2342) lehnt Nicht-str, unbekannten Anlass, Nicht-bool mit `eingabe` ab; `person_aendern` ruft `_nur_ich`, Claude kann `sofort_melden` nicht setzen; `person_lesen` zeigt das Feld nicht für Claude (inbox/speicher.py:984). Konnektor und Claude-Weg rufen `person_aendern` nicht auf (grep: nur dienst.py:642/692, beide mit wer="ich"). Der Wächter wird nur bei `verfuegbar()` gestartet (inbox/dienst.py:1119), `pruefen` gibt sonst `[]` zurück (AC-8). Quelle nur lesen: Wächter liest nur die Datenbank, nichts an Quellen.
**Implementierer:** (nicht beteiligt, Kontext getrennt)

### Runde 2
**Adversary:** Schärfere Fälle.
- Zusammenführen: `_zusammenfuehren` übernimmt `sofort_melden` der Quelle, wenn das Ziel keins hat (inbox/speicher.py:1927); Test dazu im Auftrag grün. Randfall: haben beide es, bleibt der Wert des Ziels (höhere Nachrichtennummer); eine Nachricht der Quellperson zwischen beiden Nummern, die der Wächter noch nicht geprüft hat, würde nicht melden. Das Fenster ist höchstens eine Minute, Zusammenführen von Hand; kein Bruch, als LOW vermerkt (F001).
- Zeitformat: `pruefen` liest `zustand_seit` streng als `%Y-%m-%dT%H:%M:%SZ`. Probe mit `...00.123Z`: ValueError im Lauf (der Wächter fängt es, aber jeder Lauf scheitert danach, auch Überblick und Person). Heute schreibt nur `_jetzt()` (Sekunden) dieses Feld, also nicht erreichbar; Härtung wäre billig (F002, LOW).
- Überblick nimmt MAX(Tag): legt Claude zuerst einen Überblick für einen späteren Tag ab, meldet ein später abgelegter Überblick für heute nicht. Von der Spec nicht verlangt (Beispiel „heute“), keine Bruchstelle, kein Befund über LOW hinaus; erwähnt in F003.
- Merker vor Senden: scheitert `senden` mit einer Ausnahme, ist der Anlass verbraucht. `senden` fängt Push-Fehler selbst und zählt sie (Spec AC-8 „läuft ohne Fehler weiter“); keine Wiederholung ist vertretbar (verhindert Flut).
- Merker nicht in `_schreiben`: Verbindung ist `isolation_level=None`, Wächter läuft im selben Thread wie der Dienst; kein Wettlauf.
- Oberfläche: Block `einstellungenMitteilungen` (inbox/oberflaeche/app.js:2491) fehlt bei `!verfuegbar`; Schalter springt bei Fehler zurück; `/api/mitteilungen` bei Fehler (`.catch(() => null)`) lässt nur den Block weg. UI-Tests (Chromium) grün, nicht übersprungen.
- Katalog: je 8 neue Schlüssel in texte_de.py und texte_en.py (Zeilen 773ff.); Test zum Katalog grün, kein Klartext im Code.
Ergebnis: kein Bruch der Spec gefunden; Befunde nur LOW.

## Befunde
Finding:
  ID: F001
  Severity: LOW
  Category: edge_case
  Code reference: inbox/speicher.py:1927
  Description: Beim Zusammenführen behält das Ziel seinen eigenen `sofort_melden`-Wert, wenn beide Personen es haben; der niedrigere Wert der Quelle gilt nicht.
  Spec requirement: AC-10 — bleibt bei einer Zusammenführung an
  Conflict: Bleibt an (erfüllt); nur im engen Fenster einer unbearbeiteten Nachricht zwischen den beiden Werten würde nicht gemeldet.
  Remediation: Bei beiden gesetzt den kleineren Wert nehmen.

Finding:
  ID: F002
  Severity: LOW
  Category: edge_case
  Code reference: inbox/mitteilungen.py:243
  Description: strptime mit starrem Format; ein `zustand_seit` mit Bruchteilen löst ValueError aus und legt alle drei Anlässe still.
  Spec requirement: AC-4 — Quelle meldet nach 30 Minuten
  Conflict: Heute nicht erreichbar (nur `_jetzt()` schreibt das Feld).
  Remediation: Parsen absichern (Konto überspringen, Rest weiter prüfen).

Finding:
  ID: F003
  Severity: LOW
  Category: spec_violation
  Code reference: inbox/speicher.py:2370
  Description: Spec-Klarstellung nötig: Der Überblick wird über MAX(Tag) erkannt; ein Überblick für einen früheren Tag als den jüngsten gilt als nicht neu. Soll „heute“ ausdrücklich gelten?
  Spec requirement: AC-1 — geltender Überblick für heute
  Conflict: Auslegung, kein Bruch.
  Remediation: In der Spec klären.

Confirmation:
  AC: AC-1
  Code reference: inbox/mitteilungen.py:230
  Evidence: Probe: Überblick -> ['ueberblick'], ersetzt -> [].
  Status: CONFIRMED

Confirmation:
  AC: AC-2
  Code reference: inbox/speicher.py:2370
  Evidence: Probe: zwei Nachrichten, ein `person`; Nutzlast nur {"anlass"}.
  Status: CONFIRMED

Confirmation:
  AC: AC-9
  Code reference: inbox/dienst.py:990
  Evidence: Route prüft Gerät/Sitzung, Körper genau {anlass, an}; speicher.py:2342 lehnt Unbekanntes mit eingabe ab; Tests grün.
  Status: CONFIRMED

Confirmation:
  AC: AC-10
  Code reference: inbox/regeln.py:37
  Evidence: Verlaufsart sofort_melden eingetragen; Zusammenführung übernimmt; Claude scheitert an _nur_ich.
  Status: CONFIRMED

Confirmation:
  AC: AC-11
  Code reference: inbox/oberflaeche/app.js:2491
  Evidence: Block nur bei verfügbar; 50 eigene Tests inkl. Browser grün.
  Status: CONFIRMED

Confirmation:
  AC: AC-12
  Code reference: inbox/texte_de.py:773
  Evidence: Schlüssel in DE und EN (texte_en.py:773) je 8; Katalogtest grün.
  Status: CONFIRMED

Confirmation:
  AC: AC-12
  Code reference: inbox/texte_en.py:773
  Evidence: Englische Gegenstücke aller neuen Schlüssel vorhanden.
  Status: CONFIRMED

## Herkunft der Vorbedingungen

kein Sprachprofil konfiguriert (`precondition_origins.default_lang`)

## Verdict

═══════════════════════════════════════
VERDICT: VERIFIED
═══════════════════════════════════════
Die Umsetzung hat den Prüfungen standgehalten.
Tests: 2882 bestanden, 0 fehlgeschlagen, 543 übersprungen (ältere Browser-Tests, nicht aus diesem Auftrag; die 50 Tests dieses Auftrags laufen alle). Hinweis: qa_gate --run scheitert nur an fehlender .venv im Worktree (Exit 127), Gesamtlauf mit der Haupt-venv.
Edge cases: geprüft; nur LOW-Befunde F001 bis F003
Regressions: keine gefunden
Checklist: 12/12 Punkte bewiesen

## Geprüfte Dateien

- sha256:ee094831a949b6cfc1eed013584b509df9dc82e167562a435ef4a7874705e8bd  inbox/dienst.py
- sha256:cda82f124416014e3b0e56430ac7e69042d99756c5b1542d90a80f9888da8c04  inbox/mitteilungen.py
- sha256:419e4a1386dcea445fea4e86cf74902b6e6f4c5caec4f919b3bfa7189d71458f  inbox/oberflaeche/app.js
- sha256:f5102de4f5313e3ef54e3826c47c91cc278089cc64e28595d1ba97f5d097cc99  inbox/regeln.py
- sha256:8020f5bf9e082989ca1bd8f901b22a80f77465e53703ad4858e7d6c29f3be722  inbox/speicher.py
- sha256:695911d6dc42828abae8efa66653586c3eeea92e6ce8326d2e930fd8694f246d  inbox/texte_de.py
- sha256:4ef484bc32d80e27cb1076e29a7ae3f091dae9c5c9bce54af8a3e08ddf56c211  inbox/texte_en.py

## Prüfbasis

- base: 8659c24875cad81ffd7f6d10a470795e25af0406
- blob:6de1532d9cd22ca95c555e4037cd5c529eb22071  inbox/dienst.py
- blob:654bc249bb109beff8b085c660f5006ffac88e03  inbox/mitteilungen.py
- blob:1d887e02fff7caea6399a8af867a4982106f8236  inbox/oberflaeche/app.js
- blob:334c1f5cfab8db21e433ef7072114042e6cffda8  inbox/regeln.py
- blob:0f5bfb4490da88f080e7fc2f329c78aaa6a764b3  inbox/speicher.py
- blob:3c90d857b68c494035f1befc3e32a06ef0c33100  inbox/texte_de.py
- blob:3b9ec3d4e871885b5a2a0977a3209076dc0b6448  inbox/texte_en.py
- fp:40a5852a5b276d34955eaf110b4884ec39db65eab8091e1af0bf5e6bcdeb1230  inbox/dienst.py
- fp:5a4af7709e0c643c9c53c8ee3f0a33014f3ddd5e157975fdc40ef40067cb4420  inbox/mitteilungen.py
- fp:27c3b77316b5d241c2e81f9dc24fb9f941cf49427b2b57de69417fc65322336a  inbox/oberflaeche/app.js
- fp:614e0467f43037f4fe637d4f51a4e1912c4076a0d6b2023f620d3aac979e5edb  inbox/regeln.py
- fp:358b0cca0b77bd66aeef3d06a971965340d43b64e7939841766df25c10b00213  inbox/speicher.py
- fp:7376c5edcc41edcb08c9187f2cbd22c8c3e09270c1ffa1f45d0dc5795e816448  inbox/texte_de.py
- fp:87b859423829f6f3de8c8d2479db742bf33b58946d35f6ada53d9632453c5616  inbox/texte_en.py
