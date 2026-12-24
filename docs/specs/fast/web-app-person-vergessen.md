---
entity_id: web-app-person-vergessen
type: feature
created: 2026-12-24
status: umgesetzt
version: "1.0"
tags: [web-app, person, vergessen]
---

# Web-App: Person vergessen (Issue #40, Paket 4d-3; Teil von Epic #2)

## Zweck

Knopf ganz unten auf der Seite einer Person mit Rückfrage. Wortlaut vom Betreiber am 24.12.2026 freigegeben (Kommentar im Issue #40), wörtlich übernommen.

## Festlegungen

| Thema | Festlegung |
|---|---|
| Schnittstelle | `POST /api/personen/{id}/vergessen`, Inhalt `{}` (jedes Feld: 400 `eingabe`). Dahinter `Speicher.person_vergessen`. Sitzung nur mit passendem `Origin`, sonst 401 und nichts geschieht. |
| Folge | Notiz, Merkmale, Zusammenführungen, Vorschläge und Verlauf der Person sind gelöscht; die Nachrichten bleiben. Danach 404 auf die Person, die Seite springt zu „Personen“. |
| Rückfrage | Auf der Seite, nicht als Browser-Dialog: Der Knopf „Person vergessen“ zeigt die Frage mit „Endgültig vergessen“ und „Abbrechen“; Abbrechen ändert nichts. |

## Texte (wörtlich)

`web.person.vergessen` „Person vergessen“; `web.person.vergessen_frage` „‚{name}‘ vergessen? Notiz, Merkmale, Zusammenführungen und Verlauf zu dieser Person werden gelöscht. Die Nachrichten bleiben. Das lässt sich nicht zurücknehmen.“; `web.person.vergessen_ja` „Endgültig vergessen“; `web.person.vergessen_nein` „Abbrechen“. Englisch vom Tech Lead.

## Akzeptanzkriterien

1. Fremde oder fehlende Herkunft: 401, Person unverändert.
2. Mit eigener Herkunft: Person weg, Nachrichtenzahl gleich.
3. Browser (Chromium, Firefox, WebKit): Abbrechen ändert nichts; „Endgültig vergessen“ löscht und führt zur Liste.
