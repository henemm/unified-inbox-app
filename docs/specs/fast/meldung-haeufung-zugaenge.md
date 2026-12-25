---
entity_id: meldung-haeufung-zugaenge
type: feature
created: 2026-12-25
status: entwurf
version: "1.0"
tags: [sicherheit, claude-verbinden, heute, meldung]
---

# Meldung bei gehäuften Fehlanmeldungen und neuen Zugängen (Issue #177, Paket 2 von #110)

## Zweck

Der Betreiber erfährt, wenn (1) von derselben Herkunft viele Anmeldungen scheitern (falsche Kopplungs-Codes, abgewiesene Schritte beim Verbinden mit Claude) oder (2) ein neuer Zugang für die Claude-App entsteht. Web-Push (#26) gibt es noch nicht; die Meldung wird deshalb gespeichert und als Achtungskarte auf „Heute“ gezeigt. Push hängt später an dieselbe Stelle (`meldung_anlegen`).

## Scope

Neue Schemastufe (nächste freie) und Speicher-Methoden (`inbox/speicher.py`), Zählen und Aufrufe im Dienst (`inbox/dienst.py`, `inbox/anmeldung.py`, `inbox/oauth.py`), Karten auf „Heute“ (`inbox/oberflaeche/app.js`), Textkatalog de/en (`inbox/texte_de.py`, `inbox/texte_en.py`), F002-Filter. Rund 150 Zeilen App-Code, 6 Dateien in der Wirkung; Tests und Änderungsnotiz zählen nicht.

## Festlegungen

| Thema | Festlegung |
|---|---|
| Speicher | Neue Schemastufe (die nächste freie, voraussichtlich 23; Stufe 22 ist an #119 vergeben, die Nummer wird beim Rebase auf den neuesten Hauptstand festgelegt): Tabelle `sicherheitsmeldungen` (id, anlass `fehlanmeldungen` oder `neuer_zugang`, schluessel, anzahl, angelegt, zuletzt, quittiert). Zugriff nur über den Speicher; Claude sieht Meldungen nie (`fuer_claude` lehnt mit `nur_ich` ab). |
| Anlass Häufung | Dieselbe Herkunft (inbox/bremse.py) hat `HAEUFUNG_FEHLER = 5` Fehlanmeldungen innerhalb `HAEUFUNG_FENSTER = 10 Minuten`. Gezählt: abgewiesene Kopplungs-Codes, `invalid_grant`/`invalid_request` an `/oauth/bestaetigen` und `/oauth/token`, `anmeldung`-Fehler an den Anmeldepfaden. Nicht gezählt: Bremse (`zu_viele`) und `/oauth/register`. Der Zähler liegt im Arbeitsspeicher (Fehlversuche-Muster), die Meldung in der Datenbank. |
| Anlass Zugang | Jeder neue Zugang der Art `claude_app` (Austausch eines Codes in `oauth_zugang_anlegen`) legt eine Meldung mit Bezeichnung und Zeit an. Zugänge der Art `schluessel` (Betreiber legt sie selbst an) melden nicht. |
| Entprellen | Je Anlass und Schlüssel höchstens eine offene (nicht quittierte) Meldung: bei Häufung der Schlüssel ist ein Kurzwert (SHA-256, 12 Zeichen) der Herkunft, bei neuem Zugang die Zugangsnummer. Weitere Fehler zählen nur `anzahl` und `zuletzt` hoch. Nach „Gesehen“ legt die nächste Häufung eine neue Meldung an. |
| Keine Adressen | Die Herkunft (IP) wird nie gespeichert oder gezeigt, nur ihr Kurzwert zum Entprellen. |
| Heute | `GET /api/heute` liefert zusätzlich `meldungen`: offene Meldungen, neueste zuerst (`id`, `anlass`, `anzahl`, `bezeichnung`, `zuletzt`). Die Seite zeigt je Meldung eine Achtungskarte. |
| Quittieren | `POST /api/meldungen/{id}/quittieren` (Sitzung, passender `Origin`) setzt `quittiert`; unbekannte Nummer: `unbekannt`; schon quittiert: ohne Wirkung. |
| F002 (B6) | `_verworfenes_pruefen` zählt nur verworfene Einträge, die Claude sehen darf (Filter über `_sichtbar_fuer_claude`): ein unsichtbarer verworfener Eintrag verändert die Antwort an Claude nicht mehr. |
| Nicht in diesem Paket | Push (#26), E-Mail an den Betreiber, Sperre oder Widerruf durch die Meldung selbst. |

## Klarstellungen

- Nach „Gesehen“ zählt das Zeitfenster weiter. Hält die Häufung an (die Schwelle ist im Fenster weiter erreicht), entsteht beim nächsten Fehler derselben Herkunft eine neue Meldung. Das ist gewollt: Ein andauernder Angriff soll erneut auffallen.

## Acceptance Criteria

- **AC-1:** Fünf abgewiesene Anmeldeversuche derselben Herkunft innerhalb von zehn Minuten legen genau eine offene Meldung „Häufung“ an; vier lösen keine aus.
- **AC-2:** Weitere Fehlversuche derselben Herkunft erzeugen keine zweite offene Meldung, sondern erhöhen nur Anzahl und Zeitpunkt der vorhandenen.
- **AC-3:** Fehlversuche aus verschiedenen Herkünften werden getrennt gezählt; keine Herkunft erreicht allein die Schwelle, also keine Meldung.
- **AC-4:** Fehlversuche, die weiter als das Zeitfenster auseinanderliegen, zählen nicht zusammen; und Bremse-Antworten (429) sowie `/oauth/register` zählen gar nicht.
- **AC-5:** Ein neuer Zugang der Claude-App legt eine Meldung „neuer Zugang“ mit seiner Bezeichnung an; ein vom Betreiber angelegter Schlüssel-Zugang legt keine an.
- **AC-6:** Nach dem Quittieren ist die Meldung nicht mehr offen; eine neue Häufung derselben Herkunft legt danach eine neue Meldung an.
- **AC-7:** Quittieren verlangt Sitzung und passenden Origin, kennt unbekannte Nummern als `unbekannt` und ist bei schon quittierten wirkungslos; Claude (Konnektor) kann Meldungen weder lesen noch quittieren.
- **AC-8:** In Datenbank, Antworten und Protokoll steht nie eine Adresse der Herkunft, nur der Kurzwert.
- **AC-9:** „Heute“ zeigt je offene Meldung eine Achtungskarte mit dem Text unten und der Schaltfläche „Gesehen“; nach dem Tippen verschwindet die Karte (Chromium, Firefox, WebKit; Handy und Rechner; hell und dunkel).
- **AC-10:** Ein verworfener Eintrag von Claude, dessen Beleg nachträglich von Claude ausgenommen wurde, blockiert ein erneutes Anlegen nicht mehr (`verworfen_bekannt` nur bei sichtbaren Einträgen).
- **AC-11:** Ältere Datenbanken (Stand vor dieser Stufe) werden beim Start auf die neue Stufe gehoben, ohne Daten zu verlieren.

## Neue sichtbare Texte (vorbehaltlich Freigabe durch den PO; Auslieferung erst danach)

Gebaut wird bis dahin mit den Entwurfstexten im Textkatalog. Bild und Quelltext des Entwurfs mit zwei Formulierungen (A „Herkunft“, B „vom selben Gerät oder Netz“): `docs/artifacts/meldung-haeufung-zugaenge/entwurf.html` und `entwurf.png`. Der Entwurf zeigt Variante A zuerst; die endgültige Wahl trifft der PO. Auf der Seite stehen höchstens zwei Karten (bestehende Regel von `hinweise.js`); Sicherheitsmeldungen gehen als Achtung den Quellen-Störungen voran.

Karte Häufung — Titel: „Viele fehlgeschlagene Anmeldungen“; Text: „5 Versuche von derselben Herkunft, zuletzt um 14:32 Uhr MEZ. Niemand wurde angemeldet.“
Karte neuer Zugang — Titel: „Neuer Zugang für Claude“; Text: „„Claude Beispiel-App“ wurde am 25.12. um 14:32 Uhr MEZ verbunden. Warst du das nicht, widerrufe den Zugang unter Setup, Abschnitt „Zugänge von Claude“.“
Schaltfläche: „Gesehen“. Alle auch auf Englisch (Schlüssel `web.meldung.*` im Textkatalog).

## Definition of Done

Alle AC grün (Unit- und UI-Tests, zuerst rot), Build und Gesamtlauf der Tests grün, die App im Simulator-Äquivalent (echter Browser gegen laufenden Dienst) als Nutzer durchgespielt, Änderungsnotiz geschrieben, `docs/umsetzung.md` und Issue #177 aktualisiert.

## Test Plan

Unit: Schwelle, Fenster, Entprellen, Quittieren, Migration von der bisherigen auf die neue Stufe, F002 (zuerst rot). Dienst: Zählen an den echten Pfaden mit erfundenen Herkünften. UI: Playwright in drei Browsern, Handy und Rechner, hell und dunkel.

## Abnahme

`tests/test_meldungen.py` (Speicher: Schwelle, Fenster, Entprellen, Quittieren, Migration, F002), `tests/test_dienst_meldungen.py` (Dienst: Zählen an den Pfaden, `heute`, Quittieren, Origin, Konnektor), `tests/test_oberflaeche_meldungen.py` (Chromium, Firefox, WebKit; Handy, Rechner; hell, dunkel). Änderungsnotiz `changes/177-meldung-haeufung-zugaenge.md`.
