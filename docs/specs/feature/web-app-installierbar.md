---
entity_id: web-app-installierbar
type: feature
created: 2026-12-25
updated: 2026-12-25
status: entwurf
workflow: web-app-installierbar
version: "1.0"
tags: [web-app, pwa, service-worker, manifest, version]
---

# Web-App: installierbar, Service Worker mit Versionshinweis (Issue #55, Teil 1 von 4 zu #16)

## Zweck

Die Web-App lässt sich auf dem Startbildschirm ablegen und startet auch ohne Netz mit ihrer Oberfläche (Hülle und Texte). Neue Versionen erscheinen als Hinweis und werden per Tipp übernommen, nie von selbst und nie als falscher Alarm. Das ist die Grundlage für den Vorrat ohne Netz (#57) und Mitteilungen (#26, setzt seine Mitteilungen in diesen Worker). Übergeordnete Spec: `docs/specs/feature/web-app-vorrat.md`, Abschnitte 1 und 2; hier gilt nur, was für dieses Paket nötig ist. Nur erfundene Daten.

## Sichtbares und Wortlaut

Gestaltung und Bausteine sind mit dem Konzept für Hinweise freigegeben (#62, `web-app-hinweise`): Leiste oben mit „Neue Version bereit“ und Knopf „Aktualisieren“ (Texte `web.hinweis.neue_version`, `web.hinweis.aktualisieren` und `leisteSetzen('version', …)` gibt es schon). Der Wortlaut des Abschnitts Version in den Einstellungen ist am 23.12.2026 freigegeben (Kommentar in #16): „Version {v} · aktuell“, „Auf Neueres prüfen“, „Aktualisieren“. Neu und damit Entwurfsvorschlag, nur Verbindung dieser Texte, kein neues Aussehen: Überschrift „Version“ (Abschnitt unter „Dieses Gerät“, gleiche Karte und Knopfform wie dort); nach dem Prüfen ohne Neues steht „Version {v} · aktuell“, mit Neuem „Neue Version bereit“ und der Knopf „Aktualisieren“; ohne Worker (nicht unterstützt, privates Fenster) steht nur „Version {v}“ ohne Prüfknopf. Das Platzhalter-Symbol ist nur ein schlichtes Quadrat in der Akzentfarbe mit Buchstabe; das endgültige Symbol kommt mit #149.

## Festlegungen

| Thema | Festlegung |
|---|---|
| Manifest | `GET /manifest.webmanifest` (Inhaltstyp `application/manifest+json`), ohne Sitzung: Name, Kurzname, `display: standalone`, `start_url: /`, `scope: /`, Farben, Symbole 192 und 512 px (je einmal normal, einmal `maskable`). Texte auf Deutsch (Sprache der Instanz-Vorgabe der App), keine Adresse der Instanz im Text. |
| Symbole | `/symbol-192.png`, `/symbol-512.png`, `/symbol-apple.png` (180 px) als Dateien im Ordner `oberflaeche`, ohne Sitzung; ohne Bildbibliothek erzeugt und eingecheckt. `index.html` bekommt Manifest-Verweis, `apple-touch-icon` und `theme-color`. |
| Inhaltsrichtlinie | Um `manifest-src 'self'` und `worker-src 'self'` erweitert, sonst unverändert (kein Inline-Code, nichts Fremdes). |
| Hülle | `index.html`, `app.js`, `hinweise.js`, `app.css`, Manifest und Symbole. Neue Dateien der Hülle erscheinen in einer Liste (`HUELLE`) in `seiten.py`, aus der Auslieferung, Version und Cache-Liste kommen. |
| Version | Kurzer Prüfwert (SHA-256, die ersten 12 Hexzeichen) über Pfad und Inhalt aller Dateien der Hülle in fester Reihenfolge, beim Start des Dienstes berechnet. Kein Zeitstempel, keine Zufallszahl. |
| `sw.js` | `GET /sw.js` ohne Sitzung, Inhaltstyp `text/javascript`, `Cache-Control: no-cache`, `Service-Worker-Allowed: /`. Die Datei `sw.js` im Ordner enthält den Platzhalter `__VERSION__`, den der Dienst beim Start durch die Version ersetzt und mit der Liste der Hülle versieht. Gleiche Dateien ergeben gleiche Bytes, daher kein Update im Browser. |
| Cache | `install`: alle Dateien der Hülle in `huelle-<version>`; `activate`: alle anderen Caches mit Namen `huelle-*` löschen. `/api/texte`: mit Netz zuerst, bei Erfolg in den Cache der Hülle, sonst aus ihm (Schlüssel enthält die Sprache). Anfragen der Seite „Navigation“ (`/`) werden bei fehlendem Netz mit `index.html` aus dem Cache beantwortet. **Alles andere unter `/api/` und alle Nicht-GET-Anfragen fasst der Worker nie an** (kein Cache, kein `respondWith`), auch nicht Anmelde-Aufrufe. |
| Kein Sofort-Übernehmen | Kein `skipWaiting` beim Installieren, kein `clients.claim` beim Aktivieren. Ein wartender Worker wartet auf die Nachricht `{art: 'uebernehmen'}`; erst dann `skipWaiting`. |
| Wann „Neueres da“ | Nur wenn ein wartender Worker existiert **und** schon ein steuernder Worker da ist **und** die Versionen verschieden sind. Version des Workers erfragt die Seite per Nachricht `{art: 'version'}` an den Worker (Antwort über den Kanal). Erstinstallation, Neuladen mit gleicher Version und Prüflauf ohne Änderung zeigen nie einen Hinweis. |
| Prüfen | Neues Modul `inbox/oberflaeche/version.js` (ausgeliefert unter `/version.js`, Teil der Hülle): registriert den Worker beim Start; `registration.update()` beim Start, wenn die App wieder sichtbar wird, höchstens alle 6 Stunden und nur wenn `navigator.onLine`; „Auf Neueres prüfen“ prüft sofort und liefert „aktuell“ oder „neu bereit“. Bei „neu bereit“: `leisteSetzen('version', {text: t('web.hinweis.neue_version'), aktion: {text: t('web.hinweis.aktualisieren'), tun}})`. |
| Aktualisieren | Tippen schickt dem wartenden Worker `{art: 'uebernehmen'}`; beim ersten `controllerchange` lädt die Seite **genau einmal** neu (Merker im Modul, kein Neuladen bei der Erstinstallation, wenn vorher kein steuernder Worker da war). Daten (Datenbank der Seite, später #57) bleiben unberührt. |
| Einstellungen | Abschnitt „Version“ nach „Dieses Gerät“, aus `version.js`. Die Version kommt vom steuernden Worker; ohne Worker aus `<meta name="huellenversion">` in `index.html`, das der Dienst beim Ausliefern setzt. |
| Betrieb | `betrieb/nginx-inbox.conf`: offene Wege `= /hinweise.js`, `= /version.js`, `= /sw.js`, `= /manifest.webmanifest`, `= /symbol-192.png`, `= /symbol-512.png`, `= /symbol-apple.png` mit derselben Drosselung wie `/app.js`; Test in `tests/test_betrieb.py`. Die Kopie der Instanz in `henemm-infra` zieht ein Folgeticket dort nach (nicht Teil dieses Repos). |

## Scope

Dateien und Nebenwirkungen:

- Neue Dateien im Ordner `oberflaeche`: `sw.js`, `version.js`, drei Symbole, Manifest (als Python-Wörterbuch in `seiten.py`, keine Datei). Geänderte: `seiten.py` (`DATEIEN`, `OFFEN`, Richtlinie, Version, `sw.js`, `index.html` mit Meta-Wert), `index.html`, `app.js` (Aufruf von `version.js`, Abschnitt Version), `app.css` (≈20 Zeilen), `texte_de.py`, `texte_en.py`, `nginx-inbox.conf`, Tests, `docs/web-app.md`.
- Keine neuen Pakete, keine Änderung an Berechtigungen oder Speicherformaten; kein neuer Speicher (kein IndexedDB, kein `storage.persist()`: kommt mit #57).
- `OFFEN` in `seiten.py` wächst um die neuen Wege; der Test „ohne Sitzung keine Daten“ zieht nach (jeder neue offene Weg liefert nur Hülle).
- Umfang: etwa 250 Zeilen App-Code (Python ≈90, Skripte ≈120, Stil ≈20, Texte), Tests gesondert.
- iOS: Worker laufen nur in abgelegten Web-Apps und im Browser mit TLS; Prüfung im Simulator, nicht auf Hennings Gerät (nur auf sein Wort).

## Alternativen

- **Version aus einem Zeitstempel des Starts:** einfacher, aber jeder Neustart des Dienstes erzeugte ein Phantom-Update. Gewinnt nie.
- **Worker aus Vite/Workbox erzeugt:** bringt einen Bauschritt und Abhängigkeiten; die Hülle ist klein genug für eine feste Liste. Würde gewinnen, wenn die Hülle in viele hashbare Dateien zerfällt.
- **`skipWaiting` mit sofortigem Neuladen:** weniger Code, aber unterbricht Eingaben. Verworfen (Vorgabe der Übergeordneten Spec).

## Acceptance Criteria

- **AC-1:** `/manifest.webmanifest` ist ohne Sitzung als `application/manifest+json` abrufbar und enthält Name, Kurzname, `display: standalone`, `start_url`, `scope` sowie die Symbole 192 und 512 px; alle Symbole sind ohne Sitzung erreichbar, `index.html` verweist auf Manifest, Apple-Symbol und `theme-color`.
- **AC-2:** Die Inhaltsrichtlinie enthält `manifest-src 'self'` und `worker-src 'self'` und sonst nur die bisherigen Quellen (kein Inline-Code, nichts Fremdes); ohne Sitzung liefern die neuen Wege nur die Hülle, nie Daten.
- **AC-3:** `sw.js` trägt die Version der Hülle im Text, kommt mit `Cache-Control: no-cache` und gleichen Bytes bei unveränderter Hülle (zwei Aufrufe, auch nach Neustart des Dienstes); ändert sich eine Datei der Hülle, ändert sich die Version.
- **AC-4:** Erstinstallation, Neuladen mit gleicher Version und ein Prüflauf ohne Änderung zeigen in Chromium, Firefox und WebKit nie „Neue Version bereit“.
- **AC-5:** Nach geänderter Hülle zeigt die Leiste genau einmal „Neue Version bereit“ mit „Aktualisieren“; Tippen wechselt zum neuen Worker und lädt die Seite genau einmal neu; danach ist kein Hinweis mehr da.
- **AC-6:** Ohne Netz startet die App nach einem ersten Besuch mit Hülle und Texten (Test mit `context.set_offline`); `/api/` außer `/api/texte` geht nie durch den Worker-Cache und Nicht-GET-Anfragen werden nie vom Worker beantwortet.
- **AC-7:** Einstellungen zeigen den Abschnitt Version: „Version {v} · aktuell“ und „Auf Neueres prüfen“; die Prüfung antwortet bei Gleichstand „aktuell“, bei Neuem „Neue Version bereit“ mit „Aktualisieren“; ohne Worker steht nur „Version {v}“ ohne Prüfknopf. Alle Texte in Deutsch und Englisch mit gleichen Schlüsseln und Platzhaltern; Tippflächen ≥ 44 px, Kontrast hell und dunkel.
- **AC-8:** Die Vorlage `nginx-inbox.conf` lässt `/sw.js`, `/manifest.webmanifest`, `/version.js`, `/hinweise.js` und die Symbole mit derselben Drosselung durch; der Test in `test_betrieb.py` prüft sie.
- **AC-9:** Tests laufen in Chromium, Firefox und WebKit grün; die bestehenden Tests bleiben grün.

## Test Plan

- `tests/test_seiten.py` (Dienst, ohne Browser): Manifest, Symbole, Richtlinie, `sw.js`-Bytes stabil und versionsabhängig, offene Wege liefern nur Hülle, Meta-Wert der Version.
- `tests/test_oberflaeche_version.py` (Chromium, Firefox, WebKit, Handy): Erstinstallation, Neuladen, Prüflauf ohne Änderung ohne Hinweis (Phantom-Test); geänderte Hülle zeigt genau einen Hinweis, „Aktualisieren“ lädt einmal neu; Start ohne Netz; Einstellungen Abschnitt Version, auch ohne Worker; Tippflächen ≥ 44 px (Größe des Knopfes „Auf Neueres prüfen“ und „Aktualisieren“) und Kontrast hell und dunkel mit dem vorhandenen axe-Prüfer (wie `test_oberflaeche_hinweise.py`).
- `tests/test_texte.py`: gleiche Schlüssel und Platzhalter in Deutsch und Englisch; `tests/test_betrieb.py`: offene Wege der Vorlage.
- Durchlauf im Simulator (iOS, Safari/abgelegte Web-App) vor der Übergabe; kein Gerät von Henning.

## Definition of Done

Build und alle Tests grün (drei Browser), Durchlauf im Simulator belegt, `docs/web-app.md` und `docs/umsetzung.md` aktualisiert, Issue #55 mit Nachweis kommentiert.
