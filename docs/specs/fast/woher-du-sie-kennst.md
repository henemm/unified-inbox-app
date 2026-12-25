# Mini-Spec: Woher du sie kennst (#69)

Bei jeder Person steht, woher der Betreiber sie kennt: eine feste Zeile des Dienstes (erster Kontakt, ohne Modell) und
darunter ein bis zwei Sätze zum Anlass, einmalig von Claude mit Beleg geschrieben oder vom Betreiber selbst.
Freigegebener Entwurf: Variante A (Issue-Kommentar 25.12.2026, Texte dort wörtlich).

## Scope

In: Nulllinie, Woher-Text (Claude einmalig, Betreiber jederzeit), Konnektor-Werkzeug, Auswahl für die Morgen-Sitzung,
Abschnitt auf der Personen-Seite, Textkatalog, Doku. Nicht dabei: der LinkedIn-Abgleich selbst (#10), ein Sonderlauf
für den ganzen Bestand.

## Technischer Zuschnitt

- **Nulllinie (Regel, ohne Modell):** `person()` liefert `woher.erster = {zeit, kanal, nachricht, wer: "ich"|"person"}`:
  die älteste Nachricht, die die Person betrifft (direkte Unterhaltungen ganz, sonst nur, was sie selbst geschrieben
  hat; dieselbe Abgrenzung wie `kontakt.erster`). Termine zählen nicht. Ohne Nachricht: `erster = None`.
- **Text:** Einordnung der neuen Art `woher` mit Bezug `person` (Eintrag in `EINORDNUNG_BEZUEGE`, keine Schema-Stufe).
  `woher.text`, `woher.herkunft` (`claude`|`ich`), `woher.id`, `woher.belege [{id, zeit, unterhaltung}]`.
- **Claude:** neues Konnektor-Werkzeug `woher_schreiben(person, text, belege)`; Belegpflicht wie jede Einordnung.
  Der Dienst lehnt ab, wenn schon ein geltender `woher` (von Claude oder vom Betreiber) besteht (`schon_da`), und mit
  `verworfen_bekannt`, wenn ein verworfener `woher` derselben Person einen der Belege teilt.
- **Betreiber:** `speicher.woher_setzen(person, text, wer="ich")` und `POST /api/personen/{id}/woher {"text"}`; eigener
  Text ersetzt den geltenden (Stand `ersetzt`, bleibt im Verlauf); leerer Text setzt den geltenden auf `verworfen`
  ohne Beleg-Sperre, das Feld ist wieder frei. „Stimmt nicht“ nutzt das vorhandene Verwerfen.
- **Lesen für Claude:** `person_lesen` zeigt Nulllinie und Text; `offenes_lesen` mit `wer="ohne_woher"` liefert bis zu
  15 Personen ohne geltenden `woher`, die mindestens eine Nachricht haben: zuerst die mit dem neuesten ersten Kontakt
  der letzten 7 Tage, danach die übrigen nach letztem Kontakt, neueste zuerst.
- **Morgen-Sitzung:** `WERKZEUGE` um `woher_schreiben` ergänzt, Anweisung: je Lauf höchstens 15 Personen aus
  `ohne_woher`, nur mit belegbarem Anlass schreiben, sonst auslassen.
- **Web-App:** Abschnitt „Woher du sie kennst“ auf der Seite der Person nach Entwurf A, Texte im Textkatalog (de/en).
  Vorher neuesten Hauptstand holen; Editor- und Beleg-Muster von dort wiederverwenden.
- **Doku:** `docs/datenmodell.md`, `docs/konnektor.md`, `docs/umsetzung.md`, `docs/offene-entscheidungen.md`
  („Vom Tech Lead entschieden“: Zeitpunkt, 15 je Lauf, Bezug zu #10).

## Acceptance Criteria

- **AC-1:** Given eine Person mit direkter Unterhaltung, deren älteste Nachricht sie per Mail geschrieben hat / When `person()` gelesen wird / Then `woher.erster` nennt Zeit, Kanal `mail`, die Nachricht und `wer = "person"`; hat der Betreiber zuerst geschrieben, steht `wer = "ich"`.
- **AC-2:** Given eine Person, die nur in einer Gruppe vorkommt, in der andere vor ihr geschrieben haben / When `person()` gelesen wird / Then `woher.erster` ist ihre eigene älteste Nachricht dort; ohne jede Nachricht ist `erster` leer, auch wenn es gemeinsame Termine gibt.
- **AC-3:** Given eine Person ohne geltenden Woher-Text / When Claude `woher_schreiben` mit Text und einer sichtbaren Nachricht als Beleg aufruft / Then gilt der Text sofort mit Herkunft `claude` und Beleg; ohne Beleg oder mit unsichtbarer Nachricht lehnt der Dienst ab wie bei jeder Einordnung.
- **AC-4:** Given ein geltender Woher-Text von Claude oder vom Betreiber / When Claude `woher_schreiben` erneut aufruft / Then lehnt der Dienst mit `schon_da` ab und der vorhandene Text bleibt unverändert.
- **AC-5:** Given der Betreiber hat Claudes Text mit „Stimmt nicht“ verworfen / When Claude denselben Beleg erneut nennt / Then lehnt der Dienst mit `verworfen_bekannt` ab; mit einer anderen Nachricht als Beleg nimmt er den Text an.
- **AC-6:** Given ein geltender Text von Claude / When der Betreiber über `POST /api/personen/{id}/woher` einen eigenen Text speichert / Then gilt sein Text mit Herkunft `ich`, Claudes Text steht als `ersetzt` im Verlauf; speichert er leer, ist das Feld wieder frei und Claude darf schreiben.
- **AC-7:** Given 20 Personen ohne Woher-Text, darunter zwei mit erstem Kontakt in den letzten 7 Tagen / When Claude `offenes_lesen` mit `wer="ohne_woher"` liest / Then kommen höchstens 15 Personen, die zwei neuen zuerst, danach nach letztem Kontakt; ausgenommene Personen und Personen mit Text fehlen.
- **AC-8:** Given die Morgen-Sitzung startet / When ihre Werkzeugliste und Anweisung gebaut werden / Then enthalten sie `woher_schreiben` und die Vorgabe, je Lauf höchstens 15 Personen aus `ohne_woher` zu bearbeiten.
- **AC-9:** Given die Seite einer Person in der Web-App / When ein Text von Claude, ein eigener Text oder keiner vorliegt / Then zeigt der Abschnitt die Zeile „Erster Kontakt: {datum} per {kanal}, {name} hat zuerst geschrieben.“ (bzw. „du hast zuerst geschrieben.“) und darunter Karte „von Claude“ mit „Nachricht · {datum}“, „Stimmt nicht“, „Ändern“ bzw. „von dir“ mit „Ändern“ bzw. den Leer-Hinweis mit „Selbst schreiben“; Bearbeiten zeigt Textfeld, Hinweis, „Speichern“, „Abbrechen“.

## Was darf sich nicht ändern

- Der Dienst ruft kein Sprachmodell auf (ADR 0001); nur lesen an den Quellen.
- Vorhandene Einordnungsarten, `kontakt` in `person()` und bestehende Konnektor-Werkzeuge verhalten sich wie bisher.
- Was der Betreiber selbst schreibt, ändert Claude nie.

## Test Plan

- [ ] Speicher-Tests für Nulllinie (AC-1, AC-2), Schreiben und Sperren (AC-3 bis AC-6), Auswahl (AC-7)
- [ ] Konnektor- und Morgen-Tests (AC-3, AC-8), Web-Schnittstelle (AC-6)
- [ ] Oberflächentest der Personen-Seite in allen drei Zuständen (AC-9), Textkatalog de/en vollständig

## Definition of Done

- Alle AC durch Tests belegt, gesamte Testsuite grün, CI grün.
- Personen-Seite im Browser mit erfundenen Daten in allen drei Zuständen durchgespielt (Nachweis im Issue).
- Doku aktualisiert, Entscheidungen in `docs/offene-entscheidungen.md`, Issue #69 nach Auslieferung geschlossen.
