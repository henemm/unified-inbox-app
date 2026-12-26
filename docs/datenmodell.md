# Datenmodell

Entwurf, auf dem Stand der Entscheidungen vom 23.12.2026 ([`adr/0002-zugang-im-internet.md`](adr/0002-zugang-im-internet.md)). Hier steht, was es gibt und wie es zusammenhängt. Die endgültigen Tabellen für Nachrichten, Personen und Termine entstehen im Grundgerüst (Paket 1), die für Anmeldung und Zugänge mit der Web-App (Paket 4), das Leseprotokoll mit dem Konnektor (Paket 5).

## Überblick

```
Konto ──< Unterhaltung ──< Nachricht ──< Anhang
                │              │
                │              ├── Absender  ─┐
                │              └── Empfänger ─┼──> Kennung >── Person
                │                             │                  │
Termin ──< Teilnehmer ────────────────────────┘                  ├──< Notiz
   │                                                             └──< Merkmal
   └──< Herkunft >── Nachricht

Einschätzung, Zusage, Überblick  ──< Beleg >── Nachricht

Passkey ──< Sitzung                  (Anmeldung an der Web-App)
Konnektor-Zugang ──< Leseprotokoll   (Zugänge von Claude)
```

Zwei Kennzeichen ziehen sich durch das Modell: **„Nicht für Claude“** an Konto und Person, **„Gruppe ausgewählt“** an der Unterhaltung.

## Quellen

- **Konto:** eine angebundene Quelle (etwa „Mail privat“, „WhatsApp“, „Kalender“). Art, Bezeichnung, Zustand (läuft, gestört seit …), Abruf-Marke, Kennzeichen **„Nicht für Claude“** (siehe [Ausnahmen für Claude](#ausnahmen-für-claude)). Zugangsdaten stehen nicht in der Datenbank, sondern in den Einstellungen der Instanz.
- **Eigene Kennungen:** die Adressen und Nummern des Betreibers selbst. Daraus ergibt sich die Richtung jeder Nachricht.
- **LinkedIn-Kontakt:** ein eigener Kontakt auf LinkedIn (Profil, Name, Tag der Verbindung), auch wenn es nie eine Nachricht gab. Er ist keine Person und keine Kennung. Schlüssel ist das Profil in derselben Schreibweise wie bei Kennungen. Was an der Quelle verschwindet, bleibt. Seit Datenbank-Stufe 5 (#36) trägt er den Namensschlüssel seines Namens (beim Aufnehmen berechnet, ältere Zeilen nachgefüllt).

### Abgleich mit LinkedIn-Kontakten (#36)

Akzeptanzkriterien in [`specs/fast/linkedin-abgleich.md`](specs/fast/linkedin-abgleich.md).

- **Treffer** werden beim Lesen berechnet, nicht gespeichert: *genau* bei gleichem Namensschlüssel, *ähnlich*, wenn die Wörter des einen Namens alle im anderen stecken (Zusatz, zweiter Vorname; „ue“ gilt wie „ü“; beide mit mindestens zwei Wörtern). Passen mehrere Kontakte, gelten alle und sind *mehrdeutig*. Der Name aus einer Mailadresse zählt nicht.
- **An der Person** steht das Feld `linkedin`: je Kontakt Profil, Name, Tag der Verbindung, Stand (*bestätigt*, *vermutet*, *abgelehnt*), Grund (*eigen*, *genau*, *ähnlich*) und ob es mehrdeutig ist. Hat die Person schon ein Profil, das ein Kontakt ist, steht nur dieses da. Ein vermuteter Treffer ändert die Person nicht, und aus einem Kontakt ohne Nachricht entsteht keine Person.
- **Hat das Profil schon eine eigene Person** (aus LinkedIn-Nachrichten), entsteht zusätzlich ein Vorschlag mit dem Grund `linkedin`; dafür gelten die Regeln der Vorschläge (Verwerfen, „Nicht für Claude“, Zusammenführen).
- **Entscheiden** darf nur der Betreiber: „Ja“ ordnet das Profil zu oder führt mit der Person des Profils zusammen; „Nein“ verwirft das Paar oder steht, ohne eigene Person, in der Tabelle **`linkedin_abgelehnt`** (Person, Profil). Ein „Nein“ gilt auch, wenn das Profil später eine eigene Person bekommt. Alles ist umkehrbar: über das Lösen der Kennung, das Zurücknehmen der Zusammenführung (danach gilt das Paar als abgelehnt) oder ein späteres „Ja“.

## Unterhaltungen und Nachrichten

- **Unterhaltung:** Bündel zusammengehöriger Nachrichten in einem Konto. Bei Mail der Gesprächsfaden (über die Verweise im Kopf der Mail), bei Chats der Chat. Titel, Art (direkt, Gruppe, Rundschreiben, automatisch, an mich selbst), letzter Zeitpunkt. Bei Gruppen-Chats dazu das Kennzeichen **„Gruppe ausgewählt“** (siehe [Gruppen](#gruppen)).
- **Nachricht:** Kennung der Quelle (für „nicht doppelt“; LinkedIn nennt keine, dort ist sie ein Prüfwert aus Unterhaltung, Absender, Zeitpunkt und Text; als Absender zählt „ich“ oder „Gegenüber“, nur in Gruppen das Profil oder der Name), Zeitpunkt, Richtung (eingehend, ausgehend), Absender, Empfänger, Betreff, Text, Verweis auf das Original, Adresse zum Öffnen in der Original-App, soweit es eine gibt.
- **Anhang:** zunächst nur Name, Art und Größe. Der Inhalt wird erst auf Wunsch geholt und nicht dauerhaft gespeichert (spart Platz und verkleinert, was im Ernstfall abhandenkommen kann).
- **Volltext:** ein Suchindex über Betreff und Text (SQLite FTS5).

### Gruppen

Entschieden: Aus Gruppen-Chats werden Nachrichten **nur gespeichert, wenn die Gruppe ausgewählt ist**.

Das Kennzeichen „Gruppe ausgewählt“ an der Unterhaltung hat drei Werte:

| Wert | Bedeutung | Was gespeichert wird |
|---|---|---|
| noch nicht entschieden | Gruppe ist neu aufgetaucht | nur der Eintrag der Gruppe (Konto, Kennung, Titel), keine Nachrichten |
| ausgewählt | „einlesen“ | Nachrichten wie in jeder anderen Unterhaltung |
| nicht ausgewählt | „nicht einlesen“ | nur der Eintrag der Gruppe, keine Nachrichten (nach einer Abwahl noch 30 Tage die alten, siehe unten) |

- Der Abruf kennt die Liste der Gruppen und legt für jede einen Eintrag an, damit die Web-App sie zur Auswahl zeigen kann.
- Das Kennzeichen setzt nur der Betreiber in der Web-App. Der Konnektor hat dafür kein Werkzeug.
- Für direkte Chats, Mails und Termine hat das Kennzeichen keine Bedeutung.
- **Abwählen einer Gruppe** ([Entscheidungen](offene-entscheidungen.md#gruppe-wieder-abwählen)): Die Unterhaltung merkt sich den Zeitpunkt der Abwahl. Ab dann kommt nichts Neues hinzu, und der Konnektor liefert aus der Gruppe nichts mehr aus. Nach 30 Tagen löscht der Dienst ihre Nachrichten endgültig, samt Anhängen, Suchindex und den Einordnungen, die sich nur auf diese Nachrichten stützen; der Eintrag der Gruppe bleibt. Wird die Gruppe vorher wieder ausgewählt, verfällt die Frist, und es wird nichts gelöscht.

### Persönlich
- **Persönlich** ist eine Sicht auf die Unterhaltungen, keine neue Art: alle direkten Unterhaltungen plus Gruppen, die der Betreiber ausgewählt hat. Rundschreiben, automatische Mails und Mails an mich selbst sind es nicht, abgewählte und noch unentschiedene Gruppen auch nicht.
- Der Betreiber kann einen **Absender** dauerhaft als persönlich festlegen (Tabelle `persoenliche_absender`, ein Eintrag je Kennung). Die Festlegung hängt an der Kennung, geht der Einstufung vor, gilt auch für ältere Nachrichten und bleibt bei neuen und beim erneuten Einlesen. Sie gilt für Unterhaltungen, die keine Gruppe sind; eigene Kennungen lassen sich nicht festlegen. Der Konnektor hat dafür kein Werkzeug.
- Jede Unterhaltung trägt das Feld `persoenlich` (0 oder 1).

### Einstufung von Mails (feste Regeln)

| Art | Woran erkannt |
|---|---|
| persönlich | an mich direkt adressiert, keine Listen-Kennzeichen |
| Rundschreiben | Listen-Kennzeichen im Kopf (Abmelde-Adresse, Listen-Kennung) |
| automatisch | Absender ohne Antwortmöglichkeit, Dienst-Absender (ganzer Name vor dem „@“ ohne Trennzeichen: `alert(s)`, `alarm(s)`, `notification(s)`, `notify`, `monitor`, `monitoring`, `mailer`), Kennzeichen für automatische Mails |
| an mich selbst (`an_mich`) | von einer eigenen Adresse nur an eigene Adressen (Notiz an sich selbst, Bericht eines eigenen Skripts), auch aus „Gesendet“; Kennzeichen für automatische Mails und Listen gehen vor. Nie Persönlich, nie „Wartet auf dich“ oder „Du wartest“, keine Person; auffindbar über die Art-Auswahl und unter „Übrige“ |

Die Einstufung ist ein Vorschlag des Dienstes und lässt sich je Absender festlegen.

## Personen und Kennungen

Gebaut mit Paket 3; Akzeptanzkriterien in [`specs/feature/personen.md`](specs/feature/personen.md).

- **Person:** Anzeigename, freie Notiz, Merkmale, erster und letzter Kontakt (errechnet), Kennzeichen **„Nicht für Claude“** (siehe [Ausnahmen für Claude](#ausnahmen-für-claude)).
- **Kennung:** Art (Mailadresse, Telefonnummer, Profil je Netzwerk), Wert in einheitlicher Schreibweise (Adressen klein geschrieben, Nummern im internationalen Format; ein Chat-Profil, das selbst eine Nummer ist, wird zu dieser Nummer), gehört zu höchstens einer Person, mit **Stand der Zuordnung**:
  - *sicher:* vom Dienst erkannt (die Person ist aus dieser Kennung entstanden);
  - *bestätigt:* vom Betreiber festgelegt, auch durch eine Zusammenführung;
  - *vorgeschlagen:* Vermutung, noch nicht wirksam (vorgesehen, bisher erzeugt das nichts);
  - *vergessen:* Die Person wurde vergessen; die Kennung bekommt von selbst keine neue.
- **Personen entstehen von selbst** aus den Beteiligten persönlicher Unterhaltungen und ausgewählter Gruppen: je Adresse oder Nummer eine Person. **Keine Person** entsteht für Rundschreiben, automatische Absender und Adressen ohne Antwortmöglichkeit; sie werden als Absender geführt, nicht als Kontakt.
- **Vorschlag:** die Vermutung, zwei Personen seien dieselbe, mit Grund, Urheber (Dienst oder Claude) und Belegen (Nachrichten). Der Dienst schlägt vor bei gleichem Namen, wenn eine Mail-Signatur die Nummer einer anderen Person nennt, bei Mailadressen, die sich nur im Zusatz hinter „+“ unterscheiden, und wenn ein Name zu einem LinkedIn-Kontakt passt, dessen Profil eine andere Person hat (Grund `linkedin`); Claude darf über den Konnektor ebenfalls vorschlagen, nur mit Beleg. **Wirksam wird ein Vorschlag erst nach Bestätigung.** Ein verworfenes Paar wird nicht wieder vorgeschlagen.
- **Zusammenführung:** Zwei Personen werden eine; eine bleibt, die andere geht in ihr auf. Gelöscht wird dabei nichts: Die aufgenommene Person ruht (mit Name, Notiz, Merkmalen), nur ihre Kennungen gehören solange der anderen. Darum lässt sich **jede Zusammenführung vollständig zurücknehmen**; was der Betreiber seither an der bleibenden Person geändert hat, bleibt bei ihr.
- **Signatur:** Telefonnummern aus den letzten Zeilen eingehender Nachrichten, als Grundlage für Vorschläge.

### Was das Mini-CRM daraus rechnet

- Kontakt-Geschichte: alle Unterhaltungen einer Person über alle Kanäle, zeitlich geordnet. Erster und letzter Kontakt zählen direkte Unterhaltungen ganz, aus Gruppen nur, was die Person selbst geschrieben hat.
- „Woher du sie kennst“, Nulllinie (#69): `woher.erster = {zeit, kanal, nachricht, wer}` ist die älteste Nachricht mit derselben Abgrenzung wie der erste Kontakt; `wer` ist `ich` (ausgehend) oder `person`. Termine zählen nicht; ohne Nachricht ist `erster` leer. Rein aus Regeln, ohne Sprachmodell.
- „Wartet auf mich“ (in der Web-App „Wartet auf dich“): letzte Nachricht einer direkten Unterhaltung ist eingehend und älter als eine einstellbare Frist (Vorgabe 24 Stunden). Der Betreiber kann es von Hand abhaken (Tabelle `erledigt`: Unterhaltung, die Nachricht, die beim Abhaken die letzte war, Zeit, wer); das gilt nur bis zur nächsten eingehenden Nachricht, denn dann ist die letzte Nachricht eine andere.
- „Ich warte“ (in der Web-App „Du wartest“): letzte Nachricht ist ausgehend, enthält eine Frage oder ist von Hand als wartend markiert (Tabelle `wartend`, gleicher Aufbau), und ist älter als eine einstellbare Wartezeit (Vorgabe 48 Stunden; gilt auch für Markiertes). Eine neue Nachricht hebt die Markierung auf.
- Beides nur, solange die letzte Nachricht nicht älter ist als eine zweite Frist (Vorgabe 90 Tage); danach ist es Geschichte.
- Funkstille: Personen mit Merkmal (etwa „wichtig“), deren letzter Kontakt länger zurückliegt als gewünscht. Noch nicht gebaut ([Entscheidungen](offene-entscheidungen.md#personen-was-von-selbst-geschieht-und-was-nur-vorgeschlagen-wird)).

## Ausnahmen für Claude

Entschieden: Ausnahmen gibt es **je Konto und je Person**, als Kennzeichen „Nicht für Claude“.

- Der Konnektor liefert Ausgenommenes nie aus: keine Nachrichten, Personen und Termine, auch nicht in Suche, Zählungen oder als Teilnehmer eines Termins.
- **Konto ausgenommen:** Alles aus diesem Konto bleibt Claude verborgen (Unterhaltungen, Nachrichten, bei einem Kalender-Konto die Termine, bei LinkedIn auch die Kontakte im Feld `linkedin` einer Person).
- **Person ausgenommen:** Die Person selbst, ihre Kennungen, Notizen und Merkmale sowie die Nachrichten, in denen sie Absender oder Empfänger ist, bleiben Claude verborgen.
- **Im Zweifel verborgen:** Eine Person, die ein offener Vorschlag mit einer ausgenommenen Person verbindet, bleibt bis zur Entscheidung ebenfalls verborgen. Eine Person, die Claude in keiner sichtbaren Unterhaltung begegnet (etwa nur in einem ausgenommenen Konto), gibt es für Claude nicht; von den Adressen einer Person sieht Claude nur die, die in sichtbaren Unterhaltungen vorkommen.
- Grenzfälle (etwa eine ausgewählte Gruppe, in der eine ausgenommene Person mitschreibt, oder ein Termin mit einer ausgenommenen Person unter mehreren Teilnehmern) regelt das Konnektor-Paket im Einzelnen. Im Zweifel wird nicht ausgeliefert.
- Das Kennzeichen setzt nur der Betreiber in der Web-App. Der Konnektor hat dafür kein Werkzeug.
- Die Ausnahme betrifft **nur Claude**. In der Web-App, in der Suche dort und im Vorrat auf dem Handy bleibt alles sichtbar.
- Der Tagesüberblick nennt, wie viel wegen Ausnahmen nicht berücksichtigt wurde. Das ist eine einzige Gesamtzahl, die der Dienst selbst beisteuert; sie nennt keine Konten, Personen oder Inhalte. Alle anderen Zählungen des Konnektors (etwa „wartet auf mich“) rechnen Ausgenommenes nicht mit.

Die Prüfung sitzt an einer Stelle im `speicher`, nicht in den einzelnen Werkzeugen, damit kein Werkzeug sie vergessen kann.

## Termine und Herkunft

- **Kalender:** ein privater (iCloud) und ein dienstlicher (Google), je ein Konto. **Alle Termine** aus beiden werden eingelesen und verknüpft.
- **Termin:** Kennung aus dem Kalender, Titel, Beginn, Ende, Ort, Veranstalter, Teilnehmer (als Kennungen, also zu Personen auflösbar).
- **Abgesagt** (seit Datenbank-Stufe 9, #75): Ein an der Quelle abgesagter Termin wird ausgeblendet, nicht gelöscht; er bleibt samt Teilnehmern und Herkunft gespeichert ([Entscheidung](offene-entscheidungen.md#kalender-abgesagte-termine)).
- **Zusage eines Teilnehmers** (seit Datenbank-Stufe 17, #111): Spalte `teilnehmer.zusage` mit `zugesagt`, `abgesagt`, `vielleicht` oder `offen` (aus `PARTSTAT` des Kalenders, bei Google aus `responseStatus`); NULL heißt unbekannt, etwa wenn der Kalender nichts angibt. Jeder Abruf gleicht sie mit dem Kalender ab. Teilnehmer aus Einladungs-Mails haben NULL, bis der Kalender dieselbe Person liefert; ältere Zeilen bleiben NULL bis zum nächsten Abruf.
- **Herkunft:** Verbindung zwischen Termin und Nachricht mit **Grundlage** und **Stufe**:

| Stufe | Grundlage | Wer legt sie an |
|---|---|---|
| sicher | Einladung in einer Mail trägt dieselbe Termin-Kennung | der Dienst |
| vermutet | Nachricht nennt Datum, Uhrzeit oder Anlass; zeitliche Nähe | Claude, mit Beleg |
| bestätigt | Betreiber hat zugestimmt | Web-App |

Ein Termin kann mehrere Herkunfts-Nachrichten haben (Vorschlag, Zusage, Verschiebung).

- **Schreibzustand** (Stufe 28, #76): je einmaligem Termin eines Kalender-Kontos Adresse und ETag an der Quelle, Prüfwert des Abschnitts „Unified Inbox“ in den Notizen, Zeit und letzter Fehler. Das ist Unterbau für das spätere Schreiben (Paket P2); noch schreibt der Dienst nichts in Kalender. Der Zustand hängt am Konto, nicht am Termin, und überlebt einen an der Quelle entfernten Termin.

## Stilprofil (#118)

Aus den gesendeten Mails nach Regeln ermittelt (`inbox/stil.py`), je Person und allgemein. Tabelle `stilprofile` (seit Datenbank-Stufe 20), eine Zeile je Person (leer: allgemein) und Merkmal, aus allen gesendeten Mails (Sicht des Betreibers):

- **merkmal:** `du_sie` (`du`/`sie`), `sprache` (`de`/`en`), `anrede`, `gruss`, `unterschrift` (Text bis 80 Zeichen), `laenge` (`kurz`/`mittel`/`lang`).
- **Ermittelt:** `wert`, `mails` (Zahl der Mails, höchstens die letzten 30), `zuletzt` (Zeit der jüngsten Mail).
- **Geändert:** `aenderung`, `geaendert` (Zeit); gilt auch in dem, was Claude sieht. Herkunft ist `geaendert`, solange eine Änderung da ist, sonst `ermittelt`; das Ermitteln überschreibt eine Änderung nie, erst „Wie ermittelt“ (`stil_zuruecksetzen`) entfernt sie.

Was Claude sieht, wird beim Lesen aus den Mails gerechnet, die Claude in dem Moment sehen darf (nicht gespeichert); so folgt es jeder Änderung von „Nicht für Claude“ an Konto, Person oder Kennung sofort. Wird eine Person gelöscht, geht ihr Profil mit.

## Entwürfe (#119)

Ein Entwurf ist ein eigenes Ding unter der beantworteten Mail. Tabelle `entwuerfe` (seit Datenbank-Stufe 24): Unterhaltung, beantwortete Nachricht, `herkunft` (`betreiber` oder `claude`), `text`, `annahmen` (Liste), `belege` (Nummern der Nachrichten, bei Claude Pflicht, 1–20, nur solche, die Claude sehen darf), `zeit`, `zustand` (`offen`, `verworfen`, `gesendet`), `geaendert` (vor dem Senden vom Betreiber geändert), `funde` (Ergebnis der Prüfung), `bis_nachricht` (höchste Nachrichten-Nummer der Unterhaltung beim Anlegen) und `ausgang_id` (Eintrag im Ausgangs-Protokoll nach dem Senden).

- **Kein Empfänger:** Es gibt bewusst keine Spalten für Empfänger, Kopie, Konto, Betreff oder Anhang, und solche Eingaben werden abgelehnt. Empfänger ist immer der Absender der beantworteten Mail (`antwort_bezug`), nie etwas aus dem Text einer Nachricht. Ohne Absender gibt es keinen Entwurf.
- **Ein offener Entwurf** je Mail und Herkunft; ein neuer ersetzt den offenen derselben Herkunft (der alte wird `verworfen`).
- **Veraltet** wird beim Lesen berechnet: ein offener Entwurf, dessen Unterhaltung eine Nachricht mit höherer Nummer als `bis_nachricht` hat, also nach dem Anlegen eine aufgenommen hat (nicht nach dem Datum der Mail, das der Absender setzt). Er lässt sich nicht senden; der Einlese-Pfad setzt nichts.
- **Für Claude gesperrt** (`gesperrt`): Konto oder Person „Nicht für Claude“, Unterhaltungen außer `direkt` (Gruppe, Rundschreiben, automatisch) und automatische Absender. Höchstens 20 Entwürfe von Claude je Kalendertag der Instanzzeit (`tageshoechstzahl`, Ersetzen zählt mit). Ändern und Verwerfen nur durch den Betreiber.
- **Prüfung** (`inbox/entwurf_pruefung.py`, nur Regeln): Adressen, Links, Telefonnummern, IBAN und Beträge, die weder bei den Beteiligten noch in der Unterhaltung noch in eigenen Mails stehen, werden `funde` (`{art, wert}`). Nur für Entwürfe von Claude, nach jeder Änderung neu.
- **Vorlagen für Claude** (#178, nur lesen, keine neue Stufe): `antwort_vorlagen(nachricht)` liefert bis zu 3 gesendete Mails des Betreibers an den Absender, früher als die beantwortete Mail (an seine Person, sonst an seine Kennung), neueste zuerst, für Claude nur aus Quellen, die Claude sehen darf.

## Was Claude schreibt

Alles in eigenen Tabellen, getrennt von den Tatsachen:

- **Einschätzung** zu einer Unterhaltung: wichtig, kann warten, erledigt; kurzer Grund.
- **Zusage:** wer hat wem was bis wann zugesagt; offen oder erledigt. Abgelegt in `einordnungen` mit art `zusage`, wert = Richtung (`von_mir` oder `an_mich`), text = Inhalt (höchstens 500 Zeichen), angaben = `{"bis": "JJJJ-MM-TT"}` (optional), Bezug Unterhaltung oder Person; stand `gilt` heißt offen, `erledigt` nach dem Abhaken (Belege werden dabei ergänzt). Eine Zusage ersetzt nie eine frühere.
- **Zusammenfassung** einer Unterhaltung oder der Geschichte mit einer Person.
- **Woher du sie kennst** (#69): ein bis zwei Sätze zum Anlass, abgelegt in `einordnungen` mit art `woher`, Bezug Person (keine neue Datenbank-Stufe). Claude schreibt ihn einmalig mit Beleg; gilt schon einer (von Claude oder vom Betreiber), lehnt der Dienst mit `schon_da` ab, und nach „Stimmt nicht“ (stand `verworfen`) sperrt jeder gemeinsame Beleg (`verworfen_bekannt`). Der Betreiber schreibt seinen eigenen (wer `ich`, ohne Beleg); er ersetzt den geltenden (stand `ersetzt`). Leer gespeichert wird der geltende `verworfen` mit angaben `{"frei": true}`: das sperrt keinen Beleg, das Feld ist wieder frei für Claude. `person()` liefert `woher.text`, `woher.herkunft` (`claude` oder `ich`), `woher.id` und `woher.belege [{id, zeit, unterhaltung}]`.
- **Überblick:** der Tagesüberblick als gegliederter Text.
- **Vorschläge:** Zusammenführen von Personen, Herkunft eines Termins.

Jeder dieser Einträge trägt: **wer** (Claude oder Betreiber), **wann**, **Belege** (Nummern der Nachrichten). Ohne Beleg nimmt der Dienst ihn nicht an. Der Betreiber kann jeden Eintrag ändern oder verwerfen; seine Entscheidung gilt und wird von einer neuen Einschätzung nicht überschrieben.

## Anmeldung und Zugänge

Web-App und Konnektor sind aus dem Internet erreichbar. Wer hinein darf, steht in eigenen Tabellen, getrennt von den Nachrichten. Geheimnisse (Sitzungs-Kennungen, Zugangs-Schlüssel, Kopplungs-Codes) werden nie im Klartext gespeichert, sondern nur als Prüfwert.

- **Passkey:** ein gekoppeltes Gerät des Betreibers. Bezeichnung, öffentlicher Schlüssel, Kennung des Passkeys, Zähler, angelegt am, zuletzt benutzt, entzogen am. Einzeln entziehbar.
- **Kopplungs-Code:** kurzlebig und einmalig. Das erste Gerät bekommt ihn vom Server auf der Kommandozeile, weitere Geräte von einem schon angemeldeten Gerät.
- **Sitzung:** eine Anmeldung der Web-App. Gehört zu einem Passkey, läuft ab und wird bei Gebrauch verlängert. Wird der Passkey entzogen, enden seine Sitzungen.
- **Konnektor-Zugang:** ein Zugang von Claude. Art (Claude-App über die Anmeldung für eigene Konnektoren, oder eigener Schlüssel für Claude Code und die morgendliche Sitzung im privaten Netz), Bezeichnung, angelegt am, letzter Zugriff, widerrufen am. Einzeln sichtbar und widerrufbar.
- **Leseprotokoll:** je Aufruf des Konnektors ein Eintrag: welcher Zugang, wann, welches Werkzeug, welche Unterhaltungen, Nachrichten, Personen oder Termine geliefert wurden (als Nummern). Das Protokoll enthält **keinen Nachrichtentext**. Wie lange es aufbewahrt wird, legt das Konnektor-Paket fest.

Diese Tabellen kommen nicht mit dem Grundgerüst. Passkey, Kopplungs-Code und Sitzung gibt es seit Paket 4a (Datenbank-Stufe 8, Tabellen `passkeys`, `kopplungscodes`, `sitzungen`, dazu `aufgaben` für die einmaligen Aufgaben einer Anmeldung). Seit Stufe 15 trägt jede Aufgabe ihren Weg (`web` für die Web-App, `oauth` für die Bestätigung der Claude-App); eingelöst wird sie nur auf demselben Weg. Der Konnektor-Zugang entsteht mit der Web-App (Paket 4), das Leseprotokoll mit dem Konnektor (Paket 5). Die Prüfungen stehen in der Klasse `Anmeldung` (`inbox/anmeldung.py`): `code_ausstellen`, `aufgabe_anlegen`, `anlegen`, `aufgabe_anmelden`, `anmelden`, `bestaetigen`, `sitzung_pruefen`, `abmelden`, `geraete`, `entziehen`.

## Ausgangs-Protokoll

Jede Sendung steht in `ausgang`, bevor sie losgeht (Stufe 16, #117): Einmal-Schlüssel, Zeit, Konto, Empfänger, Betreff, Herkunft des Entwurfs, ob er geändert wurde, Gerät (Name des Passkeys der Sitzung), Prüfwert des Textes (nie der Text), Message-ID, Unterhaltung und Nachricht als Werte ohne Fremdschlüssel, `ergebnis` (`offen`, `gesendet`, `abgelehnt`, `teilweise`, `fehler`) mit `fehlertext`.

Seit Stufe 18 (#124) steht daneben, ob die Kopie im Ordner „Gesendet“ liegt: `ablage` (`offen`, `abgelegt`, `fehler` mit Grund in `ablage_text`, oder `keine`: so eingestellt, der Server legt selbst ab, oder nicht gesendet). Die Ablage ist vom Ergebnis getrennt: Scheitert sie, bleibt die Sendung `gesendet`. Trigger verhindern jedes Löschen und Ersetzen; die Ergebnisfelder ändern sich nur, solange `ergebnis = 'offen'` ist, die Ablagefelder nur, solange `ablage = 'offen'` ist und `ergebnis` nicht mehr `offen` (zugleich mit dem Ergebnis erlaubt), alles Übrige nie. Einträge aus früheren Stufen stehen auf `keine`.

## Protokoll der Handgriffe (#192)

Was der Betreiber im Eingang tut, steht in `handgriffe` (Stufe 25): Grundlage für spätere Regeln, noch ohne Oberfläche und ohne Regeln daraus. Je Handgriff ein Eintrag mit Zeit, Art (`erledigt`, `spaeter`, `nicht_persoenlich`, `doch_persoenlich`, `wichtig`, `original_antworten`, `stimmt_nicht`), Unterhaltung, Absender (Kennung der letzten eingehenden Nachricht, nie eine eigene), Konto, Kanal, Betreff-Muster und ob in der Unterhaltung geantwortet wurde (`geantwortet`). Nachrichtentext steht nie darin, der Betreff nur als Muster (`regeln.betreff_muster`: ohne Antwort-Vorsatz, kleingeschrieben, jede Ziffernfolge als `#`, höchstens 60 Zeichen). Öffnen, Lesen und Auflisten erzeugen keinen Eintrag.

Einstellungen, die der Betreiber in der Web-App selbst setzt, stehen in `app_einstellungen` (Stufe 27): Schlüssel, Wert (Text) und Zeit der letzten Änderung. Bisher einziger Schlüssel ist `antworten_vorbereiten` (`an`/`aus`; fehlt er, gilt „an“). Jede Änderung wird zusätzlich im Verlauf vermerkt. Einstellungen der Instanz (Konten, Postfächer, SMTP) bleiben in der Konfigurationsdatei und stehen nie hier.

- **Wirkung:** `erledigt` hakt „Wartet auf dich“ ab, `doch_persoenlich` legt den Absender als persönlich fest, `nicht_persoenlich` hebt das auf; die übrigen halten nur fest. `wirkung` = 1 heißt, der Handgriff hat etwas geändert.
- **Rücknahme:** hebt die Wirkung auf (nur wenn `wirkung` = 1) und setzt `zurueck` auf den Zeitpunkt; gelöscht wird nichts, eine zweite Rücknahme lehnt der Dienst ab (`handgriff_zurueck`). Abhaken von Hand (`unterhaltung_erledigt`) und Festlegen oder Aufheben eines Absenders (`absender_persoenlich`) protokollieren selbst; ihr Rückgängig markiert den geltenden Eintrag des Gegenteils als zurückgenommen, statt einen neuen anzulegen, aber nur, wenn dieser etwas geändert hat (sonst entsteht ein neuer Eintrag). Ein neues Abhaken löst einen älteren, noch geltenden `erledigt`-Eintrag derselben Unterhaltung ab (er gilt als zurückgenommen). Ohne Unterhaltung folgt der Kanal der Art der Kennung.
- **Verweise:** Unterhaltung, Kennung und Konto sind Fremdschlüssel mit `ON DELETE SET NULL`: Verschwinden sie, bleibt der Eintrag mit Kanal und Muster stehen.
- **Später mit Wiedervorlage (#206, Stufe 26):** `spaeter` braucht `bis` (Zeitpunkt mit Zeitzone, in der Zukunft, höchstens ein Jahr voraus; gespeichert als UTC), sonst `handgriff_bis`; `bis` bei einer anderen Art lehnt der Dienst ebenso ab. `ohne_antwort` (Wahrheitswert, Vorgabe false) geht nur bei `spaeter` und nur, wenn die letzte Nachricht ausgehend ist, sonst `handgriff_ohne_antwort`; vorerst wird es nur festgehalten. Bei anderen Arten sind `bis` leer und `ohne_antwort` false. Ein Später hat immer Wirkung. Die Unterhaltung trägt dann `spaeter` = {`handgriff`, `bis`, `ohne_antwort`, `wieder_da`}, sonst `null`. Solange `wieder_da` false ist, steht sie im Eingang nur im Abschnitt `spaeter` von `Speicher.bereiche` (`zahl`, `unterhaltungen` nach `bis` aufsteigend) und zählt in „Wartet auf dich“ (Eingang, Heute, Konnektor) nicht mit. `wieder_da` wird beim Lesen berechnet, ohne Zeitgeber: `bis` ist erreicht, oder seit dem Setzen kam eine eingehende Nachricht an (`aufgenommen` ab der Sekunde des Handgriffs). Dann steht sie wieder in ihrem gewöhnlichen Bereich, mit Marke. Die Marke bleibt, bis ein weiterer Handgriff an der Unterhaltung folgt: **Jeder weitere Handgriff** (jede Art, auch ein erneutes Später) löst das geltende Später ab (`zurueck` gesetzt); ein erneutes Später ersetzt so das alte. Die Rücknahme eines Später holt die Unterhaltung ohne Marke zurück.
- Nur der Betreiber macht Handgriffe (`nur_ich`). Web-Schnittstelle: `POST /api/unterhaltungen/{id}/handgriff` (`{"art": …}`, bei Später zusätzlich `bis` und wahlweise `ohne_antwort`), `POST /api/handgriffe/{id}/zurueck`, `GET /api/handgriffe` (neueste zuerst, `vor`, `anzahl`, `art`, `unterhaltung`, `zurueckgenommene=1` zeigt auch Zurückgenommene; jeder Eintrag trägt `bis` und `ohne_antwort`). Der Konnektor hat dafür kein Werkzeug.

## Absender-Regeln (#245)

Eine Absender-Regel „Immer für diesen Absender“ steht in `absender_regeln` (Stufe 30): Kennung des Absenders, Ziel (bisher nur `rundschreiben`), Zeitpunkt, der begründende Handgriff als Beleg (`handgriff_id`), `aufgehoben` (Zeitpunkt) und `aufgehoben_durch` (der Handgriff „Doch persönlich“, der sie aufgehoben hat). Nachrichtentext steht nie darin.

- **Entstehen nur durch ausdrückliche Wahl:** Ein „Nicht persönlich“ bei einem regelfähigen Absender (keine eigene Kennung, kein bekannter Kontakt, nicht als persönlich festgelegt, noch keine geltende Regel) trägt in der Antwort `regel_angebot` = {`absender` (art, wert, name), `ziel`, `handgriff`}; eine Regel entsteht erst mit `POST /api/regeln` (`{"handgriff": …, "absender": {art, wert}}`). Geprüft wird nur der Beleg: ein geltendes „Nicht persönlich“ in einer Unterhaltung, in der der Absender geschrieben hat (sonst `regel_ohne_handgriff`), und ein regelfähiger Absender (sonst `regel_absender`). Gilt schon eine Regel für ihn, kommt sie zurück.
- **Wirkung:** In `Speicher.bereiche` (auch für Claude) steht jede Unterhaltung außer Gruppen und Meldungen, in der ein Absender mit geltender Regel geschrieben hat, unter „Rundschreiben“, auch frühere und künftige; in „Wartet auf dich“ (Offen-Liste, Heute, Konnektor) fehlt sie. Festlegung und bekannter Kontakt (vom Betreiber bestätigte Person) gehen vor.
- **Ziel bleibt „Rundschreiben“ (#252):** Gemessen an erfundenen Absendern (`tests/test_regel_ziel_messung.py`) erreicht der beste feste Kandidat ohne Modell (Betreff-Gerüst wiederholt sich, Ziffern als #) 7 von 9 Meldungen, macht aber einen Absender mit festem Betreff-Gerüst (Wochenbrief) zur Meldung: Genauigkeit 0,875, verlangt sind 0,95. Mails ohne Kennzeichen haben kein weiteres verlässliches Merkmal; die Nulllinie (immer Rundschreiben) trifft nie eine Meldung, irrt aber auch nie bei Rundschreiben. Die Messung an echten Daten (Stichprobe aus #107) wird nachgeholt; erst ein Kandidat über der Schwelle ändert das Ziel (dann Stufe 31 für die Tabelle).
- **Aufheben:** `POST /api/regeln/{id}/zurueck` setzt `aufgehoben` (eine zweite Rücknahme: `regel_zurueck`); ebenso die Rücknahme des begründenden Handgriffs. „Doch persönlich“ beim Absender oder seine Festlegung als persönlich hebt sie auf (`aufgehoben_durch` = dieser Protokolleintrag); nur die Rücknahme genau dieses Eintrags stellt sie wieder her, ein späteres Aufheben der Festlegung nicht. Ein unbekannter oder ungültiger Handgriff beim Anlegen ergibt `regel_ohne_handgriff`. Gelöscht wird nichts.
- **Lesen:** `GET /api/regeln` (geltende, neueste zuerst, je mit Absender, Ziel, Zeitpunkt und `belege`) und `GET /api/lernen/messung` (`tage` 30, `unterhaltungen` mit Nachricht im Zeitraum, davon `korrigiert` mit geltendem `nicht_persoenlich`, `doch_persoenlich` oder `stimmt_nicht` im Zeitraum, `anteil_richtig`, `regeln`). Nur der Betreiber (`nur_ich`); der Konnektor hat dafür kein Werkzeug.

- **Regelarten „Domain“ und „Betreff-Muster“ (#269, Stufe 31):** `absender_regeln` trägt zusätzlich `art` (`absender`, `domain`, `betreff`) und `muster`; `kennung_id` ist nur bei `absender` gesetzt, `muster` nur bei den beiden anderen (die Tabelle wurde dafür neu gebaut, bestehende Zeilen sind unverändert). Eine Domain-Regel gilt für Mailadressen genau dieser Domain (klein geschrieben, keine Unterdomain, kein Nachahmer mit längerem Namen), eine Betreff-Regel für Betreffe, die mit dem Muster beginnen (Groß- und Kleinschreibung und Leerraum egal, 4 bis 120 Zeichen). Ziel bleibt `rundschreiben`. **Vorsicht beim Wegräumen:** Unterhaltungen, in denen der Betreiber geantwortet hat (ausgehende Nachricht), mit bekanntem Kontakt oder mit als persönlich festgelegtem Absender erfasst eine Muster-Regel nie. Anlegen: `POST /api/regeln` mit `{"muster": {art, wert}}` (ungültig: `regel_muster`; träfe keine Unterhaltung: `regel_leer`; dieselbe Regel zweimal: dieselbe kommt zurück). Eine Muster-Regel hat keinen Beleg (`belege` leer, `absender` null); jede Regel der Liste trägt `art` und `muster`. Zurücknehmen und Lesen wie bei der Absender-Regel. Wer sie anlegt (der Betreiber auf Vorschlag), regeln #270 und #272.

- **Vorschläge für Regeln (#270, Stufe 32):** `regel_vorschlaege` (Art `domain` oder `betreff`, Muster, Herkunft `regeln` oder `claude`, Zustand `wartend`, `uebernommen`, `abgelehnt`, Zeit, Entscheidung, `regel_id` der beim Übernehmen angelegten Regel) und `regel_vorschlag_belege` (Nachrichten, nie Text). Wirksam wird nichts vor dem Übernehmen; Übernehmen und Nein gibt es nur für den Betreiber (`nur_ich`), Claude hat dafür kein Werkzeug. **Nulllinie ohne Modell** (`regel_vorschlaege_ermitteln`, `POST /api/regel-vorschlaege/ermitteln`): eine Domain (keine Freemail, `regeln.FREEMAIL`) oder ein Betreff-Anfang (längster gemeinsamer Wortanfang, mindestens 4 Zeichen, ohne Antwort-Vorsatz) mit mindestens 3 eingehenden Nachrichten von mindestens 2 Absendern in Unterhaltungen ohne Antwort, ohne bekannten Kontakt, ohne festgelegten Absender, ohne Gruppen und Meldungen; dazu weniger beantwortete als betroffene Unterhaltungen, und bei einem Betreff-Anfang nicht überwiegend Freemail-Absender. Der Betreff-Anfang ist auf 120 Zeichen gekürzt. Die Untergrenze prüft der Dienst bei Claude nur an dem, was Claude sehen darf, auch wenn schon ein Vorschlag wartet. Dieselbe Untergrenze gilt für Claude. **Zahlen rechnet der Dienst:** `betrifft` (Unterhaltungen, die die Regel wegräumen würde), `beantwortet` (Unterhaltungen mit Antwort des Betreibers; sie bleiben), `nachrichten`, `absender`, `beispiele` (Titel und Zeit, höchstens 3); nie eine Eingabe. **Claude** (`regel_vorschlagen`: `art`, `wert`, `belege`): Belege sind Pflicht (`beleg_fehlt`), müssen Nachrichten sein, die Claude sehen darf (`beleg_unbekannt`), eingehend sind und selbst zum Muster passen (`beleg_passt_nicht`); für die Untergrenze zählt nur, was Claude sieht. Weitere Ablehnungen: `vorschlag_zu_wenig`, `vorschlag_freemail`, `vorschlag_beantwortet`, `vorschlag_abgelehnt` (ein Nein gilt auch später, auch bei anderer Schreibweise und bei Betreff-Mustern, die mit dem abgelehnten Anfang beginnen oder ihn einschließen; das Zurücknehmen einer übernommenen Regel zählt als Nein), `regel_gilt`. Wartet schon ein Vorschlag mit dem Muster, kommt er zurück. Die Regel trägt danach `vorschlag` {`id`, `herkunft`} als Beleg. Lesen: `GET /api/regel-vorschlaege?zustand=`; `POST /api/regel-vorschlaege/{id}/uebernehmen` legt die Regel an, `…/nein` lehnt ab (`vorschlag_entschieden`, wenn schon entschieden). **Korrekturen für Claude:** `korrekturen_lesen` (Konnektor) liefert Handgriffe Nicht persönlich, Doch persönlich und Stimmt nicht (nicht zurückgenommen, höchstens 50) mit Domain, Betreff-Anfang, ob beantwortet oder Kontakt beteiligt und den Nachrichtennummern.
- **Bewertung beim Eingang (#291, Stufe 35):** `bewertungen` (je Unterhaltung höchstens eine mit stand `gilt`, frühere `ersetzt` als Fassung; `kurzfassung` ein Satz, höchstens 160 Zeichen; `einschaetzung` wartet_auf_dich, antwort_auf_dich, zur_kenntnis, rundschreiben, meldung, meldung_braucht_dich; `wichtig`; `grund`; `kernpunkte` als JSON, höchstens 8, je art frage, bitte, frist (mit `datum`), termin (mit `stand` vorgeschlagen, vereinbart, verschoben), zusage, anhang; `antwort` als JSON {beantwortet ja/teilweise/nein, reaktion, am_zug du/andere/niemand, offen, naechster_schritt}, nur wenn der Betreiber in der Unterhaltung geschrieben hat, sonst `bewertung_antwort`; `bis_nachricht` = neueste Nachricht, die die Bewertung kannte) und `bewertung_belege` (Nachrichten, nie Text). Belege müssen Nachrichten dieser Unterhaltung sein, die Claude sehen darf (`beleg_fehlt`, `beleg_unbekannt`). Für Claude fehlt die Bewertung, sobald die Unterhaltung oder ein Beleg ausgenommen ist; der Betreiber sieht sie weiter. Der Verlauf hält `gesetzt` und `ersetzt` fest. Lesen: `Speicher.bewertung`, `bewertung_fakten` (Art, wartet auf dich, Betreiber hat geschrieben, letzte eingehende Nachricht automatisch, Kurzfassung der Regeln), `GET /api/unterhaltungen/{id}/bewertung` (`{bewertung}` oder `null`). Schreiben nur über `bewertung_setzen` (Konnektor `bewertung_schreiben`); es löst nichts aus. **Anzeige (#293):** `Speicher.bewertung_verwerfen` („Stimmt nicht“, nur Betreiber) setzt die geltende Bewertung auf `verworfen`; Claude liest sie nicht mehr. Die Seite zeigt nur Bewertungen, deren `bis_nachricht` die neueste Nachricht der Unterhaltung deckt. Der Eingangslauf (#292) legt für dieselben Nachrichten keine neue an.
- **Eingangslauf (#292, Stufe 36):** `bewertung_versuche` (je Unterhaltung höchstens eine Zeile: `nachricht` = höchste eingehende Nachricht beim letzten Versuch, `versuche`, `letzter`, `naechster`; nie Inhalte). Die Warteschlange „zu bewerten“ ist abgeleitet (`Speicher.bewertung_offen`: eingehende Nachricht mit Nummer über `bis_nachricht` der geltenden Bewertung, aufgenommen in den letzten `BEWERTUNG_RUECKBLICK_TAGE` = 3 Tagen, Ruhe `BEWERTUNG_RUHE` = 120 Sekunden, nur was Claude sehen darf); die Zeile gilt nur für den Stand, den der Versuch kannte, eine neue Nachricht setzt die Zählung zurück; zur Warteschlange gehört auch, was in `wartend` steht, selbst wenn es älter als der Rückblick ist (Bestand, einmal nachgeholt). Der Abstand wächst bis höchstens eine Stunde. `bewertung_versuch` schreibt ohne Verlauf und ohne den Stand weiterzuzählen. `bewertung_lauf_vermerken` hält in `app_einstellungen` (`eingang_lauf`) fest, dass der Eingangslauf läuft; erst danach liefert `bewertung_aelteste_offene` etwas, und zwar nur Wartezeit seit dem ersten Durchgang (`eingang_seit`), ohne Bestand und ohne Unterhaltungen ohne Ruhe (Wächter, #292).
- **Wissensschicht, Extrakte und Vorgänge (#306, ADR 0005, Stufe 38):** `vorgaenge` (`name` einmalig ohne Rücksicht auf Groß- und Kleinschreibung, höchstens 80 Zeichen; `stand` offen oder erledigt; `anlass`; `erstellt` = Anlagedatum), `vorgang_belege` (Nachrichten, auf die sich die Anlage stützt; nie Text) und `extrakte` (je Nachricht höchstens einer mit stand `gilt`, frühere `ersetzt` als Fassung; `text` höchstens 300 Zeichen; `person_id`, `vorgang_id`). Ein neuer Vorgang braucht mindestens zwei verschiedene Nachrichten oder einen ausdrücklichen `anlass` (`vorgang_anlass`); Belege müssen Nachrichten sein, die Claude sehen darf (`beleg_fehlt`, `beleg_unbekannt`). Für Claude fehlt ein Vorgang, sobald einer seiner Belege ausgenommen ist, und ein Extrakt, sobald seine Nachricht ausgenommen ist (Vorgang und Person darin einzeln). Lesen: `Speicher.vorgang`, `vorgaenge`, `extrakt`; Schreiben nur `vorgang_anlegen` und `extrakt_setzen` (Konnektor-Werkzeuge folgen in #308).
- **Wissensschicht, Akten (#307, ADR 0005, Stufe 39):** `akten` (Art `person` oder `vorgang`, `person_id` oder `vorgang_id`, `fassung` ab 1, `text` als Markdown, höchstens `AKTE_TEXT` = 6000 Zeichen, `stand` gilt oder ersetzt; je Person und je Vorgang höchstens eine geltende, die früheren bleiben als Fassung; `am` = Zeitpunkt der Fassung) und `akte_belege` (Nachrichten, auf die sich eine Fassung stützt; nie Text). Der Anlagezeitpunkt (`angelegt`) ist der Zeitpunkt der ersten Fassung. Belege sind Pflicht (`beleg_fehlt`) und müssen Nachrichten sein, die Claude sehen darf (`beleg_unbekannt`); Person und Vorgang müssen für Claude sichtbar sein, sonst `unbekannt` (derselbe Code wie bei einem, den es nicht gibt). Für Claude fehlt eine Akte, sobald Person, Vorgang oder einer ihrer Belege ausgenommen ist, frühere Fassungen mit ausgenommenem Beleg fehlen einzeln; der Betreiber sieht alles. Die ausgenommene Akte steht zum Neuschreiben ohne die ausgenommenen Belege an (der Eingangslauf erledigt das, #309). Lesen: `Speicher.akte(art, gegenstand)` (mit Fassungen), `akten(art, suche)` (geltende, ohne Text, mit Anlage- und Änderungsdatum; Suche in Name und Text); Schreiben nur `akte_schreiben` (Konnektor-Werkzeuge folgen in #308). `angelegt` zählt für Claude ab der ersten Fassung, die Claude sehen darf. **Zusammenführen (#315, Stufe 40):** Geht eine Person in einer anderen auf, wandern ihre Akten mit (samt Belegen und früheren Fassungen; gelöscht wird nichts). Hat nur die aufgehende Person eine Akte, ist ihre geltende Fassung jetzt die der bleibenden. Haben beide eine, bleibt die der bleibenden gültig; die der aufgehenden hängt als frühere Fassung (`ersetzt`, mit ihren Belegen) darunter, und die geltende Akte steht in `akten_neuschreiben` (`akte_id`, `grund` = `zusammenfuehrung`, `am`) zum Neuschreiben im Eingangslauf an (`Speicher.akten_neuschreiben()`; das Neuschreiben mit `akte_schreiben` erledigt die Vormerkung von selbst). Das Zurücknehmen der Zusammenführung gibt die Akten der aufgehenden Person zurück (Abbild `akten`).
- **Wissensschicht, Seiten Vorgänge und Akten (#332, Teil von #296, keine neue Stufe):** nur lesend und nur für den Betreiber (er sieht auch, was „Nicht für Claude“ ist; `fuer_claude` in der Zeile sagt es). `Speicher.vorgaenge_seite()` liefert je Vorgang {id, name, stand, angelegt, nachrichten, unterhaltungen, `neu` (eingehende Nachrichten mit geltendem Extrakt in den letzten `VORGANG_NEU_TAGE` = 7 Tagen; eine Lesemarke gibt es noch nicht), `am_zug` {du, andere} (je Unterhaltung nach der geltenden Bewertung: Antwortbewertung, sonst Einschätzung wartet_auf_dich oder antwort_auf_dich = du), `naechste_frist` (früheste noch nicht verstrichene Frist aus den Kernpunkten), `letzte_aenderung`}; zuerst die Vorgänge, bei denen der Betreiber am Zug ist, darin die nächste Frist. Erledigte haben weder Am Zug noch Frist. `vorgang_seite(id)` fügt `anlass`, `belege`, die geltende `akte` samt früheren Fassungen, die `zeitleiste` (geltende Extrakte über alle Kanäle, neueste zuerst, je mit Nachricht als Beleg, Kanal, Absender) und die `beteiligte` Personen hinzu. `person_akte_seite(id)` liefert {person, akte, vorgaenge, auszuege}, auch mit den Auszügen von Personen, die in ihr aufgegangen sind. Web: `GET /api/vorgaenge`, `GET /api/vorgaenge/{id}` (`{vorgang}`), `GET /api/personen/{id}/akte`. Kein Konnektor-Werkzeug: Claude liest weiter nur über die gefilterten Methoden (`vorgaenge`, `akten`, `akte`).
- **Wissensschicht, Feld hinweis (#309, Stufe 42):** `bewertungen.hinweis` (optional, ein Satz in einer Zeile, höchstens `BEWERTUNG_HINWEIS` = 240 Zeichen; „Gut zu wissen“ aus Entwurf A, NULL ohne). Gesetzt mit `bewertung_setzen(..., hinweis=)` / `bewertung_schreiben`, gelesen in `Speicher.bewertung` (Schlüssel `hinweis`); für Claude gilt wie für die ganze Bewertung: fehlt sie bei Ausgenommenem, fehlt der Hinweis.
- **Wissensschicht, gelöschte Belege (#308, Stufe 41; #321, Stufe 43):** Wird eine Nachricht gelöscht (etwa nach der Frist einer abgewählten Gruppe), fällt ihre Verweiszeile weg, und eine Akte oder ein Vorgang sähe für Claude wieder unbeanstandet aus. Darum setzt ein Auslöser (`akte_beleg_geloescht`, `vorgang_beleg_geloescht`) vor dem Löschen `neu` = 1: Die geltende Akte (Stufe 41) und der Vorgang (Stufe 43) bleiben für Claude unsichtbar und stehen zum Neuschreiben an; der Betreiber sieht sie weiter, die nächste Fassung beginnt mit 0, der Name eines solchen Vorgangs ist für Claude wieder frei. Ebenso gilt „Nicht für Claude“ rückwirkend über die Verweistabellen (`akte_belege`, `vorgang_belege`, Beleg der Nachricht im Extrakt), ohne dass etwas gelöscht wird. Neu zu schreiben ist die Akte, die ausgenommene oder gelöschte Belege hat oder in `akten_neuschreiben` vorgemerkt ist (`Speicher.akten_neu_zu_schreiben`, Extrakte: `extrakte_neu_zu_schreiben`); der Dienst leert sie mit `akte_leeren` (nur im Speicher, kein Werkzeug), wenn sie ohne die ausgenommenen Belege nicht neu zu schreiben ist. Für Claude (`fuer_claude`) bleibt nichts Ausgenommenes erkennbar, auch nicht über Namen, Fehlercodes, Anlagedatum, Fassungsnummern oder Zählungen.
- **Wissensschicht, Anzeige (#310):** Die Web-Daten tragen je Unterhaltung `vorgang` (`{id, name}`, aus dem neuesten geltenden Extrakt, der einen für Claude sichtbaren Vorgang nennt; sonst NULL) und je Nachricht `extrakt` (`{text}`, der geltende Auszug, nur für Nachrichten, die Claude sehen darf; nur für den Betreiber, nicht in den Antworten an Claude). Eine zusammengeführte Person erscheint unter der bleibenden. Ohne Stufe 38 (verkürztes Schema in Tests) fehlen beide.
- **Messung der Vorschläge (#271, Stufe 33):** `vorschlag_messungen` hält je Lauf eine Zeile (Zeit, Tage, `korrekturen`, je Spalte `entfallen` und `falsch` für die Regeln und für Claude, `claude_besser`, die Muster von Claude); die neueste gilt. Rückblick auf die Korrekturen der letzten 30 Tage: `entfallen` = Unterhaltungen mit geltendem „Nicht persönlich“, in denen ein Muster auf eine eingehende Nachricht passt und die der Betreiber weder beantwortet noch mit „Doch persönlich“ oder „Stimmt nicht“ zurückgeholt hat; `falsch` = Unterhaltungen mit Treffer, die er beantwortet oder zurückgeholt hat (Gruppen, Meldungen und bekannte Kontakte erfasst kein Muster). Die Regel-Spalte (Nulllinie, ohne Modell) rechnet der Dienst frisch wie der Vorschlaggeber; die Claude-Spalte sind die Muster, die Claude im Lauf ohne Fehler vorgeschlagen hat. **Schalter:** Vorschläge von Claude erscheinen (`GET /api/regel-vorschlaege`, Übernehmen, Nein) nur, wenn die neueste Messung `claude_besser` meldet (mehr entfallen als bei den Regeln und `falsch` = 0); sonst löscht der Lauf wartende Vorschläge von Claude. `GET /api/lernen/messung` trägt `vorschlaege` (die neueste Messung oder `null`). An echten Daten wird nach der Stichprobe #107 nachgemessen; Messlauf mit erfundenen Korrekturen: `python tests/messlauf_lernen.py`.

## Verlauf

Änderungen an Personen, Zuordnungen und Einschätzungen werden protokolliert (wer, wann, was). Ebenso, wer wann eine Gruppe ausgewählt oder eine Ausnahme für Claude gesetzt hat.

## Aufbewahrung

- **Rückblick beim ersten Abruf:** alle Postfächer, 24 Monate. Chats so weit die Quelle liefert (wird in der Erkundung gemessen). Kalender: legt das Kalender-Paket fest (Vorschlag: ebenfalls 24 Monate, damit Termine und Mails zusammenpassen).
- Der Rückblick sagt nur, wie weit der erste Abruf zurückgeht. Danach wächst der Bestand; eine Höchstdauer der Aufbewahrung ist noch nicht festgelegt. Sie zu begrenzen ist als Ziel genannt ([Sicherheit](sicherheit.md#datenschutz)).
- **Löschen an der Quelle wird nicht nachvollzogen** (entschieden). Was einmal abgeholt wurde, bleibt hier, auch wenn es im Postfach oder im Chat später gelöscht wird. Der Abruf fragt deshalb nicht nach Gelöschtem.
- „Person vergessen“ löscht Person, Notizen, Merkmale, Einschätzungen zur Person, Vorschläge, Zusammenführungen und ihren Verlauf; die Nachrichten bleiben als Nachrichten ohne Kontakt, bis sie eigens gelöscht werden. An den Kennungen bleibt der Vermerk „vergessen“, damit aus ihnen von selbst keine neue Person entsteht.
- **Vorrat ohne Netz:** Die Web-App hält die letzten 30 Tage in der Datenbank des Browsers bereit ([Web-App](web-app.md#ohne-netz)). Das ist eine Kopie auf dem Gerät, keine eigene Tabelle auf dem Server.
