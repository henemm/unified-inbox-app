---
entity_id: web-app-grundgeruest
type: feature
created: 2026-12-24
updated: 2026-12-24
status: entwurf
workflow: web-app-grundgeruest
version: "1.0"
tags: [web-app, anmeldung, passkey, oberflaeche, csp]
---

# Web-App: Grundgerüst, Anmeldeseite, Oberflächentests (Issue #57, Paket 4b, Teil von Epic #5)

## Approval

- [ ] Approved

## Purpose

Der Dienst liefert die Web-App aus: eine Hülle ohne Daten (Seite, Skript, Gestaltung), die sich ohne Anmeldung öffnen lässt und nicht verrät, was dahinter liegt. Sie zeigt die Seiten „Anmelden“ und „Erstes Gerät einrichten“ nach dem vom Betreiber freigegebenen Entwurf (Kommentar in #5, 23.12.2026, Eingang Variante A) und, nach der Anmeldung, den Rahmen mit Navigation (Handy unten, Rechner links). Die Inhalte der Seiten Eingang, Personen, Suche, Einstellungen folgen in 4c bis 4f; hier sind es leere Seiten mit Überschrift.

## Source

- **Neu:** `inbox/seiten.py` (Auslieferung, Inhaltsrichtlinie), `inbox/oberflaeche/index.html`, `app.js` (ein Modul, ohne Bauschritt), `app.css`, `tests/test_seiten.py`, `tests/test_oberflaeche.py`.
- **Geändert:** `inbox/dienst.py` (offene Pfade und Einhängen), `inbox/texte_de.py`, `inbox/texte_en.py` (Schlüssel `web.*`), `requirements.txt` (Testwerkzeuge `playwright`, `axe-playwright-python`; freigegeben in #5), `.github/workflows` unverändert (Tests auf GitHub bis 01.01. abgeschaltet, #70; die Oberflächentests überspringen sich ohne Browser).
- **Gelesen:** `inbox/anmeldung.py` (Aufgabe, Anlegen, Anmelden), `docs/web-app.md`, `docs/sicherheit.md`.

## Festlegungen

| Thema | Festlegung |
|---|---|
| Offene Pfade (nur GET, ohne Sitzung) | `/`, `/app.js`, `/app.css`, `/robots.txt`, `/api/texte`. Sie enthalten keine Daten der Instanz. Jeder andere Pfad antwortet unangemeldet unverändert wie bisher. |
| Inhaltsrichtlinie | Auf den ausgelieferten Dateien: `default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self'; connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'`. Kein Inline-Skript, kein Inline-Stil, keine fremden Adressen. |
| Suchmaschinen | `robots.txt` mit `Disallow: /`, dazu bestehender Kopf `X-Robots-Tag` und `<meta name="robots" content="noindex, nofollow">`. Titel und Inhalt der Hülle nennen weder Namen noch Zweck der App. |
| Texte | Die Seite holt `/api/texte`: alle Schlüssel `web.*` in der Sprache aus `Accept-Language` (Platzhalter bleiben als `{n}` stehen). Sichtbare Texte stehen nur im Katalog (de/en), nie in `app.js`/`index.html`. |
| Seiten | Hash-Adressen: `#/anmelden`, `#/erstes-geraet`, `#/eingang`, `#/personen`, `#/suche`, `#/einstellungen`. Beim Start fragt die Seite `GET /api/anmeldung/geraete`: 200 = angemeldet (Rahmen, Standard `#/eingang`), sonst Seite „Anmelden“. Angemeldet ist `#/anmelden` nicht erreichbar, unangemeldet nur `#/anmelden` und `#/erstes-geraet`. |
| Anmelden | Knopf „Mit Passkey anmelden“: `POST /api/anmeldung/aufgabe` (`zweck: anmelden`), `navigator.credentials.get` mit `rpId` der Antwort und `userVerification: required`, `POST /api/anmeldung/anmelden` mit `clientDataJSON`, `authenticatorData`, `signature`, `id`. Erfolg lädt die Seite neu. |
| Erstes Gerät | Felder „Code“ und Name; Knopf „Passkey anlegen“: Aufgabe `zweck: anlegen` mit Code und Name, `navigator.credentials.create` (ES256, residente Schlüssel, `userVerification: required`, `attestation: none`), `POST /api/anmeldung/anlegen` mit `clientDataJSON`, `attestationObject`. Zu `#/erstes-geraet` führt kein Verweis auf der Seite „Anmelden“; die Adresse nennt der Server beim Ausgeben des Codes. |
| Fehler | Lehnt der Dienst ab oder bricht der Nutzer die Passkey-Abfrage ab, erscheint ein kurzer Text (`web.fehler`), nichts Technisches, und der Knopf ist wieder frei. |
| Eingabe fremder Inhalte | Alles aus Antworten wird mit `textContent` gesetzt, nie als HTML. |
| Navigation | Vier Einträge „Eingang“, „Personen“, „Suche“, „Einstellungen“; unter 768 px Breite unten als Leiste, ab 768 px links als Spalte; Tippflächen mindestens 44 px, Eingabefelder 16 px, kein Überrollen, Höhenausgleich (`100dvh`, `env(safe-area-inset-bottom)`). Der aktive Eintrag trägt `aria-current="page"`. |
| Gestaltung | Farben und Schrift nach `entwurf.html` (Grün `#1F6F5B`, Hintergrund `#F2F4F0`), helle Darstellung; `prefers-color-scheme: dark` ersetzt die Farben durch dunkle mit ausreichendem Kontrast. Schrift: Systemschrift (keine fremde Adresse wegen der Inhaltsrichtlinie). |
| Tests | `tests/test_seiten.py` gegen den Dienst (ohne Browser). `tests/test_oberflaeche.py` mit Playwright gegen den echten Dienst auf einem lokalen Port in Chromium, Firefox, WebKit; Passkey-Ablauf mit virtuellem Passkey (CDP) nur in Chromium, in Firefox und WebKit wird die Sitzung direkt angelegt; Barrierefreiheit mit axe; fehlen die Browser, werden die Tests übersprungen. |

### Neue Texte (de / en)

Bereits freigegeben (Kommentar in #5): alle Texte der Seiten „Anmelden“ und „Erstes Gerät“ sowie die vier Navigationsnamen, wörtlich. Neu, nicht im Entwurf: `web.fehler` – de „Das hat nicht geklappt. Bitte versuche es noch einmal.“ / en „That didn’t work. Please try again.“ Englisch zu den freigegebenen Texten: sinngemäß, gleiche Schlüssel und Platzhalter.

## Scope

### Estimated Changes

- Dateien: 4 App-Code (`seiten.py`, `index.html`, `app.js`, `app.css`) plus `dienst.py` und Kataloge; etwa +250 Zeilen App-Code, dazu Tests.
- Neue Berechtigungen, Info.plist, AppStorage: keine. Neue Abhängigkeiten: nur Testwerkzeuge (freigegeben).

### Nicht in diesem Paket

Inhalte von Eingang, Personen, Suche, Einstellungen (4c–4e), Manifest, Service Worker, Vorrat (4f), Abmelden und Gerät hinzufügen (4e).

## Acceptance Criteria

- **AC-1:** GIVEN keine Sitzung / WHEN `GET /`, `/app.js`, `/app.css`, `/robots.txt`, `/api/texte` / THEN antwortet der Dienst mit 200 und dem passenden Inhaltstyp; jeder andere Pfad (auch `/index.html`, `/api/stand`) antwortet weiter mit 401.
- **AC-2:** GIVEN die ausgelieferten Dateien / WHEN man ihre Köpfe liest / THEN tragen sie die Inhaltsrichtlinie aus den Festlegungen, `no-store`, `X-Robots-Tag: noindex, nofollow` und `nosniff`; die Seite enthält kein Inline-Skript, kein Inline-Stil und keine Adresse außer der eigenen.
- **AC-3:** GIVEN `/robots.txt` und die Hülle / THEN sperren sie Suchmaschinen (`Disallow: /`, Meta `noindex`), und weder Titel noch Text der Hülle nennen Namen oder Zweck der App.
- **AC-4:** GIVEN `/api/texte` mit `Accept-Language` de oder en / THEN liefert es genau die Schlüssel `web.*` in dieser Sprache, ohne Platzhalter zu füllen, und beide Kataloge haben dieselben `web.*`-Schlüssel mit denselben Platzhaltern.
- **AC-5:** GIVEN `index.html` und `app.js` / THEN enthalten sie keinen sichtbaren deutschen oder englischen Text; Texte kommen nur aus dem Katalog.
- **AC-6:** GIVEN ein Browser ohne Sitzung öffnet `/` / THEN erscheint die Seite „Anmelden“ mit Überschrift, Satz, Knopf „Mit Passkey anmelden“ und dem Hinweis auf neue Geräte, ohne Navigation.
- **AC-7:** GIVEN ein Browser öffnet `/#/erstes-geraet` ohne Sitzung / THEN erscheint die Seite „Erstes Gerät einrichten“ mit Feldern „Code“ und Name und Knopf „Passkey anlegen“.
- **AC-8:** GIVEN Chromium mit virtuellem Passkey und ein vom Server ausgegebener Code / WHEN Code und Name eingegeben und „Passkey anlegen“ getippt werden / THEN ist der Browser angemeldet und zeigt den Rahmen mit Navigation (`#/eingang`).
- **AC-9:** GIVEN der Passkey aus AC-8 und eine neue Sitzung des Browsers ohne Cookie / WHEN „Mit Passkey anmelden“ getippt wird / THEN ist er angemeldet und sieht den Rahmen.
- **AC-10:** GIVEN ein falscher Code oder eine abgebrochene Passkey-Abfrage / THEN erscheint `web.fehler`, der Knopf ist wieder bedienbar und es gibt keine Sitzung.
- **AC-11:** GIVEN ein angemeldeter Browser / WHEN er `#/anmelden` oder `#/erstes-geraet` öffnet / THEN landet er auf dem Eingang; unangemeldet führt `#/eingang` (und jede andere Adresse) zur Seite „Anmelden“.
- **AC-12:** GIVEN angemeldet / THEN zeigt der Rahmen die vier Einträge; unter 768 px Breite liegt die Navigation unten, ab 768 px links; der aktive Eintrag trägt `aria-current="page"` und jeder Eintrag öffnet seine Seite mit Überschrift.
- **AC-13:** GIVEN die Seiten in 390 und 1280 px Breite / THEN sind alle Tippflächen mindestens 44 px hoch, Eingabefelder 16 px groß, die Seite rollt nicht seitwärts und weder Texte noch Knöpfe werden abgeschnitten.
- **AC-14:** GIVEN die Seiten „Anmelden“, „Erstes Gerät“ und der Rahmen, hell und dunkel / THEN meldet axe keinen Verstoß (Kontrast, Beschriftungen, Landmarken).
- **AC-15:** GIVEN Inhalte aus einer Antwort mit HTML-Zeichen / THEN erscheinen sie als Text (Prüfung am Fehlertext der Seite mit einem Dienst, der `<img src=x onerror=…>` meldet); es entsteht kein Element.
- **AC-16:** GIVEN die Tests in Chromium, Firefox und WebKit / THEN laufen AC-6, AC-7, AC-11 (unangemeldet), AC-12 bis AC-14 in allen drei Browsern; AC-8 bis AC-10 in Chromium; in Firefox und WebKit zusätzlich der Rahmen mit direkt angelegter Sitzung.

## Definition of Done

- Alle Acceptance Criteria durch Tests belegt (erst rot, dann grün); `pytest` lokal grün, Browser-Tests in allen drei Browsern.
- Die App im Browser als Nutzer durchgespielt (Anmelden, Erstes Gerät, Navigation) mit dem Stand, der ausgeliefert wird.
- Dokumentation (`docs/umsetzung.md`, `docs/web-app.md`) und Issue #57 aktualisiert.

## Test Plan

- `tests/test_seiten.py` (ohne Browser): AC-1 bis AC-5.
- `tests/test_oberflaeche.py` (Playwright, drei Browser): AC-6 bis AC-16; Server auf lokalem Port mit `Einstellungen(adresse=http://localhost:<port>)`, Code über `Anmeldung.code_ausstellen()`, virtueller Passkey über CDP nur in Chromium.
