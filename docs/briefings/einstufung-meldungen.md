---
spec_file: docs/specs/fast/einstufung-meldungen.md
spec_sha256: aa9d8803e3152e2821581020fe2ffaaa8951bf39d59bd3be214047df5c440321
spec_frozen_sha256: 196281e84a49638388e21ce2edb6834cbd79e0277ca7cc421aae01152c186c2b
---

# PO-Briefing: einstufung-meldungen

- **Spec:** docs/specs/fast/einstufung-meldungen.md
- **Issue:** #174
- **Erstellt:** 2026-12-25

## Was gebaut wird

Berichte an die eigene Adresse und Alarme von Überwachungsdiensten erscheinen nicht mehr unter „Persönlich“.

## Sichtbare Änderung

- **Heute:** Ein Bericht deines Skripts von dir an dich oder ein Alarm von „monitoring@…“ steht unter „Persönlich“.
- **Danach:** Der Bericht bekommt eine neue Art „an mich“, der Alarm gilt als automatische Mail. Beide sind nie „Persönlich“ und nie „Wartet auf dich“.
- **Was wegfällt oder schlechter wird:** Notizen an dich selbst verschwinden aus „Persönlich“ und stehen nur noch unter „Übrige“ oder der Art-Auswahl.

## Definition of Done

Selbstgesendete Berichte und Dienst-Alarme erscheinen nicht unter „Persönlich“, und die Server-Sitzung misst an echter Post erneut.

## Wie geprüft wird

Tests mit erfundenen Mails belegen die Einstufung; ob echte Post richtig einsortiert wird, zeigt erst die spätere Messung.

## Kritische Anmerkungen

- Neue sichtbare Art „an mich“ ist nicht verlangt; Anfrage nannte nur „nicht Persönlich“. Auch Notizen an dich selbst wandern dorthin.
- Weitere Kennzeichen (Feedback-ID, X-Mailer) sind bewusst vertagt; Alarme anderer Absendernamen landen weiter unter „Persönlich“.

## Freigabe-Frage

Soll für Mails an dich selbst eine neue eigene Art „an mich“ entstehen, oder genügt es, sie aus „Persönlich“ herauszunehmen?

## Ampel

Ampel: rot
