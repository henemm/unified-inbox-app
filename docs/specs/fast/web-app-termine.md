---
entity_id: web-app-termine
type: feature
created: 2026-12-24
status: umgesetzt
version: "1.0"
tags: [web-app, termine, termin, herkunft, oberflaeche]
---

# Web-App: Termine und Termin (Issue #22, Paket 6g; Teil von Epic #4)

## Zweck

Die Seiten „Termine“ (nächste 14 Tage nach Tagen, je Termin ein Herkunftszeichen, oben ein Hinweis auf wartende Vermutungen) und „Termin“ (oben „Woher kommt der Termin?“ mit Stufe, Beleg und Knöpfen, darunter die Vorgeschichte je Teilnehmer und das Offene) nach dem freigegebenen Entwurf (PO 24.12.2026: Liste Variante A, Termin Variante A; Kommentare in #22). Maßstab: In zehn Sekunden ist erkennbar, woher ein Termin kommt und was bisher war.

## Festlegungen

| Thema | Festlegung |
|---|---|
| Lesen | Nur vorhandene Schnittstellen: `GET /api/termine?von&bis` (Liste, heute bis heute + 14 Tage in der Ortszeit des Browsers) und `GET /api/termine/{id}` (Kopf, Herkunft, je Teilnehmer `kontakt`, dazu `offen`). Kein neuer Dienstcode. |
| Schreiben | `POST /api/herkunft/{id}/bestaetigen` und `/verwerfen`, je Beleg. Vermutet: „Ja, stimmt“ und „Nein, verwerfen“; sicher: „Stimmt nicht, verwerfen“; bestätigt: „Doch nicht, verwerfen“. Nach jeder Entscheidung wird die Seite neu geladen. |
| Liste | Gruppen je Tag („Heute“, „Morgen“, sonst Wochentag und Datum), nach Beginn geordnet. Karte = Termin, Uhrzeit oder „ganztags“, Teilnehmer (ab drei „{n} Teilnehmer“) und Kalender, Herkunftszeichen. Die ganze Karte führt zum Termin. |
| Termin | Beleg je Herkunft mit Zeit und Betreff als Zitat; „Unterhaltung öffnen“ führt zur gebauten Seite `#/unterhaltung/<Nummer>`. Teilnehmer: Kontakt seit, zuletzt, Kanäle, Zahl der Unterhaltungen, Marken „Wartet auf dich“ und „Du wartest auf Antwort“; ohne Kontakt „Noch kein Kontakt“; ohne weitere Teilnehmer „Nur du“. Ab dem vierten Teilnehmer gekürzt („und {n} weitere · alle anzeigen“). |
| Adressen | `#/termine` und `#/termine/<Nummer>`; Navigation: Eingang, Termine, Personen, Suche, Einstellungen. |
| Nicht in diesem Teil | Die Seite „Heute“ (#25, noch nicht in `origin/main`) verlinkt ihre Termine selbst auf `#/termine/<Nummer>`; Zusage und Rolle eines Teilnehmers (der Dienst speichert sie nicht); Absender-Name im Herkunftszeichen. |

## Neue Texte

Aus dem Entwurf wörtlich (Schlüssel `web.nav.termine`, `web.termine.*`, `web.herkunft.*`, `web.termin.*`): „Termine“, „Privat und dienstlich, die nächsten 14 Tage“, „1 Vermutung wartet auf dich“, „Heute“, „Morgen“, „ganztags“, „{n} Teilnehmer“, „Sicher · Einladung per Mail“, „Sicher“, „Vermutet“, „Von dir bestätigt“, „Herkunft unbekannt“, „Woher kommt der Termin?“, „Die Einladung kam per Mail und trägt dieselbe Termin-Kennung.“, „Zu diesem Termin wurde keine Nachricht gefunden. Er steht nur im Kalender.“, „Unterhaltung öffnen“, „Ja, stimmt“, „Nein, verwerfen“, „Stimmt nicht, verwerfen“, „Doch nicht, verwerfen“, „Was bisher war“, „Wartet auf dich“, „Du wartest auf Antwort“, „Noch kein Kontakt“, „Nur du“, „Keine weiteren Teilnehmer“, „und {n} weitere · alle anzeigen“.
Abweichungen (der Dienst liefert den Absender des Belegs nicht): „Vermutet · Nachricht vom {wann}“ statt „… Mail von Jonas A.“, „Claude denkt: Der Termin gehört zu dieser Nachricht.“, „Du hast am {wann} bestätigt, dass er zu dieser Nachricht gehört.“, „Beleg · Nachricht vom {wann}“. Ergänzt: „{n} Vermutungen warten auf dich“, „In den nächsten 14 Tagen stehen keine Termine an.“, „Kontakt seit {erster} · zuletzt {wann}“, „{kanaele} · {n} Unterhaltungen“.

## Abnahme

`tests/test_oberflaeche_termine.py` (Chromium, Firefox, WebKit; Handy und Rechner; Kontrast hell und dunkel; Tippflächen ab 44 px; Text aus Titeln bleibt Text; Bestätigen und Verwerfen wirken im Speicher).
