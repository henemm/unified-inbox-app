---
entity_id: ausgang-web
type: feature
created: 2026-12-26
updated: 2026-12-26
status: draft
workflow: ausgang-web
version: "1.0"
tags: [web-app, antworten, ausgang, einstellungen, oberflaeche]
---

# Web-App: Ausgang (Liste und Eintrag) (Issue #181, Antworten 5b, Teil von Epic #9)

## Purpose

Der Betreiber sieht in der Web-App, was in seinem Namen gesendet wurde: In Setup, Abschnitt „Antworten“, steht der Ausgang mit den letzten Sendungen und „Ganzen Ausgang ansehen“; ein Eintrag zeigt, wer entworfen und wer gesendet hat, wann, an wen, von welchem Konto, ob der Text vor dem Senden geändert wurde und was der Mail-Server geantwortet hat, dazu den Text und den Weg zur Unterhaltung. Die Zeile „Gesendet an …“ in der Unterhaltung bekommt „Ausgang ansehen“. Grundlage ist der freigegebene Entwurf vom 24.12.2026 (#9, Kommentar 8035846784; Bild `docs/artifacts/antworten/png/setup.png`, Stand 6307454).

## Source

- **Geändert:** `inbox/speicher.py` (neu `ausgang_liste`, Text und Unterhaltung am Eintrag), `inbox/dienst.py` (zwei Lese-Pfade), `inbox/oberflaeche/app.js` (Abschnitt „Ausgang“ in Setup, Seiten Liste und Eintrag, Knopf in der Zeile „Gesendet“), `inbox/oberflaeche/app.css`, `inbox/texte_de.py`, `inbox/texte_en.py` (`web.ausgang.*`, `web.antwort.ausgang_ansehen`).
- **Neu:** `tests/test_ausgang_web.py` (Speicher, Dienst, Kataloge), `tests/test_oberflaeche_ausgang.py` (Browser).
- Keine Schemaänderung: Die Tabelle `ausgang` bleibt unveränderlich, gelesen wird nur.

## Festlegungen

| Thema | Festlegung |
|---|---|
| Schnittstellen | `GET /api/ausgang?anzahl=N` → `{ausgang: [...], weitere: bool}`, jüngste zuerst (nach Zeit, dann Nummer), `anzahl` 1–200, ohne Angabe 50; andere Werte 400. `GET /api/ausgang/{id}` → `{ausgang: {...}}`, unbekannt 404. Beide nur mit angemeldeter Sitzung (`_nur_sitzung`, sonst 401), nur GET. Für Claude gibt es den Ausgang nicht (`fuer_claude` → `nur_ich`); der Konnektor bekommt kein Werkzeug. |
| Felder je Eintrag | wie `ausgang_holen` (Nummer, Zeit, Konto, An-Name, An-Adresse, Betreff, Herkunft, geändert, Gerät, Ergebnis, Fehlertext, Ablage, Ablage-Text, Unterhaltung, Nachricht), dazu `konto_bezeichnung` (Bezeichnung des Kontos, wenn es das Konto noch gibt, sonst der gespeicherte Kurzname) und `unterhaltung_da` (die Unterhaltung gibt es noch). Prüfwert, Einmal-Schlüssel und Message-ID gehen nicht an die Oberfläche. Nur der Einzeleintrag trägt `text`. |
| Text des Eintrags | Der Ausgang speichert keinen Text, nur den Prüfwert. Der Text kommt aus dem Entwurf, der diesen Eintrag trägt (`entwuerfe.ausgang_id`), und nur, wenn dessen Text zum Prüfwert passt (SHA-256). Sonst (Senden ohne Entwurf über die Schnittstelle) ist `text` leer, und die Seite zeigt keine Textkarte. Die Web-App sendet heute immer über einen Entwurf. |
| Herkunft (Liste) | Entwurf von Claude, `geaendert` nein → „Entwurf von Claude, unverändert gesendet“; Claude, `geaendert` ja → „Entwurf von Claude, von dir geändert“; vom Betreiber → „von dir geschrieben“. |
| Zeitangabe | Tag und Uhrzeit in der Sprache der Seite: „heute 09:44“, „gestern 18:05“, in den letzten 7 Tagen „Mo 16:20“, sonst „12. Dez. 16:20“. Liste: „{zeit} · {Konto}“. |
| Setup | Im Abschnitt „Antworten“ nach „Dein Stil allgemein“ die Überschrift „Ausgang“ und eine Karte mit den letzten 3 Einträgen (je Zeile: **Name** · Betreff, Zeit · Konto, Herkunft; Link zum Eintrag), darunter „Ganzen Ausgang ansehen“. Ohne Einträge steht „Noch nichts gesendet.“ und kein Link. |
| Adressen | Liste `#/einstellungen/ausgang`, Eintrag `#/einstellungen/ausgang/<Nummer>`; die Navigation zeigt „Setup“ als aktiv. Liste: Titel „Ausgang“, „‹ Setup“ zurück, alle Einträge (bis 200) wie in Setup; bei `weitere` der Satz „Es werden die letzten 200 Sendungen gezeigt.“ Eintrag: „‹ Ausgang“ zurück. |
| Eintrag | Titel = Betreff (leer: An-Name), darunter „Gesendet {zeit}“ bzw. bei Ergebnis offen „Begonnen {zeit}“. Karte mit Zeilen „An“ (Name · Adresse), „Von“ (Konto), „Entwurf“, „Vor dem Senden geändert“ (nur bei Entwurf von Claude: „ja“/„nein“), „Gesendet“ („von dir, auf {Gerät}, {zeit}“), „Ergebnis“. Darunter der Text als reiner Text (`textContent`, `pre-wrap`), dann „Zur Unterhaltung“ (nur wenn `unterhaltung_da`; Ziel `#/unterhaltung/<u>/nachricht/<n>`). |
| „Entwurf“ | Claude: „von Claude, {zeit}, gestützt auf {anzahl} Nachricht“ bzw. „… Nachrichten“ (Zeit und Zahl der Belege aus der Herkunft). Betreiber: „von dir geschrieben“. |
| „Ergebnis“ | gesendet + abgelegt: „vom Mail-Server angenommen · Kopie in „Gesendet““; gesendet + keine: „vom Mail-Server angenommen“; gesendet + Ablage fehler: „vom Mail-Server angenommen · Kopie in „Gesendet“ fehlt: {grund}“; gesendet + Ablage offen: „vom Mail-Server angenommen · Kopie in „Gesendet“ nicht bestätigt“; abgelehnt: „vom Mail-Server abgelehnt: {grund}“; teilweise: „nur an einen Teil der Empfänger: {grund}“; fehler: „nicht gesendet: {grund}“; offen: „wird gesendet oder brach ab“. Ohne Grund entfällt „: {grund}“. |
| Unterhaltung | Die Zeile „Gesendet an {adresse}. Steht im Ausgang.“ bekommt den Link „Ausgang ansehen“ zum Eintrag dieser Sendung (Nummer aus der Antwort des Sendens). |
| Reiner Text | Alles aus Antworten mit `textContent`; kein HTML aus Daten. |

### Neue Texte (de / en)

Freigegeben (PO, 24.12.2026, wörtlich): „Ausgang“, „Entwurf von Claude, unverändert gesendet“, „von dir geschrieben“, „Entwurf von Claude, von dir geändert“, „Ganzen Ausgang ansehen“, „Gesendet heute 09:44“ (als „Gesendet {zeit}“), „Entwurf“, „von Claude, heute 07:05, gestützt auf 1 Nachricht“ (als Vorlage), „Vor dem Senden geändert“, „Gesendet“, „von dir, auf iPhone, heute 09:44“ (als Vorlage), „Ergebnis“, „vom Mail-Server angenommen · Kopie in „Gesendet““, „Zur Unterhaltung“, „Ausgang ansehen“. „An“ und „Von“ gibt es schon (`web.antwort.an`, `web.antwort.von`).

Vom Tech Lead ergänzt (nicht im Entwurf, umkehrbar, als offene Produktfrage im Issue vermerkt): „ja“, „nein“, „Begonnen {zeit}“, „gestützt auf {anzahl} Nachrichten“ (Mehrzahl), „vom Mail-Server angenommen“, „… Kopie in „Gesendet“ fehlt: {grund}“, „… Kopie in „Gesendet“ nicht bestätigt“, „vom Mail-Server abgelehnt: {grund}“, „nur an einen Teil der Empfänger: {grund}“, „nicht gesendet: {grund}“, „wird gesendet oder brach ab“, „Noch nichts gesendet.“, „Es werden die letzten 200 Sendungen gezeigt.“, „Setup“ als Zurück-Ziel.

## Scope

Etwa 230 Zeilen App-Code in 6 Dateien (`speicher.py` ~30, `dienst.py` ~25, `app.js` ~120, `app.css` ~15, zwei Kataloge je ~20); keine neuen Abhängigkeiten, Berechtigungen, Speicher-Schlüssel oder Schemastufen.

Nicht in diesem Paket: Filter oder Suche im Ausgang, Blättern über 200 Einträge, Senden selbst (#117, #124), Entwurfskarte (#120).

## Acceptance Criteria

- **AC-1:** GIVEN vier Einträge im Ausgang / WHEN `GET /api/ausgang?anzahl=3` mit Sitzung / THEN die drei jüngsten, jüngster zuerst, `weitere` wahr, je mit `konto_bezeichnung` und `unterhaltung_da`, ohne Prüfwert, Einmal-Schlüssel und Message-ID; `anzahl=0`, `201`, `x` geben 400.
- **AC-2:** GIVEN ein Eintrag, der aus einem Entwurf von Claude gesendet wurde / WHEN `GET /api/ausgang/{id}` / THEN `text` ist der Text des Entwurfs; GIVEN ein Eintrag ohne Entwurf oder mit nicht passendem Prüfwert / THEN `text` ist leer; unbekannte Nummer 404, ungültige 400.
- **AC-3:** GIVEN kein Zugang, falsche Methode oder Aufruf für Claude (`fuer_claude=True`) / THEN 401, 405 bzw. `nur_ich`; der Konnektor kennt kein Werkzeug für den Ausgang; die Tabelle `ausgang` bleibt unverändert (Zahl und Inhalt der Zeilen gleich).
- **AC-4:** GIVEN ein gelöschtes Konto bzw. eine gelöschte Unterhaltung / THEN der Eintrag bleibt lesbar, `konto_bezeichnung` ist der gespeicherte Kurzname, `unterhaltung_da` ist falsch.
- **AC-5:** GIVEN beide Kataloge / THEN gleiche Schlüssel `web.ausgang.*` und `web.antwort.ausgang_ansehen` mit gleichen Platzhaltern; die freigegebenen deutschen Texte stehen wörtlich darin; `app.js` enthält keinen sichtbaren Text.
- **AC-6:** GIVEN Setup mit vier Einträgen (Claude unverändert, Claude geändert, Betreiber) / THEN unter „Antworten“ steht „Ausgang“ mit drei Zeilen (Name · Betreff, „heute 09:44 · Mail Privat“, Herkunftstext) und „Ganzen Ausgang ansehen“; ohne Einträge „Noch nichts gesendet.“ ohne Link.
- **AC-7:** GIVEN „Ganzen Ausgang ansehen“ / WHEN Tipp / THEN `#/einstellungen/ausgang` mit Titel „Ausgang“, allen Einträgen und „‹ Setup“; die Navigation zeigt „Setup“ aktiv; ein Tipp auf eine Zeile öffnet `#/einstellungen/ausgang/<Nummer>`.
- **AC-8:** GIVEN ein Eintrag aus einem unverändert gesendeten Entwurf von Claude mit Kopie in „Gesendet“ / THEN Titel Betreff, „Gesendet heute 09:44“, „An“ Name · Adresse, „Von“ Konto, „Entwurf“ „von Claude, heute 07:05, gestützt auf 1 Nachricht“, „Vor dem Senden geändert“ „nein“, „Gesendet“ „von dir, auf iPhone, heute 09:44“, „Ergebnis“ „vom Mail-Server angenommen · Kopie in „Gesendet““, der Text und „Zur Unterhaltung“ (führt zur Nachricht in der Unterhaltung); „‹ Ausgang“ führt zurück.
- **AC-9:** GIVEN Einträge mit Ergebnis abgelehnt, teilweise, fehler, offen und gesendet mit Ablage fehler, keine, offen / THEN zeigt „Ergebnis“ jeweils den festgelegten Text samt Grund; ein Eintrag vom Betreiber zeigt „von dir geschrieben“ und keine Zeile „Vor dem Senden geändert“; ohne Text keine Textkarte, ohne Unterhaltung kein „Zur Unterhaltung“.
- **AC-10:** GIVEN Text, Betreff und Name mit HTML / THEN erscheinen sie als Text, es entsteht kein Element.
- **AC-11:** GIVEN ein Entwurf wird in der Unterhaltung gesendet / THEN steht neben „Gesendet an … Steht im Ausgang.“ der Link „Ausgang ansehen“, der den Eintrag dieser Sendung öffnet.
- **AC-12:** GIVEN 390 und 1280 px, hell und dunkel, Chromium, Firefox, WebKit / THEN Tippflächen ≥ 44 px, kein Seitwärtsrollen, axe ohne Verstoß auf Liste und Eintrag.

## Test Plan

- `tests/test_ausgang_web.py` (pytest, echter Speicher in temporärer Datenbank, aiohttp-Testclient, erfundene Daten): AC-1 bis AC-5. Einträge entstehen über `ausgang_anlegen`, `ausgang_ergebnis`, `ausgang_ablage` und `entwurf_gesendet`, nicht per SQL.
- `tests/test_oberflaeche_ausgang.py` (Playwright gegen den laufenden Testdienst, wie `tests/test_entwuerfe_web.py`): AC-6 bis AC-12; AC-11 sendet einen Entwurf gegen den Test-SMTP-Server aus den vorhandenen Senden-Tests.
- Zuerst rot (Schnittstellen und Seiten fehlen), dann grün; danach die betroffenen Testdateien (`test_senden*`, `test_entwuerfe*`, `test_oberflaeche_antworten.py`, `test_einstellungen_web.py`) laufen lassen.

## Definition of Done

Alle Kriterien durch Tests belegt (erst rot, dann grün), betroffene Testdateien grün; Durchlauf als Nutzer im Browser (Setup → Ganzen Ausgang ansehen → Eintrag → Zur Unterhaltung, und Senden → Ausgang ansehen) am Handy-Format hell belegt, Bilder hell im Issue #181; `docs/umsetzung.md`, `docs/web-app.md` und Issue #181 aktualisiert; danach #121 schließen.
