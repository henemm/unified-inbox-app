---
entity_id: linkedin-abgleich
type: feature
created: 2026-12-23
updated: 2026-12-23
status: entwurf
workflow: linkedin-abgleich
version: "1.0"
tags: [linkedin, kontakte, personen, abgleich]
---

# Mini-Spec: Abgleich von Personen mit LinkedIn-Kontakten (Issue #36, Paket 13b)

## Purpose

Bei jeder Person steht, ob sie ein LinkedIn-Kontakt sein könnte („Wen kenne ich schon?“). Ein Treffer nach Namen ist eine Vermutung, die die Person nicht ändert; erst ein „Ja“ des Betreibers ordnet das Profil zu.

## Source

- **Geändert:** `inbox/regeln.py` (Treffer-Regel, Grund `linkedin`), `inbox/speicher.py` (Stufe 5, `person()`, `_vorschlaege_suchen`, `linkedin_entscheiden`, Rücknahme), `inbox/texte_de.py`, `inbox/texte_en.py`.
- **Tests:** `tests/test_personen.py`, `tests/test_regeln.py` (nur erfundene Daten).
- Vorbilder: `docs/context/proben/abgleich.py` (Regel), `docs/specs/feature/personen.md` (Vorschläge, AC-09, AC-11, AC-13, AC-26), `docs/specs/fast/linkedin-abruf.md` (Kontakte).

## Festlegungen

| Thema | Festlegung |
|---|---|
| Regel | genau = gleicher `namensschluessel`; ähnlich = Wortmengen (ue→u gelockert), beide mindestens zwei Wörter, eine Teilmenge der anderen; ein Treffer → `genau`/`aehnlich`, mehrere → mehrdeutig (alle gelten). Name aus der Mailadresse bleibt draußen (als offen vermerkt). |
| Gespeichert | nur Entscheidungen. Treffer werden beim Lesen berechnet. Stufe 5: Spalte `namensschluessel` an `linkedin_kontakte` (beim Aufnehmen berechnet, vorhandene Zeilen nachgefüllt) und Tabelle `linkedin_abgelehnt (person_id, profil)` für Kontakte ohne eigene Person. |
| Anzeige an der Person | `linkedin`: Liste mit Profil, Name, verbunden seit, Stand (`bestaetigt`, `vermutet`, `abgelehnt`), Grund (`eigen`, `genau`, `aehnlich`), mehrdeutig. Hat die Person schon ein Profil, das ein Kontakt ist: nur dieses, keine Namensvermutung. |
| Profil mit eigener Person | Hat das Profil schon eine Person aus Nachrichten, entsteht zusätzlich ein Vorschlag mit dem neuen Grund `linkedin`; damit gelten die vorhandenen Regeln für Verwerfen, „Nicht für Claude“ und Zusammenführen. So steht es im Entwurf in #36; ein eigener Weg daneben wurde verworfen, weil er diese Regeln doppelt bauen müsste. |
| Entscheiden | `linkedin_entscheiden(person, profil, ja, wer)`, nur `wer="ich"`. Ja mit eigener Person → Zusammenführen; ohne → wie `kennung_zuordnen`. Nein mit eigener Person → Paar verworfen; ohne → Zeile in `linkedin_abgelehnt`. |
| Zurücknehmen | Ja ohne eigene Person über `kennung_loesen` (danach wieder vermutet); Ja mit eigener Person über `zusammenfuehrung_zuruecknehmen` (danach abgelehnt, wie AC-13: wer eine Zusammenführung zurücknimmt, hält sie für falsch, also wird das Paar nicht erneut vorgeschlagen; ein späteres „Ja“ bleibt möglich); Nein wird durch Ja ersetzt, ohne eigene Person auch zurück auf vermutet. |
| Claude | sieht LinkedIn-Angaben nur, wenn das LinkedIn-Konto nicht „Nicht für Claude“ ist; ein offener Vorschlag `linkedin` verbirgt im Zweifel beide Personen. |
| Schnittstelle | keine neue Web-Adresse (Seiten sind #5); `GET /api/personen/<id>` zeigt das neue Feld über `person()`. |

## Scope

Regel, Schema-Stufe, Anzeige an der Person, Entscheiden und Zurücknehmen im Speicher. Höchstens 250 Zeilen App-Code.

## Acceptance Criteria

- **AC-1:** Eine Person, deren Name genau oder ähnlich (Zusatz, zweiter Vorname, ue/ü) zu genau einem Kontakt passt, zeigt diesen als „vermutet“ mit Profil, verbunden seit und Grund; ohne passenden Kontakt bleibt die Liste leer.
- **AC-2:** Ein vermuteter Treffer ändert die Person nicht: Name, Kennungen, Nachrichten und Unterhaltungen bleiben gleich, und aus einem Kontakt ohne Nachricht entsteht keine Person.
- **AC-3:** Passen mehrere Kontakte, stehen alle als „vermutet“ und mehrdeutig da; keiner ist bevorzugt.
- **AC-4:** Zweimal abrufen und abgleichen ändert nichts: dieselben Treffer, keine doppelten Vorschläge, keine neuen Zeilen; die Reihenfolge von Mail- und LinkedIn-Abruf ist gleichgültig.
- **AC-5:** „Ja“ zu einem Kontakt ohne eigene Person ordnet das Profil der Person zu (Stand `bestaetigt`, Grund `eigen`); „Ja“ zu einem Profil mit eigener Person führt beide zusammen, danach gehören die LinkedIn-Nachrichten zur Person.
- **AC-6:** „Nein“ gilt dauerhaft: der Kontakt steht als „abgelehnt“ da und wird auch nach neuem Abruf nicht wieder vermutet; bei eigener Person gilt das Paar als verworfen (AC-09 der Personen-Spec).
- **AC-7:** Jedes „Ja“ und „Nein“ ist umkehrbar: Ein zurückgenommenes „Ja“ ohne eigene Person macht den Kontakt wieder „vermutet“; ein zurückgenommenes „Ja“ mit eigener Person trennt beide Personen wieder, unverändert wie vorher, und das Paar gilt danach als abgelehnt (dieselbe Regel wie jede zurückgenommene Zusammenführung, AC-13 der Personen-Spec); ein „Nein“ wird durch ein „Ja“ ersetzt, ohne eigene Person auch zurück auf „vermutet“.
- **AC-8:** Entscheiden darf nur der Betreiber (`wer="ich"`); ein Versuch von Claude wird mit Grund abgelehnt und ändert nichts.
- **AC-9:** „Nicht für Claude“ gilt auch über einen Treffer hinweg: Claude bekommt weder die LinkedIn-Angaben eines solchen Kontos noch eine Person, die über einen offenen Vorschlag `linkedin` mit einer verborgenen verbunden ist.
- **AC-10:** Der neue Grund `linkedin` hat einen Text im Katalog auf Deutsch und Englisch, und an der Quelle LinkedIn kommen weiterhin nur lesende Aufrufe an.

## Test Plan

Inline beim Bauen (Fast Track), je Kriterium mindestens ein Test mit erfundenen Namen und Profilen, zuerst rot: Regel in `tests/test_regeln.py`, alles Übrige in `tests/test_personen.py` an einer Datenbank mit Kontakten aus dem Ersatz-Abruf. Die Schema-Stufe an einer vorhandenen Datenbank der Stufe 4. Dazu der Lauf der betroffenen Tests.

## Definition of Done

- Alle Kriterien durch Tests belegt, betroffene Tests grün.
- Der Dienst wurde mit erfundenen Daten gestartet; `/api/personen/<id>` zeigt einen vermuteten und nach „Ja“ einen bestätigten Kontakt.
- `docs/umsetzung.md`, `docs/datenmodell.md` und `docs/offene-entscheidungen.md` (Name aus der Mailadresse offen; Verzug am echten Konto offen) sind nachgezogen.

## Nicht hier

Seiten (#5), Nachschlagen im Internet (eigener Schritt von #25), echter Betrieb (#10), Messung des Verzugs am echten Konto (erst nach neuer Freigabe des Betreibers).
