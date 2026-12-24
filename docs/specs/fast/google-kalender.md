---
entity_id: google-kalender
type: feature
created: 2026-12-24
updated: 2026-12-24
status: entwurf
workflow: google-kalender
version: "1.0"
tags: [kalender, google, oauth, abruf]
---

# Mini-Spec: Dienstlicher Google-Kalender über die Schnittstelle (Issue #106)

## Purpose

Der dienstliche Kalender liefert über die Privatadresse keine fremden Teilnehmer. Ein dritter Weg im Kalender-Abruf,
Art `google`, liest den Hauptkalender über Googles Kalender-Schnittstelle (Calendar API v3) mit einer einmaligen
Anmeldung (OAuth, nur lesend, Bereich `calendar.events.readonly`). Jeder Termin wird in denselben iCalendar-Text
umgesetzt, den der Abo-Weg liefert, und durch `kalender.termine_lesen` geschickt: gleiche Kennung, gleiche Folge, gleiche
Säuberung, keine Doppelten beim Wechsel von `abo` auf `google` unter demselben Kurznamen.

## Source

- **Neu:** `inbox/google_kalender.py` (Abruf über die Schnittstelle und die einmalige Anmeldehilfe),
  `tests/test_google_kalender.py`.
- **Geändert:** `inbox/einstellungen.py` (Art `google`, drei neue Angaben), `inbox/abruf_kalender.py` (Verzweigung),
  `inbox/texte_de.py`, `inbox/texte_en.py` (Rückkehrseite der Anmeldung, Fehlertext), `betrieb/einstellungen.beispiel`,
  `docs/betrieb.md`, `docs/umsetzung.md`.

## Scope

5 App-Dateien (zwei Textkataloge mit je wenigen Zeilen), geschätzt rund 220 Zeilen App-Code, dazu Tests und Doku.
Anmeldehilfe und Abruf liegen bewusst in einem Modul, damit alles zur Google-Schnittstelle an einer Stelle steht.

## Festlegungen

| Thema | Festlegung |
|---|---|
| Abruf | `GET https://www.googleapis.com/calendar/v3/calendars/primary/events` mit `singleEvents=true`, `eventTypes` = `default`, `fromGmail`, `outOfOffice`, `focusTime` (ohne Arbeitsort und Geburtstage, die ohne Angabe sonst mitkämen), `timeMin`/`timeMax` (Zeitraum wie bisher), `maxResults=2500`, Seiten über `pageToken` (höchstens 50 Seiten, sonst Störung `antwort`). |
| Umsetzung | Je Ereignis ein VEVENT: `UID` = `iCalUID`; `RECURRENCE-ID` aus `originalStartTime`, wenn `recurringEventId` gesetzt ist; `DTSTART`/`DTEND` in UTC oder `VALUE=DATE`; `SUMMARY`, `LOCATION` nach RFC 5545 maskiert; `ORGANIZER` und `ATTENDEE` mit `CN`, bei `resource` mit `CUTYPE=RESOURCE`; `SEQUENCE`. Steuerzeichen und Zeilenumbrüche aus Feldern können keine eigene Zeile erzeugen. Ereignisse ohne `iCalUID` oder Beginn zählen als übergangen. |
| Abgesagte | Google liefert entfernte Termine und entfernte Einzeltermine einer Serie in dieser Abfrage nicht; sie verschwinden wie beim Abo-Weg durch den Abgleich. |
| Anmeldung beim Abruf | Bei jedem Durchgang einmal `POST https://oauth2.googleapis.com/token` mit dem Erneuerungsschlüssel; das Zugangszeichen lebt nur im Arbeitsspeicher dieses Durchgangs. Token-Adresse: Fehler `invalid_grant`, `invalid_client`, `unauthorized_client`, `access_denied`, `admin_policy_enforced` (400/401) → `anmeldung`; 429 → `pause`; 5xx und alles Übrige → `antwort`. Kalender-Adresse: 401 → `anmeldung`; 403 mit Grund `rateLimitExceeded`, `userRateLimitExceeded` oder `quotaExceeded` → `pause`, jede übrige 403 → `anmeldung`; 404 → `kalender`; 429 → `pause`; sonst `antwort`. Netz → `verbindung`. |
| Nur lesend | An den Kalender geht nur GET. Das einzige POST geht an die Token-Adresse. Keine Weiterleitung wird befolgt, die den Anbieter verlässt (`googleapis.com`). Token-Adresse ist eine Modulkonstante, in Tests ersetzbar. |
| Einstellungen | `INBOX_KALENDER_<NAME>_ART=google`, neu `…_CLIENT_ID`, `…_CLIENT_GEHEIMNIS`, `…_ERNEUERUNG` (alle Pflicht bei `google`); `…_ADRESSE` optional, Vorgabe die Adresse oben; `BENUTZER`, `PASSWORT`, `TITEL` entfallen. Geheimnis und Erneuerungsschlüssel stehen nicht in `repr`; Fehler nennen nur den Kurznamen. |
| Einmalige Anmeldung | `python3 -m inbox.google_kalender --client <heruntergeladene Datei> --ziel <Datei> --kurzname <name>` auf dem Rechner mit dem Browser des Betreibers; Claude startet das Programm selbst im Hintergrund und legt die heruntergeladene Datei dorthin, der Betreiber tippt nie einen Befehl, er öffnet nur die angezeigte Anmeldeseite im Browser und erlaubt das Lesen. Lauscht nur auf `127.0.0.1` (fester Port), Startseite leitet zu Google (Bereich `calendar.events.readonly`, `access_type=offline`, `prompt=consent`, `state`, PKCE S256). Nach der Rückkehr: `state` prüfen, Code tauschen, die drei Einstellungszeilen in die Zieldatei mit Rechten 0600 schreiben, nie ausgeben, Rückkehrseite aus dem Textkatalog zeigen, beenden. Falscher `state`, Fehler von Google oder fehlender Erneuerungsschlüssel → Fehlerseite, keine Datei. |
| Anwendung bei Google | Nutzertyp „persönlich“, angelegt vom dienstlichen Konto selbst (nur dieses Konto kann sich dann anmelden; kein Ablauf nach 7 Tagen, keine Prüfung; Belege in #106), Anwendungstyp „Desktop-App“, Calendar API im Projekt aktiviert. Ersatzwege in dieser Reihenfolge: „intern“, danach „extern“ veröffentlicht ohne Prüfung, nur mit Beleg. |

## Acceptance Criteria

- **AC-1:** Given ein nachgestellter Google-Dienst mit erfundenen Terminen, darunter einer mit drei Teilnehmern, den der Betreiber selbst angelegt hat / When ein Durchgang mit Art `google` läuft / Then stehen die Termine im Speicher, der Termin nennt Veranstalter und Teilnehmer mit Namen und Adresse, Räume fehlen.
- **AC-2:** Given derselbe Termin einmal als Abo-Text und einmal als Antwort der Schnittstelle, auch ein Einzeltermin einer Serie und ein ganztägiger / When beide gelesen werden / Then sind Kennung, Folge, Beginn, Ende und Ganztags gleich, sodass ein Wechsel von `abo` auf `google` unter demselben Kurznamen nichts doppelt anlegt.
- **AC-3:** Given eine Antwort über zwei Seiten / When ein Durchgang läuft / Then werden beide Seiten gelesen und ein zweiter Durchgang ändert nichts; was an der Quelle fehlt, verschwindet im Zeitraum.
- **AC-4:** Given ein entzogener Erneuerungsschlüssel (`invalid_grant`, `invalid_client`), 401 oder eine 403 ohne Kontingent-Grund beim Abruf / When ein Durchgang läuft / Then ist das Konto `gestoert` mit Grund `anmeldung` und kein Termin wird gelöscht; 403 mit `rateLimitExceeded`, `userRateLimitExceeded` oder `quotaExceeded` und 429 (Kalender wie Token-Adresse) ergeben `pause`, 5xx an der Token-Adresse und eine kaputte Antwort `antwort`.
- **AC-5:** Given ein Titel mit Zeilenumbruch und `ATTENDEE:`-Text darin / When er umgesetzt wird / Then entsteht kein zusätzlicher Teilnehmer und der Titel ist einzeilig.
- **AC-6:** Given der Abruf läuft / When man die Anfragen am Ersatz-Server zählt / Then gehen an den Kalender nur GET mit `Bearer`-Zeichen, an die Token-Adresse genau ein POST, und eine Weiterleitung zu einem fremden Host wird nicht befolgt.
- **AC-7:** Given Einstellungen mit Art `google` / When Client-ID, Geheimnis oder Erneuerungsschlüssel fehlen oder die Adresse unverschlüsselt zu einem fremden Host zeigt / Then lehnt das Laden mit dem Kurznamen ab; Geheimnis und Erneuerungsschlüssel stehen weder in `repr` noch in der Fehlermeldung.
- **AC-8:** Given die Anmeldehilfe läuft gegen einen nachgestellten Google-Dienst / When der Browser die Startseite öffnet und mit Code und richtigem `state` zurückkommt / Then steht in der Zieldatei (Rechte 0600) genau die Client-ID, das Geheimnis und der Erneuerungsschlüssel als Einstellungszeilen des Kurznamens, die Startweiterleitung enthält Bereich `calendar.events.readonly`, `code_challenge` und `state`, und die Ausgabe des Programms enthält keinen dieser Werte.
- **AC-9:** Given die Anmeldehilfe läuft / When die Rückkehr einen falschen `state` oder einen Fehler von Google bringt / Then wird keine Datei geschrieben und die Seite zeigt den Fehlertext aus dem Textkatalog.

## Was darf sich nicht ändern

- Arten `caldav` und `abo` verhalten sich wie bisher (bestehende Tests bleiben grün).
- An keine Quelle geht ein schreibender Aufruf; nichts wird an der Quelle verändert.
- Keine Zugangsdaten, Adressen oder Namen der Organisation im Repo; Tests nur mit erfundenen Daten.
- Keine neue Abhängigkeit (nur Standardbibliothek).

## Nicht dabei

- Zusage der Teilnehmer: Das Datenmodell speichert sie nicht; die Umsetzung schreibt `PARTSTAT` mit, gespeichert wird sie nicht. Speichern und Anzeigen folgt in #111 — **entschieden** vom Leitstand am 24.12.2026: „Fertig, wenn“ von #106 verlangt nur die eingeladenen Personen; die Anzeige braucht einen eigenen Entwurf.
- Weitere Kalender als den Hauptkalender, Schreiben in den Kalender.
- Einverständnis der Organisation (`docs/sicherheit.md`): vom Betreiber am 24.12.2026 bestätigt (Kommentar in #106). Offen bleibt nur, ob der Verwalter der Organisation die Anwendung zulassen muss; das zeigt sich bei der Anmeldung (`admin_policy_enforced`).

## Test Plan

`tests/test_google_kalender.py` gegen einen Ersatz-Server auf 127.0.0.1 (Kalender-Schnittstelle, Token-Adresse,
Anmeldeseite), nur erfundene JSON-Antworten, keine echten Konten. Danach die vollständige Testreihe.

## Definition of Done

AC-1 bis AC-9 durch Tests belegt; Testreihe lokal und auf GitHub grün; ausgeliefert auf dem Server; nach der
Anmeldung des Betreibers zeigt ein Termin des dienstlichen Kalenders seine Teilnehmer; Ergebnis im Issue #106.

## Manuelle Test-Schritte

Keine für den Betreiber außer der einmaligen Anmeldung (Google-Seite, Datei herunterladen, Lesen erlauben).
Danach prüft Claude am Server, dass ein Termin des dienstlichen Kalenders Teilnehmer zeigt.

## Inline-Test (wird während Implementierung geschrieben)

- [ ] `tests/test_google_kalender.py`: AC-1 bis AC-9 gegen einen Ersatz-Server auf 127.0.0.1 mit erfundenen JSON-Antworten.
