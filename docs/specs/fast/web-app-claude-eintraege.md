---
entity_id: web-app-claude-eintraege
type: feature
created: 2026-12-25
status: draft
version: "1.0"
tags: [web-app, person, unterhaltung, claude, oberflaeche]
---

# Web-App: Einträge von Claude an Person und Unterhaltung, eigene Notiz, Zusagen abhaken (Issue #90; Teil von Epic #80)

## Zweck

Der Dienst liefert seit #82 Zusagen, Notizen und Merkmale von Claude samt stützenden Nachrichten und hat die Schreib-Adressen dafür (Verwerfen, eigene Notiz, Abhaken). Die Web-App zeigt sie noch nicht. Dieser Schritt macht sie sichtbar und bedienbar, nach der freigegebenen Gestaltung (Ablauf-Entwurf `docs/artifacts/ablauf/entwurf.html`, Karte „Person“; Entscheidung des Betreibers 24.12.2026 in #64: „Möglichkeit 1“, Wort „Nachricht“ statt „Beleg“). Keine neue Gestaltung: vorhandene Bausteine (`einordnung`-Karte, `marke`, `knapp`, `belege`) und Texte aus dem Entwurf.

## Festlegungen

| Thema | Festlegung |
|---|---|
| Kennzeichnung | Jeder Eintrag von Claude trägt sichtbar „von Claude“ (Text, nicht nur Farbe) und einen `aria-label`, der es nennt; die eigene Notiz trägt „von dir“. Beides ist daher auch beim Vorlesen unterscheidbar. |
| Person: Notiz | Abschnitt „Notiz“: die eigene Notiz („von dir“) mit „Notiz bearbeiten“ (Textfeld, „Speichern“, „Abbrechen“; leer löscht sie; `POST /api/personen/<id>/notiz`), darunter die Notizen von Claude („von Claude“, Nachrichten, „Stimmt nicht“). Der Hinweis „Gilt sofort; „Stimmt nicht“ entfernt den Eintrag. Schreibst du die Notiz selbst, ändert Claude sie nie.“ steht einmal im Abschnitt. Ohne eigene und ohne Notiz von Claude zeigt der Abschnitt nur „Notiz bearbeiten“. |
| Person: Merkmale | Die eigenen Merkmale bleiben Marken. Merkmale von Claude erscheinen als Marken mit „von Claude“ und je einem „Stimmt nicht“ (entfernt genau dieses Merkmal). |
| Person und Unterhaltung: Zusagen | Abschnitt „Zusagen“ (nur wenn es welche gibt): je Zeile Richtung („von mir“/„an mich“), Text, „bis <Tag>“ wenn gesetzt, „von Claude“, Nachrichten, Knopf „Erledigt“ bzw. bei abgehakten „Wieder öffnen“ (`POST /api/zusagen/<id>/erledigt` mit `{"erledigt": true|false}`) und „Stimmt nicht“. Offene zuerst, abgehakte durchgestrichen darunter. Meldet der Dienst `zusagen_voll`, zeigt die Zeile dessen Meldung. |
| Person: Zusammenfassung | Bekommt „Stimmt nicht“ und die Nachrichten als Verweise statt der bloßen Zahl. |
| Unterhaltung | Unter den Einordnungen: Abschnitt „Zusagen“ und Notizen von Claude aus `unterhaltung.eintraege`, gleich gebaut wie an der Person. |
| Nachrichten als Verweis | Jede stützende Nachricht ist ein Verweis „Nachricht · <Zeit>“. Auf der Person führt er zur Unterhaltung der Nachricht (`#/unterhaltung/<id>`); in der Unterhaltung springt er zur Nachricht, wenn sie dazugehört, sonst führt er zu deren Unterhaltung. Dafür trägt jeder Beleg in `eintraege`, `zusammenfassungen` und `einordnungen_zur_seite` zusätzlich `unterhaltung` (Nummer; nur Betreiber-Sicht, bei Claude fehlen diese Sichten ohnehin). |
| „Stimmt nicht“ | `POST /api/einordnungen/<id>/verwerfen`; der Eintrag verschwindet sofort, bei Fehler bleibt er und die Seite zeigt die Fehlermeldung. Kein Rückfragedialog (wie bei den Einordnungen heute; Claude legt Verworfenes aus denselben Nachrichten nicht neu an). |
| Eigenes bleibt eigenes | Die Seite schreibt nie in Einträge von Claude außer Abhaken und Verwerfen, und nie in die Notiz von Claude; Texte aus Nachrichten und Einträgen bleiben Text (kein HTML). |

## Texte

Aus dem Entwurf wörtlich: „von Claude“, „Stimmt nicht“, „Notiz“, „Notiz bearbeiten“, „Nachricht“, der Hinweissatz oben. Neu vom Tech Lead (umkehrbar): „von dir“, „Zusagen“, „von mir“, „an mich“, „bis {tag}“, „Erledigt“, „Wieder öffnen“, „Speichern“, „Abbrechen“. Neue Schlüssel `web.eintrag.*` in Deutsch und Englisch.

## Nicht in diesem Schritt

„Woher du sie kennst“ (#69), Zusagen und Unbeantwortetes auf Today (#91), Sprung zur genauen Nachricht von der Person aus (#99), Inbox mit „Persönlich“ (#87), LinkedIn (#89, fertig).

## Acceptance Criteria

- **AC-1:** Die Person-Seite zeigt Notizen, Merkmale und Zusagen von Claude je mit sichtbarem „von Claude“ und den stützenden Nachrichten als Verweise; die eigene Notiz und die eigenen Merkmale tragen „von dir“ bzw. keine Claude-Kennzeichnung, sodass beide im Text und im Zugänglichkeitsbaum unterscheidbar sind.
- **AC-2:** Die Unterhaltung zeigt Zusagen und Notizen von Claude auf dieselbe Weise; der Verweis einer Nachricht der Unterhaltung springt zu ihr.
- **AC-3:** „Stimmt nicht“ an einer Zusage, Notiz, einem Merkmal und der Zusammenfassung entfernt genau diesen Eintrag sofort und dauerhaft (nach Neuladen weg); bei Dienstfehler bleibt er und eine Meldung erscheint.
- **AC-4:** „Notiz bearbeiten“ schreibt und ändert die eigene Notiz, leer löscht sie; die Notizen von Claude bleiben dabei unverändert.
- **AC-5:** „Erledigt“ hakt eine Zusage ab (durchgestrichen, unten), „Wieder öffnen“ öffnet sie; der Zustand überlebt Neuladen; `zusagen_voll` wird als Meldung gezeigt.
- **AC-6:** Jeder Beleg in `eintraege`, `zusammenfassungen` und `einordnungen_zur_seite` trägt `unterhaltung`; für Claude ändert sich nichts.
- **AC-7:** Alle sichtbaren Texte stehen im Textkatalog (de und en); Text aus Einträgen und Nachrichten bleibt Text.
- **AC-8:** „Stimmt nicht“, Abhaken und Notiz bearbeiten sind in Chromium, Firefox und WebKit belegt, am Handy und am Rechner, Kontrast hell und dunkel ohne Befund, per Tastatur bedienbar.

## Scope

Dienst: `speicher.py` (Beleg um `unterhaltung` ergänzen, drei Stellen, wenige Zeilen). Oberfläche: `app.js`, `app.css`, `texte_de.py`, `texte_en.py`, `version.js`/`sw.js` nach Muster der Vorgänger. Tests: `test_eintraege.py` (Beleg), neu `test_oberflaeche_eintraege.py` (Browser). Doku: `docs/web-app.md`, `docs/umsetzung.md`. Vor Änderungen an `app.js`, Textkatalog und `app.css` und vor dem PR den neuesten Hauptstand holen (#87 läuft parallel).

## Test Plan

Zuerst rot: Dienst-Test zu AC-6, Browser-Tests zu AC-1 bis AC-5, AC-7 und AC-8 in Chromium, Firefox, WebKit (Handy und Rechner, axe hell/dunkel) mit erfundenen Daten aus `tests/beispiel.py`; Einträge von Claude werden im Test über `einordnung_setzen` angelegt.

## Definition of Done

Alle Acceptance Criteria belegt, bestehende Tests grün, App im Simulator-Äquivalent (echter Browser gegen den laufenden Dienst) durchgespielt, Doku und Issue #90 aktualisiert, PR gemergt, Arbeitsordner entfernt.
