---
entity_id: web-app-wer-ist-das
type: feature
created: 2026-12-25
status: draft
workflow: person-linkedin-wer-ist-das
version: "1.0"
tags: [web-app, person, linkedin, nachschlagen]
---

# Web-App: „Wer ist das?“ auf der Seite der Person (Issue #89; Teil von Epic #80)

## Zweck

Die Seite einer Person bekommt zwischen „Termine“ und „Woher du sie kennst“ den Bereich „Wer ist das?“. Er zeigt den vermuteten LinkedIn-Treffer zum Bestätigen, löst auf Tipp das Nachschlagen im Internet aus und zeigt das Nachgeschlagene mit Quellen. Alles nach dem freigegebenen Entwurf (#62, Stand cd19402, `docs/artifacts/design/richtung-a-2.html`, Bild `png/rb-person.png`; Reihenfolge laut Betreiber in #64). Die Schnittstellen und Regeln gibt es schon (#36, #37, #44); neu sind nur die Oberfläche und eine kleine Erweiterung für „Stimmt nicht“.

## Festlegungen

| Thema | Festlegung |
|---|---|
| Daten | Aus `GET /api/personen/<id>`: `linkedin[]` (Profil, Name, `verbunden_am`, `stand` bestaetigt/vermutet/abgelehnt, `grund` eigen/genau/aehnlich, `mehrdeutig`), `nachgeschlagen` (`stand` ungeprueft/bestaetigt, `am`, `suchwoerter`, `rolle`, `firma`, `hintergrund` je mit `quelle`, `unklar[]`) und `linkedin_suche`. Dazu `GET /api/personen/<id>/nachschlagen` (Suchwörter, `gesperrt`). Keine neue Web-Adresse. |
| Treffer vermutet | Je Treffer mit Stand `vermutet`: Marke „LinkedIn-Kontakt“, Name, „vermutet“, „Verbunden seit {Monat Jahr}“, „Warum: der Name passt zu einem LinkedIn-Kontakt“ (Grund `aehnlich`: „der Name ist ähnlich wie bei einem LinkedIn-Kontakt“), Knöpfe „Passt“ (`POST …/linkedin/passt`) und „Falsche Person“ (`…/linkedin/falsch`, Inhalt `{"profil": …}`). Bei `mehrdeutig` steht über den Treffern „Mehrere LinkedIn-Kontakte passen zum Namen.“; kein Treffer ist vorgewählt. Treffer mit Stand `abgelehnt` werden nicht gezeigt. |
| Treffer bestätigt | Stand `bestaetigt`: „LinkedIn-Profil verknüpft“, Name, „Verbunden seit {Monat Jahr} · von dir bestätigt“. Lösen geht wie bisher über „Trennen“ bei den Kennungen. |
| Nachschlagen | Ohne Ergebnis: „Noch nichts nachgeschlagen.“, „Gesucht wird nach:“ mit Name (und Firma), „Es geht nur der Name hinaus.“ (mit Firma: „Die Firma stammt aus der Mailadresse. Sonst geht nichts hinaus.“), Knopf „Im Internet nachschlagen“ (`POST …/nachschlagen` mit `name`, `firma` der angezeigten Suchwörter) und „Ändern“ (zeigt Felder für Name und Firma, vorbelegt; gesucht wird mit den eingetragenen Wörtern). Darunter Verweis „Auf LinkedIn nach dem Namen suchen“ (`linkedin_suche`, nur Verweis, öffnet in neuem Tab, nichts wird abgerufen). Während der Suche ist der Knopf gesperrt und zeigt „Es wird nachgeschlagen …“; ein Fehler (`ohne_quelle`, `laeuft`, `gesperrt`, Suche gestört) erscheint als Meldung an dieser Stelle und ändert nichts. Gesperrte Personen („Nicht für Claude“): kein Knopf, stattdessen die Meldung „Zu dieser Person wird nicht nachgeschlagen, weil sie für Claude verborgen ist.“ |
| Nachgeschlagen | Kasten „Nachgeschlagen“ mit Marke „von Claude“; je Angabe (Rolle, Firma, Hintergrund) der Text und „Quelle: {Adresse}“ (Adresse als Text und Link, nur `http`/`https`, `rel="noopener noreferrer"`); unter „Unklar“ jede unklare Angabe mit Quelle; „Nachgeschlagen am {Datum}“. Stand `ungeprueft`: Marke „nachgeschlagen, nicht bestätigt“ und Knöpfe „Passt“ (`…/nachschlagen/passt`) und „Falsche Person“ (`…/nachschlagen/falsch`). Stand `bestaetigt`: „von dir bestätigt“ und Knopf „Stimmt nicht“ (`…/nachschlagen/falsch`). Nach „Falsche Person“ oder „Stimmt nicht“ fällt der Bereich auf „Noch nichts nachgeschlagen.“ zurück; man kann neu nachschlagen. |
| Erweiterung Dienst | `Speicher.nachschlagen_entscheiden(…, passt=False)` gilt auch für ein bestätigtes Ergebnis („Stimmt nicht“ nimmt die Bestätigung zurück, Stand `verworfen`); „Passt“ bleibt auf `ungeprueft` beschränkt. Ohne Ergebnis: Fehler wie bisher. |
| Texte | Angezeigter Text aus Namen, Angaben und Quellen wird als Text gesetzt (nie als HTML). Antworten des Dienstes mit Fehler zeigen den Text des Dienstes (Textkatalog), nie Rohtext. |

## Texte

Aus dem Entwurf wörtlich: „Wer ist das?“, „LinkedIn-Kontakt“, „vermutet“, „Verbunden seit {Monat Jahr}“, „Warum: der Name passt zu einem LinkedIn-Kontakt“, „Passt“, „Falsche Person“, „Im Internet nachschlagen“, „LinkedIn-Profil verknüpft“, „von dir bestätigt“, „Nachgeschlagen“, „von Claude“, „Noch nichts nachgeschlagen.“, „Gesucht wird nach:“, „Es geht nur der Name hinaus.“, „Ändern“, „Auf LinkedIn nach dem Namen suchen“, „Stimmt nicht“. Schon im Katalog (`nachschlagen.*`, `fehler.*`) und wiederverwendet: „Die Firma stammt aus der Mailadresse. Sonst geht nichts hinaus.“, „Quelle: {quelle}“, „Unklar: {unklar}“, „Nachgeschlagen am {datum}“, „nachgeschlagen, nicht bestätigt“, die drei Fehlertexte. Neu vom Tech Lead (umkehrbar, Deutsch und Englisch, Schlüssel `web.person.wer.*`): „Mehrere LinkedIn-Kontakte passen zum Namen.“, „Warum: der Name ist ähnlich wie bei einem LinkedIn-Kontakt“, „Es wird nachgeschlagen …“, Beschriftungen „Name“ und „Firma“ der Felder bei „Ändern“, „Abbrechen“.

## Nicht in diesem Schritt

Echte Kontakte (#10); der Sprung von „Wer ist das?“ in der Unterhaltung zu diesem Bereich; „Woher du sie kennst“ (#69); Zusagen (#90); Änderungen an Suche, Prüfung der Quellen und Regeln (#36, #37, #44).

## Acceptance Criteria

- **AC-1:** Der Bereich „Wer ist das?“ steht auf der Seite der Person zwischen „Termine“ und „Woher du sie kennst“.
- **AC-2:** Bei einem vermuteten Treffer stehen Name, „vermutet“, „Verbunden seit {Monat Jahr}“, der Grund als Satz und die Knöpfe „Passt“ und „Falsche Person“; bei mehreren Treffern steht der Hinweis „Mehrere LinkedIn-Kontakte passen zum Namen.“ und keiner ist vorgewählt.
- **AC-3:** „Passt“ verknüpft das Profil (Anzeige „LinkedIn-Profil verknüpft“ mit „von dir bestätigt“, das Profil steht unter Kennungen); „Falsche Person“ lässt den Treffer verschwinden, auch nach Neuladen.
- **AC-4:** Ohne Ergebnis zeigt der Bereich „Noch nichts nachgeschlagen.“ mit den Suchwörtern und dem Satz, was hinausgeht, noch vor dem Tipp; „Ändern“ erlaubt andere Suchwörter, und genau diese gehen hinaus; „Im Internet nachschlagen“ startet die Suche erst auf Tipp.
- **AC-5:** Das Ergebnis steht mit „von Claude“, jeder Angabe mit „Quelle: …“, Unklarem und Datum; bei `ungeprueft` mit „Passt“ und „Falsche Person“, bei `bestaetigt` mit „von dir bestätigt“ und „Stimmt nicht“. „Falsche Person“ und „Stimmt nicht“ führen zurück zu „Noch nichts nachgeschlagen.“; danach ist neues Nachschlagen möglich.
- **AC-6:** `nachschlagen_entscheiden(passt=False)` nimmt auch ein bestätigtes Ergebnis zurück; `passt=True` auf ein bestätigtes oder fehlendes Ergebnis bleibt ein Fehler; Claude darf nicht entscheiden (wie bisher).
- **AC-7:** Bei gesperrter Person („Nicht für Claude“) gibt es keinen Nachschlagen-Knopf und die Meldung steht da; ein Fehler der Suche (z. B. ohne Quelle) erscheint als Meldung im Bereich, ohne dass sich Anzeige oder Daten ändern; der „LinkedIn“-Verweis öffnet nur in neuem Tab (`rel="noopener noreferrer"`), ohne dass die App etwas abruft.
- **AC-8:** Alle Texte stehen im Textkatalog (Deutsch und Englisch); Namen, Angaben und Quellen erscheinen als Text, ein Skript darin läuft nicht; Quellen, die nicht mit `http://` oder `https://` beginnen, sind kein Link.
- **AC-9:** „Passt“, „Falsche Person“ und Nachschlagen (mit Ersatz für die Suche, erfundene Daten) sind in Chromium, Firefox und WebKit durchgespielt, am Handy und am Rechner; Kontrast hell und dunkel ohne Befund (axe).

## Scope

Dienst: `speicher.py` (`nachschlagen_entscheiden`, höchstens wenige Zeilen). Oberfläche: `app.js`, `app.css`, `texte_de.py`, `texte_en.py`. Tests: `test_nachschlagen.py` bzw. vorhandene Dienst-Tests (AC-6), `test_oberflaeche_wer_ist_das.py` (Browser). Doku: `docs/web-app.md`, `docs/umsetzung.md`. Höchstens 5 Dateien App-Code, ±250 Zeilen.

## Test Plan

Zuerst rot: Dienst-Test zu AC-6, Browser-Tests zu AC-1 bis AC-5, AC-7, AC-8 in Chromium, Firefox, WebKit mit erfundenen Daten aus `tests/beispiel.py` und einer Ersatz-Suche (nichts geht nach außen); AC-9 mit axe hell/dunkel, Handy und Rechner. Der fertige Stand wird im Simulator-Äquivalent (laufende App im Browser) als Nutzer durchgespielt.

## Definition of Done

Alle Acceptance Criteria belegt, bestehende Tests grün, Doku und Issue #89 aktualisiert, PR gemergt, Arbeitsordner entfernt.
