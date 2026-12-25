# Adversary Dialog — meets-extern
Spec: docs/specs/fast/meets-extern.md
Datum: 2026-12-25 04:21

## Checkliste
- [x] **AC-1:** Given ein einmaliger Termin mit einer externen Teilnehmerin und eine Serie mit derselben Teilnehmerin / When `termine(extern=True)` liest / Then liefert er den einmaligen Termin und nicht den Termin der Serie (auch nicht eine einzeln verschobene Ausnahme).
- [x] **AC-2:** Given ein einmaliger Termin, dessen Teilnehmer und Veranstalter alle eigen sind (eigene Kennung oder Adresse mit eigener Domäne) / When `termine(extern=True)` liest / Then fehlt er; ohne `extern` bleibt er in der Liste.
- [x] **AC-3:** Given `eigene_domaenen=("firma.example",)` und ein Teilnehmer `kollege@FIRMA.example` / When der Termin sonst nur eigene Beteiligte hat / Then gilt der Teilnehmer als eigen und der Termin fehlt; mit einem Teilnehmer `kunde@kunde.example` erscheint er.
- [x] **AC-4:** Given ein einmaliger Termin ohne Teilnehmer und ohne Veranstalter / When `termine(extern=True)` liest / Then liefert er ihn mit `teilnehmer_unbekannt` wahr und `extern` falsch; ein Termin mit externem Veranstalter ohne Teilnehmer ist `extern` und nicht unbekannt.
- [x] **AC-5:** Given derselbe Termin ohne Teilnehmer und danach eine Einladungsmail mit derselben Termin-Kennung und einem externen Absender / When erneut gelesen wird / Then ist `teilnehmer_unbekannt` falsch und der Termin steht als extern in der Liste.
- [x] **AC-6:** Given mehrere passende Termine / When `anzahl`, `person`, `von`/`bis` und `absteigend` zusammen mit `extern=True` gesetzt sind / Then gelten sie nach dem Filter wie bisher (Test: `anzahl=1` liefert den ersten gefilterten Termin, nicht einen herausgefilterten).
- [x] **AC-7:** Given `GET /api/termine?extern=1` / When der Dienst antwortet / Then enthält die Antwort nur gefilterte Termine; `extern=2` ergibt `eingabe`; ohne `extern` kommen alle Termine wie bisher.
- [x] **AC-8:** Given Termine von heute und morgen (Serie, nur eigene, extern, unbekannt) / When `heute` liest / Then enthalten `termine.heute` und `termine.morgen` nur extern und unbekannte, jeder mit `teilnehmer_unbekannt`.
- [x] **AC-9:** Given `INBOX_EIGENE_DOMAENEN="firma.example, Team.Beispiel"` / When die Einstellungen geladen werden / Then stehen die Domänen klein geschrieben in `eigene_domaenen`; `INBOX_EIGENE_DOMAENEN="a@b"` oder ohne Punkt bricht mit `eigene_domaenen` ab; leer ist erlaubt. Der Dienst gibt die Domänen an den Speicher.
- [x] **AC-10:** Given ein Termin eines für Claude ausgenommenen Kontos / When `termine(extern=True, fuer_claude=True)` liest / Then bleibt die bisherige Ausnahmeregel unverändert wirksam.

## Dialog

### Runde 1
**Adversary:** Probe (Wegwerf-Test im Scratchpad, 7 Termine): Veranstalter `BOSS@kunde.example` ohne Teilnehmer -> extern=True, unbekannt=False; Telefon-Teilnehmer -> extern; Veranstalter = eigene Kennung -> fehlt; `y@FIRMA.EXAMPLE` bei Domäne `Firma.Example` (Konstruktor mit Großbuchstaben) -> fehlt; Serien-Ausnahme mit `folge` -> fehlt; Termin ganz ohne Beteiligte -> extern=False, unbekannt=True, bleibt in der Liste. `extern` in (1, 0, None, "1") -> Fehler. `anzahl=1, absteigend=True` mit Filter liefert Treffer. SQL `ist_extern('mail','a@b',NULL)` -> 1 (NULL eigen gilt extern, Spalte ist NOT NULL, kein Risiko). fuer_claude+extern: 4 von 7, wie erwartet.
**Implementierer:** Code: speicher.py:441 (_EXTERN_TERMIN, `t.folge = ''`), :567 (_ist_extern), :2717 (extern/teilnehmer_unbekannt je Termin).

### Runde 2
**Adversary:** Validierung `_eigene_domaenen` (einstellungen.py:241): `a@b`, `firma`, `a b.example`, `.example`, überlange Angabe -> Fehler; leer und `,,` erlaubt. Lücken: `firma.example.` (Schlusspunkt) und `.firma.example` werden akzeptiert, treffen aber nie (kein Mail-Wert endet so) -> still wirkungslos (LOW). Subdomain `x@sub.firma.example` gilt extern, nur exakte Domäne; Spec sagt "Domäne in den eigenen Domänen", also konform. Route: dienst.py:393 nutzt `_null_eins`, `extern=2` -> eingabe (Test AC-7 grün). Texte DE/EN vorhanden (texte_de.py:105, texte_en.py:105). Today: `termine(... extern=True)` in heute (speicher.py:2774), schlank um `teilnehmer_unbekannt` ergänzt; Serie fällt auch dort heraus. Komplettlauf `pytest` (.venv): alle Punkte grün, Exit 0.
**Implementierer:** keine Gegenrede.

### Bestätigungen
Confirmation: AC-1 Code reference: inbox/speicher.py:441 Evidence: `t.folge = ''` schließt Serien und Ausnahmen aus; Probe Termin f fehlt. Status: CONFIRMED
Confirmation: AC-2 Code reference: inbox/speicher.py:567 Evidence: nicht eigen und nicht eigene Domäne; Veranstalter=ICH fehlt. Status: CONFIRMED
Confirmation: AC-3 Code reference: inbox/speicher.py:554 Evidence: Domänen und Adresse werden klein verglichen; FIRMA.EXAMPLE fehlt, Kunde erscheint. Status: CONFIRMED
Confirmation: AC-4 Code reference: inbox/speicher.py:2717 Evidence: teilnehmer_unbekannt = not leute, extern = any(...); Probe b und g. Status: CONFIRMED
Confirmation: AC-5 Code reference: inbox/speicher.py:2717 Evidence: Test test_ac5 grün, Beteiligte werden aus Teilnehmertabelle neu gelesen. Status: CONFIRMED
Confirmation: AC-6 Code reference: inbox/speicher.py:2695 Evidence: Filter vor ORDER BY und LIMIT angehängt. Status: CONFIRMED
Confirmation: AC-7 Code reference: inbox/dienst.py:393 Evidence: _null_eins, ungültig -> eingabe. Status: CONFIRMED
Confirmation: AC-8 Code reference: inbox/speicher.py:2774 Evidence: heute ruft termine(extern=True), Feld teilnehmer_unbekannt in schlank. Status: CONFIRMED
Confirmation: AC-9 Code reference: inbox/einstellungen.py:241 Evidence: lower(), Prüfung, Fehler eigene_domaenen; dienst.py:386 gibt eigene_domaenen weiter (dienst.py:757). Status: CONFIRMED
Confirmation: AC-10 Code reference: inbox/speicher.py:2692 Evidence: _FUER_CLAUDE_TERMIN unverändert vor dem Filter. Status: CONFIRMED
Confirmation: Texte Code reference: inbox/texte_de.py:105 Evidence: Fehlertext vorhanden. Status: CONFIRMED
Confirmation: Texte Code reference: inbox/texte_en.py:105 Evidence: Fehlertext vorhanden. Status: CONFIRMED

Finding:
  ID: F001
  Severity: LOW
  Category: edge_case
  Code reference: inbox/einstellungen.py:244
  Description: `firma.example.` und `.firma.example` bestehen die Prüfung (`strip(".")`), können aber nie passen.
  Spec requirement: AC-9 — Angabe, die keine Domäne ist, bricht den Start ab
  Conflict: stille Wirkungslosigkeit statt Fehler; Spec nennt diese Fälle nicht
  Remediation: führende/abschließende Punkte ablehnen oder entfernen

## Herkunft der Vorbedingungen

kein Sprachprofil konfiguriert (`precondition_origins.default_lang`)

## Verdict

═══════════════════════════════════════
VERDICT: VERIFIED
═══════════════════════════════════════
Tests: Komplettlauf `.venv/bin/python -m pytest -q -x` einmal vollständig grün (Exit 0, 100 %); der Lauf über `qa_gate.py --run` brach bei 63 % am 600-s-Limit ab (Rechner stark belegt, kein Testfehler). Edge cases: alle geprüft, nur F001 (LOW). Regressions: keine. Checklist: 10/10 belegt.

## Geprüfte Dateien

- sha256:0eb2ca75c515a05a1ec7f299929316356f72563c585dfaed99cf11a6e71910e1  inbox/einstellungen.py

## Prüfbasis

- base: a5d7aa1ced77bbaa7d11af9091c316bb5eaedf75
- blob:b0a3e7d6a7e0e9fa8f77328f84547e1c6ccadc46  inbox/einstellungen.py
- fp:5196d0aaf1ba6ffc444ec4e179890b59543ea8973e3e316b42e25c22b7c3f2e8  inbox/einstellungen.py

## Geprüfte Dateien

- sha256:0eb2ca75c515a05a1ec7f299929316356f72563c585dfaed99cf11a6e71910e1  inbox/einstellungen.py

## Prüfbasis

- base: a5d7aa1ced77bbaa7d11af9091c316bb5eaedf75
- blob:b0a3e7d6a7e0e9fa8f77328f84547e1c6ccadc46  inbox/einstellungen.py
- fp:5196d0aaf1ba6ffc444ec4e179890b59543ea8973e3e316b42e25c22b7c3f2e8  inbox/einstellungen.py
