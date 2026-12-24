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

# Web-App: Startseite „Heute“ und Seite „Überblick“ (Issue #25, Paket 8d, Teil von Epic #9)

## Purpose

Die Startseite „Heute“ zeigt oben Claudes Überblick (Variante A), darunter „Wartet auf dich“, die Termine von heute und morgen und gestörte Quellen. Der Überblick ist gegliedert (Form 1): Abschnitte, an jeder Aussage ihre Belege; ein Beleg führt zur Unterhaltung. Beides nach dem vom Betreiber am 24.12.2026 freigegebenen Entwurf (Kommentare in #6): Variante A, Form 1; verworfen sind Variante B und Form 2.

## Source

- **Geändert:** `inbox/speicher.py` (`ueberblick`: Belege zusätzlich mit Unterhaltungsnummer und Zeit), `inbox/dienst.py` (`GET /api/ueberblick`), `inbox/oberflaeche/app.js`, `app.css`, `index.html` (Navigation), `inbox/texte_de.py`, `texte_en.py` (`web.heute.*`, `web.ueberblick.*`), `docs/web-app.md`, `docs/umsetzung.md`.
- **Neu:** `tests/test_oberflaeche_heute.py` (Browser), Ergänzungen in `tests/test_dienst.py` und `tests/test_speicher.py`.
- Baut auf `GET /api/heute` (#23) und `#/unterhaltung/<Nummer>` (#30). Termine ohne Link: die Seite Termin gibt es erst mit #22.

## Festlegungen

| Thema | Festlegung |
|---|---|
| Adressen | `#/heute` (Startseite, auch die Vorgabe nach der Anmeldung), `#/ueberblick` (Überblick allein, ganze Seite). Navigation: „Heute“ als erster Eintrag. |
| Schnittstelle (Lücke im Dienst, mit t58 abzustimmen) | `GET /api/ueberblick` (optional `tag`) → `{ueberblick}` oder `{ueberblick: null}`; Abschnitte und Aussagen wie `Speicher.ueberblick`, je Beleg `{id, unterhaltung, zeit}` statt nur der Nummer. Für den Betreiber ungefiltert („Nicht für Claude“ gilt nur für Claude); der Konnektor bleibt unverändert (Belege dort weiter nur Nummern). Nur lesen, keine Seiteneffekte. |
| Reihenfolge auf „Heute“ | 1. Karte „Claudes Überblick“ (Auszug: Abschnitte mit Aussagen, Link „Ganzen Überblick öffnen“), 2. „Wartet auf dich“, 3. „Termine“ (heute, morgen), 4. „Gestörte Quellen“, nur wenn es welche gibt. |
| Überblick (Form 1) | Abschnitte in der Reihenfolge der Ablage; jede Aussage trägt ihre Belege als Knöpfe mit der Zeit der Nachricht; ein Tipp öffnet `#/unterhaltung/<Nummer>`. Stand („Von Claude, {Zeit}“) und Tag stehen dabei; ein Überblick eines früheren Tages ist als solcher gekennzeichnet. Aussagen und Abschnittsnamen nur als Text (`textContent`). |
| Ohne Überblick | Es gibt keinen Überblick für heute (oder keinen überhaupt): die Karte zeigt den Hinweis „Claudes Überblick liegt noch nicht vor.“ anstelle des Inhalts; alle übrigen Abschnitte bleiben. Schlägt nur der Abruf des Überblicks fehl, gilt dasselbe, die Seite bleibt benutzbar. |
| Wartet auf dich | Die Unterhaltungen aus `heute.wartet_auf_mich` als Zeilen wie im Eingang, Zeile führt zur Unterhaltung; „mehr“ führt zum Eingang mit dem Filter „wartet auf mich“. Leer: ein Satz. |
| Termine | Heute und morgen getrennt, je Termin Zeit (oder „ganztägig“), Titel, Ort, eine Zeile Herkunft („sicher“, „vermutet“, „bestätigt“, sonst „Herkunft unbekannt“). **Kein Link** zum Termin (Seite folgt mit #22); die Herkunftszeile ist Text. |
| Gestörte Quellen | Je Quelle Bezeichnung, Zustand (gestört, angehalten) und seit wann; Verweis auf Einstellungen. |
| Wortlaut | Freigegeben (PO 24.12.2026), wörtlich: Abschnitte „Wesentliches seit gestern“, „Wartet auf dich“, „Termine“, „Zusagen, die fällig werden“; Überschrift der Karte „Claudes Überblick“. Der Beispieltext des Entwurfs („Zwei Dinge warten auf dich. Heute stehen zwei Termine an; die Geschäfts-Mail ist seit gestern Abend gestört“) ist ein Beispiel für Claudes Text und steht nur in den Testdaten. Vom Tech Lead ergänzt (umkehrbar): der Hinweis ohne Überblick, „Ganzen Überblick öffnen“, die Wörter der Herkunft, die Leersätze. |
| Reiner Text, Zugang | Wie bei der Unterhaltung: kein HTML aus Antworten, nichts nachgeladen, nur der eigene Dienst; Zugang nur angemeldet. |

## Scope

Etwa 230 Zeilen App-Code in 6 Dateien (`speicher.py`, `dienst.py`, `app.js`, `app.css`, zwei Kataloge; `index.html` nur die Navigation); keine neuen Abhängigkeiten, Berechtigungen oder Speicher-Schlüssel. Nicht dabei: Mitteilung, zeitgesteuerter Lauf, Seite Termin (#22), Personen (#14).

## Acceptance Criteria

- **AC-1:** GIVEN ein abgelegter Überblick mit Belegen / WHEN `GET /api/ueberblick` / THEN Abschnitte, Aussagen und je Beleg `{id, unterhaltung, zeit}`; mit `tag` der Überblick dieses Tages; ohne Überblick `{ueberblick: null}`; ungültiger `tag` oder fremde Angaben 400; ohne Zugang 401; auch Belege aus „Nicht für Claude“-Konten stehen drin; der Konnektor liefert unverändert nur Nummern.
- **AC-2:** GIVEN die Anmeldung gelingt / THEN die Startseite ist `#/heute`, die Navigation hat „Heute“ als ersten Eintrag und kennzeichnet ihn.
- **AC-3:** GIVEN Überblick, Wartendes, Termine und eine gestörte Quelle (erfundene Daten) / THEN die Reihenfolge Überblick, Wartet auf dich, Termine, Gestörte Quellen, mit den freigegebenen Überschriften wörtlich.
- **AC-4:** GIVEN ein Überblick mit zwei Abschnitten / THEN jede Aussage steht mit ihren Belegen; ein Tipp auf einen Beleg öffnet `#/unterhaltung/<Nummer>` der gebauten Unterhaltung.
- **AC-5:** GIVEN Aussage- und Abschnittstexte mit HTML / THEN sie erscheinen als Text, es entsteht kein Element.
- **AC-6:** GIVEN kein Überblick oder der Abruf schlägt fehl / THEN der Hinweis „Claudes Überblick liegt noch nicht vor.“ erscheint, Wartet auf dich, Termine und Quellen bleiben.
- **AC-7:** GIVEN Termine heute und morgen, ganztägig und mit Zeit, mit und ohne Herkunft / THEN getrennt nach Tag, mit Herkunftszeile, **ohne Link** und ohne Knopf zum Termin.
- **AC-8:** GIVEN mehr als zehn Wartende / THEN „mehr“ führt zum Eingang mit „wartet auf mich“; eine Zeile führt zur Unterhaltung; ohne Wartende steht ein Satz.
- **AC-9:** GIVEN der Überblick eines früheren Tages / THEN er ist als solcher gekennzeichnet (Tag genannt).
- **AC-10:** GIVEN beide Kataloge / THEN gleiche `web.heute.*` und `web.ueberblick.*` mit gleichen Platzhaltern; `app.js` enthält keinen sichtbaren Text.
- **AC-11:** GIVEN `#/ueberblick` / THEN der ganze Überblick allein, mit „‹ Heute“ zurück.
- **AC-12:** GIVEN 390 und 1280 px, hell und dunkel, Chromium, Firefox, WebKit / THEN Tippflächen ≥ 44 px, kein Seitwärtsrollen, axe ohne Verstoß, Belege per Tastatur erreichbar.

## Definition of Done

Alle Kriterien durch Tests belegt (erst rot, dann grün), vollständiger Lauf grün; die Seite im Browser am Handy-Format in heller Darstellung mit erfundenen Daten durchgespielt, auch ohne Überblick; `docs/umsetzung.md`, `docs/web-app.md`, Issues #25 und #9 aktualisiert; vor dem Zusammenführen `origin/main` eingearbeitet (parallel #14 und #28).
