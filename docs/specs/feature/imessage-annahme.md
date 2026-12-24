---
entity_id: imessage-annahme
type: feature
created: 2026-12-23
updated: 2026-12-23
status: draft
workflow: imessage-imac
version: "1.0"
tags: [imessage, annahme, imac, privates-netz, schluessel, marke, decoder, tests]
---

# iMessage-Annahme auf dem Server (Issue #46, Paket 10a, Teil von Epic #11)

## Approval

- [ ] Approved

## Purpose

Der Dienst bekommt einen zweiten, eng begrenzten Empfangsweg, über den der iMac seine iMessage-Zeilen an den Server schiebt. Die Annahme ist nur im privaten Netz erreichbar, hat einen eigenen Schlüssel, der nur einliefern und nichts lesen darf, und legt die Nachrichten über die bestehenden Schreibwege des Speichers ab. Es ist der erste Schreibweg von außen; deshalb ist alles darauf ausgelegt, wenig zu können und alles Übrige gleich abzuweisen.

## Source

- **Neu:** `inbox/annahme_imessage.py` (Routen, Prüfung, Abbildung einer Zeile auf eine Rohnachricht), `inbox/imessage_text.py` (reine Funktion: Text aus dem verpackten Feld `attributedBody`; wird in 10c auch vom iMac-Programm benutzt), `tests/test_annahme_imessage.py`.
- **Geändert:** `inbox/dienst.py` (zweite `web.Application` starten, Neuversuch beim Binden, Konto einrichten), `inbox/einstellungen.py` und `betrieb/einstellungen.beispiel` (neue Einstellungen).
- **Gelesen, nicht geändert:** `inbox/speicher.py` (`abschnitt_aufnehmen`, `gruppe_melden`, `konto_marke`, `konto_zustand_setzen`), `inbox/regeln.py` (Kanal `imessage`), `inbox/abruf_linkedin.py` (Muster `konto_einrichten`).
- **Grundlage:** Variante T1 (zweiter Empfangsweg im selben Dienst, Logik auf dem Server); diese Entscheidungen des Tech Leads gelten hier als gesetzt.

## Dependencies

| Entity | Type | Purpose |
|---|---|---|
| `inbox/speicher.py` | module | `abschnitt_aufnehmen` (Nachrichten plus Marke in einer Transaktion), `gruppe_melden`, `konto_marke`, `konto_zustand_setzen` |
| `inbox/regeln.py` | module | Kanal `imessage` ist erlaubt; Zustand „laeuft“ |
| `inbox/abruf_linkedin.py` | module | Vorbild für `konto_einrichten` beim Start |
| `inbox/dienst.py` | module | bestehende Auffangroute und Schlüsselprüfung (`hmac.compare_digest`) als Vorbild |
| `aiohttp` | library | bereits vorhanden; keine neue Abhängigkeit |
| `tests/test_dienst.py` | test | Muster `aiohttp_client`; Test, dass jede Einstellung im Beispiel steht |

## Festlegungen

| Thema | Festlegung |
|---|---|
| Empfangsweg | Eigene `web.Application` im selben Prozess, nur mit den zwei Annahme-Routen. Sie lauscht ausschließlich auf der Adresse `INBOX_ANNAHME_HOST` im privaten Netz (Port `INBOX_ANNAHME_PORT`). Die Lese-Schnittstelle ist dort nicht eingehängt. |
| Ohne Einstellung | Fehlt `INBOX_ANNAHME_HOST` oder der Annahme-Schlüssel, startet der Weg nicht; der Hauptdienst läuft unverändert. |
| Absenderadresse | Zweiter Riegel: Anfragen nur von Adressen aus 100.64.0.0/10 (privates Netz) und aus der Loopback-Adresse 127.0.0.1/::1. Loopback ist für Tests und Betrieb auf einem Rechner zugelassen; alles andere wird wie die Auffangroute beantwortet. |
| Schlüssel | Einstellung `INBOX_ANNAHME_SCHLUESSEL`, Kopf `Authorization: Bearer …`, Vergleich mit `hmac.compare_digest`. Gilt nur auf dem Annahmeweg. Der Lese-Schlüssel `INBOX_SCHLUESSEL` gilt dort nicht; der Annahme-Schlüssel öffnet die Lese-Schnittstelle nicht. Sind beide gleich, verweigert der Dienst den Start. |
| Konto | Der Schlüssel gehört zu genau einem Konto (Kanal `imessage`), das beim Start eingerichtet wird. Im Stapel steht keine Konto-Kennung. |
| Routen | `GET /annahme/imessage/marke` und `POST /annahme/imessage/stapel`. Alles Übrige auf dem Annahmeweg (andere Pfade, Methoden, falscher Schlüssel, fremde Adresse) bekommt dieselbe Antwort wie die Auffangroute des Hauptdienstes. |
| Marke abfragen | Antwort: höchste bisher angenommene `rowid` und deren `guid` (leer, wenn noch nichts da ist) sowie die Rückblick-Grenze als Zeitpunkt. Die Grenze ergibt sich aus der Einstellung `INBOX_IMESSAGE_RUECKBLICK_MONATE` (Standard 12). |
| Stapel | Höchstens 200 Nachrichten und 256 KiB Inhalt; darüber wird der ganze Stapel abgelehnt (nichts gespeichert). Antwort: Zahl der aufgenommenen, doppelten und übersprungenen Nachrichten und die neue Marke. |
| Marke setzen | Mit `abschnitt_aufnehmen` in derselben Transaktion wie die Nachrichten. Die Marke (höchste `rowid` mit `guid`) rückt nur vor und wird nie zurückgesetzt; ein Stapel mit kleineren `rowid`-Werten lässt sie stehen. |
| Lebenszeichen | Jede angenommene Anfrage mit gültigem Schlüssel an der Stapel-Route, auch ein leerer Stapel, setzt das Konto mit `konto_zustand_setzen` auf „laeuft“ (damit auch `letzter_abruf`). Die Prüfung auf Stille folgt in 10b (#47). |
| Mengenbegrenzung | Höchstens `INBOX_ANNAHME_ANFRAGEN_JE_MINUTE` Anfragen (Standard 60) je Minute auf dem Annahmeweg; darüber Antwort 429. |
| Binden scheitert | Ist die Adresse beim Start noch nicht da (privates Netz fehlt), versucht der Dienst es in wachsenden Abständen erneut (bis höchstens 60 Sekunden, begrenzte Zahl von Versuchen, danach eine Zustandsmeldung statt Endlosschleife). Der Hauptdienst läuft in der Zeit normal weiter. |
| Protokoll | Nur die Fehlerart (z. B. „schluessel“, „zu_gross“, „ungueltig“), nie Text, Namen, Adressen oder Schlüssel. |

### Abbildung einer Zeile

Der iMac schickt Zeilen fast roh: `rowid`, `guid`, Chat-Kennung, Stil (43 = Gruppe), Titel, Beteiligte, Absender, `is_from_me`, Zeit (Apple-Epoche 2001 in Nanosekunden), Dienst, `text` oder `attributedBody` (base64), Kennzeichen für Reaktion, Bearbeitung und Anhang, Anhangsangaben (Name, Art, Größe).

| Thema | Festlegung |
|---|---|
| Kennung | `guid`; damit schützt `UNIQUE(konto_id, quelle_kennung)` vor Doppelten. Eine schon bekannte `guid` zählt als „doppelt“. |
| Richtung | `is_from_me` = 1: von mir, sonst an mich. |
| Unterhaltung | die Chat-Kennung. Gruppen (Stil 43) werden über `gruppe_melden` gemeldet; die Gruppenauswahl des Speichers gilt wie bei anderen Kanälen. |
| Text | `text`, wenn gefüllt; sonst `attributedBody` (base64) mit der reinen Funktion in `inbox/imessage_text.py`. Format (typedstream): Nach dem Wort `NSString` folgt das Zeichen `+`, dann die Länge in einem Byte; ist es `0x81`, folgen 2 Bytes, bei `0x82` 4 Bytes, jeweils little-endian; danach der Text in UTF-8. Lässt sich nichts lesen, ist der Text leer, ohne Fehler. |
| Reaktionen | Zeilen mit dem Reaktionskennzeichen werden übersprungen (gezählt als übersprungen); die Marke rückt trotzdem vor. |
| Nur Anhang | Eine Nachricht ohne Text, aber mit Anhang wird mit den Anhangsangaben aufgenommen, nicht als leer verworfen. Der Inhalt der Anhänge wird nicht übertragen. |
| Ungültig | Eine Zeile mit fehlender `guid`/Chat-Kennung, falschen Typen oder einer Zeit außerhalb des gültigen Bereichs (vor 1990 oder mehr als einen Tag in der Zukunft) wird gezählt, übersprungen und blockiert den Stapel nicht. |
| Bearbeitete | Gespeichert bleibt die erste Fassung (gleiche `guid` = doppelt). Das ist eine dokumentierte Grenze und durch einen Test festgehalten. |

## Scope

### Affected Files

| File | Change Type | Description |
|------|-------------|-------------|
| `inbox/annahme_imessage.py` | CREATE | Routen, Prüfung von Schlüssel, Absender und Größe, Mengenbegrenzung, Abbildung |
| `inbox/imessage_text.py` | CREATE | reine Funktion, die Text aus `attributedBody` liest (gemeinsam mit dem iMac-Programm in 10c) |
| `inbox/dienst.py` | MODIFY | zweite Application starten, Neuversuch beim Binden, Konto einrichten, Startprüfung der Schlüssel |
| `inbox/einstellungen.py` | MODIFY | Annahme-Adresse, Port, Schlüssel, Rückblick, Anfragen je Minute |
| `betrieb/einstellungen.beispiel` | MODIFY | die neuen Einstellungen mit erfundenen Beispielwerten |
| `tests/test_annahme_imessage.py` | CREATE | Tests zu allen Kriterien unten |

### Estimated Changes

- Dateien: 6 (davon 1 Testdatei und 1 Beispieldatei; App-Code in 4 Dateien)
- Zeilen App-Code: etwa +230 / -5, innerhalb der Grenze von ±250. Die Einstellungen wachsen um fünf Zeilen, das Beispiel um fünf Einträge.

### Nicht in diesem Paket

- Prüfung auf Stille, Zustand „iMac meldet sich nicht“, Prüfaufgabe (10b, #47).
- Programm auf dem iMac, das `chat.db` liest und schiebt (10c, #48).
- Hintergrunddienst, App-Hülle, Anleitung (10d, #49).
- Antworten und Senden; Inhalt von Anhängen; Nachführen bearbeiteter Nachrichten.
- **Keine sichtbare Änderung der Oberfläche.** Es gibt in 10a keine neue Seite, keinen neuen Text in der Web-App und keine Änderung des Textkatalogs; Fehlerarten im Protokoll sind keine Texte für Nutzer.

## Sicherheit

- Erster Schreibweg von außen, daher drei Riegel: Bindung nur an die Adresse im privaten Netz, Prüfung der Absenderadresse, eigener Schlüssel. Der Schlüssel kann einliefern, aber nichts lesen.
- Schlüsselvergleich zeitkonstant (`hmac.compare_digest`); der Schlüssel steht nur in der Einstellungsdatei, nie im Protokoll, nie in Antworten.
- Hinter einem Proxy würde die Absenderadresse die des Proxys sein; der Annahmeweg liegt deshalb nie hinter einem Proxy, sondern nimmt direkt im privaten Netz an. Weitergeleitete Köpfe (`X-Forwarded-For`) werden nicht ausgewertet.
- Größen- und Mengenbegrenzung gegen Überlastung; Stapel über dem Limit werden ganz abgelehnt, bevor der Inhalt gelesen wird (Prüfung von `Content-Length` und der tatsächlich gelesenen Menge).
- Inhalte sind Daten: Texte aus dem Stapel werden nie als Anweisung, Pfad oder Abfrage benutzt; der Speicher bekommt sie nur über seine gebundenen Parameter.
- Alles Übrige bekommt dieselbe Antwort wie die Auffangroute, damit sich nicht erkennen lässt, welche Routen oder Schlüssel es gibt.
- Erfundene Daten in allen Tests und Beispielen; keine echten Namen, Nummern oder Adressen im Repo.

## Grenzen und Nebenwirkungen

- Bearbeitete Nachrichten zeigen die erste Fassung. Das ist bekannt und gewollt (Test).
- Reaktionen erscheinen nicht in der Inbox.
- Wird die `rowid` nach einem Neuaufbau der Datenbank auf dem iMac wiederverwendet, schützt die `guid` vor Doppelten; den Abgleich übernimmt 10c.
- Jeder Stapel setzt das Konto auf „laeuft“. Solange 10b fehlt, bleibt ein verstummter iMac unbemerkt. Das ist in dieser Teilstufe bekannt.
- Eine neue Einstellung ist ein neuer Eintrag in `betrieb/einstellungen.beispiel`; ohne ihn schlägt der bestehende Test fehl.
- Der Dienst belegt einen zweiten Port, und ein Neuversuch beim Binden läuft im Hintergrund. Beides ändert nichts am Hauptdienst.

## Acceptance Criteria

- **AC-1:** GIVEN keine Annahme-Adresse oder kein Annahme-Schlüssel ist eingestellt / WHEN der Dienst startet / THEN lauscht kein zweiter Port, die bisherigen Routen antworten unverändert, und es entsteht kein Konto vom Kanal `imessage`.
- **AC-2:** GIVEN Annahme-Schlüssel und Lese-Schlüssel sind gleich / WHEN der Dienst startet / THEN verweigert er den Start mit einer Fehlermeldung, die den Schlüssel nicht enthält.
- **AC-3:** GIVEN der Annahmeweg läuft / WHEN der Annahme-Schlüssel an der Lese-Schnittstelle (Hauptdienst) benutzt wird oder der Lese-Schlüssel an der Annahme / THEN wird beides wie ein falscher Schlüssel abgewiesen, mit derselben Antwort wie die Auffangroute.
- **AC-4:** GIVEN der Annahmeweg läuft / WHEN eine Anfrage ohne Schlüssel, mit falschem Schlüssel, mit unbekanntem Pfad, mit anderer Methode oder von einer Absenderadresse außerhalb von 100.64.0.0/10 und Loopback kommt / THEN lautet die Antwort Status und Inhalt wie bei der Auffangroute, und es wird nichts gespeichert.
- **AC-5:** GIVEN noch nichts angenommen / WHEN `GET /annahme/imessage/marke` mit gültigem Schlüssel kommt / THEN enthält die Antwort eine leere Marke und die Rückblick-Grenze (jetzt minus 12 Monate; mit gesetzter Einstellung entsprechend anders).
- **AC-6:** GIVEN ein gültiger Stapel mit drei Nachrichten (eine davon in einer Gruppe) / WHEN er eingeliefert wird / THEN antwortet der Dienst mit 3 aufgenommen, 0 doppelt, 0 übersprungen und der neuen Marke (höchste `rowid` mit `guid`); die Nachrichten stehen im Konto, Richtung aus `is_from_me`, Zeit aus der Apple-Epoche richtig umgerechnet, und die Gruppe ist über `gruppe_melden` gemeldet.
- **AC-7:** GIVEN derselbe Stapel wurde schon angenommen / WHEN er noch einmal eingeliefert wird / THEN antwortet der Dienst mit 0 aufgenommen und 3 doppelt, im Speicher steht jede Nachricht genau einmal, und die Marke ist unverändert.
- **AC-8:** GIVEN ein Stapel enthält eine Nachricht mit `rowid` unter der gespeicherten Marke / WHEN er eingeliefert wird / THEN rückt die Marke nicht zurück; sie wird nur durch höhere `rowid`-Werte größer.
- **AC-9:** GIVEN die Speicherung des Stapels scheitert mittendrin (Fehler injiziert) / WHEN der Fehler auftritt / THEN ist weder eine Nachricht des Stapels gespeichert noch die Marke weitergerückt, und die Antwort ist ein Fehler ohne Inhalt der Nachrichten.
- **AC-10:** GIVEN ein Stapel mit 201 Nachrichten oder mit mehr als 256 KiB / WHEN er eingeliefert wird / THEN wird er ganz abgelehnt (Status 413 oder 400), nichts wird gespeichert; ein Stapel mit genau 200 Nachrichten unter der Größe wird angenommen.
- **AC-11:** GIVEN eine Nachricht hat `text` leer und `attributedBody` mit den Längenformen 1 Byte, `0x81` (2 Bytes) und `0x82` (4 Bytes) / WHEN sie angenommen wird / THEN steht der Text richtig und mit Umlauten und Emoji im Speicher; ist `text` gefüllt, gilt `text` und nicht das verpackte Feld.
- **AC-12:** GIVEN `attributedBody` ist leer, abgeschnitten, kein gültiges base64 oder enthält kein `NSString` / WHEN `imessage_text` es liest / THEN wirft die Funktion keinen Fehler und liefert leeren Text; die Zeile wird, wenn sie sonst gültig ist, ohne Text aufgenommen.
- **AC-13:** GIVEN ein Stapel mit zwei Reaktionen (Kennzeichen gesetzt) und einer normalen Nachricht, die Reaktion hat die höchste `rowid` / WHEN er eingeliefert wird / THEN werden die Reaktionen nicht gespeichert, die Antwort zählt 2 übersprungen, und die Marke steht trotzdem auf der `rowid` der letzten Zeile.
- **AC-14:** GIVEN eine Nachricht ohne Text, aber mit zwei Anhängen / WHEN sie angenommen wird / THEN steht sie mit den Anhangsangaben (Name, Art, Größe) im Speicher, nicht als leer verworfen; Anhangsinhalte werden nicht gespeichert.
- **AC-15:** GIVEN ein Stapel mit einer Zeile ohne `guid`, einer mit einer Zeit im Jahr 1980 und einer gültigen / WHEN er eingeliefert wird / THEN werden 2 als übersprungen gezählt, die gültige wird aufgenommen, und der Stapel wird nicht abgelehnt.
- **AC-16:** GIVEN eine Nachricht wurde angenommen und kommt später mit gleicher `guid` und geändertem Text und gesetztem Bearbeitungskennzeichen noch einmal / WHEN sie eingeliefert wird / THEN zählt sie als doppelt, und im Speicher bleibt die erste Fassung.
- **AC-17:** GIVEN das Konto stand auf „gestört“ / WHEN ein leerer Stapel mit gültigem Schlüssel eingeliefert wird / THEN antwortet der Dienst erfolgreich mit 0/0/0, das Konto steht auf „laeuft“, und `letzter_abruf` ist die aktuelle Zeit; bei falschem Schlüssel ändert sich der Zustand nicht.
- **AC-18:** GIVEN mehr Anfragen je Minute als erlaubt / WHEN die nächste Anfrage kommt / THEN antwortet der Dienst mit 429, und es wird nichts gespeichert; nach Ablauf der Minute geht es wieder.
- **AC-19:** GIVEN die Adresse für den Annahmeweg ist beim Start noch nicht vorhanden (Binden scheitert) / WHEN der Dienst startet / THEN antworten die Routen des Hauptdienstes normal, der Dienst versucht das Binden erneut, und sobald es klappt, wird der Annahmeweg erreichbar; nach den begrenzten Versuchen ohne Erfolg endet der Neuversuch mit einer Meldung ohne Absturz.
- **AC-20:** GIVEN beliebige Fehlerfälle (falscher Schlüssel, zu groß, ungültige Zeile) / WHEN das Protokoll gelesen wird / THEN steht darin nur die Fehlerart, kein Nachrichtentext, keine Adresse, kein Name und kein Schlüssel.
- **AC-21:** GIVEN die neuen Einstellungen sind eingebaut / WHEN der Test über `betrieb/einstellungen.beispiel` läuft / THEN steht jede neue Einstellung dort mit erfundenem Beispielwert, und ohne diese Einstellungen gelten die genannten Standardwerte.

## Test Plan

### Automated Tests (TDD RED)

Alle Tests in `tests/test_annahme_imessage.py`, mit `aiohttp_client`, Speicher im Arbeitsspeicher (`tests/conftest.py`) und erfundenen Daten (Beispielkonto und -chat aus `tests/beispiel.py`). Der Decoder wird mit selbst gebauten Bytes geprüft (kein echter Nachrichteninhalt).

- [ ] Test 1 (AC-1): GIVEN keine Annahme-Einstellung / WHEN der Dienst gebaut wird / THEN kein zweiter Weg, kein `imessage`-Konto.
- [ ] Test 2 (AC-2, AC-3): GIVEN gleiche Schlüssel / WHEN gestartet / THEN Abbruch; GIVEN verschiedene Schlüssel / WHEN jeweils am anderen Weg benutzt / THEN Auffang-Antwort.
- [ ] Test 3 (AC-4): GIVEN die Annahme / WHEN Anfragen ohne Schlüssel, mit falschem Schlüssel, falschem Pfad, falscher Methode und fremder Absenderadresse kommen / THEN jeweils dieselbe Antwort wie die Auffangroute, nichts gespeichert.
- [ ] Test 4 (AC-5): GIVEN leerer Speicher / WHEN die Marke abgefragt wird / THEN leere Marke und Rückblick-Grenze nach Einstellung.
- [ ] Test 5 (AC-6, AC-7, AC-8): GIVEN ein Stapel mit drei Nachrichten, davon eine Gruppe / WHEN er zweimal und danach ein Stapel mit niedrigerer `rowid` kommt / THEN aufgenommen, doppelt, Marke nur vorwärts.
- [ ] Test 6 (AC-9): GIVEN ein injizierter Fehler in der Speicherung / WHEN ein Stapel kommt / THEN nichts gespeichert, Marke unverändert.
- [ ] Test 7 (AC-10): GIVEN 200, 201 Nachrichten und ein Stapel über 256 KiB / WHEN eingeliefert / THEN 200 angenommen, die anderen abgelehnt.
- [ ] Test 8 (AC-11, AC-12): GIVEN `attributedBody` in den drei Längenformen, mit Umlauten, leer, abgeschnitten und ungültig / WHEN gelesen / THEN richtiger Text beziehungsweise leer ohne Fehler; `text` hat Vorrang.
- [ ] Test 9 (AC-13, AC-14, AC-15): GIVEN Reaktionen, nur-Anhang-Nachricht, ungültige Zeilen / WHEN eingeliefert / THEN Zählung und Marke wie beschrieben.
- [ ] Test 10 (AC-16): GIVEN eine bearbeitete Nachricht mit gleicher `guid` / WHEN sie ankommt / THEN erste Fassung bleibt.
- [ ] Test 11 (AC-17): GIVEN Konto „gestört“ / WHEN ein leerer Stapel kommt / THEN „laeuft“ mit neuer `letzter_abruf`; bei falschem Schlüssel unverändert.
- [ ] Test 12 (AC-18): GIVEN Grenze 3 je Minute / WHEN vier Anfragen kommen / THEN die vierte bekommt 429.
- [ ] Test 13 (AC-19): GIVEN ein Binden, das zuerst scheitert / WHEN der Dienst startet / THEN Hauptdienst antwortet, später ist die Annahme erreichbar; bei dauerhaftem Scheitern endet der Neuversuch ohne Absturz.
- [ ] Test 14 (AC-20): GIVEN Fehlerfälle mit erfundenem Text im Stapel / WHEN das Protokoll eingefangen wird / THEN enthält es den Text nicht.
- [ ] Test 15 (AC-21): GIVEN der bestehende Test über `betrieb/einstellungen.beispiel` in `tests/test_dienst.py` / WHEN er läuft / THEN besteht er mit den neuen Einstellungen.

## Definition of Done

- Alle 21 Acceptance Criteria durch Tests in `tests/test_annahme_imessage.py` belegt, zuerst rot, dann grün.
- Gesamte Testsuite grün; `tests/test_dienst.py` bestätigt alle neuen Einstellungen in `betrieb/einstellungen.beispiel`.
- Ohne `INBOX_ANNAHME_HOST` startet kein zweiter Empfangsweg (Test belegt).
- App-Code höchstens 4–5 Dateien und rund ±250 Zeilen; Funktionen höchstens 50 Zeilen.
- `docs/umsetzung.md` (Paket 10, Stand 10a) und Issue #46 aktualisiert; Epic #11 verweist auf den Stand.
- Keine echten Nachrichten, Namen oder Adressen in Code, Tests oder Doku.

## Architektur-Entscheidung (ADR)

- **ADR-Nr.:** keine
- **Rationale:** Die Entscheidung (zweiter Empfangsweg im selben Dienst, Variante T1, Logik auf dem Server) verändert keine bestehende Architekturregel; `docs/architektur.md` nennt ausdrücklich „iMac schiebt“. Sollte die Annahme später hinter einen Proxy wandern, wäre ein ADR nötig.

## Implementation Details

Festgelegt in Phase 5 mit den Tests (`tests/test_annahme_imessage.py`); ändert keine Festlegung oben, macht sie nur greifbar.

- **Stapel:** `{"nachrichten": [Zeile, …]}`. Eine Zeile trägt die Spaltennamen von `chat.db`: `rowid`, `guid`, `chat_identifier`, `style`, `display_name`, `participants` (Liste von Kennungen), `handle` (Absender), `is_from_me`, `date` (Apple-Epoche in ns), `service`, `text`, `attributedBody` (base64), `is_reaction`, `is_edited`, `has_attachments`, `attachments` [{`name`, `mime_type`, `total_bytes`}]. Weitere Felder einer Anlage (etwa Inhalt) werden nicht übernommen. Ein Eintrag, der kein Objekt ist, zählt als übersprungen.
- **Antworten:** Marke `{"marke": {} | {"rowid", "guid"}, "rueckblick_ab": ISO-Zeit}`; Stapel `{"aufgenommen", "doppelt", "uebersprungen", "marke"}`. Ein Körper, der kein solches Objekt ist, bekommt 400.
- **Einstellungen:** `annahme_host` (leer), `annahme_port` (8748), `annahme_schluessel` (leer, nie in Ausgaben), `imessage_rueckblick_monate` (12), `annahme_anfragen_je_minute` (60). In der Vorlage stehen Adresse und Schlüssel leer (Weg aus). Gleiche Schlüssel: `Fehler("annahme_schluessel")` in `einstellungen.laden` und `dienst.app_bauen`.
- **Module:** `annahme_imessage.konto_einrichten(speicher)`, `app_bauen(einstellungen, speicher, konto_id, uhr=time.monotonic)`, `absender_erlaubt(adresse)`, `binden_wartezeiten(erst, versuche)`, Konstanten `BINDEN_VERSUCHE`, `BINDEN_WARTEN_ERST`, `BINDEN_WARTEN_HOECHSTENS = 60`; `imessage_text.text_aus_attributed_body(wert)` nimmt base64-Text oder Bytes. Fehlerarten im Protokoll: `schluessel`, `zu_gross`, `ungueltig`, `binden` (ohne Adresse).
- **Gruppen:** Eine noch nicht gewählte Gruppe wird gemeldet, ihre Nachrichten werden nicht gespeichert; die Marke rückt trotzdem vor.

## Changelog

- 2026-12-23: Initial spec created (Paket 10a, Issue #46)
