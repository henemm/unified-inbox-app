---
entity_id: web-app-hinweise
type: feature
created: 2026-12-24
status: freigegeben
version: "1.0"
tags: [web-app, hinweise, oberflaeche]
---

# Web-App: Hinweise als gemeinsame Bausteine (Issue #86, unter #80)

## Zweck

Alle Hinweise der Web-App kommen aus wenigen gemeinsamen Bausteinen, geordnet nach Reichweite (Entwurf „Richtung A“, freigegeben in #62; Bausteine siehe `docs/artifacts/design/png/ra-bausteine.png`): Leiste oben, Karte auf der Seite, Zeile am Ort, Rückfrage, Leerstelle, Mitteilung. Gestaltung und Texte sind freigegeben; es gibt keinen neuen Entwurf.

## Teil A (dieses Paket): Bausteine

Neues Modul `inbox/oberflaeche/hinweise.js` (ausgeliefert unter `/hinweise.js`, von `app.js` geladen), Gestaltung in `app.css`, Texte `web.hinweis.*` im Katalog (de, en).

| Baustein | Festlegung |
|---|---|
| Leiste oben | Container `#leiste` vor `#app`; deckend, nicht schließbar, höchstens eine zugleich (Ohne Netz vor Neue Version), höchstens ein Knopf, schiebt den Inhalt nach unten, `role=status` nur solange gefüllt. |
| Karte auf der Seite | `karten()`; unter der Überschrift, höchstens zwei, Achtung vor Hinweis, Gleiches wird gebündelt (eine Karte, eine Zeile je Quelle); Achtung `role=alert`, Hinweis `role=status`; Zeichen Dreieck bzw. Kreis-i, dazu ein nur vorgelesener Vorsatz („Achtung“, „Hinweis“); Knopf „Noch einmal“. |
| Zeile am Ort | `ort()`; eine je Stelle, eine neue ersetzt die alte; Fehler `role=alert` (Klasse `fehler`), Erledigt und Hinweis `role=status`. |
| Rückfrage | `rueckfrage({…})`; `role=alertdialog`, Fokus auf „Abbrechen“, Escape bricht ab und gibt den Fokus an den Knopf zurück, rot nur bei `endgueltig`. |
| Leerstelle | `leerstelle(text, {tipp, weg})`, Klasse `leer`. |
| Gesperrter Knopf | `sperren`/`entsperren`: `aria-disabled`, bleibt fokussierbar, Klick wirkungslos, Zeile „Nur mit Netz“ per `aria-describedby`, Schloss. Nur Baustein. |
| Mitteilung | `mitteilungText(anlass)` mit den drei Texten des Entwurfs; nichts wird gesendet (folgt in #26). |

Nicht in Teil A: Umstellung der bestehenden Seiten, Funktion für „Ohne Netz“, „Neue Version“, Mitteilungen, „Gemeldet/Zurücknehmen“ (folgen in #55, #57, #58, #26).

## Teil B (eigenes Issue unter #80): Umstellung

Jede heutige Stelle (rund 28 Fehlerzeilen, Leerstellen, zwei Rückfrage-Kopien, Karten „Heute ohne Überblick“, „Quelle gestört“, Vermutung) verwendet die Bausteine; bestehende Tests ziehen mit.

## Neue Texte

Aus Entwurf und Zuordnungstabelle (#62) wörtlich; englisch übersetzt: Vorsätze „Achtung“, „Hinweis“, „Erledigt“; „Noch einmal“; „Nur mit Netz“; „Ohne Netz · Stand von {zeit}“; „Neue Version bereit“; „Aktualisieren“; „Alle anzeigen“; die drei Mitteilungen; „{Seite} lädt gerade nicht“.

## Abnahme

`tests/test_oberflaeche_hinweise.py` (Chromium, Firefox, WebKit; Handy und Rechner; Kontrast hell und dunkel), `tests/test_texte*.py` (gleiche Schlüssel und Platzhalter).

## Scope

Teil A: ein neues Modul, Gestaltung, Katalogtexte, ein Container in `index.html`, Auslieferung in `seiten.py`, Tests, `docs/web-app.md`. Keine Änderung an bestehenden Seiten und keine neue Abhängigkeit; keine neuen Berechtigungen.

## Acceptance Criteria

- AC-1: Die Leiste zeigt höchstens eine Meldung (Ohne Netz vor Neue Version), hat keinen Schließen-Knopf, schiebt den Inhalt nach unten und hat `role=status` nur, solange sie gefüllt ist.
- AC-2: Karten: höchstens zwei, Achtung zuerst, Gleiches gebündelt; Achtung `role=alert`, Hinweis `role=status`; „Noch einmal“ ruft die Aktion auf.
- AC-3: Die Zeile am Ort zeigt Fehler, Erledigt oder Hinweis; eine neue ersetzt die alte.
- AC-4: Die Rückfrage setzt den Fokus auf „Abbrechen“, Escape bricht ab und gibt den Fokus zurück; Rot nur bei endgültig.
- AC-5: Die Leerstelle zeigt Text, Tipp und Weg.
- AC-6: Der gesperrte Knopf bleibt fokussierbar, sein Klick löst nichts aus, „Nur mit Netz“ hängt per `aria-describedby` daran; Entsperren stellt alles zurück.
- AC-7: Die drei Mitteilungstexte gibt es auf Deutsch und Englisch.
- AC-8: Leiste und Karten bestehen die Kontrastprüfung hell und dunkel in allen drei Browsern, am Handy und am Rechner.

## Test Plan

`tests/test_oberflaeche_hinweise.py` zuerst rot, dann grün; danach `pytest -q` komplett.

## Definition of Done

Build und alle Tests grün (drei Browser), Bausteine im Browser gesehen (hell und dunkel, mit Entwurf verglichen), `docs/web-app.md` aktualisiert, PR gemergt, Haken in #80, Folge-Issue für Teil B angelegt.
