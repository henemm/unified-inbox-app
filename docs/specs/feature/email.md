---
entity_id: email
type: feature
created: 2026-12-23
updated: 2026-12-23
status: umgesetzt
workflow: email
version: "1.0"
tags: [mail, imap, abruf, faeden, einstufung, einladungen, zustand, tests]
---

# E-Mail (Issue #3, Paket 2)

## Purpose

Der erste Kanal: Der Dienst holt die Mails aller eingerichteten Postfächer über IMAP ab, **ohne am Postfach etwas zu verändern**, und legt sie als Rohnachrichten im Speicher ab. Danach sind sie als Gesprächsfäden lesbar, eingestuft, durchsuchbar und tragen bei Einladungen die Termin-Kennung.

## Source

- **Neu:** `inbox/mail.py` (eine Mail lesen: Kopf, Text, Anhänge, Einladung), `inbox/abruf_mail.py` (IMAP, Ablauf, Schleife im Dienst), `tests/postfach.py` (nachgestelltes Postfach, das IMAP über das Netz spricht), `tests/test_mail.py`, `tests/test_abruf_mail.py`.
- **Geändert:** `inbox/speicher.py` (Schema-Stufe 3, Abschnitt mit Marke, Zustand, Fäden), `inbox/regeln.py` (Einstufung), `inbox/einstellungen.py` und `betrieb/einstellungen.beispiel` (Postfächer), `inbox/dienst.py` (Abruf läuft mit dem Dienst), Textkataloge.
- **Gelesen:** `docs/kanaele.md` (E-Mail), `docs/datenmodell.md`. Ergebnisse der Erkundung gibt es noch nicht; was nur am echten Postfach prüfbar ist, steht als offene Frage in Issue #1.

## Festlegungen

| Thema | Festlegung |
|---|---|
| Bibliotheken | nur Standardbibliothek (`imaplib`, `email`, `html.parser`); keine neue Abhängigkeit |
| Nur lesen | Ordner werden mit `EXAMINE` geöffnet, Inhalte mit `BODY.PEEK[]` geholt. Der Abruf kennt keinen Befehl, der etwas ändert. |
| Verbindung | immer verschlüsselt (IMAP über TLS, Vorgabe Port 993), Anmeldung mit Benutzer und Passwort (bei iCloud und Google das app-spezifische Passwort). Anmeldung über OAuth ist nicht gebaut; ob ein Konto sie braucht, klärt die Erkundung. |
| Ordner | Eingang (`INBOX`) und Gesendet. Gesendet wird am Kennzeichen `\Sent` erkannt, sonst an üblichen Namen, oder steht in den Einstellungen. |
| Marke | je Ordner: Name, Gültigkeits-Kennung, höchste abgeholte Nummer, „Rückblick fertig“. Sie wird zusammen mit den Nachrichten eines Abschnitts in einer Änderung gespeichert. |
| Rückblick | Vorgabe 24 Monate, gilt nur für den ersten Abgleich eines Ordners; danach kommt alles Neue. |
| Fäden | über `References` und `In-Reply-To`: Der Speicher merkt sich je Konto, welche Nachrichten-Kennung zu welcher Unterhaltung gehört. |
| Doppelte | Kennung ist die `Message-ID`; fehlt sie, ein Prüfwert über die ganze Mail. Dieselbe Mail in Eingang und Gesendet oder nach einer neuen Gültigkeits-Kennung wird nicht doppelt gespeichert. |
| Zeiten | Zeitpunkt aus dem Kopf `Date`; fehlt er oder ist er unglaubwürdig (vor 1990, mehr als einen Tag nach dem Eingang am Server), gilt der Eingang am Server. |
| Größe | Von einer Mail werden höchstens 10 MB geholt; was darüber liegt (große Anhänge), fehlt in der Liste der Anhänge. |
| Takt | Vorgabe alle 60 Sekunden je Postfach; nach einem Fehler wachsende Pausen (bis 15 Minuten, bei abgelehnter Anmeldung bis 60 Minuten), damit kein Anbieter das Konto wegen vieler Fehlversuche sperrt. |

## Scope

### In diesem Paket

1. Einstellungen für beliebig viele Postfächer; je Postfach entsteht beim Start ein Konto, und seine Adressen werden eigene Kennungen.
2. Abruf über IMAP, nur lesend, Eingang und Gesendet, in Abschnitten, mit Marke und erneutem Aufsetzen.
3. Eine Mail lesen: Kopfzeilen (auch kodierte), Text (reiner Text, sonst HTML zu lesbarem Text), Anhänge (Name, Art, Größe), Einladung (Termin-Kennung aus dem Kalender-Anhang).
4. Gesprächsfäden, Einstufung (persönlich, Rundschreiben, automatisch) als Regel in `regeln.py`.
5. Zustand je Postfach: läuft, gestört seit wann und warum; letzter erfolgreicher Abruf.
6. Volltextsuche über die abgeholten Mails (der Index aus Paket 1).

### Nicht in diesem Paket

- Einstufung je Absender festlegen (braucht die Web-App, Paket 4).
- Personen aus Absendern (Paket 3), Verknüpfung Einladung und Termin (Paket 6).
- Anmeldung über OAuth, dauerhafte Verbindung mit Benachrichtigung (IDLE), Faden-Kennung von Google.
- Inhalt von Anhängen; Löschen an der Quelle nachvollziehen (entschieden: nie).
- Seiten der Web-App für Postfächer und Zustand (Paket 4).

## Acceptance Criteria

### Nur lesen

- **AC-01:** GIVEN ein Postfach mit ungelesenen Mails / WHEN der Abruf vollständig läuft / THEN ist der Zustand des Postfachs danach genau derselbe wie vorher: dieselben Nachrichten, Nummern, Kennzeichen (nichts gelesen, nichts markiert), dieselben Ordner.
- **AC-02:** Der Abruf sendet nur die Befehle `CAPABILITY`, `LOGIN`, `LIST`, `EXAMINE`, `UID SEARCH`, `UID FETCH`, `LOGOUT`; jeder `FETCH` holt Inhalte mit `BODY.PEEK`. Gegenprobe: Dasselbe Postfach, mit `SELECT` geöffnet und ohne `PEEK` gelesen, verändert sich, und der Vergleich aus AC-01 bemerkt es.

### Abruf, Marke, Neustart

- **AC-03:** Eingang und Gesendet werden abgeholt. „Von mir“ ist genau, was in Gesendet liegt, auch wenn der Absender keine bekannte eigene Adresse ist; was nur im Eingang liegt, ist „an mich“, auch wenn als Absender eine eigene Adresse dasteht (ein Absender lässt sich fälschen). Liegt dieselbe Mail in beiden Ordnern, ist sie von mir. Der Ordner Gesendet wird am Kennzeichen `\Sent` gefunden, sonst an einem üblichen Namen, sonst über die Einstellung.
- **AC-04:** Der erste Abgleich holt nur Mails der letzten 24 Monate (einstellbar); spätere Abrufe holen alles Neue und nichts zweimal: Ein Abruf ohne neue Mails sendet keinen `FETCH`, und der Stand-Zähler bleibt stehen.
- **AC-05:** GIVEN ein Abruf, der mitten im Rückblick abbricht (Verbindung reißt) / WHEN der Dienst neu startet (neuer Speicher auf derselben Datei) und erneut abruft / THEN holt er nur, was noch fehlt (keine Nummer bis zur Marke wird noch einmal geholt), am Ende ist jede Mail genau einmal da, und der Rückblick wird zu Ende geführt.
- **AC-06:** Nachrichten eines Abschnitts und die Marke werden zusammen gespeichert: Scheitert die Änderung mittendrin, ist weder eine Nachricht des Abschnitts da noch die Marke weitergerückt.
- **AC-07:** GIVEN der Server vergibt eine neue Gültigkeits-Kennung für einen Ordner / WHEN abgerufen wird / THEN wird der Ordner neu abgeglichen, und keine Mail ist doppelt.
- **AC-08:** Dieselbe Mail in Eingang und Gesendet (an sich selbst) ist eine Nachricht. Eine Mail ohne `Message-ID` wird aufgenommen und bei erneutem Abgleich nicht verdoppelt.
- **AC-09:** Mehrere Postfächer werden unabhängig abgerufen; jedes hat sein Konto, seine Marke und seinen Zustand.

### Eine Mail lesen

- **AC-10:** Kodierte Kopfzeilen (Betreff, Namen) werden lesbar; Adressen stehen in einheitlicher Schreibweise; Empfänger tragen die Rolle (an, Kopie). Ein Absender oder Empfänger, dessen Adresse keine ist, fällt weg, die Mail bleibt. Eine Absenderzeile, die sich nicht eindeutig lesen lässt (Anzeigename, der selbst wie eine Adresse aussieht), ergibt keinen Absender statt eines geratenen. Überlange Kopfzeilen halten das Lesen nicht auf.
- **AC-11:** Der Text ist reiner Text: aus dem Textteil, sonst aus HTML. Aus HTML werden Absätze, Zeilenumbrüche und Listen zu Zeilen; Skripte, Stilangaben und unsichtbare Teile fallen weg; Zeichen-Kürzel sind aufgelöst. Es bleibt kein Tag übrig. Unvollständiges HTML (Kopf oder verborgener Absatz ohne Ende) verschluckt keinen sichtbaren Text; bliebe gar kein Text, gilt auch das Verborgene.
- **AC-12:** Anhänge erscheinen mit Name, Art und Größe; ihr Inhalt wird nicht gespeichert. Bilder, die nur zur Gestaltung im HTML stehen, zählen nicht als Anhang.
- **AC-13:** GIVEN eine Mail mit Kalender-Teil (`text/calendar` oder Datei `.ics`) / THEN trägt die Nachricht die Termin-Kennung (`UID`), auch wenn die Zeile umbrochen ist; die Kennung einer Erinnerung im Termin zählt nicht. Die Einladung im Beispiel trägt dieselbe Kennung wie der Termin im Kalender.
- **AC-14:** Kaputte Mails scheitern nicht: ohne Datum, ohne Absender, mit unbekanntem Zeichensatz, mit nicht lesbaren Bytes, mit unglaubwürdiger Eingangszeit des Servers, leer. Lässt sich eine Mail gar nicht lesen, entsteht eine Nachricht ohne Inhalt mit Verweis auf das Original; keine Mail fehlt stillschweigend, und der Abruf bleibt nicht stecken.
- **AC-15:** Der Inhalt einer Mail ist Daten: Eine Mail, deren Text wie eine Anweisung aussieht, wird gespeichert wie jede andere und ändert am Ablauf nichts.

### Fäden und Einstufung

- **AC-16:** Antworten kommen in die Unterhaltung der Mail, auf die sie sich beziehen: über `References`, über `In-Reply-To` allein, auch wenn die Antwort vor der ersten Mail abgeholt wird, und über Eingang und Gesendet hinweg. Gleicher Betreff ohne Verweis ergibt keine gemeinsame Unterhaltung.
- **AC-17:** Einstufung nach festen Regeln: Listen-Kennzeichen (`List-Unsubscribe`, `List-Id`, `List-Post`, `Precedence: bulk/list/junk`) ergibt Rundschreiben; Kennzeichen für automatische Mails (`Auto-Submitted`, Zustellbericht, leerer Rückweg, Absender wie `noreply` oder `mailer-daemon`, ohne Kopfzeile der Betreff-Vorsatz „Automatische Antwort:“, „Automatic reply:“, „Out of Office:“, „Abwesend:“ am Anfang, nie nach „Re:“) ergibt automatisch; eine Mail ohne sichtbare Empfänger ergibt Rundschreiben; alles andere ist persönlich. Eigene Mails aus Gesendet sind persönlich. Art und Titel einer Unterhaltung kommen von ihrer ältesten Nachricht, auch wenn die erst nach den Antworten abgeholt wird (der Eingang kommt vor Gesendet).

### Zustand, Einstellungen, Dienst

- **AC-18:** Nach einem erfolgreichen Abruf steht das Konto auf „läuft“ mit dem Zeitpunkt des letzten Abrufs. Nach einem Fehler steht es auf „gestört“ mit Grund (Anmeldung, Verbindung, Antwort des Servers, Ordner Gesendet fehlt, intern) und dem Zeitpunkt, seit dem es gestört ist; weitere Fehlversuche verschieben diesen Zeitpunkt nicht. Der nächste erfolgreiche Abruf setzt es zurück. Ein angehaltenes Konto wird nicht abgerufen.
- **AC-19:** Postfächer stehen in den Einstellungen der Instanz (`INBOX_POSTFAECHER` und je Postfach Server, Benutzer, Passwort, Adressen). Unvollständige Angaben lehnt der Start mit einem Satz ab, der das Postfach nennt und nie das Passwort. Die Vorlage nennt jede Einstellung.
- **AC-20:** GIVEN der Dienst mit eingerichtetem Postfach / WHEN er startet / THEN gibt es das Konto, die Adressen des Postfachs sind eigene Kennungen, der Abruf läuft im Hintergrund, und die Schnittstelle liefert die Mails samt Zustand des Kontos. Beim Beenden endet der Abruf, auch wenn er gerade auf den Server wartet oder noch verbindet; er meldet sich dann nicht mehr an.
- **AC-21:** Passwörter, Adressen und Inhalte von Mails stehen nie im Protokoll; ein Fehler nennt dort nur das Konto und die Art des Fehlers.
- **AC-22:** Die Volltextsuche findet abgeholte Mails über Betreff und Text, auch solche, die nur als HTML kamen; mit `fuer_claude=True` fehlen Mails aus einem Konto mit „Nicht für Claude“.

## Prüfung

Belege: Ausgabe der Testreihe lokal und auf GitHub. Die Tests sprechen über das Netz mit einem nachgestellten Postfach (`tests/postfach.py`), das wie ein echter Server Kennzeichen setzt, wenn man es lässt. Unabhängige Prüfung durch eine zweite Sitzung gegen diese Kriterien; Befunde und ihr Verbleib stehen in `docs/umsetzung.md`.
