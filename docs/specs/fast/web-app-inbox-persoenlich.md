---
entity_id: web-app-inbox-persoenlich
type: feature
created: 2026-12-25
updated: 2026-12-25
status: entwurf
workflow: web-app-inbox-persoenlich
version: "1.0"
tags: [web-app, inbox, persoenlich, ausgeblendet, wartend]
---

# Web-App: Inbox mit „Persönlich“, Zahl der Ausgeblendeten, „Doch persönlich“ (Issue #87, Teil von #80)

## Approval

- [ ] Approved

## Purpose

Die Inbox öffnet mit „Persönlich“ (direkte Unterhaltungen, ausgewählte Gruppen, Absender mit „Doch persönlich“). Unten steht die Zahl der ausgeblendeten Unterhaltungen („12 ausgeblendet“); ein Tipp zeigt sie. An einer ausgeblendeten Unterhaltung steht „Doch persönlich“, das für den Absender dauerhaft gilt und sich zurücknehmen lässt. In der Unterhaltung kann der Betreiber „Ich warte auf Antwort“ markieren und „Erledigt, keine Antwort nötig“ abhaken. Gestaltung: freigegebener Entwurf Variante A (Karte „Inbox“ und „Unterhaltung“ in `docs/artifacts/ablauf/entwurf.html`, PO 24.12.2026, #62/#64). Der Dienst ist fertig (#83, #81); hier entsteht nur die Seite.

## Source

- **Geändert:** `inbox/oberflaeche/app.js` (Eingang, Unterhaltung), `inbox/oberflaeche/app.css`, `inbox/texte_de.py`, `inbox/texte_en.py` (Schlüssel `web.eingang.*`, `web.unterhaltung.*`), `docs/umsetzung.md`, `docs/web-app.md`.
- **Tests:** `tests/test_oberflaeche_eingang.py` (angepasst, neu), `tests/test_oberflaeche_unterhaltung.py` (neu).
- **Gelesen:** `inbox/dienst.py` (Adressen), `docs/specs/fast/persoenlich.md`.

## Festlegungen

| Thema | Festlegung |
|---|---|
| Filter „Persönlich“ | Statt `art=direkt` schickt die Seite `persoenlich=1`; aus: kein Parameter (alle Arten). Vorgabe an. |
| Zahl | Bei „Persönlich“ an ruft die Seite `GET /api/eingang/ausgeblendet` mit denselben Filtern (Kanal, „Wartet auf dich“, Zeitraum); Knopf „{n} ausgeblendet“ (`aria-expanded`), nur bei n > 0. Bei „Persönlich“ aus gibt es nichts auszublenden, Knopf und Liste fehlen. Die Zahl wird nach jedem Filterwechsel und nach „Doch persönlich“ neu geholt. |
| Ausgeblendete zeigen | Tipp öffnet unter dem Knopf eine Karte mit den Unterhaltungen aus `GET /api/eingang?persoenlich=0` (gleiche Filter, Abschnitt 20, eigenes „Mehr anzeigen“). Zeilen wie in der Liste, dazu der Knopf „Doch persönlich“; zweiter Tipp auf den Knopf schließt. |
| „Doch persönlich“ | Knopf nur an Unterhaltungen ohne Gruppe mit einem Gegenüber (`beteiligte` ohne `eigen`): `POST /api/absender/persoenlich {art, wert, persoenlich: true}` mit der Kennung des Gegenübers. Danach: Zeile verschwindet, Zahl sinkt, die Hauptliste lädt neu (Absender steht dort), Zeile am Ort „{name} gilt jetzt dauerhaft als persönlich.“ mit „Zurücknehmen“ (`persoenlich: false`, danach wieder Hauptliste und Zahl neu). Fehler: Zeile am Ort `web.fehler`. Gruppen bekommen den Knopf nicht (Auswahl unter Einstellungen). |
| Erklärung | Unter der Karte der Ausgeblendeten ein Satz: „„Doch persönlich“ gilt für diesen Absender dauerhaft.“ |
| Unterhaltung: warten | Knopf „Ich warte auf Antwort“ nur bei `art = direkt`, letzte Nachricht ausgehend, nicht markiert: `POST /api/unterhaltungen/{id}/wartend {wartend: true}`. Ist sie markiert (`wartend`), steht dort „Nicht mehr warten“ (`wartend: false`). |
| Unterhaltung: abhaken | Knopf „Erledigt, keine Antwort nötig“ nur bei `art = direkt`, letzte Nachricht eingehend, nicht abgehakt: `POST /api/unterhaltungen/{id}/erledigt {erledigt: true}`. Ist sie abgehakt, steht dort „Wieder offen“ (`erledigt: false`). Nach jedem Tipp zeigt die Seite den neuen Stand aus der Antwort; Fehler in der Zeile am Ort. Die Liste links (breit) wird beim nächsten Laden aktualisiert, ohne die Stelle zu verlieren. |
| Sicherheit | Alles aus Antworten mit `textContent`; keine neue Rechte, keine neuen Speicher-Schlüssel in der App; Claude schreibt hier nichts. |

### Neue Texte (de / en)

Freigegeben (PO, 24.12.2026, im Entwurf wörtlich): „Persönlich“, „12 ausgeblendet“ (hier „{n} ausgeblendet“), „Doch persönlich“, „„Doch persönlich“ gilt für diesen Absender dauerhaft.“, „Ich warte auf Antwort“, „Erledigt, keine Antwort nötig“.
Vom Tech Lead ergänzt (Anlass: Zustände und Rücknahme, umkehrbar; Anlass „mit Möglichkeit zum Zurücknehmen“ aus #87): `web.eingang.doch_hinweis` „{name} gilt jetzt dauerhaft als persönlich.“ / „{name} now always counts as personal.“, `web.eingang.zuruecknehmen` „Zurücknehmen“ / „Undo“, `web.unterhaltung.nicht_mehr_warten` „Nicht mehr warten“ / „Stop waiting“, `web.unterhaltung.wieder_offen` „Wieder offen“ / „Reopen“. Englisch: „{n} hidden“, „Mark as personal“, „Always personal“-Satz „„Mark as personal“ applies to this sender permanently.“, „I'm waiting for a reply“, „Done, no reply needed“.

## Scope

### Estimated Changes

- 4 App-Dateien (`app.js`, `app.css`, zwei Kataloge), etwa +150 Zeilen App-Code; kein Dienst-Code, keine neue Abhängigkeit, keine Berechtigung. `app.js`, Katalog und Stil teilen sich parallele Tickets (#89 u. a.): vor Änderung und vor dem PR den neuesten Hauptstand holen.

### Nicht in diesem Paket

„Du wartest“ und Zusagen in Inbox/Heute, Namen als Link in der Inbox-Zeile, Einstellung der Fristen.

## Acceptance Criteria

- **AC-1:** GIVEN angemeldet, Beispielmonat mit Rundschreiben, automatischen Mails und gewählter Gruppe / WHEN `#/eingang` / THEN „Persönlich“ ist an, die Liste zeigt genau `eingang(persoenlich=True)` (direkte, gewählte Gruppen, festgelegte Absender), kein Rundschreiben.
- **AC-2:** GIVEN Ausgeblendete vorhanden / THEN steht unter der Liste „{n} ausgeblendet“ mit n aus dem Dienst, auch mit Kanal, Zeitraum und „Wartet auf dich“; ohne Ausgeblendete oder bei „Persönlich“ aus fehlt der Knopf.
- **AC-3:** GIVEN der Knopf / WHEN getippt / THEN erscheinen die Ausgeblendeten (genau `eingang(persoenlich=False)`, mit „Mehr anzeigen“ bei mehr als 20), `aria-expanded` wechselt, ein zweiter Tipp schließt.
- **AC-4:** GIVEN eine ausgeblendete Unterhaltung eines Absenders / WHEN „Doch persönlich“ / THEN verschwindet sie dort, die Zahl sinkt um die Unterhaltungen des Absenders, nach Neuladen der Seite steht er in der Hauptliste, und die Festlegung steht im Dienst (`absender_persoenlich_liste`).
- **AC-5:** GIVEN „Doch persönlich“ eben getippt / WHEN „Zurücknehmen“ / THEN ist der Absender wieder ausgeblendet, die Zahl stimmt wieder, die Festlegung ist aufgehoben.
- **AC-6:** GIVEN eine ausgeblendete Gruppe / THEN trägt ihre Zeile keinen „Doch persönlich“-Knopf; Titel mit HTML-Zeichen erscheinen als Text.
- **AC-7:** GIVEN eine direkte Unterhaltung, deren letzte Nachricht von mir ist / WHEN „Ich warte auf Antwort“ / THEN steht sie im Dienst als wartend (`wartend` wahr), der Knopf heißt „Nicht mehr warten“ und hebt es auf; bei eingehender letzter Nachricht und bei Gruppen fehlt der Knopf.
- **AC-8:** GIVEN eine direkte Unterhaltung, deren letzte Nachricht an mich ging / WHEN „Erledigt, keine Antwort nötig“ / THEN gilt sie als abgehakt (`erledigt` wahr, `wartet_auf_dich` falsch), der Knopf heißt „Wieder offen“ und nimmt es zurück; bei ausgehender letzter Nachricht fehlt der Knopf.
- **AC-9:** GIVEN beide Kataloge / THEN haben sie dieselben neuen Schlüssel mit denselben Platzhaltern; `app.js` enthält keinen neuen sichtbaren Text.
- **AC-10:** GIVEN 390 und 1280 px, hell und dunkel / THEN Tippflächen ≥ 44 px, kein Seitwärtsrollen, axe ohne Verstoß, auch mit geöffneten Ausgeblendeten.
- **AC-11:** GIVEN Chromium, Firefox und WebKit / THEN laufen AC-1 bis AC-8 und AC-10 in allen drei Browsern; der Ablauf „ausgeblendete öffnen, Doch persönlich, neu laden, Absender steht in der Inbox“ ist durchgespielt.

## Definition of Done

- Alle Acceptance Criteria durch Tests belegt (erst rot, dann grün); ganze Suite grün, Browser-Tests in drei Browsern.
- App im Browser als Nutzer durchgespielt (Nachweis als Artefakt unter `docs/artifacts/web-app-inbox-persoenlich/`).
- `docs/umsetzung.md`, `docs/web-app.md`, Issue #87 aktualisiert; neuester Hauptstand eingearbeitet; PR mit grünen Prüfungen. Bleibt Restarbeit, nennt der PR „Refs #87“ statt „Closes“.

## Test Plan

- `tests/test_oberflaeche_eingang.py`: AC-1 bis AC-6, AC-10 (bestehende Vorgabe-Tests auf `persoenlich=True` umgestellt).
- `tests/test_oberflaeche_unterhaltung.py`: AC-7, AC-8.
- Katalogvergleich (AC-9) im bestehenden Katalogtest.
