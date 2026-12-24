# Adversary Dialog — stilprofil (Nachprüfung, Stilprofil jetzt Stufe 18)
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

### Runde 1 (Migration und frische Datenbank, Stufe 18)
**Adversary:** Angriffe: (a) Datenbank Stufe für Stufe aus SCHEMA[:N] gebaut, N = 13, 14, 15, 16, 17, mit erfundenen Zeilen in persoenliche_absender (ab 14), aufgaben.weg (ab 15), ausgang (ab 16), teilnehmer.zusage = 'zugesagt' (ab 17), dann zwei Starts mit `Speicher`; zwischen den Starts eine Zeile über stil_aendern. (b) frische Datenbank, Datei und :memory:, zweiter Start. (c) Trigger von ausgang gegen die neue Tabelle: DELETE und INSERT OR REPLACE auf ausgang nach der Migration. (d) len(SCHEMA) == 18.
**Implementierer:** Ergebnis des eigenen Laufs (Skript mig18.py im Scratchpad, keine Quelldateien geändert): Stufe 13, 14, 15, 16, 17 jeweils OK. user_version nach dem ersten Start 18, stilprofile leer (0 Zeilen), nach dem zweiten Start genau die eine geschriebene Zeile (idempotent, nichts doppelt). Alle Altdaten unverändert (bei Stufe 13/14 aufgaben.weg = 'web' als Vorgabe, teilnehmer.zusage bleibt 'zugesagt'). Frische Datenbank: user_version 18, stilprofile 0, ausgang 0; Datei beim zweiten Start weiter 18 und 0. Auf Stufe 16/17 werden DELETE und INSERT OR REPLACE auf ausgang weiter mit 'ausgang_unveraenderlich' abgewiesen. stilprofile hat keinen Trigger (nur Unique-Index stilprofile_eins), also kein Konflikt.

### Runde 2 (AC-3, AC-5, alte Stufen)
**Adversary:** Nachgehakt: AC-3 und AC-5 mit dem neuen Stand, und ob eine alte Stufe verändert wurde.
**Implementierer:** tests/test_stil.py: 39 passed (AC-3: stil_aendern in speicher.py:1922 schreibt nur aenderung/geaendert, stil_ermitteln:1851 fasst diese Spalten nicht an; AC-5: Konnektor stil_lesen konnektor.py:229 nutzt stil(..., fuer_claude=True)). Stufen 1..17 in inbox/speicher.py sind gegenüber dem Merge-Base unverändert, Stufe 18 nur angehängt (SCHEMA ab Zeile 398).
**Adversary:** Beobachtung (kein Befund am Code, Hinweis für die Hauptsitzung): der inzwischen weitergelaufene `main` (a5d7aa1) belegt bereits Stufe 18 mit #124 (Senden über die Schnittstelle, ausgang.ablage). Beim nächsten Aufsetzen auf main wird das Stilprofil Stufe 19; die Stufe 18 des Stilprofils muss dann hinter die von main angehängt werden, sonst kollidieren die Nummern. Gilt nicht für den geprüften Stand, der auf Merge-Base 092ddb2 steht.

## Herkunft der Vorbedingungen

kein Sprachprofil konfiguriert (`precondition_origins.default_lang`)

## Confirmations
Confirmation:
  AC: Migration 13-17 nach 18, frische Datenbank, zweiter Start
  Code reference: inbox/speicher.py:398
  Evidence: Stufe 18 legt nur Tabelle stilprofile und Unique-Index stilprofile_eins an, keinen Trigger; Skriptlauf Stufen 13..17 mit zwei Starts, Altdaten erhalten, user_version 18, frisch 18 mit leerer Tabelle, ausgang-Trigger wirksam.
  Status: CONFIRMED
Confirmation:
  AC: AC-3
  Code reference: inbox/speicher.py:1922
  Evidence: stil_aendern schreibt nur aenderung/geaendert, stil_ermitteln (1851) überschreibt sie nicht; test_stil.py 39 passed.
  Status: CONFIRMED
Confirmation:
  AC: AC-5
  Code reference: inbox/konnektor.py:229
  Evidence: stil_lesen liest über die fuer_claude-Sicht; Tests zu Person und Konto Nicht für Claude grün.
  Status: CONFIRMED
Confirmation:
  AC: AC-6
  Code reference: inbox/dienst.py:412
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
VERDICT: VERIFIED (Migration 13/14/15/16/17 auf 18 mit Datenerhalt, frische DB 18, zweiter Start idempotent, kein Trigger-Konflikt; AC-3 und AC-5 bestätigt, test_stil.py 39 passed; Gesamtlauf nicht neu gestartet; Hinweis: main belegt inzwischen Stufe 18 mit #124)
