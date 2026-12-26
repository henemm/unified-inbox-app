---
entity_id: antwort-entwerfen-konnektor
type: feature
created: 2026-12-25
updated: 2026-12-25
status: entwurf
workflow: antwort-entwerfen-konnektor
version: "1.0"
tags: [antworten, konnektor, entwurf]
---

# Konnektor: `antwort_vorbereiten` und `antwort_entwerfen` (Issue #178, Teil von #9 und #119)

## Purpose

Claude kann unter einer Mail einen Antwort-Entwurf ablegen. Der Empfänger ist nie Teil davon: Gesendet wird (nur durch den Betreiber, mit Sitzung) immer an den Absender der beantworteten Mail. Die Schutzregeln (Belege, Sperren, Höchstzahl, Prüfung der Funde) liegen seit #119 in `Speicher.entwurf_anlegen`; der Konnektor reicht sie nur durch.

## Scope

Zwei Konnektor-Werkzeuge (`antwort_vorbereiten`, `antwort_entwerfen`), eine lesende Speicher-Methode, Texte in Deutsch und Englisch, Doku. Nicht dabei: Senden, Oberfläche (#120), Web-Routen (#201 fertig).

## Source

- **Geändert:** `inbox/konnektor.py` (zwei Werkzeuge), `inbox/speicher.py` (lesende Methode `antwort_vorlagen`), `inbox/texte_de.py`, `inbox/texte_en.py` (Werkzeug-, Fund- und Fehlertexte), `docs/konnektor.md`, `docs/sicherheit.md`, `docs/datenmodell.md`, `docs/umsetzung.md`.
- **Neu:** `tests/test_antwort_konnektor.py`.
- Web-Routen sind schon mit #201 ausgeliefert; Oberfläche ist #120.

## Festlegungen

| Thema | Festlegung |
|---|---|
| `antwort_vorbereiten(nachricht)` | Nur lesen. Liefert die Mail (zwischen den Marken), wer die Antwort bekommt (der Absender, fest), das Stilprofil der Person (oder das allgemeine) und bis zu 3 frühere Mails des Betreibers an diese Person (neueste zuerst, zwischen den Marken, nur aus Quellen, die Claude sehen darf, Zitate bleiben stehen wie geschrieben). Eine verborgene Mail meldet sich wie eine unbekannte. |
| `antwort_entwerfen(nachricht, text, belege, annahmen?)` | Legt genau einen Entwurf an (`Speicher.entwurf_anlegen(..., wer="claude")`), ersetzt den offenen von Claude unter derselben Mail. Pflicht: `nachricht`, `text`, `belege` (1–20 Nachrichten). Optional `annahmen` (Liste Text). **Jede andere Angabe** (an, cc, bcc, konto, betreff, anhang, …) lehnt das Schema ab (`eingabe`). |
| Antwort | Nummer des Entwurfs, die Mail, auf die er antwortet, der feste Empfänger (Name der Person oder Adresse), Zahl der Annahmen, dazu je Fund eine Zeile („prüfe genau“: Art und Wert); der Betreiber sieht und sendet ihn, Claude kann nicht senden. Der Wert eines Fundes steht auf einer Zeile ohne Marken. |
| Fehler | `beleg_fehlt`, `beleg_unbekannt`, `gesperrt`, `tageshoechstzahl`, `eingabe`, `unbekannt` haben Texte in Deutsch und Englisch; `gesperrt` für Entwürfe nennt Gruppen, automatische Absender und Ausnahmen. |
| Protokoll | Beide Aufrufe kommen mit Nummern ins Leseprotokoll (Mail, Unterhaltung, Person, Belege). |

## Acceptance Criteria

- **AC-1:** Beide Werkzeuge stehen in der Werkzeugliste; `antwort_entwerfen` hat kein Feld für Empfänger, Kopie, Konto, Betreff oder Anhang, und jede solche Angabe wird abgelehnt.
- **AC-2:** Fehlen Belege oder ist ein Beleg verborgen oder unbekannt, lehnt der Konnektor ab, und es entsteht kein Entwurf.
- **AC-3:** Verlangt der Text einer Mail, an eine andere Adresse zu antworten, bleibt der Empfänger der Absender (`entwurf_senden_vorbereiten` und die Antwort nennen ihn); der Entwurf trägt keine Empfängerangabe.
- **AC-4:** Ein Aufruf legt genau einen Entwurf an; ein zweiter ersetzt den offenen von Claude.
- **AC-5:** Verborgene, Gruppen- und automatische Mails sind gesperrt; die Tageshöchstzahl gilt.
- **AC-6:** Funde der Prüfung stehen in der Antwort, in beiden Sprachen mit eigenem Text; der Wert kann keine Marke einschleusen.
- **AC-7:** `antwort_vorbereiten` zeigt Mail, festen Empfänger, Stil und bis zu 3 Mails des Betreibers an diese Person, früher als die beantwortete Mail, fremde Inhalte zwischen Marken, nichts Verborgenes.
- **AC-8:** Senden gibt es im Konnektor nicht: Kein Werkzeug sendet, und über den Konnektor-Schlüssel sind die Web-Routen für Entwürfe gesperrt (nur Sitzung).

## Test Plan

`tests/test_antwort_konnektor.py` (neu, zuerst rot): je ein Test pro AC mit erfundenen Daten; dazu angepasste Werkzeuglisten in `tests/test_konnektor.py`, Textparität in `tests/test_texte.py`, Lauf von `test_entwuerfe.py`. Aufruf: `.venv/bin/pytest`.

## Definition of Done

- Alle neuen und betroffenen Tests grün, kompletter Testlauf grün.
- Texte in beiden Sprachen vorhanden, Doku (konnektor, sicherheit, datenmodell, umsetzung) nachgezogen.
- PR gemergt, CI grün, Issue #178 kommentiert und geschlossen.
