---
entity_id: termin-angaben-google-parallel
type: feature
created: 2026-12-26
updated: 2026-12-26
status: entwurf
workflow: termin-angaben-zur-person
version: "0.1"
tags: [kalender, google, schreiben, parallel-termin, konzept]
---

# Angaben zur Person im Google-Kalender: stummer Parallel-Termin (Konzept zu Issue #76)

Nur Konzept, noch nichts gebaut. Entscheidung des Betreibers vom 26.12.2026: Die Notiz im Originaltermin kommt für Google nicht in Frage, weil Gäste sie sähen. Die Inbox legt stattdessen im selben Kalender einen eigenen, für andere unsichtbaren und stummen Termin an, der die Angaben enthält. Das ersetzt für Google den CalDAV-Weg aus Paket P2; dieser bleibt für iCloud-Kalender, Schalter weiter aus. Entwurf der Darstellung: `docs/artifacts/termin-angaben-zur-person/google-parallel-entwurf.png`.

Quellen (Google, Stand 26.12.2026): [Events-Ressource](https://developers.google.com/workspace/calendar/api/v3/reference/events), [events.insert](https://developers.google.com/workspace/calendar/api/v3/reference/events/insert), [events.list](https://developers.google.com/workspace/calendar/api/v3/reference/events/list), [Extended properties](https://developers.google.com/workspace/calendar/api/guides/extended-properties), [Sync](https://developers.google.com/workspace/calendar/api/guides/sync), [Wiederkehrende Termine](https://developers.google.com/workspace/calendar/api/guides/recurringevents), [Scopes](https://developers.google.com/workspace/calendar/api/auth), Hilfe: [Kalender freigeben](https://support.google.com/calendar/answer/37082) und [Sichtbarkeit von Terminen](https://support.google.com/calendar/answer/34580).

## 1. Unsichtbar für andere

**Entscheidung:** Parallel-Termin ohne Gäste (`attendees` fehlt), `visibility=private`, `transparency=transparent`, Anlegen, Ändern und Löschen mit `sendUpdates=none`.

- Ohne Gäste gibt es keine Einladung und keine Mail; die Warnung der Referenz zu `none` (Termine könnten extern nicht ankommen) betrifft nur Gäste. Der Parallel-Termin gehört dem Betreiber allein.
- Laut Hilfe verbirgt „privat“ alle Einzelheiten vor allen außer dem Betreiber und Personen mit „Änderungen vornehmen und Termindetails sehen“ oder mehr; andere sehen einen Block „Belegt“. Wer nur „Änderungen vornehmen (private Termine als Frei/Belegt)“ hat, sieht einen privaten Termin, der **Belegt** ist, als Block und einen privaten Termin, der **Frei** ist, **gar nicht**. Genau deshalb ist `transparent` richtig: Der Parallel-Termin taucht für Frei/Belegt-Ansichten und die meisten Freigaben nicht auf.
- **Verbleibende Lücke:** Wer „Alle Termindetails sehen“ hat, bekommt laut Tabelle der Hilfe private Termine ebenfalls als Block „Belegt“ oder gar nichts angezeigt; der genaue Fall „privat und verfügbar“ steht dort nicht ausdrücklich. **Nicht belegt, Probe nötig** an einem Test-Google-Konto mit je einer Freigabestufe (nie am dienstlichen Kalender). Wer volle Bearbeitungsrechte hat (z. B. eine Assistenz), sieht den Parallel-Termin samt Angaben; das ist nicht zu verhindern (Frage an den Betreiber).
- Die Angaben stehen in Titel und Beschreibung, nicht in `extendedProperties.shared` (das wäre für Gäste sichtbar; ohne Gäste ohnehin ohne Wirkung).

## 2. Stumm

**Entscheidung:** `reminders={useDefault:false, overrides:[]}`, `transparency=transparent`, `eventType=default`. Keine Ortsangabe, kein Meet-Link, keine Anhänge.

- `transparent` entspricht „Verfügbar“ (Referenz): blockiert weder Frei/Belegt noch Terminvorschläge noch Buchungsseiten.
- `useDefault=false` ohne Überschreibungen: keine Erinnerung, auch nicht die Standarderinnerung des Kalenders.
- Nicht `focusTime`/`outOfOffice`: Diese Arten lehnen Einladungen automatisch ab und blockieren (Referenz, `eventType`); `eventType` ist nach dem Anlegen unveränderlich.

## 3. Darstellung

Drei Varianten im Entwurf (erfundene Daten, hell): **A** gleiche Zeit wie das Original, **B** kurzer Block (15 Minuten) ab Terminbeginn, **C** ganztägiger Eintrag oben.

- **Empfehlung B.** Die Angaben stehen zu dem Zeitpunkt da, an dem man sie braucht (Terminbeginn). A verengt das Original über die ganze Dauer; C bleibt weit weg vom Termin und wird bei vielen Terminen lang. Wie Google den Überlapp darstellt, ist nicht dokumentiert; **Probe am Test-Konto**, Rückfall C.
- **Titel:** `ⓘ ` plus bis zu zwei Namen, danach „+ n“. Die Namen stehen im Titel, damit die Wochenansicht reicht. Beschreibung: je Person eine Zeile „Woher, zuletzt“ aus dem bestehenden Abschnittsbau (`termin_notiz`) und als letzte Zeile der Hinweis „Von der Inbox angelegt, wird automatisch geändert.“ Titel und Beschreibung gehen durch dieselbe Bereinigung wie in P1 (keine Links, Adressen, Nummern).
- **Farbe:** eine feste Grafit-Farbe (`colorId` aus dem Endpunkt `colors`), damit der Parallel-Termin als „von der Inbox“ erkennbar ist.
- **Mac und iPhone:** Google Kalender zeigt privat und verfügbar nach Referenz und Hilfe wie beschrieben. Wie der Apple-Kalender mit Google-Konto (über die Konto-Synchronisierung) Titel, „Verfügbar“ und Beschreibung zeigt, ist **nicht belegt**, Probe am Test-Konto.

## 4. Zuordnung und Gleichlauf

- **Kennung:** Der Parallel-Termin bekommt eine feste, aus der Kennung des Originals abgeleitete `id` (Base32hex, a–v und 0–9, 5–1024 Zeichen, Vorgabe der Referenz). Ein zweiter Versuch mit derselben Kennung scheitert mit einem Konflikt, das schließt Dubletten bei wiederholtem Lauf aus. Die Referenz sagt aber, dass Kollisionen bei verteilter Anlage nicht sicher erkannt werden; deshalb zusätzlich `extendedProperties.private`: `inbox_parallel=1` und `inbox_original=<Kennung des Originals>`. Gesucht wird über `events.list` mit `privateExtendedProperty` (die Suche geht nicht zusammen mit `syncToken`, daher getrennter Lauf).
- **Verschoben:** Der Abruf liest die Originale ohnehin; ändert sich Beginn oder Ende, setzt der Job den Parallel-Termin per `events.patch` nach.
- **Abgesagt oder gelöscht:** Das Original hat `status=cancelled` (kommt bei Abruf mit Sync oder `showDeleted`) oder fehlt im Fenster; der Parallel-Termin wird gelöscht. Hat der Betreiber den Termin abgelehnt (`responseStatus=declined`), gilt er als abgesagt.
- **Gäste geändert:** Der Abschnitt wird neu gebaut; stimmt der Prüfwert (wie in P1), wird nichts geschrieben.
- **Serientermine:** Je **Instanz** im Fenster (nächste 14 Tage, `singleEvents=true`) ein eigener Parallel-Termin ohne Wiederholungsregel, mit der Instanzkennung des Originals. Grund: Die Referenz warnt, dass eine strengere Sichtbarkeit bei einer Instanz die ganze Serie betrifft; der Parallel-Termin hat keine Serie und ist davon frei. Fällt eine Instanz weg, fällt ihr Parallel-Termin weg.
- **Betreiber löscht den Parallel-Termin:** Er bleibt weg. Die feste Kennung bleibt vergeben (`events.get` liefert `cancelled`), die Inbox legt ihn nicht neu an und merkt „vom Betreiber entfernt“ im Schreibzustand. Das ist der Wille des Betreibers.
- **Betreiber ändert ihn:** Weicht das ETag von dem ab, das die Inbox zuletzt geschrieben hat, behandelt sie ihn als „vom Betreiber geändert“ und überschreibt ihn nicht mehr (wie das veraltete ETag in P2).

## 5. Welche Termine

**Entscheidung:** Nur Termine im Fenster (jetzt bis 14 Tage), nicht abgesagt, nicht abgelehnt, mit mindestens einem Gast oder Veranstalter, der nicht der Betreiber ist und dessen Person die Inbox kennt (nicht „Nicht für Claude“, nicht vergessen). Gleiche Regel wie P1/P2 (`notiz_job._personen`, externe Kennungen über die eigenen Adressen des Betreibers). Ohne bekannte Person und für rein interne Termine entsteht nichts. Die Inbox kennt „intern“ heute nur über die eigenen Kennungen; ob Kollegen derselben Firma zählen sollen, ist eine Frage an den Betreiber.

## 6. Berechtigung

**Entscheidung:** `https://www.googleapis.com/auth/calendar.events.owned` (lesen, anlegen, ändern, löschen auf Kalendern, die dem Betreiber gehören). Die Referenz von `events.insert`/`patch` nennt als zulässig `calendar`, `calendar.events`, `calendar.events.owned` und `calendar.app.created`; `.owned` ist der engste, der den Hauptkalender umfasst. Der Bereich ersetzt `calendar.events.readonly`, ein zweiter Bereich ist nicht nötig.

- Folge: neue Einwilligung des Betreibers und neuer Erneuerungsschlüssel über die vorhandene Anmeldehilfe (`inbox/google_kalender.py`, `BEREICH` und Anmelde-URL ändern, `docs/betrieb.md`). Bis dahin liest der Abruf mit dem alten Schlüssel weiter; der Schreibjob meldet bei 403 den Kurzcode `recht` und tut sonst nichts.
- Ob die Verwaltung des dienstlichen Kontos Apps mit Schreibbereich zulässt, lässt sich von außen nicht feststellen; Frage an den Betreiber, notfalls an die Verwaltung.

## 7. Regel „Nur lesen an den Quellen“

**Entscheidung (ADR 0003, `docs/sicherheit.md`, `docs/architektur.md`, `CLAUDE.md`, `docs/adr/0001-kern.md`, `docs/kanaele.md`):** Die Inbox ändert nie fremde Termine. Ausnahmen sind genau zwei: das Ablegen in „Gesendet“ und eigene Parallel-Termine, erkennbar an `inbox_parallel=1` im privaten Merker.

- **Technische Sperre:** Vor jedem Ändern oder Löschen liest das Schreibmodul den Termin per `events.get` und verweigert, wenn der Merker fehlt oder `inbox_original` nicht zur Kennung passt. Das Schreibmodul kann nur anlegen, `patch` und `delete` auf solche Termine; der Konnektor bindet es nicht ein und bekommt kein Schreibwerkzeug.
- **Ausschalter:** Schalter je Kalender (`…_PARALLEL`, Vorgabe `nein`). Bei `nein` entfernt der Job alle Parallel-Termine des Kalenders (Suche über `privateExtendedProperty=inbox_parallel=1`, ohne Zeitgrenze) und löscht den Schreibzustand. Wird der Kalender aus den Einstellungen gestrichen, bleiben die Parallel-Termine stehen; `docs/betrieb.md` verlangt: erst Schalter `nein`, dann streichen.
- **Vollständiges Entfernen:** zusätzlich ein Handgriff „Parallel-Termine entfernen“ im Setup, der dieselbe Suche nutzt.

## 8. Risiken und eine echte Alternative

- **Datenschutz:** Namen, Herkunft und letztes Thema von Kontakten liegen im dienstlichen Kalender und damit bei dessen Betreiber (Verwaltung, Sicherung). Frage an den Betreiber.
- **Sichtbarkeit bei hohen Rechten** (Assistenz, volle Freigabe) und die genaue Anzeige bei „privat und verfügbar“: Probe am Test-Konto, vor jedem Einschalten am dienstlichen Kalender.
- **Anzeige am Mac und iPhone:** nur an einem Test-Konto prüfbar.
- **Leichter Mehraufwand im Kalender:** zusätzliche graue Blöcke; Rückfall ist der Schalter.
- **Schreibfehler:** laufen als Kurzcode im Schreibzustand und lassen den Abruf grün (wie P2).
- **Alternative: Zweitkalender über `calendar.app.created`.** Noch enger im Zugriff (berührt nur einen von der App angelegten Kalender, kein einziger bestehender Termin ist betroffen), keine Frage nach Sichtbarkeit für Kollegen, solange der Kalender nicht geteilt wird. Folge: Der Betreiber muss den Kalender in Google Kalender einblenden und bei der Terminansicht beide Kalender nebeneinander lesen; die Angaben stehen nicht im „Hauptkalender“. Der Betreiber hat diesen Weg am 26.12.2026 verworfen. Würde die Probe zeigen, dass „privat und verfügbar“ für Freigaben doch sichtbar ist, wäre er der Rückfall.

## Alternative geprüft: Notiz im privaten Merker des Termins (Zusatzauftrag 26.12.2026)

Gemeint: Die Angaben stehen in `extendedProperties.private` des Originaltermins (Eigenschaften der eigenen Kalenderkopie; Gäste sehen sie nicht). Google Kalender (Web, iPhone) zeigt sie nirgends; lesbar wären sie nur über eine eigene Oberfläche (die Seite „Meets“ der Inbox) oder eine Chrome-Erweiterung, die dieselbe Eigenschaft liest. Quellen: [Extended properties](https://developers.google.com/workspace/calendar/api/guides/extended-properties), [Events-Ressource](https://developers.google.com/workspace/calendar/api/v3/reference/events), [Einwilligungsbildschirm und Veröffentlichungsstatus](https://support.google.com/cloud/answer/15549945), [Projekt im Personal-Modus](https://developers.google.com/identity/protocols/oauth2/production-readiness/policy-compliance).

1. **Größe (belegt):** Schlüssel höchstens 44 Zeichen (längere werden stillschweigend verworfen), Wert höchstens 1024 Zeichen (längere werden stillschweigend gekürzt), höchstens 300 Eigenschaften und 32 kB je Termin, gerechnet über private und gemeinsame Eigenschaften aller Kopien. Für bis zu fünf Personen reichen ein bis zwei Werte; die Inbox müsste die Länge vorher prüfen, bei Bedarf teilen (`inbox_angaben_1`, `_2`) und nach dem Schreiben zurücklesen, weil Google nichts meldet.
2. **Schreiben bei nur Gast (nicht belegt):** Die Doku sagt, private Eigenschaften gehören zur Kopie *eines* Teilnehmers und sind an Kalender- und Termin-Kennung gebunden. Dass ein Gast sie ohne Änderungsrecht am Termin setzen darf und dabei keine Mitteilung entsteht, steht dort nicht ausdrücklich; `sendUpdates=none` ist wählbar. Nur per Probe an einem Test-Google-Konto zu klären.
3. **Organisator ändert oder verschiebt (nicht belegt):** Die Doku äußert sich nicht. Da die Eigenschaft zur eigenen Kopie gehört, ist „bleibt erhalten“ wahrscheinlich, aber nicht zugesichert; auch nicht, ob ein Programm, das den Termin komplett ersetzt (`events.update`), sie löscht. Probe nötig. Vorteil gegenüber dem Parallel-Termin: Es muss nichts nachgezogen werden; Nachteil: Ändern sich die Gäste, muss die Inbox die Angaben trotzdem aktualisieren.
4. **Serien (nicht belegt):** Eine Instanz hat eine eigene Kennung; eine Änderung an ihr macht sie zur Ausnahme der Serie. Wie sich Eigenschaften zwischen Serie und Instanz verhalten, steht nicht in der Doku. Die Inbox bräuchte je Instanz einen Schreibzugriff und erzeugte viele Ausnahmen; das ist bei dieser Alternative riskanter als beim Parallel-Termin (dort bleibt die Serie unberührt).
5. **Wer sonst liest (teils nicht belegt):** In der Kalender-Oberfläche sieht niemand die Eigenschaft, auch keine Person mit Freigabe. Über die Schnittstelle liefert Google sie an jede Anwendung, die Zugriff auf diesen Kalender hat; ob das auch für Delegierte mit eingeschränktem Recht gilt, steht nicht in der Doku. Annahme: jede vom Betreiber verbundene Anwendung mit Kalenderzugriff (und die Verwaltung des Kontos) könnte sie lesen.
6. **Anmeldung (belegt):** Ein Projekt im Testmodus („Extern, Testing“) lässt Zustimmungen und damit Erneuerungsschlüssel nach sieben Tagen verfallen; das trifft den Dauerbetrieb. Ausnahmen: ein Projekt im **Personal-Modus** (nur für das Konto, das es angelegt hat, ohne Prüfung, ohne Ablauf nach sieben Tagen) oder ein veröffentlichtes. Ob das bestehende Projekt für den Lesezugang im Testmodus läuft, ist im Repo nicht festgehalten und muss vor dem Bau geprüft werden; gilt für beide Wege gleich. Schreiben braucht für beide den Bereich `calendar.events.owned` (Merker im eigenen Kalender wie Parallel-Termin) oder bei Gast-Terminen eventuell einen weiteren; die vorhandene Anmeldehilfe lässt sich mit neuem Bereich wiederverwenden.

### Vergleich

| | Parallel-Termin | Merker (privat) mit Inbox-Seite oder Erweiterung |
|---|---|---|
| Sichtbar am Handy und in der Kalender-App | ja, als eigener grauer Termin | nein; am Handy nur in der Inbox-Seite „Meets“, am Rechner mit Erweiterung |
| Gleichlauf beim Verschieben | muss nachgezogen werden (Job) | Merker bleibt wahrscheinlich am Termin (Probe) |
| Aufwand | Schreibmodul und Gleichlauf-Job | Schreibmodul mit Teilen und Rücklesen, Seite, Erweiterung (eigener Zweitbau, eigener Anmeldeweg) |
| Privatsphäre | privat, verfügbar, ohne Gäste; Bearbeiter sehen es | für Gäste und Freigaben unsichtbar; Anwendungen mit Zugriff können lesen |
| Eingriff in Termine | legt eigene Termine an, rührt fremde nicht an | schreibt an den fremden Termin (Merker), bei nur Gast nicht belegt |
| Serien | je Instanz unabhängig, Serie unberührt | Ausnahmen je Instanz, Verhalten offen |

**Empfehlung:** Parallel-Termin bleibt der Hauptweg: Er zeigt die Angaben genau dort, wo der Betreiber ohnehin schaut (Kalender am Mac und iPhone), und rührt fremde Termine nicht an. Der private Merker ist als **Ergänzung** sinnvoll, aber nicht als Ersatz, und nur für die Inbox-Seite „Meets“ (dort liest sie die Angaben ohnehin aus dem eigenen Speicher; ein Merker brächte nur Gewinn für die Chrome-Erweiterung). Weil mehrere Antworten (Gast-Schreiben, Erhalt bei Änderung, Serien) nur eine Probe klären kann und die Erweiterung ein eigenes Vorhaben wäre, wird der Merker **nicht** gebaut, solange der Parallel-Termin seinen Zweck erfüllt. Würde die Probe zeigen, dass „privat und verfügbar“ für Freigaben sichtbar ist, wäre der Merker mit der Inbox-Seite der Rückfall (statt des verworfenen Zweitkalenders).

## Was sich an P1/P2 ändert

Wiederverwendet: `termin_notiz` (Abschnitt, Bereinigung, Prüfwert), Auswahl und Personenfilter in `notiz_job`, Schreibzustand. Neu: Google-Schreibmodul (`events.insert/patch/delete/get`), Titelbau, Gleichlauf-Job, Bereichswechsel der Anmeldung. P2 (CalDAV-Notiz) bleibt unverändert für iCloud.

## Offene Fragen nur an den Betreiber

1. Darstellung A, B oder C (Entwurf)?
2. Wer außer dem Betreiber hat Bearbeitungsrechte am dienstlichen Kalender (Assistenz)? Diese Person sähe die Angaben.
3. Dürfen Namen, Herkunft und letztes Thema von Kontakten im dienstlichen Kalender stehen?
4. Zählen Kollegen derselben Firma als „intern“ (kein Parallel-Termin) oder auch als Personen?
