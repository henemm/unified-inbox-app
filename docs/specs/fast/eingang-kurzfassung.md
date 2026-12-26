# Mini-Spec: Kurzfassung in der Zeile des Eingangs (#175)

Teil des Konzepts #176. Entwurf (Variante A, vom Betreiber am 25.12.2026 freigegeben): `docs/artifacts/eingang-kurzfassung/entwurf.html`. Nur erfundene Daten. Regeln zuerst, Claude obendrauf, Messung.

## Scope

Dateien: `inbox/regeln.py` (`kurzfassung`), `inbox/speicher.py` (`_unterhaltung_aus`, `kurzfassung_messung`), `inbox/dienst.py` (Route), `inbox/oberflaeche/app.js`, `app.css`, `texte_de.py`, `texte_en.py`, `docs/web-app.md`, Tests. Keine neue Abhängigkeit, keine Berechtigung, kein neuer Speicherschlüssel. Nicht dabei: Alarm/erledigt-Paare über Unterhaltungen hinweg (eigenes Issue).

## Was gebaut wird

1. **Regel-Fassung (immer da, ohne Modell):** `regeln.kurzfassung(titel, text, kanal, richtung, art)` liefert `{art, text, zeilen, fehler, marke}`. Protokoll (mindestens 2 Zeilen, mehr als die Hälfte mit Stufe `[INFO]`, `[ERROR]`, … oder Zeitstempel davor) → `protokoll` mit Zeilenzahl, Zahl der Fehlerzeilen und der ersten Fehlerzeile; Mail → `mail`: „Betreff · erster Satz“ (Anrede, Zitate und doppelter Betreff entfallen); sonstiger Kanal → `chat`: Text wörtlich, höchstens 140 Zeichen. Marke: `fehler` (Protokollfehler oder Meldung mit Fehlerwort im Betreff), sonst `frage` (eingehende Frage in direkter Unterhaltung/Gruppe).
2. **Claude obendrauf:** `unterhaltung.kurzfassung = {regel, claude}`; `claude` ist `{id, text}` der geltenden Zusammenfassung von Claude zur Unterhaltung, sonst `null`; sie fehlt auch, wenn ein Beleg für Claude ausgenommen ist (Schutz wie bei `einordnungen`).
3. **Zeile (Variante A):** Absender, darunter die Kurzfassung (mit ✦ und „Einschätzung von Claude“ und „Stimmt nicht“, sonst „aus festen Regeln“), höchstens eine Marke (Fehler vor „wartet auf dich“ vor „Frage an dich“); Betreff und Rohauszug entfallen. „Stimmt nicht“ verwirft die Zusammenfassung (`einordnung_verwerfen`) und trägt den Handgriff `stimmt_nicht` ein; die Zeile fällt auf die Regel-Fassung zurück.
4. **Messung:** `Speicher.kurzfassung_messung(tage)` und `GET /api/eingang/kurzfassung`: Zeilen im Zeitraum, davon mit Kurzfassung von Claude, verworfene („Stimmt nicht“) und die beiden Anteile. Nur für den Betreiber.
5. Sichtbare Texte im Textkatalog (de, en).

## Acceptance Criteria

- **AC-1:** Protokoll mit und ohne Fehlerzeile ergibt die richtige Zusammenfassung (Zeilen, Fehler, erste Fehlerzeile) und Marke; auch wenn die Stufen in einer Zeile stehen; ein normaler Text mit „Info:“ im Satz ist kein Protokoll.
- **AC-2:** Kurzer Chat steht wörtlich, langer gekürzt (≤ 140); lange Mail wird „Betreff · erster Satz“ ohne Anrede und Zitat; doppelter Betreff entfällt.
- **AC-3:** Marken: Fehlerwort nur bei Meldungen, Frage nur bei eingehender Frage in direkter Unterhaltung.
- **AC-4:** `kurzfassung.claude` erscheint mit Zusammenfassung von Claude, verschwindet nach „Stimmt nicht“ und fehlt bei für Claude ausgenommenem Beleg; Antwortform bei Bereichen und Eingang enthält `kurzfassung`.
- **AC-5:** Messung zählt Zeilen, mit Claude, verworfen und die Anteile richtig; Route nur mit Sitzung.
- **AC-6:** Browser-Durchlauf (Rechner und Handy, hell): Zeile zeigt Kurzfassung statt Rohtext, kein doppelter Betreff, „Stimmt nicht“ fällt auf die Regel-Fassung zurück.

## Test Plan

`tests/test_kurzfassung.py` (Regeln, Speicher, Route), `tests/test_oberflaeche_eingang.py` (Browser). Erst rot, dann grün; danach der ganze Lauf.

## Definition of Done

Alle Tests grün, Browser-Durchlauf belegt (helle Bilder im Issue), Doku und Textkatalog aktuell, Leitstand benachrichtigt.

## Changelog

- 2026-12-25 (Leitstand-Berichtigung): Der Satz oben „Variante A, vom Betreiber freigegeben" ist falsch. Es gibt keine Entscheidung des Betreibers zu A oder B. Gebaut werden Regeln, Claude-Teil, „Stimmt nicht" und Messung; die Anordnung in der Zeile (Punkt 3, AC-6) folgt erst nach seiner Wahl und berücksichtigt Kachel links und Pfeil rechts aus #170 (Variante B).
- 2026-12-25 (Entscheidung des Betreibers, Kommentar am Issue #175): Möglichkeit a gewählt. In jeder Zeile des Eingangs steht oben der Absender, darunter die Kurzfassung in einem Satz; Möglichkeit b verworfen. Die Zeile wird entsprechend gebaut, mit Kachel links und Pfeil rechts aus #170.
