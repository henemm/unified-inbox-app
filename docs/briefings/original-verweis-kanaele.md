---
spec_file: docs/specs/fast/original-verweis-kanaele.md
spec_sha256: 9ed0b064fb6f3ff321563b4235e9a18605573b151e5258975c878fdd69846b57
spec_frozen_sha256: 88b4ccd80b266ebb99f883e13922701c736da5944f9e59da5df8b3e7fc6b4a14
---

# PO-Briefing: original-verweis-kanaele

- **Spec:** docs/specs/fast/original-verweis-kanaele.md
- **Issue:** #212
- **Erstellt:** 2026-12-26

## Was gebaut wird

Der Pfeil „Im Original öffnen“ öffnet bei iMessage die Unterhaltung; für WhatsApp und Signal liegt die Adressregel bereit.

## Sichtbare Änderung

- **Heute:** Nur Mail-Zeilen zeigen den Pfeil ↗.
- **Danach:** Bei einer iMessage-Unterhaltung mit +49 151 5550101 öffnet der Pfeil diese Unterhaltung in „Nachrichten“. WhatsApp und Signal folgen, sobald der Beeper-Abruf gebaut ist.
- **Was wegfällt oder schlechter wird:** Nichts. LinkedIn bekommt bewusst keinen Pfeil, und der Pfeil öffnet nie die einzelne Nachricht, nur die Unterhaltung.

## Definition of Done

Bei direkten iMessage-Unterhaltungen erscheint der Pfeil und öffnet die Unterhaltung; die Doku nennt je Kanal, was der Pfeil öffnet.

## Wie geprüft wird

Automatische Tests mit erfundenen Nummern prüfen die Adressen je Kanal; ob sich die Apps auf echten Geräten öffnen, wird nicht geprüft.

## Kritische Anmerkungen

- WhatsApp und Signal zeigen vorerst keinen Pfeil, weil der Beeper-Abruf fehlt; nur die Regel ist fertig.
- LinkedIn und Gmail im Browser bekommen keinen Verweis; beides ist in der Spec begründet und für die Doku vorgesehen.

## Freigabe-Frage

Keine – Ampel gruen.

## Ampel

Ampel: gruen
