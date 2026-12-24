---
entity_id: web-app-vorrat
type: feature
created: 2026-12-24
updated: 2026-12-24
status: entwurf
workflow: web-app-vorrat
version: "1.0"
tags: [web-app, pwa, service-worker, indexeddb, offline, vorrat, sicherheit]
---

# Web-App: installierbar und 30 Tage ohne Netz (Issue #16, Paket 4f; Teil von Epic #2)

## Zweck

Die Web-App lässt sich auf dem Startbildschirm ablegen, startet ohne Netz und zeigt dann die letzten 30 Tage (Nachrichten, Personen, Termine). Ohne Netz wird gelesen und im Vorrat gesucht, geändert wird nur mit Netz (`docs/web-app.md#ohne-netz`). Nur erfundene Daten in Tests und Beispielen.

## Was schon freigegeben ist

Im Vorgänger (`henemm/unified-inbox` #61) steht nur der Aufgabentext, keine Kommentare, keine Entwürfe. Freigegeben ist der Wortlaut der Einstellungen vom 23.12.2026 (Kommentar in #16, 24.12.2026): „Vorrat: letzte 30 Tage, {n} Nachrichten“, „Vorrat löschen“, „Abmelden“ (macht #47), „Version {v} · aktuell“, „Auf Neueres prüfen“, „Aktualisieren“. Alles Weitere Sichtbare (Hinweis ohne Netz, Rückfrage beim Löschen, Hinweis auf Neues) ist Entwurf und kommt vor dem Bauen als Vorschau zur Freigabe.

## Festlegungen

### 1. Installierbar

| Thema | Festlegung |
|---|---|
| Manifest | `/manifest.webmanifest` (Name, Kurzname, `display: standalone`, `start_url: /`, `scope: /`, Farben, Symbole 192 und 512 px, maskierbar), ohne Sitzung abrufbar wie die übrige Hülle. Apple-Symbol und `theme-color` im `index.html`. |
| Inhaltsrichtlinie | Um `manifest-src 'self'` und `worker-src 'self'` erweitert; sonst unverändert streng (kein Inline-Code, nichts Fremdes). |
| Dauerhafter Speicher | Nach der ersten Anmeldung und dem ersten gelungenen Abgleich `navigator.storage.persist()`; das Ergebnis steht in den Einstellungen. Auf iPhone gilt: Eine nicht abgelegte Seite verliert ihren Speicher nach etwa einer Woche ohne Nutzung; abgelegt bleibt er. Die App weist darauf einmal hin („Zum Startbildschirm hinzufügen, damit der Vorrat bleibt“). Vor dem Bauen von Teil 3 an der aktuellen WebKit-Dokumentation belegen. |

### 2. Service Worker und Versionshinweis ohne Phantom-Updates

| Thema | Festlegung |
|---|---|
| Version | Kurzer Prüfwert über alle Dateien der Hülle (`index.html`, `app.js`, `app.css`, Manifest, Symbole), beim Start des Dienstes berechnet. `sw.js` wird mit dieser Version im Text ausgeliefert, `Cache-Control: no-cache`. Ändert sich nichts an den Dateien, bleiben die Bytes von `sw.js` gleich, und der Browser sieht kein Update. Das ist die Wurzel gegen Phantom-Updates (kein Zeitstempel, keine Zufallszahl). |
| Vorrat der Hülle | Beim Installieren legt der Worker alle Dateien der Hülle in einen Cache `huelle-<version>`; beim Aktivieren verschwinden alle älteren Caches. `/api/texte` wird je Sprache mit Netz zuerst, sonst aus dem Cache geliefert. **Alles andere unter `/api/` geht nie durch den Worker-Cache** (Nachrichten liegen nur im Vorrat der Datenbank, wo sie sich löschen lassen). Anmelde-Aufrufe fasst der Worker nicht an. |
| Kein sofortiges Übernehmen | Kein `skipWaiting`, kein `clients.claim` beim Start. Eine neue Version wartet, bis der Nutzer „Aktualisieren“ tippt oder die App neu startet. |
| Wann gilt „Neueres da“ | Nur wenn ein wartender Worker existiert **und** schon ein steuernder Worker da ist **und** die Versionen verschieden sind. Die allererste Installation, das Neuladen mit gleicher Version und ein Prüflauf ohne Änderung zeigen nie einen Hinweis. |
| Prüfen | Beim Start und wenn die App wieder sichtbar wird, höchstens alle 6 Stunden und nur mit Netz; „Auf Neueres prüfen“ prüft sofort und antwortet „Version {v} · aktuell“ oder „Neue Version bereit“. |
| Aktualisieren | Tippen schickt dem wartenden Worker die Nachricht zum Übernehmen; nach dem Wechsel lädt die Seite **genau einmal** neu (Schutz gegen Schleifen). Der Vorrat in der Datenbank bleibt dabei unberührt. |
| Version anzeigen | Die Seite fragt den steuernden Worker nach seiner Version; ohne Worker (nicht unterstützt, privates Fenster) steht dort „Version {v}“ aus dem Dienst und der Hinweis „ohne Netz-Vorrat“ entfällt still. |

### 3. Vorrat der letzten 30 Tage

| Thema | Festlegung |
|---|---|
| Ort | IndexedDB `vorrat`, Speicher je Art: `unterhaltungen`, `nachrichten`, `einordnungen`, `personen`, `termine`, `heute`, `meta` (Stand, Zeitpunkt des Abgleichs, Sprache). |
| Inhalt | Unterhaltungen mit Nachricht in den letzten 30 Tagen samt diesen Nachrichten und Einordnungen; die Personen, die darin vorkommen, mit ihrem Verlauf; Termine von 30 Tagen zurück bis 14 Tage voraus (so weit zeigt es die Seite Termine); Heute und Überblick. **Nicht** im Vorrat: Einstellungen, Zugänge, Gerätelisten, Kopplungscodes. Was „Nicht für Claude“ ist, liegt im Vorrat (wie auf dem Server in der Web-App). |
| Schnittstelle | Neu `GET /api/vorrat?stand=<n>`: antwortet `{stand, unveraendert: true}`, wenn der Stand gleich ist, sonst den vollständigen Schnappschuss der letzten 30 Tage in einem Stück (nach Art gegliedert, in der Form der bestehenden Schnittstellen). Nur lesend, hinter der Sitzung, in der Prüfstelle `_zugang` wie alle anderen. |
| Abgleich beim Start | Die Seite zeigt sofort aus dem Vorrat und fragt dann im Hintergrund `/api/vorrat?stand=<letzter>`. Bei Änderung wird der Vorrat **ersetzt, nicht nachgezogen**: eine einzige Transaktion (ganz oder gar nicht, bei Abbruch bleibt der alte Vorrat). Grund: Löschungen auf dem Server (Person vergessen, geleerte Gruppen) kommen nur so verlässlich an; ein Nachziehen bräuchte ein Löschprotokoll. Das Fenster von 30 Tagen schneidet die App außerdem bei jedem Start lokal zu, auch wenn sich der Stand nicht geändert hat. |
| Ohne Netz | Alle Lese-Seiten (Heute, Überblick, Eingang mit Filtern, Unterhaltung, Personen, Person, Termine, Termin) lesen aus dem Vorrat; ein schmaler Hinweis „Stand vom {Zeitpunkt}, ohne Netz“. Knöpfe, die ändern (bestätigen, einstufen, Person ändern), sind ausgeblendet oder gesperrt mit dem Hinweis „Nur mit Netz“. |
| Suche im Vorrat | Ohne Netz sucht die Seite Suche im Vorrat: Wörter, ohne Groß/Klein und ohne Akzentunterschied, Treffer nach Unterhaltung gebündelt, Auszug rund um die Fundstelle. **Abweichung:** Der Dienst nutzt Volltext mit Wortstämmen, der Vorrat nur Wortanfänge; Treffer können sich leicht unterscheiden, die Seite sagt „Suche im Vorrat“. Setzt die Suche (#39) voraus. |
| Vorrat löschen | Einstellungen, Abschnitt „Dieses Gerät“: „Vorrat: letzte 30 Tage, {n} Nachrichten“ und „Vorrat löschen“, mit Rückfrage auf der Seite. Löscht die Datenbank `vorrat` vollständig und den Stand, nicht den Vorrat der Hülle. Danach lädt die App beim nächsten Start (mit Netz) neu, ohne Netz zeigt sie „Kein Vorrat auf diesem Gerät“. |

## Was geschieht mit dem Vorrat bei …

| Ereignis | Folge für den Vorrat | Begründung und Grenze |
|---|---|---|
| **Abmelden** (auf diesem Gerät, #47) | Wird vor dem Beenden der Sitzung gelöscht, und der Nutzer sieht das vorher („Auch der Vorrat auf diesem Gerät wird gelöscht“). | Wer sich bewusst abmeldet, will nichts liegen lassen; das Gerät ist in der Hand. Neu gegenüber `web-app.md` („Abmelden aus der Ferne löscht nichts“): das gilt weiter für die Ferne, hier ist es das eigene Gerät. **Braucht das Ja des Betreibers** (siehe Entscheidungen). |
| **Entziehen eines Geräts** (von einem anderen Gerät aus) | Aus der Ferne wird nichts gelöscht. Sobald das entzogene Gerät mit Netz startet, antwortet der Dienst auf den Abgleich mit 401; die App löscht dann den Vorrat und zeigt die Anmeldung. | Ein Gerät ohne Netz behält 30 Tage Nachrichten, so bleibt es beschlossen (`sicherheit.md`: „löscht nichts aus der Ferne“); geschützt nur durch die Gerätesperre. Ein Dieb im Flugmodus liest weiter. Wer das ändern will, braucht eine Frist (Vorrat verfällt, wenn 7 Tage kein Abgleich gelang); das ist eine Produktentscheidung, nicht Teil dieses Pakets. |
| **Sitzung abgelaufen** (14 Tage ohne Gebrauch, 90 Tage Höchstdauer) | Wie beim Entziehen: Beim ersten 401 wird der Vorrat gelöscht. | Von außen ist der Ablauf nicht vom Entzug zu unterscheiden („alle Fehlschläge gleich“), und die Anmeldung füllt den Vorrat in einem Zug neu. Kosten: Wer 15 Tage am Stück offline war, muss sich neu anmelden und hat dann kurz nichts. |
| **Person vergessen** | Auf diesem Gerät: Nach dem erfolgreichen Aufruf stößt die App sofort einen Abgleich an; Person, Notiz, Merkmale und Verlauf verschwinden aus dem Vorrat, die Nachrichten bleiben ohne Kontakt (wie auf dem Server). Auf anderen Geräten: beim nächsten Abgleich mit Netz. | Vollständigkeit „ersetzen statt nachziehen“. Grenze: Ein anderes Gerät, das nie wieder Netz hat, behält die Person. Lässt sich ohne Löschen aus der Ferne nicht lösen (wie beim Entziehen). |
| **Leeren abgewählter Gruppen** (nach 30 Tagen, `abgewaehlte_gruppen_loeschen`) | Beim nächsten Abgleich mit Netz fehlen die Nachrichten im Schnappschuss, der Vorrat wird ersetzt, sie verschwinden. Bis zur Löschung (30 Tage nach der Abwahl) gehören sie zum Vorrat wie auf dem Server. | Die Frist von 30 Tagen ist gleich der Länge des Vorrats; im ungünstigen Fall liegen die Nachrichten höchstens bis zum nächsten Abgleich länger auf dem Gerät. Nimmt der Betreiber die Abwahl zurück, kommen sie mit dem nächsten Abgleich wieder, soweit sie noch auf dem Server liegen. |

## Zuschnitt in Teile (Vorschlag)

Alles zusammen liegt weit über der Grenze von 250 Zeilen App-Code. Vorschlag: vier Issues unter #16 als Epic, Reihenfolge wie unten, je mit eigener Spec, Tests (Chromium, Firefox, WebKit) und Durchlauf im Simulator.

| Teil | Inhalt | App-Code (Schätzung) | Setzt voraus |
|---|---|---|---|
| **4f-1 Installierbar und Hülle ohne Netz** | Manifest, Symbole, Richtlinie, `sw.js` mit Version und Hüllen-Cache, Versionsprüfung und „Aktualisieren“, Einstellungen: Abschnitt Version; Test gegen Phantom-Updates | ≈250 (Python ≈90, Skript ≈120, Stil ≈20, Texte) | nichts; kann sofort |
| **4f-2 Schnittstelle `/api/vorrat`** | Schnappschuss und Stand-Kurzantwort im Dienst, Tests (unangemeldet 401, gleicher Stand, Löschfolgen nach Person vergessen und Gruppenleeren, nur erfundene Daten) | ≈150 Python | nichts; parallel zu 4f-1 |
| **4f-3 Vorrat und Lesen ohne Netz** | IndexedDB, Abgleich beim Start (ersetzen, ganz oder gar nicht), Zuschneiden nach 30 Tagen, Lese-Seiten Heute, Überblick, Eingang, Unterhaltung, Personen, Person, Termine aus dem Vorrat, Hinweis „ohne Netz“, dauerhafter Speicher | ≈250 (möglichst als eigene Datei `vorrat.js`; sonst weicht es auf zwei Teile aus) | 4f-1, 4f-2 |
| **4f-4 Suche im Vorrat, Vorrat löschen, Löschfolgen** | Suche ohne Netz, Abschnitt „Dieses Gerät“ (Zahl, „Vorrat löschen“ mit Rückfrage), Löschen bei 401, bei Abmelden und nach Person vergessen | ≈200 | 4f-3, #39 (Suche), #47 (Abmelden) |

Reihenfolge nach dem Bauen der übrigen offenen Teile: #39, #47 und #50 ändern dieselben Dateien (`app.js`, Textkatalog, `app.css`). 4f-1 und 4f-2 berühren davon wenig (neue Dateien, ein Abschnitt in Einstellungen), 4f-3 und 4f-4 greifen in viele Seiten ein und beginnen erst, wenn #39 und #47 auf `main` sind. Neue Textschlüssel aus Teil 4f gehen ans Ende ihrer Gruppen, um Zusammenführungen klein zu halten.

## Abhängigkeiten und Nebenwirkungen

- Keine neuen Pakete (Service Worker, IndexedDB, Manifest sind Browser-Funktionen; Tests wie bisher Playwright).
- Neue Pfade ohne Sitzung: `/manifest.webmanifest`, `/sw.js`, Symbole. Neuer Pfad mit Sitzung: `/api/vorrat`. `OFFEN` in `seiten.py` und der Test „ohne Sitzung keine Daten“ ziehen nach.
- Mitteilungen ein/aus (in `docs/web-app.md` unter „Dieses Gerät“): braucht die Anmeldung für Web-Push (#26). Der Schalter käme mit #26, nicht mit 4f, damit er nie ohne Wirkung zu sehen ist.
- Tests: Der Worker läuft in Chromium, Firefox und WebKit; Ohne-Netz-Fall mit Playwright (`context.set_offline`). Hinweis: Worker-Tests brauchen `localhost` oder TLS; die vorhandene Testumgebung (feste Uhr, WebKit-Sitzung) liefert das. Der Durchlauf auf einem Gerät mit iOS bleibt Hennings Gerät und wird nur auf sein Wort gemacht; bis dahin Simulator.

## Alternativen

- **Antworten der Schnittstelle im Worker-Cache statt eigener Datenbank:** weniger Code, aber Suche, Filter und Löschen lassen sich nicht sauber steuern, und Nachrichten stünden neben der App-Hülle. Würde gewinnen, wenn die Offline-Seiten nur genau die Adressen der Online-Seiten läsen und es keine Suche ohne Netz gäbe.
- **Nachziehen mit Löschprotokoll statt Ersetzen:** kleiner Datenverkehr bei großen Vorräten, braucht aber ein Protokoll gelöschter Dinge auf dem Server (neue Tabelle, neue Löschpflicht). Gewinnt, sobald ein vollständiger Schnappschuss spürbar langsam wird (Richtwert: über 5 MB oder über 3 s auf dem Handy); die Stand-Kurzantwort verhindert den Normalfall.
- **Vorrat nach Frist ohne Abgleich verfallen lassen** (z. B. 7 Tage): würde das Verlust-Risiko mindern, widerspricht aber „30 Tage ohne Netz“; nur mit Entscheidung des Betreibers.

## Offene Entscheidungen des Betreibers

1. Löscht „Abmelden“ auf diesem Gerät den Vorrat? Empfehlung: ja.
2. Löscht ein Gerät den Vorrat beim ersten Nein des Dienstes (Entzug oder Ablauf der Sitzung)? Empfehlung: ja.
3. Der Schalter „Mitteilungen“ kommt mit #26. Empfehlung: ja.

## Akzeptanzkriterien (gelten je Teil für den ihm zugeordneten Anteil)

1. Die App lässt sich installieren: gültiges Manifest, Worker aktiv, Symbole erreichbar; ohne Sitzung nur die Hülle, nie Daten.
2. Neuer Besuch, Neuladen und Prüflauf ohne Änderung zeigen keinen Hinweis auf Neues; nach geänderter Hülle genau einen, „Aktualisieren“ wechselt und lädt einmal neu.
3. Ohne Netz startet die App mit Hülle und Texten.
4. Nach einem Abgleich zeigen Heute, Eingang, Unterhaltung, Personen, Person und Termine ohne Netz den Stand von 30 Tagen; älteres fehlt; Änderungen sind gesperrt.
5. Ein Abgleich, der mittendrin abbricht, lässt den alten Vorrat unverändert.
6. Person vergessen und geleerte Gruppen sind nach dem nächsten Abgleich aus dem Vorrat verschwunden.
7. 401 beim Abgleich leert den Vorrat und zeigt die Anmeldung; Abmelden leert ihn vor dem Beenden der Sitzung (nach Entscheidung 1 und 2).
8. „Vorrat löschen“ leert die Datenbank, nicht die Hülle; die Zahl der Nachrichten stimmt.
9. Suche ohne Netz findet Wörter im Vorrat, gebündelt nach Unterhaltung.
10. Alle Texte aus dem Katalog (Deutsch und Englisch); Eingaben ≥ 16 px, Tippflächen ≥ 44 px; Kontrast hell und dunkel; Tests in Chromium, Firefox und WebKit grün.
