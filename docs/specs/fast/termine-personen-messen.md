---
entity_id: termine-personen-messen
type: feature
created: 2026-12-24
updated: 2026-12-24
status: entwurf
workflow: termine-personen-messen
version: "1.0"
tags: [termine, personen, messung, probe]
---

# Mini-Spec: Messen, wie viele Termine eine erkennbare Person haben (Issue #105)

## Purpose

Vor dem Bau der Seiten „Meets“ und „Termin“ soll feststehen, wie viele Termine der Dienst mit mindestens einer anderen, erkennbaren Person verbinden kann, getrennt nach dem Weg, auf dem er sie erkennt. Gebaut wird nur das Messwerkzeug, geprüft mit erfundenen Daten; der Lauf an echten Daten folgt nach #107 und nur mit Freigabe des Betreibers.

## Source

- **Neu:** `docs/context/proben/termine_personen.py` (Probe, kein Teil des Dienstes).
- **Tests:** `tests/test_proben_termine.py` (nur erfundene Daten).
- Vorbilder: `docs/context/proben/abgleich.py` (Form einer Probe, nur Zahlen), `inbox/speicher.py` (Tabellen `termine`, `teilnehmer`, `herkunft`, `kennungen`, `nachrichten`, `empfaenger`), `inbox/regeln.py` (`namensschluessel`).

## Festlegungen

| Thema | Festlegung |
|---|---|
| Aufruf | `python docs/context/proben/termine_personen.py <Pfad der Datenbank> [--stichtag JJJJ-MM-TT]`; ohne Stichtag gilt heute (UTC). Die Datei wird nur lesend geöffnet (`file:…?mode=ro`, URI); Schreiben ist damit ausgeschlossen. |
| Gezählte Termine | einmalig (`folge = ''`), nicht ganztags, nicht abgesagt. Kommend: `beginn` ≥ Stichtag, sonst vergangen. Serien, ganztägige und abgesagte Termine werden nur als Gesamtzahl ausgewiesen. |
| Externe Person | eine Kennung mit `eigen = 0`. Gezählt wird ein Termin, wenn ein Weg mindestens eine solche Kennung liefert. |
| Weg 1 Kalender | Veranstalter (`veranstalter_id`) oder Teilnehmer mit `quelle = 'kalender'`. |
| Weg 2 Einladung | Herkunft mit `grundlage = 'einladung'`, `wer = 'dienst'`, Stufe nicht `verworfen`: Absender und Empfänger dieser Nachricht. Teilnehmer mit `quelle = 'einladung'` zählen nicht zusätzlich (siehe Klarstellungen). |
| Weg 3 Name im Titel | Der Titel enthält, als Wortfolge nach `regeln.namensschluessel`, den Namensschlüssel einer Person mit mindestens zwei Wörtern im Namen, die mindestens eine nicht eigene Kennung hat. Namen aus einem Wort (etwa nur ein Vorname) werden zusätzlich gemessen und als eigene Zahl „nur Vorname im Titel“ ausgewiesen, nicht in Weg 3 und nicht in „Regeln gesamt“, weil sie oft trügen; so zeigt die Messung beide Werte, und ob der einwortige Name zählt, kann danach entschieden werden. |
| Regeln gesamt | Vereinigung von Weg 1 bis 3; sie steht vor Weg 4. |
| Weg 4 Claude | Herkunft mit `wer = 'claude'` oder von Claude vermutet und vom Betreiber bestätigt (`grundlage != 'einladung'`, Stufe `vermutet` oder `bestaetigt`): Absender und Empfänger der Belegnachricht. Ausgewiesen wird, wie viele Termine Weg 4 zusätzlich zu den Regeln bringt. |
| Gruppierung | je Konto (Kurzname, Kanal) und gesamt; je Gruppe kommend und vergangen getrennt. |
| Ausgabe | nur Zahlen und Kurznamen der Konten: Termine gesamt, je Weg, Regeln gesamt, zusätzlich durch Claude, ohne Person; dazu Anteile in Prozent. Keine Titel, Namen, Adressen oder Kennungen. Einzelwerte des echten Laufs kommen in die nicht öffentlichen Unterlagen, ins Repo nur die Folgerung. |

## Scope

Nur die Probe und ihre Tests; der Dienst bleibt unverändert. Höchstens 200 Zeilen Code in der Probe.

## Acceptance Criteria

- **AC-1:** Given eine Datenbank mit erfundenen einmaligen Terminen, je einer mit externem Teilnehmer aus dem Kalender, mit Einladungs-Mail, mit bekanntem Namen im Titel und ohne Person / When die Probe läuft / Then zählt sie je Weg genau die passenden Termine und „ohne Person“ genau den letzten.
- **AC-2:** Given ein Termin, dessen einzige Teilnehmer und Veranstalter eigene Kennungen sind / When die Probe läuft / Then zählt er auf keinem Weg und erscheint unter „ohne Person“.
- **AC-3:** Given Serien-, ganztägige und abgesagte Termine / When die Probe läuft / Then fehlen sie in allen Wegen und stehen nur in ihrer jeweiligen Gesamtzahl.
- **AC-4:** Given Termine vor und nach dem Stichtag / When die Probe mit `--stichtag` läuft / Then stehen sie getrennt unter „kommend“ und „vergangen“, je Konto und gesamt.
- **AC-5:** Given ein Termin, den Kalender und Einladung beide abdecken, und einer, den nur eine Vermutung von Claude abdeckt / When die Probe läuft / Then zählt der erste in „Regeln gesamt“ einmal, und „zusätzlich durch Claude“ zählt nur den zweiten; eine verworfene Herkunft zählt auf keinem Weg.
- **AC-6:** Given ein Titel mit dem Namen einer Person ohne nicht eigene Kennung / When die Probe läuft / Then zählt der Termin auf keinem Weg; ein zweiwortiger Name zählt in Weg 3 auch mit anderer Schreibweise (Groß-/Kleinschreibung, Umlaut) laut `namensschluessel`.
- **AC-8:** Given ein Titel, der nur den einwortigen Namen einer bekannten Person enthält / When die Probe läuft / Then steht der Termin in der eigenen Zahl „nur Vorname im Titel“, aber weder in Weg 3 noch in „Regeln gesamt“.
- **AC-7:** Given eine beliebige Datenbank / When die Probe läuft / Then ist die Datei danach Byte für Byte unverändert, und die Ausgabe enthält keinen Titel, keinen Personennamen und keine Kennung aus den Daten.

## Was darf sich nicht ändern

- Der Dienst und sein Speicher: keine Datei unter `inbox/` wird geändert.
- Die Datenbank, die gemessen wird (nur lesend geöffnet).

## Test Plan

Inline beim Bauen (Fast Track), je Kriterium mindestens ein Test, zuerst rot, in `tests/test_proben_termine.py`: Die Datenbank wird mit erfundenen Daten über den echten `Speicher` gefüllt (Konten, Mails mit Termin-Kennung, Termine mit Teilnehmern, eine Herkunft von Claude), danach die Probe als Funktion aufgerufen und ihre Zahlen geprüft; AC-7 vergleicht die Prüfsumme der Datei vor und nach dem Lauf und durchsucht die Ausgabe nach den erfundenen Namen und Titeln. Dazu der Lauf der Proben- und Kalender-Tests.

## Definition of Done

- Alle Kriterien durch Tests belegt, betroffene Tests grün.
- Die Probe wurde an einer Datenbank mit erfundenen Daten von der Befehlszeile ausgeführt und gibt nur Zahlen aus.
- Im Issue steht, wie der echte Lauf nach #107 abläuft (vor und nach #106); `docs/umsetzung.md` nennt die Probe.

## Nicht hier

Der Lauf an echten Daten (nach #107, Freigabe des Betreibers), die Folgerung daraus, der Bau der Seiten „Meets“ und „Termin“, neue Wege zur Person (etwa Zuordnung durch den Betreiber im Termin).

## Klarstellungen

- **Weg 2 (Tech Lead, 2026-12-24, nach der Gegenprüfung):** Weg 2 zählt nur über die Herkunft (`grundlage = 'einladung'`, `wer = 'dienst'`, Stufe nicht `verworfen`). Teilnehmer mit `quelle = 'einladung'` zählen nicht zusätzlich, weil sie nach einer verworfenen Einladung stehen bleiben und sonst AC-5 verletzen würden.
- **Bekannte Verzerrung:** Bestätigt der Betreiber eine Vermutung von Claude, bevor die echte Einladung eintrifft, bleibt die Herkunft eine bestätigte Vermutung; der Termin zählt dann unter „zusätzlich durch Claude“ statt in Weg 2. Die Gesamtzahl stimmt; der Bericht des echten Laufs nennt das.
