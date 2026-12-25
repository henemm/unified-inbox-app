---
entity_id: antworten-entwuerfe
type: feature
created: 2026-12-25
updated: 2026-12-25
status: entwurf
workflow: antworten-entwuerfe
version: "1.0"
tags: [antworten, entwuerfe, schutz, regeln]
---

# Entwürfe im Speicher mit Schutzprüfung (Issue #119, Teil 1; Teil von #9 „Antworten“)

## Purpose

Ein Entwurf ist ein eigenes Ding unter der beantworteten Mail. Dieser Teil liefert das Fundament: Tabelle, Speicher-Methoden, die Prüfung nach Regeln (ohne Modell) und alle Sperren. Konnektor-Werkzeug, Web-Routen und Texte folgen in #178 (Teil 2). Der Empfänger bleibt immer der Absender der beantworteten Mail (aus `antwort_bezug`, #117); er ist nie eine Spalte des Entwurfs und nie aus Nachrichtentext ableitbar.

## Source

- **Neu:** `inbox/entwurf_pruefung.py` (reine Regeln), `tests/test_entwuerfe.py`, `tests/test_entwurf_pruefung.py`.
- **Geändert:** `inbox/speicher.py` (nächste freie Schema-Stufe (voraussichtlich 22, beim Rebase auf den neuesten Hauptstand festgelegt) nur anhängen, Methoden), `docs/datenmodell.md`, `docs/sicherheit.md` (nur der Teil, der Teil 1 betrifft).
- Vorbilder: `Speicher.einordnung_setzen`, `_FUER_CLAUDE`, `antwort_bezug`, `ausgang_anlegen`.

## Festlegungen

| Thema | Festlegung |
|---|---|
| Tabelle `entwuerfe` | id, unterhaltung_id, nachricht_id (beantwortete Mail), herkunft (`betreiber`/`claude`), text, annahmen (JSON-Liste), belege (JSON), zeit, zustand (`offen`/`verworfen`/`gesendet`), geaendert (0/1, „vor dem Senden geändert“), funde (JSON), ausgang_id. **Keine Spalten** für Empfänger, Kopie, Konto, Betreff, Anhang. |
| Veraltet | Wird beim Lesen berechnet: ein offener Entwurf ist `veraltet`, sobald die Unterhaltung eine Nachricht mit späterer Zeit als der Entwurf enthält. Der Einlese-Pfad bleibt unverändert. |
| Anlegen | `entwurf_anlegen(nachricht_id, text, wer, annahmen, belege)`. `wer=ich`: Herkunft `betreiber`, ohne Belege. `wer=claude`: Herkunft `claude`; Belege Pflicht (1–20, nur Nachrichten, die Claude sehen darf), sonst Fehler `beleg_fehlt`. Der Empfänger kommt nie als Eingabe; unbekannte Felder werden abgelehnt. Fehlt der Absender der beantworteten Mail (`von` leer): abgelehnt. Text leer: abgelehnt. |
| Ein offener Entwurf | Je beantworteter Mail und Herkunft gibt es höchstens einen offenen Entwurf; ein neuer ersetzt den früheren offenen derselben Herkunft (der alte wird `verworfen`). |
| Sperren für Claude | `wer=claude` wird abgelehnt (`gesperrt`) bei: Konto „Nicht für Claude“, Person „Nicht für Claude“ unter den Beteiligten, Unterhaltungsart ≠ `direkt` (Gruppe, Rundschreiben, automatisch), automatischem Absender. Der Betreiber ist davon nicht betroffen. Die Sperre liegt im Speicher, damit jede Stelle sie hat. |
| Höchstzahl | Höchstens 20 Claude-Entwürfe je Kalendertag der Instanzzeit (Konstante, Ersetzen eines offenen Entwurfs zählt mit); danach `tageshoechstzahl`. |
| Bearbeiten | `entwurf_aendern(id, text, wer)`: nur offene Entwürfe; setzt `geaendert=1`, wenn der Text vom bisherigen abweicht; Prüfung läuft neu. Nur der Betreiber (`wer=ich`). |
| Verwerfen | `entwurf_verwerfen(id, wer)`: Zustand `verworfen`, nur der Betreiber. |
| Senden | `entwurf_senden`-Vorbereitung: liefert Nachricht, Text und Herkunft (`claude`/`betreiber`, samt Belegen) für `antwort_senden_async` (#117); ein Aufruf nimmt genau einen Entwurf. Nach dem Senden `gesendet` mit `ausgang_id`. Kein Sammel-Senden; ein veralteter, verworfener oder bereits gesendeter Entwurf lässt sich nicht senden. Das Auslösen selbst (Web-Route) folgt in #178. |
| Lesen | `entwurf(id)`, `entwuerfe(nachricht_id)`; für Claude (`fuer_claude=True`) nur sichtbare Unterhaltungen, sonst `unbekannt`. Die Antwort enthält den Zustand inkl. `veraltet`, `funde`, `geaendert`. |
| Prüfung | `inbox/entwurf_pruefung.py` extrahiert aus dem Text: E-Mail-Adressen, Links, Telefonnummern (ab 7 Ziffern), IBAN (Prüfsumme mod 97), Geldbeträge (nur mit Währung). „Bekannt“ ist, was bei den Beteiligten der Unterhaltung, im Text der Nachrichten der Unterhaltung oder in eigenen ausgehenden Mails steht, nach Normalisierung (Groß/Klein, Leerzeichen, +49/0, Dezimalkomma). Alles andere wird Fund `{art, wert}` und setzt die Markierung. Bekanntes löst nichts aus. Nur Regeln, kein Modell. Die Prüfung gilt für Claude-Entwürfe; für Entwürfe des Betreibers werden keine Funde gesetzt. |

## Scope

Tabelle, Speicher-Methoden, Prüfung, Sperren, Höchstzahl, veraltet. Rund 300 Zeilen App-Code in zwei Dateien plus Docs (Zuschnitt vom Leitstand am 25.12.2026 bestätigt).

**Nicht dabei (#178):** Konnektor-Werkzeug `antwort_entwerfen` samt Vorbereitung, Web-Routen, Texte im Textkatalog, restliche Docs, Oberfläche.

## Acceptance Criteria

- **AC-1:** Ein Entwurf des Betreibers wird unter der beantworteten Mail angelegt und gelesen; Claude-Entwürfe ohne gültige Belege werden mit `beleg_fehlt` abgelehnt, ebenso Belege auf Nachrichten, die Claude nicht sehen darf.
- **AC-2:** Ein Entwurf hat keinen Empfänger-, Kopie-, Konto-, Betreff- oder Anhangsfeld; Eingaben mit solchen Feldern werden abgelehnt, und der Empfänger beim Senden bleibt der Absender der Bezugsmail, auch wenn der Text der Mail etwas anderes verlangt (Reply-To, „antworte an …“).
- **AC-3:** Jede Sperre greift einzeln für Claude: Konto „Nicht für Claude“, Person „Nicht für Claude“, Gruppe, Rundschreiben, automatische Unterhaltung; der Betreiber kann in denselben Fällen (außer fehlendem Absender) weiterhin Entwürfe anlegen.
- **AC-4:** Die Höchstzahl von 20 Claude-Entwürfen je Kalendertag greift (der 21. wird mit `tageshoechstzahl` abgelehnt, am Folgetag geht es wieder); ein neuer Entwurf ersetzt den früheren offenen Entwurf derselben Mail und Herkunft.
- **AC-5:** Nach einer neuen Nachricht in der Unterhaltung meldet das Lesen den Entwurf als `veraltet`, ohne dass der Einlese-Pfad etwas setzt; ein veralteter, verworfener oder gesendeter Entwurf lässt sich nicht senden.
- **AC-6:** Bearbeiten setzt `geaendert=1` nur bei geändertem Text und prüft neu; Verwerfen setzt `verworfen`; beides nur durch den Betreiber, für Claude abgelehnt.
- **AC-7:** Jede Fundart (Adresse, Link, Telefonnummer, IBAN, Betrag) löst bei einem fremden Wert die Markierung mit Fund aus; derselbe Wert, wenn er bei Beteiligten, in der Unterhaltung oder in eigenen Mails steht (auch in anderer Schreibweise), löst nichts aus; eine IBAN mit falscher Prüfsumme und Zahlen ohne Währung lösen keinen Fund aus.
- **AC-8:** Senden eines Claude-Entwurfs übergibt Herkunft `claude` mit Belegen an den Senden-Weg (#117) und trägt `ausgang_id` ein; ein zweites Senden desselben Entwurfs erzeugt keine zweite Mail.
- **AC-9:** Das Konnektor-Werkzeugverzeichnis enthält weiterhin keine Sendefunktion (bestehender Test bleibt grün); Die nächste freie Schema-Stufe (voraussichtlich 22, beim Rebase auf den neuesten Hauptstand festgelegt) hängt nur an, eine bestehende Datenbank wird ohne Verlust migriert.
- **AC-10:** Alle Tests nutzen nur erfundene Daten; die bestehende Testsuite bleibt grün; `datenmodell.md` und `sicherheit.md` sind für Teil 1 nachgezogen.

## Test Plan

Automatisierte Tests mit erfundenen Daten (`tests/beispiel.py`), zuerst rot: `tests/test_entwuerfe.py` (Anlegen, Belege, Sperren, Höchstzahl, Ersetzen, veraltet, Bearbeiten, Verwerfen, Senden-Vorbereitung, Empfänger bleibt fest, Migration auf die nächste freie Stufe, keine Sendefunktion im Konnektor) und `tests/test_entwurf_pruefung.py` (jede Fundart mit Gegenfall, Normalisierung, IBAN-Prüfsumme). Lauf: `.venv/bin/python -m pytest -q`. Ein sichtbarer Ablauf entfällt (keine Oberfläche in diesem Teil).

## Definition of Done

Alle Acceptance Criteria erfüllt, neue und bestehende Tests grün, `datenmodell.md` und `sicherheit.md` für Teil 1 aktualisiert, `umsetzung.md` vermerkt den Stand, nur erfundene Daten, Gegenprüfung (Adversary) zur Schutzlogik bestanden.

## Known Limitations

Aus der Gegenprüfung (Adversary), nicht Teil dieses Auftrags:

- **Getarnte Werte (F001, hoch):** Die Prüfung erkennt nur Standardschreibweisen. Nicht erkannt werden Adressen mit Zeichen ohne Breite, Vollbreit-@ oder „[at]“, Links ohne Schema (`evil.example/login`), Telefonnummern mit Punkten, IBAN mit geschütztem Leerzeichen oder in Kleinbuchstaben und Beträge wie „50 Euros“ oder „500k EUR“. Wird in **#190** geschlossen; muss vor #178 ausgeliefert sein. Bis dahin entstehen über den Konnektor keine Claude-Entwürfe.
- **F003 (gering):** `entwurf_gesendet` prüft nur die Zugehörigkeit des Protokolleintrags zur Bezugsmail; der Schutz vor Doppelsenden liegt am Einmal-Schlüssel von #117 (Teil 2, #178).
- **F004 (gering):** Der Fehlertext `fehler.gesperrt` passt nicht zu Entwürfen; die Tageszählung sinkt, wenn die Mail gelöscht wird. Beides gehört zu #178.
