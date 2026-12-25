# Adversary Dialog — kurzfassung-eingang
Spec: docs/specs/fast/eingang-kurzfassung.md
Datum: 2026-12-25 21:49

## Checkliste
- [x] **AC-1:** Protokoll mit und ohne Fehlerzeile ergibt die richtige Zusammenfassung (Zeilen, Fehler, erste Fehlerzeile) und Marke; auch wenn die Stufen in einer Zeile stehen; ein normaler Text mit „Info:“ im Satz ist kein Protokoll.
- [x] **AC-2:** Kurzer Chat steht wörtlich, langer gekürzt (≤ 140); lange Mail wird „Betreff · erster Satz“ ohne Anrede und Zitat; doppelter Betreff entfällt.
- [x] **AC-3:** Marken: Fehlerwort nur bei Meldungen, Frage nur bei eingehender Frage in direkter Unterhaltung.
- [x] **AC-4:** `kurzfassung.claude` erscheint mit Zusammenfassung von Claude, verschwindet nach „Stimmt nicht“ und fehlt bei für Claude ausgenommenem Beleg; Antwortform bei Bereichen und Eingang enthält `kurzfassung`.
- [x] **AC-5:** Messung zählt Zeilen, mit Claude, verworfen und die Anteile richtig; Route nur mit Sitzung.
- [x] **AC-6:** Browser-Durchlauf (Rechner und Handy, hell): Zeile zeigt Kurzfassung statt Rohtext, kein doppelter Betreff, „Stimmt nicht“ fällt auf die Regel-Fassung zurück.

## Dialog

### Runde 1
**Adversary:** Unabhängiger Validator (nur lesend). Lauf von test_kurzfassung, test_texte, test_oberflaeche_eingang: 47 bestanden, 14 übersprungen (Firefox fehlt), 0 fehlgeschlagen. Eigene Proben zu AC-1 bis AC-5 und XSS, Schutz ausgenommener Belege, Textkatalog, Quelle unverändert: nichts gebrochen. Befund F001 (LOW): Fehlerzeile ohne Text ergibt „Protokoll, 2 Zeilen: 1 Fehler – “ mit hängendem Gedankenstrich. F002 (LOW): Firefox-Läufe in dieser Umgebung übersprungen. VERDICT: VERIFIED.
**Implementierer:** Beweise: Code reference: inbox/regeln.py:459 (_protokoll), Code reference: inbox/regeln.py:503 (kurzfassung), Code reference: inbox/speicher.py:2706 (_kurzfassung_claude), Code reference: inbox/speicher.py:2713 (kurzfassung_messung), Code reference: inbox/dienst.py:1030 (Route), Code reference: inbox/oberflaeche/app.js:177 (kurzZeigen), Code reference: inbox/texte_de.py:361, Code reference: inbox/texte_en.py:361. F001 behoben (Baustein web.kurz.protokoll_fehler_ohne_text, Test test_protokoll_fehlerzeile_ohne_text, Commit nach Runde 1).

### Runde 2
**Adversary:** Nachprüfung durch den Validator: 48 bestanden, 14 übersprungen (Firefox), 0 fehlgeschlagen. Proben leer, gemischt, Leerzeichen, Zeitstempel ohne Text, mehrere Stufen in einer Zeile: kein Bruch. node-Probe von kurzText bestätigt den neuen Zweig ohne Gedankenstrich. F001 behoben. Neu F003 (LOW, nicht blockierend): der app.js-Zweig hat keinen Browsertest, und der neue Schlüssel steht nicht in test_texte_in_beiden_sprachen. VERDICT: VERIFIED.
**Implementierer:** F003 ist dokumentiert, nicht blockierend; F002 ist eine Umgebungslücke, die Firefox-Läufe laufen in CI. Code reference: inbox/oberflaeche/app.js:160, Code reference: inbox/texte_de.py:368.

## Belege

Code reference: inbox/regeln.py:503
Code reference: inbox/speicher.py:2706
Code reference: inbox/speicher.py:2713
Code reference: inbox/dienst.py:1030
Code reference: inbox/oberflaeche/app.js:177
Code reference: inbox/texte_de.py:361
Code reference: inbox/texte_en.py:361

## Herkunft der Vorbedingungen

Keine Vorbedingungen aus unbekannter Herkunft: Eingaben der Tests sind erfundene Daten aus den Fixtures.


## Verdict: VERIFIED

## Geprüfte Dateien

- sha256:9ded7dcc302d1f32bb7acb115525a09ae340cf937e1fb609bcba330dc8a71069  inbox/dienst.py
- sha256:9228a8e13f2b14b053bc535b5c80bedbf1c0046e91fd192c0d7361da2196ce36  inbox/oberflaeche/app.js
- sha256:1e81b2704196eabfb92ce24478855ac04f02b5a03d52075e794373854f3a49ea  inbox/regeln.py
- sha256:60b9e2de5b74695e0f454ab7303446fd58e47737fb432a53e72d8aecad5a590e  inbox/speicher.py
- sha256:3dd3c4db0de92a1a5c1175ee3a1956e87916625bdf77ba6cceb1a0f8c9d39c96  inbox/texte_de.py
- sha256:aaeb7f2fd38c4de626d4c76259d36fa072899adf76a85fe684af96be6a7981c9  inbox/texte_en.py

## Prüfbasis

- base: 0be7ad6bffde638b92dde1d3705d9c1531c83503
- blob:7eab8715d09031d45815e6565089d0c34a1a3d91  inbox/dienst.py
- blob:02220e3d2942fe4c04f49e92485d812b50b4f0a5  inbox/oberflaeche/app.js
- blob:6035ac8c7b30d1a2a649dc687b590973f09e6844  inbox/regeln.py
- blob:6817f906245aa481733ad40adaddb9562ba3879f  inbox/speicher.py
- blob:395e0ecd73c2c0de7c93f5588e3157fcc247e8e0  inbox/texte_de.py
- blob:cddc0977176c7d60c95a5a922a6ae5105f77e24c  inbox/texte_en.py
- fp:22605b942f53beb8ea57955451962374dc2f2dcdfbb1eabc9ed1b2c44925764a  inbox/dienst.py
- fp:9a98e0f28173e4f0a40372746cc61dfbf0293617c1c330656b379e72982f7585  inbox/oberflaeche/app.js
- fp:6cc120dc8fd4fed1bb13af6234bcfbfa31a650de1c6e62e9f38356c0c8dc43d1  inbox/regeln.py
- fp:497c0f1602d752f69277caf19ade2a641ed726c9ba05d75cedd23137e0164cbc  inbox/speicher.py
- fp:31a8ac90c8b0aa4dfa99d7382f696a65a7947ba52a3f284bff4d56c0e3bcef5b  inbox/texte_de.py
- fp:79b6a66c5cbf15e80baa36b1cc5b2772fc4e1b6df9b647900f12ca73e897a2ce  inbox/texte_en.py
