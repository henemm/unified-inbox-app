# Mini-Spec: Einstufung von Berichten und Dienst-Alarmen (#174)

Teil von #107 (Schritt 4: Regeln nachbessern). Nur erfundene Daten.

## Scope

Dateien: `inbox/regeln.py` (`mail_einstufen`), `inbox/mail.py`, `inbox/abruf_mail.py` (eigene Adressen durchreichen), `inbox/texte_de.py`, `inbox/texte_en.py`, `docs/datenmodell.md`, Tests.

## Was gebaut wird

1. **Neue Art `an_mich`** (ausdrücklich so im Issue #174: „Mail von einer eigenen Kennung nur an eigene Kennungen → eigene Art (etwa `an_mich`): nie Persönlich, nie Wartet auf dich/Du wartest. Notizen an sich selbst bleiben auffindbar.“): Mail von einer eigenen Adresse nur an eigene Adressen (Notiz an sich selbst, Bericht eines eigenen Skripts). Sie ist nie „Persönlich“, nie „Wartet auf dich“/„Du wartest“ und liefert keine Person. Sie bleibt über die Art-Auswahl und unter „Übrige“ auffindbar. Kennzeichen für automatische Mails und Listen-Kennzeichen gehen vor. Gilt auch für Mails aus „Gesendet“.
2. **Dienst-Absender:** Ein Absender, dessen ganzer Name vor dem „@“ (ohne Trennzeichen) `alert(s)`, `alarm(s)`, `notification(s)`, `notify`, `monitor`, `monitoring` oder `mailer` lautet, ist `automatisch`. Namen echter Menschen (`alert.hansen`) bleiben persönlich.
3. Weitere Kennzeichen (`Feedback-ID`, `X-Mailer` …) werden erst nach der Messung an der echten Stichprobe (#107) aufgenommen.

## Acceptance Criteria

- AC-1: Tests für Bericht an sich selbst, Notiz an sich selbst, Mail an mehrere (bleibt direkt) und fremde ähnliche Adresse (bleibt direkt).
- AC-2: Tests für Dienst-Absender und ähnlich lautende Menschen.
- AC-3: `an_mich` zählt nicht zu Persönlich und erzeugt keine Person.

## Test Plan

`tests/test_regeln.py` (Einstufung mit eigenen Adressen, Dienst-Absender, Art `an_mich` kein Kontakt), `tests/test_mail.py` (ganze Mail, auch aus „Gesendet“), `tests/test_persoenlich.py` (nicht Persönlich). Erst rot, dann grün; danach der ganze Lauf.

## Definition of Done

Alle Tests grün, Doku (`docs/datenmodell.md`) und Textkatalog (Deutsch und Englisch) aktuell, Leitstand benachrichtigt, damit die Server-Sitzung zu #107 erneut misst.
