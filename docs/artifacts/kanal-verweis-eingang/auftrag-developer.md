# Auftrag Developer (#170)

Worktree: /Users/hem/Developer/unified-inbox-app/.claude/worktrees/glistening-hugging-blossom (nur dort arbeiten). Implementiere Issue #170 gemäß freigegebener Spec docs/specs/fast/kanal-verweis-eingang.md (Variante B; Entwurf docs/artifacts/kanal-verweis/entwurf.html und .png für die Gestaltung).

Vorgehen TDD: ZUERST Tests schreiben und rot laufen lassen (test_mail.py AC-1, test_eingang.py AC-2/AC-8, test_oberflaeche_eingang.py und test_oberflaeche_heute.py AC-3 bis AC-7 und AC-9; Muster dieser Dateien fortführen, nur erfundene Daten), roten Beleg nach docs/artifacts/kanal-verweis-eingang/red-targeted.txt. Dann Code:
- inbox/mail.py: adresse = message://%3C<id>%3E (id prozentkodiert, ohne spitze Klammern)
- inbox/speicher.py: letzte.adresse
- inbox/oberflaeche/app.js: gemeinsame Funktion für zeile() (ca. Z.152) und Heute-Zeile (ca. Z.1429); originalAdresse() filtert Schemata; Pfeil als eigener a-Link neben dem Zeilenlink, kein verschachtelter Link
- app.css: Kachel, Pfeil mindestens 44x44px, Kanalwort mindestens 11px, Kontrast mindestens 4,5:1, hell und dunkel
- inbox/texte_de.py und texte_en.py: web.eingang.original = "Im Original öffnen" / "Open in original"; web.eingang.konto = "Konto {name}" / "Account {name}"
- Doku docs/web-app.md und docs/umsetzung.md; sie nennt #212 für die übrigen Kanäle und Gmail im Browser
- Service-Worker-Version in inbox/seiten.py erhöhen, falls das Projekt das bei geänderten Oberflächen-Dateien so macht (Praxis prüfen)

Vor Änderung gemeinsamer Dateien git fetch origin main und prüfen, ob #193 oder #175 dieselben Stellen ändern. Funktionen höchstens 50 Zeilen, kein Drive-by-Refactoring. Gezielte Tests (-q) nach docs/artifacts/kanal-verweis-eingang/green-targeted.txt; danach auch die bestehenden Eingang-, Heute-, Unterhaltungs-, Mail- und Textkatalog-Tests. Nicht committen, nicht pushen. Report: Dateien, Tests, ACs, Auffälligkeiten.
