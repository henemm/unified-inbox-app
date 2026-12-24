# Adversary Dialog — termine-personen-messen
Spec: docs/specs/fast/termine-personen-messen.md
Datum: 2026-12-24 17:30

## Checkliste
- [x] **AC-1:** Given eine Datenbank mit erfundenen einmaligen Terminen, je einer mit externem Teilnehmer aus dem Kalender, mit Einladungs-Mail, mit bekanntem Namen im Titel und ohne Person / When die Probe läuft / Then zählt sie je Weg genau die passenden Termine und „ohne Person“ genau den letzten.
- [x] **AC-2:** Given ein Termin, dessen einzige Teilnehmer und Veranstalter eigene Kennungen sind / When die Probe läuft / Then zählt er auf keinem Weg und erscheint unter „ohne Person“.
- [x] **AC-3:** Given Serien-, ganztägige und abgesagte Termine / When die Probe läuft / Then fehlen sie in allen Wegen und stehen nur in ihrer jeweiligen Gesamtzahl.
- [x] **AC-4:** Given Termine vor und nach dem Stichtag / When die Probe mit `--stichtag` läuft / Then stehen sie getrennt unter „kommend“ und „vergangen“, je Konto und gesamt.
- [x] **AC-5:** Given ein Termin, den Kalender und Einladung beide abdecken, und einer, den nur eine Vermutung von Claude abdeckt / When die Probe läuft / Then zählt der erste in „Regeln gesamt“ einmal, und „zusätzlich durch Claude“ zählt nur den zweiten; eine verworfene Herkunft zählt auf keinem Weg.
- [x] **AC-6:** Given ein Titel mit dem Namen einer Person ohne nicht eigene Kennung / When die Probe läuft / Then zählt der Termin auf keinem Weg; ein zweiwortiger Name zählt in Weg 3 auch mit anderer Schreibweise (Groß-/Kleinschreibung, Umlaut) laut `namensschluessel`.
- [x] **AC-8:** Given ein Titel, der nur den einwortigen Namen einer bekannten Person enthält / When die Probe läuft / Then steht der Termin in der eigenen Zahl „nur Vorname im Titel“, aber weder in Weg 3 noch in „Regeln gesamt“.
- [x] **AC-7:** Given eine beliebige Datenbank / When die Probe läuft / Then ist die Datei danach Byte für Byte unverändert, und die Ausgabe enthält keinen Titel, keinen Personennamen und keine Kennung aus den Daten.

## Dialog

### Runde 1
**Adversary:** Prüft AC-1 bis AC-8 und gezielt: (a) Kann der Dienst Herkünfte mit anderer Grundlage als `einladung` anlegen, die Weg 4 fälschlich als Claude zählt? (b) Stimmt der Textvergleich `beginn >= stichtag`? (c) Ist es spec-konform, dass Teilnehmer mit `quelle = 'einladung'` in Weg 2 nicht zählen? (d) Ausgabe frei von Titeln, Namen, Kennungen; DB nur lesend; `inbox/` unverändert; Grenzen 200 Zeilen und 50 Zeilen je Funktion.
**Implementierer:** Belege:
- (a) Der Dienst legt Herkünfte nur als `sicher / einladung / dienst` an, Claude als `vermutet / vermutung / claude`; Bestätigen setzt `bestaetigt / ich`, Grundlage bleibt `vermutung`.
Code reference: inbox/speicher.py:2122
 inbox/speicher.py:2144, inbox/speicher.py:2162. Bedingung Weg 4:
Code reference: docs/context/proben/termine_personen.py:40

- (b) `beginn` wird immer als UTC `JJJJ-MM-TTTHH:MM:SSZ` gespeichert, der Textvergleich ist damit korrekt; ganztägige Termine (nur Datum) zählt die Probe nicht.
Code reference: inbox/regeln.py:204

- (c) Teilnehmerzeilen bleiben nach einer verworfenen Einladung stehen; sie mitzuzählen verletzt AC-5. Gedeckt durch die Klarstellung unten.
- (d) `?mode=ro` (
Code reference: docs/context/proben/termine_personen.py:45
), fehlende Datei bricht ab statt angelegt zu werden; Ausgabe nur Zahlen, Prozent, Kurzname, Kanal; `git status --short inbox` leer; Probe 143 Zeilen, längste Funktion etwa 25 Zeilen.
- Tests: tests/test_proben_termine.py, 11 passed (je AC mindestens ein Test, AC-4 und AC-7 mehrere).

Befunde: F001 (LOW, edge_case) – wird eine Vermutung bestätigt, bevor die echte Einladung eintrifft, bleibt die Herkunft `bestaetigt / vermutung`; der Termin zählt dann bei Claude statt bei Weg 2 (nur Zuordnung, nicht Gesamtzahl). Abhilfe: im Bericht der echten Messung nennen. F002 (LOW) – Auslegung zu Weg 2, geklärt in „## Klarstellungen“ unten.

### Runde 2
**Adversary:** Auto-Nachprüfung der Befunde F001/F002: Deckt die Klarstellung (unten) die Abweichung bei Weg 2, widerspricht sie einer AC? Weitere Randfälle: leerer Name, leerer Titel, Konten ohne Kurznamen.
**Implementierer:** Klarstellung deckt F002 und beschreibt F001 zutreffend, kein Widerspruch zu einer AC. Neuer Befund F003 (LOW): Tabellenzeile Weg 2 nennt „gleichwertig: Teilnehmer …“; die Klarstellung unten hat Vorrang (die freigegebene Spec bleibt unverändert). Randfälle: `name`, `titel`, `kurzname` sind NOT NULL, `kurzname` UNIQUE; leerer Name liefert leeren Namensschlüssel und landet nirgends; leerer Titel liefert (False, False).
Code reference: inbox/speicher.py:2123
Code reference: inbox/regeln.py:353
Code reference: docs/context/proben/termine_personen.py:63
Code reference: docs/context/proben/termine_personen.py:39

## Klarstellungen

- **Weg 2, Vorrang vor der Tabellenzeile „gleichwertig“ (Tech Lead, 2026-12-24, nach der Gegenprüfung):** Weg 2 zählt nur über die Herkunft (`grundlage = 'einladung'`, `wer = 'dienst'`, Stufe nicht `verworfen`). Teilnehmer mit `quelle = 'einladung'` zählen nicht zusätzlich, weil sie nach einer verworfenen Einladung stehen bleiben und sonst AC-5 verletzen würden.
- **Bekannte Verzerrung:** Bestätigt der Betreiber eine Vermutung von Claude, bevor die echte Einladung eintrifft, bleibt die Herkunft eine bestätigte Vermutung; der Termin zählt dann unter „zusätzlich durch Claude“ statt in Weg 2. Die Gesamtzahl stimmt; der Bericht des echten Laufs nennt das.

## Herkunft der Vorbedingungen

Alle Vorbedingungen stammen aus erfundenen Testdaten, die über den echten Speicher angelegt werden (tests/test_proben_termine.py); keine echten Daten.

## Verdict
VERDICT: VERIFIED

## Geprüfte Dateien

- sha256:fde096abd3132d3eda898297ffd6327047f07f3d8110f172ee698f18ccf6852d  docs/context/proben/termine_personen.py
- sha256:e398c70c3fc45e42d098d8a7027d79236b7d6028fdf0bbfcaf5950f2af8ca8cd  inbox/regeln.py
- sha256:b10b42942fd4a6505875abdb9038a830c40328dc52c24b6af2568a1974bc9572  inbox/speicher.py

## Prüfbasis

- base: 3c99893afb399c8bbfa494d243775f568f31430c
- blob:524446bea60f7d3f77e07b63778e7e678738d2e6  docs/context/proben/termine_personen.py
- blob:453ce44068ae4bf3c2764f4b319e43a79b5921d5  inbox/regeln.py
- blob:ba6e94b6a5565ae492bc3a22f9dfe32ecc81d39d  inbox/speicher.py
- fp:5a35b26eb3945b0c7a3d90d10515df40ced933bfd93321d953e80db2ab5735a4  docs/context/proben/termine_personen.py
- fp:e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855  inbox/regeln.py
- fp:e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855  inbox/speicher.py

## Geprüfte Dateien

- sha256:fde096abd3132d3eda898297ffd6327047f07f3d8110f172ee698f18ccf6852d  docs/context/proben/termine_personen.py
- sha256:e398c70c3fc45e42d098d8a7027d79236b7d6028fdf0bbfcaf5950f2af8ca8cd  inbox/regeln.py
- sha256:b10b42942fd4a6505875abdb9038a830c40328dc52c24b6af2568a1974bc9572  inbox/speicher.py

## Prüfbasis

- base: 3c99893afb399c8bbfa494d243775f568f31430c
- blob:524446bea60f7d3f77e07b63778e7e678738d2e6  docs/context/proben/termine_personen.py
- blob:453ce44068ae4bf3c2764f4b319e43a79b5921d5  inbox/regeln.py
- blob:ba6e94b6a5565ae492bc3a22f9dfe32ecc81d39d  inbox/speicher.py
- fp:5a35b26eb3945b0c7a3d90d10515df40ced933bfd93321d953e80db2ab5735a4  docs/context/proben/termine_personen.py
- fp:e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855  inbox/regeln.py
- fp:e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855  inbox/speicher.py

## Geprüfte Dateien

- sha256:fde096abd3132d3eda898297ffd6327047f07f3d8110f172ee698f18ccf6852d  docs/context/proben/termine_personen.py
- sha256:e398c70c3fc45e42d098d8a7027d79236b7d6028fdf0bbfcaf5950f2af8ca8cd  inbox/regeln.py
- sha256:439072c2dfc3b135f30cfd8eab6f1bdf65b6e0f67af4125521229b20de4dd9eb  inbox/speicher.py

## Prüfbasis

- base: 5f0b9e0f7b5fd8ee60da0ac7fea46dd312c16d53
- blob:524446bea60f7d3f77e07b63778e7e678738d2e6  docs/context/proben/termine_personen.py
- blob:453ce44068ae4bf3c2764f4b319e43a79b5921d5  inbox/regeln.py
- blob:abcb0dfeb619bad5154607df89400f9776452fcf  inbox/speicher.py
- fp:5a35b26eb3945b0c7a3d90d10515df40ced933bfd93321d953e80db2ab5735a4  docs/context/proben/termine_personen.py
- fp:e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855  inbox/regeln.py
- fp:e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855  inbox/speicher.py
