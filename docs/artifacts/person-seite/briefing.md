---
spec_file: docs/specs/fast/web-app-person-seite.md
spec_sha256: 74c7fa8ec66ed4673fb89dc892e85057a30260d431da2d9bfc41c33492abadcc
spec_frozen_sha256: 401f8b60a0150877e8bac7fdaa8eef723c588adb89c61efd69384c71dfd17bec
---

# PO-Briefing: person-seite

- **Spec:** docs/specs/fast/web-app-person-seite.md
- **Issue:** #88
- **Erstellt:** 2026-12-24

## Was gebaut wird

Die Seite einer Person zeigt ihre Unterhaltungen, Termine, Merkmale und Zusammenfassung, und jeder Name führt dorthin.

## Sichtbare Änderung

- **Heute:** Die Seite einer Person zeigt Notiz, Kennungen, Kontakt und Schalter. Namen in Unterhaltungen und Terminen sind kein Link. Bei „Dieselbe Person?“ steht kein Grund.
- **Danach:** Oben stehen die drei neuesten Unterhaltungen (nachladbar), kommende und vergangene Termine, Merkmale und eine Zusammenfassung „von Claude“. Klick auf „Anna“ in einer Unterhaltung öffnet Annas Seite; „‹ Inbox“ führt zurück. Jede Vorschlagskarte nennt „Warum: …“.
- **Was wegfällt oder schlechter wird:** Nichts. Nach dem Neuladen führt „Zurück“ immer zu People.

## Definition of Done

Von Inbox, Unterhaltung, Termin und Today gelangt man zur Person und zurück, und alle neuen Abschnitte erscheinen in der freigegebenen Reihenfolge.

## Wie geprüft wird

Automatische Tests prüfen Dienst und Oberfläche in drei Browsern, am Handy und Rechner, hell und dunkel; echte Daten bleiben ungeprüft.

## Kritische Anmerkungen

- Für Merkmale ohne Eintrag und die Marke „von Claude“ gibt es keine eigene Prüfung, nur die Reihenfolge.
- Die Begriffe „Kommende“ und „Vergangene“ hat der Tech Lead gewählt, nicht der Entwurf; umkehrbar.
- Der Abschnitt „Woher du sie kennst“ bleibt vorerst leer („Noch nicht eingetragen.“).

## Freigabe-Frage

Keine – Ampel gruen.

## Ampel

Ampel: gruen
