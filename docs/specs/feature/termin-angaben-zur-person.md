---
entity_id: termin-angaben-zur-person
type: feature
created: 2026-12-26
updated: 2026-12-26
status: entwurf
workflow: termin-angaben-zur-person
version: "1.0"
tags: [kalender, caldav, schreiben, notiz, adr]
---

# Angaben zur Person direkt im Termin (Issue #76)

## Purpose

In der Apple-Kalender-App steht im Termin selbst, wer die externe Person ist, woher man sie kennt und worum es zuletzt ging. Die Unified Inbox schreibt dafür einen klar abgegrenzten Abschnitt in die Notizen einmaliger Termine. Entscheidung des Betreibers am 24.12.2026 (Thema #64): direkt in den Termin, nicht in einen eigenen Kalender. Das ist die zweite Ausnahme von „Nur lesen an den Quellen“ (die erste ist die Kopie in „Gesendet“, #117).

## Source

- **Neu:** `inbox/schreiben_kalender.py` (CalDAV: GET mit ETag, nur DESCRIPTION ändern, PUT mit If-Match), `inbox/termin_notiz.py` (Abschnitt bauen, erkennen, ersetzen, entfernen; reine Funktionen), `docs/adr/0003-kalendernotiz-schreiben.md`, Tests `tests/test_termin_notiz.py`, `tests/test_schreiben_kalender.py`.
- **Geändert:** `inbox/speicher.py` (Schreibzustand je Termin), `inbox/einstellungen.py` (Schalter), `inbox/__main__.py` (Job nach dem Abruf), `inbox/abruf_kalender.py` (Adresse und ETag des Termins merken, weiterhin nur lesend), `inbox/textkatalog` (sichtbare Texte, Deutsch und Englisch), `CLAUDE.md`, `docs/adr/0001-kern.md` (Verweis), `docs/kanaele.md`, `docs/sicherheit.md`, `docs/umsetzung.md`.
- Vorbild für den Schreibpfad: `inbox/senden.py` und die Ausnahme in `docs/sicherheit.md`. Der Konnektor (`inbox/konnektor.py`) bekommt kein Schreibwerkzeug und bindet das Schreibmodul nicht ein.

## Festlegungen

| Thema | Festlegung |
|---|---|
| Umfang erste Stufe | Nur iCloud über CalDAV (Variante A der Analyse). Google ist ein eigenes Folgepaket und beginnt erst, wenn die Probe einen Zugang mit Schreibrecht zeigt. |
| Schalter | `INBOX_KALENDER_<KURZ>_NOTIZ`, Vorgabe `nein`. Je Kalender einzeln. |
| Welche Termine | Nur einmalige Termine (ohne RRULE, RDATE und RECURRENCE-ID), nicht abgesagt, mit mindestens einer externen Person (Teilnehmer oder Veranstalter, der nicht der Betreiber ist). Termine in der Vergangenheit werden nicht neu beschrieben. |
| Was geändert wird | Ausschließlich die Eigenschaft DESCRIPTION. Alle anderen Eigenschaften bleiben Byte für Byte, SEQUENCE, Teilnehmer und Zusagen werden nicht angefasst. |
| Abschnitt | Zwischen `--- Unified Inbox ---` und `--- Ende Unified Inbox ---`, am Ende der Notiz, durch eine Leerzeile vom übrigen Text getrennt. Vorhandener Text bleibt unverändert; ersetzt oder entfernt wird nur der Bereich zwischen den Marken. |
| Inhalt | Je externer Person eine Zeile: Name · woher bekannt (vorhandene Herkunft aus #69) · zuletzt: kurzes Thema. Höchstens 5 Personen und 400 Zeichen; mehr wird mit „+ n weitere“ gekürzt. Nur vom Dienst erzeugte Tatsachen aus dem Speicher, nie roher Nachrichtentext, bereinigt (keine Zeilenumbrüche, Marken, Links, Adressen, Nummern). Erfundenes Beispiel: „Jonas Albrecht · bekannt seit März über LinkedIn · zuletzt: Angebot Carport“. |
| Sichtbarer Text | Die Marken und das Muster der Zeile gehören in den Textkatalog (Deutsch und Englisch). Die Beispielzeile oben ist der Entwurf, den der Betreiber mit dieser Spec freigibt; Änderungswünsche vor dem Bau. |
| „Nicht für Claude“ | Hat die Person oder das Konto der Termin-Quelle dieses Kennzeichen, wird nie geschrieben und ein vorhandener eigener Abschnitt entfernt. (Empfehlung des Tech Leads; mit der Freigabe vom Betreiber bestätigt.) |
| „Person vergessen“ | Status `vergessen`: Die Person erscheint in keinem Abschnitt; ein Abschnitt, der nur diese Person trug, wird entfernt. |
| Abgleich | `termin_aufnehmen` liest DESCRIPTION nicht (`_TERMIN_FELDER`); das bleibt so und ein Test sichert es. Eine Änderung nur am eigenen Abschnitt zählt nie als Terminänderung. |
| Schreibzustand | Je Termin: Adresse, ETag nach dem letzten Schreiben, Prüfwert des geschriebenen Abschnitts, Zeitpunkt, letzter Fehler. Der Prüfwert verhindert Schreiben ohne Änderung. |
| Von Hand entfernt | Fehlt der Abschnitt, obwohl der Prüfwert ihn erwartet, schreibt der Dienst ihn nur neu, wenn sich die Angaben geändert haben. |
| Gleichzeitige Änderung | PUT immer mit If-Match auf den gelesenen ETag. Bei 412 einmal neu lesen und erneut versuchen; scheitert das, bleibt der Termin unberührt, der Fehler steht im Schreibzustand. Nie PUT ohne If-Match. |
| Ändert der Veranstalter den Termin | Der nächste Abruf sieht den neuen ETag; stimmt der Abschnitt nicht mehr (Notiz überschrieben), wird er einmal neu gesetzt, danach gilt die Regel „von Hand entfernt“. Das Ergebnis der Probe P0 bestimmt, ob das bei fremden Terminen überhaupt erlaubt ist. |
| Abschalten | Schalter auf `nein` oder Kalender entfernt: Der Job entfernt alle eigenen Abschnitte (anhand des Schreibzustands und der Marken) und löscht den Schreibzustand. Nichts anderes wird geändert. |
| Fehler | Schreibfehler stoppen den Abruf nicht; sie stehen mit Grund (ohne Zugangsdaten) im Schreibzustand und in der Anzeige der Konten. |
| Grenzen am Dienst | Schreib-Verben nur GET und PUT, nur auf Adressen, die der Abruf selbst für diesen Kalender gelesen hat, nur im Host des Kalenders (wie `_erlaubt` im Abruf). Keine Termine anlegen, verschieben, löschen, zusagen, absagen. |
| Konnektor | Kein Werkzeug, kein Import des Schreibmoduls; ein Test prüft das wie bei `senden`. |
| Regeländerung | ADR 0003: einzige Ausnahmen von „nur lesen“ sind das Ablegen in „Gesendet“ und die Notiz im Termin. Angepasst werden `CLAUDE.md`, `docs/adr/0001-kern.md` (Verweis bei Abschnitt 2), `docs/kanaele.md`, `docs/sicherheit.md`. |

## Vorab-Probe P0 (Tor vor dem Schreibpfad)

Vor dem Bau von `schreiben_kalender.py` läuft eine Probe nur mit einem Testkalender und einem zweiten Testkonto als Teilnehmer, nie an echten Terminen:

1. iCloud: Löst eine geänderte Notiz eine Mitteilung an Teilnehmer aus, sehen sie den Text? Getrennt für selbst angelegte Termine und angenommene Einladungen.
2. Verhalten, wenn der Veranstalter den Termin später ändert (Notiz überschrieben, Konflikt, neuer ETag).
3. Google: Welcher Zugang mit Schreibrecht ist für den dienstlichen Kalender möglich (nur Auskunft, kein Bau in dieser Stufe).

Das Ergebnis geht an den Betreiber. Sehen Teilnehmer den Text oder bekommen eine Mitteilung, wird nicht gebaut; dann gelten Rückfall C (eigener Kalender daneben) oder D (nur App und Mitteilung) und ADR 0003 entsteht nicht. Die Probe braucht einen iCloud-Testkalender und ein zweites Testkonto, die nicht im Repo liegen; sie ist Voraussetzung für Paket 2.

## Scope

Pakete in dieser Reihenfolge, jedes für sich lieferbar:

1. **P0** Probe und Ergebnis (nur Bericht an den Betreiber; kein App-Code).
2. **P1** `termin_notiz.py` mit Tests (reine Funktionen, ohne Netz) und Textkatalog; Speicher-Schreibzustand; Adresse und ETag im Abruf merken.
3. **P2** `schreiben_kalender.py` gegen lokalen Test-CalDAV-Server; Sperren, Schalter, Job, Entfernen beim Abschalten, Fehleranzeige.
4. **P3** ADR 0003 und Regeltexte (nach positivem P0 und vor dem Einschalten an einem echten Kalender).

Google: Konzept in `docs/specs/feature/termin-angaben-google-parallel.md` (stummer Parallel-Termin, Entscheidung 26.12.2026). Nicht dabei: Google-Schreibzugang, Serientermine, Anlegen, Verschieben, Löschen, Zusagen und Absagen von Terminen, Schreibwerkzeug im Konnektor, Notizen anderer Quellen.
Schätzung: 4 Pakete, rund 14 Dateien, rund +900 Zeilen; jedes Paket bleibt unter dem Grenzwert je Änderung.

## Acceptance Criteria

- **AC-1 (nachgelagert):** Ein einmaliger Termin mit externer Person trägt nach dem Lauf genau einen abgegrenzten Abschnitt mit Name, Herkunft und letztem Thema; der übrige Termin (alle Eigenschaften außer DESCRIPTION, Teilnehmer, SEQUENCE) ist nachweislich unverändert.
- **AC-2:** Vorhandener Notiztext vor und nach dem Abschnitt bleibt unverändert; ein zweiter Lauf ohne neue Angaben schreibt nichts (kein PUT, gleicher ETag).
- **AC-3:** Ändern sich die Angaben (neue Herkunft, neues Thema), wird nur der Bereich zwischen den Marken ersetzt, nie doppelt eingefügt.
- **AC-4 (nachgelagert):** Serientermine, abgesagte Termine und Termine ohne externe Person werden nicht beschrieben; ein vorhandener eigener Abschnitt in einem solchen Termin wird entfernt.
- **AC-5 (nachgelagert):** Ist die Person oder das Konto „Nicht für Claude“ oder die Person „vergessen“, steht ihr Name in keinem Abschnitt; ein Abschnitt, der nur sie trug, wird entfernt.
- **AC-6 (nachgelagert):** Der Schalter steht ohne Einstellung auf nein; bei nein wird nie geschrieben. Wird er auf nein gesetzt, verschwinden alle eigenen Abschnitte, übriger Text bleibt, und der Schreibzustand wird gelöscht.
- **AC-7 (nachgelagert):** Das Schreiben nutzt PUT nur mit If-Match; bei 412 wird einmal neu gelesen und erneut versucht, danach bleibt der Termin unberührt und der Fehler steht im Schreibzustand. Der Abruf läuft in jedem Fall weiter.
- **AC-8:** Der Abschnitt enthält nur Tatsachen aus dem Speicher, bereinigt: Eine Nachricht mit Anweisungstext, Marken, Links oder Zeilenumbrüchen im Thema erscheint nie unverändert und kann die Marken nicht fälschen; Länge und Personenzahl sind begrenzt.
- **AC-9:** Der Abgleich `termin_aufnehmen` wertet eine Änderung nur am eigenen Abschnitt nicht als Terminänderung (Test über Abruf, Schreiben, Abruf).
- **AC-10 (nachgelagert):** Der Konnektor hat kein Schreibwerkzeug und importiert das Schreibmodul nicht; Schreib-Verben außer GET und PUT und fremde Hosts lehnt das Modul ab.
- **AC-11:** Die sichtbaren Texte (Marken, Zeilenmuster) stehen im Textkatalog auf Deutsch und Englisch, nicht im Code.
- **AC-12 (nachgelagert):** Die Probe P0 ist mit Ergebnis an den Betreiber berichtet und im Issue festgehalten, bevor `schreiben_kalender.py` an einem echten Kalender eingeschaltet wird; ADR 0003 und die vier Regeltexte nennen genau die zwei Ausnahmen von „nur lesen“.

## Klarstellungen

- Die 400 Zeichen gelten für die Personenzeilen im Abschnitt, ohne die beiden Marken (Tech Lead, 2026-12-26, nach Adversary-Befund F004).
- Fehlt die Herkunft einer Person, lautet die Zeile „Name · zuletzt: Thema“ (Tech Lead, 2026-12-26).
- Eine Anfangs-Marke ohne zugehörige Ende-Marke gilt als normaler Text und wird nie überschrieben oder entfernt.

## Test Plan

pytest, ausschließlich erfundene Daten, lokal ohne Netz: `tests/test_termin_notiz.py` (AC-2, 3, 8, 11 reine Funktionen), `tests/test_schreiben_kalender.py` mit lokalem CalDAV-Server aus `tests/test_abruf_kalender.py` (AC-1, 4, 5, 6, 7, 9, 10). Alle Tests zuerst rot. Die Probe P0 ist kein automatischer Test, sondern ein Bericht mit Beleg im Issue. Danach die vollständige Testreihe.

## Definition of Done

AC-1 bis AC-12 belegt; vollständige Testreihe lokal und auf GitHub grün; Probebericht und Freigabe des Abschnittstextes im Issue #76; ADR 0003 und Regeltexte aktuell; `docs/umsetzung.md` nennt den Stand; Fertiges am Testkalender eingeschaltet, Issue #76 erst nach dem Nachweis an einem Testtermin geschlossen.
