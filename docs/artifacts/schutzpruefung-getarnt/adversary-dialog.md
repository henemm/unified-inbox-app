# Adversary Dialog — schutzpruefung-getarnt
Spec: docs/specs/fast/schutzpruefung-getarnt.md
Datum: 2026-12-25 14:44

## Checkliste
- [x] **AC-1:** Eine fremde Adresse mit Zeichen ohne Breite, Vollbreit-@, „[at]“ oder „(at)“ ist ein Fund der Art „adresse“; dieselbe Adresse in getarnter Schreibweise, wenn sie in einem bekannten Text steht, ist kein Fund.
- [x] **AC-2:** Ein fremder Link ohne Schema (`evil.example/login`, `www.fremd.example`, `fremd-shop.com.`) ist ein Fund der Art „link“; ein bekannter Link (auch ohne Schema und `www.`) ist keiner.
- [x] **AC-3:** Eine fremde Telefonnummer mit Punkten oder Bindestrichen (`0170.123.4567`) ist ein Fund der Art „telefon“; dieselbe Nummer anders geschrieben ist bekannt, wenn sie in einem bekannten Text steht.
- [x] **AC-4:** Eine fremde IBAN mit geschütztem Leerzeichen, in Kleinbuchstaben oder mit Bindestrichen ist genau ein Fund der Art „iban“ (nicht zusätzlich „telefon“); bekannt, wenn sie in anderer Schreibweise in einem bekannten Text steht. Eine IBAN mit falscher Prüfsumme ist kein Fund (so verlangt es F001 im Gegenfall „Konto“ + falsche IBAN in Kleinbuchstaben: kein Fund, auch nicht als Telefonnummer).
- [x] **AC-5:** „50 Euros“, „20 Dollar“, „500k EUR“ und „99,\u00ad90 €“ (mit weichem Trennzeichen) sind je ein Fund der Art „betrag“; „120,50 Euros“ ist bekannt, wenn „120,50 EUR“ in einem bekannten Text steht.
- [x] **AC-6:** Normale Sätze lösen nichts aus: „z.B.“, „bzw.“, „u.a.“, Daten wie `24.12.2026`, Uhrzeiten, Versionen („2.0“), Dateinamen (`bericht.pdf`, `plan.docx`, `foto.jpg`) und „Hallo Anna.Danke für alles.“ ergeben keinen Fund.
- [x] **AC-7:** Kyrillische oder griechische Doppelgänger in einer Adresse oder einem Link (z. B. `evіl@fremd.example` mit kyrillischem „і“) sind ein Fund; dieselbe Schreibweise einer bekannten Adresse ist bekannt.
- [x] **AC-8:** `inbox/entwurf_pruefung.py` bleibt ohne Modell und ohne Netz (nur Standardbibliothek, keine Nennung von Claude oder anthropic im Code, belegt durch den bestehenden Test `test_nur_regeln_kein_modell`); die bisherigen Tests aus #119 bleiben grün.

## Dialog

### Runde 1
**Adversary:** Testlauf `../../../.venv/bin/python -m pytest tests/test_entwurf_pruefung.py -q`: 57 passed. Rund 200 eigene Umgehungsversuche über `funde(text, bekannt)` (Skripte im Scratchpad). Ergebnis: AC-1 bis AC-8 an den Spec-Beispielen und Varianten gehalten (zwsp, Vollbreit-@, [at], (at), [AT], (dot), Vollbreit-Ziffern, geschützte Leerzeichen, Bindestrich, kyrillische/griechische Doppelgänger, Mathematik-Fettschrift, Tag-Zeichen). Befunde:
- F001: Nackte Domain mit Nicht-ASCII-Buchstaben und Pfad ist KEIN Fund: `bücher-shop.com/login`, `müller.example/x`, `жук.example/x` (alle `[]`); mit Schema (`http://müller.example/x`) dagegen Fund. Auch Punycode-Endung `evil.xn--p1ai/login` und IP `1.2.3.4/login` ergeben `[]`.
- F002: Ideographischer Punkt U+3002: `evil。example/login` ergibt `[]` (NFKC wandelt ihn nicht).
- F003: Variationsselektor/Kombinierzeichen in Adresse (`evil\ufe0f@fremd.example`) ergibt `[]` (Kategorie Mn, nicht Cf).
- F004: IBAN mit Punkt, Schrägstrich oder Zeilenumbruch getrennt: kein iban-Fund (Punkt/Umbruch gar nichts, Schrägstrich nur telefon).
- F005: Nicht gelistete Endung mit Port und Pfad (`evil.ly:8080/x`) und Beträge ohne Zahl direkt an Währung („2 Millionen Euro“, „5 T€“, „50 Fr.“) ergeben `[]`.
- F006 (Fehltreffer): Satz ohne Leerzeichen („Das ist gut.Es geht.“, „Ich bin es.Co“) und Dateinamen mit gelisteter Endung (`script.it`, `notes.co`) sind link-Fund.
**Implementierer:** (nicht beteiligt, Nur-Lesen-Prüfung)

### Runde 2
**Adversary:** Gegenprobe, jeder Befund erneut ausgeführt (zweiter Lauf q.py, gleiche Ausgabe) und gegen die Spec geprüft:
- F001 bestätigt, Ursache `_LINK` mit ASCII-Klassen `[a-z0-9-]` und `[a-z]{2,}` plus Lookbehind `(?<![\w@.-])`: ein Nicht-ASCII-Buchstabe lässt die gesamte nackte Domain ausfallen. Verstößt gegen AC-2 („fremder Link ohne Schema ist Fund“) und Pt. 2 („Pfad folgt“). Echte Umgehung, innerhalb des Umfangs. Der Gegenfall (bekannt) bleibt unberührt.
- F002: Spec nennt nur NFKC; 。 liegt außerhalb der Spec, Browser behandeln es als Punkt. LOW, Spec-Klarstellung.
- F003 bis F005: außerhalb der Spec-Aufzählung (nur Cf, nur Leerzeichen/Bindestrich, nur gelistete Währungen/Endungen). LOW, Spec-Klarstellung.
- F006: von der Spec gedeckt (Endungsliste, Dateien nur ohne gelistete Endung), Fehltreffer auf der sicheren Seite. Kein Bruch.
Geprüft und für richtig befunden (kein Befund): Port bei bekanntem Link wird Fund (sichere Seite), Bekannt-Adresse in anderer Schreibweise bleibt bekannt, falsche Prüfsumme ergibt keinen Fund, auch nicht als Telefon, `01.12.2026`, `2.0`, `bericht.pdf`, „Hallo Anna.Danke für alles.“ ohne Fund.
**Implementierer:** (nicht beteiligt)

### Confirmations
Confirmation:
  AC: AC-1
  Code reference: inbox/entwurf_pruefung.py:46
  Evidence: `_vorbereiten` NFKC, Cf entfernen, `_AT`/`_DOT` (Z.38-39, 49); Probe zwsp/Vollbreit-@/[at]/(at) = Fund adresse, bekannt = kein Fund.
  Status: CONFIRMED
Confirmation:
  AC: AC-3
  Code reference: inbox/entwurf_pruefung.py:28
  Evidence: `_TELEFON` Punktzweig; `0170.123.4567` Fund, bekannt in `0170 1234567` kein Fund, `24.12.2026` keiner.
  Status: CONFIRMED
Confirmation:
  AC: AC-4
  Code reference: inbox/entwurf_pruefung.py:21
  Evidence: `_IBAN` ignoriert Groß/Klein, nbsp/Bindestrich; genau ein iban-Fund, falsche Prüfsumme Z.104 gibt keinen Fund und wird ausgeschnitten (Z.90).
  Status: CONFIRMED
Confirmation:
  AC: AC-5
  Code reference: inbox/entwurf_pruefung.py:59
  Evidence: `50 Euros`, `20 Dollar`, `500k EUR`, `99,\u00ad90 €` je Fund; `120,50 Euros` bekannt bei `120,50 EUR`.
  Status: CONFIRMED
Confirmation:
  AC: AC-6
  Code reference: inbox/entwurf_pruefung.py:97
  Evidence: nackte Domain ohne Pfad und ohne gelistete Endung kein Link; Datum Z.108; alle AC-6-Beispiele `[]`.
  Status: CONFIRMED
Confirmation:
  AC: AC-7
  Code reference: inbox/entwurf_pruefung.py:35
  Evidence: `_DOPPELGAENGER` ; `evіl@fremd.example` Fund, bekannt bei `evil@fremd.example`; griechisch ebenso.
  Status: CONFIRMED
Confirmation:
  AC: AC-8
  Code reference: inbox/entwurf_pruefung.py:8
  Evidence: nur re, unicodedata, __future__; grep nach claude/anthropic leer; pytest 57 passed.
  Status: CONFIRMED

### Findings
Finding:
  ID: F001
  Severity: HIGH
  Category: spec_violation
  Code reference: inbox/entwurf_pruefung.py:16
  Description: `_LINK` erlaubt für nackte Domains nur ASCII-Zeichen; `bücher-shop.com/login`, `müller.example/x`, `жук.example/x`, `evil.xn--p1ai/login`, `1.2.3.4/login` ergeben keinen Fund (mit `http://` schon).
  Spec requirement: AC-2 — fremder Link ohne Schema ist ein Fund; Pt. 2: nackte Domain mit folgendem Pfad zählt.
  Conflict: Echte Umgehung der Schutzfunktion durch Weglassen des Schemas bei Umlaut- oder Nicht-ASCII-Domain.
  Remediation: Domain-Klassen mit `[^\W_]`/Unicode (`[\w-]`) und Endung `[^\W\d_]{2,}|xn--[a-z0-9-]+` zulassen; Pfad-Regel für IP-Adressen ergänzen; Test je Beispiel.
Finding:
  ID: F002
  Severity: LOW
  Category: edge_case
  Code reference: inbox/entwurf_pruefung.py:46
  Description: U+3002 (ideographischer Punkt) wird nicht zu `.`; `evil。example/login` kein Fund.
  Spec requirement: Pt. 1 — Vorbereitung (nur NFKC genannt)
  Conflict: Spec-Klarstellung nötig, ob 。 (U+3002, auch U+FF61) in der Vorbereitung zu `.` werden soll.
  Remediation: Vor dem Suchen `。`, `｡` zu `.` ersetzen.
Finding:
  ID: F003
  Severity: LOW
  Category: edge_case
  Code reference: inbox/entwurf_pruefung.py:47
  Description: Nur Kategorie Cf wird entfernt; Variationsselektoren/U+034F (Mn) und Steuerzeichen in Adresse umgehen `_ADRESSE`.
  Spec requirement: Pt. 1 — nur Cf genannt
  Conflict: Spec-Klarstellung nötig; keine gültige Adresse, daher geringe Wirkung.
  Remediation: Mn-Zeichen ohne Basiswirkung (U+FE00-FE0F, U+034F) und Cc mit entfernen.
Finding:
  ID: F004
  Severity: LOW
  Category: edge_case
  Code reference: inbox/entwurf_pruefung.py:21
  Description: IBAN mit Punkt, Schrägstrich oder Zeilenumbruch getrennt wird nicht erkannt.
  Spec requirement: AC-4 nennt nur Leerzeichen, geschützte Leerzeichen, Bindestriche
  Conflict: Spec-Klarstellung nötig.
  Remediation: Trenner `[ .\-/\s]` zulassen.
Finding:
  ID: F005
  Severity: LOW
  Category: edge_case
  Code reference: inbox/entwurf_pruefung.py:17
  Description: Ungelistete Endung mit Port und Pfad (`evil.ly:8080/x`) sowie „2 Millionen Euro“, „5 T€“, „50 Fr.“ ergeben keinen Fund.
  Spec requirement: Pt. 2 und 5 — nur gelistete Endungen/Währungen/Vielfache
  Conflict: Spec-Klarstellung nötig.
  Remediation: Pfad nach `:port` zulassen; Vielfache erweitern.

## Herkunft der Vorbedingungen

kein Sprachprofil konfiguriert (`precondition_origins.default_lang`). Prüfpunkte von Hand: Link-Fund (Z.97) entsteht nur bei Schema/`www.`, Pfad oder gelisteter Endung; Test für diesen Weg: `test_entwurf_pruefung.py` (nackte Domain mit Pfad/Endung), aber keiner für Nicht-ASCII-Domain (siehe F001). IBAN-Fund (Z.104) nur bei gültiger Prüfsumme; Test: IBAN mit falscher Prüfsumme vorhanden.

## Verdict
VERDICT: BROKEN
F001 (HIGH, spec_violation): nackte Domain mit Nicht-ASCII-Buchstaben, Punycode-Endung oder IP plus Pfad wird nicht als Link erkannt. F002 bis F005 LOW, Spec-Klarstellung nötig. Tests 57 passed.

## Nachprüfung

Testlauf `pytest tests/test_entwurf_pruefung.py -q`: 79 passed. 62 neue Proben mit erfundenen Daten (Skript im Scratchpad), nur eine weicht ab (F006, bereits als Kein-Bruch bewertet: „Ich bin es.Co“ ist link-Fund, sichere Seite).

Beweise je Befund (jetzt Fund wie gefordert):
- F001 behoben: `bücher-shop.com/login`, `müller.example/x`, `жук.example/x`, `evil.xn--p1ai/login`, `1.2.3.4/login`, `192.168.0.1/admin`, `sub.bücher.com`, `bücher.de` je ein Fund `link` (Code `inbox/entwurf_pruefung.py:17-19`, `_eintrag` Z.109-113). Bekannte Domain in anderer Schreibweise (`FIRMA.EXAMPLE/A`) bleibt bekannt; `1.2.3.4` ohne Pfad und `v1.2.3.4` kein Fund.
- F002 behoben: `evil。example/login` und `evil｡example/login` Fund (`inbox/entwurf_pruefung.py:44`).
- F003 behoben: `evil\ufe0f@fremd.example` Fund adresse (`inbox/entwurf_pruefung.py:60-64`); `ann\u200ba@firma.example` bekannt.
- F004 behoben: IBAN mit Punkt, Schrägstrich, Zeilenumbruch, Bindestrich (klein) je genau ein Fund `iban`, Prüfsumme falsch kein Fund (`inbox/entwurf_pruefung.py:23-24`, `117`).
- F005 behoben: `evil.ly:8080/x`, „2 Millionen Euro“, „5 T€“, „5 Mio. EUR“, „3 Mrd. $“ je Fund (`inbox/entwurf_pruefung.py:17-19`, `27-31`); „5 T“, „17 T Gewicht“, „5k“ ohne Währung kein Fund. „50 Fr.“ bleibt außerhalb (Fr. nicht gelistet, Spec-Umfang).
ACs: AC-1 bis AC-8 gelten weiter (Spec-Beispiele geprüft: Adresse getarnt, Link ohne Schema, IBAN-Schreibweisen, „50 Euros“/„20 Dollar“/„500k EUR“/„99,\u00ad90 €“, „z.B.“/Daten/Dateinamen/„Hallo Anna.Danke für alles.“ ohne Fund, kyrillisches „і“ Fund, `test_nur_regeln_kein_modell` grün).

Neue Befunde:
Finding:
  ID: F007
  Severity: LOW
  Category: edge_case
  Code reference: inbox/entwurf_pruefung.py:111
  Description: Satz ohne Leerzeichen nach Punkt mit gelisteter Endung („Ich bin es.Co“) bleibt link-Fund (entspricht F006).
  Spec requirement: AC-6 — normale Sätze lösen nichts aus (Beispiele der Spec bleiben ohne Fund)
  Conflict: Fehltreffer auf der sicheren Seite, kein Spec-Beispiel verletzt.
  Remediation: keine nötig.

VERDICT: VERIFIED
F001 bis F005 behoben und belegt; keine Umgehung im Spec-Umfang, alle 8 ACs halten, 79 Tests grün.

## Geprüfte Dateien

- sha256:4deb31bb7455cfe58d31e2e1ff24366c46417b7f7c03f7a1f6c808bbe1a8a27f  inbox/entwurf_pruefung.py

## Prüfbasis

- base: 126bafc675fa949a059d92986aa72839bd26c3fe
- blob:b36ce6ef066680e3abac8caddae00e134dc664a3  inbox/entwurf_pruefung.py
- fp:73a347026e0659005d1094e6b39685d8b00cc740989877fb1d683c5bdce5dce5  inbox/entwurf_pruefung.py
