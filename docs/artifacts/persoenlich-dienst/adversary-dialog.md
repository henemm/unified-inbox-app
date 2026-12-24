# Adversary Dialog — persoenlich-dienst
Spec: docs/specs/fast/persoenlich.md
Datum: 2026-12-24 14:45

## Checkliste
- [x] AC-1: Gewählte Gruppe erscheint in „Persönlich“, abgewählte und unentschiedene nicht; Wählen und Abwählen wirken sofort.
- [x] AC-2: Die Zahl der ausgeblendeten Unterhaltungen stimmt mit der Liste `persoenlich=False` überein, auch mit Kanal, Art, Zeitraum und „wartet“.
- [x] AC-3: Ein festgelegter Absender macht seine Unterhaltungen persönlich, auch ältere und gegen die Einstufung (Rundschreiben, automatisch); Aufheben stellt den alten Zustand her.
- [x] AC-4: Die Festlegung überlebt neue Nachrichten und erneutes Einlesen derselben Nachricht (nichts doppelt).
- [x] AC-5: Nur der Betreiber legt fest; falsche Eingaben und eigene Kennungen werden abgelehnt.
- [x] AC-6: Für Claude bleibt alles wie bisher streng (Konto ausgenommen, abgewählte Gruppe).
- [x] AC-7: Die Adressen verlangen eine Sitzung und lehnen falsche Angaben mit 400 ab.

## Dialog

### Runde 1
**Adversary:**
Tests: tests/test_persoenlich.py + tests/test_speicher.py: 72 passed, 0 failed. Eigene Proben: Kennung klein geschrieben (ANNA@X -> anna@x), Telefon 0171... -> +49171..., SQL-Text als Mail -> Fehler mailadresse, falsche Art -> kennung_art, eigene Kennung -> eigene_kennung, persoenlich=1 (int) -> eingabe, wer=claude -> nur_ich, doppeltes Festlegen idempotent. Zahl vs. Liste mit kanal, art, tage, wartet, fuer_claude: je gleich.

Finding:
  ID: F001
  Severity: LOW
  Category: edge_case
  Code reference: inbox/speicher.py:384
  Description: _PERSOENLICH ist bei Gruppe mit gruppe_ausgewaehlt NULL (unentschieden) NULL; NOT NULL ist NULL, die Zeile fehlt in persoenlich=True und persoenlich=False. _persoenlich_grund meldet dafuer null (ausgeblendet).
  Spec requirement: AC-1 — unentschiedene Gruppe ist nicht persoenlich, also ausgeblendet
  Conflict: Nur latent: Nachrichten unentschiedener Gruppen werden nicht eingelesen (aufgenommen=False, grund gruppe_nicht_ausgewaehlt), anzahl bleibt 0. Ein Altbestand oder direkte Datenaenderung mit NULL und anzahl>0 wuerde weder gezaehlt noch gelistet (Probe: False 0, True 0). Der Test nutzt nur eine Gruppe ohne Nachrichten.
  Remediation: u.gruppe_ausgewaehlt IS 1 statt = 1.

**Implementierer:**


### Runde 2
**Adversary:**
Schreibschutz: kein Werkzeug im Konnektor (grep: persoenlich nur in speicher, dienst, texte, oberflaeche/app.js, letztere unveraendert). absender_persoenlich_liste liefert fuer Claude []. Adressen: 401 ohne Sitzung, 400 bei persoenlich=2, unbekanntem Parameter, falschem Koerper (Tests test_adressen_persoenlich, test_ohne_sitzung_sind_die_adressen_gesperrt).

Confirmation:
  AC: AC-1
  Code reference: inbox/speicher.py:2220
  Evidence: Gruppe nur bei gruppe_ausgewaehlt=1 persoenlich; Test test_gruppe_waehlen_und_abwaehlen_wirkt_sofort
  Status: CONFIRMED

Confirmation:
  AC: AC-2
  Code reference: inbox/speicher.py:2302
  Evidence: ausgeblendet nutzt dieselben Filter (eingang bei wartet, gleicher SQL sonst); Probe mit 6 Filterkombinationen gleich
  Status: CONFIRMED

Confirmation:
  AC: AC-3
  Code reference: inbox/speicher.py:381
  Evidence: _FESTGELEGT geht der Einstufung vor, Aufheben loescht Zeile; Test ..._rueckwirkend, test_aufheben
  Status: CONFIRMED

Confirmation:
  AC: AC-4
  Code reference: inbox/speicher.py:355
  Evidence: Tabelle haengt an kennungen, nicht an Nachricht; Test ..._ueberlebt_neue_nachrichten
  Status: CONFIRMED

Confirmation:
  AC: AC-5
  Code reference: inbox/speicher.py:2321
  Evidence: _nur_ich, _wahr, eigen -> eigene_kennung, Kennung normalisiert
  Status: CONFIRMED

Confirmation:
  AC: AC-6
  Code reference: inbox/speicher.py:2339
  Evidence: fuer_claude: _FUER_CLAUDE bleibt angehaengt, Liste leer; Probe fuer_claude gleich
  Status: CONFIRMED

Confirmation:
  AC: AC-7
  Code reference: inbox/dienst.py:204
  Evidence: _null_eins/_angaben/_koerper lehnen mit 400 ab, Sitzung durch Router
  Status: CONFIRMED
Confirmation:
  AC: AC-7
  Code reference: inbox/dienst.py:204
  Evidence: Adressen und Router, 401/400 getestet
  Status: CONFIRMED
Confirmation:
  AC: AC-1
  Code reference: inbox/texte_de.py:1
  Evidence: Textkatalog eigene_kennung vorhanden (de)
  Status: CONFIRMED
Confirmation:
  AC: AC-5
  Code reference: inbox/texte_en.py:1
  Evidence: Textkatalog eigene_kennung vorhanden (en)
  Status: CONFIRMED

**Implementierer:**


## Herkunft der Vorbedingungen

kein Sprachprofil konfiguriert (`precondition_origins.default_lang`)

## Verdict


VERDICT: VERIFIED
F001 LOW latent, kein Bruch; Tests 72 passed, 0 failed.

## Geprüfte Dateien

- sha256:23af35aeb5260b6d535cb797a4bb99f6e6fe5114eda60cd81f501d44932344cb  inbox/dienst.py
- sha256:74959238285b3d9b1698fd64f8528e746b6a5846a162487ac4c2041ed1c20173  inbox/speicher.py
- sha256:92c54bef7d447eb622d5b1c09718fd132d8a2ab264deb24a802de0fdcd562e35  inbox/texte_de.py
- sha256:d24533689a8ae1897edb293632e0cf2a781d379c1a4a8264e578e0b25c41ad05  inbox/texte_en.py

## Prüfbasis

- base: f5a8a052fc5773ca4dfd27adc4246cddd776f66d
- blob:6b1f9d8bbde76375d37430d03cb1a1c792fcee5d  inbox/dienst.py
- blob:63252d3e3432110a8e975169b9f847e83938928f  inbox/speicher.py
- blob:430266a01dc5dec99df92a58b40bee7e9082796b  inbox/texte_de.py
- blob:bfcf4f98736f2981adb9e61273631deaf9ba57d3  inbox/texte_en.py
- fp:41bd285ade3c65d100ec66c8f0b162157e66bb8934bbc8cca03fc9aa96edec5c  inbox/dienst.py
- fp:b25c91b5ba86bb1307716e38bd432c82a862cefa53ad55c6d4c566642be5d693  inbox/speicher.py
- fp:e9216811d55569d6fc42a4c19f36eb2c238ee90b5971fa96b52ea1f6e14cc498  inbox/texte_de.py
- fp:f11c85a534be6be48e16f06841c374cac3418a99471129c9786ab1e162ba8adf  inbox/texte_en.py
