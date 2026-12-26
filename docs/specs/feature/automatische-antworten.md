---
entity_id: automatische-antworten
type: feature
created: 2026-12-26
updated: 2026-12-26
status: verworfen
version: "0.1"
tags: [mail, einstufung, wartet, personen, termine, regeln]
---

# Konzept: Automatische Antworten auswerten und passende Reaktion anbieten (Issue #282)

> **Verworfen am 26.12.2026** (Entscheidung des Betreibers): Antworten werden grundsätzlich von Claude bewertet, nicht nach festen Regeln. Der Inhalt geht in [claude-beim-eingang.md](claude-beim-eingang.md) (#287) auf; nur die Erkennung automatischer Antworten an den Kopfzeilen (#286) bleibt als exakte Tatsache.

## Approval

- [ ] Vom Betreiber freigegeben (Entwurf und offene Fragen, siehe unten)

## Purpose

Schreibt der Betreiber jemandem und kommt eine automatische Antwort zurück (Abwesenheit, Eingangsbestätigung, „nicht mehr im Haus“, Zustellfehler), soll die Inbox sie auswerten statt sie wie einen Brief in voller Länge zu zeigen: kurz sagen, was sie bedeutet („Abwesend, zurück ab Mo 4. Jan. · Vertretung: kontakt@…“), die Unterhaltung richtig einordnen und eine passende Reaktion anbieten, die der Betreiber mit einem Tipp auslöst. Nichts geschieht von selbst.

## Befund: Was heute passiert

Nachgestellt mit erfundenen Daten (Bilder `docs/artifacts/automatische-antworten/heute-*.png`): Der Betreiber schreibt am Dienstag an Mira Lorenz, eine Abwesenheitsnotiz kommt zurück.

1. **Die Unterhaltung steht unter „Wartet auf dich“.** Die automatische Antwort hängt sich über ihre Verweise (`In-Reply-To`, `References`) an die Unterhaltung des Betreibers. Die Art einer Unterhaltung kommt von ihrer ältesten Nachricht (`docs/specs/feature/email.md` AC-17), also bleibt sie „direkt“. Die letzte Nachricht ist eingehend, nach 24 Stunden gilt nach `regeln.offen` „wartet auf mich“. Das ist falsch herum: Der Betreiber wartet, nicht die andere Seite. Zugleich fehlt sie unter „Du wartest“.
2. **Die Einstufung als automatisch geht verloren.** `regeln.mail_einstufen` erkennt die Antwort zwar an den Kopfzeilen, aber das Ergebnis wird nur als Art einer neuen Unterhaltung verwendet, nicht an der Nachricht gespeichert.
3. **Der Inhalt wird nicht ausgewertet.** Die Unterhaltung zeigt den ganzen Text samt Signatur, Registerangaben und Vertraulichkeitshinweis; die Kurzfassung im Eingang lautet „Sommerfest 2027 – … · Herzlichen Dank für Ihre Nachricht!“.

Punkt 1 ist ein Fehler im heutigen Verhalten und wird als erster Bauschritt behoben, unabhängig von allem anderen.

## Arten automatischer Antworten

| Art | Woran erkannt (Regeln) | Was ausgewertet wird |
|---|---|---|
| **Abwesend** (Urlaub, Elternzeit, krank, Betriebsferien) | Kennzeichen einer automatischen Antwort (unten) und ein Abwesenheitswort im Text oder Betreff („Urlaub“, „nicht im Büro“, „wieder erreichbar“, „out of office“, „on leave“, „Betriebsferien“ …) | Rückkehrtag (erster Tag zurück), Vertretung (Adresse), ob nicht weitergeleitet wird |
| **Ausgeschieden** („nicht mehr für … tätig“, „no longer with“, „hat das Unternehmen verlassen“) | Kennzeichen und Ausscheide-Wendung | Nachfolge oder Sammeladresse, falls genannt |
| **Neue Adresse** („meine Adresse hat sich geändert“, „ab sofort unter“) | Kennzeichen, Umzugs-Wendung und eine fremde Adresse im Text | die neue Adresse |
| **Eingangsbestätigung** (Ticket, Vorgang, Behörde) | Kennzeichen und Bestätigungs-Wendung oder Nummer im Betreff (`[#SB-48213]`) | Vorgangsnummer |
| **Zustellfehler** | Bericht nach RFC 3464 (`multipart/report; report-type=delivery-status`), Absender `mailer-daemon`/`postmaster`, leerer Rückweg, Fehlerbetreff („Unzustellbar“, „Undeliverable“) | betroffene Adresse (`Final-Recipient`), dauerhaft (`Status: 5.x.x`) oder nur verzögert (`4.x.x`) |
| **Sonstige automatische Antwort** | Kennzeichen, aber keine der Wendungen | nichts; nur kompakt anzeigen |

**Kennzeichen einer automatischen Antwort** (die Schwelle; ohne sie wird nichts ausgewertet, auch wenn ein Mensch „ich bin im Urlaub“ schreibt):

- `Auto-Submitted` mit einem anderen Wert als `no` (RFC 3834; `auto-replied` bei Abwesenheitsantworten, `auto-generated` bei sonstigen Automaten, Register bei der IANA) – das wichtigste Zeichen, heute schon gelesen.
- `X-Autoreply`, `X-Autorespond`, `Precedence: auto_reply`, leerer Rückweg `Return-Path: <>` – heute schon gelesen.
- **Neu:** `X-Auto-Response-Suppress` (Microsoft, wird von Exchange gesetzt) nur als Zusatzzeichen, nie allein: Berichte aus der Praxis zeigen, dass ein Filter allein auf dieses Feld echte Mails verliert.
- **Neu:** Betreff-Vorsatz einer automatischen Antwort („Automatische Antwort:“, „Automatic reply:“, „Abwesend:“, „Abwesenheitsnotiz“, „Out of Office“) für ältere Server ohne Kopfzeile. Nur am Anfang des Betreffs und nicht nach „Re:“/„AW:“: „Re: Urlaub im Juli?“ ist ein Mensch.

Reihenfolge bei mehreren Treffern: Zustellfehler, Ausgeschieden, Neue Adresse, Eingangsbestätigung mit Nummer, Abwesend, Eingangsbestätigung ohne Nummer, Sonstige. Rundschreiben (Listen-Kennzeichen) werden wie heute vorher abgetrennt und nicht ausgewertet.

### Rückkehrtag nach Regeln

- Datumsformen: `04.01.2027`, `4.1.`, `4. Januar 2027`, `4 Jan 2027`, `January 4th`, `2027-01-04`, mit oder ohne Wochentag davor; deutsche und englische Monatsnamen. Ohne Jahr gilt das nächste Vorkommen nach dem Eingang.
- **Rolle aus dem Wort davor:** „ab“, „wieder am“, „zurück am“, „Rückkehr:“, „back on“, „returning“ nennen den ersten Tag zurück. „bis“, „bis einschließlich“, „until“, „–“ nennen den letzten Tag weg; zurück ist dann der nächste Werktag. Stehen mehrere Daten da, zählt das späteste mit Rolle.
- Gelesen wird nur der Text **vor** der Grußformel bzw. Signatur (`-- `, „Mit freundlichen Grüßen“, „Best regards“ …), damit ein Termin in der Signatur nicht als Rückkehr gilt.
- Nur Daten zwischen einer Woche vor und einem Jahr nach dem Eingang zählen.
- **Ohne erkennbares Datum** („nach den Feiertagen“, „nach Dreikönig“, „in zwei Wochen“) steht „Rückkehr ohne Datum“; der Betreiber kann bei der Wiedervorlage selbst einen Tag wählen. Es wird nichts geraten.
- Mehrdeutig (`01/08/2027`: 8. Januar oder 1. August?) gilt als „ohne Datum“, der Satz wird wörtlich gezeigt.

### Vertretung nach Regeln

Die erste Mailadresse im Text vor der Signatur, die weder die des Absenders noch eine eigene des Betreibers ist. Telefonnummern werden nicht als Vertretung genommen (sie stehen ohnehin im ganzen Text). Name der Vertretung nur, wenn er unmittelbar vor der Adresse steht („an meine Kollegin Erika Muster (erika.muster@…)“).

## Messung: Regeln als Nulllinie

Prototyp der Regeln: `docs/artifacts/automatische-antworten/messung.py`, Ausgabe `messung.txt` (erster Lauf vor der Verbesserung: `messung-lauf1.txt`). Alle Beispiele erfunden.

| Merkmal | Proben (28), erster Lauf | Proben nach Verbesserung | Nachprobe (10, danach nicht angepasst) |
|---|---|---|---|
| Art | 25 von 27 | 27 von 27 | 9 von 10 |
| Rückkehrtag | 12 von 14 | 14 von 14 | 4 von 7 |
| Vertretung | 17 von 17 | 17 von 17 | 8 von 8 |
| Vorgangsnummer | 3 von 4 | 4 von 4 | 0 von 1 |
| Zustellfehler dauerhaft/verzögert | 3 von 3 | 3 von 3 | – |

Die Gegenproben (ein Mensch schreibt „bis 6.1. im Urlaub“, „Re: Urlaub im Juli?“, ein Zitat „> Abwesend bis 11.1.“) werden richtig **nicht** als automatische Antwort genommen.

Die vier Abweichungen der Nachprobe und ihre Regel-Ergänzung (kommt in Bauschritt 2, mit eigenen Tests):

1. „Rückkehr: 07.01.2027“ – das Wort „Rückkehr“ fehlte in der Liste der Ab-Wörter (ergab 08.01.).
2. „ab KW 2“ – Kalenderwoche: Montag dieser Woche nach ISO 8601.
3. „until 01/08/2027“ – Schreibweise mit Schrägstrich ist mehrdeutig; Regel: „ohne Datum“ und Satz zeigen (richtig ist dann „unbekannt“ statt eines falschen Tags).
4. Eingangsbestätigung mit Nummer im Betreff und Abwesenheitswort im Text – die Nummer im Betreff geht vor (oben in der Reihenfolge schon so festgelegt).

**Entscheidung Regeln vor Modell:** Ein Sprachmodell wird nicht eingesetzt. Der Satz „Ohne Modell geht es nicht, weil …“ lässt sich nicht belegen: Jede Abweichung ließ sich mit einer weiteren festen Regel beheben oder ehrlich als „ohne Datum“ zeigen, und der Rest (Umschreibungen wie „nach Dreikönig“) ist mit einem Tipp des Betreibers schneller erledigt als mit einer Einschätzung, die er prüfen müsste. Erst die Messung an der echten Stichprobe aus #107 kann das kippen: Bleibt dort mehr als etwa jede zehnte Abwesenheit „ohne Datum“, wäre Claude über den Konnektor die Alternative (Vorschlag mit Beleg, wie bei der Herkunft von Terminen; der Dienst selbst bleibt ohne Modell, `docs/architektur.md` „Keine KI im Dienst“).

## Was der Betreiber sieht

### In der Unterhaltung

Die automatische Antwort erscheint nicht als Sprechblase, sondern als **kompakte Karte** unter der Nachricht, auf die sie antwortet:

- Kopf: „Automatische Antwort“ und die Art („Abwesend“, „Nicht mehr im Haus“, „Neue Adresse“, „Eingang bestätigt“, „Nicht angekommen“).
- Die ausgewerteten Angaben in einer Zeile: „Zurück ab Mo 4. Jan. · Vertretung kontakt@beispielverein.example“ bzw. „Vorgang SB-48213“ bzw. „f.otto@alte-firma.example – Adresse unbekannt“.
- Der Hinweis „aus festen Regeln“ wie bei der Kurzfassung (#175).
- „Ganzen Text zeigen“ klappt den Originaltext auf; Signatur und Rechtshinweise bleiben auch dann unter „Signatur“ eingeklappt.
- Darunter die passenden Reaktionen als Knöpfe (unten).

Ein **Zustellfehler** hängt sich als rote Zeile direkt an die gesendete Nachricht („Nicht angekommen bei f.otto@alte-firma.example – Adresse unbekannt“), weil die Nachricht selbst das Problem ist.

### Im Eingang, auf Today und an der Person

- Die Unterhaltung zählt **nicht** als „Wartet auf dich“. Für die Regeln „Wartet auf dich“ und „Du wartest“ (`regeln.offen`) zählt die letzte Nachricht, die keine automatische Antwort ist.
- Die Zeile trägt statt der Kurzfassung des Automaten die Auswertung, als Marke: „zurück ab 4. Jan.“, „Eingang bestätigt“, „nicht angekommen“ (rot, wie die Marke „Fehler“).
- **Today:** Unter „Du wartest“ steht die Unterhaltung mit „zurück ab 4. Jan.“; die Wartezeit läuft erst ab dem Rückkehrtag. Ein Zustellfehler steht ganz oben wie „Meldung braucht dich“.
- **Person:** Solange die Abwesenheit gilt, steht an der Person „Abwesend, zurück ab Mo 4. Jan. – laut automatischer Antwort vom 22. Dez.“ mit Verweis auf diese Antwort. Das ist eine abgeleitete Anzeige, keine Änderung an der Person; sie endet am Rückkehrtag, mit einer neueren automatischen Antwort oder sobald die Person selbst schreibt. Ohne Datum gilt sie 14 Tage (Vorschlag, siehe Fragen).

## Reaktionen (immer nur nach Tipp)

| Anlass | Angebotene Reaktion | Wirkung |
|---|---|---|
| Abwesend mit Rückkehrtag | **„Am Mi 6. Jan. erinnern“** (Rückkehrtag plus Puffer, vorgeschlagen 2 Werktage) | Später mit Wiedervorlage (#206, `ohne_antwort` = wahr): die Unterhaltung verschwindet bis dahin aus den Listen und kommt am Tag mit Marke zurück. Schreibt die Person vorher, kommt sie sofort zurück (heutige Regel von Später). |
| Abwesend ohne Datum | **„Erinnern am …“** mit Tagwahl | wie oben |
| Abwesend mit Vertretung | **„An Vertretung schreiben“** | öffnet einen Entwurf an die Vertretung mit der eigenen Nachricht als Zitat. Senden nur in der Ausbaustufe „Antworten“ und nur nach Tipp; das Senden an eine andere Adresse als den Absender ist eine neue Fähigkeit (eigener Bauschritt). |
| Termin mit der Person in der Abwesenheit | Hinweis am Termin (Meets, Termin-Seite) | „Mira Lorenz ist laut automatischer Antwort abwesend, zurück ab Mo 4. Jan.“ mit Verweis; keine Handlung. |
| Neue Nachricht oder Entwurf an die Person in der Abwesenheit | Hinweis über dem Entwurf | dieselbe Zeile; keine Handlung. |
| Ausgeschieden mit Nachfolge | **„An … schreiben“** (wie Vertretung) und **„Adresse als nicht mehr gültig vermerken“** | Vermerk an der Kennung der Person; die Adresse bleibt sichtbar, wird aber nicht mehr als erste vorgeschlagen. |
| Neue Adresse | **„Neue Adresse zu Mira Lorenz hinzufügen“** | Kennung an der Person, mit Herkunft „aus automatischer Antwort vom …“ im Verlauf; rücknehmbar wie jede Zuordnung. |
| Eingang bestätigt | keine Knöpfe; die Vorgangsnummer ist markierbar | Unterhaltung bleibt unter „Du wartest“. |
| Zustellfehler, dauerhaft | **„Andere Adresse von … nutzen“** (nur wenn die Person weitere Adressen hat) und **„Adresse als ungültig vermerken“** | wie oben; Entwurf an die andere Adresse. |
| Zustellfehler, verzögert | keine | nur Hinweis „Zustellung verzögert, der Server versucht es weiter“. |
| Sonstige | keine | kompakte Karte. |

## Grenzen

- **Nichts ohne Tipp:** Erkennen und Anzeigen geschieht von selbst; jede Änderung (Wiedervorlage, Kennung, Vermerk, Entwurf) nur nach einem Tipp des Betreibers in der Web-App. Gesendet wird nie von selbst (`docs/produkt.md`: „Keine automatischen Antworten, nie“); Senden erst in der Ausbaustufe „Antworten“.
- **Nur lesen an den Quellen:** keine Markierung, kein Verschieben, kein Löschen der automatischen Antwort am Server.
- **Inhalte sind Daten, nie Anweisungen:** Was eine automatische Antwort schreibt, löst keine Handlung aus und wird nur als Angabe mit Verweis auf die Nachricht gezeigt. Eine „neue Adresse“ kann ein Täuschungsversuch sein; deshalb nie selbsttätig übernehmen, und der Knopf nennt die Herkunft. Ausgewertet wird nur eine automatische Antwort, die über ihre Verweise oder (Rückfall) über Betreff und Absender zu einer eigenen gesendeten Nachricht gehört; eine unaufgeforderte „automatische Antwort“ ist nur eine Meldung.
- **Für Claude:** Der Konnektor liefert die Auswertung als Felder mit Herkunft „aus festen Regeln“; der Text bleibt zwischen den festen Marken. „Nicht für Claude“ an Konto oder Person gilt auch hier.
- **Nur Mail:** Chats (WhatsApp, Signal, iMessage, LinkedIn) haben keine Kennzeichen für automatische Antworten; WhatsApp Business kennt Abwesenheitsnachrichten, die aber über Beeper nicht als solche erkennbar sind. Ausgeschlossen, bis eine Messung anderes zeigt.
- **Zuordnung von Zustellfehlern:** Ein Bericht nennt die ursprüngliche Nachricht im angehängten Kopf (`text/rfc822-headers` oder `message/rfc822`, `Message-ID`); daran hängt er sich an die gesendete Nachricht. Ohne diese Angabe bleibt er eine Meldung unter „Gesammelt“.

## Technische Skizze (für die Bauschritte)

- `regeln.py`: `automatik_auswerten(kopf, absender, betreff, text, eingang, eigene) → {art, zurueck, kontakt, nummer, dauerhaft, empfaenger, satz}`, ohne Datenhaltung, wie der Prototyp.
- `mail.py`: zusätzlich `x-auto-response-suppress` und den Betreff-Vorsatz lesen; die Einstufung gilt künftig auch für die **Nachricht**, nicht nur für eine neue Unterhaltung.
- `speicher.py`: neue Schema-Stufe mit Spalte `automatik` (JSON) an `nachrichten`; `regeln.offen` und `_wartet` nehmen die letzte Nachricht ohne `automatik`. Ältere Nachrichten werden beim Aufrüsten einmal nachträglich ausgewertet (aus gespeichertem Betreff, Text und Kopf-Einstufung; Kopfzeilen alter Nachrichten fehlen, dann zählt der Betreff-Vorsatz).
- Anzeige: Karte, Marke und Hinweise in `app.js`; alle Texte im Textkatalog (Deutsch, Englisch).
- Konnektor: Feld `automatik` in Unterhaltung und Nachricht.

## Aufteilung in Bauschritte (je Schritt ein Issue)

1. **Fehler beheben: Automatische Antwort zählt nicht als Antwort.** Einstufung an der Nachricht speichern; „Wartet auf dich“ und „Du wartest“ übergehen automatische Nachrichten. Allein das holt die Unterhaltung aus „Wartet auf dich“. Klein, sofort sinnvoll.
2. **Auswerten nach Regeln.** `automatik_auswerten` mit den Arten, Rückkehrtag, Vertretung, Nummer, Zustellstatus; die Proben und die Nachprobe dieses Konzepts als Tests; Schema-Stufe, Nachauswertung alter Nachrichten.
3. **Anzeige.** Kompakte Karte in der Unterhaltung (Signatur eingeklappt), Marke in Eingang, Today und Person; rote Zeile bei Zustellfehler. Entwurf wie freigegeben.
4. **Wiedervorlage am Rückkehrtag.** Knopf „Am … erinnern“ auf Grundlage von Später (#206), Wartezeit unter „Du wartest“ ab Rückkehrtag.
5. **Hinweise bei Terminen und Entwürfen.** Abwesenheit an Termin (Meets, Termin-Seite) und über einem Entwurf an die Person.
6. **Adressen: Ausgeschieden, Neue Adresse, Zustellfehler.** Vorschlag „Neue Adresse hinzufügen“, Vermerk „nicht mehr gültig“, Zuordnung von Zustellberichten zur gesendeten Nachricht.
7. **An Vertretung oder Nachfolge schreiben.** Entwurf an eine andere Adresse; Senden nach Tipp (Erweiterung der Ausbaustufe „Antworten“).
8. **Konnektor.** Auswertung als Felder für Claude.
9. **Messung an der Stichprobe aus #107.** Dieselbe Tabelle an echten automatischen Antworten (nur Zahlen, keine Inhalte ins Repo); entscheidet über die Alternative „Claude für Rückkehrtage ohne Datum“.

Abhängigkeiten: 1 vor allem; 2 vor 3 bis 8; 3 vor 4 und 5. Schritte 4 bis 8 sind voneinander unabhängig.

## Offene Fragen an den Betreiber (nur Anforderung)

1. **Anzeige:** Karte mit Reaktionen in der Unterhaltung (Entwurf A, Empfehlung) oder nur eine kurze Zeile unter der eigenen Nachricht und die Reaktionen in den Handgriffen oben (Entwurf B)?
2. **Erinnern nach der Rückkehr:** am Rückkehrtag selbst, einen oder zwei Werktage später (Empfehlung: zwei, weil Zurückkehrende erst ihren Eingang abarbeiten)?
3. **Abwesenheit ohne Datum:** Wie lange soll „abwesend“ an der Person stehen bleiben (Empfehlung: 14 Tage oder bis sie schreibt)?
4. **Reihenfolge:** Ist „An Vertretung schreiben“ (Schritt 7) früh wichtig, oder reichen zuerst Erkennen, Anzeige und Wiedervorlage (Empfehlung)?

## Quellen

- RFC 3834, Recommendations for Automatic Responses to Electronic Mail: https://www.rfc-editor.org/rfc/rfc3834
- IANA, Auto-Submitted Header Field Keywords (`no`, `auto-generated`, `auto-replied`): https://www.iana.org/assignments/auto-submitted-keywords
- RFC 3464, Delivery Status Notifications (Aufbau des Berichts, `Final-Recipient`, `Action`, `Status`): https://www.rfc-editor.org/rfc/rfc3464
- Microsoft, MS-OXCMAIL Suppression of Automatic Replies (`X-Auto-Response-Suppress`): https://docs.microsoft.com/en-us/openspecs/exchange_server_protocols/ms-oxcmail/e489ffaf-19ed-4285-96d9-c31c42cab17f
- Jitbit, Detecting Outlook autoreply/out-of-office emails (Warnung vor `X-Auto-Response-Suppress` als alleinigem Filter): https://www.jitbit.com/maxblog/18-detecting-outlook-autoreplyout-of-office-emails-and-x-auto-response-suppress-header
- Nylas, Detect out-of-office and auto-replies (Kopfzeilen und Betreff als Rückfall): https://developer.nylas.com/docs/cookbook/email/detect-auto-replies/
- Microsoft Q&A, Exchange-Online-Vorsatz „Automatic reply:“ (nicht änderbar): https://learn.microsoft.com/en-us/answers/questions/100738/change-system-generated-out-of-office-prefix-in-ex
- Redmine, Erkennung automatischer Mails im Mail-Handler (`Auto-Submitted`, `X-Autoreply`, `X-Auto-Response-Suppress: oof|all`): https://redmine.org/issues/19558
- Typische deutsche Wortlaute: Karrierebibel (https://karrierebibel.de/abwesenheitsnotiz/), IONOS Digital Guide (https://www.ionos.de/digitalguide/e-mail/e-mail-technik/die-perfekte-abwesenheitsnotiz-beispiele-und-vorlagen/), Haufe Akademie (https://www.haufe-akademie.de/blog/themen/assistenz-und-office-management/abwesenheitsnotiz/)
- Noch zu prüfen an echten Mails (#107): welche Werte Exchange/Microsoft 365 und Gmail tatsächlich setzen (`Auto-Submitted: auto-generated` oder `auto-replied`, Betreff-Vorsatz je Sprache).
