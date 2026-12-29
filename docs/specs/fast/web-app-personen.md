---
entity_id: web-app-personen
type: feature
created: 2026-12-24
status: umgesetzt
version: "1.0"
tags: [web-app, personen, person, oberflaeche]
---

# Web-App: Personen und Person (Issue #14, Paket 4d, Teil 1; Teil von Epic #2)

## Zweck

Die Seiten „Personen“ (Liste von A bis Z seit #652, vorher nach letztem Kontakt, Suche, offene Vorschläge „Dieselbe Person?“ mit „Ja, dieselbe Person“ und „Nein“) und „Person“ (Offenes, Kennungen mit „Trennen“, Kontakt, Schalter „Nicht für Claude“) nach dem freigegebenen Entwurf (PO 23.12.2026, Kommentare im nicht öffentlichen Vorgänger, dort Nr. 5). Zuschnitt (Leitstand, 24.12.2026): Die Suche ist #39, „Person vergessen“ ist #40.

## Festlegungen

| Thema | Festlegung |
|---|---|
| Lesen | `GET /api/personenliste?q` → `{personen: [{id, name, kanaele, letzter}]}`; `letzter` = jüngste direkte Unterhaltung, wer keinen Kontakt hat, steht am Ende. `q` trifft Namen und Kennungen. Dahinter `Speicher.personen_liste` (mit `fuer_claude`). Vorschläge, Person, Offenes: die vorhandenen Aufrufe. |
| Schreiben | `POST /api/vorschlaege/{id}/annehmen` und `/verwerfen`; `POST /api/personen/{id}/aendern` (nur `nicht_fuer_claude`); `POST /api/personen/{id}/trennen` (`art`, `wert`). Alle durch die bestehende Prüfung: Sitzung nur mit passendem `Origin`. Unbekannte Felder: 400 `eingabe`. |
| Trennen | Ohne Rückfrage (Leitstand, technisch): Es wird nichts gelöscht, die Kennung wird wieder ein eigener Kontakt; im Speicher lässt sie sich mit `personen_zusammenfuehren` wieder zusammenführen. Das Paar gilt danach als „nicht dieselbe Person“, die Seite bietet es nicht wieder an. |
| Karten | Entschieden wird je Paar; mehrere Vorschläge für dasselbe Paar ergeben eine Karte. |
| Adressen | `#/personen` und `#/personen/<Nummer>`. |
| Nicht in diesem Teil | Notiz, Merkmale und Name ändern (der Entwurf zeigt sie nur), Suche (#39), Vergessen (#40), Termine der Person. |

## Neue Texte

Wörtlich aus dem Entwurf: `web.personen.*` („Person suchen“, „Dieselbe Person? · {n}“, „Ja, dieselbe Person“, „Nein“, „Alle“, „zuletzt {wann} · {kanaele}“), `web.person.*` („Notiz“, „Offen“, „Kennungen“, „Trennen“, „Kontakt“, „Zuletzt {wann} per {kanal}“, „Erster Kontakt: {monat}, {n} Unterhaltungen“, „Nicht für Claude“).
Vom Tech Lead ergänzt (nicht im Entwurf, umkehrbar): „noch kein Kontakt“, „du wartest“, „seit {wann}“, „Telefon“, Zurück-Verweis „‹ Personen“.

## Abnahme

`tests/test_personen_web.py` (Schnittstellen, Herkunftsschutz, Ausnahmen für Claude), `tests/test_oberflaeche_personen.py` (Chromium, Firefox, WebKit; Handy und Rechner; Kontrast hell und dunkel; Text aus Namen bleibt Text).
