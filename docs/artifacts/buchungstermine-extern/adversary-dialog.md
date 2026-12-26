# Adversary Dialog — buchungstermine-extern
Spec: docs/specs/fast/buchungstermine-extern.md
Datum: 2026-12-25 23:41

## Checkliste
- [x] **AC-1:** Given Anfang `Erstgespräch:` und ein Termin „Erstgespräch:… (Kim)“ ohne Teilnehmer und Veranstalter / When `termine(extern=True)` liest / Then steht er in der Liste mit `extern` wahr und `teilnehmer_unbekannt` falsch. — Beleg: Confirmation: AC: AC-1
- [x] **AC-2:** Given derselbe Titel, aber Veranstalter und Teilnehmer sind nur eigene Kennungen / When `termine(extern=True)` liest / Then steht er in der Liste und ist `extern`. — Beleg: Confirmation: AC: AC-2
- [x] **AC-3:** Given Anfang `Erstgespräch:` / When Termine „ERSTGESPRÄCH:… (Kim)“ (Großschreibung) und „Gespräch, Erstgespräch: Kim“ (nur eigene Beteiligte, Anfang nicht am Titelbeginn) vorliegen / Then erscheint nur der erste in `termine(extern=True)`. — Beleg: Confirmation: AC: AC-3
- [x] **AC-4:** Given zwei Anfänge `Erstgespräch:`, `Kennenlernen:` / When Termine mit beiden Anfängen und nur eigenen Beteiligten vorliegen / Then erscheinen beide; ohne Einstellung erscheint keiner und `extern` bleibt falsch. — Beleg: Confirmation: AC: AC-4
- [x] **AC-5:** Given ein Termin mit passendem Titel und gesetzter `folge` (Serie) / When `termine(extern=True)` liest / Then fehlt er. — Beleg: Confirmation: AC: AC-5
- [x] **AC-6:** Given `INBOX_BUCHUNGSTITEL=" Erstgespräch: , Kennenlernen: ,, "` / When die Einstellungen geladen werden / Then ist `buchungstitel` `("erstgespräch:", "kennenlernen:")`; ohne Angabe leer; ein Eintrag mit 201 Zeichen bricht mit `buchungstitel` ab. — Beleg: Confirmation: AC: AC-6
- [x] **AC-7:** Given Einstellungen mit `buchungstitel=("Erstgespräch:",)` / When der Dienst gebaut wird / Then bekommt der Speicher diese Anfänge. — Beleg: Confirmation: AC: AC-7
- [x] **AC-8:** Given ein Buchungstermin von heute / When `heute` liest / Then steht er unter `termine.heute` mit `teilnehmer_unbekannt` falsch (gleicher Filter wie `termine`). — Beleg: Confirmation: AC: AC-8
- [x] **AC-9:** Given ein ausgenommenes Konto / When `termine(extern=True, fuer_claude=True)` liest / Then bleibt die Ausnahmeregel wirksam, auch für Buchungstermine. — Beleg: Confirmation: AC: AC-9
- [ ] **AC-10 (nachgelagert):** (erst nach dem Ausliefern belegbar) Given die echten Titelanfänge sind in den Einstellungen der Instanz eingetragen und der Dienst neu gestartet / When der laufende Dienst die Termine mit `extern=1` liefert / Then erscheinen die Buchungstermine als extern ohne Marke „Teilnehmer unbekannt“; Beleg nur als Zahlen im Issue (Beleg per `workflow.py nachweis`). — NACHGELAGERT

## Dialog

### Runde 1
**Adversary:** Volllauf: pytest mit dem Haupt-.venv (qa_gate scheiterte mit Exit 127, weil .venv im Worktree fehlt; Ausgabe liegt in test-run-output.txt): 2558 bestanden, 0 fehlgeschlagen, 515 übersprungen (vorbestehend). Neue Tests in tests/test_termine_buchung.py decken AC-1..AC-9 je ein Test ab. Diff gelesen: SQL-Funktion ist_buchung(t.titel) in _EXTERN_TERMIN (inbox/speicher.py:545) nach t.folge = '' (Serien bleiben draussen), Fuer-Claude-Regel _FUER_CLAUDE_TERMIN unveraendert; _termin_aus (speicher.py:3365) setzt extern/teilnehmer_unbekannt konsistent. Keine Datei der Anzeige geaendert (git diff nur inbox/dienst, einstellungen, speicher, texte, Doku, Vorlage).
**Implementierer:** (nicht beteiligt)

### Runde 2
**Adversary:** Eigene Randfallproben (Python, Speicher(":memory:")): leerer Titel und Titel None mit nur eigenen Beteiligten: nicht extern, kein Absturz der SQL-Funktion (NULL-sicher durch (titel or "")). Leerer Titel ohne Beteiligte: bleibt wie vor #166 extern=False, teilnehmer_unbekannt=True. Sonderzeichen: Anfang "(ab%_*" trifft nur woertlich (kein LIKE-Muster); Anfang "ß:" trifft "ß: x", Anfang "İ" trifft "İx". Anfang "" direkt an Speicher uebergeben wuerde alles treffen, ueber die Einstellungen aber unmoeglich (leere Eintraege fallen weg). Instanzspezifisches: Treffer fuer Erstgespräch nur in erfundenen Tests/Doku/Spec; keine Adressen, URLs oder Zugangsdaten im Diff. NFD-Probe: Titel in zerlegter Unicode-Form (a plus Trema) trifft den Anfang in NFC nicht (extern bleibt falsch). Kalender liefern normal NFC; LOW, siehe F001.
**Implementierer:** (nicht beteiligt)

Finding:
  ID: F001
  Severity: LOW
  Category: edge_case
  Code reference: inbox/speicher.py:686
  Description: Der Vergleich nutzt lower().startswith ohne Unicode-Normalisierung; ein Titel in NFD trifft einen Anfang in NFC nicht.
  Spec requirement: AC-3 — Vergleich ohne Groß- und Kleinschreibung
  Conflict: Spec fordert nur Gross/Klein; Normalform nicht gefordert, daher kein Bruch.
  Remediation: Optional unicodedata.normalize("NFC", ...) bei Anfaengen und Titel.

Confirmation:
  AC: AC-1
  Code reference: inbox/speicher.py:545
  Evidence: test_buchungstermin_ohne_teilnehmer_ist_extern_und_bekannt gruen; ist_buchung greift ohne Beteiligte.
  Status: CONFIRMED

Confirmation:
  AC: AC-2
  Code reference: inbox/speicher.py:3365
  Evidence: gleicher Test, Termin mit nur eigenen Kennungen steht in extern=True.
  Status: CONFIRMED

Confirmation:
  AC: AC-3
  Code reference: inbox/speicher.py:686
  Evidence: lower().startswith; Test mit ERSTGESPRÄCH: und Mitteltitel gruen.
  Status: CONFIRMED

Confirmation:
  AC: AC-4
  Code reference: inbox/speicher.py:666
  Evidence: Tupel mehrerer Anfaenge; ohne Einstellung bool(self.buchungstitel) falsch, extern False (Test gruen).
  Status: CONFIRMED

Confirmation:
  AC: AC-5
  Code reference: inbox/speicher.py:545
  Evidence: t.folge = '' steht vor ist_buchung; Serientest gruen.
  Status: CONFIRMED

Confirmation:
  AC: AC-6
  Code reference: inbox/einstellungen.py:252
  Evidence: strip/lower/leere weg, >200 wirft Fehler("buchungstitel"); Test gruen, Texte DE/EN vorhanden.
  Status: CONFIRMED

Confirmation:
  AC: AC-7
  Code reference: inbox/dienst.py:982
  Evidence: app_bauen reicht buchungstitel an Speicher; Test mit gepatchtem __init__ gruen.
  Status: CONFIRMED

Confirmation:
  AC: AC-8
  Code reference: inbox/speicher.py:3349
  Evidence: heute nutzt denselben Filter; Test zeigt Buchungstermin unter termine.heute ohne Marke.
  Status: CONFIRMED

Confirmation:
  AC: AC-9
  Code reference: inbox/texte_de.py:113
  Evidence: Ausnahmeregel unveraendert (_FUER_CLAUDE_TERMIN); Test mit ausgenommenem Konto gruen. Textkatalog: inbox/texte_en.py:113.
  Status: CONFIRMED

Confirmation:
  AC: AC-6
  Code reference: inbox/texte_en.py:113
  Evidence: Fehlertext fehler.buchungstitel in Englisch vorhanden.
  Status: CONFIRMED

## Herkunft der Vorbedingungen

Kein Sprachprofil konfiguriert (`precondition_origins.default_lang`).

## Verdict
VERDICT: VERIFIED
Tests: 2558 passed, 0 failed, 515 übersprungen (vorbestehend)
AC-10 ist nachgelagert (nach Deploy), nicht Teil dieser Prüfung.

## Geprüfte Dateien

- sha256:f850f314f42f829ec4a360c1c3cd84753fc86fb51f055c1dcccc49be3f0af425  inbox/dienst.py
- sha256:9ce1f955363d1097c08e4eceb007a8f8c57662c9be985731b3acf21afec8458c  inbox/einstellungen.py
- sha256:0d3e2876db828f932bfd93c119ca558f63931c105280fdf09b69d10055c821ce  inbox/speicher.py
- sha256:ea2a8531c5ae97d9fdc2b7a64996227ed3e8e3be7a7e2516f737d0dd98b84e6e  inbox/texte_de.py

## Prüfbasis

- base: 55dafa10c225731ef45f10e70e978a8ad05e48a6
- blob:3c9b688b541a1415b28a10a865bd94fb5d3d38e1  inbox/dienst.py
- blob:8c52de8a93d5bddeddc0a1bb6beff25dc9ebe8b2  inbox/einstellungen.py
- blob:369853093586da2b190e37937a79631ef17d1b62  inbox/speicher.py
- blob:4b03ee2de1867896e249831364a4f59bae71fc1c  inbox/texte_de.py
- fp:95d4b20f8e7529428437e1ce9237efd5bc0204127c75f70b3834a9a6fcc14fa3  inbox/dienst.py
- fp:48e819346d08739ba9cb4f2859525fc679ce23caf7b48094b971312b0e109d8d  inbox/einstellungen.py
- fp:8f777297942c1957d081ca71dc6480c9a14a40cd38550756a5729608c14d8ece  inbox/speicher.py
- fp:cabcc68001b21c41c08c075f4d2d6d725b9d2547fafd2eb16f14eff79d3c1840  inbox/texte_de.py

## Geprüfte Dateien

- sha256:f850f314f42f829ec4a360c1c3cd84753fc86fb51f055c1dcccc49be3f0af425  inbox/dienst.py
- sha256:9ce1f955363d1097c08e4eceb007a8f8c57662c9be985731b3acf21afec8458c  inbox/einstellungen.py
- sha256:0d3e2876db828f932bfd93c119ca558f63931c105280fdf09b69d10055c821ce  inbox/speicher.py
- sha256:ea2a8531c5ae97d9fdc2b7a64996227ed3e8e3be7a7e2516f737d0dd98b84e6e  inbox/texte_de.py
- sha256:e2d73dcb0f69fcec3ececeb6d725cfd1ed42083f6dea6b4f429bd8b167c684d5  inbox/texte_en.py

## Prüfbasis

- base: 55dafa10c225731ef45f10e70e978a8ad05e48a6
- blob:3c9b688b541a1415b28a10a865bd94fb5d3d38e1  inbox/dienst.py
- blob:8c52de8a93d5bddeddc0a1bb6beff25dc9ebe8b2  inbox/einstellungen.py
- blob:369853093586da2b190e37937a79631ef17d1b62  inbox/speicher.py
- blob:4b03ee2de1867896e249831364a4f59bae71fc1c  inbox/texte_de.py
- blob:2a86af4525241443e70877aac884858a4f2477de  inbox/texte_en.py
- fp:95d4b20f8e7529428437e1ce9237efd5bc0204127c75f70b3834a9a6fcc14fa3  inbox/dienst.py
- fp:48e819346d08739ba9cb4f2859525fc679ce23caf7b48094b971312b0e109d8d  inbox/einstellungen.py
- fp:8f777297942c1957d081ca71dc6480c9a14a40cd38550756a5729608c14d8ece  inbox/speicher.py
- fp:cabcc68001b21c41c08c075f4d2d6d725b9d2547fafd2eb16f14eff79d3c1840  inbox/texte_de.py
- fp:8aee897f16067fe76d9f3c80bd0873619f2430f1594c958083aab2bb25613dfa  inbox/texte_en.py

## Geprüfte Dateien

- sha256:f850f314f42f829ec4a360c1c3cd84753fc86fb51f055c1dcccc49be3f0af425  inbox/dienst.py
- sha256:9ce1f955363d1097c08e4eceb007a8f8c57662c9be985731b3acf21afec8458c  inbox/einstellungen.py
- sha256:0d3e2876db828f932bfd93c119ca558f63931c105280fdf09b69d10055c821ce  inbox/speicher.py
- sha256:ea2a8531c5ae97d9fdc2b7a64996227ed3e8e3be7a7e2516f737d0dd98b84e6e  inbox/texte_de.py
- sha256:e2d73dcb0f69fcec3ececeb6d725cfd1ed42083f6dea6b4f429bd8b167c684d5  inbox/texte_en.py

## Prüfbasis

- base: 55dafa10c225731ef45f10e70e978a8ad05e48a6
- blob:3c9b688b541a1415b28a10a865bd94fb5d3d38e1  inbox/dienst.py
- blob:8c52de8a93d5bddeddc0a1bb6beff25dc9ebe8b2  inbox/einstellungen.py
- blob:369853093586da2b190e37937a79631ef17d1b62  inbox/speicher.py
- blob:4b03ee2de1867896e249831364a4f59bae71fc1c  inbox/texte_de.py
- blob:2a86af4525241443e70877aac884858a4f2477de  inbox/texte_en.py
- fp:95d4b20f8e7529428437e1ce9237efd5bc0204127c75f70b3834a9a6fcc14fa3  inbox/dienst.py
- fp:48e819346d08739ba9cb4f2859525fc679ce23caf7b48094b971312b0e109d8d  inbox/einstellungen.py
- fp:8f777297942c1957d081ca71dc6480c9a14a40cd38550756a5729608c14d8ece  inbox/speicher.py
- fp:cabcc68001b21c41c08c075f4d2d6d725b9d2547fafd2eb16f14eff79d3c1840  inbox/texte_de.py
- fp:8aee897f16067fe76d9f3c80bd0873619f2430f1594c958083aab2bb25613dfa  inbox/texte_en.py

## Geprüfte Dateien

- sha256:f850f314f42f829ec4a360c1c3cd84753fc86fb51f055c1dcccc49be3f0af425  inbox/dienst.py
- sha256:9ce1f955363d1097c08e4eceb007a8f8c57662c9be985731b3acf21afec8458c  inbox/einstellungen.py
- sha256:0d3e2876db828f932bfd93c119ca558f63931c105280fdf09b69d10055c821ce  inbox/speicher.py
- sha256:ea2a8531c5ae97d9fdc2b7a64996227ed3e8e3be7a7e2516f737d0dd98b84e6e  inbox/texte_de.py
- sha256:e2d73dcb0f69fcec3ececeb6d725cfd1ed42083f6dea6b4f429bd8b167c684d5  inbox/texte_en.py

## Prüfbasis

- base: 55dafa10c225731ef45f10e70e978a8ad05e48a6
- blob:3c9b688b541a1415b28a10a865bd94fb5d3d38e1  inbox/dienst.py
- blob:8c52de8a93d5bddeddc0a1bb6beff25dc9ebe8b2  inbox/einstellungen.py
- blob:369853093586da2b190e37937a79631ef17d1b62  inbox/speicher.py
- blob:4b03ee2de1867896e249831364a4f59bae71fc1c  inbox/texte_de.py
- blob:2a86af4525241443e70877aac884858a4f2477de  inbox/texte_en.py
- fp:95d4b20f8e7529428437e1ce9237efd5bc0204127c75f70b3834a9a6fcc14fa3  inbox/dienst.py
- fp:48e819346d08739ba9cb4f2859525fc679ce23caf7b48094b971312b0e109d8d  inbox/einstellungen.py
- fp:8f777297942c1957d081ca71dc6480c9a14a40cd38550756a5729608c14d8ece  inbox/speicher.py
- fp:cabcc68001b21c41c08c075f4d2d6d725b9d2547fafd2eb16f14eff79d3c1840  inbox/texte_de.py
- fp:8aee897f16067fe76d9f3c80bd0873619f2430f1594c958083aab2bb25613dfa  inbox/texte_en.py
