# Adversary Dialog — beeper-probe-einrichtung
Spec: docs/specs/fast/beeper-probe-einrichtung.md
Datum: 2026-12-25 07:51

## Checkliste
- [x] **AC-1:** GIVEN Signal und WhatsApp sind verbunden / WHEN die Einrichtung läuft / THEN wird kein Netz gekoppelt, die Probe startet und der Zustand nennt beide Netze.
- [x] **AC-2:** GIVEN die Anmeldung bestand schon und ein Netz verbindet sich erst einige Sekunden nach dem Start / WHEN die Einrichtung läuft / THEN wartet sie und koppelt nicht neu.
- [x] **AC-3:** GIVEN nur Signal ist verbunden und der Platz für WhatsApp ist frei / WHEN die Einrichtung läuft / THEN wird Signal übersprungen und nur WhatsApp gekoppelt.
- [x] **AC-4:** GIVEN der Platz eines Netzes ist belegt und es verbindet sich nicht / WHEN die Einrichtung läuft / THEN erscheint der eigene Hinweis, es wird nicht gekoppelt, Beeper ist aus und das Protokoll nennt `<netz>-belegt`.
- [x] **AC-5:** GIVEN `accounts add` endet mit Fehler, das Netz ist danach aber verbunden / WHEN die Einrichtung urteilt / THEN gilt die Kopplung als gelungen und es gibt keinen weiteren Versuch.
- [x] **AC-6:** GIVEN ein Netz hat eine verbundene und eine abgeschaltete Kennung, in beliebiger Reihenfolge / WHEN der Wächter läuft / THEN hält er nicht an und führt das Netz als verbunden.
- [x] **AC-7:** GIVEN alle Kennungen eines Netzes sind abgeschaltet, oder eine nicht abgeschaltete verlangt ein Neuverbinden, oder eine beliebige trägt einen Warntext / WHEN der Wächter läuft / THEN hält er an.
- [x] **AC-8:** GIVEN ein Netz mit zwei Kennungen / WHEN gemessen wird / THEN nennt die Messung den zusammengefassten Zustand und bestimmt den Rückblick über die aktive Kennung.
- [x] **AC-9:** GIVEN das Messprogramm läuft durch Messung und Wächter / WHEN es Beeper anfragt / THEN kommen dort nur Anfragen von der festen Leseliste an.
- [x] **AC-9b:** GIVEN jemand ruft im Messprogramm Senden, Gelesen-Markieren oder eine andere nicht gelistete Anfrage auf / WHEN sie gestellt werden soll / THEN wird sie abgewiesen und erreicht den Dienst nie.
- [x] **AC-10:** GIVEN ein bestehendes Konto meldet beim Start `initializing` oder `needs-first-sync` / WHEN die Geräteprüfung läuft / THEN erscheint keine Aufforderung, ein anderes Gerät zu bestätigen.
- [x] **AC-11:** GIVEN der Betreiber bricht ab oder ein Schritt scheitert / WHEN die Einrichtung endet / THEN sind Beeper-Dienst und beide Zeitgeber ausgeschaltet.
- [x] **AC-12:** GIVEN die Dateien unter `betrieb/beeper-probe/` / WHEN sie geprüft werden / THEN enthalten sie keine Benutzernamen, Heimatpfade oder Adressen der Instanz.
- [x] **AC-13:** GIVEN die Anmeldung bestand schon und Beeper lehnt den gespeicherten Zugang ab / WHEN die Einrichtung läuft / THEN endet sie mit dem Schritt `zugang-abgelehnt`, koppelt nichts und schaltet Beeper aus.

## Dialog

### Runde 1
**Adversary:** Jeden AC einzeln belegt.

Confirmation:
  AC: AC-1
  Code reference: betrieb/beeper-probe/beeper-probe:516
  Evidence: verbundene Netze werden nicht gekoppelt; Tests zum AC grün
  Status: CONFIRMED

Confirmation:
  AC: AC-2
  Code reference: betrieb/beeper-probe/beeper-probe:374
  Code reference: betrieb/beeper-probe/beeper-probe:18
  Evidence: Warten bis 60 s bei bestehender Anmeldung; Tests zum AC grün
  Status: CONFIRMED

Confirmation:
  AC: AC-3
  Code reference: betrieb/beeper-probe/beeper-probe:520
  Evidence: nur das freie Netz wird gekoppelt; Tests zum AC grün
  Status: CONFIRMED

Confirmation:
  AC: AC-4
  Code reference: betrieb/beeper-probe/beeper-probe:512
  Code reference: betrieb/beeper-probe/beeper-probe:137
  Evidence: belegter Platz: Hinweis, Beeper aus, netz-belegt; Tests zum AC grün
  Status: CONFIRMED

Confirmation:
  AC: AC-5
  Code reference: betrieb/beeper-probe/beeper-probe:416
  Evidence: nach Fehler zählt der Zustand; Tests zum AC grün
  Status: CONFIRMED

Confirmation:
  AC: AC-6
  Code reference: betrieb/beeper-probe/probe.py:129
  Evidence: abgeschaltete zweite Kennung zählt nicht; Tests zum AC grün
  Status: CONFIRMED

Confirmation:
  AC: AC-7
  Code reference: betrieb/beeper-probe/probe.py:348
  Code reference: betrieb/beeper-probe/probe.py:129
  Evidence: Warntext und Status halten an; Tests zum AC grün
  Status: CONFIRMED

Confirmation:
  AC: AC-8
  Code reference: betrieb/beeper-probe/probe.py:200
  Code reference: betrieb/beeper-probe/probe.py:129
  Evidence: Rückblick über die zählenden Kennungen; Tests zum AC grün
  Status: CONFIRMED

Confirmation:
  AC: AC-9
  Code reference: betrieb/beeper-probe/probe.py:61
  Evidence: einziger Weg zu Beeper im Messprogramm; Tests zum AC grün
  Status: CONFIRMED

Confirmation:
  AC: AC-9b
  Code reference: betrieb/beeper-probe/probe.py:53
  Evidence: Leseliste vor dem Senden; Tests zum AC grün
  Status: CONFIRMED

Confirmation:
  AC: AC-10
  Code reference: betrieb/beeper-probe/beeper-probe:322
  Evidence: Abgleich wird abgewartet; Tests zum AC grün
  Status: CONFIRMED

Confirmation:
  AC: AC-11
  Code reference: betrieb/beeper-probe/beeper-probe:90
  Evidence: Ausschalten auf jedem Abbruchweg; Tests zum AC grün
  Status: CONFIRMED

Confirmation:
  AC: AC-12
  Code reference: betrieb/beeper-probe/probe.py:294
  Code reference: betrieb/beeper-probe/beeper-probe:11
  Evidence: Angaben nur aus den Einstellungen; Tests zum AC grün
  Status: CONFIRMED

Confirmation:
  AC: AC-13
  Code reference: betrieb/beeper-probe/beeper-probe:345
  Evidence: abgelehnter Zugang beendet vor dem Koppeln; Tests zum AC grün
  Status: CONFIRMED
**Implementierer:** nicht befragt (unabhängige Prüfung)

### Runde 2
**Adversary:** Befunde nachgestellt, Änderungen angegriffen, Mutationen.

Finding:
  ID: F001
  Severity: MEDIUM
  Category: edge_case
  Code reference: betrieb/beeper-probe/probe.py:208
  Description: Chat-Kennung mit Schrägstrich brach die ganze Messung ab
  Erledigung: behoben: wird übersprungen und gezählt, Rückblick vorhanden (nachgestellt)

Finding:
  ID: F002
  Severity: MEDIUM
  Category: edge_case
  Code reference: betrieb/beeper-probe/beeper-probe:527
  Description: Netz konnte vor dem Start abfallen und blieb unbemerkt
  Erledigung: behoben: letzter Blick und erwartete Netze im Wächter (nachgestellt)

Finding:
  ID: F003
  Severity: LOW
  Category: spec_violation
  Code reference: betrieb/beeper-probe/beeper-probe:518
  Description: Warntext nach gelungener Kopplung wurde nicht geprüft
  Erledigung: behoben: Zwischenblick und letzter Blick halten an (nachgestellt)

Finding:
  ID: F004
  Severity: MEDIUM
  Category: edge_case
  Code reference: betrieb/beeper-probe/probe.py:359
  Description: Ohne lesbare Konten keine Suche in den Protokollen
  Erledigung: behoben: Suche läuft auch dann (nachgestellt)

Finding:
  ID: F005
  Severity: LOW
  Category: anti_pattern
  Code reference: betrieb/beeper-probe/beeper-probe:18
  Description: Vorgaben von 60 s ohne Test
  Erledigung: behoben: Mutationen der Vorgaben werden erkannt

Finding:
  ID: F006
  Severity: LOW
  Category: anti_pattern
  Code reference: betrieb/beeper-probe/probe.py:316
  Description: Echter Halte-Aufruf des Wächters ohne Test
  Erledigung: behoben: Test mit ersetzten Programmen, Mutation erkannt

Finding:
  ID: F007
  Severity: LOW
  Category: edge_case
  Code reference: betrieb/beeper-probe/probe.py:265
  Description: Gescheiterter Rückblick wurde 20 h nicht wiederholt
  Erledigung: behoben: nächste Messung holt ihn nach (nachgestellt)

Finding:
  ID: F008
  Severity: LOW
  Category: edge_case
  Code reference: betrieb/beeper-probe/probe.py:370
  Description: Unvollständige waechter.json führte bei jedem Lauf zu KeyError
  Erledigung: behoben: fehlende Felder werden ergänzt (nachgestellt)

Finding:
  ID: F009
  Severity: LOW
  Category: spec_violation
  Code reference: betrieb/beeper-probe/probe.py:345
  Description: Wechsel von verbindet zu getrennt beginnt die Dreierfolge neu
  Erledigung: gewollt: steht jetzt in der Klarstellung Erwartete Netze im Wächter der Spec

Finding:
  ID: F010
  Severity: LOW
  Category: anti_pattern
  Code reference: betrieb/beeper-probe/probe.py:345
  Description: Rücksetzen des Zählers getrennt ohne Test
  Erledigung: behoben: neuer Testfall, Mutation N12 wird erkannt
**Implementierer:** Befunde behoben, F009 als gewollt in die Spec aufgenommen.

### Runde 3
**Adversary:** Schlussprüfung von F007, F008, F010: drei Nachstellungen, Mess- und Wächtertests (113 bestanden), Mutation N12 erkannt. Keine neuen Befunde.
**Implementierer:** nicht befragt

## Herkunft der Vorbedingungen

kein Sprachprofil konfiguriert (`precondition_origins.default_lang`)

## Verdict

Alle 14 Punkte belegt, F001 bis F008 und F010 behoben, F009 gewollt.
Letzter Lauf: 113 Mess- und Wächtertests bestanden, 0 fehlgeschlagen, 0 übersprungen; voller Lauf in der Runde davor 221 bestanden.

VERDICT: VERIFIED

## Geprüfte Dateien

- sha256:bc62941d0fc5732305cd3b062e41b3e94f5248d2ff43f97a63956d321ed1c544  betrieb/beeper-probe/beeper-probe
- sha256:135005cabba0fd74e595bd38a4455afb6d306957de711ea29b4c8ae6e418652c  betrieb/beeper-probe/probe.py

## Prüfbasis

- base: 57d0e3c739a485dbf299f142de8c4cfbc066bcda
- blob:d1a0de496a1775a9c458f2ef18b5e3119dc8845c  betrieb/beeper-probe/beeper-probe
- blob:9dd30be8e355ed93f40015ebb8fe48637d8b5d2f  betrieb/beeper-probe/probe.py
- fp:9cba1da149cb1506aca86550bf8c98fe310454e3625f0f3995597106e9132834  betrieb/beeper-probe/beeper-probe
- fp:25c09cc9bc88ab3f9f55340e9d145e7205a24b9998a7b434bde099c9ded07266  betrieb/beeper-probe/probe.py

## Geprüfte Dateien

- sha256:bc62941d0fc5732305cd3b062e41b3e94f5248d2ff43f97a63956d321ed1c544  betrieb/beeper-probe/beeper-probe
- sha256:135005cabba0fd74e595bd38a4455afb6d306957de711ea29b4c8ae6e418652c  betrieb/beeper-probe/probe.py

## Prüfbasis

- base: 57d0e3c739a485dbf299f142de8c4cfbc066bcda
- blob:d1a0de496a1775a9c458f2ef18b5e3119dc8845c  betrieb/beeper-probe/beeper-probe
- blob:9dd30be8e355ed93f40015ebb8fe48637d8b5d2f  betrieb/beeper-probe/probe.py
- fp:9cba1da149cb1506aca86550bf8c98fe310454e3625f0f3995597106e9132834  betrieb/beeper-probe/beeper-probe
- fp:25c09cc9bc88ab3f9f55340e9d145e7205a24b9998a7b434bde099c9ded07266  betrieb/beeper-probe/probe.py
