---
entity_id: web-app-suche-alles
type: feature
created: 2026-12-25
status: entwurf
version: "1.0"
tags: [web-app, suche, oberflaeche]
---

# Web-App: Suche über alles (Issue #92; Teil von Epic #2)

## Zweck

Die Seite „Suche“ findet nicht nur Nachrichten, sondern auch Personen und Termine. Sie ruft dafür `POST /api/suche/alles` auf (Dienst aus #92, Teil 1) statt `POST /api/suche`. Gestaltung: Variante A des freigegebenen Entwurfs (`docs/artifacts/web-app-suche-alles/`), Optik wie die bestehende Suche.

## Festlegungen

| Thema | Festlegung |
|---|---|
| Aufruf | `POST /api/suche/alles` mit `q`, `anzahl`, `markiert=True`; Suchwort nie in Adresse, Titel oder Browser-Speicher (wie bisher). |
| Bereiche | Untereinander: Unterhaltungen, Personen, Termine, je als gruppierte Liste mit kleiner Überschrift samt Zahl. Bereiche ohne Treffer fehlen. |
| Zählzeile | Über den Bereichen: „{u} Unterhaltungen · {p} Personen · {t} Termine“; Bereiche mit 0 entfallen aus der Zeile. |
| Unterhaltungen | Wie bisher gebündelt, mit Kanalzeichen (Klasse `kanal`), gelb markierten Fundstellen; Tipp öffnet `#/unterhaltung/<id>`. |
| Personen | Name, Kanäle, „zuletzt …“ und „Gefunden im Namen / in der Kennung / im Merkmal“ (aus `gefunden_in`); Tipp öffnet `#/personen/<id>`. |
| Termine | Titel, Beginn (ganztags ohne Uhrzeit), Konto; Tipp öffnet `#/termine/<id>`. |
| Mehr laden | Je Bereich „Weitere Treffer laden“: Unterhaltungen bei `weiter`, Personen und Termine bei `mehr`. |
| Zustände | Leer, Fehler und ohne Netz unverändert wie bisher. |
| Bedienbarkeit | Tippflächen mindestens 44 px, Kontrast hell und dunkel, Axe ohne Befund; Text bleibt Text (`textContent`, nie HTML). |
| Nicht in diesem Teil | Filter, Suche im Vorrat ohne Netz (#16), Angleichung (#58). |

## Neue Texte (vom PO freigegeben, deutsch und englisch)

„{u} Unterhaltungen · {p} Personen · {t} Termine“ (Singular-Formen je Zahl), Bereichsüberschriften mit Zahl, „Gefunden im Namen“, „Gefunden in der Kennung“, „Gefunden im Merkmal“, „zuletzt …“, „Weitere Treffer laden“ (vorhanden).

## Acceptance Criteria

- **AC-1:** Bei einem Suchwort mit Treffern in Nachrichten, Personen und Termine zeigt die Seite drei Bereiche in der Reihenfolge Unterhaltungen, Personen, Termine, jeweils mit Zahl in der Überschrift.
- **AC-2:** Die Zählzeile nennt nur Bereiche mit Treffern; ein Bereich ohne Treffer erscheint weder als Bereich noch in der Zählzeile.
- **AC-3:** Ein Tipp auf einen Treffer öffnet `#/unterhaltung/<id>`, `#/personen/<id>` bzw. `#/termine/<id>`; das Suchwort steht in keiner Adresse und in keinem Browser-Speicher.
- **AC-4:** Personen-Treffer nennen, wo der Treffer lag („Gefunden im Namen“, „in der Kennung“ oder „im Merkmal“); Nachrichten-Fundstellen sind gelb markiert, Text aus Nachrichten wird nie als HTML gedeutet.
- **AC-5:** „Weitere Treffer laden“ erscheint je Bereich nur bei weiteren Treffern (`weiter` bzw. `mehr`) und hängt die nächsten an, ohne die bisherigen zu verlieren.
- **AC-6:** Leer-, Fehler- und Ohne-Netz-Zustand verhalten sich unverändert; Tippflächen sind mindestens 44 px, Kontrast und Axe bestehen hell und dunkel in Chromium, Firefox und WebKit.

## Scope

Betroffen: `seiteSuche()` in `inbox/oberflaeche/app.js`, `inbox/oberflaeche/app.css`, Textkatalog `inbox/texte_de.py` und `inbox/texte_en.py`, `tests/test_oberflaeche_suche.py`, Abschnitt Suche in `docs/web-app.md` und `docs/umsetzung.md`. Der Dienst (`/api/suche/alles`) besteht schon.

## Test Plan

Zuerst rot: Playwright-Tests je AC gegen die Fixtures `dienst`/`monat` mit erfundenen Daten, in Chromium, Firefox, WebKit; Axe und Kontrast hell und dunkel; Suchwort nie in Adresse. Danach grün.

## Definition of Done

Build und alle Tests grün, AC-1 bis AC-6 in drei Browsern belegt, `docs/web-app.md` und `docs/umsetzung.md` aktualisiert, PR mit Refs #92 nach Rebase auf `origin/main`.

## Abnahme

`tests/test_oberflaeche_suche.py` (Playwright, drei Browser, Handy und Rechner), Texte in `inbox/texte_de.py` und `inbox/texte_en.py`.
