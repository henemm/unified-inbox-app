---
entity_id: web-app-unterhaltung
type: feature
created: 2026-12-24
updated: 2026-12-24
status: umgesetzt
workflow: web-app-unterhaltung
version: "1.0"
tags: [web-app, unterhaltung, einschaetzung, oberflaeche]
---

# Web-App: Seite „Unterhaltung“ (Issue #30, Paket 4c-2, Teil von Epic #2)

## Purpose

Eine Zeile im Eingang öffnet die Unterhaltung nach dem vom Betreiber freigegebenen Entwurf (23.12.2026, Kommentare im nicht öffentlichen Vorgänger, dort Nr. 5): Nachrichten in zeitlicher Folge, eigene rechts, fremde links, nur als reiner Text; Einschätzung von Claude mit Beleg und „Stimmt nicht“; Weg in die Original-App, soweit der Kanal ihn hergibt. Am Rechner steht die Unterhaltung rechts neben der Liste.

## Source

- **Neu:** `tests/test_unterhaltung.py` (Dienst, Speicher, Kataloge), `tests/test_oberflaeche_unterhaltung.py` (Browser).
- **Geändert:** `inbox/speicher.py` (`einordnungen_zur_seite`, `einordnung_verwerfen`), `inbox/dienst.py` (zwei Pfade), `inbox/oberflaeche/app.js`, `app.css`, `inbox/texte_de.py`, `texte_en.py` (`web.unterhaltung.*`, `web.einschaetzung.*`), `tests/test_speicher.py` (Liste der schreibenden Methoden).

## Festlegungen

| Thema | Festlegung |
|---|---|
| Adresse | `#/unterhaltung/<Nummer>`. Die Zeilen des Eingangs sind Links dorthin. Die Navigation zeigt weiter „Eingang“ als aktiv. |
| Schnittstellen | `GET /api/unterhaltungen/{id}/einordnungen` → `{einordnungen}` (nur geltende Einschätzungen und Zusammenfassungen von Claude, je `id, art, wert, text, am, belege [{id, zeit}]`). `POST /api/einordnungen/{id}/verwerfen` → `{ok}`. Der Rest (Kopf, Nachrichten) kommt aus den vorhandenen Pfaden. |
| „Stimmt nicht“ | Neuer Schreibweg im Dienst: `Speicher.einordnung_verwerfen` setzt eine geltende Einschätzung oder Zusammenfassung von Claude zu einer Unterhaltung auf `verworfen`, vermerkt es im Verlauf (`ich`) und zählt den Stand weiter. Claude liest sie danach nicht mehr (auch nicht über den Konnektor). Zusagen, Einordnungen zu Personen, Verworfenes und Unbekanntes gelten als `unbekannt`; nur `ich` darf (`nur_ich`). Schreibende Aufrufe der Web-App brauchen wie überall den passenden `Origin`. |
| Nur Betreiber | Der Betreiber sieht die Einordnungen auch zu Unterhaltungen, die für Claude ausgenommen sind („Nicht für Claude“ gilt nur für Claude). |
| Reiner Text | Alles aus Antworten mit `textContent`, Nachrichtentext mit `white-space: pre-wrap`; kein HTML, keine Bilder, nichts wird nachgeladen. Anhänge stehen nur als Name („Anhang: {name} (wird nicht geöffnet)“). |
| Original-App | Der Link („In der Mail-App öffnen“, sonst „In der Original-App öffnen“) nimmt die Adresse der jüngsten Nachricht, die eine hat. Er erscheint nur bei den Schemata `https`, `message`, `whatsapp`, `sgnl`, `imessage`, `linkedin`; `javascript:`, `data:` u. a. werden nie zum Link. Ohne Adresse (heute bei allen Abrufern) gibt es keinen Link. |
| Beleg | Je Beleg ein Knopf mit der Zeit der Nachricht; ein Tipp springt zu ihr (lädt dafür bei Bedarf frühere Abschnitte) und setzt den Fokus darauf. |
| Blättern | Jüngster Abschnitt (30) zuerst; „Frühere Nachrichten anzeigen“ hängt den nächstälteren oben an. |
| Rechner | Ab 1100 px Liste (links) und Unterhaltung (rechts); die Liste wird beim Wechsel nicht neu aufgebaut, Filter und Stelle bleiben. Am Handy zeigt die Seite eines von beiden; „‹ Eingang“ führt zurück. |
| Kopf | Titel, die anderen Beteiligten als Text (der Weg zur Personen-Seite kommt mit #14), Zeile „E-Mail · persönlich“. |
| LinkedIn | Nachrichten aus LinkedIn zeigen sich wie alle anderen (Text, Zeit, Richtung). Eine eigene Darstellung nach dem freigegebenen Entwurf aus #25 und der Weg zu Profilen hängen an #10 und der Personen-Seite (#14). |

### Neue Texte (de / en)

Freigegeben (PO, 23.12.2026, wörtlich): „Einschätzung von Claude“, „Stimmt nicht“, „Anhang: {name} (wird nicht geöffnet)“, „In der Mail-App öffnen“, Zeile „E-Mail · persönlich“.
Vom Tech Lead ergänzt (nicht im Entwurf, umkehrbar): „Zusammenfassung von Claude“, „Beleg“, „In der Original-App öffnen“, „Frühere Nachrichten anzeigen“, die Wörter der Art (persönlich, Gruppe, Rundschreiben, automatisch) und die Werte der Einschätzung (wichtig, kann warten, erledigt).

## Scope

Etwa 200 Zeilen App-Code in 5 Dateien (`speicher.py`, `dienst.py`, `app.js`, `app.css`, zwei Kataloge); keine neuen Abhängigkeiten, Berechtigungen oder Speicher-Schlüssel.

Nicht in diesem Paket: Personen-Seite (#14), Antworten, LinkedIn-Darstellung über die Daten hinaus.

## Acceptance Criteria

- **AC-1:** GIVEN Einschätzung, Zusammenfassung und Zusage zu einer Unterhaltung / WHEN `GET …/einordnungen` / THEN nur Einschätzung und Zusammenfassung, mit Beleg (Nummer, Zeit); unbekannte Unterhaltung 404, fremde Angaben 400; auch bei „Nicht für Claude“ sichtbar, für Claude (`fuer_claude`) nicht.
- **AC-2:** GIVEN eine geltende Einschätzung / WHEN `POST …/verwerfen` / THEN sie erscheint nicht mehr, Claude liest sie nicht, der Verlauf vermerkt `ich`/`verworfen`, der Stand zählt weiter; ein zweites Mal ist es 404; eine neue Einschätzung von Claude gilt wieder.
- **AC-3:** GIVEN Zusage, Einordnung zu einer Person, ungültige Nummern, `wer="claude"`, fehlender Zugang, falsche Methode / THEN nichts wird verworfen (`unbekannt`, `nur_ich`, 401, 404).
- **AC-4:** GIVEN beide Kataloge / THEN gleiche `web.unterhaltung.*` und `web.einschaetzung.*` mit gleichen Platzhaltern; `app.js` enthält keinen sichtbaren Text.
- **AC-5:** GIVEN der Eingang / WHEN Tipp auf eine Zeile / THEN `#/unterhaltung/<Nummer>`, Titel, „Kanal · Art“, alle Nachrichten; am Handy steht sie allein und „‹ Eingang“ führt zurück.
- **AC-6:** GIVEN Nachrichtentext mit HTML / THEN erscheint er als Text, es entsteht kein Element; die Seite fragt nur den eigenen Dienst an; eigene Nachrichten stehen rechts, fremde links.
- **AC-7:** GIVEN Einschätzung und Zusammenfassung / THEN beide mit Kennzeichnung, Wert, Text und Beleg; Beleg springt zur Nachricht; „Stimmt nicht“ entfernt die Karte, die Datenbank hält `verworfen`, nach dem Neuladen bleibt sie weg.
- **AC-8:** GIVEN Adressen `message://…` und `javascript:…` / THEN nur die erste wird ein Link (mit `noopener`), ohne sichere Adresse gibt es keinen.
- **AC-9:** GIVEN eine Nachricht mit Anhang / THEN steht „Anhang: {name} (wird nicht geöffnet)“ als Text ohne Link.
- **AC-10:** GIVEN mehr Nachrichten als ein Abschnitt / THEN erscheint „Frühere Nachrichten anzeigen“, ein Tipp hängt ältere oben an, die Folge bleibt zeitlich.
- **AC-11:** GIVEN 1280 px / THEN Liste und Unterhaltung nebeneinander; ein Wechsel der Unterhaltung lässt den Filter der Liste stehen; die gewählte Zeile ist gekennzeichnet.
- **AC-12:** GIVEN 390 und 1280 px, hell und dunkel, Chromium, Firefox, WebKit / THEN Tippflächen ≥ 44 px, kein Seitwärtsrollen, axe ohne Verstoß.

## Definition of Done

Alle Kriterien durch Tests belegt (erst rot, dann grün), vollständiger Lauf grün; die Seite im Browser am Handy-Format in heller Darstellung durchgespielt; `docs/umsetzung.md`, `docs/web-app.md`, Issues #30 und #10 aktualisiert.
