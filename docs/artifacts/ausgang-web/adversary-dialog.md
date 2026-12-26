# Adversary Dialog — ausgang-web
Spec: docs/specs/fast/ausgang-web.md
Datum: 2026-12-26 04:39

## Checkliste
- [x] **AC-1:** GIVEN vier Einträge im Ausgang / WHEN `GET /api/ausgang?anzahl=3` mit Sitzung / THEN die drei jüngsten, jüngster zuerst, `weitere` wahr, je mit `konto_bezeichnung` und `unterhaltung_da`, ohne Prüfwert, Einmal-Schlüssel und Message-ID; `anzahl=0`, `201`, `x` geben 400. — Beleg: 319 passed
- [x] **AC-2:** GIVEN ein Eintrag, der aus einem Entwurf von Claude gesendet wurde / WHEN `GET /api/ausgang/{id}` / THEN `text` ist der Text des Entwurfs; GIVEN ein Eintrag ohne Entwurf oder mit nicht passendem Prüfwert / THEN `text` ist leer; unbekannte Nummer 404, ungültige 400. — Beleg: 319 passed
- [x] **AC-3:** GIVEN kein Zugang, falsche Methode oder Aufruf für Claude (`fuer_claude=True`) / THEN 401, 405 bzw. `nur_ich`; der Konnektor kennt kein Werkzeug für den Ausgang; die Tabelle `ausgang` bleibt unverändert (Zahl und Inhalt der Zeilen gleich). — Beleg: 319 passed
- [x] **AC-4:** GIVEN ein gelöschtes Konto bzw. eine gelöschte Unterhaltung / THEN der Eintrag bleibt lesbar, `konto_bezeichnung` ist der gespeicherte Kurzname, `unterhaltung_da` ist falsch. — Beleg: 319 passed
- [x] **AC-5:** GIVEN beide Kataloge / THEN gleiche Schlüssel `web.ausgang.*` und `web.antwort.ausgang_ansehen` mit gleichen Platzhaltern; die freigegebenen deutschen Texte stehen wörtlich darin; `app.js` enthält keinen sichtbaren Text. — Beleg: 319 passed
- [x] **AC-6:** GIVEN Setup mit vier Einträgen (Claude unverändert, Claude geändert, Betreiber) / THEN unter „Antworten“ steht „Ausgang“ mit drei Zeilen (Name · Betreff, „heute 09:44 · Mail Privat“, Herkunftstext) und „Ganzen Ausgang ansehen“; ohne Einträge „Noch nichts gesendet.“ ohne Link. — Beleg: 319 passed
- [x] **AC-7:** GIVEN „Ganzen Ausgang ansehen“ / WHEN Tipp / THEN `#/einstellungen/ausgang` mit Titel „Ausgang“, allen Einträgen und „‹ Setup“; die Navigation zeigt „Setup“ aktiv; ein Tipp auf eine Zeile öffnet `#/einstellungen/ausgang/<Nummer>`. — Beleg: 319 passed
- [x] **AC-8:** GIVEN ein Eintrag aus einem unverändert gesendeten Entwurf von Claude mit Kopie in „Gesendet“ / THEN Titel Betreff, „Gesendet heute 09:44“, „An“ Name · Adresse, „Von“ Konto, „Entwurf“ „von Claude, heute 07:05, gestützt auf 1 Nachricht“, „Vor dem Senden geändert“ „nein“, „Gesendet“ „von dir, auf iPhone, heute 09:44“, „Ergebnis“ „vom Mail-Server angenommen · Kopie in „Gesendet““, der Text und „Zur Unterhaltung“ (führt zur Nachricht in der Unterhaltung); „‹ Ausgang“ führt zurück. — Beleg: 319 passed
- [x] **AC-9:** GIVEN Einträge mit Ergebnis abgelehnt, teilweise, fehler, offen und gesendet mit Ablage fehler, keine, offen / THEN zeigt „Ergebnis“ jeweils den festgelegten Text samt Grund; ein Eintrag vom Betreiber zeigt „von dir geschrieben“ und keine Zeile „Vor dem Senden geändert“; ohne Text keine Textkarte, ohne Unterhaltung kein „Zur Unterhaltung“. — Beleg: 319 passed
- [x] **AC-10:** GIVEN Text, Betreff und Name mit HTML / THEN erscheinen sie als Text, es entsteht kein Element. — Beleg: 319 passed
- [x] **AC-11:** GIVEN ein Entwurf wird in der Unterhaltung gesendet / THEN steht neben „Gesendet an … Steht im Ausgang.“ der Link „Ausgang ansehen“, der den Eintrag dieser Sendung öffnet. — Beleg: 319 passed
- [x] **AC-12:** GIVEN 390 und 1280 px, hell und dunkel, Chromium, Firefox, WebKit / THEN Tippflächen ≥ 44 px, kein Seitwärtsrollen, axe ohne Verstoß auf Liste und Eintrag. — Beleg: 319 passed

## Dialog

### Runde 1
**Adversary:** Testlauf der betroffenen Dateien (test_ausgang_web, test_oberflaeche_ausgang, test_texte, test_senden*, test_entwuerfe*, test_oberflaeche_antworten, test_einstellungen_web, test_oberflaeche_einstellungen, test_oberflaeche_personen, test_konnektor): 319 passed, 0 failed, 0 skipped (267 s). AC-1: `ausgang_liste` (`inbox/speicher.py`, ORDER BY zeit DESC, id DESC, LIMIT anzahl+1) und `dienst.ausgang_liste` (1..200, sonst `eingabe`); `_AUSGANG_ANSICHT` entfernt pruefwert, einmal_schluessel, message_id; Test `test_liste_falsche_anzahl` deckt 0, 201, x, -1, 3.5, leer ab. AC-2: `ausgang_eintrag` liest Text nur aus `entwuerfe WHERE ausgang_id = Eintrag` und nur bei `compare_digest(sha256)`; Entwurf mit anderer ausgang_id liefert daher nie Text. AC-3: `ausgang_nur_lesen` 405 fuer POST/PUT/DELETE/PATCH, `_nur_sitzung` 401, `_nicht_fuer_claude`; Konnektor-Test gruen. AC-4: LEFT JOIN mit COALESCE(k.bezeichnung, a.konto) und `u.id IS NOT NULL`. AC-5: Katalog- und app.js-Test gruen. AC-6 bis AC-12: Browser-Tests in allen drei Browsern, hell/dunkel, 390/1280 px, axe, laufen mit; app.js nutzt ueberall `text:`/`textContent`, kein innerHTML im Diff.
**Implementierer:** (nicht beteiligt; nur Spec und Testausgabe)

### Runde 2
**Adversary:** Eigener Probelauf (Skript ausserhalb des Repos, echter Dienst, erfundene Daten): Nummer 0 gibt 404, 99999999999999999 gibt 404, 22 Ziffern geben 400, `anzahl=1&anzahl=2` 400, unbekannter Parameter 400, arabisch-indische Ziffer als anzahl 400 (isascii), anzahl=200 200; JSON-Schluessel des Eintrags enthalten weder pruefwert noch einmal_schluessel noch message_id; Text `<img src=x onerror=1>` kommt unveraendert als JSON-Text (Darstellung nur ueber textContent); HEAD ohne Sitzung 401. Ein Entwurf, dessen Text nicht zum Pruefwert passt, liefert leeren Text (test_ohne_entwurf_oder_mit_fremdem_pruefwert_kein_text). Schalter-Umbau von i auf span.regler: CSS-Selektoren in app.css vollstaendig mitgezogen, alle drei Stellen in app.js (Person, Setup-Quelle, Antworten-Schalter) umgestellt, Tests test_oberflaeche_personen/einstellungen/antworten gruen. Wochentag: `.replace(/\.$/, '')` entfernt den Punkt nur, wenn vorhanden (de „Mo.“, en „Mon“). Zeiten in der Zukunft werden als „heute“ gezeigt (kein Absturz). Beobachtung: faellt `/api/ausgang?anzahl=3` aus, laedt Setup insgesamt nicht (Promise.all), also ein neuer Ausfallpfad fuer die ganze Setup-Seite; gleiche Behandlung wie die anderen Quellen, nur LOW.
**Implementierer:** (nicht beteiligt)

## Herkunft der Vorbedingungen

kein Sprachprofil konfiguriert (`precondition_origins.default_lang`)

## Verdict

Finding:
  ID: F001
  Severity: LOW
  Category: edge_case
  Code reference: inbox/oberflaeche/app.js:2721
  Description: Setup holt /api/ausgang?anzahl=3 im selben Promise.all wie Konten, Gruppen, Geräte; scheitert nur der Ausgang, zeigt Setup nur den allgemeinen Fehler.
  Spec requirement: AC-6 — Ausgang unter Antworten (kein Ausfallverhalten festgelegt)
  Conflict: Kein Bruch der Spec; neuer Ausfallpfad für die ganze Seite. Nicht blockierend.
  Remediation: Ausgang einzeln abfangen und nur den Abschnitt leer lassen.

Confirmation:
  AC: AC-1
  Code reference: inbox/speicher.py:3676
  Evidence: LIMIT anzahl+1, ORDER BY zeit DESC, id DESC, Ansicht ohne Prüfwert/Schlüssel/Message-ID; dienst.py:506 prüft 1..200; Tests und Probelauf grün.
  Status: CONFIRMED

Confirmation:
  AC: AC-2
  Code reference: inbox/speicher.py:3682
  Evidence: Text nur aus Entwurf mit ausgang_id und SHA-256-Treffer; 404/400 laut Probelauf.
  Status: CONFIRMED

Confirmation:
  AC: AC-3
  Code reference: inbox/dienst.py:520
  Evidence: 405 für Nicht-GET, 401 ohne Sitzung, nur_ich für Claude, Tabelle unverändert (Test).
  Status: CONFIRMED

Confirmation:
  AC: AC-4
  Code reference: inbox/speicher.py:3664
  Evidence: LEFT JOIN, COALESCE auf gespeicherten Kurznamen, unterhaltung_da aus u.id.
  Status: CONFIRMED

Confirmation:
  AC: AC-5
  Code reference: inbox/texte_de.py:634
  Evidence: Schlüssel web.ausgang.* in de und en (inbox/texte_en.py:634), Katalog-, Wortlaut- und app.js-Test grün.
  Status: CONFIRMED

Confirmation:
  AC: AC-5 (englischer Katalog)
  Code reference: inbox/texte_en.py:634
  Evidence: gleiche Schlüssel und Platzhalter wie de.
  Status: CONFIRMED

Confirmation:
  AC: AC-6 bis AC-12
  Code reference: inbox/oberflaeche/app.js:2532
  Evidence: Setup-Abschnitt, Liste, Eintrag, Ergebnistexte, textContent, gesendetZeile (Link Ausgang ansehen); Browser-Tests in drei Browsern, 390/1280, hell/dunkel, axe grün (319 passed, 0 skipped).
  Status: CONFIRMED

═══════════════════════════════════════
VERDICT: VERIFIED
═══════════════════════════════════════
Tests: 319 passed, 0 failed, 0 übersprungen
Edge cases: All checked, none broken (F001 LOW, nicht blockierend)
Regressions: None found
Checklist: 12/12 points proven

## Geprüfte Dateien

- sha256:929ab968da904837ff7a01c56670e9489c6f8a02e690ae231411464f85012252  inbox/dienst.py
- sha256:70f015773c381853f180e7d0037e31c249e42985f1b23b1e9400bf67a575c52f  inbox/oberflaeche/app.js
- sha256:5c946c36eac0cc1d714b2b5a0f92ec156651d2b6c03683e21c7ba7e3bcb882c5  inbox/speicher.py
- sha256:f329c77a0f7ff92e08e447fc6bb1f0c9044549c693b87ae038db3e84309c6094  inbox/texte_de.py

## Prüfbasis

- base: 99a2c8410fefaf975161ebcc6a91eaeeb61dc30b
- blob:b903641858ab78ecd976531dc6b483535757fb3e  inbox/dienst.py
- blob:0b33bb0ec4cf5686304f82749367236e60891007  inbox/oberflaeche/app.js
- blob:615312bfb28dd056b4619dead6e0ab02a8d6d09e  inbox/speicher.py
- blob:92b45a29a6347cfd5a7b3ae1d32e442910430df8  inbox/texte_de.py
- fp:b0f1c39c90d40963ee8cb0c2fa44e953e59d4a5b344aa4a90eb2574e0e5420ec  inbox/dienst.py
- fp:3b0d6494606d89da2018c609c55e4f7d569b85cc749596630eb1be400b60d0ed  inbox/oberflaeche/app.js
- fp:dc867ff24799c622e2ade2b5433e4bf6f384249a1c1087f53da9566352816a1d  inbox/speicher.py
- fp:5f5ba34fa69027ea56b6e9533efddd488972c8977d252d5a10d56505e98de0fa  inbox/texte_de.py

## Geprüfte Dateien

- sha256:929ab968da904837ff7a01c56670e9489c6f8a02e690ae231411464f85012252  inbox/dienst.py
- sha256:70f015773c381853f180e7d0037e31c249e42985f1b23b1e9400bf67a575c52f  inbox/oberflaeche/app.js
- sha256:5c946c36eac0cc1d714b2b5a0f92ec156651d2b6c03683e21c7ba7e3bcb882c5  inbox/speicher.py
- sha256:f329c77a0f7ff92e08e447fc6bb1f0c9044549c693b87ae038db3e84309c6094  inbox/texte_de.py
- sha256:9c218e8d56f3e148a4b592facac5fbfd67564a44d5fa6266694e85954ec94b65  inbox/texte_en.py

## Prüfbasis

- base: 99a2c8410fefaf975161ebcc6a91eaeeb61dc30b
- blob:b903641858ab78ecd976531dc6b483535757fb3e  inbox/dienst.py
- blob:0b33bb0ec4cf5686304f82749367236e60891007  inbox/oberflaeche/app.js
- blob:615312bfb28dd056b4619dead6e0ab02a8d6d09e  inbox/speicher.py
- blob:92b45a29a6347cfd5a7b3ae1d32e442910430df8  inbox/texte_de.py
- blob:e6dcc8718bceb9dc4b50a6229fbb9ea900964ef8  inbox/texte_en.py
- fp:b0f1c39c90d40963ee8cb0c2fa44e953e59d4a5b344aa4a90eb2574e0e5420ec  inbox/dienst.py
- fp:3b0d6494606d89da2018c609c55e4f7d569b85cc749596630eb1be400b60d0ed  inbox/oberflaeche/app.js
- fp:dc867ff24799c622e2ade2b5433e4bf6f384249a1c1087f53da9566352816a1d  inbox/speicher.py
- fp:5f5ba34fa69027ea56b6e9533efddd488972c8977d252d5a10d56505e98de0fa  inbox/texte_de.py
- fp:1cd90b5b87aac987e8d778f91c2c6602c549166533e603f3d5dff1146a23af4d  inbox/texte_en.py

## Geprüfte Dateien

- sha256:929ab968da904837ff7a01c56670e9489c6f8a02e690ae231411464f85012252  inbox/dienst.py
- sha256:70f015773c381853f180e7d0037e31c249e42985f1b23b1e9400bf67a575c52f  inbox/oberflaeche/app.js
- sha256:5c946c36eac0cc1d714b2b5a0f92ec156651d2b6c03683e21c7ba7e3bcb882c5  inbox/speicher.py
- sha256:f329c77a0f7ff92e08e447fc6bb1f0c9044549c693b87ae038db3e84309c6094  inbox/texte_de.py
- sha256:9c218e8d56f3e148a4b592facac5fbfd67564a44d5fa6266694e85954ec94b65  inbox/texte_en.py

## Prüfbasis

- base: 99a2c8410fefaf975161ebcc6a91eaeeb61dc30b
- blob:b903641858ab78ecd976531dc6b483535757fb3e  inbox/dienst.py
- blob:0b33bb0ec4cf5686304f82749367236e60891007  inbox/oberflaeche/app.js
- blob:615312bfb28dd056b4619dead6e0ab02a8d6d09e  inbox/speicher.py
- blob:92b45a29a6347cfd5a7b3ae1d32e442910430df8  inbox/texte_de.py
- blob:e6dcc8718bceb9dc4b50a6229fbb9ea900964ef8  inbox/texte_en.py
- fp:b0f1c39c90d40963ee8cb0c2fa44e953e59d4a5b344aa4a90eb2574e0e5420ec  inbox/dienst.py
- fp:3b0d6494606d89da2018c609c55e4f7d569b85cc749596630eb1be400b60d0ed  inbox/oberflaeche/app.js
- fp:dc867ff24799c622e2ade2b5433e4bf6f384249a1c1087f53da9566352816a1d  inbox/speicher.py
- fp:5f5ba34fa69027ea56b6e9533efddd488972c8977d252d5a10d56505e98de0fa  inbox/texte_de.py
- fp:1cd90b5b87aac987e8d778f91c2c6602c549166533e603f3d5dff1146a23af4d  inbox/texte_en.py
