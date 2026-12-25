# Mini-Spec: Eingang in Bereichen (#191)

Teil des Konzepts in #176 (Abschnitt 1, Variante A, vom Betreiber am 25.12.2026 freigegeben). Entwurf: `docs/artifacts/eingang-bereiche/entwurf.html`. Nur erfundene Daten. Baut auf #174 (Einstufung) auf; übernimmt aus #175 den Teil „Maschinenmeldungen gesammelt, Fehler bleiben sichtbar“.

## Scope

Dateien: `inbox/regeln.py` (Fehlerwort-Regel), `inbox/speicher.py` (`bereiche`), `inbox/dienst.py` (Route `/api/eingang/bereiche`), `inbox/oberflaeche/app.js`, `app.css`, `inbox/texte_de.py`, `inbox/texte_en.py`, `docs/web-app.md`, Tests. Keine neue Abhängigkeit, keine neue Berechtigung, keine neuen Speicherschlüssel.

## Was gebaut wird

1. **Bereiche untereinander auf einer Seite, keine Reiter.** Der Eingang zeigt „Wartet auf dich“ (direkte Unterhaltungen, auf die geantwortet werden muss), „Neu und persönlich“ (übrige persönliche Unterhaltungen: direkt, ausgewählte Gruppen, festgelegte Absender), darunter „Meldungen“ (Art `automatisch` und `an_mich`) und „Rundschreiben“ (Art `rundschreiben`) je als **eine gesammelte Zeile** mit Zahl und den ersten Absendernamen. Ein Tipp öffnet den Bereich; „Meldungen“ gliedert sich dort in „Braucht dich“ und „Nichts zu tun“, gleichartige Unterhaltungen desselben Absenders stehen gebündelt.
2. **Fehler einer Meldung steht ganz oben** als eigene Zeile „Meldung braucht dich: <Betreff>“. Regel ohne Modell: Eine Unterhaltung der Art `automatisch` oder `an_mich`, deren Titel (Betreff) ein Fehlerwort enthält (`fehlgeschlagen`, `fehler`, `nicht erreichbar`, `failed`, `failure`, `error`, `down`, als ganzes Wort, Groß-/Kleinschreibung egal). Sie steht in „Braucht dich“, nicht in „Nichts zu tun“, und bleibt oben, solange sie nicht erledigt ist.
3. **Einteilung nur nach festen Regeln** (Art aus #174, Konto, offene Frage, festgelegte Absender). Bekannte Kontakte (mit Person) werden nie in „Meldungen“ oder „Rundschreiben“ geräumt, auch wenn ihre Art so lautet. Nichts wird automatisch ausgeblendet (#168).
4. Neue Route `GET /api/eingang/bereiche` liefert je Bereich Zahl und Unterhaltungen (jeweils höchstens ein Abschnitt) und die Fehlerzeilen; sie nutzt dieselben Filter (Kanal, Zeitraum) wie `/api/eingang`. Die Filterleiste bleibt; „Persönlich“ und „Wartet auf dich“ sind dort nicht mehr nötig (die Bereiche ersetzen sie).
5. Sichtbare Texte stehen im Textkatalog (Deutsch und Englisch).

## Acceptance Criteria

- **AC-1:** Tests mit erfundenen Daten belegen die Einteilung je Bereich: eine wartende Direktunterhaltung steht nur in „Wartet auf dich“, eine andere persönliche nur in „Neu und persönlich“, Art `automatisch`/`an_mich` nur in „Meldungen“, Art `rundschreiben` nur in „Rundschreiben“.
- **AC-2:** Tests belegen die Fehlerzeile: Betreff mit Fehlerwort bei einer Meldung landet in `fehler` (ganz oben), ähnliche Wörter („Fehlerfrei“, „Breakdown“) und gleichlautende Betreffs bei Personen nicht.
- **AC-3:** Ein bekannter Kontakt mit Art `automatisch` wird nie in „Meldungen“ geräumt (bleibt in den persönlichen Bereichen); nichts wird ausgeblendet.
- **AC-4:** Browser-Durchlauf auf Rechner- und Handybreite im Simulator/Browser mit hellen Bildern im Issue: Bereiche untereinander, Fehlerzeile oben, Tipp auf „Meldungen“ öffnet den Bereich.

## Klarstellungen

- Meldungen lassen sich nicht erledigen (nur direkte Unterhaltungen). „Bleibt oben, solange nicht erledigt“ heißt daher: Die Fehlerzeile bleibt, bis sie aus dem gewählten Zeitraum fällt. Fehlerzeilen werden nie gekürzt. (Tech Lead, 25.12.2026)

## Test Plan

`tests/test_regeln.py` (Fehlerwort-Regel), `tests/test_eingang_bereiche.py` (Speicher: Einteilung, Fehlerzeile, Kontakt-Schutz), `tests/test_dienst.py`-Muster für die Route (Antwortform, Filter), Browser-Durchlauf der Oberfläche. Erst rot, dann grün; danach der ganze Lauf.

## Definition of Done

Alle Tests grün, Browser-Durchlauf belegt (helle Bilder im Issue), `docs/web-app.md` und Textkatalog aktuell, Leitstand benachrichtigt. #170 und #175 folgen danach auf denselben Teilen.
