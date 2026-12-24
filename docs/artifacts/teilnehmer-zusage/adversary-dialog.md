# Adversary Dialog — teilnehmer-zusage
Spec: docs/specs/fast/teilnehmer-zusage.md
Datum: 2026-12-24

## Checkliste
- [x] **AC-1:** PARTSTAT ACCEPTED/DECLINED/TENTATIVE/NEEDS-ACTION (auch klein) -> zugesagt/abgesagt/vielleicht/offen.
- [x] **AC-2:** ohne PARTSTAT oder anderer Wert (DELEGATED) -> zusage null, Teilnehmer sonst unverändert.
- [x] **AC-3:** gespeichert, mit termine/termin gelesen, ohne Angabe null.
- [x] **AC-4:** nur Zusage geändert -> geaendert und neue Zusage; alles gleich -> unveraendert.
- [x] **AC-5:** Einladungs-Teilnehmer bleibt mit null; liefert Kalender ihn, trägt er die Zusage.
- [x] **AC-6:** Stufenwechsel (Stufe 17, siehe Implementation Details), ungültiger Wert -> eingabe.
- [x] **AC-7:** Google responseStatus -> Zusage gespeichert und gelesen.

## Dialog

### Runde 1
**Adversary:** Eigener Prüfaufruf (Wegwerf-DB im Scratchpad, erfundene Daten) plus Volllauf der Suite.

Testlauf: gesamte Suite `python -m pytest -q`: 1694 passed, 139 skipped (Skips liegen in fremden, nicht geänderten Testdateien, 0 failed). Die drei geänderten Dateien einzeln: 140 passed, 0 skipped.

- AC-1 Beweis: Prüfaufruf mit ICS: accepted, Tentative, NEEDS-ACTION, DECLINED (kleinschreibung/gemischt, mit Leerzeichen in Anführungszeichen) -> zugesagt, vielleicht, offen, zugesagt. Code reference: inbox/kalender.py:113 (Abbildung), inbox/kalender.py:121 (strip().upper()). Test: tests/test_kalender.py:403.
- AC-2 Beweis: DELEGATED, kein PARTSTAT, leeres PARTSTAT= -> None; die Teilnehmer bleiben in der Liste (d, e, g). Code reference: inbox/kalender.py:121.
- AC-3 Beweis: termin_aufnehmen + termine/termin: alle Werte stimmen, Teilnehmer ohne Angabe None. Code reference: inbox/speicher.py:2587 (Zusage je Teilnehmer beim Lesen), inbox/speicher.py:2118.
- AC-4 Beweis: gleicher Aufruf -> unveraendert; nur Zusage von b geändert -> geaendert, neue Zusage gelesen; Rückfall auf None -> geaendert, gelesen None. Code reference: inbox/speicher.py:2130 (Vergleich mit Zusage), inbox/speicher.py:2138 (Upsert setzt zusage).
- AC-5 Beweis: Test sowie Code: Einladungs-Zeile bleibt quelle einladung mit NULL (INSERT OR IGNORE ohne Zusage), Kalender-Upsert setzt quelle kalender und zusage. Code reference: tests/test_herkunft.py:208, inbox/speicher.py:2138.
- AC-6 Beweis: Prüfaufruf: "ACCEPTED", "", "x", 1, True, Liste, Dict als Zusage -> Fehler eingabe; auch ungültiger Wert in einer doppelten Angabe -> eingabe; nicht-dict Teilnehmer -> eingabe. Direktes UPDATE mit 'x' -> CHECK constraint failed (Constraint im sqlite_master vorhanden). user_version 17 == len(SCHEMA), erneutes Öffnen idempotent (kein zweiter ALTER). Hochstufen-Test: tests/test_kalender.py:544. Code reference: inbox/speicher.py:394, inbox/speicher.py:2142.
- AC-7 Beweis: Google-Weg mappt responseStatus auf PARTSTAT (unverändert aus #106), der gemeinsame Weg speichert ihn; Test prüft Anzeige, Spalte und Änderung beim nächsten Durchgang. Code reference: inbox/google_kalender.py:45, inbox/google_kalender.py:176, tests/test_google_kalender.py:612.

Randfälle: doppelte Adresse (a accepted, dann DECLINED) -> erste Angabe gilt (zugesagt). Veranstalter-Feld ohne Zusage; steht der Veranstalter zusätzlich als ATTENDEE in der Liste, trägt diese Teilnehmer-Zeile seine Zusage (siehe F001).
**Implementierer:** (nicht beteiligt)

### Runde 2
**Adversary:** Gegenprüfung der schwächsten Annahmen aus Runde 1.
- Annahme "Lesen ordnet Zusage richtig zu": das Lesen holt Kennungen und Zusagen in zwei getrennten Abfragen und verbindet sie per zip (inbox/speicher.py:2587). Gegenprobe: 8 Teilnehmer mit je anderer Zusage, Kennungs-Reihenfolge nicht gleich Eingabe-Reihenfolge (Veranstalter-Adresse hat die kleinste Kennung): gelesene Zuordnung stimmte für alle 8. Beide Abfragen sortieren nach kn.id, (termin_id, kennung_id) ist Primärschlüssel, also eindeutig; keine Verschiebung möglich. Bestätigt.
- Annahme "Abgleich bei Rückfall auf null": Prüfaufruf C -> D: Rückfall zugesagt -> None ergibt geaendert und liest None; Weglassen des Schlüssels zusage gilt wie None. Bestätigt.
- Annahme "Einladung bleibt unberührt": _einladungen_verknuepfen nutzt INSERT OR IGNORE und überschreibt Kalender-Zusagen nicht (Test prüft eine zweite Mail). Bestätigt.
- Annahme "Migration idempotent": Datei auf Stufe 17 erneut geöffnet, kein Fehler; ältere Stufen laufen über executescript je Stufe mit user_version. Bestätigt.
- Annahme "Regression an anderen Lesern von teilnehmer": weitere Zugriffe (Suche inbox/speicher.py:416, Kontakt-Abfrage) lesen nur kennung_id; Volllauf grün. Keine Regression gefunden.
- Suche nach Rückfall der Constraint-Kette: Eingabe "ACCEPTED" (groß) wird von termin_aufnehmen abgelehnt, das ist gewollt (Werte der Spec sind klein; Großschreibung gilt nur für PARTSTAT).
**Implementierer:** (nicht beteiligt)

## Befunde
- {id: F001, severity: LOW, category: spec_violation, description: "Spec-Klarstellung nötig: 'Veranstalter bekommt keine Zusage' meint das Feld veranstalter; steht der Veranstalter zusätzlich als ATTENDEE mit PARTSTAT im Kalendertext, bekommt die Teilnehmer-Zeile seine Zusage (so liefern es echte Kalender, und es entspricht dem Teilnehmer-Verhalten vor #111, wo er als Teilnehmer ebenfalls stand). Kein Fehler, nur zu bestätigen.", evidence: "inbox/kalender.py:121; Prüfaufruf: org@a.example als ATTENDEE ACCEPTED -> zugesagt", remediation: "Spec-Satz präzisieren (Veranstalter-Feld gemeint); kein Code nötig"}


## Bestätigungen
Confirmation:
  AC: AC-1, AC-2
  Code reference: inbox/kalender.py:121
  Evidence: PARTSTAT wird getrimmt, groß geschrieben und abgebildet, sonst None.
  Status: CONFIRMED
Confirmation:
  AC: AC-3, AC-4, AC-5, AC-6
  Code reference: inbox/speicher.py:2142
  Evidence: Zusage wird geprüft (eingabe), mit Vergleich gespeichert, per CHECK (Zeile 394) abgesichert.
  Status: CONFIRMED
Confirmation:
  AC: AC-7
  Code reference: inbox/google_kalender.py:176
  Evidence: responseStatus wird auf PARTSTAT abgebildet; gemeinsamer Weg speichert.
  Status: CONFIRMED
Confirmation:
  AC: AC-1 bis AC-7
  Code reference: tests/test_kalender.py:403
  Evidence: Tests der Spec; weitere: tests/test_herkunft.py:208, tests/test_google_kalender.py:612.
  Status: CONFIRMED
Confirmation:
  AC: AC-5
  Code reference: tests/test_herkunft.py:208
  Evidence: Einladungs-Teilnehmer bleibt None, trägt Kalender-Zusage.
  Status: CONFIRMED
Confirmation:
  AC: AC-7
  Code reference: tests/test_google_kalender.py:612
  Evidence: Google-Zusagen gespeichert, gelesen, Änderung erkannt.
  Status: CONFIRMED

## Herkunft der Vorbedingungen

kein Sprachprofil konfiguriert (`precondition_origins.default_lang`)

## Verdict
VERDICT: VERIFIED
Tests: 1694 passed, 0 failed, 139 übersprungen (Skips in nicht geänderten Dateien; die drei geänderten Dateien 140 passed, 0 skipped)

## Geprüfte Dateien

- sha256:78933405ee49316d124d2b7fac29e6393cf2f4929413abc6d085fe7a473b66b5  inbox/google_kalender.py
- sha256:eac514a0735208d184980c1852fe01f6509c8e1dab95c7d411ffc2279612effa  inbox/kalender.py
- sha256:873c0d25f67ce2e3f7cb340919f406605566e19b60ef67173b4e21bf436c185b  inbox/speicher.py
- sha256:b2ba17bd31a6641c544a98e0b689c3ae8910413549e069d7ecec3873e7313af4  tests/test_google_kalender.py
- sha256:8274ff7376bc817c7e1cce1e5a893112d38f8dd1e01ece2e164f817858d9b829  tests/test_herkunft.py
- sha256:0fa4bf2afd3c2c77e6bfe7817d2f6c906b5d19edd3c66382e0cfb219cada1926  tests/test_kalender.py

## Prüfbasis

- base: 8d360abef67b18edd573bbe8ce8c0e2fa8ebdce8
- blob:3788017c8a6eeda1715c952eeefa760bb8a3010e  inbox/google_kalender.py
- blob:4ba6533b55fd6102b18bb81f37aebe156532fd1c  inbox/kalender.py
- blob:b5fcba9996106772e80f7bbf311e77f510f07b25  inbox/speicher.py
- blob:d33a8afda5ceb148fea8ba3bb2d984446128c6f4  tests/test_google_kalender.py
- blob:37823770a9af3e20126c28d29fbda1dc4e38d1b2  tests/test_herkunft.py
- blob:9a7216c431238d1fdaa61db8bda7cec3f09d9192  tests/test_kalender.py
- fp:e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855  inbox/google_kalender.py
- fp:d2f35d7ad696979e9b1e600359a088a2ef6837641f51c17320aa26e22ee8d9dd  inbox/kalender.py
- fp:5bd42ea0df04bd40bd5005d8565ed0323acc4ef485669b85b096d78281ce50c0  inbox/speicher.py
- fp:a6c01904751165cf827bab8d57e43cc8697efeae8d21cfca9ea46876b2c7a428  tests/test_google_kalender.py
- fp:c853fd5be54beb89f411e196e4bb76ec0beb038fbfc8be13f7a86a6efe8fe965  tests/test_herkunft.py
- fp:cbb9bed459dc1730a6997372fdb47e68480e0ad80f18a1036a6a0288c67b85c3  tests/test_kalender.py

## Geprüfte Dateien

- sha256:78933405ee49316d124d2b7fac29e6393cf2f4929413abc6d085fe7a473b66b5  inbox/google_kalender.py
- sha256:eac514a0735208d184980c1852fe01f6509c8e1dab95c7d411ffc2279612effa  inbox/kalender.py
- sha256:873c0d25f67ce2e3f7cb340919f406605566e19b60ef67173b4e21bf436c185b  inbox/speicher.py
- sha256:b2ba17bd31a6641c544a98e0b689c3ae8910413549e069d7ecec3873e7313af4  tests/test_google_kalender.py
- sha256:8274ff7376bc817c7e1cce1e5a893112d38f8dd1e01ece2e164f817858d9b829  tests/test_herkunft.py
- sha256:0fa4bf2afd3c2c77e6bfe7817d2f6c906b5d19edd3c66382e0cfb219cada1926  tests/test_kalender.py

## Prüfbasis

- base: 8d360abef67b18edd573bbe8ce8c0e2fa8ebdce8
- blob:3788017c8a6eeda1715c952eeefa760bb8a3010e  inbox/google_kalender.py
- blob:4ba6533b55fd6102b18bb81f37aebe156532fd1c  inbox/kalender.py
- blob:b5fcba9996106772e80f7bbf311e77f510f07b25  inbox/speicher.py
- blob:d33a8afda5ceb148fea8ba3bb2d984446128c6f4  tests/test_google_kalender.py
- blob:37823770a9af3e20126c28d29fbda1dc4e38d1b2  tests/test_herkunft.py
- blob:9a7216c431238d1fdaa61db8bda7cec3f09d9192  tests/test_kalender.py
- fp:e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855  inbox/google_kalender.py
- fp:d2f35d7ad696979e9b1e600359a088a2ef6837641f51c17320aa26e22ee8d9dd  inbox/kalender.py
- fp:5bd42ea0df04bd40bd5005d8565ed0323acc4ef485669b85b096d78281ce50c0  inbox/speicher.py
- fp:a6c01904751165cf827bab8d57e43cc8697efeae8d21cfca9ea46876b2c7a428  tests/test_google_kalender.py
- fp:c853fd5be54beb89f411e196e4bb76ec0beb038fbfc8be13f7a86a6efe8fe965  tests/test_herkunft.py
- fp:cbb9bed459dc1730a6997372fdb47e68480e0ad80f18a1036a6a0288c67b85c3  tests/test_kalender.py

## Geprüfte Dateien

- sha256:78933405ee49316d124d2b7fac29e6393cf2f4929413abc6d085fe7a473b66b5  inbox/google_kalender.py
- sha256:eac514a0735208d184980c1852fe01f6509c8e1dab95c7d411ffc2279612effa  inbox/kalender.py
- sha256:873c0d25f67ce2e3f7cb340919f406605566e19b60ef67173b4e21bf436c185b  inbox/speicher.py
- sha256:b2ba17bd31a6641c544a98e0b689c3ae8910413549e069d7ecec3873e7313af4  tests/test_google_kalender.py
- sha256:8274ff7376bc817c7e1cce1e5a893112d38f8dd1e01ece2e164f817858d9b829  tests/test_herkunft.py
- sha256:0fa4bf2afd3c2c77e6bfe7817d2f6c906b5d19edd3c66382e0cfb219cada1926  tests/test_kalender.py

## Prüfbasis

- base: 8d360abef67b18edd573bbe8ce8c0e2fa8ebdce8
- blob:3788017c8a6eeda1715c952eeefa760bb8a3010e  inbox/google_kalender.py
- blob:4ba6533b55fd6102b18bb81f37aebe156532fd1c  inbox/kalender.py
- blob:b5fcba9996106772e80f7bbf311e77f510f07b25  inbox/speicher.py
- blob:d33a8afda5ceb148fea8ba3bb2d984446128c6f4  tests/test_google_kalender.py
- blob:37823770a9af3e20126c28d29fbda1dc4e38d1b2  tests/test_herkunft.py
- blob:9a7216c431238d1fdaa61db8bda7cec3f09d9192  tests/test_kalender.py
- fp:e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855  inbox/google_kalender.py
- fp:d2f35d7ad696979e9b1e600359a088a2ef6837641f51c17320aa26e22ee8d9dd  inbox/kalender.py
- fp:5bd42ea0df04bd40bd5005d8565ed0323acc4ef485669b85b096d78281ce50c0  inbox/speicher.py
- fp:a6c01904751165cf827bab8d57e43cc8697efeae8d21cfca9ea46876b2c7a428  tests/test_google_kalender.py
- fp:c853fd5be54beb89f411e196e4bb76ec0beb038fbfc8be13f7a86a6efe8fe965  tests/test_herkunft.py
- fp:cbb9bed459dc1730a6997372fdb47e68480e0ad80f18a1036a6a0288c67b85c3  tests/test_kalender.py
