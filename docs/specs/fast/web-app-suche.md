---
entity_id: web-app-suche
type: feature
created: 2026-12-24
status: freigegeben
version: "1.0"
tags: [web-app, suche, oberflaeche]
---

# Web-App: Suche (Issue #39, Paket 4d-2; Teil von Epic #2)

## Zweck

Die Seite „Suche“ nach dem freigegebenen Entwurf (PO 23.12.2026, Kommentare im nicht öffentlichen Vorgänger, dort Nr. 5): ein Suchfeld, darunter „{n} Treffer in {m} Unterhaltungen“, je Unterhaltung eine Karte mit Betreff, Gegenüber und den Fundstellen als Auszug mit hervorgehobenem Suchwort. Ein Treffer öffnet die Unterhaltung (`#/unterhaltung/<Nummer>`, Seite aus #30).

## Festlegungen

| Thema | Festlegung |
|---|---|
| Suchwort nie in der Adresse | Die Seite sucht mit `POST /api/suche` (Suchwort im Inhalt, nicht in der Adresse), damit es in keinem Zugriffslog eines davorstehenden Web-Servers steht. Ebenso steht es nicht im Teil hinter `#`, nicht im Seitentitel und nicht im Speicher des Browsers (nur im Feld und im Arbeitsspeicher der Seite, damit „zurück“ von einer Unterhaltung die Suche wiederfindet). Das bestehende `GET /api/suche` bleibt für den Konnektor und Skripte. |
| POST | Felder `q` (Pflicht), `vor`, `anzahl` (je wie beim Lesen); unbekannte Felder: 400 `eingabe`; leeres `q`: wie bisher `suche_leer`. Gleiche Prüfung wie alle schreibenden Aufrufe (Sitzung, passender `Origin`), obwohl nichts geschrieben wird. |
| Hervorheben | Der Speicher liefert auf Wunsch (`markiert=True`) den Auszug mit den Zeichen U+0002 (Anfang) und U+0003 (Ende) um die Fundstelle; solche Zeichen, die schon im Nachrichtentext stehen, entfernt der Speicher vorher (Fundstellen werden mit einer je Abruf zufälligen Zeichenfolge erkannt), damit der Text keine Fundstelle vortäuschen kann (Test). Die Seite setzt daraus `<mark>` mit `textContent`, nie HTML. Ohne den Wunsch bleibt der Auszug unverändert (Konnektor). |
| Bündeln | Die Seite fasst die Treffer nach Unterhaltung zusammen, in der Reihenfolge der neuesten Fundstelle; „{n}“ zählt Fundstellen, „{m}“ Unterhaltungen, beides über alles bisher Geladene. |
| Blättern | 50 Fundstellen je Abruf (`anzahl`); gibt es `weiter`, steht unter der Liste „Weitere Treffer laden“. |
| Ausnahmen für Claude | Gelten nur für Claude; die Web-App sucht über alles. |
| Nicht in diesem Teil | Suche im Vorrat ohne Netz (#16), Filter, Suche in Personen oder Terminen. |

## Neue Texte

Wörtlich aus dem Entwurf: „Suche“ (Navigation und Überschrift, vorhanden), „{n} Treffer in {m} Unterhaltungen“.
Vom Tech Lead ergänzt (nicht im Entwurf, umkehrbar): „{n} Treffer in einer Unterhaltung“ und „1 Treffer in einer Unterhaltung“ (bei genau einer Unterhaltung), alle auch auf Englisch, „Weitere Treffer laden“, „Suchwort eingeben“ (Platzhalter und Beschriftung des Feldes), Leerzustand „Nichts gefunden.“ (vorhanden, `web.eingang.leer`).

## Abnahme

`tests/test_suche_web.py` (POST, Herkunftsschutz, Hervorhebung, kein Suchwort in Protokollen), `tests/test_oberflaeche_suche.py` (Chromium, Firefox, WebKit; Handy und Rechner; Kontrast hell und dunkel; Treffer öffnet die Unterhaltung; Suchwort nie in einer Adresse; Text bleibt Text).
