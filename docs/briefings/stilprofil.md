---
spec_file: docs/specs/fast/stilprofil.md
spec_sha256: ba0740a1e76a3a1c5f44149bf9f50a85ef9ddc7b0e522bfff974423ab98f9951
spec_frozen_sha256: d8d67983c53cea50d7e7153c430550f8ea06c24c0c783e0e62a314e98c169cce
---

# PO-Briefing: stilprofil

- **Spec:** docs/specs/fast/stilprofil.md
- **Issue:** #118
- **Erstellt:** 2026-12-24

## Was gebaut wird

Aus deinen gesendeten Mails wird je Person und allgemein ermittelt, wie du schreibst: Du/Sie, Sprache, Anrede, Gruß, Länge.

## Definition of Done

Alle Tests mit erfundenen Mails sind grün, und die Messung an deinen echten gesendeten Mails steht als reine Trefferquote im Issue.

## Wie geprüft wird

Tests mit erfundenen Mails belegen Regeln, Ändern, Zurücksetzen und „Nicht für Claude“; die Qualität an echten Mails zeigt nur die Messung.

## Kritische Anmerkungen

- Die Definition of Done der Spec nennt den erfundenen Bestand, AC-9 den echten; das widerspricht sich leicht, gemeint ist wohl beides.
- Die echte Messung (AC-9) ist ein manueller Schritt ohne automatischen Test; Inhalte, Namen und Adressen dürfen nicht ins Issue.
- Oberfläche zum Ansehen und Ändern fehlt bewusst und kommt erst mit #121.

## Freigabe-Frage

Keine – Ampel gruen.

## Ampel

Ampel: gruen
