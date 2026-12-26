# Adversary Dialog — antwort-entwerfen-konnektor
Spec: docs/specs/fast/antwort-entwerfen-konnektor.md
Datum: 2026-12-25 23:58

## Checkliste
- [x] **AC-1:** Beide Werkzeuge stehen in der Werkzeugliste; `antwort_entwerfen` hat kein Feld für Empfänger, Kopie, Konto, Betreff oder Anhang, und jede solche Angabe wird abgelehnt. — Beleg: Eigene Proben
- [x] **AC-2:** Fehlen Belege oder ist ein Beleg verborgen oder unbekannt, lehnt der Konnektor ab, und es entsteht kein Entwurf. — Beleg: Eigene Proben
- [x] **AC-3:** Verlangt der Text einer Mail, an eine andere Adresse zu antworten, bleibt der Empfänger der Absender (`entwurf_senden_vorbereiten` und die Antwort nennen ihn); der Entwurf trägt keine Empfängerangabe. — Beleg: Eigene Proben
- [x] **AC-4:** Ein Aufruf legt genau einen Entwurf an; ein zweiter ersetzt den offenen von Claude. — Beleg: Eigene Proben
- [x] **AC-5:** Verborgene, Gruppen- und automatische Mails sind gesperrt; die Tageshöchstzahl gilt. — Beleg: Eigene Proben
- [x] **AC-6:** Funde der Prüfung stehen in der Antwort, in beiden Sprachen mit eigenem Text; der Wert kann keine Marke einschleusen. — Beleg: Eigene Proben
- [x] **AC-7:** `antwort_vorbereiten` zeigt Mail, festen Empfänger, Stil und bis zu 3 frühere Mails des Betreibers an diese Person, fremde Inhalte zwischen Marken, nichts Verborgenes. — Beleg: AC-7 belegt: Mail, Empfaenger, Stil
- [x] **AC-8:** Senden gibt es im Konnektor nicht: Kein Werkzeug sendet, und über den Konnektor-Schlüssel sind die Web-Routen für Entwürfe gesperrt (nur Sitzung). — Beleg: Eigene Proben

## Dialog

### Runde 1
**Adversary:**
Lauf: tests/test_entwuerfe_web.py, test_konnektor.py, test_antwort_konnektor.py, test_texte.py, test_entwuerfe.py: 166 passed, 1 failed (test_entwuerfe_web.py::test_konnektor_erreicht_entwuerfe_nicht, Zeile 122: Verbotsliste "antwort" trifft jetzt die neuen Werkzeuge). Der Gesamtlauf blieb an einem fremden haengenden aktualisieren.sh-Test (nicht diese Aenderung) stehen; vorher: 539 passed, 267 skipped bis zum ersten Fehler (-x).
Eigene Proben (erfundene Daten, Probe-Datei danach geloescht): Empfaenger/Kopie/Konto/Betreff/Anhang-Felder -> eingabe; Belege [] / 21 / unbekannt / verborgen -> abgelehnt, kein Entwurf; Fund-Werte mit Marken -> Marken zu eckigen Klammern, einzeilig; IBAN kompakt gespeichert, Vierergruppen sind reine Anzeige (AC-6 ok, im Text steht keine Marke); nachricht als "1"/True abgelehnt; verborgene Mail meldet sich wie unbekannt (speicher.nachricht fuer_claude zuerst).
Befund F001 (HIGH, regression): bestehender Test test_entwuerfe_web.py:122 schlaegt fehl; Entwickler hat nur test_konnektor.py angepasst, diesen Test uebersehen.
Befund F002 (MEDIUM): antwort_vorlagen (speicher.py:2082ff) filtert nicht nach Zeit: eine Mail des Betreibers mit Datum 2035 (nach der beantworteten Mail) erscheint als "Fruehere Mails". Spec sagt "frühere" und "neueste zuerst"; ob "frueher als die beantwortete Mail" gemeint ist, ist Auslegung (siehe Klarstellung F004).
Befund F003 (zu Frage 1, LOW): Aenderung des Tests test_kein_werkzeug_aendert_ausnahmen_gruppen_oder_zugaenge (antwort aus Verbotsliste) ist berechtigt: die Spec verlangt Werkzeuge namens antwort_*; die Gesamtmenge ist weiter exakt geprueft. Aber dieselbe Aenderung fehlt in test_entwuerfe_web.py (F001).
F004 (LOW, Spec-Klarstellung noetig): Soll antwort_vorlagen nur Mails vor der beantworteten Mail liefern?
Zu Frage 2: IBAN in Vierergruppen ist reine Darstellung (speicher speichert kompakt), Test fordert genau das; ok.
**Implementierer:** (nicht beteiligt)

### Runde 2
**Adversary:** Zweite Probe: Funde, Sperren (automatisch, verborgen), Tageshoechstzahl und Ersetzen sind durch Tests und Probe belegt; Schreiben an der Quelle: antwort_vorlagen und antwort_vorbereiten nur SELECT, Leseprotokoll vermerkt beide Aufrufe.
**Implementierer:** (nicht beteiligt)

### Runde 3
**Adversary:** Nachpruefung: F001 behoben (test_entwuerfe_web.py:122 prueft nur noch "send"); F002 behoben (speicher.py antwort_vorlagen: n.zeit < Zeit der beantworteten Mail, Test test_vorbereiten_zeigt_keine_spaetere_mail_des_betreibers); F004 geklaert (Spec AC-7 "früher als die beantwortete Mail"). Lauf der betroffenen Dateien: 168 passed, 0 failed. AC-7 belegt: Mail, Empfaenger, Stil, bis zu 3 fruehere Mails, Marken, nichts Verborgenes (_FUER_CLAUDE in der Abfrage).
**Implementierer:** F001, F002, F004 behoben.

## Herkunft der Vorbedingungen

kein Sprachprofil konfiguriert (`precondition_origins.default_lang`)

## Verdict

VERDICT: VERIFIED

F001, F002, F004 behoben und nachgeprueft; 168 passed, 0 failed; 8/8 ACs bewiesen.


Finding F001:
  ID: F001
  Severity: HIGH
  Category: regression
  Code reference: tests/test_entwuerfe_web.py:122
  Description: Test fordert, dass kein Werkzeugname "antwort" enthaelt; die neuen Werkzeuge verletzen das, Test rot.
  Spec requirement: Definition of Done — alle betroffenen Tests gruen
  Conflict: 1 failed, 166 passed in den betroffenen Dateien
  Remediation: Test auf "send"/"entw" ohne "antwort" anpassen (Gesamtmenge ist in test_konnektor.py schon exakt geprueft)

Finding F002:
  ID: F002
  Severity: MEDIUM
  Category: spec_violation
  Code reference: inbox/speicher.py:2082
  Description: antwort_vorlagen filtert nicht nach Zeit; eine spaetere Mail des Betreibers (Datum 2035) erscheint als frühere Mail.
  Spec requirement: AC-7 — bis zu 3 frühere Mails des Betreibers an diese Person
  Conflict: nicht frühere Mails werden angezeigt (Probe)
  Remediation: n.zeit < beantwortete Mail oder Spec klarstellen (F004)

Finding F004:
  ID: F004
  Severity: LOW
  Category: spec_violation
  Code reference: inbox/konnektor.py:497
  Description: Spec-Klarstellung nötig: Bedeutet "frühere Mails" früher als die beantwortete Mail?
  Spec requirement: AC-7
  Conflict: Auslegung
  Remediation: Spec praezisieren

Confirmation:
  AC: AC-1
  Code reference: inbox/konnektor.py:595
  Evidence: Schema additionalProperties false, Probe lehnt alle Felder ab
  Status: CONFIRMED

Confirmation:
  AC: AC-6
  Code reference: inbox/texte_de.py:250
  Evidence: Fund-Werte laufen durch _kopf (konnektor.py:491), Marken entfernt; Probe bestaetigt
  Status: CONFIRMED

Confirmation:
  AC: AC-5
  Code reference: inbox/texte_en.py:164
  Evidence: gesperrt_entwurf in beiden Sprachen; Sperren in speicher.entwurf_anlegen
  Status: CONFIRMED

Confirmation:
  AC: AC-4
  Code reference: tests/test_konnektor.py:187
  Evidence: Werkzeugliste und Menge exakt geprueft; Ersetzen im Test AC-4 gruen
  Status: CONFIRMED

Confirmation:
  AC: AC-8
  Code reference: docs/sicherheit.md:1
  Evidence: kein sendendes Werkzeug; Entwurfsrouten mit Konnektor-Schluessel 401
  Status: CONFIRMED

Confirmation:
  AC: AC-3
  Code reference: docs/konnektor.md:1
  Evidence: Empfaenger aus n["von"], kein Eingabefeld; Test gruen
  Status: CONFIRMED

Confirmation:
  AC: AC-2
  Code reference: docs/datenmodell.md:1
  Evidence: Probe: Belege [] / 21 / unbekannt / verborgen abgelehnt, kein Entwurf
  Status: CONFIRMED

Aenderung ohne Befund: docs/umsetzung.md:1
Code reference: inbox/konnektor.py:1
Code reference: inbox/speicher.py:1
Code reference: inbox/texte_de.py:1
Code reference: inbox/texte_en.py:1

## Geprüfte Dateien

- sha256:f2fc3a11d289d234ea8b57972b51080d626cc0e972d305f7b8eaf8cbc8dceb9a  docs/datenmodell.md
- sha256:7ae2fcef80a06d190e4162ed6108366551f788e473100726a6d846eccf14c340  docs/konnektor.md
- sha256:1e072b9123b2a355b5e0414c45a7146cbbb9bfac3a84c758f11cd7c7ca1b8628  docs/sicherheit.md
- sha256:ba074e17a6ff25dd0ef049a2e7da9d228c9fec2017a7756f173e551e42139ecd  inbox/konnektor.py
- sha256:9c0b3c5f79c37a457e2afe0f7a2135d80e3fcf8c6b1a3778c0870d14933ac733  inbox/speicher.py
- sha256:1bb910a4aee1ec7e64d86ad30ae1c08a59321af13347ba30968401945cbed2c0  inbox/texte_de.py
- sha256:501d460414826b7cd4ac8916f0e40617b5effbf758c02ea9599c013f6f6fab5d  inbox/texte_en.py
- sha256:d72f77bc28a9cf56311b0b525eb26e25579dbfde1882cd4af2f448a000453973  tests/test_entwuerfe_web.py
- sha256:d2d59a17f3de33e1e5b3972a06bc78500be0db5432d00da523c97ed1e07bd91c  tests/test_konnektor.py

## Prüfbasis

- base: 55dafa10c225731ef45f10e70e978a8ad05e48a6
- blob:845fc2a3533c0b473d6490864c81ce9862359bb4  docs/datenmodell.md
- blob:fda915ead529fa7e8a22364dcd35e9bbf61731dc  docs/konnektor.md
- blob:e01496bfc92a326c64220bfb1fff3ad9b22586fb  docs/sicherheit.md
- blob:9b92e43a524ec896d7a24103f9a64461b814d767  inbox/konnektor.py
- blob:c98e7832f0cf3f3daa39a8b0d051281aec8e038e  inbox/speicher.py
- blob:6482395fdb8e45d9b3727dda72918c9565f63164  inbox/texte_de.py
- blob:7e69c3c0a17ca61d1c798b889264ee176b2c6282  inbox/texte_en.py
- blob:25961a340ca7ed48236dd22ee4cdd9a80c57acca  tests/test_entwuerfe_web.py
- blob:894c50edd22c8c85f1246be029cb35726e514439  tests/test_konnektor.py
- fp:985fa16970a09d4a7f2cf6acde14673622e03881c5705fc275cf96e79a0051c4  docs/datenmodell.md
- fp:b1af44bad3ffab6e71d68773e49b034b664e771b23bdd051b304d2c0923311f3  docs/konnektor.md
- fp:81a74097b9318d0fb44b3bf891b1336c0eb34cb6acd1baae43ba9a6806ca5dcf  docs/sicherheit.md
- fp:a9790ed8e7687fbe713b78c4a0925d26d9f5935e138e18b166fe1f9f413dc17b  inbox/konnektor.py
- fp:78cf05f7d1d0516542743095921b53ca0bb8afd9270999308db8be6ddb363fa4  inbox/speicher.py
- fp:c03b8553e0128af8b7a053ce082c4b6f0d37584e8cc1473106b783642693a63a  inbox/texte_de.py
- fp:69d64ff11f405cb85bc6a60f9ba0f9b9d678260fa6c68bc552444d7357e57b50  inbox/texte_en.py
- fp:e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855  tests/test_entwuerfe_web.py
- fp:a92b24f6e8d4a6285542c194d35413a30a3c49effd6c93bcf2ae2b5444b3ce0f  tests/test_konnektor.py

## Geprüfte Dateien

- sha256:da3bbc1daeb5efa92f65b1aaef54f2a4cbffc329b83e28d4756115572c60368d  docs/datenmodell.md
- sha256:7ae2fcef80a06d190e4162ed6108366551f788e473100726a6d846eccf14c340  docs/konnektor.md
- sha256:1e072b9123b2a355b5e0414c45a7146cbbb9bfac3a84c758f11cd7c7ca1b8628  docs/sicherheit.md
- sha256:ba074e17a6ff25dd0ef049a2e7da9d228c9fec2017a7756f173e551e42139ecd  inbox/konnektor.py
- sha256:84e17e1d6c1f75d15993d335394dc0cf09b8c9efd01e62c976ca8753b20f6429  inbox/speicher.py
- sha256:1bb910a4aee1ec7e64d86ad30ae1c08a59321af13347ba30968401945cbed2c0  inbox/texte_de.py
- sha256:501d460414826b7cd4ac8916f0e40617b5effbf758c02ea9599c013f6f6fab5d  inbox/texte_en.py
- sha256:71ec70a8517b39d6809bf739dcd5690b8fadeea86e0fa0651c250c0e184a4df3  tests/test_entwuerfe_web.py
- sha256:d2d59a17f3de33e1e5b3972a06bc78500be0db5432d00da523c97ed1e07bd91c  tests/test_konnektor.py

## Prüfbasis

- base: 55dafa10c225731ef45f10e70e978a8ad05e48a6
- blob:7054c88adc42fee6fa53ad7b7752c3e8aa12b381  docs/datenmodell.md
- blob:fda915ead529fa7e8a22364dcd35e9bbf61731dc  docs/konnektor.md
- blob:e01496bfc92a326c64220bfb1fff3ad9b22586fb  docs/sicherheit.md
- blob:9b92e43a524ec896d7a24103f9a64461b814d767  inbox/konnektor.py
- blob:5f23bb16808fdaea490560f9f8d2bb7feab25d77  inbox/speicher.py
- blob:6482395fdb8e45d9b3727dda72918c9565f63164  inbox/texte_de.py
- blob:7e69c3c0a17ca61d1c798b889264ee176b2c6282  inbox/texte_en.py
- blob:a762a87658e3cde6088504ca8423fc7164e34358  tests/test_entwuerfe_web.py
- blob:894c50edd22c8c85f1246be029cb35726e514439  tests/test_konnektor.py
- fp:be51efa5eaaa67f8dd34faf1cf1d879f9147067224f620280c46aec5496d4c53  docs/datenmodell.md
- fp:b1af44bad3ffab6e71d68773e49b034b664e771b23bdd051b304d2c0923311f3  docs/konnektor.md
- fp:81a74097b9318d0fb44b3bf891b1336c0eb34cb6acd1baae43ba9a6806ca5dcf  docs/sicherheit.md
- fp:a9790ed8e7687fbe713b78c4a0925d26d9f5935e138e18b166fe1f9f413dc17b  inbox/konnektor.py
- fp:cfe1a3d25cdfc900ca28dd0c2c143290599ea3cc9ce9f5e59d48acab592075d4  inbox/speicher.py
- fp:c03b8553e0128af8b7a053ce082c4b6f0d37584e8cc1473106b783642693a63a  inbox/texte_de.py
- fp:69d64ff11f405cb85bc6a60f9ba0f9b9d678260fa6c68bc552444d7357e57b50  inbox/texte_en.py
- fp:9637d71c54afe1b4909798a85567525a4a34236239cb1619f1741e609b229e01  tests/test_entwuerfe_web.py
- fp:a92b24f6e8d4a6285542c194d35413a30a3c49effd6c93bcf2ae2b5444b3ce0f  tests/test_konnektor.py

## Geprüfte Dateien

- sha256:da3bbc1daeb5efa92f65b1aaef54f2a4cbffc329b83e28d4756115572c60368d  docs/datenmodell.md
- sha256:7ae2fcef80a06d190e4162ed6108366551f788e473100726a6d846eccf14c340  docs/konnektor.md
- sha256:1e072b9123b2a355b5e0414c45a7146cbbb9bfac3a84c758f11cd7c7ca1b8628  docs/sicherheit.md
- sha256:ba074e17a6ff25dd0ef049a2e7da9d228c9fec2017a7756f173e551e42139ecd  inbox/konnektor.py
- sha256:f1a971e3d7d2c0288470e43a1b81ed205e9c2ef05ae2bed04e7366e584b3b88a  inbox/speicher.py
- sha256:1d6740195998db191eda9b831330d0d3ffa11043c6dcf3b187ad24f042e747c2  inbox/texte_de.py
- sha256:d539e705b291a01e9dd7e698412735261fc2b72836e2bad47736cc6337dedcdf  inbox/texte_en.py
- sha256:71ec70a8517b39d6809bf739dcd5690b8fadeea86e0fa0651c250c0e184a4df3  tests/test_entwuerfe_web.py
- sha256:d2d59a17f3de33e1e5b3972a06bc78500be0db5432d00da523c97ed1e07bd91c  tests/test_konnektor.py

## Prüfbasis

- base: 20af6a1d293ce41fa5e579f977128105ac21cab7
- blob:7054c88adc42fee6fa53ad7b7752c3e8aa12b381  docs/datenmodell.md
- blob:fda915ead529fa7e8a22364dcd35e9bbf61731dc  docs/konnektor.md
- blob:e01496bfc92a326c64220bfb1fff3ad9b22586fb  docs/sicherheit.md
- blob:9b92e43a524ec896d7a24103f9a64461b814d767  inbox/konnektor.py
- blob:47668d972cdf15a802fb6276caf955a5b15ab4a4  inbox/speicher.py
- blob:5320f6bc22f1450de7f562b9030bd72eb62ad4af  inbox/texte_de.py
- blob:be4c77f8d8a9f0cf6837b1264c9ab99104a735a5  inbox/texte_en.py
- blob:a762a87658e3cde6088504ca8423fc7164e34358  tests/test_entwuerfe_web.py
- blob:894c50edd22c8c85f1246be029cb35726e514439  tests/test_konnektor.py
- fp:be51efa5eaaa67f8dd34faf1cf1d879f9147067224f620280c46aec5496d4c53  docs/datenmodell.md
- fp:b1af44bad3ffab6e71d68773e49b034b664e771b23bdd051b304d2c0923311f3  docs/konnektor.md
- fp:81a74097b9318d0fb44b3bf891b1336c0eb34cb6acd1baae43ba9a6806ca5dcf  docs/sicherheit.md
- fp:a9790ed8e7687fbe713b78c4a0925d26d9f5935e138e18b166fe1f9f413dc17b  inbox/konnektor.py
- fp:cfe1a3d25cdfc900ca28dd0c2c143290599ea3cc9ce9f5e59d48acab592075d4  inbox/speicher.py
- fp:c03b8553e0128af8b7a053ce082c4b6f0d37584e8cc1473106b783642693a63a  inbox/texte_de.py
- fp:69d64ff11f405cb85bc6a60f9ba0f9b9d678260fa6c68bc552444d7357e57b50  inbox/texte_en.py
- fp:9637d71c54afe1b4909798a85567525a4a34236239cb1619f1741e609b229e01  tests/test_entwuerfe_web.py
- fp:a92b24f6e8d4a6285542c194d35413a30a3c49effd6c93bcf2ae2b5444b3ce0f  tests/test_konnektor.py
