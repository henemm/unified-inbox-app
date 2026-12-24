---
entity_id: personen
type: feature
created: 2026-12-23
updated: 2026-12-23
status: umgesetzt
workflow: personen
version: "1.0"
tags: [personen, kennungen, vorschlaege, zusammenfuehren, verlauf, speicher, regeln]
---

# Personen, Mini-CRM (Issue #4, Paket 3)

## Purpose

Aus Absendern und Empfängern werden von selbst Personen. Eine Person bündelt ihre Kennungen über alle Kanäle, trägt Notiz, Merkmale und das Kennzeichen „Nicht für Claude“, zeigt ihre Kontakt-Geschichte und was offen ist. Was der Dienst nur vermutet, schlägt er vor; wirksam wird es erst, wenn der Betreiber zustimmt. Jede Zusammenführung lässt sich wieder trennen.

## Source

- Issue #4, `docs/datenmodell.md` (Personen und Kennungen), `docs/produkt.md` (Mini-CRM)
- Stand der Technik nach Paket 1: `docs/umsetzung.md`

## Festlegungen

- Regeln ohne Datenhaltung stehen in `inbox/regeln.py` und werden ohne Datenbank und ohne Netz getestet. `inbox/speicher.py` wendet sie an.
- Schema-Stufe (neu, angehängt): Vorschläge mit Belegen, Zusammenführungen, in Signaturen genannte Nummern, Markierung „ich warte“, an `personen` die Spalten `aufgegangen_in` und `namensschluessel`, die Sicht `verborgene_personen`.
- Eine Zusammenführung löscht nichts: Die aufgenommene Person bleibt als Zeile erhalten (`aufgegangen_in`), nur ihre Kennungen wandern. Darum ist das Trennen vollständig.
- Wer darf was: Personen ändern, zuordnen, zusammenführen, trennen, vergessen und Vorschläge entscheiden darf nur der Betreiber (`wer = "ich"`). Claude darf allein eine Zusammenführung vorschlagen, und nur mit Beleg.
- Die Schnittstelle bekommt nur lesende Adressen. Schreibende Adressen kommen mit der Anmeldung (Paket 4); die Handlungen dafür stehen im Speicher bereit.
- Einstellungen: `INBOX_ANTWORTFRIST_STUNDEN` (Vorgabe 24) und `INBOX_OFFEN_TAGE` (Vorgabe 90).

## Scope

### In diesem Paket

Einheitliche Schreibweise auch für Profile; Personen entstehen von selbst; sichere Zuordnung; Vorschläge des Dienstes und von Claude; Bestätigen und Verwerfen; Zusammenführen und Trennen; Kennung zuordnen und lösen; Notiz, Merkmale, „Nicht für Claude“; „Wartet auf mich“, „Ich warte“; Kontakt-Geschichte; Verlauf; „Person vergessen“; lesende Adressen der Schnittstelle.

### Nicht in diesem Paket

Seiten der Web-App und schreibende Adressen (Paket 4), Werkzeuge des Konnektors (Paket 5), Teilnehmer von Terminen zu Personen (Paket 6), Einschätzungen „erledigt“ und Zusagen (Paket 5), „Funkstille“ (braucht eine Produktentscheidung, was „länger als gewünscht“ heißt).

## Acceptance Criteria

### Schreibweise (Regeln)

- **AC-01:** Eine Kennung von WhatsApp, Signal oder iMessage, die eine vollständige Telefonnummer ist (mit `+`, bei WhatsApp auch `<Ziffern>@s.whatsapp.net`), wird zur Art `telefon` im internationalen Format; eine iMessage-Kennung, die eine Mailadresse ist, zur Art `mail`. So ist „gleiche Nummer“ über alle Kanäle dieselbe Kennung. Alles andere bleibt Profil.
- **AC-02:** Ein LinkedIn-Profil als Adresse (`…linkedin.com/in/<name>/`) wird zum Namen des Profils, klein geschrieben; andere Werte bleiben, wie die Quelle sie nennt.

### Personen entstehen

- **AC-03:** GIVEN eine Nachricht in einer Unterhaltung der Art `direkt` oder `gruppe` / WHEN sie aufgenommen wird / THEN hat danach jede beteiligte Kennung ohne Person eine eigene Person (Name der Quelle, sonst der Wert; Stand der Zuordnung `sicher`).
- **AC-04:** Keine Person entsteht für Rundschreiben und automatische Unterhaltungen, für Absender ohne Antwortmöglichkeit (`noreply@…`, `mailer-daemon@…` und ähnliche), für eigene Kennungen, für eine vergessene Kennung und für nicht ausgewählte Gruppen.
- **AC-05:** Schreibt dieselbe Adresse oder Nummer wieder, auch in anderer Schreibweise oder über einen anderen Kanal, gehört die Nachricht zur selben Person; es entsteht keine zweite.
- **AC-06:** `personen_abgleichen` holt für vorhandene Daten nach, was beim Aufnehmen geschieht (Personen, Signaturen, Vorschläge); zweimal ändert nichts.

### Vorschläge

- **AC-07:** Der Dienst schlägt eine Zusammenführung vor bei gleichem Namen (mindestens zwei Wörter; Reihenfolge, Groß- und Kleinschreibung, Titel und Akzente sind egal), wenn die Signatur einer eingehenden Nachricht eine Nummer nennt, die zu einer anderen Person gehört (Beleg: die Nachricht), und bei Mailadressen, die sich nur im Zusatz hinter `+` unterscheiden. Die Reihenfolge, in der die Nachrichten eintreffen, ist dafür egal.
- **AC-08:** Ein Vorschlag ändert nichts an den Personen: Beide bleiben getrennt, bis der Betreiber zustimmt.
- **AC-09:** Verwerfen gilt für das Paar: Der Dienst schlägt es nicht wieder vor, aus keinem Grund, und Claude bekommt bei einem neuen Vorschlag dafür eine Ablehnung.
- **AC-10:** Claude kann eine Zusammenführung nur mit mindestens einem Beleg vorschlagen (`beleg_fehlt`); Personen und Belege müssen für Claude sichtbar sein (`unbekannt`, `beleg_unbekannt`).
- **AC-11:** Solange ein offener Vorschlag eine Person mit einer Person „Nicht für Claude“ verbindet, bleibt auch sie für Claude verborgen, mit allen ihren Unterhaltungen (im Zweifel wird nicht ausgeliefert).

### Zusammenführen und Trennen

- **AC-12:** Zusammenführen: Die Kennungen der einen Person gehören danach der anderen (Stand `bestaetigt`); Merkmale werden vereinigt, Notizen aneinandergehängt, „Nicht für Claude“ gilt, wenn es an einer der beiden stand. Offene Vorschläge für das Paar gelten als angenommen.
- **AC-13:** GIVEN eine falsche Zusammenführung / WHEN sie zurückgenommen wird / THEN stehen beide Personen wieder da wie vorher: dieselben Nummern, Namen, Notizen, Merkmale, Kennzeichen, Kennungen mit ihrem alten Stand; an Nachrichten, Unterhaltungen und Terminen hat sich nichts geändert. Das Paar gilt als verworfen.
- **AC-14:** Was der Betreiber nach der Zusammenführung an der Person geändert hat (Notiz, Merkmal, Kennzeichen ausdrücklich gesetzt), bleibt beim Trennen bei ihr.
- **AC-15:** Eine einzelne Kennung lässt sich lösen; kommt sie in Unterhaltungen vor, wird sie wieder ein eigener Kontakt, und das Paar gilt als verworfen. Eine Kennung lässt sich einer Person zuordnen (Stand `bestaetigt`), wenn sie niemandem gehört.

### Pflege

- **AC-16:** `person_aendern` setzt Name, Notiz (höchstens 10 000 Zeichen), Merkmale (frei, höchstens 30 je Person, je höchstens 40 Zeichen; die Schreibweise eines schon benutzten Merkmals gilt weiter) und „Nicht für Claude“. Ohne Änderung zählt der Stand nicht weiter.
- **AC-17:** Jede dieser Handlungen lehnt alle außer dem Betreiber ab (`nur_ich`).

### Offenes und Geschichte

- **AC-18:** „Wartet auf mich“: direkte Unterhaltung, letzte Nachricht eingehend und älter als die Frist. „Ich warte“: letzte Nachricht ausgehend und enthält eine Frage (zitierte Zeilen und Adressen zählen nicht) oder ist als wartend markiert. Beides nur, solange die letzte Nachricht nicht älter ist als `INBOX_OFFEN_TAGE`. Eine neue Nachricht hebt die Markierung auf.
- **AC-19:** Die Kontakt-Geschichte einer Person sind alle Unterhaltungen über alle Kanäle, an denen eine ihrer Kennungen beteiligt ist, neueste zuerst, in Abschnitten; die Person nennt ersten und letzten Kontakt, Kanäle und Anzahl.
- **AC-20:** Für Claude fehlen in allen Listen und Zählungen: verborgene Personen, Personen ohne eine für Claude sichtbare Unterhaltung, Kennungen, die nur in Verborgenem vorkommen, und alles aus verborgenen Unterhaltungen.

### Verlauf und Vergessen

- **AC-21:** Jede Änderung an Person, Zuordnung und Zusammenführung steht im Verlauf (wer, wann, was). Der Text einer Notiz steht dort nicht.
- **AC-22:** „Person vergessen“ löscht die Person samt Notiz, Merkmalen, Einordnungen zur Person, Vorschlägen, Zusammenführungen und ihrem Verlauf. Die Nachrichten bleiben; ihre Kennungen haben keine Person mehr und bekommen von selbst keine neue.

### Schnittstelle

- **AC-23:** Lesend: Person mit Kontakt und Offenem, Verlauf einer Person, Unterhaltungen einer Person, „Wartet auf mich“, „Ich warte“, Vorschläge, Merkmale. Alles hinter der Prüfung des Zugangs.

### Nach der unabhängigen Prüfung ergänzt

- **AC-24:** Mehrere Zusammenführungen werden nur in umgekehrter Reihenfolge zurückgenommen, auch bei demselben Ziel. Eine Kennung, die mit einer Zusammenführung kam, wird nicht einzeln gelöst.
- **AC-25:** „Nicht für Claude“ geht nicht verloren: nicht beim Lösen einer Kennung, nicht beim Trennen, nicht beim Vergessen (die Nachrichten einer vergessenen ausgenommenen Person bleiben für Claude verborgen).
- **AC-26:** Offene und verworfene Vorschläge einer Person, die in einer anderen aufgeht, gelten solange auch für diese.
- **AC-27:** Für Claude gibt es keinen Vorschlag, dessen Belege es nicht sehen darf; der Verlauf nennt Claude keine Einzelheiten.
- **AC-28:** Auch Konten, eigene Kennungen und die Auswahl von Gruppen legt nur der Betreiber fest.

## Prüfung

- Regeln: `tests/test_regeln.py`, ohne Datenbank und ohne Netz.
- Speicher: `tests/test_personen.py`; der Test zum vollständigen Zurücknehmen vergleicht alle Tabellen vor und nach.
- Unabhängige Prüfung durch eine zweite Sitzung gegen diese Spec.
