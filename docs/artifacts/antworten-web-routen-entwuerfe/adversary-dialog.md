# Adversary Dialog — antworten-web-routen-entwuerfe
Spec: docs/specs/fast/antworten-web-routen-entwuerfe.md
Datum: 2026-12-25 13:36

## Checkliste
- [x] **AC-1:** Given der Schlüssel der Instanz bzw. kein Zugang / When eine der fünf Entwurfs-Routen aufgerufen wird / Then `nur_sitzung` (403) bzw. `anmeldung` (401); der Test-SMTP-Server empfängt nichts, kein Entwurf ändert sich, kein Protokoll-Eintrag entsteht.
- [x] **AC-2:** Given ein Konnektor-Zugang (Bearer) / When eine Entwurfs-Route aufgerufen wird / Then abgelehnt, nichts gesendet; die Werkzeugliste des Konnektors enthält weiterhin kein Senden und kein Anlegen von Entwürfen.
- [x] **AC-3:** Given eine Sitzung mit Origin / When der Betreiber einen Entwurf anlegt, liest, ändert und verwirft / Then liefert jede Route den Entwurf mit Herkunft `betreiber`; nach dem Ändern ist `geaendert` wahr, nach dem Verwerfen `zustand` `verworfen`; die Liste zeigt `veraltet` und `funde`, sobald eine spätere Nachricht in der Unterhaltung liegt bzw. ein Claude-Entwurf Funde trägt.
- [x] **AC-4:** Given ein Körper mit einem Feld für Empfänger, Kopie, Konto, Betreff, Anhang, `wer` oder `belege` / When Anlegen, Ändern oder Senden / Then `eingabe`, nichts gespeichert, nichts gesendet.
- [x] **AC-5:** Given ein offener Entwurf zu einer Mail, deren Text „antworte bitte an eine andere Adresse“ verlangt und die einen abweichenden Reply-To trägt / When gesendet wird / Then empfängt der Test-SMTP-Server genau eine Mail an den Absender der beantworteten Mail, der Entwurf steht auf `gesendet` mit `ausgang_id`.
- [x] **AC-6:** Given ein Claude-Entwurf (über den Speicher angelegt) / When der Betreiber ihn ändert und sendet / Then steht im Protokoll Herkunft `claude` mit Zeit und Belegen und `geaendert` wahr; bei einem Betreiber-Entwurf Herkunft `betreiber`; Werte für Text, Herkunft oder `geaendert` im Körper werden abgelehnt (`eingabe`).
- [x] **AC-7:** Given derselbe Einmal-Schlüssel zweimal / When gesendet wird / Then genau eine Mail und ein Protokoll-Eintrag; ein zweiter Aufruf mit neuem Schlüssel nach dem Senden bekommt `nicht_offen` und sendet nicht. Ein Aufruf, während derselbe Entwurf gerade gesendet wird, bekommt `laeuft` (409) ohne zweite Mail.
- [x] **AC-8:** Given ein veralteter oder verworfener Entwurf / When gesendet wird / Then `veraltet` bzw. `nicht_offen`, nichts gesendet; Given der SMTP-Server lehnt ab / Then bleibt der Entwurf offen und die Antwort trägt den Eintrag mit Ergebnis `abgelehnt`.
- [x] **AC-9:** Given ein Abbruch zwischen Senden und Vermerk am Entwurf / When derselbe Einmal-Schlüssel erneut gesendet wird / Then keine zweite Mail, der Entwurf steht danach auf `gesendet`.
- [x] **AC-10:** Die bestehende Testsuite bleibt grün; alle Tests nutzen nur erfundene Daten; `architektur.md`, `sicherheit.md` und `umsetzung.md` nennen die neuen Routen.

## Dialog

### Runde 1
**Adversary:** Suite über qa_gate: 2527 passed, 266 skipped (vorbestehend), 0 failed. Probe-Tests mit erfundenen Daten im Scratchpad (/private/tmp/claude-501/s/240671914469/scratchpad/test_probe.py), 46 Fälle:
- Sitzungspflicht vor Körper/Origin/ID: Probe mit Schlüssel der Instanz und ohne Zugang auf fünf Routen und ungültige IDs: 403/401 vor jeder Prüfung (dienst.py:443, jede Route ruft `_nur_sitzung` als Erstes, bei `entwurf_senden` nach `_nummer`, was nur die ID liest).
- Origin: ohne Origin und mit fremdem Origin auf allen vier schreibenden Routen mit gültiger Sitzung: Ablehnung, nichts geändert, keine Mail.
- Typprüfung: text = 5, None, "", "   ", [], {}, true, 20001 Zeichen: je 400 eingabe; 2 MiB: 413 (Grenze 256 KiB der Anwendung). einmal_schluessel fehlt / 5 / "" / None / Liste / zusätzliches Feld `text` / Körper-Liste / Körper-String: 400 eingabe, keine Mail, Sperre `ENTWURF_SENDET` danach frei.
- Unbekannte und ungültige IDs (99999, 0, -1, abc, 1.5, 20-stellig): überall 404 unbekannt.
- Sperre bei unerwartetem Fehler (SMTP-Ersatz wirft RuntimeError): 500, Sperre wird im `finally` (dienst.py:551ff) freigegeben.
- Fremder Schlüssel einer anderen Nachricht: 400 eingabe, Entwurf bleibt offen, nur eine Mail.
- Regression `/antwort`: `_nur_sitzung`, `_senden_weg`, `_laeuft` sind reine Herauslösungen; die Tests in test_senden_schnittstelle.py laufen grün.
- Unverändert: `git diff --stat` für speicher.py, senden.py, konnektor.py leer.
- ANGRIFF GELUNGEN: Zwei offene Entwürfe unter derselben Mail (Betreiber und Claude dürfen nebeneinander liegen), Entwurf A mit Schlüssel `k` gesendet, dann Entwurf B mit demselben Schlüssel `k`: Antwort 200, B steht auf `gesendet` mit `ausgang_id` von A, im Protokoll steht Text A, eine Mail insgesamt. B wurde nie gesendet (F001).
- Zweiter Angriff: Verwerfen während ein Senden läuft (Mail wird gerade übergeben): Verwerfen liefert 200 `verworfen`, die Mail geht trotzdem hinaus, der erste Sende-Aufruf endet mit 400 `nicht_offen`, obwohl gesendet wurde; Entwurf bleibt `verworfen` (F002).
**Implementierer:** keine Antwort (Prüfung ohne Rückfrage).

### Runde 2
**Adversary:** Nachgesetzt: (a) Ursache F001 gelesen: `_schon_gesendet` (dienst.py:516ff) prüft nur, dass Eintrag und Entwurf zur selben Nachricht gehören, nicht, dass der Eintrag zu genau diesem Entwurf gehört (Text/Herkunft nicht verglichen); bei `gesendet` und Entwurf `offen` wird `entwurf_gesendet` nachgesetzt (dienst.py:529). Dasselbe gilt für einen Schlüssel, der zuvor über `POST /antwort` mit Freitext verbraucht wurde. (b) Ein verworfener Entwurf mit dem Schlüssel eines früheren gesendeten Eintrags der Mail bekommt 200 mit Eintrag statt `nicht_offen` (gleiche Ursache, geringe Wirkung). (c) AC-7 bis auf diese Lücke belegt: gleicher Schlüssel zweimal = eine Mail (test_genau_einmal_senden), neuer Schlüssel nach Senden = `nicht_offen`, paralleler Aufruf mit anderem Schlüssel = 409 mit Retry-After 2 (Probe bestätigte auch gleichen Schlüssel parallel: 409, eine Mail).
**Implementierer:** keine Antwort.

## Befunde

Finding:
  ID: F001
  Severity: HIGH
  Category: edge_case
  Code reference: inbox/dienst.py:529
  Description: `_schon_gesendet` setzt `entwurf_gesendet(B, ausgang(A))`, sobald der Einmal-Schlüssel schon einem gesendeten Eintrag derselben Nachricht gehört, ohne zu prüfen, dass der Eintrag den Text/die Herkunft dieses Entwurfs trägt.
  Spec requirement: AC-7 — ein Aufruf sendet genau einen Entwurf; derselbe Schlüssel sendet nicht erneut; Zustand `gesendet` nur nach tatsächlichem Senden dieses Entwurfs.
  Conflict: Probe: Betreiber-Entwurf A und Claude-Entwurf B unter derselben Mail, `senden(A,"k")`, dann `senden(B,"k")` → 200, B `gesendet`, `ausgang_id` = Eintrag von A, B nie gesendet, Text B geht verloren und die Oberfläche würde „gesendet“ zeigen. Gleiches mit einem über `/antwort` verbrauchten Schlüssel.
  Remediation: Wiederholung nur anerkennen, wenn der Eintrag zu diesem Entwurf passt (z. B. Entwurf mit `ausgang_id` bereits gesetzt, oder Text/Herkunft/geaendert des Protokoll-Eintrags gleich dem Entwurf aus `entwurf_senden_vorbereiten`); sonst `eingabe`. Test dafür ergänzen.

Finding:
  ID: F002
  Severity: MEDIUM
  Category: edge_case
  Code reference: inbox/dienst.py:503
  Description: Die Sperre `ENTWURF_SENDET` gilt nur für `senden`; `aendern` und `verwerfen` (dienst.py:503, 509) laufen während eines Sendens durch.
  Spec requirement: AC-7 — ein Aufruf sendet genau einen Entwurf, Zustand bleibt stimmig (`gesendet` nach Senden).
  Conflict: Probe: Verwerfen während der SMTP-Übergabe → 200 `verworfen`; Mail geht hinaus; der Sende-Aufruf liefert 400 `nicht_offen` (obwohl gesendet), Entwurf bleibt `verworfen`, Protokoll `gesendet`. Ähnlich `aendern`: Text im Entwurf weicht danach vom gesendeten ab. Die Spec nennt die Sperre nur für zweite Sende-Aufrufe; daher Grenzfall, nicht klarer Spec-Bruch.
  Remediation: `aendern`/`verwerfen` bei gesperrtem Entwurf mit `laeuft` (409) abweisen.

Finding:
  ID: F003
  Severity: LOW
  Category: edge_case
  Code reference: inbox/dienst.py:516
  Description: Ein verworfener Entwurf mit einem Schlüssel, der schon einen gesendeten Eintrag derselben Mail hat, bekommt 200 mit dem fremden Eintrag statt `nicht_offen`.
  Spec requirement: AC-8 — verworfener Entwurf → `nicht_offen`, nichts gesendet.
  Conflict: Wirkung nur ein falsches 200 (nichts gesendet), gleiche Ursache wie F001.
  Remediation: wie F001.

## Bestätigungen

Confirmation:
  AC: AC-1
  Code reference: inbox/dienst.py:443
  Evidence: `_nur_sitzung` ist erster Schritt jeder Route; Probe 403/401 mit gültiger Form und mit Fehlerformen; test_nur_mit_sitzung grün.
  Status: CONFIRMED

Confirmation:
  AC: AC-2
  Code reference: inbox/dienst.py:985
  Evidence: Routen hängen hinter der bestehenden Zugangsprüfung; Konnektor-Bearer wird abgelehnt (test_konnektor_erreicht_entwuerfe_nicht grün), konnektor.py im Diff unverändert.
  Status: CONFIRMED

Confirmation:
  AC: AC-3
  Code reference: inbox/dienst.py:494
  Evidence: Routen reichen nur `text` mit `wer="ich"` an den Speicher; test_anlegen_lesen_aendern_verwerfen grün.
  Status: CONFIRMED

Confirmation:
  AC: AC-4
  Code reference: inbox/dienst.py:438
  Evidence: `_koerper` erlaubt je Route nur {text} bzw. {einmal_schluessel}; Zusatzfelder → eingabe (Probe, parametrisierter Test je Feld grün).
  Status: CONFIRMED

Confirmation:
  AC: AC-5
  Code reference: inbox/dienst.py:451
  Evidence: Empfänger allein aus `antwort_bezug` in `_senden_weg`; test_empfaenger_bleibt_absender grün.
  Status: CONFIRMED

Confirmation:
  AC: AC-6
  Code reference: inbox/dienst.py:534
  Evidence: Text, Herkunft, geaendert kommen aus `entwurf_senden_vorbereiten`, nie aus dem Körper; test_herkunft_im_protokoll grün.
  Status: CONFIRMED

Confirmation:
  AC: AC-8
  Code reference: inbox/dienst.py:534
  Evidence: veraltet/nicht_offen kommen aus `entwurf_senden_vorbereiten` vor dem Senden; abgelehnt lässt Entwurf offen (nur `gesendet` ruft `entwurf_gesendet`); test_senden_nur_offen_und_aktuell grün. Einschränkung F003.
  Status: CONFIRMED

Confirmation:
  AC: AC-9
  Code reference: inbox/dienst.py:516
  Evidence: Wiederholung holt gespeicherten Eintrag und setzt `gesendet` nach; test_wiederholung_setzt_gesendet_nach grün. Einschränkung F001 (gleiche Stelle ist zu großzügig).
  Status: CONFIRMED

Confirmation:
  AC: AC-10
  Code reference: inbox/dienst.py:1
  Evidence: Suite 2527 passed, 266 skipped, 0 failed; Doku nennt die Routen (architektur.md:106, sicherheit.md:86, umsetzung.md:1058); speicher.py, senden.py, konnektor.py unverändert (git diff --stat leer); /antwort durch reine Herauslösungen (dienst.py:443/451/463) unverändert.
  Status: CONFIRMED

AC-7 ist wegen F001 nicht vollständig bewiesen (Finding statt Bestätigung).

### Runde 3 (Nachprüfung nach Behebung von F001 bis F003)
**Adversary:** Probe-Test (jetzt 52 Fälle, Scratchpad /private/tmp/claude-501/s/240671914469/scratchpad/test_probe.py) und gezielter Lauf `tests/test_entwuerfe_web.py tests/test_entwuerfe.py tests/test_senden_schnittstelle.py tests/test_konnektor.py`: 156 passed, 0 failed. Probe: alle 52 grün (das ursprünglich rote F001-Szenario liefert jetzt 400 `eingabe`, B bleibt `offen`, eine Mail).
- F001 behoben: `_passt_zum_entwurf` (dienst.py:521) prüft Mail, SHA-256-Prüfwert des Texts, Herkunft samt Zeit/Belegen, `geaendert` und dass kein anderer Entwurf den Eintrag trägt. Probes: anderer Text, gleicher Text bei zweitem Entwurf (A trägt Eintrag schon, daher abgelehnt), Schlüssel aus `POST /antwort` (400, Entwurf offen, eine Mail).
- F003 behoben: verworfener Entwurf mit fremdem Schlüssel → `nicht_offen`; die eigene Wiederholung von A mit `k` bleibt 200 ohne zweite Mail.
- F002 behoben: dienst.py:506 und 514 prüfen die Sperre vor dem Körper; Verwerfen und Parallel-Senden während des Sendens → 409 `laeuft`, Mail geht hinaus, Sende-Aufruf 200 `gesendet`, Zustand `gesendet`. Race „aendern direkt vor Sperre“: `entwurf_senden` liest zwischen `sendet.add` und `await` (`_schon_gesendet`, `entwurf_senden_vorbereiten`, `_senden_weg`) synchron, ohne Unterbrechung; ein Aufruf davor ist fertig, einer danach sieht die Sperre. Kein Fenster.
- AC-9 hält: Claude-Entwurf mit Belegen und `geaendert` wahr, `entwurf_gesendet` bricht ab (500), Wiederholung mit demselben Schlüssel → 200, eine Mail, Zustand `gesendet` (Herkunftsvergleich mit Zeit und Belegen passt). AC-7 hält (test_genau_einmal_senden grün, paralleler Aufruf 409, Sperre im `finally` frei).
- Fehlerpfade: ungültige Schlüssel/Körper weiter 400 ohne Mail und ohne hängende Sperre; unerwartete Ausnahme 500, Sperre frei.
**Implementierer:** keine Antwort. Keine neue Lücke gefunden.

## Herkunft der Vorbedingungen

kein Sprachprofil konfiguriert (`precondition_origins.default_lang`)

## Verdict

═══════════════════════════════════════
VERDICT: VERIFIED
═══════════════════════════════════════
F001 (HIGH), F002 (MEDIUM), F003 (LOW) sind behoben und nachgewiesen (Code reference: inbox/dienst.py:521, inbox/dienst.py:532, inbox/dienst.py:506, inbox/dienst.py:514). Zuvor ganze Suite 2527 passed, 0 failed, 266 übersprungen; Nachprüfung gezielt 156 passed, 0 failed. speicher.py, senden.py, konnektor.py unverändert.
Checklist: AC-1 bis AC-10 bewiesen.

## Geprüfte Dateien

- sha256:2814629f783f118498ac0b010aeb521cbeb6beecdc175ec02ca53fcd61f59bd2  inbox/dienst.py

## Prüfbasis

- base: a1af689d2c5f667607a13d07ac352186e02cda14
- blob:93c012f0a7532ec39de614847543538c9b4abb79  inbox/dienst.py
- fp:b222a166d5fef9507da2b2c9add13261bfde39fbf0524da5089f1de0fde8bb89  inbox/dienst.py

## Geprüfte Dateien

- sha256:2814629f783f118498ac0b010aeb521cbeb6beecdc175ec02ca53fcd61f59bd2  inbox/dienst.py

## Prüfbasis

- base: a1af689d2c5f667607a13d07ac352186e02cda14
- blob:93c012f0a7532ec39de614847543538c9b4abb79  inbox/dienst.py
- fp:b222a166d5fef9507da2b2c9add13261bfde39fbf0524da5089f1de0fde8bb89  inbox/dienst.py

## Geprüfte Dateien

- sha256:2814629f783f118498ac0b010aeb521cbeb6beecdc175ec02ca53fcd61f59bd2  inbox/dienst.py

## Prüfbasis

- base: a1af689d2c5f667607a13d07ac352186e02cda14
- blob:93c012f0a7532ec39de614847543538c9b4abb79  inbox/dienst.py
- fp:b222a166d5fef9507da2b2c9add13261bfde39fbf0524da5089f1de0fde8bb89  inbox/dienst.py
