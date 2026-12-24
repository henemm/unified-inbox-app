---
entity_id: heute-regeln
type: feature
created: 2026-12-24
updated: 2026-12-24
status: entwurf
workflow: heute-regeln
version: "1.0"
tags: [heute, regeln, konnektor]
---

# Heute aus festen Regeln, ohne KI (Issue #23, Paket 8a)

## Purpose

Der Dienst liefert „Heute“ allein aus festen Regeln: was auf mich wartet, die Termine von heute und morgen und die Quellen, die gestört oder angehalten sind. Web-Schnittstelle und Konnektor rufen dieselbe Methode auf. Keine KI, keine Seite (Seite folgt mit #25).

## Source

- **Geändert:** `inbox/speicher.py` (`Speicher.heute`), `inbox/regeln.py` (Tagesgrenzen), `inbox/einstellungen.py` (`INBOX_ZEITZONE`), `inbox/dienst.py` (`GET /api/heute`), `inbox/konnektor.py` (Werkzeug `heute_lesen`), `inbox/texte_de.py`, `inbox/texte_en.py`, `docs/konnektor.md`, `docs/umsetzung.md`.
- **Neu:** `tests/test_heute.py`; ergänzt: `tests/test_dienst.py`, `tests/test_konnektor.py`.
- Bausteine: `wartet_auf_mich` (regeln.offen), `termine`, `konten`.

## Festlegungen

| Thema | Festlegung |
|---|---|
| Aufbau | `heute(tag=None, jetzt=None, fuer_claude=False)` liefert `tag`, `morgen`, `wartet_auf_mich` {anzahl, unterhaltungen (höchstens 10, neueste zuerst), mehr}, `termine` {heute, morgen} und `quellen`. Ohne `tag` gilt der heutige Tag. |
| Termine | Schlank: id, titel, beginn, ende, ganztags, ort, konto, Herkunftsstufe und Herkunft (je mit Nachricht als Beleg). Ein Termin steht unter **jedem Tag, den er berührt**: ein mehrtägiger oder über Mitternacht laufender Termin, der gestern begann, steht unter heute und, wenn er morgen noch andauert, auch unter morgen. Das Ende zählt ausschließlich: ein Termin mit Ende heute 0 Uhr steht nicht mehr unter heute. Ein Termin ohne Dauer (Ende gleich Beginn) steht unter dem Tag seines Beginns. Ganztägige Termine gelten vom ersten bis zum letzten Tag einschließlich (bei ihnen ist das Ende der letzte Tag selbst). Ohne Herkunft: Stufe `unbekannt`, im Konnektor „Herkunft: unbekannt“. |
| Zeitzone | „Heute“, „morgen“ und die Tagesgrenzen (0 bis 24 Uhr) gelten in der Zeitzone der Instanz, nicht in UTC. Neue Einstellung `INBOX_ZEITZONE` (Vorgabe `Europe/Berlin`, ungültig: Start schlägt fehl); die Antwort nennt sie als `zeitzone`. Ein Tag mit Zeitumstellung dauert 23 oder 25 Stunden. Gespeichert bleibt in UTC. |
| Quellen | Nur Konten im Zustand `gestoert` oder `angehalten`, mit Zustand, seit wann, Grund und letztem Abruf. |
| Ausnahmen | Mit `fuer_claude` fehlt alles von „Nicht für Claude“ (Konten, Unterhaltungen, Personen, Termine); es zählt auch nicht in `anzahl`. Auch die Belegnummern der Herkunft aus verborgenen Unterhaltungen fehlen. |
| Web | `GET /api/heute`, keine Parameter. |
| Konnektor | Werkzeug `heute_lesen` ohne Angaben; Abschnitte „Wartet auf dich“, „Termine heute“, „Termine morgen“, „Gestörte Quellen“; fremde Texte zwischen den Marken. Texte in Deutsch und Englisch. |

## Scope

Speicher, Web-Schnittstelle, Konnektor, Texte, Doku. Höchstens 250 Zeilen App-Code.

**Nicht dabei:** Seite „Heute“ (#25), Mitteilung, „Funkstille“, KI-Überblick.

## Acceptance Criteria

- **AC-1:** `Speicher.heute` liefert im Beispielmonat die Anzahl der Unterhaltungen, die auf mich warten, und höchstens 10 davon, neueste zuerst; `mehr` zeigt, ob es weitere gibt.
- **AC-2:** Ein Termin steht unter jedem der beiden Tage, den er berührt (auch wenn er früher begann oder später endet), nach Beginn geordnet; Termine, die vorher enden (Ende zählt ausschließlich, ganztägig bis einschließlich letzter Tag), Termine anderer Tage und abgesagte fehlen.
- **AC-3:** Konten im Zustand gestört oder angehalten erscheinen unter `quellen` mit Zustand, Beginn und Grund; laufende und neue Konten fehlen.
- **AC-4:** Mit `fuer_claude` fehlen Unterhaltungen, Termine und Konten aus ausgenommenen Konten vollständig, auch in der Anzahl, und die Belegnummern der Herkunft aus verborgenen Unterhaltungen; ohne `fuer_claude` sind sie enthalten.
- **AC-5:** `GET /api/heute` verlangt Anmeldung wie die übrigen Wege und liefert dieselben Angaben wie `Speicher.heute`; Parameter werden abgelehnt.
- **AC-6:** Das Werkzeug `heute_lesen` steht in `tools/list` mit deutscher und englischer Beschreibung, liefert die vier Abschnitte, setzt Titel und Orte zwischen die Marken für fremden Inhalt und nennt nichts Verborgenes.
- **AC-7:** Ein ungültiger `tag` lehnt `heute` mit dem Fehler `datum` ab.
- **AC-8:** Tag und Tagesgrenzen richten sich nach der eingestellten Zeitzone: kurz nach Mitternacht Ortszeit (in UTC noch der Vortag) gilt schon der neue Tag; am Tag der Zeitumstellung (23 und 25 Stunden) landet jeder Termin unter dem richtigen Tag; eine ungültige `INBOX_ZEITZONE` verhindert den Start.
- **AC-9:** Ein Termin ohne Herkunft kommt mit Stufe `unbekannt`; `heute_lesen` nennt ihn mit „Herkunft: unbekannt“, einen mit Herkunft mit Stufe und Belegnummern.

## Test Plan

`tests/test_heute.py` (Speicher) mit dem erfundenen Beispielmonat, dazu die Tabellen in `test_dienst.py` und `test_konnektor.py`. Zuerst rot, dann grün; danach die ganze Testreihe.

## Definition of Done

- AC-1 bis AC-9 durch Tests belegt, ganze Testreihe grün.
- Auf aktuelles `main` gebracht, CI grün, zusammengeführt.
- `docs/umsetzung.md` und `docs/konnektor.md` nachgeführt.
