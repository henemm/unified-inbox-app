---
entity_id: grundgeruest
type: feature
created: 2026-12-23
updated: 2026-12-23
status: umgesetzt
workflow: grundgeruest
version: "1.0"
tags: [dienst, speicher, schema, regeln, textkatalog, beispieldaten, tests]
---

# Grundgerüst (Issue #2, Paket 1)

## Purpose

Das Fundament, auf dem alle weiteren Pakete bauen: ein Dienst, der startet; eine Datenbank mit Schema-Stufen; die eine Stelle für alle Handlungen mit den ersten Handlungen; Regeln für die einheitliche Schreibweise; Textkataloge; ein erfundener Monat über alle Kanäle; Testgerüst und Prüfung auf GitHub.

## Source

- **Neu:** `inbox/` (`__main__.py`, `einstellungen.py`, `regeln.py`, `speicher.py`, `dienst.py`, `texte.py`, `texte_de.py`, `texte_en.py`), `betrieb/einstellungen.beispiel`, `tests/`, `requirements*.txt`, `requirements.in`, `pytest.ini`, `openspec.yaml`, `.github/workflows/tests.yml`.

## Festlegungen

| Thema | Festlegung |
|---|---|
| Paket und Start | Python-Paket `inbox`, Start mit `python -m inbox` |
| Einstellungen | Umgebung mit Vorsatz `INBOX_`: `INBOX_DATEN`, `INBOX_HOST`, `INBOX_PORT`, `INBOX_ADRESSE`, dazu `INBOX_SCHLUESSEL` und `INBOX_LANDESVORWAHL` |
| Bibliotheken | `aiohttp`, sonst Standardbibliothek; Tests mit `pytest`, `pytest-aiohttp` |
| Datenbank | SQLite, Schema-Stufen über `PRAGMA user_version`, Volltext über FTS5 |
| Eine Stelle | Klasse `Speicher` in `inbox/speicher.py`; der Dienst reicht nur weiter |
| Fehler | fachliche Fehler als `Fehler(code)`; der Text steht unter `fehler.<code>` in beiden Katalogen |
| Zeiten | UTC als `JJJJ-MM-TTTHH:MM:SSZ`; ganztägige Termine als `JJJJ-MM-TT` |
| Zugang, vorläufig | Bis die Anmeldung (Paket 4) steht, ist die Lese-Schnittstelle nur mit dem Schlüssel der Instanz (`INBOX_SCHLUESSEL`, Kopf `Authorization: Bearer …`) offen. Ohne eingestellten Schlüssel bleibt sie ganz zu. Offen ist allein `GET /api/gesundheit`, und die verrät nichts über das Programm. |

## Scope

### In diesem Paket

1. Gerüst des Dienstes mit `GET /api/gesundheit` und einer ersten Lese-Schnittstelle.
2. Schema-Stufe 1 mit allen Tabellen aus `docs/datenmodell.md` und den Kennzeichen aus `docs/adr/0002-zugang-im-internet.md`.
3. Erste Handlungen: Konto anlegen; eigene Kennung festlegen; Rohnachricht aufnehmen; Gruppe melden und auswählen; Person anlegen (nur Ablage, keine Zuordnungs-Logik); Termin aufnehmen (nur Ablage, keine Verknüpfung); Unterhaltungen, Nachrichten, Konten, Personen, Termine lesen; Volltextsuche.
4. Regeln ohne Datenhaltung: einheitliche Schreibweise von Mailadressen und Telefonnummern, Zeitpunkte, Suchanfrage.
5. Textkataloge Deutsch und Englisch.
6. `tests/beispiel.py`: ein erfundener Monat über alle Kanäle.
7. Testgerüst, Prüfung auf GitHub, `openspec.yaml`.

### Nicht in diesem Paket

Abruf echter Quellen, Web-App, Anmeldung (Passkeys, Sitzungen, Konnektor-Zugänge), Konnektor, Personen-Logik über die Schreibweise hinaus (Zuordnen, Vorschlagen, Zusammenführen, Trennen), Kalender-Verknüpfung (Herkunft), Schreiben von Einordnungen.

## Acceptance Criteria

### Dienst

- **AC-01:** GIVEN der gestartete Dienst / WHEN `GET /api/gesundheit` ohne Anmeldung / THEN Antwort 200 mit genau `{"ok": true}`.
- **AC-02:** GIVEN ein eingestellter Schlüssel / WHEN eine Anfrage an irgendeinen anderen Pfad ohne oder mit falschem Schlüssel kommt (auch an einen Pfad, den es nicht gibt) / THEN ist die Antwort immer dieselbe (401, gleicher Körper). Das gilt für jede Anfrage, die gültiges HTTP ist, auch mit anderer Methode, mit Bytes im Kopf, die kein Text sind, und mit dem Kopf `Expect`.
- **AC-03:** GIVEN kein eingestellter Schlüssel / WHEN irgendeine Anfrage außer der Gesundheit kommt, auch mit `Authorization: Bearer ` / THEN 401.
- **AC-04:** GIVEN die Beispieldaten und der richtige Schlüssel / WHEN die Lese-Schnittstelle gefragt wird / THEN liefert sie Konten, Unterhaltungen (in Abschnitten), Nachrichten einer Unterhaltung (in Abschnitten), Suchtreffer, Personen und Termine.
- **AC-05:** GIVEN ein fachlicher Fehler / WHEN der Dienst antwortet / THEN mit `{"fehler": code, "meldung": Text}` in der Sprache der Anfrage (Deutsch als Vorgabe) und passendem Status (unbekannt 404, sonst 400). Ein unerwarteter Fehler wird zu `intern` (500); weder die Antwort noch das Protokoll nennen seinen Text.
- **AC-06:** GIVEN `python -m inbox` mit einer Datei voller Beispieldaten / WHEN der Prozess läuft / THEN antwortet er über das Netz auf Gesundheit und Lese-Schnittstelle.
- **AC-07:** GIVEN ein Schlüssel mit weniger als 32 Zeichen / WHEN die Einstellungen geladen werden / THEN `Fehler("schluessel_kurz")`; der Dienst startet nicht. Ebenso bei einem Port außerhalb 1 bis 65535 und bei einem Datenpfad, der sich nicht öffnen lässt: eine Meldung in einem Satz, keine rohe Fehlerausgabe.
- **AC-07a:** Das Protokoll des laufenden Dienstes enthält weder Adressen von Anfragen noch Suchwörter noch den Schlüssel, auch nicht bei fehlerhaften Anfragen.

### Datenbank

- **AC-08:** GIVEN eine neue Datenbank / WHEN der Speicher sie öffnet / THEN steht `user_version` auf 1 und es gibt die Tabellen für Konten, Unterhaltungen, Nachrichten, Empfänger, Anhänge, Personen, Merkmale, Kennungen, Beteiligte, Termine, Teilnehmer, Herkunft, Einordnungen, Belege, Verlauf, Stand und den Volltext.
- **AC-09:** GIVEN eine Datei, die der Speicher schon angelegt hat / WHEN er sie erneut öffnet / THEN sind die Daten noch da und keine Stufe läuft zweimal. Eine Datei mit höherer Stufe, als das Programm kennt, wird abgelehnt (`schema_neuer`) und nicht angefasst.
- **AC-10:** GIVEN die Tabellen / THEN tragen Konten und Personen das Kennzeichen „Nicht für Claude“ und Unterhaltungen das Kennzeichen „Gruppe ausgewählt“ (leer: noch nicht entschieden).

### Handlungen

- **AC-11:** Konto anlegen prüft Kanal, Kurzname und Bezeichnung; ein vergebener Kurzname wird abgelehnt.
- **AC-12:** Rohnachricht aufnehmen legt Unterhaltung, Nachricht, Empfänger, Anhänge und Kennungen an; Adressen und Nummern stehen danach in einheitlicher Schreibweise. Der Absender darf fehlen. Überlange Inhalte aus der Quelle (Betreff, Namen, Titel) werden gekürzt, nicht lesbare Zeichen ersetzt; abgelehnt wird nur, was der Abrufer selbst falsch macht.
- **AC-13:** GIVEN eine aufgenommene Rohnachricht / WHEN dieselbe (gleiche Kennung der Quelle im selben Konto) noch einmal kommt / THEN ändert sich nichts: keine Zeile, kein Stand-Zähler; die Antwort nennt `doppelt`.
- **AC-14:** Die Richtung ergibt sich aus den eigenen Kennungen (Absender ist eine eigene Kennung: ausgehend), außer die Quelle nennt sie selbst. Nennt die Quelle „ausgehend“, ist der Absender kein Beteiligter der Unterhaltung.
- **AC-15:** GIVEN eine Gruppe, die nicht ausgewählt oder noch nicht entschieden ist / WHEN eine Nachricht aus ihr kommt / THEN wird keine Nachricht gespeichert; die Gruppe ist danach bekannt. GIVEN eine ausgewählte Gruppe / THEN wird gespeichert. GIVEN eine Gruppe, die abgewählt wird / THEN merkt sich die Unterhaltung den Zeitpunkt, es kommt nichts Neues hinzu, und mit `fuer_claude=True` fehlt die Gruppe samt ihren Nachrichten; wird sie wieder ausgewählt, verfällt der Zeitpunkt. (Das Löschen nach 30 Tagen gehört nicht in dieses Paket.)
- **AC-16:** Unterhaltungen werden neueste zuerst in Abschnitten gelesen; über die Marke `weiter` kommt bei ruhendem Bestand jede Unterhaltung genau einmal, auch wenn mehrere denselben Zeitpunkt tragen. Filter nach Kanal, Art und Konto.
- **AC-17:** Nachrichten einer Unterhaltung werden in Abschnitten gelesen (jüngster Abschnitt zuerst, darin zeitlich aufsteigend); über die Marke kommt jede Nachricht genau einmal, auch bei gleichen Zeitpunkten.
- **AC-18:** Die Volltextsuche findet über Betreff und Text, ohne Rücksicht auf Groß- und Kleinschreibung, mit Wortanfängen, mit mehreren Wörtern (alle müssen vorkommen); Sonderzeichen in der Eingabe führen nie zu einem Datenbankfehler; eine leere Suche wird abgelehnt.
- **AC-19:** GIVEN `fuer_claude=True` / WHEN gelesen oder gesucht wird / THEN fehlen alle Unterhaltungen aus Konten mit „Nicht für Claude“ und alle Unterhaltungen, an denen eine Person mit „Nicht für Claude“ beteiligt ist, ebenso solche Konten, Personen, Gruppen und Termine. Das direkte Lesen einer ausgenommenen Unterhaltung oder eines ausgenommenen Kontos antwortet wie bei unbekannten. Beteiligt ist auch, wen der Abrufer als Beteiligten des Chats nennt, selbst wenn die Person noch nichts geschrieben hat. Jede öffentliche lesende Methode des Speichers trägt den Schalter.
- **AC-20:** Termin aufnehmen legt Termin und Teilnehmer an; derselbe Termin unverändert ändert nichts, mit geänderten Angaben (auch nur geänderten Teilnehmern) wird er aktualisiert. Die Termine einer Serie teilen ihre Kennung und werden über `folge` auseinandergehalten.
- **AC-21:** Der Stand-Zähler zählt bei jeder wirksamen Änderung um eins weiter und sonst nicht.
- **AC-22:** Konto anlegen, Person anlegen und Gruppe auswählen stehen im Verlauf (wer, wann, was).

### Regeln

- **AC-23:** Mailadressen: Ränder und spitze Klammern weg, klein geschrieben, Umlaute einheitlich zusammengesetzt; Ungültiges, auch mit unsichtbaren oder Steuerzeichen, wird als `mailadresse` abgelehnt.
- **AC-24:** Telefonnummern: Leerzeichen, Klammern, Striche und „(0)“ weg; `00…` und nationale Schreibweise mit führender Null werden zum internationalen Format (`+49…` mit der Landesvorwahl der Instanz); eine Null direkt hinter der eigenen Landesvorwahl fällt weg (außer bei 39); Striche aller Art und unsichtbare Zeichen sind Trenner; Ungültiges wird als `telefonnummer` abgelehnt.
- **AC-25:** Zeitpunkte mit Zeitzone werden nach UTC umgerechnet und immer in derselben Form gespeichert (Jahr vierstellig), sodass die Ordnung als Text der zeitlichen entspricht; ohne Zeitzone oder ungültig: `zeitpunkt`.

### Texte

- **AC-26:** Beide Kataloge haben dieselben Schlüssel und je Schlüssel dieselben Platzhalter.
- **AC-27:** Zu jedem `Fehler("<code>")` im Paket `inbox` gibt es `fehler.<code>` im Katalog.

### Beispieldaten

- **AC-28:** Der Beispielmonat enthält: mindestens drei Postfächer, WhatsApp, Signal, iMessage, LinkedIn und zwei Kalender; dieselbe Person auf drei Kanälen; einen Termin mit Einladung per Mail (gleiche Termin-Kennung in Mail und Kalender); einen Termin, der im Chat verabredet wurde (keine Einladung); Rundschreiben und automatische Mails; eine ausgewählte und eine nicht ausgewählte Gruppe; eine Person und ein Konto mit „Nicht für Claude“; eine Nachricht, deren Text wie eine Anweisung an eine KI aussieht.
- **AC-29:** Alle Mailadressen im Beispiel liegen in reservierten Beispiel-Domains (`.example`), alle Telefonnummern in Nummernbereichen, die für erfundene Nummern freigehalten sind.
- **AC-30:** Das Beispiel ist bei gleichem Starttag immer gleich; alle Rohnachrichten ein zweites Mal aufzunehmen ändert nichts.

## Prüfung

Belege: Ausgabe der Testreihe lokal und auf GitHub. Unabhängige Prüfung durch eine zweite Sitzung gegen diese Kriterien; Befunde und ihr Verbleib stehen in `docs/umsetzung.md`.
