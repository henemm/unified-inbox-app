# Adversary Dialog — handgriff-spaeter-wiedervorlage
Spec: docs/specs/fast/handgriff-spaeter-dienst.md
Datum: 2026-12-25 21:24

## Checkliste
- [x] **AC-1:** Given eine Unterhaltung / When `POST /api/unterhaltungen/{id}/handgriff` mit `art` "spaeter" und `bis` (Zeitpunkt in der Zukunft, höchstens ein Jahr voraus) kommt / Then legt der Speicher einen Protokolleintrag mit Wirkung an, der `bis` und `ohne_antwort` trägt, und die Unterhaltung zeigt `spaeter` mit `bis`, `ohne_antwort`, `wieder_da` false und der Nummer des Handgriffs. — Beleg: Confirmation: AC: AC-1
- [x] **AC-2:** Given "spaeter" ohne `bis`, mit `bis` in der Vergangenheit, über einem Jahr oder in unlesbarer Form, oder `bis` bei einer anderen Art / When der Handgriff kommt / Then lehnt der Speicher mit dem Fehler `handgriff_bis` ab und es entsteht kein Eintrag. — Beleg: Confirmation: AC: AC-2
- [x] **AC-3:** Given `ohne_antwort` true / When die letzte Nachricht der Unterhaltung nicht ausgehend ist / Then lehnt der Speicher mit `handgriff_ohne_antwort` ab; ist sie ausgehend, wird der Handgriff angenommen. — Beleg: Confirmation: AC: AC-3
- [x] **AC-4:** Given eine zurückgestellte Unterhaltung (bis in der Zukunft, keine neue eingehende Nachricht seit dem Setzen) / When der Eingang in Bereichen gelesen wird / Then fehlt sie in allen bisherigen Bereichen und steht im neuen Abschnitt `spaeter` (`zahl`, `unterhaltungen`, nach `bis` aufsteigend); sie zählt auch in „Wartet auf dich“ (Eingang, Heute, Konnektor) nicht mehr mit. — Beleg: Confirmation: AC: AC-4
- [x] **AC-5:** Given `bis` ist erreicht oder es kam seit dem Setzen eine neue eingehende Nachricht / When der Eingang gelesen wird / Then steht die Unterhaltung wieder in ihrem gewöhnlichen Bereich (bei einer Wartenden wieder unter „Wartet auf dich“) und trägt `spaeter.wieder_da` true. — Beleg: Confirmation: AC: AC-5
- [x] **AC-6:** Given eine Unterhaltung mit `wieder_da` / When ein weiterer Handgriff (erledigt oder erneut spaeter) folgt / Then gilt der ältere Eintrag als abgelöst (`zurueck` gesetzt) und die Marke ist weg; ein erneutes Später ersetzt das alte. — Beleg: Confirmation: AC: AC-6
- [x] **AC-7:** Given ein geltendes Später / When es über `POST /api/handgriffe/{id}/zurueck` zurückgenommen wird / Then ist die Unterhaltung wieder im gewöhnlichen Bereich ohne Marke; eine zweite Rücknahme lehnt der Dienst mit `handgriff_zurueck` ab. — Beleg: Confirmation: AC: AC-7
- [x] **AC-8:** Given das Protokoll / When es gelesen wird / Then liefert `GET /api/handgriffe` bei jedem Eintrag `bis` und `ohne_antwort` (leer bzw. false bei anderen Arten); Nachrichtentext steht nie darin. — Beleg: Confirmation: AC: AC-8
- [x] **AC-9:** Given die neuen Fehler `handgriff_bis` und `handgriff_ohne_antwort` / When der Dienst sie meldet / Then stammen die Texte aus dem Textkatalog in Deutsch und Englisch; eine bestehende Datenbank wird ohne Verlust auf Stufe 26 migriert. — Beleg: Confirmation: AC: AC-9
- [x] **AC-10:** Given die bisherigen Tests des Protokolls (#192) und des Eingangs / When die ganze Reihe läuft / Then sind alle grün; Aufrufe von "spaeter" in älteren Tests tragen jetzt ein `bis`. — Beleg: Confirmation: AC: AC-10

## Dialog

### Runde 1
**Adversary:** Volle Reihe (ohne qa_gate, weil .venv im Worktree fehlt): 2522 passed, 511 skipped (Skips vorbestehend, nicht aus dieser Änderung), 0 failed; Ausgabe in test-run-output.txt. Probe-Skript im Scratchpad (/private/tmp/claude-501/s/724734268420/scratchpad/p.py). Ergebnisse: bis = jetzt, Vergangenheit, 367 Tage, ohne Zeitzone, nur Datum, None, leer, int, bool -> handgriff_bis; jetzt+1 s, 366 Tage, +14:00-Zone, Sekundenbruchteile mit Z -> angenommen und als UTC ohne Bruchteil gespeichert; bis bei Art "wichtig" -> handgriff_bis; ohne_antwort bei anderer Art oder bei eingehender letzter Nachricht -> handgriff_ohne_antwort; bei ausgehender -> angenommen; ohne_antwort als Text -> eingabe. Nach Später + fehlgeschlagenem doch_persoenlich (handgriff_ohne_absender) bleibt das Später stehen (Rollback der Ablösung greift). Rückkehr bei bis erreicht -> wieder_da true, Bereich wartet. Erledigt danach -> Marke weg, alter Eintrag zurueck gesetzt; Rücknahme des abgelösten -> handgriff_zurueck; zweite Rücknahme -> handgriff_zurueck. Lesen (bereiche, eingang, heute, unterhaltung) ändert die Zahl der Einträge nicht. Nachrichtentext "Geheimer ..." nicht im Protokoll. Migration: Datenbank auf Stufe 25 mit Einträgen -> user_version 26, Einträge erhalten, bis None, ohne_antwort false.
**Implementierer:** (nicht beteiligt, Kontextisolation)

### Runde 2
**Adversary:** Zweiter Blick auf Randfälle. (a) Sekundenauflösung: speicher.py:2811 prüft aufgenommen >= zeit des Handgriffs; kam die letzte eingehende Nachricht in derselben Sekunde vor dem Später an, ist wieder_da sofort true (Probe "same-sec wieder_da": True). Die Tests umgehen das mit frueher(). Praktisch selten, daher LOW. (b) 366 Tage statt "ein Jahr": in einem Nicht-Schaltjahr ist 366 Tage einen Tag über einem Jahr; gewollt laut Kommentar (Schalttag), Spec nennt nur "höchstens ein Jahr" -> Spec-Klarstellung LOW. (c) Wartet auf dich: _offen_zeilen (speicher.py:2951) filtert für Eingang, Heute und Konnektor an einer Stelle; Test belegt alle drei. (d) Die Zeile "wartet_auf_dich" und _wartet-Prüfung (2799) nutzen dieselbe Marke. (e) Ablösung löscht beim erneuten Erledigt (schon erledigt, kein neuer Eintrag) trotzdem das Später: entspricht der Entscheidung "jeder weitere Handgriff löst ab". (f) Texte de/en vorhanden (texte_de.py:96-97, texte_en.py:96-97); Schlüsselgleichheit sichert die Katalogprüfung der Reihe. (g) Regression anderer Arten: Parametertest über alle sieben Arten grün; dienst.py: art fehlt weiter -> eingabe.
**Implementierer:** (nicht beteiligt)

Finding:
  ID: F001
  Severity: LOW
  Category: edge_case
  Code reference: inbox/speicher.py:2811
  Description: Rückkehr durch neue Nachricht vergleicht aufgenommen >= Handgriff-Zeit in ganzen Sekunden; eine in derselben Sekunde vor dem Später aufgenommene eingehende Nachricht macht die Unterhaltung sofort wieder da.
  Spec requirement: AC-4/AC-5 — nur Nachrichten "seit dem Setzen" holen zurück
  Conflict: Bei gleicher Sekunde ist die Reihenfolge nicht entscheidbar; ein Später kann sofort wirkungslos wirken.
  Remediation: Optional nach Nachrichten-Nummer (id > höchste id beim Setzen) statt nach Zeit vergleichen, oder dokumentieren.

Finding:
  ID: F002
  Severity: LOW
  Category: spec_violation
  Code reference: inbox/speicher.py:3144
  Description: Obergrenze ist 366 Tage (SPAETER_HOECHSTENS_TAGE), Spec sagt "höchstens ein Jahr voraus". Spec-Klarstellung nötig: Sind 366 Tage in einem Nicht-Schaltjahr gewollt?
  Spec requirement: AC-2
  Conflict: Auslegung, kein Bruch; Tests grün.
  Remediation: In der Spec festhalten, dass die Grenze 366 Tage beträgt.

Confirmation:
  AC: AC-1
  Code reference: inbox/dienst.py:678
  Evidence: Route reicht art, bis, ohne_antwort an den Speicher; Eintrag trägt bis/ohne_antwort, Marke zeigt wieder_da false und Handgriff-Nummer (Probe, Tests).
  Status: CONFIRMED

Confirmation:
  AC: AC-2
  Code reference: inbox/speicher.py:3144
  Evidence: Probe aller Grenzfälle liefert handgriff_bis, kein Eintrag.
  Status: CONFIRMED

Confirmation:
  AC: AC-3
  Code reference: inbox/speicher.py:3105
  Evidence: ohne_antwort mit eingehender letzter Nachricht -> handgriff_ohne_antwort; ausgehend angenommen.
  Status: CONFIRMED

Confirmation:
  AC: AC-4
  Code reference: inbox/speicher.py:2854
  Evidence: Zurückgestellte nur im Abschnitt spaeter nach bis aufsteigend; Zählung in Eingang, Heute, Konnektor ohne sie.
  Status: CONFIRMED

Confirmation:
  AC: AC-5
  Code reference: inbox/speicher.py:2801
  Evidence: wieder_da bei bis erreicht oder neuer eingehender Nachricht; Bereich wartet wieder (Probe, Tests).
  Status: CONFIRMED

Confirmation:
  AC: AC-6
  Code reference: inbox/speicher.py:3105
  Evidence: Jeder weitere Handgriff setzt zurueck am alten Später; Marke weg (Probe).
  Status: CONFIRMED

Confirmation:
  AC: AC-7
  Code reference: inbox/speicher.py:3157
  Evidence: Rücknahme entfernt die Marke, zweite Rücknahme -> handgriff_zurueck (Probe).
  Status: CONFIRMED

Confirmation:
  AC: AC-8
  Code reference: inbox/speicher.py:3048
  Evidence: Jeder Eintrag trägt bis und ohne_antwort; Nachrichtentext nicht im Protokoll (Probe).
  Status: CONFIRMED

Confirmation:
  AC: AC-9
  Code reference: inbox/texte_de.py:96
  Evidence: Beide Fehler in de (texte_de.py:96-97) und en (inbox/texte_en.py:96); Migration Stufe 25 auf 26 ohne Verlust (Probe, speicher.py:513).
  Status: CONFIRMED

Confirmation:
  AC: AC-10
  Code reference: inbox/texte_en.py:97
  Evidence: Volle Reihe 2522 passed, 0 failed; 511 skipped vorbestehend.
  Status: CONFIRMED

## Herkunft der Vorbedingungen

kein Sprachprofil konfiguriert (`precondition_origins.default_lang`)

## Verdict
VERDICT: VERIFIED
Tests: 2522 passed, 0 failed, 511 übersprungen (vorbestehend)
Edge cases: geprüft; nur F001 und F002 (beide LOW)
Regressions: keine gefunden
Checklist: 10/10 points proven

## Geprüfte Dateien

- sha256:4f4811e10cc3911ce27925605816cb18e75284578ac78718b99af5a035875435  inbox/dienst.py
- sha256:c52cafd1c40395d656c58849ef3b7fbdf264e47f785f84f3d29ad8f6f3c94801  inbox/speicher.py
- sha256:e93726853789ae1731797ab64e824db372256a74ecf534113672bb409d8b4cbd  inbox/texte_de.py
- sha256:6beb8c915829039449ff71abfff22a98d0c449674d4caceac49ce7e0b5670219  inbox/texte_en.py

## Prüfbasis

- base: 0be7ad6bffde638b92dde1d3705d9c1531c83503
- blob:41897470aa297cd3daf35ee8ca230c57e4d6d14c  inbox/dienst.py
- blob:bc1ea2bc042dbc68542d2dac3a50450fe226746f  inbox/speicher.py
- blob:403339dbff31fd60d7b17791c88b4b9251e6d8c3  inbox/texte_de.py
- blob:ef966adc9291fb480bd476a1a8a352732b6bee31  inbox/texte_en.py
- fp:e8eb9b021c4ee0ce600bbfee265ff774c84548e6c29dc65bc506bad07317e1dc  inbox/dienst.py
- fp:feb94894a009dce113f5c18661b610063154ccbf6c633b670f5b47b2345ecb85  inbox/speicher.py
- fp:8bda0c528c9b3bd1d14cce2fe409691fb8abdbab87da47e24440bb3802b7db8d  inbox/texte_de.py
- fp:6dbf5daf45883df6952472ed81b866bc827cda1ec25ff08e10800e2356b8dea5  inbox/texte_en.py

## Geprüfte Dateien

- sha256:4f4811e10cc3911ce27925605816cb18e75284578ac78718b99af5a035875435  inbox/dienst.py
- sha256:c52cafd1c40395d656c58849ef3b7fbdf264e47f785f84f3d29ad8f6f3c94801  inbox/speicher.py
- sha256:e93726853789ae1731797ab64e824db372256a74ecf534113672bb409d8b4cbd  inbox/texte_de.py
- sha256:6beb8c915829039449ff71abfff22a98d0c449674d4caceac49ce7e0b5670219  inbox/texte_en.py

## Prüfbasis

- base: 0be7ad6bffde638b92dde1d3705d9c1531c83503
- blob:41897470aa297cd3daf35ee8ca230c57e4d6d14c  inbox/dienst.py
- blob:bc1ea2bc042dbc68542d2dac3a50450fe226746f  inbox/speicher.py
- blob:403339dbff31fd60d7b17791c88b4b9251e6d8c3  inbox/texte_de.py
- blob:ef966adc9291fb480bd476a1a8a352732b6bee31  inbox/texte_en.py
- fp:e8eb9b021c4ee0ce600bbfee265ff774c84548e6c29dc65bc506bad07317e1dc  inbox/dienst.py
- fp:feb94894a009dce113f5c18661b610063154ccbf6c633b670f5b47b2345ecb85  inbox/speicher.py
- fp:8bda0c528c9b3bd1d14cce2fe409691fb8abdbab87da47e24440bb3802b7db8d  inbox/texte_de.py
- fp:6dbf5daf45883df6952472ed81b866bc827cda1ec25ff08e10800e2356b8dea5  inbox/texte_en.py
