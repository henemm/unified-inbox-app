# Auftrag für den Entwickler-Teilagenten (#121, Workflow antworten-5-web-stil-ausgang)

Arbeitsordner: /Users/hem/Developer/unified-inbox-app/.claude/worktrees/snazzy-splashing-sutton (Git-Worktree; nie in den Hauptordner wechseln).
Lies zuerst CLAUDE.md, die Spec docs/specs/fast/antworten-web-stil-setup.md und das Briefing docs/briefings/antworten-5-web-stil-ausgang.md.

## Schritt 1 (ROT)

Schreibe tests/test_oberflaeche_stil.py (Browser-Test nach dem Muster von tests/test_oberflaeche_person_seite.py bzw. tests/test_oberflaeche_eintraege.py, erfundene Daten aus tests/beispiel.py) für AC-1 bis AC-8. Gezielter Lauf; er muss aus fachlichem Grund rot sein. Ausgabe nach docs/artifacts/antworten-5-web-stil-ausgang/red-targeted.txt. Danach STOPP und melde, damit der Orchestrator die RED-Artefakte registriert (der Hook tdd_enforcement blockt sonst App-Code-Edits). Workflow-Befehle selbst nur lesend.

## Schritt 2 (GRÜN, nach Fortsetzung per SendMessage)

Implementiere in inbox/oberflaeche/app.js, app.css, inbox/texte_de.py, inbox/texte_en.py (Schlüssel web.stil.*, alle Texte wörtlich aus der Spec, Deutsch mit korrekten Umlauten). Vorbilder: personNotiz, schalter, rueckfrage in app.js. Stil-Dienstseite aus #118 (GET/POST /api/personen/{id}/stil…, inbox/stil.py) bleibt unverändert; prüfe dort die Form der Antworten. Kein Dienst- oder Schemawechsel. docs/web-app.md und docs/umsetzung.md knapp aktualisieren. Gezielter Lauf grün nach docs/artifacts/antworten-5-web-stil-ausgang/green-targeted.txt, dazu die betroffenen bestehenden Tests (test_oberflaeche*.py, Katalog-Tests).

## Grenzen

Nicht committen, nicht pushen. Höchstens ca. 250 Zeilen App-Code, Funktionen höchstens 50 Zeilen, kein Drive-by-Refactoring, nur erfundene Daten.

## Report

Geänderte Dateien, Testergebnisse mit Zahlen, Auffälligkeiten.
