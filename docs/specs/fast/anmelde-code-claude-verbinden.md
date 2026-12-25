# Mini-Spec: Weg zum Code beim Anmelden, Anleitung „Claude verbinden“ in Setup (#100)

Teil von #80, Gestaltung Richtung A aus #62 (Seiten „Anmelden“, „Erstes Gerät einrichten“, Abschnitt „Zugänge von
Claude“ in Setup, Bild `docs/artifacts/design/png/ra-anmelden.png`, `ra-erstes.png`, `ra-einstellungen.png`).
Keine neue Gestaltung nötig: alles ist dort gezeichnet. Nur erfundene Daten in Tests.

## Scope

Dateien: `inbox/dienst.py` (ein Feld mehr in der Antwort), `inbox/oberflaeche/app.js`, `inbox/oberflaeche/app.css`, `inbox/texte_de.py`, `inbox/texte_en.py`,
Tests `tests/test_oberflaeche_anmelden_code.py` (neu), Doku `docs/web-app.md`. Keine neuen Abhängigkeiten, keine neuen
Berechtigungen, an der Schnittstelle nur ein zusätzliches Feld `adresse`, keine Änderung an Speicherschlüsseln. Nicht dabei: Hinweise „Code falsch“ und
„eingerichtet“ auf „Erstes Gerät“ (eigene Aufgaben), Bestätigungsseite der Claude-App.

## Was gebaut wird

1. **Anmelden:** Unter dem Satz „Neues Gerät? …“ steht ein Link „Ich habe einen Code“ (echter Link auf
   `#/erstes-geraet`, Tippfläche ≥ 44 px).
2. **Erstes Gerät einrichten:** Der Satz nennt beide Wege zum Code: „Gib den Code ein. Du bekommst ihn vom Server oder
   von einem Gerät, auf dem du schon angemeldet bist (Setup › Angemeldete Geräte › Gerät hinzufügen).“
3. **Setup, „Zugänge von Claude“:** Der Abschnitt steht immer da (auch ohne Zugang, sonst käme man nie zum ersten
   Zugang) und enthält unter den Zugängen die Schaltfläche „Claude verbinden“ (Link-Optik). Ein Tipp klappt darunter die
   Anleitung „Claude verbinden · 5 Schritte“ auf, ein zweiter zu. Schritte: (1) In Claude: Einstellungen › Konnektoren ›
   Eigenen Konnektor hinzufügen. (2) Diese Adresse eintragen: `<Adresse>/mcp` mit Knopf „Kopieren“. (3) „Verbinden“
   tippen. (4) Diese App öffnet sich: mit Passkey bestätigen. (5) Zurück in Claude: fertig. Der Zugang steht dann hier
   unter „Zugänge von Claude“.
4. **Adresse:** kommt aus den Einstellungen der Instanz (`INBOX_ADRESSE`): `GET /api/zugaenge` liefert sie als Feld
   `adresse` mit (leer, wenn nicht eingestellt); die Anleitung hängt `/mcp` an. Ist sie leer, zeigt Schritt 2 statt
   der Adresse den Satz „Die Adresse dieser Instanz ist noch nicht eingestellt.“ ohne Kopieren-Knopf. Im Repo steht
   keine Adresse.
5. **Kopieren:** „Kopieren“ legt die Adresse in die Zwischenablage; danach steht darunter die Zeile „Kopiert.“
   (`role="status"`, Häkchen). Misslingt es, erscheint der allgemeine Fehlertext und die Adresse bleibt markierbar.
6. **Texte** stehen im Katalog (Deutsch und Englisch), nie im Code.

## Acceptance Criteria

- **AC-1:** Auf „Anmelden“ führt der Link „Ich habe einen Code“ per Tipp zur Seite „Erstes Gerät einrichten“; der Link
  ist per Tastatur erreichbar und mindestens 44 px hoch.
- **AC-2:** Auf „Erstes Gerät einrichten“ steht der Satz mit beiden Wegen zum Code (Server und angemeldetes Gerät,
  Setup › Angemeldete Geräte › Gerät hinzufügen) in Deutsch und Englisch aus dem Textkatalog.
- **AC-3:** In Setup zeigt „Zugänge von Claude“ immer die Schaltfläche „Claude verbinden“, auch wenn es noch keinen
  Zugang gibt; die Anleitung ist zunächst zu (`aria-expanded="false"`) und öffnet und schließt per Tipp.
- **AC-4:** Die aufgeklappte Anleitung hat die fünf Schritte in der freigegebenen Reihenfolge; Schritt 2 zeigt die
  eingestellte Adresse der Instanz (vom Dienst geliefert) mit `/mcp` am Ende, ohne dass eine Adresse im Repo (Quelltext, Katalog) steht.
- **AC-5:** „Kopieren“ legt genau diese Adresse in die Zwischenablage und zeigt danach „Kopiert.“; misslingt das Kopieren,
  erscheint der allgemeine Fehlertext statt „Kopiert.“.
- **AC-6:** Alle neuen sichtbaren Texte stehen im Katalog auf Deutsch und Englisch (Test der Kataloge gleich
  vollständig), Seiten ohne Verstöße der Barrierefreiheitsprüfung (axe) und ohne waagerechtes Scrollen bei 390 px.
- **AC-7:** Beide Wege sind in den drei Browsern (Chromium, Firefox, WebKit) durchgespielt.

## Alternative

Anleitung als eigene Seite statt aufklappbar: verworfen, weil die Zeichnung (#62) das Aufklappen unter dem Link zeigt
und die Adresse dort bei den Zugängen bleibt, wo man sie braucht.

## Test Plan

Neue Browser-Tests in `tests/test_oberflaeche_anmelden_code.py` (zuerst rot), je Chromium, Firefox und WebKit, mit
erfundenen Daten: Link auf „Anmelden“ führt zu „Erstes Gerät“ (AC-1); Satz auf „Erstes Gerät“ in beiden Sprachen (AC-2);
Setup ohne und mit Zugang zeigt „Claude verbinden“, auf- und zuklappen (AC-3); fünf Schritte und Adresse mit `/mcp`
(AC-4, auch ohne eingestellte Adresse: Satz statt Adresse, kein Kopieren-Knopf; `/api/zugaenge` liefert `adresse`); Kopieren mit freigegebener Zwischenablage zeigt „Kopiert.“, ohne Freigabe den Fehlertext (AC-5); Katalog
vollständig, axe, 390 px ohne Querscroll (AC-6). Danach Lauf der bestehenden Oberflächen-Tests (Setup, Anmelden).

## Definition of Done

Build und alle Tests grün, Tests der drei Browser grün (AC-7), Doku `docs/web-app.md` angepasst, App im Simulator-Ersatz
(echter Browser gegen laufenden Dienst) als Nutzer durchgespielt, Issue #100 aktualisiert, Hauptstand vor dem PR geholt.
