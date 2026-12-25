# Adversary Dialog — stilprofil (Nachprüfung, Stilprofil jetzt Stufe 20)
Spec: docs/specs/fast/stilprofil.md
Datum: 2026-12-25

## Checkliste
- [x] **AC-1:** Regeln je Merkmal mit Gegenfall (inbox/stil.py), unverändert, test_stil.py grün.
- [x] **AC-2:** `stil(person)` gilt = allgemein/person, unverändert, test_stil.py grün.
- [x] **AC-3:** `stil_aendern` gilt sofort, Herkunft geaendert, wird von `stil_ermitteln` nicht überschrieben; ungültige Werte und wer != ich abgelehnt.
- [x] **AC-4:** `stil_zuruecksetzen` stellt den ermittelten Wert wieder her, unverändert, test_stil.py grün.
- [x] **AC-5:** Nicht für Claude: Konnektor liefert kein Profil, Web schon; Konten Nicht für Claude fließen nicht in das allgemeine Profil für Claude ein.
- [x] **AC-6:** Web liest und ändert, Konnektor nur lesen, unverändert, test_stil.py grün.
- [x] **AC-7:** `stil_messen` liefert Treffer, Versuche, Quote ohne Inhalte, unverändert, test_stil.py grün.
- [x] **AC-8:** Nur erfundene Daten; Tests dieser Nachprüfung (Skript im Scratchpad) mit erfundenen Daten.
- [x] **AC-9:** abgetrennt nach #133 (Messung auf der Instanz); kein Codeumfang von #118, nicht geprüft.

## Dialog

### Runde 1 (Migration und frische Datenbank, Stufe 20)
**Adversary:** Angriffe: (a) Datenbank Stufe für Stufe aus SCHEMA[:N] gebaut, N = 13 bis 19, mit erfundenen Zeilen in persoenliche_absender (ab 14), aufgaben.weg (ab 15), ausgang (ab 16, ab 18 mit ergebnis gesendet und ablage abgelegt), teilnehmer.zusage = 'zugesagt' (ab 17), dann zwei Starts mit `Speicher`; zwischen den Starts eine Zeile über stil_aendern. (b) frische Datenbank, Datei und :memory:, zweiter Start. (c) Trigger von ausgang (Stufe 19, #143) gegen die neue Tabelle: DELETE und INSERT OR REPLACE auf ausgang nach der Migration. (d) len(SCHEMA) == 20.
**Implementierer:** Ergebnis des eigenen Laufs (Skript mig18.py im Scratchpad, keine Quelldateien geändert): Stufe 13, 14, 15, 16, 17, 18, 19 jeweils OK. user_version nach dem ersten Start 20, stilprofile leer, nach dem zweiten Start genau die eine geschriebene Zeile (idempotent). Altdaten unverändert: aufgaben.weg (bei Stufe 13/14 Vorgabe 'web'), persoenliche_absender, teilnehmer.zusage 'zugesagt', ausgang (ab Stufe 18 mit ablage 'abgelegt' erhalten; aus Stufe 16/17 stammende Zeilen tragen 'keine' wie von Stufe 18 vorgesehen). Frische Datenbank: user_version 20, stilprofile 0, ausgang 0; Datei beim zweiten Start weiter 20 und 0. DELETE und INSERT OR REPLACE auf ausgang werden weiter mit 'ausgang_unveraenderlich' abgewiesen. stilprofile hat keinen Trigger (nur Unique-Index stilprofile_eins), also kein Konflikt.

### Runde 2 (AC-3, AC-5, alte Stufen)
**Adversary:** Nachgehakt: AC-3 und AC-5 mit dem neuen Stand, und ob eine alte Stufe verändert wurde; Stufennummer gegen origin/main.
**Implementierer:** tests/test_stil.py: 39 passed (AC-3: stil_aendern speicher.py:2007 schreibt nur aenderung/geaendert, stil_ermitteln:1936 fasst diese Spalten nicht an; AC-5: Konnektor stil_lesen konnektor.py:229 nutzt stil(..., fuer_claude=True)). Stufen 18 (#124) und 19 (#143) stammen von main, Stufe 20 (Stilprofil) ist angehängt (speicher.py:437); die Nummernkollision aus dem Hinweis der vorigen Fassung ist damit behoben. Kein Befund.

## Herkunft der Vorbedingungen

kein Sprachprofil konfiguriert (`precondition_origins.default_lang`)

## Confirmations
Confirmation:
  AC: Migration 13-19 nach 20, frische Datenbank, zweiter Start
  Code reference: inbox/speicher.py:437
  Evidence: Stufe 18 legt nur Tabelle stilprofile und Unique-Index stilprofile_eins an, keinen Trigger; Skriptlauf Stufen 13..17 mit zwei Starts, Altdaten erhalten, user_version 20, frisch 20 mit leerer Tabelle, ausgang-Trigger wirksam.
  Status: CONFIRMED
Confirmation:
  AC: AC-3
  Code reference: inbox/speicher.py:2007
  Evidence: stil_aendern schreibt nur aenderung/geaendert, stil_ermitteln (1936) überschreibt sie nicht; test_stil.py 39 passed.
  Status: CONFIRMED
Confirmation:
  AC: AC-5
  Code reference: inbox/konnektor.py:229
  Evidence: stil_lesen liest über die fuer_claude-Sicht; Tests zu Person und Konto Nicht für Claude grün.
  Status: CONFIRMED
Confirmation:
  AC: AC-6
  Code reference: inbox/dienst.py:474
  Evidence: Web-Schnittstelle stil liest und ändert; Konnektor hat nur stil_lesen; test_stil.py grün.
  Status: CONFIRMED
Confirmation:
  AC: AC-1
  Code reference: inbox/stil.py:11
  Evidence: reine Regeln, Merkmale unverändert, test_stil.py grün.
  Status: CONFIRMED
Confirmation:
  AC: AC-1
  Code reference: inbox/texte_de.py:1
  Evidence: Texte unverändert, test_stil.py grün.
  Status: CONFIRMED
Confirmation:
  AC: AC-1
  Code reference: inbox/texte_en.py:1
  Evidence: Texte unverändert, test_stil.py grün.
  Status: CONFIRMED

## Verdict
VERDICT: VERIFIED (Migration 13 bis 19 auf 20 mit Datenerhalt inkl. ausgang.ablage und teilnehmer.zusage, frische DB 20, zweiter Start idempotent, kein Trigger-Konflikt; AC-3 und AC-5 bestätigt, test_stil.py 39 passed; Gesamtlauf nicht neu gestartet)

## Geprüfte Dateien

- sha256:1ca9fc011f5197387a2e0897697c3a585b2e39e7c0b14c14b73e4ee0c64da505  inbox/dienst.py
- sha256:7702655b9bdaa233f8853fa864d0b36dca3b24994f43dd58f2a3214a5062be25  inbox/konnektor.py
- sha256:0bd2304ef093ff972b2909e43a9e61363c5bfd6fa84d06cc71e357d17aea1acf  inbox/speicher.py
- sha256:b34167a096263db662cf977dfa563ebd2b6c56d7f878b10e9ca99775072f7043  inbox/stil.py
- sha256:03f800cd3fb8c00ff55cea1a5c9d8520f071aae2fe6bb992accf619033d6ea1c  inbox/texte_de.py
- sha256:36a4f08ff93b283d2f4af315fbfff9980f5edba041a13cb7c04cbff1be36e618  inbox/texte_en.py

## Prüfbasis

- base: e88d825499efbf62ae264cb2e04eeb0cbe9c0564
- blob:bdd95eb6f05a4952af37ac1eceb5fc31320eb5b3  inbox/dienst.py
- blob:f43cfa5ce43321f591963a1e02f1026af938cf6f  inbox/konnektor.py
- blob:cb427b29727a8be55a3fb160dd6feb374c634063  inbox/speicher.py
- blob:c55076fb3fdf711a726afc1416f05f857ad58394  inbox/stil.py
- blob:a71031b33af5885f9e33c5c46c595506ee4a0439  inbox/texte_de.py
- blob:17851927043fa266f5d2115c40c30ff156772ca9  inbox/texte_en.py
- fp:8d98c66f7afb097efb2cb206b4cfc24e87514de865a13ff310de3189e22d8ad7  inbox/dienst.py
- fp:690a67ad392e7be2d01e09f17646bf0121a51bb35a79e37ec441a1bf7de417a9  inbox/konnektor.py
- fp:4a145c5a713cbbe414532d0bfee6bc27bb4aa7bafcb671ff3c3e1ae761f04404  inbox/speicher.py
- fp:01017a18d847f0b69d3b5f6e4539522b6a1506a84efe8d1ab9f4546d63077d9d  inbox/stil.py
- fp:d8d24aa33633a9e2ad7d0433d91ee9aeb0c0e5d468862e0329f3c4c839b9993f  inbox/texte_de.py
- fp:63754d4a408b288b8638a9b89ee7415046137f1aeff9b95c912b7cd579294c49  inbox/texte_en.py
