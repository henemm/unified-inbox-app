---
spec_file: docs/specs/fast/eingang-bereiche.md
spec_sha256: 571c42843476a843499c4acadc68a195ba3813bada8b1ebca8e2d6504628c2f1
spec_frozen_sha256: 9a3d30eb71f3f4234422bac3c9ce52fe7b7df0a42c24ba832f4a5af519306549
---

# PO-Briefing: eingang-bereiche

- **Spec:** docs/specs/fast/eingang-bereiche.md
- **Issue:** #191
- **Erstellt:** 2026-12-25

## Was gebaut wird

Der Eingang zeigt untereinander Bereiche statt einer Liste, und fehlgeschlagene Meldungen stehen als eigene Zeile ganz oben.

## Sichtbare Änderung

- **Heute:** Der Eingang ist eine Liste mit Filterleiste, darin die Filter „Persönlich“ und „Wartet auf dich“.
- **Danach:** Untereinander stehen „Wartet auf dich“ und „Neu und persönlich“, darunter „Meldungen“ und „Rundschreiben“ je als eine Sammelzeile, etwa „Meldungen (5): Server, Backup …“. Eine Meldung mit Wort wie „fehlgeschlagen“ im Betreff steht oben als „Meldung braucht dich: Backup fehlgeschlagen“.
- **Was wegfällt oder schlechter wird:** Die Filter „Persönlich“ und „Wartet auf dich“ in der Filterleiste entfallen, die Bereiche ersetzen sie. Sonst nichts.

## Definition of Done

Der Eingang zeigt auf Rechner und Handy die vier Bereiche untereinander, eine fehlgeschlagene Meldung steht oben, bekannte Kontakte bleiben persönlich, nichts verschwindet.

## Wie geprüft wird

Automatische Tests mit erfundenen Daten prüfen Einteilung, Fehlerzeile und Kontakt-Schutz; das Aussehen prüft nur ein Browser-Durchlauf von Hand.

## Kritische Anmerkungen

- Das Wegfallen der zwei Filter ist in der Anfrage nicht ausdrücklich genannt, folgt aber der freigegebenen Variante A.
- „Fehler bleibt oben, bis erledigt“ hat keinen eigenen Test.

## Freigabe-Frage

Keine – Ampel gruen.

## Ampel

Ampel: gruen
