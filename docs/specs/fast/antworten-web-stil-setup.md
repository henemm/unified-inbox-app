---
entity_id: antworten-web-stil
type: feature
created: 2026-12-25
status: draft
workflow: antworten-5-web-stil-ausgang
version: "1.0"
tags: [antworten, web-app, stil, setup, oberflaeche]
---

# Antworten 5: Stil an der Person in der Web-App (Issue #121, Teil von Epic #9)

## Purpose

Der Betreiber sieht und ändert in der Web-App, in welchem Stil er einer Person schreibt („Dein Stil mit …“), und bekommt bei „Nicht für Claude“ einen erklärenden Satz. Grundlage: freigegebener Entwurf (Issue #9, Kommentar 8035417002) und Freigabe vom 24.12.2026 mit allen sichtbaren Texten wörtlich (Kommentar 8035846784). Die Dienstseite für den Stil gibt es seit #118; hier kommt nur die Oberfläche dazu.

**Zuschnitt (Tech Lead, 25.12.2026):** Die ursprüngliche Aufgabe war über der Grenze von 250 Zeilen App-Code und ist in drei Issues geteilt: #121 (diese Spec: Stil an der Person samt Satz bei „Nicht für Claude“), #182 (Setup-Abschnitt „Antworten“ mit Schalter, Tabelle `app_einstellungen` in der beim Rebase nächsten freien Schema-Stufe, `/api/antworten`, Konten, allgemeinem Stil, Unterschrift) und #181 (Ausgang). #121 schließt, wenn der Stil an der Person ausgeliefert ist.

## Source

- **Geändert:** `inbox/oberflaeche/app.js` und `app.css` (Stil-Abschnitt und Änderungsblock an der Person, Satz bei „Nicht für Claude“), `inbox/texte_de.py`, `inbox/texte_en.py`, `docs/web-app.md`, `docs/umsetzung.md`. Kein Dienst-, Speicher- oder Schemawechsel.
- **Neu:** `tests/test_oberflaeche_stil.py` (Browser: Person).
- **Vorbilder:** `personNotiz`, `schalter`, `rueckfrage` in `app.js`; `GET/POST /api/personen/{id}/stil…` (#118) bleiben unverändert.

## Festlegungen

| Thema | Festlegung |
|---|---|
| Ort an der Person | Abschnitt `data-abschnitt="stil"` „Dein Stil mit {Name}“ direkt vor „Notiz“ (hinter „Zusammenfassung“; die Reihenfolge des Entwurfs ist an die gebaute Seite angepasst). Zeilen: „Du oder Sie“, „Anrede“, „Gruß“, „Länge“, „Sprache“ je mit Wert und „Ändern“; „Gruß“ zeigt Gruß und Unterschrift („Viele Grüße“ · Robin). Ohne Wert (nichts ermittelt, nichts geändert) entfällt die Zeile; ohne jede Zeile entfällt der Abschnitt. |
| Herkunft je Zeile | Geänderte Merkmale tragen darunter „von dir geändert am 20.12.“; ermittelte nichts. Unter der Liste steht „Ermittelt aus {n} Mails, die du {Name} geschrieben hast, zuletzt {wann}. Was du änderst, gilt und wird nie überschrieben.“ (`zuletzt` entfällt, wenn unbekannt). Gilt noch das allgemeine Profil (`gilt = allgemein`, weniger als 2 Mails), steht stattdessen „Gilt, bis du einer Person zweimal geschrieben hast.“ (Satz aus dem Setup-Entwurf). |
| Ändern | „Ändern“ öffnet an der Stelle einen Block mit dem Titel „{Merkmal} ändern“ (für Gruß also „Gruß ändern“), den Feldern des Merkmals, „Sichern“ und „Wie ermittelt“. Felder: Du oder Sie, Länge, Sprache als Auswahl mit den Werten aus `stil.WERTE`; Anrede als Text; Gruß mit zwei Textfeldern (Gruß und Unterschrift, zwei Aufrufe `/aendern` für `gruss` und `unterschrift`). „Sichern“ ruft `POST …/stil/aendern`, „Wie ermittelt“ `POST …/stil/zuruecksetzen` für das Merkmal; danach lädt die Seite neu. Fehler zeigen „web.fehler“; der Block bleibt offen. |
| Anzeigeformen | Du oder Sie: „du“/„Sie“. Anrede: „„Hallo Jonas,“ (Wert aus dem Dienst in Anführungszeichen). Länge: „kurz, meist 2 bis 4 Sätze“, „mittel, meist 4 bis 8 Sätze“, „lang, meist mehr als 8 Sätze“ (letzte Form vom Tech Lead, umkehrbar). Sprache: „Deutsch“/„Englisch“. |
| Nicht für Claude | Unter dem Schalter an der Person steht der Satz „Claude sieht diese Person nicht und entwirft ihr keine Antworten.“ als Erklärung. |
| Texte | Alle Texte aus der Freigabe wörtlich im Textkatalog (Deutsch und Englisch), Schlüssel `web.stil.*`; nie im Code. Vom Tech Lead abgeleitet (umkehrbar): „{Merkmal} ändern“, die Länge „lang …“, „Englisch“. |

## Scope

Oberfläche für den Stil an der Person. Schätzung: rund 200 Zeilen App-Code, 3 bis 5 Dateien, nur Oberfläche und Texte.

## Nicht in diesem Schritt

Setup-Abschnitt „Antworten“ samt Schalter, Zustand, Konten-Schnittstelle, allgemeinem Stil und Unterschrift (#182), Ausgang (#181), Entwurfskarte und Senden in der Unterhaltung (Schritt 4), Vorbereiten durch Claude (Schritt 6), Änderungen am Stil-Dienst aus #118.

## Acceptance Criteria

- **AC-1:** An der Person mit mindestens zwei gesendeten Mails zeigt der Abschnitt „Dein Stil mit {Name}“ Du oder Sie, Anrede, Gruß, Länge und Sprache mit den Werten des Dienstes, darunter den Satz „Ermittelt aus {n} Mails …“ mit richtiger Zahl; ohne Mails und ohne Änderung fehlt der Abschnitt.
- **AC-2:** „Ändern“ öffnet den Block „{Merkmal} ändern“; „Sichern“ speichert den Wert, die Zeile zeigt ihn sofort mit „von dir geändert am …“, und ein erneutes Laden der Seite zeigt ihn weiterhin; bei „Gruß“ werden Gruß und Unterschrift gemeinsam gesichert.
- **AC-3:** „Wie ermittelt“ entfernt die Änderung des Merkmals; die Zeile zeigt wieder den ermittelten Wert ohne „von dir geändert“, der Satz „Ermittelt aus …“ bleibt richtig.
- **AC-4:** Ungültige Eingaben (zu langer Text, leeres Feld, Wert außerhalb der Auswahl) und ein Fehler des Dienstes lassen den Block offen und zeigen die Fehlermeldung; gespeichert wird nichts.
- **AC-5:** Bei weniger als zwei Mails an die Person zeigt der Abschnitt die allgemeinen Werte mit dem Satz „Gilt, bis du einer Person zweimal geschrieben hast.“; ab der zweiten Mail die eigenen mit dem Satz „Ermittelt aus …“.
- **AC-6:** Unter dem Schalter „Nicht für Claude“ an der Person steht der Satz „Claude sieht diese Person nicht und entwirft ihr keine Antworten.“ in Deutsch und Englisch.
- **AC-7:** Alle neuen Texte stehen im Textkatalog in Deutsch und Englisch (die Katalog-Tests bleiben grün), die Oberfläche läuft auf Rechner- und Handybreite ohne waagerechtes Scrollen und ohne Verstoß gegen die Zugänglichkeitsprüfung (axe) im Browser-Test.
- **AC-8:** Alle Tests nutzen nur erfundene Daten; die bestehenden Tests bleiben grün.

## Test Plan

`tests/test_oberflaeche_stil.py`: Browser (Chromium, Rechner und Handy) gegen den Testdienst mit erfundenen gesendeten Mails (`tests/beispiel.py`): Stil lesen, ändern, zurücksetzen, Fehlerfälle, Allgemein-Satz, Satz bei „Nicht für Claude“, axe, Katalogprüfung. Danach die ganze Testreihe.

## Known Limitations

Die Unterschrift hat eine Zeile (Dienst seit #118). Der allgemeine Stil lässt sich erst mit #182 im Setup ändern.

## Definition of Done

Alle Acceptance Criteria durch Tests belegt, Testreihe grün, Durchlauf als Nutzer im Browser mit hellen Bildern im Issue, Doku und Issues aktualisiert, Pull Request gemergt und #121 geschlossen, sobald der Stil an der Person ausgeliefert ist (#182 und #181 folgen als eigene Issues).
