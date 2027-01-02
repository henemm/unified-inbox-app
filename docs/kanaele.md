# Kanäle

Stand der Recherche: 23.12.2026, ergänzt am 24.12.2026 (Probe mit echtem Konto), mit den Entscheidungen des Betreibers vom selben Tag ([`adr/0002-zugang-im-internet.md`](adr/0002-zugang-im-internet.md)). Alles mit „zu prüfen“ wird im Erkundungs-Paket am echten System ausprobiert, bevor darauf gebaut wird.

## Übersicht

| Kanal | Weg | Läuft auf | Offizielle Schnittstelle | Sperrrisiko | Reihenfolge |
|---|---|---|---|---|---|
| E-Mail (Google, iCloud, IMAP) | IMAP, nur lesend | Server | ja | keines | 1 |
| Kalender (iCloud, Google) | Abo-Adresse oder CalDAV, nur lesend | Server | ja | keines | 2 |
| Signal | Beeper Server | Server | nein | gering | 3, zusammen mit WhatsApp (Entscheidung 24.12.2026) |
| WhatsApp | Beeper Server | Server | nein | vorhanden, auch dauerhafte Sperre möglich | 3, zusammen mit Signal (Entscheidung 24.12.2026) |
| iMessage | Programm auf dem Mac zu Hause | iMac | nein | gering | 4 |
| LinkedIn | amtliche Datenschnittstelle von LinkedIn (#25), Beeper als Ergänzung gebaut, abgeschaltet (#8) | Server | ja | keines durch fremde Programme | nach E-Mail und Kalender, vor Signal |

## Was für alle Kanäle gilt

- **Nur lesen.** Kein Abruf verändert etwas an der Quelle: nichts wird als gelesen markiert, verschoben oder gelöscht. Eng begrenzte, abschaltbare Ausnahmen: die Kopie in „Gesendet“ und bei Kalendern der Notiz-Abschnitt (CalDAV) und eigene Parallel-Termine (Google), siehe [ADR 0003](adr/0003-schreiben-an-kalendern.md).
- **Löschen an der Quelle wird nicht nachvollzogen.** Was einmal abgeholt wurde, bleibt im System, auch wenn es an der Quelle später gelöscht wird.
- **Gruppen-Chats nur ausgewählt.** Aus Gruppen werden Nachrichten nur gespeichert, wenn die Gruppe in der Web-App ausgewählt wurde (siehe [Gruppen](#gruppen)).
- **Ausnahmen für Claude.** Jedes Konto kann als „Nicht für Claude“ markiert werden; dann liefert der Konnektor nichts daraus aus ([Datenmodell](datenmodell.md#ausnahmen-für-claude)).
- **Nichts Instanzspezifisches im Repo.** Welche Konten es im Einzelnen sind, steht samt Zugangsdaten nur in den Einstellungen der Instanz.
- **Im Original öffnen (#170, #212).** Der Pfeil ↗ in der Zeile öffnet die Unterhaltung in der Original-App, nie die einzelne Nachricht (dafür gibt es bei keinem Chat-Kanal eine Schnittstelle), und verändert an der Quelle nichts. Einen Pfeil gibt es nur bei einer direkten Unterhaltung mit genau einem Gegenüber, dessen Kennung eine Nummer oder Adresse ist; bei Gruppen und unbekannten Kennungen bleibt er weg. Je Kanal:
  - **E-Mail:** `message://` öffnet die Mail in Apple Mail. Ein Verweis auf die Mail in Gmail im Browser (`rfc822msgid:`) wurde geprüft und nicht gebaut: Er setzt voraus, dass das Konto ein Gmail-Konto ist und im Browser das passende Konto angemeldet ist; beides weiß der Dienst nicht.
  - **WhatsApp:** `https://wa.me/<Nummer ohne +>` öffnet die Unterhaltung mit der Nummer. Ohne Nummer kein Pfeil.
  - **Signal:** `https://signal.me/#p/<+Nummer, prozentkodiert>` öffnet die Unterhaltung mit der Nummer. Für Signal-Nutzernamen gibt es kein bekanntes Schema, also kein Pfeil.
  - **iMessage:** `imessage://<Nummer oder Mailadresse, prozentkodiert>` öffnet die Unterhaltung in „Nachrichten“.
  - **LinkedIn:** kein Pfeil. Die Schnittstelle liefert nur eine eigene Gesprächskennung, keine Adresse, die in LinkedIn die Unterhaltung öffnet; die Profiladresse öffnete das Profil statt der Unterhaltung.
  - Die Regel für WhatsApp und Signal ist fertig und getestet; sie wirkt mit dem Abrufer über Beeper ([Dauerbetrieb (#355)](#dauerbetrieb-355)).

## E-Mail

- **Welche Postfächer:** alle. Die einzelnen Konten werden bei der Einrichtung erfasst.
- **Rückblick:** Der erste Abruf holt die letzten 24 Monate.
- **Protokoll:** IMAP mit der Standardbibliothek. Ordner werden **nur lesend** geöffnet; dadurch ändert der Abruf keine Gelesen-Markierung.
- **Welche Ordner:** Eingang und Gesendet (für die Richtung und „ich warte“). Werbung und Spam nicht.
- **Marke:** je Ordner die Gültigkeits-Kennung und die höchste abgeholte Nummer. Ändert der Server die Gültigkeits-Kennung, wird der Ordner neu abgeglichen; doppelte Nachrichten verhindert die Nachrichten-Kennung im Kopf der Mail.
- **Neues erfahren:** regelmäßig nachsehen (Vorgabe: jede Minute, einstellbar); dauerhafte Verbindung mit Benachrichtigung als spätere Verbesserung.
- **Anmeldung:**
  - iCloud: app-spezifisches Passwort.
  - Google: app-spezifisches Passwort, sofern das Konto es erlaubt; sonst Anmeldung über OAuth. Ob ein Konto es erlaubt, zeigt sich beim Einrichten.
  - Andere: Benutzer und Passwort des Postfachs.
- **Fäden:** über die Verweise im Kopf der Mail; bei Google zusätzlich die Faden-Kennung des Dienstes, falls verfügbar.
- **Datenmenge:** Google liefert über IMAP höchstens 2.500 MB je Tag und sperrt danach vorübergehend. Der erste Abruf muss diese Sperre als Pause behandeln.
- **Einladungen:** Kalender-Anhänge werden gelesen; ihre Termin-Kennung ist die sichere Brücke zum Kalender.

**Gebaut (Paket 2, 23.12.2026):** Abruf mit Benutzer und Passwort über eine verschlüsselte Verbindung, Eingang und Gesendet, Marke, Fäden über die Verweise, Einstufung, Einladungen, Zustand je Postfach. **Nicht gebaut:** Anmeldung über OAuth und die Faden-Kennung von Google; ob ein Konto sie braucht, zeigt die Erkundung. Einzelheiten: [Umsetzung](umsetzung.md#stand-der-technik-nach-paket-2-e-mail).

## Kalender

Entschieden sind zwei Kalender:

| Kalender | Wofür | Anbieter |
|---|---|---|
| privater Kalender | privat | iCloud |
| dienstlicher Kalender | dienstlich | Google |

**Alle Termine** aus beiden Kalendern werden eingelesen und mit Nachrichten und Personen verknüpft.

Drei Wege; der Abruf liest nur (Schreiben nur nach ADR 0003, je Kalender abschaltbar):

- **Geheime Abo-Adresse** des Kalenders (iCalendar): am einfachsten, kein Konto-Zugang nötig; liefert bei Google keine fremden Teilnehmer.
- **CalDAV:** liefert Teilnehmer und Änderungen genauer; bei iCloud mit app-spezifischem Passwort.
- **Google-Kalender-Schnittstelle** (Art `google`, #106): für den dienstlichen Google-Kalender, mit Veranstalter und Teilnehmern. Die Anmeldung geschieht einmal über eine lokale Hilfe, die den Erneuerungsschlüssel holt und in die Einstellungen schreibt. Einzelheiten: [Betrieb](betrieb.md).

**Zu prüfen im Erkundungs-Paket** (braucht die Zugänge):

1. Welcher Weg liefert beim iCloud-Kalender Teilnehmer und Termin-Kennung?
2. Lässt sich der dienstliche Google-Kalender anbinden? Der Weg über die Schnittstelle ist gebaut (#106); ob er trägt, hängt an den Freigaben des dienstlichen Kontos. Trägt es nicht, entscheidet der Betreiber neu ([Entscheidungen](offene-entscheidungen.md#kommt-aus-der-erkundung-zurück)).

## WhatsApp, Signal, LinkedIn über Beeper

**Was Beeper ist:** eine App, die viele Chat-Netzwerke bündelt. Sie bringt eine lokale Schnittstelle mit (und einen eigenen MCP-Server), über die sich Chats und Nachrichten lesen und Nachrichten senden lassen. Es gibt eine Ausgabe ohne Bildschirm („Beeper Server“), die über ein Kommandozeilen-Werkzeug eingerichtet wird.

**So wird es genutzt:**

- Beeper Server läuft auf demselben Server wie der Dienst und ist nur von dort erreichbar.
- Der Abrufer fragt die Schnittstelle nach Chats und neuen Nachrichten und nutzt, wenn es trägt, den Ereignis-Strom für Neues.
- Die Konten werden einmalig verbunden (je nach Netzwerk per QR-Code oder Anmeldung).
- **Es wird nichts gesendet** und nichts als gelesen markiert.

**Reihenfolge:** Signal und WhatsApp zugleich (Entscheidung des Betreibers vom 24.12.2026; sie ersetzt „erst Signal, nach einer ruhigen Woche WhatsApp“), LinkedIn als letzter Kanal (siehe [LinkedIn](#linkedin)). Vorher kommt die [Probe mit echtem Konto](#probe-mit-echtem-konto-5).

**Kosten:** Die kostenlose Stufe erlaubt fünf verbundene Konten, eines je Netzwerk. Die bezahlte Stufe (9,99 $ im Monat) erlaubt zehn Konten und bis zu drei je Netzwerk. Für drei Chat-Netzwerke reicht die kostenlose Stufe.

### Gruppen

Entschieden: Es werden **nur ausgewählte Gruppen** eingelesen.

- Der Abruf sieht die Liste der Gruppen, speichert aber Nachrichten nur aus Gruppen, die in der Web-App ausgewählt wurden.
- Eine neue Gruppe erscheint in der Web-App als „noch nicht entschieden“. Bis zur Entscheidung wird aus ihr nichts gespeichert.
- Direkte Chats mit einer einzelnen Person sind davon nicht berührt; sie werden immer eingelesen.

### LinkedIn

**Geändert am 23.12.2026 (#25):** Zuerst kommt die amtliche Schnittstelle, über die Mitglieder in der EU ihre eigenen Daten abrufen (Kontakte mit Name, Profiladresse und Verbindungsdatum; Nachrichten in beide Richtungen). Fremde Profile liest das Programm nie automatisch aus, das verbietet LinkedIn. „Wer ist diese Person?“ beantwortet eine Recherche im offenen Internet mit Quellen und Verweis auf das Profil.

**Gebaut (#39):** Der Dienst liest den ganzen Bestand stündlich, nur lesend. Direkte Nachrichten der letzten 24 Monate werden gespeichert, Gruppen nur gemeldet, bis sie ausgewählt sind. Nachrichten aus allen Ordnern zählen, auch aus einem Spam-Ordner, falls es ihn im Bestand gibt. Unterhaltungen, deren einziges Gegenüber kein Profil hat (etwa gelöschte Konten), werden übergangen. Einzelheiten: [Umsetzung](umsetzung.md#stand-der-technik-nach-paket-13a-linkedin-abrufen).

**Am echten Konto noch zu bestätigen (#36, ausgegeben werden nur Zahlen):**

- Verzug: Wie schnell steht eine neue Nachricht im Bestand?
- Trennzeichen zwischen mehreren Empfängern (Namen und Adressen); nicht dokumentiert. Der Abruf trennt Namen an Komma und Semikolon, Adressen auch an Leerraum. Passt etwas nicht zusammen, gilt die Unterhaltung als Gruppe.
- Status, mit dem LinkedIn das Ende des Bestands meldet; dokumentiert ist nur der Wortlaut „No data found“. Der Abruf nimmt ihn bei 4xx an, außer bei 401, 403 und 429. Bei jedem anderen Status gilt das Konto als gestört, damit nie ein halber Bestand für den ganzen gehalten wird.
- Form der Profiladressen: Der Abruf kennt `linkedin.com/in/…`. Mit angehängter Sprache (`/in/name/de`) gilt eine Adresse als „ohne Profil“, der Kontakt oder das Gespräch wird übergangen. Zu zählen ist, wie viele Adressen nicht erkannt werden.

Ursprünglich entschieden: LinkedIn wird **voll über Beeper** angebunden, wie WhatsApp und Signal. Einen Vorbehalt gibt es nicht mehr, wohl aber die Reihenfolge:

- LinkedIn ist der **letzte Kanal**.
- Eingeschaltet wird es erst nach einer ruhigen Zeit mit den anderen: WhatsApp und Signal laufen seit mindestens vier Wochen ohne Warnzeichen.
- Wie bei jedem Chat-Kanal gilt dauerhaft: Bei einem Warnzeichen wird der Kanal angehalten und gemeldet, nie von selbst neu verbunden. In den ersten zwei Wochen wird LinkedIn zusätzlich eng beobachtet.

**Gebaut, abgeschaltet (#8, 02.01.2027):** Der Betreiber hat die Wartezeit von vier Wochen aufgehoben. Die amtliche Schnittstelle bleibt führend; Beeper (`inbox/beeper_linkedin.py`) bringt nur neue Textnachrichten früher, nach Minuten statt bis zu einer Stunde.

- **Nie doppelt:** Beeper ist kein zweites Konto und legt nie eine Unterhaltung, Gruppe oder Person an. Ein Beeper-Chat wird einer gespeicherten direkten Unterhaltung nur zugeordnet, wenn gemeinsame, amtlich bestätigte Nachrichten (gleiche Sekunde, Richtung, Text) genau eine belegen und das Gegenüber auf beiden Wegen gleich heißt. Neues gilt als vorläufig, bis der amtliche Abruf dieselbe Nachricht liefert: in derselben Unterhaltung und Richtung mit gleichem Text (Leerraum egal) und höchstens fünf Sekunden Abstand oder, falls inzwischen bearbeitet, in derselben Sekunde. Dann wird die vorhandene zur amtlichen, statt dass eine zweite entsteht.
- **Restrisiko:** Liefert der amtliche Weg eine Nachricht mit anderem Text und zugleich anderer Sekunde, steht sie zweimal da; ebenso, wenn jemand binnen Sekunden zweimal dasselbe schreibt und beides versetzt und in getrennten Abrufen ankommt. Heißen zwei Kontakte genau gleich, bekamen beide in derselben Sekunde denselben Text und ist nur einer davon gespeichert, kann ein Chat beim falschen landen. Stempeln beide Wege verschieden, behält eine übernommene Nachricht die Zeit von Beeper; fehlt die nächste dort noch, können zwei dicht aufeinander folgende vertauscht stehen.
- **Was wartet:** neue Unterhaltungen, Gruppen, Anhänge, formatierte und bearbeitete Nachrichten sowie jede Unterhaltung, in der beide Wege sich widersprechen oder die sich bei Beeper nicht lesen lässt. Sie kommen wie bisher über die amtliche Schnittstelle.
- **Einschalten:** `linkedin` in `INBOX_BEEPER_NETZE` eintragen, nur zusammen mit `INBOX_LINKEDIN_TOKEN` und erst, wenn der Betreiber LinkedIn bei Beeper angemeldet hat. Eine Störung dieses Weges steht im Protokoll, nicht am Konto.
- **Am echten Konto noch zu messen:** ob beide Wege Zeit (auf die Sekunde) und Text gleich liefern. Das Protokoll nennt dafür, wie viele Chats zugeordnet sind und wie viele warten. Nach einer versetzt gelieferten Nachricht wartet die Unterhaltung auf den amtlichen Weg, statt früh zu liefern; wie oft und wie lange, ist ebenfalls zu messen. Stimmt nie etwas überein, wird nichts gespeichert.
- **Anmeldung und Risiko:** Es gibt keinen QR-Code; die Brücke braucht die Sitzung (Cookies) einer Anmeldung auf linkedin.com ([mautrix/linkedin](https://github.com/mautrix/linkedin)). LinkedIn verbietet automatisierten Zugriff. Üblich ist laut öffentlichen Meldungen das stille Abmelden, auch im eigenen Browser; eine Sperre ist nicht auszuschließen.

**Ergebnis der Erkundung bisher** (23.12.2026, ohne Konto gemessen):

- Beeper Server startet auf dem Linux-Server ohne Bildschirm und ist nur vom Server selbst erreichbar.
- **Berichtigt am 25.12.2026:** Einen Zugang, der nur lesen darf, gibt Beeper Server ohne Bildschirm nicht aus. Gemessen war am 23.12.2026 nur, dass der Server die Rechte `read` und `write` nennt und eine Anmeldung mit `read` annimmt. Ausgestellt wird der Zugang erst nach einer Bestätigung in der Beeper-App mit Bildschirm; laut [Beeper](https://developers.beeper.com/desktop-api/auth) bleibt auf dem Server nur der volle Zugang, der Mangel ist dort [gemeldet](https://github.com/beeper/cli/issues/84). Deshalb darf unser Programm nur Anfragen von einer festen Leseliste stellen ([Entscheidung](offene-entscheidungen.md#beeper-voller-zugang-feste-leseliste-5)).
- Der Ereignis-Strom wiederholt nach einem Abbruch nichts. Er ist höchstens Anstoß; regelmäßiges Nachsehen mit Marke ist Pflicht.
- Die Liste der Chats bringt je Chat eine Vorschau der letzten Nachricht mit. Der Abrufer verwirft sie bei nicht ausgewählten Gruppen sofort, bevor etwas gespeichert oder protokolliert wird.
- Rückblick laut Beeper: Signal nur, wenn beim Verbinden „Nachrichtenverlauf übertragen“ gewählt wird; WhatsApp meist rund ein Jahr; LinkedIn die 10 neuesten Unterhaltungen mit je 20 Nachrichten.

**Noch zu prüfen, braucht ein Beeper-Konto mit Signal und WhatsApp** (in der [Probe mit echtem Konto](#probe-mit-echtem-konto-5)):

1. Welche Netzwerke bietet der Server zum Verbinden an?
2. Bleiben die Verbindungen über Tage stabil (WhatsApp verlangt ein regelmäßig erreichbares Telefon)?
3. Wie weit reicht der Rückblick tatsächlich?
4. Bleibt beim Abholen die Gelesen-Markierung unberührt?
5. Wie viel Speicher braucht der Server mit verbundenen Konten?

**Risiken:**

- **Sperrung:** Keines der drei Netzwerke erlaubt fremde Programme für private Konten. Bei WhatsApp kann das Konto gesperrt werden, im schlimmsten Fall dauerhaft. Nur lesen, ein einzelnes privates Konto und kein Massenverkehr senken das Risiko, beseitigen es aber nicht.
- **LinkedIn** achtet besonders auf ungewöhnliche Anmeldungen, etwa aus einem Rechenzentrum, und hat das höchste Sperrrisiko aller Kanäle. Deshalb kommt es zuletzt.
- **Reife:** Beeper nennt die Schnittstelle selbst experimentell und empfiehlt sie für den persönlichen Gebrauch. Sie kann sich ändern.
- **Abhängigkeit:** ein Anbieter in der Mitte. Abgefedert durch die austauschbare Abruf-Schicht.

**Ausweichweg:** selbst betriebene Brücken (mautrix) mit eigenem Matrix-Server. Mehr Unabhängigkeit, deutlich mehr Wartung. Wird nur gebaut, wenn Beeper Server im Erkundungs-Paket nicht trägt.

### Probe mit echtem Konto (#5)

**Entschieden am 24.12.2026:** Vor dem Bau des Abrufers wird Beeper mit einem echten Konto geprüft, Signal und WhatsApp zugleich. Das Risiko einer dauerhaften WhatsApp-Sperre nimmt der Betreiber in Kauf. Dauerhaft eingeschaltet wird erst nach der unabhängigen Prüfung (#108).

**Ablauf:**

- Der Betreiber ist genau einmal nötig, mit seinem Telefon, etwa 15 Minuten lang. In einem Fenster auf seinem eigenen Rechner tippt er seine Mail-Adresse für Beeper ein, dann den Code aus der Anmelde-Mail, und scannt nacheinander den Kopplungs-Code von Signal und von WhatsApp. Sonst drückt er nur Knöpfe; einen Befehl tippt er nicht. Die Schritte zeigt [das Bild mit erfundenen Daten](artifacts/5-beeper-probe/schritte.png).
- Gibt es für die Mail-Adresse noch kein Beeper-Konto, zeigt das Fenster Beepers Nutzungsbedingungen und Datenschutzhinweise; nur mit „Ich stimme zu“ wird ein Konto angelegt. Bei Signal wählt er „Nachrichtenverlauf übertragen“, sonst lässt sich nicht messen, wie weit Beeper zurückreicht. WhatsApp kann er auslassen; dann läuft die Probe nur mit Signal.
- **Weiterer Lauf mit bestehendem Konto:** Die Einrichtung sieht zuerst nach, ob Signal und WhatsApp noch verbunden sind, und wartet dafür je Netz bis zu 60 Sekunden. Was verbunden ist, wird übersprungen; ein Code erscheint nur für ein Netz, dessen Platz bei Beeper frei ist. Ist der Platz belegt, das Netz aber nicht verbunden, wird nichts neu gekoppelt: Die Einrichtung sagt es, endet und schaltet Beeper aus. Dasselbe gilt, wenn Beeper den gespeicherten Zugang ablehnt.
- Ob eine Kopplung gelungen ist, entscheidet der Zustand des Netzes, nicht die Rückmeldung des Beeper-Werkzeugs: Im zweiten Lauf meldete es einen Fehler, obwohl WhatsApp verbunden war.
- Bricht er ab, passt der Code dreimal nicht oder dauert die Einrichtung länger als 45 Minuten, wird Beeper sofort wieder ausgeschaltet.
- Die Kopplungs-Codes erscheinen nur in diesem Fenster, nie in einem Issue, im Repo oder unter einer öffentlichen Adresse.
- Beeper Server läuft nur für die Probe und ist nur vom Server selbst erreichbar; das prüft das Einrichten, bevor ein Konto verbunden wird.
- In der Probe wird **nur gelesen**: nichts gesendet, nichts als gelesen markiert, nichts in der Datenbank des Dienstes gespeichert. Ausgegeben und protokolliert werden nur Zahlen, nie Inhalte oder Namen.
- Gemessen wird mit dem vollen Zugang, einen anderen gibt es auf dem Server nicht. Das Messprogramm stellt nur Anfragen von einer festen Leseliste; Senden und Gelesen-Markieren weist es ab, bevor etwas hinausgeht. Tests belegen das.

**Was gemessen wird:**

- Stündlich: läuft der Dienst, Speicherbedarf, Größe der Datenordner, freier Platz, Zustand jedes Kontos, Zahl der Chats und der ungelesenen Chats je Netz.
- Stündlich auch, ob das Abholen die Gelesen-Markierung unberührt lässt: Bei einigen ungelesenen Chats je Netz wird die Zahl der ungelesenen Nachrichten vor und nach dem Lesen verglichen.
- Täglich: wie weit der Rückblick je Netz tatsächlich reicht (älteste auffindbare Nachricht, nur als Datum).
- Ausgewertet wurde nach zwei Tagen statt nach sieben (Entscheidung des Betreibers vom 25.12.2026); das Ergebnis steht im Issue #5. Offen bleibt damit nur, ob die Verbindungen über mehrere Tage stabil bleiben; das zeigt der Dauerbetrieb.

**Warnzeichen und Anhalten:** Ein Wächter sieht alle fünf Minuten nach. Er hält Beeper sofort an und meldet es, wenn ein Konto neu verbunden werden will, eine Handlung verlangt oder abgeschaltet ist; wenn ein Konto verschwindet; wenn in Zustandstexten oder Protokollen von Sperre oder einem nicht erlaubten Programm die Rede ist; oder wenn eine Verbindung mehrfach hintereinander abreißt. Nach einem Anhalten wird nie von selbst neu verbunden; das entscheidet der Betreiber.

**Zwei Kennungen je Netz:** Beeper kann ein Netz unter zwei Kennungen führen, eine davon abgeschaltet. Je Netz zählt ein Zustand: Eine abgeschaltete Kennung zählt nur, wenn es keine andere gibt; unter den übrigen zählt der schlechteste. Warntexte werden an allen Kennungen geprüft.

**Programme:** `betrieb/beeper-probe/`, Installation in [`betrieb.md`](betrieb.md#beeper-probe-5).

### Dauerbetrieb (#355)

Beeper Server läuft dauerhaft auf dem Server. Der Abrufer (`inbox/abruf_beeper.py`) liest alle fünf Minuten die Chats beider Netze und legt sie als Konten „WhatsApp“ und „Signal“ ab. Er stellt nur zwei Anfragen (Chatliste, Nachrichten eines Chats), nur GET, nie senden, nie als gelesen markieren. Das Konto wird nach Netz und Chat gewählt, nie nach Status, denn der Eintrag mit den Daten steht bei Beeper auf „abgeschaltet“.

**Wächter** (`betrieb/beeper-waechter/`, löst den der Probe ab): Alle fünf Minuten misst er je Netz die **Aktivität**, das Alter der jüngsten Chat-Aktivität, und nicht den Kontostatus. Jedes Netz hat seine eigene Schwelle, einstellbar in `/etc/beeper-waechter.conf`:

| Netz | Schwelle (Vorgabe) | Grundlage (Messung 25. bis 27.12.2026) |
|---|---|---|
| WhatsApp | 36 Stunden | größte Lücke 23 Stunden, über Nacht 14 Stunden |
| Signal | 168 Stunden (7 Tage) | wenig Verkehr: üblicher Abstand 7 Stunden, größte Lücke 48 Stunden |

- **Stille über der Schwelle:** Der Wächter meldet es einmal je Störung, hält aber nichts an. Stille gefährdet das Konto nicht; ein Abbruch würde nur beide Netze stilllegen. Wer das schärfer will, ändert die Schwelle.
- **Warnzeichen, dann wird Beeper Server angehalten und gemeldet:** ein Konto verlangt Neu-Verbinden oder eine Handlung (`connection_required`, `reconnect_required`, `attention_required`), ein Zustandstext oder ein Protokoll spricht von Sperre oder einem nicht erlaubten Programm, ein Netz verschwindet aus der Kontoliste, oder das Protokoll zeigt Abmeldungen, während ein Netz still ist. Der Status „abgeschaltet“ zählt nicht: Er ist beim Eintrag mit den Daten der Normalfall.
- **Angehalten wird der ganze Beeper Server**, nicht ein Netz, weil beide Netze über dieselbe Verbindung laufen und Beeper keinen Weg bietet, nur eines abzuschalten, ohne es abzumelden. Ausnahme ist LinkedIn (nächster Punkt). Die Konten in der Web-App stehen danach auf „gestört“.
- **LinkedIn (#8, nur mit `LINKEDIN=an`):** Ein Warnzeichen, das sicher nur LinkedIn betrifft (Kontoliste, oder eine Protokollzeile, die LinkedIn oder dessen Anmeldung und kein anderes Netz nennt), auch eine Abmeldung im Protokoll, meldet allein LinkedIn bei Beeper ab; WhatsApp und Signal laufen weiter. Ob es gelang, sagt die Kontoliste: LinkedIn muss fehlen, alle anderen Netze müssen noch darin stehen. Sonst, oder wenn der Lauf schon zu lange dauert, wird doch der ganze Beeper Server angehalten; antwortet Beeper nicht, geschieht das nach dem zweiten Lauf. Verschwindet LinkedIn von selbst, wird nur gemeldet. Danach braucht es kein `freigeben`: Wer LinkedIn neu anmeldet, hat es wieder unter Beobachtung. Zeilen ohne erkennbares Netz und angeschnittene Zeilen gelten für alle; auch der Name der Protokolldatei zählt mit. Fehlte LinkedIn nachweislich (nach dem Trennen oder zwei Läufe lang), zählt im ersten Lauf nach der Neuanmeldung eine Abmeldung im Protokoll nicht, sie stammt meist von davor. Wer LinkedIn selbst ab- und wieder anmeldet, wartet dazwischen auf die Meldung „LinkedIn nicht mehr verbunden“; sonst trennt der Wächter die frische Anmeldung. Noch nicht am echten Konto geprüft: ob LinkedIn nach dem Abmelden aus der Kontoliste verschwindet und ob es dabei auch bei LinkedIn selbst abgemeldet wird; Beeper dokumentiert beides nicht.
- **Nie neu verbinden, nie starten:** Nach dem Anhalten tut der Wächter nichts mehr, bis jemand `freigeben` aufruft; auch das startet nichts. Ob und wie es weitergeht, entscheidet der Betreiber.
- **Protokolle** zählen nur, was seit dem letzten Lauf neu hinzukam; Altes löst nach `freigeben` nichts mehr aus. Ein Netz gilt erst beim zweiten Lauf in Folge als verschwunden (beim Start des Servers ist die Liste kurz leer). Eine Abmeldung im Protokoll zählt einen Tag lang, wenn in dieser Zeit ein Netz still ist. Bekannte Grenze: Stünde Nachrichtentext in den Protokollen, könnte eine Nachricht mit Sperrwörtern ein Anhalten auslösen; das ist die sichere Richtung, aber lästig.
- Weitere Meldungen (je einmal): Beeper Server läuft nicht, Beeper lehnt den Zugang ab, der Dienst ist 30 Minuten nicht erreichbar.
- Ins Protokoll (`waechter.jsonl`) und in Meldungen kommen nur Zahlen, Netznamen und Zustandswörter, nie Inhalte, Namen oder Kennungen.

**Gut zu wissen:** Beeper Server legt in seinem Datenordner eine anonyme Kennung für die eigene Nutzungsstatistik an. Ob und was er damit sendet, wird in der Probe mit angesehen.

## iMessage

iMessage gibt es nur auf Apple-Geräten. Entschieden: Dieser Teil läuft auf dem **Mac zu Hause**.

**Empfohlener Weg:** ein kleines eigenes Programm auf dem iMac.

- Liest die Nachrichten-Datenbank des iMacs **nur lesend** (braucht dafür einmalig die Freigabe „Festplattenvollzugriff“).
- Merkt sich die letzte übertragene Zeile und **schiebt** Neues über das private Netz an den Server. Die Annahme auf dem Server ist nur im privaten Netz erreichbar, nicht aus dem Internet.
- Ist der iMac aus oder im Ruhezustand, passiert nichts; beim nächsten Start wird nachgetragen. Alle anderen Kanäle laufen unabhängig davon weiter.

**Zu prüfen:** Neuere macOS-Versionen legen den Text mancher Nachrichten in einem verpackten Format ab, das eigens ausgelesen werden muss. Alternative, falls das zu wacklig ist: Beeper auf dem iMac, dessen Schnittstelle der Server über das private Netz abfragt.

**Voraussetzung:** Der iMac läuft möglichst durchgehend und ist bei iMessage angemeldet.

## Quellen

- Beeper Desktop API und MCP: https://developers.beeper.com/desktop-api/
- Beeper Kommandozeile und Server: https://developers.beeper.com/desktop-api-reference/cli
- Fernzugriff auf die Beeper-Schnittstelle: https://developers.beeper.com/desktop-api/advanced/remote-access
- Beeper-Tarife: https://help.beeper.com/en_US/beeper-plus/beeper-plus-and-beeper-plus-plus-faqs
- Selbst betriebene Brücken: https://developers.beeper.com/bridges/self-hosting/ und https://docs.mau.fi/bridges/
