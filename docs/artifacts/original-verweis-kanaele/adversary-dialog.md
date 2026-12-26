# Adversary Dialog — original-verweis-kanaele
Spec: docs/specs/fast/original-verweis-kanaele.md
Datum: 2026-12-26 02:59

## Checkliste
- [x] **AC-1:** Given eine direkte WhatsApp-Unterhaltung mit der erfundenen Nummer +49 151 5550101 / When `original_adresse` gefragt wird / Then lautet die Adresse genau `https://wa.me/491515550101`; bei Gruppe, ohne Nummer oder mit mehr als einem Gegenüber ein leerer Text. — Beleg: Gruppe, leere Liste, zwei verschiedene Nummern
- [x] **AC-2:** Given eine direkte Signal-Unterhaltung mit der erfundenen Nummer +49 151 5550101 / When gefragt wird / Then lautet die Adresse genau `https://signal.me/#p/%2B491515550101`; ohne Nummer (etwa Nutzername) ein leerer Text. — Beleg: signal.me/#p/%2B491515550101
- [x] **AC-3:** Given eine direkte iMessage-Unterhaltung mit einer Nummer oder einer Mailadresse / When die Annahme die Zeile abbildet / Then trägt die Rohnachricht `adresse` `imessage://%2B491515550101` bzw. `imessage://anna%40beispiel.example`; bei einer Gruppe bleibt `adresse` leer. — Beleg: imessage://anna%40beispiel.example
- [x] **AC-4:** Given LinkedIn als Kanal (auch mit gültigem Profil) / When gefragt wird / Then ist die Adresse ein leerer Text, und der Abrufer setzt keine `adresse`. — Beleg: LinkedIn mit Profiladresse und Kanal
- [x] **AC-5:** Given jede gelieferte Adresse / When `originalAdresse` der Oberfläche sie prüft / Then ergibt sie ein bekanntes Schema (`https:` oder `imessage:`); der Speicher trägt sie als `letzte.adresse` in die Unterhaltungszeile (Pfeil aus #170 erscheint). — Beleg: letzte.adresse
- [x] **AC-6:** Given eine Kennung mit Sonderzeichen (`/`, `?`, `#`, Leerzeichen, `javascript:`) / When gefragt wird / Then enthält die Adresse nur prozentkodierte Zeichen oder ist leer; nie ein anderes Ziel als das genannte. — Beleg: javascript:alert(1)
- [x] **AC-7:** Given die Doku / When sie gelesen wird / Then nennt sie je Kanal, was der Pfeil öffnet (Unterhaltung, nicht einzelne Nachricht) oder warum keiner erscheint (LinkedIn), und den Befund zu Gmail. — Beleg: Gmail-Befund

## Dialog

### Runde 1
**Adversary:** Probe `regeln.original_adresse` und `annahme_imessage._abbilden` mit Randfaellen. WhatsApp: `+49 151 5550101` -> `https://wa.me/491515550101`; JID `491515550101@s.whatsapp.net` -> gleiche Adresse; Gruppe, leere Liste, zwei verschiedene Nummern, Nummer ohne `+`/mit `0151` (bleibt als Chat-Profil unveraendert), String statt Liste, `None`/`5` als Teilnehmer -> jeweils leer. Dieselbe Nummer in zwei Schreibweisen -> eine Adresse (Menge). Signal: `+491515550101` -> `https://signal.me/#p/%2B491515550101`; `anna.42`, `javascript:alert(1)`, `a/b?c#d e` -> leer. iMessage: `anna@beispiel.example` -> `imessage://anna%40beispiel.example`; `Anna+x@Beispiel.Example` -> `imessage://anna%2Bx%40beispiel.example`; Unicode `ännä@...` -> `%C3%A4nn%C3%A4%40...`; `javascript:`, `a/b?#`, 5000 Zeichen, `\r\n`-Mail -> leer. LinkedIn mit Profiladresse und Kanal `mail` -> leer. Annahme: nur `handle` -> `imessage://%2B491515550101`; nur `participants` ausgehend -> gleiche Adresse; Gruppe (style 43) mit einem Teilnehmer -> leer; Direkt mit zwei verschiedenen Kennungen -> leer; ohne Kennung -> leer. Speicher liest `adresse` mit Grenze 2000 (speicher.py:2481), die Adressen sind kuerzer; app.js:613 `ORIGINAL_SCHEMATA` enthaelt `https:` und `imessage:`; speicher.py:2743 gibt `adresse` als `letzte.adresse` aus. abruf_linkedin setzt kein Feld `adresse`. Doku: kanaele.md nennt je Kanal Ziel (Unterhaltung, nicht Nachricht), LinkedIn-Grund und Gmail-Befund. Gezielte Tests (test_regeln, test_annahme_imessage, test_eingang): 281 passed.
**Implementierer:** keine Antwort (Pruefung ohne Rueckfrage).

### Runde 2
**Adversary:** Zweiter Blick auf Schwachstellen. (a) Zeilenumbruch am Ende der Nummer wird vom Textleser abgeschnitten, kein Einschleusen. (b) Mailadresse mit `+` wird als `%2B` kodiert. (c) Lokale Schreibweise `0151 ...` bei WhatsApp/Signal ergibt keinen Pfeil: konservativ, nicht spezifiziert, kein Bruch. (d) Der in der Spec genannte Test in tests/test_eingang.py fuer AC-5 wurde nicht neu angelegt; vorhandener Test (test_eingang.py:136-139) deckt `letzte.adresse` aber schon ab. (e) Formatierung: in annahme_imessage.py fehlt ein Leerzeichen nach `vorwahl),` und die Zeile ist sehr lang (LOW). Kein Bruch gefunden.
**Implementierer:** keine Antwort.

## Herkunft der Vorbedingungen

kein Sprachprofil konfiguriert (`precondition_origins.default_lang`)

## Verdict

Confirmation:
  AC: AC-1..AC-7
  Code reference: inbox/regeln.py:201
  Evidence: Randfall-Proben und Gesamtlauf 2915 passed, 267 skipped, 0 failed
  Status: CONFIRMED

Confirmation:
  AC: AC-3
  Code reference: inbox/annahme_imessage.py:172
  Evidence: adresse je Rohnachricht, Gruppe leer
  Status: CONFIRMED

Finding:
  ID: F001
  Severity: LOW
  Category: anti_pattern
  Code reference: inbox/annahme_imessage.py:173
  Description: fehlendes Leerzeichen, sehr lange Dictionary-Zeile
  Remediation: umbrechen

Finding:
  ID: F002
  Severity: LOW
  Category: spec_violation
  Code reference: inbox/regeln.py:201
  Description: Spec-Klarstellung noetig: Test-Plan nennt neuen Test in tests/test_eingang.py fuer AC-5, es gilt der bestehende Test aus #170
  Remediation: Spec anpassen

VERDICT: VERIFIED

## Geprüfte Dateien

- sha256:56a921dbcdd56b5017540700625a641b6cc1ea11245b18acebbfd2fcaebfb0f1  inbox/annahme_imessage.py
- sha256:4a944e056dc8ffd80d43f2093b5d194eb8685782d3339bcd3c09161c73f4ab94  inbox/regeln.py

## Prüfbasis

- base: da76e6478e8d910e82da745fd8462fe0f9ed0b3b
- blob:f507a3708314615abae9eaa776ed6bc6566b25ed  inbox/annahme_imessage.py
- blob:e2bb5ebb727ee1ad92a3354de79d73af6a0bbee1  inbox/regeln.py
- fp:5b66ebc486e5745bddad21c1ab6a5636f456ec0e4fa8a6ae00d4c9aafd28d673  inbox/annahme_imessage.py
- fp:992b73cbbad16a68f8e356addca424832ca33eb552a4c996dbed50088abbec20  inbox/regeln.py
