---
entity_id: imessage-dienst
type: feature
created: 2026-12-24
updated: 2026-12-24
status: entwurf
workflow: imessage-dienst
version: "1.0"
tags: [imessage, imac, launchd, app-huelle, anleitung]
---

# iMessage: Hintergrunddienst und Anleitung (Issue #49, Paket 10d, Teil von Epic #11)

## Approval

- [ ] Approved

## Purpose

Das iMessage-Programm (10c) soll auf dem iMac von selbst beim Anmelden starten und dauerhaft laufen. Dafür gibt es ein Einrichtungsprogramm, das eine eigene kleine App-Hülle, die Einstellungsdatei und den Startauftrag (launchd) anlegt. Die Hülle ist die Stelle, der der Betreiber einmal den Festplattenvollzugriff gibt. Dazu kommt eine Anleitung in einfacher Sprache in `docs/betrieb.md`. Die Einrichtung am echten iMac macht Claude zusammen mit dem Betreiber, der den Zugriff in den Systemeinstellungen selbst einschaltet.

## Source

- **Neu:** `imac/einrichten.py` (nur Standardbibliothek), `tests/test_imessage_einrichten.py`.
- **Geändert:** `docs/betrieb.md` (Abschnitt „iMac zu Hause“ und Einrichtungsschritt 4), `docs/umsetzung.md`.
- **Gelesen, nicht geändert:** `imac/imessage_schieber.py` (Umgebung: `INBOX_ANNAHME_URL`, `INBOX_ANNAHME_SCHLUESSEL`, `IMESSAGE_DB`).

## Festlegungen

| Thema | Festlegung |
|---|---|
| Aufruf | `python3 -m imac.einrichten installieren \| entfernen \| status`, mit `--ziel <Ordner>` (Standard: Home-Ordner) zum Testen. |
| App-Hülle | `~/Applications/Unified Inbox iMessage.app` mit `Info.plist` (Kennung `de.unified-inbox.imessage`, ohne Dock-Symbol) und Startskript `Contents/MacOS/imessage`, das das Programm mit dem Python des Repos ausführt. |
| Einstellungen | Datei `~/.config/unified-inbox/imessage.konfig` mit Adresse und Schlüssel, Rechte nur für den Besitzer (0600). Der Schlüssel wird abgefragt oder aus der Umgebung gelesen, nie als Argument übergeben und nie ausgegeben. |
| Startauftrag | `~/Library/LaunchAgents/de.unified-inbox.imessage.plist`: startet die Hülle beim Anmelden, hält sie am Leben (`KeepAlive`), Protokoll in `~/Library/Logs/unified-inbox-imessage.log`. |
| Laden | `launchctl bootstrap gui/<uid>` bzw. `bootout`; im Test ersetzt durch eine Attrappe. |
| Wiederholbar | Zweimal installieren ändert nichts Falsches; entfernen löscht nur, was dieses Programm angelegt hat. |

## Scope

- Dateien erzeugen, Rechte setzen, Startauftrag laden und entladen, Zustand anzeigen (Hülle da, Auftrag geladen, Protokoll jung).
- Nicht: Senden, Änderungen an der Annahme, Einschalten des Festplattenvollzugriffs (das tut der Betreiber in den Systemeinstellungen).

## Sicherheit

- Schlüssel nur in der Einstellungsdatei mit 0600, nie im Startauftrag, nie im Protokoll, nie in der Ausgabe.
- Das Programm bleibt nur lesend an `chat.db`; der Startauftrag gibt ihm keine weiteren Rechte.
- Adressen und Schlüssel der Instanz kommen nur zur Laufzeit, nichts davon steht im Repo.

## Acceptance Criteria

- **AC-1:** GIVEN ein leerer Zielordner / WHEN `installieren` mit Adresse und Schlüssel läuft / THEN existieren App-Hülle (mit gültiger `Info.plist` und ausführbarem Startskript), Einstellungsdatei und Startauftrag, und die Attrappe von `launchctl` wurde mit `bootstrap` für den Auftrag gerufen.
- **AC-2:** GIVEN die Einstellungsdatei wurde angelegt / WHEN ihre Rechte gelesen werden / THEN sind sie genau 0600, und der Schlüssel steht weder im Startauftrag noch im Startskript noch in der Ausgabe des Programms.
- **AC-3:** GIVEN der Startauftrag / WHEN er als plist gelesen wird / THEN startet er das Startskript der Hülle mit `RunAtLoad` und `KeepAlive`, hat die richtige Kennung und schreibt in die Protokolldatei.
- **AC-4:** GIVEN bereits installiert / WHEN `installieren` erneut läuft / THEN ist das Ergebnis dasselbe, der alte Auftrag wird vorher entladen, und es entstehen keine zusätzlichen Dateien.
- **AC-5:** GIVEN installiert / WHEN `entfernen` läuft / THEN sind Hülle und Startauftrag weg und der Auftrag entladen; die Einstellungsdatei bleibt, wenn nicht `--alles` gegeben ist, und fremde Dateien im Ordner bleiben unberührt.
- **AC-6:** GIVEN Adresse oder Schlüssel fehlen / WHEN `installieren` läuft / THEN endet es mit klarer Meldung, ohne etwas anzulegen.
- **AC-7:** GIVEN installiert / WHEN `status` läuft / THEN zeigt es Hülle, Einstellungen, Auftrag geladen ja oder nein und das Alter der letzten Protokollzeile, ohne Schlüssel oder Adresse auszugeben.
- **AC-8:** GIVEN `docs/betrieb.md` / WHEN man den Abschnitt iMac liest / THEN steht dort die Anleitung in einfacher Sprache: Einrichten, Festplattenvollzugriff für die Hülle einschalten, prüfen, wieder entfernen.

## Test Plan

- Unit-Tests gegen einen temporären Ordner, `launchctl` als Attrappe (Aufrufliste prüfen), `plistlib` zum Lesen.
- Schlüssel-Test: bekannter erfundener Schlüssel, danach alle erzeugten Dateien (außer der Einstellungsdatei) und die Ausgabe nach ihm durchsuchen.
- Lauf auf dem echten iMac gemeinsam mit dem Betreiber.

## Definition of Done

Tests grün, Gesamtlauf grün, Anleitung geschrieben, `docs/umsetzung.md` aktualisiert, Einrichtung am iMac belegt (Auftrag läuft, Server meldet das Konto als „läuft“) oder als offen mit Grund im Issue vermerkt.
