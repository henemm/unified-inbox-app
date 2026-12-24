---
spec_file: docs/specs/fast/web-app-eingang.md
spec_sha256: 68f92f83b56c93946b79cd1309f867738cd69ecc317fde60b0d51023a5cdb65a
spec_frozen_sha256: d36e35bba98ab78de60c5817d6053a9bbfd84d950b3306d5372f3f7a55f80b3e
---

# PO-Briefing: web-app-eingang

- **Spec:** docs/specs/fast/web-app-eingang.md
- **Issue:** #13
- **Erstellt:** 2026-12-24

## Was gebaut wird

Die Web-App zeigt alle Unterhaltungen in einer zeitlichen Liste mit Filtern und Mehr-anzeigen-Knopf.

## Sichtbare Änderung

- **Heute:** Die Seite Eingang ist noch leer, es gibt keine Liste.
- **Danach:** Neueste Unterhaltung oben, je Zeile Kanalzeichen, Name, Betreff, Anriss, Zeit. Wartende tragen „wartet auf dich“. „Persönlich“ ist beim Öffnen an; „Wartet auf dich“, „Alle Kanäle“ und „Zeitraum“ filtern sofort. 20 Einträge je Abschnitt, dann „Mehr anzeigen“.
- **Was wegfällt oder schlechter wird:** Nichts. Ein Tipp auf eine Zeile führt noch nirgends hin, die Unterhaltung folgt in #30.

## Definition of Done

Im Browser zeigt der Eingang die Liste mit allen Filtern, und „Mehr anzeigen“ lädt bis zum Ende nach.

## Wie geprüft wird

Automatische Tests in drei Browsern prüfen Liste, Filter, Blättern und Lesbarkeit; echte Nachrichten werden nicht verwendet.

## Kritische Anmerkungen

- Die Auswahlen „Letzte 7 Tage“, „Letzte 30 Tage“ und Texte wie „Mehr anzeigen“ stammen vom Tech Lead, nicht aus dem Entwurf.
- Tippflächen sind 44 statt der 36 Pixel des Entwurfs, damit sie auf dem Handy treffsicher bleiben.

## Freigabe-Frage

Keine – Ampel gruen.

## Ampel

Ampel: gruen
