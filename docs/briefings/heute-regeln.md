---
spec_file: docs/specs/fast/heute-regeln.md
spec_sha256: 0a470a5599ab05e4813faff824fe93777d3092bc22a2eed0589c94ee6c119076
spec_frozen_sha256: d964bd438efc239cfcb3e70a73d238c7ca11044639805db1fc958f8fe9035238
---

# PO-Briefing: heute-regeln

- **Spec:** docs/specs/fast/heute-regeln.md
- **Issue:** #23
- **Erstellt:** 2026-12-24

## Was gebaut wird

Der Dienst liefert „Heute“ aus festen Regeln: wartende Unterhaltungen, Termine heute und morgen, gestörte Quellen, ohne KI.

## Definition of Done

Web-Schnittstelle und Konnektor zeigen die drei Abschnitte in der Zeitzone der Instanz, Verborgenes fehlt vollständig, Tests grün, Änderung zusammengeführt.

## Wie geprüft wird

Automatische Tests prüfen alle neun Kriterien an einem erfundenen Beispielmonat, auch kurz nach Mitternacht und bei Zeitumstellung; die Seite „Heute“ folgt mit #25.

## Kritische Anmerkungen

- Der Text von Issue #23 war nicht abrufbar; geprüft wurde nur gegen die Rückmeldungen des Leitstands.
- Die Definition of Done nennt nur AC-1 bis AC-7; AC-8 und AC-9 fehlen dort, obwohl getestet.

## Freigabe-Frage

Keine – Ampel gruen.

## Ampel

Ampel: gruen
