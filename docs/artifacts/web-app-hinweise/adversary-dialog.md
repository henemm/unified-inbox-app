# Adversary Dialog — web-app-hinweise
Spec: docs/specs/fast/web-app-hinweise.md
Datum: 2026-12-24 15:56

## Checkliste
- [x] AC-1: Die Leiste zeigt höchstens eine Meldung (Ohne Netz vor Neue Version), hat keinen Schließen-Knopf, schiebt den Inhalt nach unten und hat `role=status` nur, solange sie gefüllt ist.
- [x] AC-2: Karten: höchstens zwei, Achtung zuerst, Gleiches gebündelt; Achtung `role=alert`, Hinweis `role=status`; „Noch einmal“ ruft die Aktion auf.
- [x] AC-3: Die Zeile am Ort zeigt Fehler, Erledigt oder Hinweis; eine neue ersetzt die alte.
- [x] AC-4: Die Rückfrage setzt den Fokus auf „Abbrechen“, Escape bricht ab und gibt den Fokus zurück; Rot nur bei endgültig.
- [x] AC-5: Die Leerstelle zeigt Text, Tipp und Weg.
- [x] AC-6: Der gesperrte Knopf bleibt fokussierbar, sein Klick löst nichts aus, „Nur mit Netz“ hängt per `aria-describedby` daran; Entsperren stellt alles zurück.
- [x] AC-7: Die drei Mitteilungstexte gibt es auf Deutsch und Englisch.
- [x] AC-8: Leiste und Karten bestehen die Kontrastprüfung hell und dunkel in allen drei Browsern, am Handy und am Rechner.

## Dialog

### Runde 1
**Adversary:** Alle acht Punkte geprüft (Teilagent implementation-validator, nur Spec und Code gelesen; 31 Tests grün, Gesamtlauf 1658 grün). Angriffe ohne Befund: HTML-Einschleusung (nur textContent), Auslieferung von /hinweise.js, Initialisierung nach Katalog, doppeltes sperren/entsperren, doppeltes setzen, fehlende Übersetzungsschlüssel.
Code reference: inbox/oberflaeche/hinweise.js:56 (AC-1 Leiste, eine Meldung, role nur gefüllt)
Code reference: inbox/oberflaeche/hinweise.js:75 (AC-2 Karten, höchstens zwei, Achtung zuerst)
Code reference: inbox/oberflaeche/hinweise.js:99 (AC-3 Zeile am Ort ersetzt die alte)
Code reference: inbox/oberflaeche/hinweise.js:115 (AC-4 Fokus auf Abbrechen, Escape gibt Fokus zurück)
Code reference: inbox/oberflaeche/hinweise.js:132 (AC-5 Leerstelle)
Code reference: inbox/oberflaeche/hinweise.js:143 (AC-6 gesperrter Knopf, aria-disabled)
Code reference: inbox/oberflaeche/app.js:1168 (setzeTexte nach Katalog)
Code reference: inbox/seiten.py:21 (Auslieferung /hinweise.js)
Code reference: inbox/texte_de.py:1 (AC-7 Texte de)
Code reference: inbox/texte_en.py:1 (AC-7 Texte en)
Befunde nur LOW: F001 vorsatz ohne Katalog (hinweise.js:41), F002 unbekannter Anlass liefert leer (hinweise.js:177), F003 nachträgliche role an Ortzeile (hinweise.js:101), F004 Schließen der Rückfrage nach „ja“ bleibt beim Aufrufer (hinweise.js:127); alle für Teil B vermerkt, keiner blockierend.
**Implementierer:** Keine Änderung nötig; F001–F004 gehen als Hinweise ins Folge-Issue Teil B.

### Runde 2
**Adversary:**
**Implementierer:**

## Herkunft der Vorbedingungen

<!-- vom Prüfer auszufüllen, siehe `precondition_origins.py` -->

## Verdict
**VERIFIED** (unabhängiger Teilagent implementation-validator, Befunde nur LOW)

## Geprüfte Dateien

- sha256:a3435fbf9c6e2694ed8f016b636596742cc0fb944b9692ec56b53aac01b0fcbf  inbox/oberflaeche/app.js
- sha256:3f12f5c57c15477d6141d2d0b1f5f692835b1e41b117085eb6580227b5162959  inbox/oberflaeche/hinweise.js
- sha256:9a3f7b2be23bf158dcc040622498bfae79b3a5244ef75ad2f31852f1b4fe16cb  inbox/seiten.py
- sha256:5afa9b6f5bcbe1def9eaaf9c58f70a6517598bfa0e3e8f1a4f0e4f7362cb6b7c  inbox/texte_de.py
- sha256:45be6b984f32612e314b3aa96cb234cd80d1cdfb136cb45dc3b35919317d2fa7  inbox/texte_en.py

## Prüfbasis

- base: 6bfaf42e65c37e7c2cc0ebff1d73103e5acd1ce5
- blob:43b31d2a8857feaf3b58d7930ed877d6169ee801  inbox/oberflaeche/app.js
- blob:1e83a8efa1f9e27957d24dc083c64c921b839e1a  inbox/oberflaeche/hinweise.js
- blob:437412ee926879139f117b0040d10d414a5ee9cd  inbox/seiten.py
- blob:0e45990ee031ec78ed59aa152ed1c2f7da44d7a8  inbox/texte_de.py
- blob:2dde2349804c927336f172e12ddbe7ffa73a7b69  inbox/texte_en.py
- fp:41749c743df1a74863ea68b6af8829c21112adf1bbb61360ee965fc43da73539  inbox/oberflaeche/app.js
- fp:287be5560096d1f583c9e284cf4d08e1fbb78745503ea4b92a5b7e5ce16c8d90  inbox/oberflaeche/hinweise.js
- fp:f9a4682ebfe377df10d12f723515c73a45b39376539069cfc1b6e89cd063f1b7  inbox/seiten.py
- fp:ddb28e3cba6d3a86f1c634a62f9ba0c3f001b654fb40554eccd70c3f4dab3ae2  inbox/texte_de.py
- fp:b5f49ae1640e32708b1f77d1838e1988b4673ba9838a103a8486072ea1d36e43  inbox/texte_en.py
