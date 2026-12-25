# Adversary Dialog — eingang-bereiche
Spec: docs/specs/fast/eingang-bereiche.md
Datum: 2026-12-25 12:58

## Checkliste
- [ ] **AC-1:** Tests mit erfundenen Daten belegen die Einteilung je Bereich: eine wartende Direktunterhaltung steht nur in „Wartet auf dich“, eine andere persönliche nur in „Neu und persönlich“, Art `automatisch`/`an_mich` nur in „Meldungen“, Art `rundschreiben` nur in „Rundschreiben“.
- [ ] **AC-2:** Tests belegen die Fehlerzeile: Betreff mit Fehlerwort bei einer Meldung landet in `fehler` (ganz oben), ähnliche Wörter („Fehlerfrei“, „Breakdown“) und gleichlautende Betreffs bei Personen nicht.
- [ ] **AC-3:** Ein bekannter Kontakt mit Art `automatisch` wird nie in „Meldungen“ geräumt (bleibt in den persönlichen Bereichen); nichts wird ausgeblendet.
- [ ] **AC-4:** Browser-Durchlauf auf Rechner- und Handybreite im Simulator/Browser mit hellen Bildern im Issue: Bereiche untereinander, Fehlerzeile oben, Tipp auf „Meldungen“ öffnet den Bereich.

## Dialog

### Runde 1
**Adversary:**
**Implementierer:**

### Runde 2
**Adversary:**
**Implementierer:**

## Herkunft der Vorbedingungen

<!-- vom Prüfer auszufüllen, siehe `precondition_origins.py` -->

## Verdict
