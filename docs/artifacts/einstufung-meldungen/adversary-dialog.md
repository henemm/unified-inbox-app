# Adversary Dialog — einstufung-meldungen
Spec: docs/specs/fast/einstufung-meldungen.md
Datum: 2026-12-25

## Checkliste
- [x] AC-1: Bericht/Notiz an sich selbst, Mail an mehrere, fremde ähnliche Adresse — PROVEN
- [x] AC-2: Dienst-Absender und ähnlich lautende Menschen — PROVEN
- [x] AC-3: an_mich nicht Persönlich, keine Person — PROVEN

## Dialog

### Runde 1
**Adversary:** Probeläufe mit erfundenen Adressen: Groß-/Kleinschreibung, Blindkopie, Gesendet, fremde ähnliche Domains, Kennzeichen-Vorrang, Dienst-Namen und Menschen-Namen (alert.hansen, alertsx, monitoring2). Volle Suite 2030 grün.
Code reference: inbox/regeln.py:505
Code reference: inbox/regeln.py:537
Code reference: inbox/mail.py:347
**Implementierer:** Alle Fälle durch Tests in tests/test_regeln.py, tests/test_mail.py abgedeckt.

### Runde 2
**Adversary:** Regressionen: UNTERHALTUNG_ARTEN, Datenbank-Prüfung, Konnektor-Enum, Textkatalog DE/EN, alte Aufrufe ohne eigene. Befunde: F001 (eigene=None wirft, LOW, Standard ist ()), F002 (App-Versand an sich selbst bleibt direkt, LOW, senden.py nicht im Scope; als Folge-Issue), F003 (gefälschter Absender im Eingang wird an_mich, LOW, bleibt unter Übrige auffindbar, gewollt).
Code reference: inbox/speicher.py:2164
Code reference: inbox/konnektor.py:459
Code reference: inbox/abruf_mail.py:208
Code reference: inbox/texte_de.py:14
Code reference: inbox/texte_en.py:14
Code reference: inbox/speicher.py:486
**Implementierer:** Keine Änderung nötig; F002 wird als Folgeaufgabe festgehalten.

## Herkunft der Vorbedingungen

Keine neuen Vorbedingungen; eigene Adressen stammen aus den Kontoeinstellungen (zugang.adressen).

## Verdict
VERDICT: VERIFIED

## Geprüfte Dateien

- sha256:af2be65334e65840fd0246be582ac184ae73acd3a88c62b74a791159f01b77ad  inbox/abruf_mail.py
- sha256:7702655b9bdaa233f8853fa864d0b36dca3b24994f43dd58f2a3214a5062be25  inbox/konnektor.py
- sha256:28346a82e7f5d195517bd729597db1b741732491ae78d36565ad00414ec9e621  inbox/mail.py
- sha256:76733f042a485be35b1a6c0f50f60c802fdbf9daffe139c70038cce17b9d6b73  inbox/regeln.py
- sha256:b35014aab9eda4648fe91e21f6b425dc6d56c2a2720f8d38a8403ba07d47d597  inbox/speicher.py
- sha256:514db9c03272e9e36e362cd20607708cbd6fd21a60b1273c371d73f51b661bbd  inbox/texte_de.py
- sha256:5567cba0f3cb0334b20c8c64012dac13ec96a3e951b9b998ca76a70382ee0814  inbox/texte_en.py

## Prüfbasis

- base: 943bc48b2473e3b5ed49830e5b509d765927a719
- blob:aaaa5bcf87aa98fc81075a09a3f0ac4329bad5d9  inbox/abruf_mail.py
- blob:f43cfa5ce43321f591963a1e02f1026af938cf6f  inbox/konnektor.py
- blob:8c88d2621fa3e2ade5258ba6bcdf053c4d235d42  inbox/mail.py
- blob:8ac9e2679475f21c54328ee8c3063c34ef5699cf  inbox/regeln.py
- blob:7525818651a5465260c58fc2b9955889ac543681  inbox/speicher.py
- blob:2442a3000c92e6dafd5aa6839a9514111aed7b7e  inbox/texte_de.py
- blob:b63c6e5ed6da6704dda1c3c09b72892ccf66b0ce  inbox/texte_en.py
- fp:fe239db06bf17462253689e40fbbab5e4916f63575d11a3b453f5c1eca30599f  inbox/abruf_mail.py
- fp:e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855  inbox/konnektor.py
- fp:3772c5de73c9ac82419f557d91ee1abed9e35bf5c6656121cf4ea8bf4bcfa96c  inbox/mail.py
- fp:4beeb5442fcf064b5a4c71753c7d0cbc7f5da44cbb0ac277043bedb4c8382d1a  inbox/regeln.py
- fp:07034a1c5fbce975de1ea91a6fc5f7d916f78af6a6909f7b993bc0c8c0248481  inbox/speicher.py
- fp:e68c805712abf863256ce32a2d855fd837061fa3487c61716331af7012ed22f7  inbox/texte_de.py
- fp:21c3b617e25f2980743f7f7c11320dd6afdf92be4a2a476a3ba4ede43a63b5d7  inbox/texte_en.py
