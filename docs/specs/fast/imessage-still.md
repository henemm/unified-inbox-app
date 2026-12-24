---
entity_id: imessage-still
type: feature
created: 2026-12-23
updated: 2026-12-23
status: entwurf
workflow: imessage-still
version: "1.0"
tags: [imessage, stille, zustand, texte]
---

# iMessage: „iMac meldet sich nicht“ sichtbar (Issue #47, Paket 10b, Teil von Epic #11)

## Approval

- [ ] Approved

## Purpose

Meldet sich der iMac über die eingestellte Frist nicht mehr, steht das iMessage-Konto auf „gestört“ mit dem Grund „still“, statt scheinbar ruhig weiterzulaufen. Das nächste Lebenszeichen (jeder gültige Stapel, auch ein leerer; 10a) hebt die Störung von selbst auf.

## Source

- **Geändert:** `inbox/regeln.py` (Grund `still`), `inbox/einstellungen.py` und `betrieb/einstellungen.beispiel` (Frist), `inbox/annahme_imessage.py` (Prüfung und Prüfaufgabe), `inbox/texte_de.py`, `inbox/texte_en.py`, `tests/test_annahme_imessage.py` (neue Tests).
- **Gelesen:** `inbox/speicher.py` (`konto`, `konto_zustand_setzen`, `letzter_abruf`), `inbox/konnektor.py` (zeigt `stoerung.<grund>`).

## Festlegungen

| Thema | Festlegung |
|---|---|
| Frist | Einstellung `INBOX_ANNAHME_STILLE_MINUTEN`, Standard 30, erlaubt 1 bis 10 080. Der iMac schiebt im Minutentakt (10c); 30 Minuten verzeihen kurze Ruhezustände. |
| Prüfung | Reine Funktion `stille_pruefen(speicher, konto_id, frist, jetzt)`: Steht das Konto auf „läuft“ und liegt `letzter_abruf` länger als die Frist zurück, wird es „gestört“ mit Grund `still`. Alles andere bleibt unberührt. |
| Noch nie gemeldet | Ein Konto ohne `letzter_abruf` („neu“) wird nie „still“: Solange der iMac noch nicht eingerichtet ist, gibt es keine Störung. |
| Andere Zustände | „gestört“ aus anderem Grund und „angehalten“ bleiben, wie sie sind. „Still“ überschreibt nichts. |
| Aufheben | Keine eigene Logik: Der nächste gültige Stapel setzt das Konto über `konto_zustand_setzen("laeuft")` zurück (10a, AC-17). |
| Prüfaufgabe | Läuft mit dem Annahmeweg (nur wenn er eingestellt ist), im Abstand von einer Minute, endet mit dem Dienst. Ein Fehler in einem Durchlauf beendet die Aufgabe nicht. |
| Sichtbar | Über den bestehenden Weg: „gestört seit …“ plus Text zum Grund (Quellenstand des Konnektors). Keine neue Seite. |
| Protokoll | Beim Wechsel eine Zeile mit der Art („still“), ohne Namen oder Adressen. |

### Neuer Text (de / en)

| Schlüssel | de | en |
|---|---|---|
| `stoerung.still` | Der iMac meldet sich nicht mehr. Bitte prüfen, ob er eingeschaltet und im privaten Netz erreichbar ist und das Programm läuft. | The iMac has stopped reporting in. Please check that it is switched on, reachable on the private network, and that the program is running. |

## Scope

### Estimated Changes

- Dateien: 6 (App-Code in 4, dazu Textkataloge und Beispiel), etwa +50 Zeilen App-Code.

### Nicht in diesem Paket

Programm auf dem iMac (10c), Hintergrunddienst und Anleitung (10d), Hinweis in „Heute“ (Paket 8).

## Acceptance Criteria

- **AC-1:** GIVEN das Konto läuft und `letzter_abruf` liegt länger als die Frist zurück / WHEN die Prüfung läuft / THEN steht es auf „gestört“ mit Grund `still`.
- **AC-2:** GIVEN `letzter_abruf` liegt innerhalb der Frist / WHEN die Prüfung läuft / THEN bleibt das Konto „läuft“.
- **AC-3:** GIVEN das Konto ist „neu“ (nie gemeldet) / WHEN die Prüfung läuft / THEN bleibt es „neu“.
- **AC-4:** GIVEN das Konto ist aus anderem Grund gestört oder angehalten / WHEN die Prüfung läuft / THEN ändert sich nichts (Grund und „seit“ bleiben).
- **AC-5:** GIVEN das Konto ist „still“ / WHEN ein gültiger Stapel (auch leer) kommt / THEN steht es wieder auf „läuft“; `zustand_grund` ist leer.
- **AC-6:** GIVEN das Konto ist „still“ und die Prüfung läuft erneut / THEN bleibt „gestört seit“ unverändert.
- **AC-7:** GIVEN der Konnektor liest die Quellen / WHEN das iMessage-Konto „still“ ist / THEN erscheint der Text von `stoerung.still` in der gewählten Sprache.
- **AC-8:** GIVEN die Einstellung fehlt / WHEN die Einstellungen geladen werden / THEN gilt 30 Minuten; ungültige Werte (0, Text, zu groß) verhindern den Start; die Einstellung steht im Beispiel.
- **AC-9:** GIVEN der Annahmeweg läuft / WHEN der Dienst startet / THEN läuft die Prüfaufgabe und stoppt mit dem Dienst; ein Fehler in einem Durchlauf beendet sie nicht.
- **AC-10:** GIVEN beide Textkataloge / THEN haben sie `stoerung.still` (der bestehende Test über alle Gründe).
