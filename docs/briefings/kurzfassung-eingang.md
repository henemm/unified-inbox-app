---
spec_file: docs/specs/fast/eingang-kurzfassung.md
spec_sha256: 6adb5882bf334eac0dcff3a54a60dcc2dbfb7ffab89e4bc25186e03f2d7cf286
spec_frozen_sha256: d502fb2be5a95c493b6e4221faa42b111461f2e3bf76b8ca84e91873db87fd25
---

# PO-Briefing: kurzfassung-eingang

- **Spec:** docs/specs/fast/eingang-kurzfassung.md
- **Issue:** #175
- **Erstellt:** 2026-12-25

## Was gebaut wird

Jede Zeile im Eingang zeigt eine kurze Zusammenfassung statt Rohtext, zuerst aus festen Regeln, darüber optional von Claude.

## Sichtbare Änderung

- **Heute:** Jede Zeile zeigt Absender, Betreff und einen Rohauszug des Textes.
- **Danach:** Absender, darunter die Kurzfassung, etwa „Protokoll: 40 Zeilen, 2 Fehler, erster: Verbindung abgelehnt“. Dazu höchstens eine Marke wie „Fehler“ oder „Frage an dich“.
- **Was wegfällt oder schlechter wird:** Betreff und Rohauszug erscheinen nicht mehr in der Zeile. Lange Chats werden nach 140 Zeichen gekürzt.

## Definition of Done

Im Browser (Rechner und Handy, hell) zeigt jede Zeile eine Kurzfassung statt Rohtext, „Stimmt nicht“ wirkt, und die Messung liefert Zahlen.

## Wie geprüft wird

Automatische Tests prüfen Regeln, Speicher, Schnittstelle und Browser-Durchlauf; die Qualität der Claude-Zusammenfassungen selbst prüfen sie nicht.

## Kritische Anmerkungen

- Das Issue war nicht abrufbar; Abgleich nur mit der Auftragsbeschreibung und dem freigegebenen Entwurf.
- Betreff und Rohauszug entfallen vollständig; ein Weg zum Rohtext aus der Zeile ist in der Spec nicht genannt.

## Freigabe-Frage

Keine – Ampel gruen.

## Ampel

Ampel: gruen
