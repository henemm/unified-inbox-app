---
entity_id: persoenlich
type: feature
created: 2026-12-24
updated: 2026-12-24
status: entwurf
workflow: persoenlich-dienst
version: "1.0"
tags: [eingang, persoenlich, gruppen, absender]
---

# Mini-Spec: „Persönlich“ im Dienst (Issue #83, Teil von #80)

## Purpose

Die Inbox öffnet mit „Persönlich“. Dazu zählen direkte Unterhaltungen, ausgewählte Gruppen und Unterhaltungen von Absendern, die der Betreiber dauerhaft als persönlich festgelegt hat. Der Dienst nennt die Zahl der dadurch ausgeblendeten Unterhaltungen und liefert sie auf Abfrage. Nicht dabei: die Seite der Web-App.

## Source

- **Geändert:** `inbox/speicher.py` (Stufe 14, `unterhaltungen`/`eingang` mit `persoenlich`, `ausgeblendet`, `absender_persoenlich`, `absender_persoenlich_liste`, Feld `persoenlich` im Kopf), `inbox/dienst.py` (Adressen), `inbox/texte_de.py`, `inbox/texte_en.py` (`fehler.eigene_kennung`), `docs/datenmodell.md`, `docs/umsetzung.md`.
- **Tests:** `tests/test_persoenlich.py` (nur erfundene Daten).

## Festlegungen

| Thema | Festlegung |
|---|---|
| Persönlich | `art = direkt`, oder Gruppe mit `gruppe_ausgewaehlt = 1`, oder (keine Gruppe) mindestens eine Nachricht eines festgelegten Absenders. Alles andere ist ausgeblendet; eine abgewählte oder noch nicht entschiedene Gruppe bleibt es, auch wenn ein festgelegter Absender dort schrieb. |
| Filter | `persoenlich=True/False` an `unterhaltungen` und `eingang` (`None` = alles wie bisher); jede andere Angabe ist `eingabe`. |
| Zahl | `ausgeblendet(kanal, art, wartet, tage, jetzt, fuer_claude)` → `{ausgeblendet}`; gleich der Länge der Liste von `eingang(persoenlich=False)` mit denselben Filtern. |
| Festlegung | Tabelle `persoenliche_absender` (Stufe 14) an der Kennung, nicht an einer Nachricht: gilt rückwirkend, für neue Nachrichten und nach erneutem Einlesen. `absender_persoenlich({art, wert}, bool)` legt fest oder hebt auf, nur der Betreiber, zweimal dasselbe ändert nichts (Stand zählt nicht weiter). Eigene Kennungen: Fehler `eigene_kennung`. |
| Kopf | Jede Unterhaltung trägt `persoenlich`: `direkt`, `gruppe`, `absender` oder `null` (ausgeblendet). |
| Claude | Der Konnektor bekommt kein Werkzeug dafür; die Ausnahmen für Claude bleiben unverändert. |
| Adressen | `GET /api/eingang?persoenlich=1\|0`, `GET /api/eingang/ausgeblendet` (`kanal`, `art`, `wartet`, `tage`), `GET /api/absender/persoenlich`, `POST /api/absender/persoenlich` mit `{art, wert, persoenlich}`. |

## Acceptance Criteria

- AC-1: Gewählte Gruppe erscheint in „Persönlich“, abgewählte und unentschiedene nicht; Wählen und Abwählen wirken sofort.
- AC-2: Die Zahl der ausgeblendeten Unterhaltungen stimmt mit der Liste `persoenlich=False` überein, auch mit Kanal, Art, Zeitraum und „wartet“.
- AC-3: Ein festgelegter Absender macht seine Unterhaltungen persönlich, auch ältere und gegen die Einstufung (Rundschreiben, automatisch); Aufheben stellt den alten Zustand her.
- AC-4: Die Festlegung überlebt neue Nachrichten und erneutes Einlesen derselben Nachricht (nichts doppelt).
- AC-5: Nur der Betreiber legt fest; falsche Eingaben und eigene Kennungen werden abgelehnt.
- AC-6: Für Claude bleibt alles wie bisher streng (Konto ausgenommen, abgewählte Gruppe).
- AC-7: Die Adressen verlangen eine Sitzung und lehnen falsche Angaben mit 400 ab.

## Scope

Nur Speicher, Dienst-Adressen, Textkatalog und Doku. Keine Seite der Web-App, kein Werkzeug im Konnektor, keine Änderung an den Ausnahmen für Claude. Eine Schema-Stufe (14) kommt hinzu: eine neue Tabelle, nichts wird verändert oder gelöscht.

## Definition of Done

- AC-1 bis AC-7 durch Tests belegt, ganze Testsuite grün.
- `docs/datenmodell.md` und `docs/umsetzung.md` beschreiben Tabelle, Methoden und Adressen.
- PR gemergt, Issue #83 geschlossen.

## Test Plan

`tests/test_persoenlich.py` (zuerst rot): Filter und Zahl (AC-1, AC-2), Festlegen, Aufheben, Überleben beim erneuten Einlesen (AC-3, AC-4), Eingaben und Betreiber (AC-5), Claude (AC-6), Adressen mit und ohne Sitzung (AC-7). Danach die ganze Suite, weil der Kopf der Unterhaltung ein neues Feld trägt.
