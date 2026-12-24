---
entity_id: web-app-eingang
type: feature
created: 2026-12-24
updated: 2026-12-24
status: entwurf
workflow: web-app-eingang
version: "1.0"
tags: [web-app, eingang, filter, blaettern, oberflaeche]
---

# Web-App: Eingang mit Filtern und Blättern (Issue #13, Paket 4c, Teil von Epic #2)

## Approval

- [ ] Approved

## Purpose

Die Seite „Eingang“ der Web-App zeigt die Unterhaltungen aller Kanäle, neueste zuerst, nach dem vom Betreiber freigegebenen Entwurf (Variante A, PO 23.12.2026, Kommentare im nicht öffentlichen Vorgänger, dort Nr. 5): **eine** Liste in zeitlicher Folge, wartende Unterhaltungen tragen das Zeichen „wartet auf dich“, dazu Filter „Persönlich“ (Vorgabe an), „Wartet auf dich“, Kanal („Alle Kanäle“) und „Zeitraum“. Es wird in Abschnitten geblättert statt alles zu laden. Die Seite „Unterhaltung“ ist #30 und nicht Teil dieses Pakets; Zeilen der Liste führen deshalb noch nirgends hin.

## Source

- **Neu:** `tests/test_eingang.py` (Dienst und Speicher), `tests/test_oberflaeche_eingang.py` (Browser).
- **Geändert:** `inbox/speicher.py` (Methode `eingang`, Parameter `seit` für `unterhaltungen`), `inbox/dienst.py` (`GET /api/eingang`), `inbox/oberflaeche/app.js`, `app.css`, `inbox/texte_de.py`, `inbox/texte_en.py` (Schlüssel `web.eingang.*`, `web.kanal.*`).
- **Gelesen:** `inbox/regeln.py` (`offen`), `docs/web-app.md`, `docs/specs/fast/web-app-grundgeruest.md`.

## Festlegungen

| Thema | Festlegung |
|---|---|
| Schnittstelle | `GET /api/eingang?vor&anzahl&kanal&art&wartet&tage` → `{unterhaltungen, weiter}`. Jede Unterhaltung wie in `/api/unterhaltungen`, dazu `wartet_auf_dich` (bool). `art`/`kanal` wie dort; `wartet=1` nur Unterhaltungen mit `wartet_auf_dich`; `tage` (1 bis 3650): nur Unterhaltungen mit letzter Nachricht in den letzten `tage` Tagen. Unbekannte, doppelte oder ungültige Angaben: 400 `eingabe` wie überall. Nur lesen; die Quellen werden nie verändert. |
| „wartet auf dich“ | Wie `regeln.offen`: direkte Unterhaltung, letzte Nachricht eingehend und älter als die Antwortfrist, nicht älter als `offen_tage`. Eine Stelle für die Regel; der Eingang ruft sie auf. |
| Blättern | Marke `weiter` wie bisher (`letzte_zeit~id`). Mit `wartet=1` blättert der Speicher selbst durch, bis der Abschnitt voll ist; die Marke zeigt auf den letzten gelieferten Eintrag, nichts fehlt, nichts doppelt. |
| Vorgabe | Beim Öffnen: „Persönlich“ an (`art=direkt`), alle Kanäle, kein Zeitraum. „Persönlich“ aus zeigt alle Arten. Filter gelten sofort mit einem Tipp, jeder Wechsel beginnt wieder oben. |
| Filter in der Oberfläche | „Persönlich“ und „Wartet auf dich“ als Schalter (`aria-pressed`), „Alle Kanäle“ und „Zeitraum“ als Auswahlfelder mit sichtbarer Beschriftung für Hilfsprogramme. |
| Zeile | Kanalzeichen, Name (bei direkten der Gegenüber, sonst Titel), Betreff/Titel, Anriss der letzten Nachricht, Zeit (heute: Uhrzeit, gestern: „gestern“, in der Woche: Wochentag, sonst Datum, jeweils in der Sprache des Geräts), Zeichen „wartet auf dich“. Alles aus Antworten mit `textContent`, nie als HTML. |
| Blättern in der Oberfläche | Knopf „Mehr anzeigen“, solange `weiter` gesetzt ist; er hängt den nächsten Abschnitt an. Abschnitt: 20. |
| Leer / Fehler | Keine Treffer: Text „Nichts gefunden.“; Fehler: `web.fehler`. |
| Gestaltung | Nach `entwurf.html` Variante A: Karten, Chips, grüne Tönung (`#1F6F5B`), helle Darstellung, dunkel mit ausreichendem Kontrast. Tippflächen ≥ 44 px (Entwurf nennt 36 px für Chips; hier 44 px nach den Eigenheiten in `docs/web-app.md`). Rechner-Ansicht: nur die Liste in der Mitte; die rechte Spalte kommt mit #30. |

### Neue Texte (de / en)

Freigegeben (PO, 23.12.2026, wörtlich): „Persönlich“, „Wartet auf dich“, „Alle Kanäle“, „Zeitraum“, Zeichen „wartet auf dich“.
Vom Tech Lead ergänzt (nicht im Entwurf, Anlass: Auswahlen und Zustände; umkehrbar): `web.eingang.zeitraum_woche` „Letzte 7 Tage“ / „Last 7 days“, `web.eingang.zeitraum_monat` „Letzte 30 Tage“ / „Last 30 days“, `web.eingang.mehr` „Mehr anzeigen“ / „Show more“, `web.eingang.leer` „Nichts gefunden.“ / „Nothing found.“, `web.eingang.ohne_titel` „(ohne Betreff)“ / „(no subject)“. Kanalnamen `web.kanal.<kanal>` wie `kanal.*`; Kanalzeichen `web.kanalzeichen.<kanal>` („@“ für Mail, „in“ für LinkedIn, sonst Anfangsbuchstaben).

## Scope

### Estimated Changes

- 5 App-Dateien (`speicher.py`, `dienst.py`, `app.js`, `app.css`, zwei Kataloge); etwa +200 Zeilen App-Code, dazu Tests. Keine neuen Abhängigkeiten, Berechtigungen oder Speicher-Schlüssel.

### Nicht in diesem Paket

Seite „Unterhaltung“, Einschätzung, „Stimmt nicht“, LinkedIn-Darstellung (#30); Personen, Suche, Einstellungen, Vorrat ohne Netz.

## Acceptance Criteria

- **AC-1:** GIVEN der Beispielmonat / WHEN `GET /api/eingang` / THEN neueste Unterhaltung zuerst, jede mit `wartet_auf_dich`; mit `anzahl=5` höchstens 5 und eine Marke `weiter`, die den nächsten Abschnitt liefert; alle Abschnitte zusammen sind genau `/api/unterhaltungen` ohne Doppelte.
- **AC-2:** GIVEN der Beispielmonat / WHEN `art=direkt`, `kanal=linkedin`, `tage=N` einzeln und zusammen / THEN nur passende Unterhaltungen; ungültige oder doppelte Angaben und unbekannte Namen: 400 `eingabe`/Fehlercode wie bei `/api/unterhaltungen`.
- **AC-3:** GIVEN Nachrichten, die eine Antwort fordern, und andere / WHEN `wartet=1` / THEN genau die Unterhaltungen mit `wartet_auf_dich`; mit kleinem `anzahl` ergeben die Abschnitte dieselbe Liste ohne Lücke und ohne Doppelte.
- **AC-4:** GIVEN eine eingehende Nachricht jünger als die Antwortfrist, eine ältere, eine ausgehende, eine Gruppe / THEN trägt nur die ältere eingehende direkte `wartet_auf_dich`.
- **AC-5:** GIVEN beide Kataloge / THEN haben sie dieselben `web.eingang.*`, `web.kanal.*`, `web.kanalzeichen.*`-Schlüssel mit denselben Platzhaltern; `app.js` enthält keinen neuen sichtbaren Text.
- **AC-6:** GIVEN angemeldet, Beispielmonat / WHEN `#/eingang` / THEN „Persönlich“ ist an, die Liste zeigt nur direkte Unterhaltungen, neueste zuerst, jede Zeile mit Name, Betreff, Anriss, Zeit und Kanalzeichen.
- **AC-7:** GIVEN eine wartende Unterhaltung / THEN trägt ihre Zeile das Zeichen „wartet auf dich“, andere nicht; „Wartet auf dich“ an zeigt nur die wartenden.
- **AC-8:** GIVEN Kanal- und Zeitraumauswahl / WHEN „LinkedIn“ bzw. „Letzte 7 Tage“ gewählt / THEN zeigt die Liste nur passende Zeilen; ohne Treffer erscheint „Nichts gefunden.“.
- **AC-9:** GIVEN mehr Unterhaltungen als ein Abschnitt / THEN erscheint „Mehr anzeigen“, ein Tipp hängt den nächsten Abschnitt an, am Ende verschwindet der Knopf; „Persönlich“ aus zeigt zusätzlich die übrigen Arten.
- **AC-10:** GIVEN ein Titel mit HTML-Zeichen / THEN erscheint er als Text, es entsteht kein Element.
- **AC-11:** GIVEN 390 und 1280 px, hell und dunkel / THEN Tippflächen ≥ 44 px, Eingabefelder 16 px, kein Seitwärtsrollen, axe ohne Verstoß.
- **AC-12:** GIVEN die Tests in Chromium, Firefox und WebKit / THEN laufen AC-6 bis AC-11 in allen drei Browsern.

## Definition of Done

- Alle Acceptance Criteria durch Tests belegt (erst rot, dann grün); `pytest` lokal grün, Browser-Tests in allen drei Browsern.
- Die App im Browser als Nutzer durchgespielt (Eingang öffnen, filtern, blättern) mit dem ausgelieferten Stand.
- `docs/umsetzung.md`, `docs/web-app.md` und Issue #13 aktualisiert; Pull Request mit grünen Prüfungen `tests` und `gitleaks`.

## Test Plan

- `tests/test_eingang.py` (ohne Browser): AC-1 bis AC-5.
- `tests/test_oberflaeche_eingang.py` (Playwright, drei Browser): AC-6 bis AC-12 gegen den echten Dienst mit einem Monat, der relativ zu heute liegt (`beispiel.anlegen(erster_tag=…)`).
