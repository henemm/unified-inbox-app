---
entity_id: web-app-rueckwege
type: feature
created: 2026-12-25
status: draft
version: "1.0"
tags: [web-app, navigation, oberflaeche]
---

# Web-App: Zurück führt dorthin, wo man herkam; Verweise im Überblick öffnen genau die Nachricht (Issue #99; Teil von Epic #80)

## Zweck

Heute führt „‹ Zurück“ in Unterhaltung und Termin immer in Inbox bzw. Meets; nur die Person-Seite (#88) merkt sich die Herkunft. Verweise [1] im Überblick öffnen die Unterhaltung, aber nicht die Stelle. Diese Änderung macht den Rückweg der Person-Seite zum einen gemeinsamen Weg für Unterhaltung, Termin und Person und lässt Verweise an die Nachricht springen. Keine neue Gestaltung, keine neuen Seiten; das Wort „Nachricht“ ist in #64 entschieden.

## Festlegungen

| Thema | Festlegung |
|---|---|
| Gemeinsamer Rückweg | Eine Funktion `rueckweg(standard)` ersetzt die Person-Lösung (kein zweiter Mechanismus). Sie liefert Ziel und Beschriftung aus der Seite davor; unbekannt (Neuladen, direkt geöffnete Adresse) gilt `standard`. |
| Seite davor | Ein kleiner Weg-Stapel in der Seite: Wird eine Adresse aufgerufen, die schon im Stapel steht, wird bis dorthin zurückgeschnitten (kein Kreis Unterhaltung ↔ Person); ein Reiter der Leiste (Adresse ohne Unterpunkt) beginnt einen neuen Stapel. „Seite davor“ ist der vorletzte Eintrag. |
| Herkünfte | Today `#/heute`, Überblick `#/ueberblick`, Inbox `#/eingang`, Unterhaltung, Meets `#/termine`, Termin, Suche `#/suche`, Person `#/personen/<id>`, People `#/personen`. Beschriftung „‹ <Ort>“ aus vorhandenen Schlüsseln (`web.nav.*`, `web.ueberblick.titel`, `web.person.zurueck_*`); neu nur `web.rueckweg.person` („Person“). |
| Standard | Unterhaltung: Inbox; Termin: Meets; Person: People (wie heute). |
| Suche | Rückweg zur Suche zeigt wieder Suchwort und Treffer (`letzteSuche`, vorhanden). |
| Inbox mit Filter | Der Filter der Inbox (Persönlich, Wartet, Kanal, Zeitraum) liegt außerhalb der Seite und bleibt beim Rückweg erhalten; die Auswahlfelder zeigen ihn wieder. |
| Sprung zur Nachricht | Adresse `#/unterhaltung/<id>/nachricht/<n>`. Verweise [n] im Überblick und der Verweis „Unterhaltung“ im Beleg eines Termins führen dorthin. Die Unterhaltung lädt so lange frühere Abschnitte nach, bis die Nachricht da ist (`springen`, vorhanden), rückt sie in die Mitte, setzt den Fokus und hebt sie etwa 3 Sekunden hervor (Klasse `markiert`, Rahmen und Tönung, ohne Bewegung). Gibt es die Nachricht nicht, öffnet sich die Unterhaltung wie sonst. |
| Rückweg nach Sprung | Beschriftung und Ziel wie bei jeder Unterhaltung (Überblick, Today, Termin …). |

## Texte

Neu: `web.rueckweg.person` (de „Person“, en „Person“). Alle übrigen Beschriftungen bestehen. Text aus Namen und Nachrichten bleibt Text.

## Nicht in diesem Schritt

Neue Filter der Inbox in der Adresse, Rückweg über das Neuladen hinaus, Sprung aus der Suche an die Fundstelle, Änderung des Wortes der Verweise.

## Acceptance Criteria

- **AC-1:** „‹ Zurück“ der Unterhaltung führt zur Herkunft (Today, Überblick, Termin, Suche, Person, Inbox) mit deren Beschriftung; bei direkt geöffneter Adresse oder nach Neuladen zur Inbox.
- **AC-2:** „‹ Zurück“ des Termins führt zur Herkunft (Today, Suche, Person, Unterhaltung, Meets); direkt geöffnet zu Meets.
- **AC-3:** „‹ Zurück“ der Person-Seite nutzt dieselbe Funktion und kennt zusätzlich Suche und Überblick; Unterhaltung → Person → Zurück → Zurück führt zur ursprünglichen Herkunft, nicht zurück zur Person.
- **AC-4:** Aus der Suche geöffnet und zurück zeigt die Suche mit demselben Suchwort und denselben Trefferbereichen; aus der Inbox mit gesetztem Filter geöffnet und zurück gilt der Filter weiter (Schalter und Auswahlfelder).
- **AC-5:** Ein Verweis [n] im Überblick öffnet die Unterhaltung an dieser Nachricht: sie ist sichtbar, hat den Fokus und trägt kurz die Hervorhebung; auch eine ältere, noch nicht geladene Nachricht wird erreicht.
- **AC-6:** Der Verweis im Beleg eines Termins führt ebenfalls an die Nachricht; zu einer unbekannten Nachrichtennummer öffnet sich die Unterhaltung ohne Fehler.
- **AC-7:** Je Herkunft ein Hin- und Rückweg und der Sprung zur Nachricht sind in Chromium, Firefox und WebKit belegt, am Handy und am Rechner, Kontrast hell und dunkel ohne Befund (axe).
- **AC-8:** Alle sichtbaren Texte stehen im Textkatalog (de und en); die bestehenden Tests der Person-Seite bleiben grün.

## Scope

Oberfläche: `inbox/oberflaeche/app.js` (gemeinsames `rueckweg`, Weg-Stapel in `zeigen`, Unterhaltung mit `nachricht`-Parameter, Verweise im Überblick und Termin-Beleg, Inbox-Filter außerhalb der Seite), `app.css` (`.markiert`), `inbox/texte_de.py`, `inbox/texte_en.py`. Tests: `tests/test_oberflaeche_rueckwege.py` (Browser, erfundene Daten aus `tests/beispiel.py`). Doku: `docs/web-app.md`, `docs/umsetzung.md`. Kein Dienst, keine Schnittstelle, keine Datenbank.

## Test Plan

Zuerst rot: Browser-Tests zu AC-1 bis AC-7 in Chromium, Firefox, WebKit (Handy und Rechner, axe hell/dunkel) sowie Vollständigkeit des Textkatalogs (AC-8). Danach grün; die Tests der Person-Seite laufen mit.

## Definition of Done

Alle Acceptance Criteria belegt, bestehende Tests grün, Doku und Issue #99 aktualisiert, Arbeitsordner entfernt.
