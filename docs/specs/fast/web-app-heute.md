---
entity_id: web-app-heute
type: feature
created: 2026-12-24
updated: 2026-12-24
status: entwurf
workflow: web-app-heute
version: "1.0"
tags: [web-app, heute, ueberblick, oberflaeche]
---

# Web-App: Startseite „Heute“ und Seite „Überblick“ (Issue #25, Paket 8d, Teil von Vorhaben #6)

## Purpose

Die Startseite „Heute“ zeigt oben Claudes Überblick (Variante A), darunter „Wartet auf dich“, die Termine von heute und morgen und gestörte Quellen. Der Überblick ist gegliedert (Form 1): Abschnitte, an jeder Aussage ihre Belege; ein Beleg führt zur Unterhaltung. Beides nach dem vom Betreiber am 24.12.2026 freigegebenen Entwurf (Kommentare in #6): Variante A, Form 1; verworfen sind Variante B und Form 2.

## Source

- **Geändert:** `inbox/speicher.py` (`ueberblick`: Belege zusätzlich mit Unterhaltungsnummer und Zeit), `inbox/dienst.py` (`GET /api/ueberblick`), `inbox/oberflaeche/app.js`, `app.css`, `index.html` (Navigation), `inbox/texte_de.py`, `texte_en.py` (`web.heute.*`, `web.ueberblick.*`), `docs/web-app.md`, `docs/umsetzung.md`.
- **Neu:** `tests/test_oberflaeche_heute.py` (Browser), Ergänzungen in `tests/test_dienst.py` und `tests/test_speicher.py`.
- Baut auf `GET /api/heute` (#23) und `#/unterhaltung/<Nummer>` (#30). Termine ohne Link: die Seite Termin gibt es erst mit #22.

## Festlegungen

Maßgeblich ist der freigegebene Entwurf im Wortlaut (Kommentar in #25, Betreiber 24.12.2026); Texte, Reihenfolge und Aufbau von dort wörtlich, eigene Ergänzungen entfallen.

| Thema | Festlegung |
|---|---|
| Adressen, Navigation | `#/heute` (Startseite), `#/ueberblick`. Navigation: Heute, Eingang, Personen, Suche, Einstellungen (nur, was gebaut ist). |
| Schnittstelle (vom Leitstand genehmigt) | `GET /api/ueberblick` (optional `tag`) → `{ueberblick}` oder `{ueberblick: null}`; Aufbau wie `Speicher.ueberblick`, je Beleg `{id, unterhaltung, zeit}`; dazu `ausnahmen: {konten, unterhaltungen}` (Zahlen). Für den Betreiber ungefiltert; Konnektor unverändert; nur lesen. |
| Ausnahmen zählen | Nach festen Regeln aus dem Speicher: `konten` = Konten mit „Nicht für Claude“; `unterhaltungen` = Unterhaltungen, die für Claude nicht sichtbar sind (dieselbe Bedingung `_FUER_CLAUDE`, negiert). Wird das mehr als etwa 20 Zeilen, entfällt die Unterhaltungszahl und der Leitstand erfährt es. |
| Heute, von oben | Überschrift „Heute“ mit Datum („Donnerstag, 24. Dezember“); Karte „Überblick von heute früh“ mit Uhrzeit rechts, kurzem Text und Fußzeile „{n} Belege · von Claude zusammengefasst · {k} Konten ausgenommen“; „Wartet auf dich · {n}“ (Karten wie im Eingang); „Termine heute und morgen“; bei gestörter Quelle die bernsteinfarbene Karte „Eine Quelle ist gestört“. |
| Karte kurz | Auf Heute: die losen Aussagen ohne Abschnitt, sonst höchstens die ersten drei Aussagen, ohne Belegnummern (die Fußzeile nennt ihre Zahl); der Weg zum ganzen Überblick ist die Überschrift der Karte als Link. |
| Ohne Überblick | Die grüne Karte entfällt; an ihrer Stelle bernsteinfarben „Heute ohne Überblick von Claude“ / „Die Morgen-Sitzung hat heute nicht geliefert. Unten steht, was der Dienst selbst weiß.“ Der Rest bleibt. Das gilt auch, wenn nur der Abruf des Überblicks fehlschlägt, und **wenn der neueste Überblick von einem früheren Tag ist**. |
| Seite Überblick | „‹ Heute“, Überschrift „Überblick“, Zeile „{Wochentag, Datum} · {Uhrzeit} · von Claude“ (ein früherer Überblick nur hier, mit seinem Tag). Abschnitte wie abgelegt (vorgesehen: „Wesentliches seit gestern“, „Wartet auf dich“, „Termine heute und morgen“, „Zusagen, die fällig werden“). An jeder Aussage kleine Belegnummern (1, 2, 3 …, dieselbe Nachricht = dieselbe Nummer), ein Tipp öffnet die Unterhaltung. Unten „{Konto} gestört“ / „Seit {Zeit} kein Abruf.“ und „Nicht berücksichtigt wegen Ausnahmen: {n} Unterhaltungen.“ |
| Termine | Links Uhrzeit, rechts Titel, darunter „{Kalender} · {sicher/vermutet} {Herkunft}“ oder „{Kalender} · Herkunft unbekannt“ (sicher und vom Betreiber bestätigt grün, vermutet bernstein; eine bestätigte Herkunft heißt „bestätigt“, nicht „vermutet“). **Kein Link** zum Termin, solange die Seite Termin (#22) nicht in `origin/main` ist; steht sie beim Zusammenführen dort, führen die Termine dorthin. |
| Reiner Text | Kein HTML aus Antworten, nichts nachgeladen, nur der eigene Dienst; nur angemeldet. |

## Scope

Etwa 250 Zeilen App-Code in 6 Dateien (`speicher.py`, `dienst.py`, `app.js`, `app.css`, zwei Kataloge; `index.html` nur die Navigation); keine neuen Abhängigkeiten, Berechtigungen oder Speicher-Schlüssel. Nicht dabei: Mitteilung, zeitgesteuerter Lauf, Seite Termin (#22), Personen (#14).

## Acceptance Criteria

- **AC-1:** GIVEN ein abgelegter Überblick mit Belegen / WHEN `GET /api/ueberblick` / THEN Abschnitte, Aussagen, je Beleg `{id, unterhaltung, zeit}`; mit `tag` der Überblick dieses Tages; ohne Überblick `{ueberblick: null}`; ungültiger `tag` oder fremde Angaben 400; ohne Zugang 401; Belege aus „Nicht für Claude“-Konten stehen drin; der Konnektor liefert unverändert nur Nummern.
- **AC-2:** GIVEN zwei Konten mit „Nicht für Claude“, eine Unterhaltung darin, eine abgewählte Gruppe, eine mit verborgener Kennung / THEN `ausnahmen` nennt 2 Konten und die Zahl der für Claude unsichtbaren Unterhaltungen; ohne Ausnahmen 0 und 0.
- **AC-3:** GIVEN die Anmeldung gelingt / THEN die Startseite ist `#/heute`; Navigation Heute, Eingang, Personen, Suche, Einstellungen, Heute gekennzeichnet.
- **AC-4:** GIVEN Überblick von heute, Wartendes, Termine, gestörte Quelle (erfundene Daten) / THEN Reihenfolge Überschrift mit Datum, Karte „Überblick von heute früh“ mit Uhrzeit und Fußzeile (Belege, Konten ausgenommen), „Wartet auf dich · n“, „Termine heute und morgen“, „Eine Quelle ist gestört“; Texte wörtlich wie im Entwurf.
- **AC-5:** GIVEN lose Aussagen und Abschnitte / THEN die Karte zeigt die losen Aussagen, sonst höchstens die ersten drei; ein Tipp führt zu `#/ueberblick`.
- **AC-6:** GIVEN der neueste Überblick ist von einem früheren Tag, es gibt keinen oder der Abruf schlägt fehl / THEN auf Heute erscheint „Heute ohne Überblick von Claude“ mit dem Satz des Entwurfs, die grüne Karte fehlt, der Rest bleibt; `#/ueberblick` zeigt den alten Überblick mit seinem Tag.
- **AC-7:** GIVEN die Seite Überblick / THEN Abschnitte in Reihenfolge, Belegnummern an den Aussagen (gleiche Nachricht gleiche Nummer), ein Tipp öffnet `#/unterhaltung/<Nummer>`; unten die gestörte Quelle und „Nicht berücksichtigt wegen Ausnahmen: n Unterhaltungen.“
- **AC-8:** GIVEN Aussage- und Abschnittstexte mit HTML / THEN sie erscheinen als Text, es entsteht kein Element.
- **AC-9:** GIVEN Termine heute und morgen, mit sicherer, vermuteter, bestätigter und ohne Herkunft / THEN bestätigt und sicher grün, vermutet bernstein; Uhrzeit links, Titel, Zeile „Kalender · Stufe Herkunft“ bzw. „Herkunft unbekannt“, **ohne Link** zum Termin.
- **AC-10:** GIVEN mehr als zehn Wartende / THEN „Mehr anzeigen“ führt zum Eingang; eine Karte führt zur Unterhaltung.
- **AC-11:** GIVEN beide Kataloge / THEN gleiche `web.heute.*` und `web.ueberblick.*` mit gleichen Platzhaltern; `app.js` ohne sichtbaren Text.
- **AC-12:** GIVEN 390 und 1280 px, hell und dunkel, Chromium, Firefox, WebKit / THEN Tippflächen ≥ 44 px, kein Seitwärtsrollen, axe ohne Verstoß, Belege per Tastatur erreichbar.

## Definition of Done

Alle Kriterien durch Tests belegt (erst rot, dann grün), vollständiger Lauf grün; die Seite im Browser am Handy-Format in heller Darstellung mit erfundenen Daten durchgespielt, auch ohne Überblick; `docs/umsetzung.md`, `docs/web-app.md`, Issues #25 und #6 aktualisiert; vor dem Zusammenführen `origin/main` eingearbeitet (parallel #14 und #28).
