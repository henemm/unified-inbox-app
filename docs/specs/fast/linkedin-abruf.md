---
entity_id: linkedin-abruf
type: feature
created: 2026-12-23
updated: 2026-12-23
status: entwurf
workflow: linkedin-abruf
version: "1.0"
tags: [linkedin, kontakte, abruf, zustand]
---

# LinkedIn abrufen (Issue #39, Paket 13a)

## Purpose

Der Dienst holt die eigenen LinkedIn-Kontakte und -Nachrichten über die amtliche Schnittstelle, nur lesend. Das ist die Grundlage für den Abgleich mit Personen (#36).

## Source

- **Neu:** `inbox/abruf_linkedin.py`, `tests/test_abruf_linkedin.py`.
- **Geändert:** `inbox/speicher.py` (Stufe 4: `linkedin_kontakte`), `inbox/regeln.py` (Gründe), `inbox/einstellungen.py`, `betrieb/einstellungen.beispiel`, `inbox/dienst.py`, Textkataloge.
- Vorbilder: `docs/context/proben/linkedin.py` (Abruf, Felder), `inbox/abruf_mail.py` (`lauf`, `pause_nach`, `schleife`).

## Festlegungen

| Thema | Festlegung |
|---|---|
| Nur lesen | nur `GET`, nur an die Adresse von LinkedIn, Weiterleitungen werden nicht befolgt |
| Änderungen (Changelog) | **nicht in diesem Schritt.** Die Schnittstelle nennt dort nur interne Personen-Kennungen ohne Profiladresse. Der Bestand wird stattdessen im Takt ganz gelesen. Neu entscheiden nach der Messung des Verzugs (neue Freigabe nötig). |
| Einstellungen | `INBOX_LINKEDIN_TOKEN` (leer: kein Abruf), `INBOX_LINKEDIN_TAKT` (Sekunden, Vorgabe 3600), `INBOX_LINKEDIN_RUECKBLICK` (Monate, Vorgabe 24, wie bei Mail) |
| Konto | Kanal und Kurzname `linkedin`, entsteht beim Start |
| Kennung einer Nachricht | Der Bestand nennt keine. Sie ist ein Prüfwert aus Unterhaltung, Absender, Zeitpunkt und Text. |
| Ich | Der Name aus dem Bereich `PROFILE`; das eigene Profil ist die Absender-Adresse mit diesem Namen, die in den meisten Unterhaltungen vorkommt. Ist es nicht bestimmbar, werden nur Kontakte gespeichert und das Konto ist gestört (`antwort`). |
| Gruppen | Mehr als ein Gegenüber in einer Unterhaltung: Gruppe. Sie wird nur gemeldet; gespeichert wird erst nach Auswahl (ADR 0002). |
| Kontakte | Schlüssel ist das Profil in einheitlicher Schreibweise. Ohne Name oder ohne Profil: übergangen. Was an der Quelle verschwindet, bleibt. |
| Störungen | neu: `schluessel` (abgelaufen oder abgelehnt), `pause` (zu viele Anfragen); dazu `verbindung`, `antwort`, `intern`. Die Texte zu `verbindung` und `antwort` nennen künftig die Quelle statt des Postfachs. |

## Abweichungen

Vom Tech Lead freigegeben (23.12.2026), vermerkt in Issue #39. Beide sind rein technisch: Kontakte und Nachrichten, die ankommen, sind dieselben.

- **Kein Abruf der Änderungen (Changelog)** in diesem Schritt, Grund siehe Festlegungen. Das Fertig-Kriterium „Bestand und Änderungen ergeben dieselbe Nachricht nur einmal“ ruht bis zur Neuentscheidung nach der Messung des Verzugs.
- **Keine Marke am Konto:** Nachrichten laufen als Rohnachrichten über denselben Weg wie Mails (`abschnitt_aufnehmen`); weil jeder Durchgang den ganzen Bestand liest, sorgt allein die Kennung für „nicht doppelt“ (AC-4, AC-8). Bekannte Grenze: Wird ein Text an der Quelle nachträglich geändert, steht danach auch die neue Fassung als eigene Nachricht da; verloren geht so nie etwas.

## Scope

Zugang und Takt in den Einstellungen; Abruf von Kontakten und Nachrichten aus dem Bestand; Speichern der Kontakte; Zustand der Quelle. Höchstens 250 Zeilen App-Code.

## Acceptance Criteria

- **AC-1:** Ohne `INBOX_LINKEDIN_TOKEN` entsteht kein Konto und es geht keine Anfrage hinaus; der Schlüssel steht in keiner Ausgabe und keinem Protokoll.
- **AC-2:** Ein Durchgang speichert Kontakte mit Name, Profil und Tag der Verbindung; aus einem Kontakt ohne Nachricht entsteht keine Person.
- **AC-3:** Direkte Nachrichten der letzten 24 Monate stehen danach mit Richtung, Zeit und Text in ihrer Unterhaltung; ältere fehlen, das eigene Profil wird keine Person.
- **AC-4:** Ein zweiter Durchgang mit demselben Bestand ändert nichts, auch nicht den Stand; eine neue Nachricht kommt genau einmal dazu.
- **AC-5:** Eine Unterhaltung mit mehreren Gegenübern erscheint als noch nicht entschiedene Gruppe, und keine ihrer Nachrichten ist gespeichert.
- **AC-6:** An der Quelle kommen nur lesende Aufrufe (`GET`) an; eine Weiterleitung wird nicht befolgt, und der Schlüssel geht nirgendwo anders hin.
- **AC-7:** Abgelehnter Schlüssel, zu viele Anfragen, kein Netz und unerwartete Antwort stehen je mit eigenem Grund und Text (Deutsch und Englisch) am Konto; der nächste gute Durchgang hebt das auf.
- **AC-8:** Bricht ein Durchgang mittendrin ab, bleibt Gespeichertes gültig, und der nächste holt den Rest ohne Doppelte nach; eine einzelne unlesbare Zeile hält den Abruf nicht auf.
- **AC-9:** Ein Konto „Nicht für Claude“ liefert Claude weder Nachrichten noch Personen aus LinkedIn.

## Test Plan

`tests/test_abruf_linkedin.py` gegen einen kleinen Ersatz-Server mit erfundenen Daten, der jeden Aufruf mitschreibt (Muster: `tests/test_proben_linkedin.py`). Je Kriterium mindestens ein Test, zuerst rot. Dazu Einstellungen, Textkataloge und die Schema-Stufe an einer vorhandenen Datenbank der Stufe 3; am Ende die ganze Testreihe.

## Definition of Done

- Alle Kriterien durch Tests belegt, ganze Testreihe grün.
- Der Dienst wurde einmal gegen den Ersatz-Server gestartet; `/api/konten` und `/api/unterhaltungen` zeigen das Ergebnis.
- `docs/umsetzung.md`, `docs/kanaele.md`, `docs/datenmodell.md` und `docs/offene-entscheidungen.md` (Änderungen erst nach der Messung) sind nachgezogen.
- Der Verzug am echten Konto ist als offen vermerkt (#36).

## Nicht hier

Abgleich mit Personen (#36), lesende Adresse für Kontakte (#36), Seiten (#5), echter Betrieb (#10).
