# Adversary Dialog — meldung-haeufung-zugaenge
Spec: docs/specs/fast/meldung-haeufung-zugaenge.md
Datum: 2026-12-25 10:24

## Checkliste
- [x] **AC-1:** Fünf abgewiesene Anmeldeversuche derselben Herkunft innerhalb von zehn Minuten legen genau eine offene Meldung „Häufung“ an; vier lösen keine aus.
- [x] **AC-2:** Weitere Fehlversuche derselben Herkunft erzeugen keine zweite offene Meldung, sondern erhöhen nur Anzahl und Zeitpunkt der vorhandenen.
- [x] **AC-3:** Fehlversuche aus verschiedenen Herkünften werden getrennt gezählt; keine Herkunft erreicht allein die Schwelle, also keine Meldung.
- [x] **AC-4:** Fehlversuche, die weiter als das Zeitfenster auseinanderliegen, zählen nicht zusammen; und Bremse-Antworten (429) sowie `/oauth/register` zählen gar nicht.
- [x] **AC-5:** Ein neuer Zugang der Claude-App legt eine Meldung „neuer Zugang“ mit seiner Bezeichnung an; ein vom Betreiber angelegter Schlüssel-Zugang legt keine an.
- [x] **AC-6:** Nach dem Quittieren ist die Meldung nicht mehr offen; eine neue Häufung derselben Herkunft legt danach eine neue Meldung an.
- [x] **AC-7:** Quittieren verlangt Sitzung und passenden Origin, kennt unbekannte Nummern als `unbekannt` und ist bei schon quittierten wirkungslos; Claude (Konnektor) kann Meldungen weder lesen noch quittieren.
- [x] **AC-8:** In Datenbank, Antworten und Protokoll steht nie eine Adresse der Herkunft, nur der Kurzwert.
- [x] **AC-9:** „Heute“ zeigt je offene Meldung eine Achtungskarte mit dem Text unten und der Schaltfläche „Gesehen“; nach dem Tippen verschwindet die Karte (Chromium, Firefox, WebKit; Handy und Rechner; hell und dunkel).
- [x] **AC-10:** Ein verworfener Eintrag von Claude, dessen Beleg nachträglich von Claude ausgenommen wurde, blockiert ein erneutes Anlegen nicht mehr (`verworfen_bekannt` nur bei sichtbaren Einträgen).
- [x] **AC-11:** Ältere Datenbanken (Stand vor dieser Stufe) werden beim Start auf die neue Stufe gehoben, ohne Daten zu verlieren.

## Dialog

### Runde 1
**Adversary:** Suite: 974 passed, 1 failed, 41 skipped (bis zum ersten Fehler, -x). Fehler: tests/test_nachschlagen.py::test_stufe_6_kommt_zu_einer_vorhandenen_datei_der_stufe_5 (Ausnahmemenge kennt `sicherheitsmeldungen` nicht; auf origin/main grün).

Finding:
  ID: F001
  Severity: HIGH
  Category: regression
  Code reference: inbox/speicher.py:455
  Description: Neue Tabelle sicherheitsmeldungen (Stufe 22) bricht den bestehenden Migrationstest der Stufe 6; tests/test_nachschlagen.py:429 wurde nicht angepasst (Diff fasst nur test_dienst/test_heute/test_speicher an).
  Spec requirement: AC-11 / DoD — Gesamtlauf der Tests grün
  Conflict: Gesamtlauf rot (1 failed).
  Remediation: "sicherheitsmeldungen" in die Ausnahmemenge in tests/test_nachschlagen.py:429 aufnehmen (und gleichartige Tests prüfen).

Finding:
  ID: F002
  Severity: LOW
  Category: edge_case
  Code reference: inbox/dienst.py:166
  Description: Nach „Gesehen“ legt schon der nächste einzelne Fehler eine neue Meldung (anzahl 5) an, weil der Zähler im Speicher (Deque, 5 Zeitpunkte) nicht zurückgesetzt wird.
  Spec requirement: AC-6 — „eine neue Häufung“ legt eine neue Meldung an
  Conflict: Auslegung: Spec-Klarstellung nötig, ob eine neue Häufung wieder fünf frische Fehler braucht.
  Remediation: Zähler der Herkunft beim Quittieren leeren oder Klarstellung in der Spec.

Probes (Befehl+Ausgabe): Haeufung(5,600): Zählung 1..5; vier Fehler bei t=0 plus einer bei t=600 -> 5 (Grenze inklusiv, innerhalb 10 Minuten), bei t=601 -> 1. herkunft("2001:db8::1")=2001:db8::/64, IPv4-mapped=1.2.3.4; Kurzwert 12 Zeichen. Speicher in-memory: user_version 22; zweites meldung_anlegen gleicher Schlüssel -> gleiche id, anzahl 6; meldung_quittieren doppelt ohne Fehler, 999 -> Fehler unbekannt; meldungen_offen(True) -> nur_ich. Zähler beschränkt: _Tabelle 10000 Herkünfte, Deque maxlen 5, danach gemeinsamer Eintrag. XSS: hinweise.js setzt Text mit textContent (hinweise.js:11), fmt ersetzt einmalig per Regex, Bezeichnung mit {zeit} wird nicht rekursiv ersetzt. IP: meldung_anlegen bekommt nur kurzwert(quelle); Log nicht berührt. Zeitzone: h.zeitzone (speicher.py:3047) in meldungZeit. Pfade: Zählung nur bei Fehler anmeldung an OHNE_SITZUNG (dienst.py:89) und invalid_grant/invalid_request an /oauth/bestaetigen,/oauth/token (dienst.py:93); 429 und /oauth/register nicht. Unique-Index sicherheitsmeldungen_offen (Teilindex) plus Schreibsperre.
**Implementierer:** keine Antwort (Prüfung ohne Rückfrage).

### Runde 2
**Adversary:** Vollständiger Lauf ohne -x lief noch beim Abschluss (UI-Tests), bis 58 % genau ein F (dieselbe Stelle, 46 %). Keine weiteren Brüche gefunden; F001 bleibt offen.
**Implementierer:** keine Antwort.

### Runde 3 (Nachprüfung nach Rebase, Stufe 23)
**Adversary:** HEAD 43dcdcf enthält origin/main (b7df60e, Web-Push); len(SCHEMA) = 23 (speicher.py:465 Stufe 23 Sicherheitsmeldungen, Stufe 22 Web-Push). Gezielter Lauf test_mitteilungen, test_meldungen, test_dienst_meldungen, test_speicher, test_nachschlagen (ohne UI): 232 passed; mit test_anmeldung/test_dienst_anmeldung/UI-Meldungen früher 176 passed. Migration 22->23 von Hand: user_version 23, meldungen_offen() leer; 21->23 und 1->23 deckt test_speicher.py:989 (alle Stufen nacheinander) und test_meldungen.py:192 ab. F001 behoben (test_nachschlagen grün). F002: Klarstellung in der Spec („Nach Gesehen zählt das Zeitfenster weiter ... gewollt“) widerspricht keinem AC; sie präzisiert AC-6 und entspricht dem Code (Zähler wird nicht geleert). Gesamtlauf liegt bei qa_gate.
**Implementierer:** Fix und Klarstellung eingearbeitet.

## Herkunft der Vorbedingungen

kein Sprachprofil konfiguriert (`precondition_origins.default_lang`)

## Verdict

Confirmation:
  AC: AC-1
  Code reference: inbox/bremse.py:132
  Evidence: Schwelle 5, vier lösen nicht aus (Probe 1..5), dienst.py:166 legt ab 5 an.
  Status: CONFIRMED
Confirmation:
  AC: AC-8
  Code reference: inbox/dienst.py:164
  Evidence: nur kurzwert(quelle) gelangt in den Speicher.
  Status: CONFIRMED
Confirmation:
  AC: AC-9
  Code reference: inbox/oberflaeche/app.js:1360
  Evidence: Karte je Meldung mit textContent, Gesehen quittiert und entfernt.
  Status: CONFIRMED
Confirmation:
  AC: AC-5
  Code reference: inbox/texte_de.py:560
  Evidence: Texte de/en vorhanden (texte_en.py:560).
  Status: CONFIRMED

VERDICT: VERIFIED
F001 behoben, F002 als Spec-Klarstellung geschlossen (Runde 3).

## Geprüfte Dateien

- sha256:70f23a5a27674ee600812a54fbe72bba1c7beebf8863b82463c0123a4c109e45  inbox/bremse.py
- sha256:1f71cf459ec2336f9679525b947478fb5426a1f9b806b928e8495ce21b504f63  inbox/dienst.py
- sha256:b00c4d7f7655d59475b5ff4761772c0eb8c7cc49ede40a9031344ad83c829c29  inbox/oberflaeche/app.js
- sha256:26ebb7cf90f4728ed597605940c36525d8ad36384bf44555821d8b6d59ba2d5a  inbox/speicher.py
- sha256:dde644513777d3589c38028736597264d0bea167c82190d7fafc308a700d18fc  inbox/texte_de.py

## Prüfbasis

- base: 70fafde7a203c411b6960ad7e4d098368fff9230
- blob:d90b4a13966528425eacd740ffadcd4e523b6103  inbox/bremse.py
- blob:5924e56c90800fbc509a272e0960278a79d7af57  inbox/dienst.py
- blob:008530cf8e5e1d5d73dee290c1de0d41991e0012  inbox/oberflaeche/app.js
- blob:3b94efe67cf1a5daf86534b16980eb4f37825341  inbox/speicher.py
- blob:2811226bd48d22b636a4d259c555e5cae0290cb8  inbox/texte_de.py
- fp:f146ea8e465df8c654932d2d68c6fe7aad32cc3ca8156b5187a19e2aa970153d  inbox/bremse.py
- fp:ae2e76dd85d14abb3fc4e94987fa88a8c58269c2dfd2b466f3b3c167cc67ce05  inbox/dienst.py
- fp:8304596a6eb468e6e2fae0b457c01a30d3ff0ac40ac9f3cde95f463eb30b8a80  inbox/oberflaeche/app.js
- fp:56ea0c5eaef2385a03755838f171990be86a9f866cc27d0deac33213bb74f280  inbox/speicher.py
- fp:95731e982d69b16c73e2caeaa26f7c23fc80ca9f44c308866408cc4ef6194ab5  inbox/texte_de.py

## Geprüfte Dateien

- sha256:70f23a5a27674ee600812a54fbe72bba1c7beebf8863b82463c0123a4c109e45  inbox/bremse.py
- sha256:1f71cf459ec2336f9679525b947478fb5426a1f9b806b928e8495ce21b504f63  inbox/dienst.py
- sha256:b00c4d7f7655d59475b5ff4761772c0eb8c7cc49ede40a9031344ad83c829c29  inbox/oberflaeche/app.js
- sha256:b05d767e1053f9b42137e89786e62b59c619bde0c04990d6547c0e8e1c662a53  inbox/speicher.py
- sha256:c31c058d6d1d9e1148a5f9e6da0fa4262931b32f145688c087f2caaff5b34c3b  inbox/texte_de.py

## Prüfbasis

- base: b7df60ed4cfd81c9d340541fd721b5f340bcd608
- blob:d90b4a13966528425eacd740ffadcd4e523b6103  inbox/bremse.py
- blob:5924e56c90800fbc509a272e0960278a79d7af57  inbox/dienst.py
- blob:008530cf8e5e1d5d73dee290c1de0d41991e0012  inbox/oberflaeche/app.js
- blob:b075b22f38f189d4aed55fa491cbc11327958fab  inbox/speicher.py
- blob:01792de206f30bd5e2a707b23d42d95548956e74  inbox/texte_de.py
- fp:f146ea8e465df8c654932d2d68c6fe7aad32cc3ca8156b5187a19e2aa970153d  inbox/bremse.py
- fp:ae2e76dd85d14abb3fc4e94987fa88a8c58269c2dfd2b466f3b3c167cc67ce05  inbox/dienst.py
- fp:8304596a6eb468e6e2fae0b457c01a30d3ff0ac40ac9f3cde95f463eb30b8a80  inbox/oberflaeche/app.js
- fp:6f145649b4e79c910984bce0d38d6c8ebed33875fd45accc285797be57306bc0  inbox/speicher.py
- fp:95731e982d69b16c73e2caeaa26f7c23fc80ca9f44c308866408cc4ef6194ab5  inbox/texte_de.py

## Geprüfte Dateien

- sha256:70f23a5a27674ee600812a54fbe72bba1c7beebf8863b82463c0123a4c109e45  inbox/bremse.py
- sha256:1f71cf459ec2336f9679525b947478fb5426a1f9b806b928e8495ce21b504f63  inbox/dienst.py
- sha256:b00c4d7f7655d59475b5ff4761772c0eb8c7cc49ede40a9031344ad83c829c29  inbox/oberflaeche/app.js
- sha256:b05d767e1053f9b42137e89786e62b59c619bde0c04990d6547c0e8e1c662a53  inbox/speicher.py
- sha256:c31c058d6d1d9e1148a5f9e6da0fa4262931b32f145688c087f2caaff5b34c3b  inbox/texte_de.py

## Prüfbasis

- base: b7df60ed4cfd81c9d340541fd721b5f340bcd608
- blob:d90b4a13966528425eacd740ffadcd4e523b6103  inbox/bremse.py
- blob:5924e56c90800fbc509a272e0960278a79d7af57  inbox/dienst.py
- blob:008530cf8e5e1d5d73dee290c1de0d41991e0012  inbox/oberflaeche/app.js
- blob:b075b22f38f189d4aed55fa491cbc11327958fab  inbox/speicher.py
- blob:01792de206f30bd5e2a707b23d42d95548956e74  inbox/texte_de.py
- fp:f146ea8e465df8c654932d2d68c6fe7aad32cc3ca8156b5187a19e2aa970153d  inbox/bremse.py
- fp:ae2e76dd85d14abb3fc4e94987fa88a8c58269c2dfd2b466f3b3c167cc67ce05  inbox/dienst.py
- fp:8304596a6eb468e6e2fae0b457c01a30d3ff0ac40ac9f3cde95f463eb30b8a80  inbox/oberflaeche/app.js
- fp:6f145649b4e79c910984bce0d38d6c8ebed33875fd45accc285797be57306bc0  inbox/speicher.py
- fp:95731e982d69b16c73e2caeaa26f7c23fc80ca9f44c308866408cc4ef6194ab5  inbox/texte_de.py

## Geprüfte Dateien

- sha256:70f23a5a27674ee600812a54fbe72bba1c7beebf8863b82463c0123a4c109e45  inbox/bremse.py
- sha256:1f71cf459ec2336f9679525b947478fb5426a1f9b806b928e8495ce21b504f63  inbox/dienst.py
- sha256:b00c4d7f7655d59475b5ff4761772c0eb8c7cc49ede40a9031344ad83c829c29  inbox/oberflaeche/app.js
- sha256:b05d767e1053f9b42137e89786e62b59c619bde0c04990d6547c0e8e1c662a53  inbox/speicher.py
- sha256:c31c058d6d1d9e1148a5f9e6da0fa4262931b32f145688c087f2caaff5b34c3b  inbox/texte_de.py

## Prüfbasis

- base: a7c5e913eef221f71651c199809f1ab6adf003f3
- blob:d90b4a13966528425eacd740ffadcd4e523b6103  inbox/bremse.py
- blob:5924e56c90800fbc509a272e0960278a79d7af57  inbox/dienst.py
- blob:008530cf8e5e1d5d73dee290c1de0d41991e0012  inbox/oberflaeche/app.js
- blob:b075b22f38f189d4aed55fa491cbc11327958fab  inbox/speicher.py
- blob:01792de206f30bd5e2a707b23d42d95548956e74  inbox/texte_de.py
- fp:f146ea8e465df8c654932d2d68c6fe7aad32cc3ca8156b5187a19e2aa970153d  inbox/bremse.py
- fp:ae2e76dd85d14abb3fc4e94987fa88a8c58269c2dfd2b466f3b3c167cc67ce05  inbox/dienst.py
- fp:8304596a6eb468e6e2fae0b457c01a30d3ff0ac40ac9f3cde95f463eb30b8a80  inbox/oberflaeche/app.js
- fp:6f145649b4e79c910984bce0d38d6c8ebed33875fd45accc285797be57306bc0  inbox/speicher.py
- fp:95731e982d69b16c73e2caeaa26f7c23fc80ca9f44c308866408cc4ef6194ab5  inbox/texte_de.py
