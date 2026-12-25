# Kontext: Antworten 3 – Entwürfe und `antwort_entwerfen` (#119, Teil von #9)

## Grundlage
Freigegebener Entwurf und Freigabe vom 24.12.2026 in #9. Voraussetzungen #117 (Senden) und #118 (Stilprofil) sind fertig.

## Bestand
- Senden: `inbox/senden.py` (`antwort_senden_async`), Protokoll `ausgang` (Stufe 16), `speicher.ausgang_anlegen`, `_herkunft_lesen` (Claude-Entwurf braucht Belege, sonst `beleg_fehlt`). Empfänger ist allein der Absender der beantworteten Mail. Web: `dienst.antwort_senden`, `POST /api/nachrichten/{id}/antwort`.
- Stil: `inbox/stil.py`, Tabelle `stilprofile` (Stufe 20), `Speicher.stil(person, fuer_claude)`, Konnektor `stil_lesen`.
- Datenmodell: `unterhaltungen.art` (direkt, gruppe, rundschreiben, automatisch), `gruppe_ausgewaehlt`, `konten/personen.nicht_fuer_claude`, `beteiligte`, `kennungen`; Sichtbarkeit `_FUER_CLAUDE`, `_PERSOENLICH`. 20 Schema-Stufen, nur anhängen.
- Konnektor: `WERKZEUGE`-Dict in `inbox/konnektor.py`; Muster mit Belegpflicht `zusammenfassung_schreiben`/`notiz_schreiben` (`einordnung_setzen`, `_belege_lesen`, `_belege_pruefen`). Texte als Schlüssel in `texte_de.py`/`texte_en.py`.
- Tests: `.venv/bin/python -m pytest -q`; erfundene Daten in `tests/beispiel.py`.

## Neu zu bauen
Tabelle `entwuerfe` (neue Stufe), Speicher-Methoden (anlegen, bearbeiten, verwerfen, veraltet markieren, senden über #117 mit Herkunft), Prüfung `inbox/entwurf_pruefung.py` (Adressen, Links, Telefon, IBAN, Beträge gegen Beteiligte/Unterhaltung/eigene Mails), Sperren (Nicht für Claude, Gruppen, Rundschreiben, automatisch, Tageshöchstzahl, kein Sammel-Senden), Web-Routen, Konnektor `antwort_entwerfen`, Docs `konnektor.md`, `sicherheit.md`, `datenmodell.md`, `umsetzung.md`.

## Risiken / Überschneidung
Offen parallel: #171 (#110) ändert `dienst.py`, `speicher.py`, `texte_*`, `sicherheit.md`, `tests/test_konnektor.py`; #169 (#99) `texte_*`, `umsetzung.md`. Vor Änderungen Hauptstand nachziehen, Rebase-Konflikte in Texten/Docs erwartet. Prompt-Injection: Empfänger nie aus Nachrichtentext.

## Analysis

### Entscheidungen aus der Freigabe (#9, 24.12.2026)
Entwürfe liegen unter der beantworteten Mail; Gesendet wird nur durch den Tipp des Betreibers (Sitzung, nie Instanz-Schlüssel/Konnektor); Claude wählt nie den Empfänger. Sichtbare Texte (Schutz, Ausgang, Entwurf) im Textkatalog de/en; die Oberfläche selbst ist nicht Teil von #119, aber die Fundtexte („Prüfe diesen Entwurf genau“ + Fund) kommen vom Dienst.

### Entwurf der Lösung
1. **Tabelle `entwuerfe`** (nächste freie Stufe, voraussichtlich 22, anhängen): id, unterhaltung_id, nachricht_id (beantwortete Mail), herkunft (`betreiber`|`claude`), text, annahmen (JSON-Liste), belege (JSON), zeit, zustand (`offen`|`veraltet`|`verworfen`|`gesendet`), geaendert (0/1, „vor dem Senden geändert“), funde (JSON), ausgang_id (Verweis auf Protokoll). Empfänger/Konto/Betreff/Anhang: **keine Spalten**; der Dienst leitet sie bei Anzeige und Senden aus `antwort_bezug` ab (gleiche Quelle wie #117).
2. **Prüfung** `inbox/entwurf_pruefung.py` (nur Regeln, kein Modell): extrahiert E-Mail-Adressen, URLs, Telefonnummern, IBAN (mit Prüfsumme mod 97), Geldbeträge aus dem Text. „Bekannt“ = steht in Adressen der Beteiligten dieser Unterhaltung oder in Text von Nachrichten der Unterhaltung bzw. eigenen (Richtung ausgehend) Mails. Alles andere → Fund `{art, wert}`; Entwurf bekommt Markierung, Fund-Liste; Bekanntes löst nichts aus. Normalisierung (Groß/Klein, Leerzeichen, +49/0, Dezimalkomma).
3. **Sperren im Speicher** (nicht im Konnektor-Wrapper, damit jede Stelle gilt): `wer=claude` abgelehnt bei Konto/Person „Nicht für Claude“ (vorhandene `_FUER_CLAUDE`), `art` ≠ `direkt`, automatischer Absender; Höchstzahl je Tag (Konstante, z. B. 20, nach Instanzzeit-Kalendertag); Entwurf je beantworteter Mail ersetzt den früheren offenen Claude-Entwurf (kein Aufstauen). „Kein Sammel-Senden“: Senden-Route nimmt genau einen Entwurf, ein Senden pro Aufruf, Konnektor hat keine Sendefunktion (bleibt Test).
4. **Veraltet:** beim Einlesen einer neuen Nachricht in die Unterhaltung setzt der Speicher offene Entwürfe auf `veraltet` (im selben Schreib-Pfad wie `abschnitt_aufnehmen`/Aufnahme); alternativ beim Lesen berechnet (`nachricht.zeit > entwurf.zeit`). Empfehlung: beim Lesen berechnen, nichts im Ingest-Pfad ändern (kleinere Fläche, kein Konflikt mit parallelen Änderungen).
5. **Bearbeiten/Verwerfen/eigener Entwurf:** Web-Routen nur mit Sitzung: `POST /api/nachrichten/{id}/entwurf` (eigener, Anrede/Gruß aus `stil`), `PATCH /api/entwuerfe/{id}` (Text → `geaendert=1`), `POST /api/entwuerfe/{id}/verwerfen`, `POST /api/entwuerfe/{id}/senden` ruft `antwort_senden_async` mit Herkunft aus dem Entwurf und Text aus dem Entwurf; Zustand → `gesendet`, `ausgang_id` gesetzt. Doppeltes Senden = vorhandener Einmal-Schlüssel (#117).
6. **Konnektor `antwort_entwerfen`**: Eingaben nur `unterhaltung`, `text`, `annahmen` (Liste Text), `belege` (1–20). Schema `additionalProperties=false` lehnt `an`, `cc`, `konto`, `betreff`, `anhang` als „eingabe“ ab. Belege müssen Nachrichten sein, die Claude sehen darf (`_belege_pruefen`). Zusätzlich liest der Konnektor Stilprofil (`stil_lesen` vorhanden) und 2–3 frühere eigene Mails an die Person: neues Lese-Werkzeug `eigene_mails_lesen` oder Rückgabe von `antwort_entwerfen`-Vorbereitung; Empfehlung: kleines Werkzeug `antworten_vorbereiten(unterhaltung)` liefert Bezug, Stil, bis zu 3 frühere eigene Mails (Text-Auszug), nur lesend.

### Alternativen
- **Prüfung per Modell** statt Regeln: verworfen („Regeln vor Modell“; Prompt-Injection könnte ein Modell überstimmen). Würde nur kippen, wenn Regeln zu viele Fehlalarme zeigen (Messung in Tests).
- **Veraltet im Ingest setzen** statt beim Lesen berechnen: sicherer gegen Lesepfad-Vergessen, aber berührt `speicher.py`-Aufnahme, die #99/#110 parallel ändern; ADR nicht betroffen.
- **Entwurf in `einordnungen`** ablegen: verworfen, andere Lebensdauer (Zustände, Senden, Protokollbezug).

### Risiken
- Prompt-Injection: Text einer Mail verlangt anderen Empfänger → Test, dass Empfänger = Absender der Bezugsmail bleibt (Reply-To wird ignoriert, #117).
- Fehlalarme der Prüfung (Beträge, Datumszahlen): Fundart nur bei Mustern mit Währung/IBAN-Prüfsumme/Telefon ab 7 Ziffern.
- Auslassung: Entwurf für Unterhaltung, deren Absender fehlt (`von` NULL) → ablehnen.
- Konflikt: #169 (`texte_*`, `umsetzung.md`) offen; Hauptstand 943bc48 (#171) ist bereits drin.

### Umfang (Grenze je Änderung)
Geschätzt App-Code ~450–550 Zeilen in 6–7 Dateien (speicher.py, entwurf_pruefung.py neu, konnektor.py, dienst.py, texte_de/en, docs). **Übersteigt 4–5 Dateien / ±250 Zeilen.** Vorschlag Aufteilung (bleibt in #119 als zwei aufeinanderfolgende Lieferungen):
- **Teil 1:** Tabelle, Speicher-Methoden, Prüfung, Sperren, Höchstzahl, veraltet, Tests (speicher.py, entwurf_pruefung.py, tests).
- **Teil 2:** Konnektor `antwort_entwerfen` + Vorbereitung, Web-Routen (bearbeiten, verwerfen, eigener Entwurf, senden), Texte, Docs.
Entscheidung beim Leitstand.

### Entscheidung Leitstand (25.12.2026)
Schnitt bestätigt: **#119 = Teil 1** (Tabelle `entwuerfe`, Speicher-Methoden, Prüfung, Sperren, Höchstzahl, veraltet, Tests; Doku `datenmodell.md`/`sicherheit.md` soweit Teil 1 betroffen). **#178 = Teil 2** (Konnektor `antwort_entwerfen`, Web-Routen, Texte, restliche Doku), danach in derselben Sitzung als eigener Workflow. Veraltet: beim Lesen berechnen.
