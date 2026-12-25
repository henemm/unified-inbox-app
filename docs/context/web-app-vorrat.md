# Kontext: Web-App-Vorrat (Issue #57, Paket 4f-3; Teil von #16)

Spec (Entwurf, liegt im Repo): `docs/specs/feature/web-app-vorrat.md`. Abnahme: Akzeptanzkriterien 4 bis 8 und 10; Tests in Chromium, Firefox, WebKit (Ohne-Netz mit `set_offline`); Durchlauf im Simulator.

## Voraussetzungen (alle erfüllt)

- #55 (4f-1) zu: Manifest, `sw.js` (Hülle, Version, nur `/api/texte` im Cache, alles andere unter `/api/` nie), `version.js`, Einstellungen-Abschnitt Version.
- #56 (4f-2) zu: `inbox/vorrat.py` (`schnappschuss`), `GET /api/vorrat` in `dienst.py` (Zeile 376/807). `?stand=` Kurzantwort `{stand, unveraendert}` ist in der Spec vorgesehen; vor dem Bauen prüfen, ob `vorrat_abrufen` sie liefert.
- #47 zu: „Abmelden“ in `app.js` `seiteEinstellungen` (Abschnitt „Dieses Gerät“, `abmelden()` ≈ Z. 1496), ruft `POST /api/anmeldung/abmelden`.
- #86/#130: Hinweisbausteine `hinweise.js` (`leisteSetzen`, `karten`, `ort`, `rueckfrage`, `leerstelle`, `sperren`/`entsperren`); Texte `web.hinweis.ohne_netz` („Ohne Netz · Stand von {zeit}“) und `web.hinweis.nur_mit_netz` sind schon im Katalog. Das Hinweis-Konzept aus #62 („Richtung A“) liegt damit vor; der Entwurf in `docs/artifacts/vorrat/` ist nur Vorarbeit, dessen Texte sind **nicht** freigegeben (Kommentar in #16, 24.12.2026).

## Betroffene Stellen

- Neu: `inbox/oberflaeche/vorrat.js` (IndexedDB `vorrat`: `unterhaltungen`, `nachrichten`, `einordnungen`, `personen`, `termine`, `heute`, `meta`; Abgleich ersetzen in einer Transaktion; Zuschnitt 30 Tage; Löschen; Zählung). In `seiten.py` in `DATEIEN`/`HUELLE` eintragen (Hülle-Cache und Version ziehen mit), Test „ohne Sitzung keine Daten“ passt `OFFEN` an.
- `app.js`: `holen()` (Z. 370) und `senden()` (Z. 38) sind die zentralen Abrufe; `holen` wird die Lesestelle, die ohne Netz aus dem Vorrat antwortet. Seiten dieses Pakets: Heute, Überblick, Eingang, Unterhaltung (`seiteHeute`, `seiteUeberblick`, `seiteEingang`, `seiteUnterhaltung`). Personen, Termine, Suche gehören nach #58.
- `starten()` (Z. 1640): Abgleich im Hintergrund nach dem Start; Erkennung 401 (JSON `fehler: anmeldung`) → Vorrat löschen und Anmeldung.
- Einstellungen „Dieses Gerät“: „Vorrat: letzte 30 Tage, {n} Nachrichten“, „Vorrat löschen“ mit `rueckfrage` und Zahl; `abmelden()` löscht vorher mit Ansage; Person vergessen (Person-Seite) stößt sofortigen Abgleich an.
- Texte: `texte_de.py`, `texte_en.py` (neue Schlüssel ans Ende der Gruppen); CSS nur wenig.
- Ohne Funktion bisher: Hinweis „Ohne Netz“ (Leiste), gesperrte Änderungs-Knöpfe (`sperren`).

## Löschregeln (nie weglassen)

Abmelden mit Ansage; „Vorrat löschen“; 401 nur bei Status 401 + JSON + `fehler: anmeldung`, nie bei Netzfehler, 5xx, Umleitung (302) oder fremder Seite mit 200 (Test je Fall); sofortiger Abgleich nach Person vergessen. Wird es zu groß (250–300 Zeilen), wandern Seiten nach #58, nie die Löschregeln.

## Risiken und offene Punkte

- **Wortlaut:** Texte für Rückfrage Löschen, Ansage Abmelden, „Kein Vorrat auf diesem Gerät“, Hinweis Startbildschirm sind nur Entwurf; nach #62 neu als Entwurf mit den Bausteinen zeigen und freigeben lassen (CLAUDE.md: erst zeigen, dann bauen). `web.hinweis.*` wiederverwenden, wo es passt.
- **WebKit-Beleg:** Dauerhafter Speicher / Löschung nach etwa einer Woche auf iPhone vor dem Bauen an der aktuellen WebKit-Dokumentation belegen (Spec verlangt es).
- **Test-Weg:** `tests/test_oberflaeche_version.py::test_start_ohne_netz` zeigt das Muster (`set_offline`, Chromium); WebKit-Sitzung kommt als Kopfzeile (`tests/test_oberflaeche.py` Z. 40). Löschfälle brauchen einen Dienst, der 401/5xx/302/fremde 200 liefert.
- **Größe:** Schätzung 250–300 Zeilen App-Code; Grenze beachten.
- **Geräte:** Kein Test auf Hennings iPhone; nur Simulator.
- **Alternative:** Antworten im Worker-Cache statt Datenbank; Nachziehen mit Löschprotokoll (Spec „Alternativen“).

## Analysis (20-analyse, 25.12.2026)

**Verstanden:** Paket 4f-3 baut den Vorrat auf dem Gerät (IndexedDB), den Abgleich beim Start, Lesen ohne Netz für Heute, Überblick, Eingang, Unterhaltung und die Löschregeln. Ohne die Löschregeln wird nichts ausgeliefert.

### Befunde am Code (geprüft)

1. `GET /api/vorrat?stand=` liefert die Kurzantwort `{stand, unveraendert}` schon (`dienst.py` `vorrat_abrufen`); Schnappschuss `{stand, unterhaltungen, personen, termine, heute, ueberblick}` (`vorrat.py`). Kein Dienst-Code nötig.
2. **Ohne Netz zeigt die App heute die Anmeldung:** `starten()` setzt `angemeldet = (await fetch('/api/anmeldung/geraete')).ok`; bei Netzfehler bleibt `angemeldet=false`, `zeigen()` leitet auf Anmeldung. Das ist die eigentliche Hürde für „startet ohne Netz“ (AK 3/4): Start muss bei Netzfehler (nicht bei 401!) mit vorhandenem Vorrat als angemeldet gelten. 401 JSON vs. Netzfehler/5xx/302/fremde 200 muss an einer Stelle unterschieden werden.
3. `holen(pfad)` ist die Lesestelle (22 Aufrufe). Ohne Netz dort in den Vorrat umleiten, je Pfad eine Leseform (Heute, Überblick, Eingang-Liste mit Filter, Unterhaltung). Das Nachbauen der Filter des Dienstes im Browser ist das Größenrisiko.
4. `abmelden()` (app.js ≈1496) ruft nur `senden(...abmelden)`; Löschen mit Ansage muss davor. `OFFEN`/`DATEIEN`/`HUELLE` in `seiten.py`: `vorrat.js` eintragen, Test „ohne Sitzung keine Daten“ anpassen.
5. Testmuster `tests/test_oberflaeche_version.py` (`set_offline`, Chromium); Löschfälle brauchen einen Testdienst mit 401/5xx/302/fremder 200.

### WebKit-Beleg (Spec verlangt ihn vor dem Bauen)

Safari-Tab: Skript-beschreibbarer Speicher (IndexedDB, Service-Worker-Registrierung) wird nach 7 Tagen Safari-Nutzung ohne Interaktion mit der Seite gelöscht; Apps auf dem Startbildschirm haben einen eigenen Tageszähler und sind davon ausgenommen. Quellen: [WebKit Bug 237350](https://bugs.webkit.org/show_bug.cgi?id=237350), [Bug 209501](https://bugs.webkit.org/show_bug.cgi?id=209501), [Apple Forum 710157](https://developer.apple.com/forums/thread/710157). Offen: Wirkung von `navigator.storage.persist()` auf iOS ist nicht belegt; die App darf sich darauf nicht verlassen, der Hinweis „Zum Startbildschirm hinzufügen“ bleibt die tragende Maßnahme, `persist()` ist nur Zusatz (Ergebnis anzeigen, nichts versprechen). Nachlesen in der aktuellen WebKit-Doku (Blog „Full Third-Party Cookie Blocking and More“, Abschnitt Home Screen) vor der Spec.

### Varianten

| | A: Vorrat in IndexedDB, `holen()` leitet um (Spec) | B: Antworten im Worker-Cache |
|---|---|---|
| Code | ≈250–300 Zeilen | ≈120 Zeilen |
| Löschen/Ersetzen | eine Transaktion, sauber | je Adresse, Löschprotokoll nötig |
| Filter ohne Netz | selbst nachbauen | nur gleiche Adressen |
| Nachrichten neben Hülle | nein | ja (gegen Spec/Sicherheit) |

Regel-Spalte (Nulllinie): Hier ist alles ohnehin Regelwerk, kein Modell im Spiel. B würde nur gewinnen, wenn es keine Filter und keine Suche ohne Netz gäbe (ADR „Vorrat in der Datenbank“ müsste kippen).

### Empfehlung

A wie in der Spec. Vertikal schneiden, damit die Grenze hält: erst `vorrat.js` + Abgleich + Löschregeln + Hinweis + Start ohne Netz + Heute/Überblick/Unterhaltung; Eingang mit Filtern nur in der einfachen Form (Liste, Filter „wartet“, „offen“ sind Felder im Schnappschuss prüfen), komplexere Filter nach 4f-4. Löschregeln wandern nie. Schätzung App-Code: vorrat.js ≈130, holen/Start ≈50, Einstellungen/Abmelden/Person vergessen ≈50, Texte/CSS ≈30 → knapp 260; Grenze 250 beachten, Eingang-Filter sind die Reserve.

### Risiko: Mittel

Sicherheitsrelevant (Löschen nur bei der eigenen 401), viele Stellen in `app.js`, drei Browser. Sichtbare Texte (Rückfrage, Ansage Abmelden, „Kein Vorrat…“, Hinweis Startbildschirm) sind nicht freigegeben: vor der Spec als Entwurf mit den Bausteinen aus #86/#130 zeigen (Sitzung `/20-analyse`-Vorschau, nur hell, mit Alternative), dann freigeben lassen.
