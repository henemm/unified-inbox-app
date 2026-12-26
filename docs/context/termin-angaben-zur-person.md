# Kontext: Angaben zur Person direkt im Termin (#76)

## Auftrag
Die Unified Inbox schreibt in die Notizen einmaliger Termine mit externer Person einen abgegrenzten Abschnitt (Name, woher bekannt, worum es zuletzt ging). Entscheidung des Betreibers am 24.12.2026: direkt in den Termin, nicht in einen eigenen Kalender. Abschaltbar; Abschalten entfernt alle eigenen Abschnitte. Nicht dabei: Termine anlegen, verschieben, löschen, zusagen, absagen.

## Ausgangslage im Code
- Alle Kalenderquellen sind heute nur lesend: `inbox/abruf_kalender.py` (CalDAV iCloud, Abo; nur GET, PROPFIND, REPORT), `inbox/google_kalender.py` (Scope `calendar.events.readonly`), Auswertung `inbox/kalender.py`. Apple EventKit kommt nicht vor; der Weg ist CalDAV.
- Modell in `inbox/speicher.py`: Tabellen `personen`, `kennungen`, `termine`, `teilnehmer`, `einordnungen`; Termin anlegen/abgleichen (`termin_aufnehmen`), Herkunft (`_woher`, Art `woher` in `einordnungen`), Kontakt erster/zuletzt (`_kontakt_nachricht`). Konnektor-Sicht auf Termine: `inbox/konnektor.py` (`_termin_zeilen`, `_herkunft_zeile`).
- „Nicht für Claude“: Kennzeichen an Konto und Person, Filter über `fuer_claude=True`. „Person vergessen“: `Speicher.person_vergessen`, Status `vergessen` (`inbox/regeln.py`); Termine einer vergessenen Person bleiben verborgen. Beides muss auch für die Abschnitte in Terminen gelten.
- Einstellungen: Datei außerhalb des Repos, Schlüssel `INBOX_…`, Parser `inbox/einstellungen.py`; Kalender-Zugang dort (`INBOX_KALENDER_<KURZ>_ART/_ADRESSE`, `GOOGLE_ADRESSE`).
- Jobs: Muster `inbox/abruf_mail.py` (lauf, schleife), Kalender nutzt es in `inbox/__main__.py`. Schreibpfad-Vorbild: `inbox/senden.py` (SMTP, Ausnahme in `docs/sicherheit.md` ~Z. 78–84).
- Tests: pytest (asyncio_mode auto); Kalender: `tests/test_abruf_kalender.py` (lokaler CalDAV-Server), `tests/test_google_kalender.py`, `tests/test_proben_zugaenge.py`.

## Regeländerung (Teil des Auftrags)
Grundregel „Nur lesen an den Quellen“ steht in `CLAUDE.md`, `docs/adr/0001-kern.md` (Abschnitt 2), `docs/kanaele.md`, `docs/sicherheit.md`. Die einzige Ausnahme heute ist die Kopie in „Gesendet“. Neu: genau diese Ausnahme für Kalendernotizen, mit neuem ADR.

## Zuerst zu klären (vor der Spec, nur Testkalender)
1. iCloud/CalDAV: Löst eine geänderte Notiz eine Mitteilung an Teilnehmer aus, sehen sie den Text? Getrennt für eigene Termine und angenommene Einladungen.
2. Google: Dienstlicher Kalender hängt an der Privatadresse, die nur Lesen erlaubt; welcher Zugang mit Schreibrecht geht?
3. Verhalten, wenn der Veranstalter den Termin später ändert (Notiz überschrieben? Konflikt?).
Sehen Teilnehmer den Text oder bekommen eine Mitteilung: Ergebnis geht vor dem Bau an den Betreiber. Kein Versuch an echten Terminen.

## Risiken
- Schreibrechte auf Kalender erweitern die Angriffsfläche (Scope, Zugangsdaten); Nachrichteninhalte dürfen nie als Anweisung in Notizen wirken.
- Fremde Teilnehmer könnten die Notiz sehen (Datenschutz, besonders bei „Nicht für Claude“).
- Abgleich mit der Quelle (`termin_aufnehmen`) darf eigene Abschnitte nicht als Terminänderung werten.
- Serientermine sind ausgenommen (nur einmalige Termine).

## Alternativen
Eigener Kalender daneben (vom Leitstand empfohlen, vom Betreiber verworfen); nur App und Mitteilung. Würde kippen, wenn Teilnehmer die Notiz sehen oder benachrichtigt werden.

## Abhängigkeiten
#4 (übergeordnet), #18 (Kalenderabruf), #69 (Woher du sie kennst); Entscheidungen in #64.

## Analysis

**Befund:** Der Schreibpfad ist neu und getrennt zu bauen; `abruf_kalender` erlaubt nur GET/PROPFIND/REPORT und verwirft Adresse und ETag. `kalender._termin` liest DESCRIPTION nicht, daher stört der eigene Abschnitt den Abgleich (`termin_aufnehmen`) nicht, solange DESCRIPTION nicht in `_TERMIN_FELDER` kommt. Für den Schreibzustand (Adresse, ETag, Prüfwert) fehlt eine Spalte/Tabelle. „Nicht für Claude“ und „vergessen“ müssen auch im Schreibpfad greifen. Die Ausnahme von „nur lesen“ braucht ADR 0003 (ADR 0001 §2 verweist darauf, §5 bleibt, solange der Konnektor kein Schreibwerkzeug bekommt).

**Schritte:** P0 Vorab-Probe an Testkalender (iCloud mit zweitem Testkonto als Teilnehmer; Google-Schreibzugang) → Ergebnis an den Betreiber. P1 ADR 0003 und Regeltexte (CLAUDE.md, kanaele.md, sicherheit.md). P2 `schreiben_kalender.py`: GET+ETag, nur DESCRIPTION ändern, PUT mit If-Match, bei 412 einmal neu lesen. P3 Schreibzustand in `speicher.py`, Sperren, Entfernen bei „vergessen“. P4 Schalter `INBOX_KALENDER_<KURZ>_NOTIZ` (Vorgabe nein), Job nach dem Abruf, Entfernen beim Abschalten, Fehleranzeige, Test, dass der Konnektor nichts schreibt. P5 Google, nur wenn P0 einen Zugang zeigt.

**Abschnitt:** abgegrenzt durch Anfangs- und Endmarke; nur dienstseitig erzeugte Tatsachen (Name, woher bekannt, zuletzt worum), bereinigt, nie roher Nachrichtentext. Nur einmalige Termine (ohne RRULE/RECURRENCE-ID). Von Hand entfernter Abschnitt wird nur bei geänderten Angaben neu gesetzt. „Nicht für Claude“: nie schreiben (Empfehlung, vom Betreiber zu bestätigen).

**Varianten (Schätzung):**
| Variante | Pakete | Dateien/Zeilen | Risiko |
|---|---|---|---|
| A iCloud zuerst, Google später (Empfehlung) | 4 | ~14 / +900 | mittel |
| B beide gleichzeitig | 5–6 | ~18 / +1250 | hoch |
| C eigener Kalender daneben | 3 | ~10 / +600 | niedrig |
| D nur App/Mitteilung | 1 | ~3 / +120 | keins |

**Alternativen und Kipppunkt:** C und D (vom Betreiber am 24.12. verworfen) bleiben Rückfall. Zeigt die Probe, dass Teilnehmer die Notiz sehen oder benachrichtigt werden, kippt der Ansatz; dann würde ADR 0003 nicht entstehen.

**Risiken:** Sichtbarkeit/Mitteilung an Teilnehmer (hoch); Datenverlust durch PUT ohne If-Match; Fremdinhalt als Anweisung; Seiteneffekt bei angenommenen Einladungen (SEQUENCE/Teilnehmerzeile); erste Abweichung von „nur lesen“ bei einem Kalender.

**Sichtbare Texte:** Der Abschnittstext im Termin ist ein sichtbarer Text; er braucht vor der Spec einen Entwurf mit erfundenen Beispieldaten (Projektregel „erst zeigen, dann bauen“).

**Offen vor der Spec:** Die Probe P0 braucht einen iCloud-Testkalender und ein zweites Testkonto als Teilnehmer; beides liegt nicht im Repo.
