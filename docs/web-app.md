# Web-App

Installierbare Web-App (PWA): ohne Bauschritt, ein Skript-Modul, Texte aus dem Katalog, strenge Inhaltsrichtlinie, Service Worker mit Versionshinweis. Gestaltung und Wortlaut werden vor dem Bauen als Entwurf mit erfundenen Daten gezeigt und freigegeben.

Die Web-App ist aus dem Internet erreichbar (Entscheidung vom 23.12.2026), ohne Tailscale auf dem Handy.

## Seiten

### Heute

Startseite.

- Karte „Überblick von heute früh“ (Claudes Tagesüberblick, kurz; ohne ihn der Hinweis „Heute ohne Überblick von Claude“, der Rest bleibt)
- „Wartet auf dich · n“ (höchstens 10; „Mehr anzeigen“ öffnet unter `#/eingang/wartet` alle, die auf dich warten); hat eine Unterhaltung einen offenen, nicht veralteten Entwurf, trägt ihre Zeile die Marke „Antwort-Entwurf liegt bereit“ (#120, Feld `entwurf_bereit`)
- „Du wartest · n“ (#91): Unterhaltungen, in denen die letzte Nachricht von mir ist (Frage älter als 48 Stunden oder von Hand markiert), wie im Eingang mit der Marke „du wartest“; ein Tipp öffnet die Unterhaltung
- „Zusagen · n“ (#91): offene Zusagen in beide Richtungen („→ Du an {Name}“, „← {Name} an dich“, mit „bis {Tag}“, wenn vorhanden), erst die mit Frist (früheste zuerst); ein Tipp führt zur Unterhaltung oder Person, „Erledigt“ hakt die Zusage ab (`POST /api/zusagen/{id}/erledigt`), schlägt das fehl, bleibt sie und eine Hinweiskarte erscheint
- „Du wartest“ und „Zusagen“ zeigen höchstens 10 Zeilen; „Mehr anzeigen“ klappt die Liste an Ort und Stelle auf (`GET /api/heute?alle=ich_warte` bzw. `?alle=zusagen`)
- Termine heute und morgen, je mit einer Zeile Herkunft
- Ist nichts davon da, steht dort „Gerade ist nichts offen.“
- keine Störungskarte mehr: gestörte Quellen zählt die rote Zahl an Setup (siehe Navigation); Details stehen unter Setup und auf der Seite Überblick

### Eingang

- **Eine Zeile je Verlauf (#382):** Schreibt eine Person über mehrere Kanäle, steht sie im Eingang einmal, mit Kanal und Zeit der neuesten Nachricht. „Wartet auf dich“ und die Zahlen zählen den Verlauf einmal; Erledigt, Später, Wichtig und Persönlich an der Zeile gelten für alle seine Unterhaltungen. Gruppen und Rundschreiben bleiben eigene Zeilen.

- **Nach Dringlichkeit (#293, Entwurf A, vom Betreiber am 26.12.2026 freigegeben; Bilder `docs/artifacts/claude-beim-eingang/`, Umsetzung `umsetzung/`):** ganz oben je Meldung, die dich braucht, ein Band (Betreff, dahinter die Kurzfassung von Claude mit ✦; ohne Bewertung „Meldung braucht dich: …“), dann „Braucht dich“, „Antworten auf deine Nachrichten“, „Neu und persönlich“ (noch nicht von Claude gelesen) als Zeilen, dazwischen „Zur Kenntnis · n“ (unter anderem: zwei Kurzfassungen) und „Rundschreiben und Meldungen · n“ („nichts, was dich braucht“ nur, wenn jede Zeile bewertet und keine wichtig ist, sonst die Absender) als Sammelzeilen; ein Tipp öffnet die Gruppe. Die Gruppe bestimmt `ordnung` aus `GET /api/eingang/bereiche`; ohne `ordnung` (Vorrat ohne Netz vor dem ersten Abgleich) gilt die Einteilung unten. Zeile: Absender, Kurzfassung von Claude (✦) und höchstens drei Marken (Antwort, Frist, Termin, Vorgang, Anhang), darunter „Einschätzung von Claude“ und „Stimmt nicht“ (`POST /api/bewertungen/{id}/verwerfen`); ohne Bewertung die Regel-Fassung und „aus festen Regeln · Claude kommt gleich dazu“. Die Marke „Vorgang“ erscheint, sobald die Unterhaltung `vorgang.name` trägt (#295/#296). Die Einteilung des Dienstes unten (Bereiche, Zeile ohne Bewertung) bleibt die Nulllinie und der Rückfall.
- Bereiche untereinander, keine Reiter (#191): ganz oben je Fehler einer Meldung die Zeile „Meldung braucht dich: <Betreff>“, dann „Wartet auf dich“ (direkte Unterhaltungen, auf die geantwortet werden muss) und „Neu und persönlich“ (übrige persönliche Unterhaltungen), darunter unter „Gesammelt“ je eine Zeile „Meldungen“ (Art automatisch und an mich) und „Rundschreiben“ mit Zahl und den ersten Absendern. Neueste zuerst.
- Zeile (#170, Entwurf Variante B, in „Heute“ gleich): links eine Kachel mit Kanalzeichen und Kanalwort (Textkatalog `web.kanal.*`, mindestens 11 px); bei Mail unter dem Anriss „Konto <Bezeichnung>“. Rechts unter der Zeit ein runder Pfeil ↗ „Im Original öffnen“ (eigener Link neben dem Zeilenlink, 44 × 44 px, `rel="noopener noreferrer"`, öffnet im selben Fenster und nicht die Unterhaltung), nur wenn `letzte.adresse` ein bekanntes Schema hat (`message:`, `https:`, `whatsapp:`, `sgnl:`, `imessage:`, `linkedin:`; `originalAdresse` wie auf der Seite „Unterhaltung“). Mail liefert die Adresse `message://%3C<Message-ID>%3E` (Apple Mail). Seit #212 liefert iMessage bei einer direkten Unterhaltung `imessage://<Nummer oder Mailadresse>`; WhatsApp (`https://wa.me/…`) und Signal (`https://signal.me/#p/…`) bekommen den Pfeil, sobald der Abrufer über Beeper gebaut ist (#5). Der Pfeil öffnet bei diesen Kanälen die Unterhaltung, nie die einzelne Nachricht. LinkedIn zeigt keinen Pfeil, weil die Schnittstelle keine Adresse liefert, die die Unterhaltung öffnet. Gmail im Browser wurde geprüft und nicht gebaut (Konto und Anmeldung im Browser sind dem Dienst unbekannt); Einzelheiten in [Kanäle](kanaele.md#was-für-alle-kanäle-gilt).
- Ein Tipp auf eine gesammelte Zeile öffnet den Bereich („‹ Eingang“ führt zurück). „Meldungen“ gliedert sich in „Braucht dich“ (Fehlerwort im Betreff; alle Fehlerzeilen bleiben sichtbar, bis sie aus dem Zeitraum fallen) und „Nichts zu tun“; gleichartige Unterhaltungen desselben Absenders stehen gebündelt („{n} ähnliche“ klappt sie auf). An jeder mit einem Absender steht „Doch persönlich“ (gilt dauerhaft, „Zurücknehmen“ hebt es auf).
- Einteilung nur nach festen Regeln: Art (#174), festgelegte Absender, bekannte Kontakte. Bekannte Kontakte (mit Person) bleiben immer persönlich. Nichts wird ausgeblendet (#168); auch nicht ausgewählte Gruppen stehen bei „Neu und persönlich“.
- Filter: Kanal und Zeitraum. „Mehr anzeigen“ unter „Wartet auf dich“ öffnet `#/eingang/wartet` (alle Wartenden in Abschnitten).
- Schnittstelle: `GET /api/eingang/bereiche?anzahl&kanal&tage` → `{wartet, persoenlich_neu, rundschreiben: {zahl, unterhaltungen}, meldungen: {zahl, braucht_dich, nichts_zu_tun}, fehler}` (je Liste höchstens ein Abschnitt, außer `fehler` und `braucht_dich`, die vollständig sind; `zahl` für den ganzen Bereich); dahinter `Speicher.bereiche`, die Fehlerwort-Regel ist `regeln.fehler_betreff`.
- Kurzfassung (#175, `docs/specs/fast/eingang-kurzfassung.md`): Jede Unterhaltung in Eingang und Bereichen trägt `kurzfassung: {regel, claude}`. `regel` kommt immer aus festen Regeln (`regeln.kurzfassung`): `{art, text, zeilen, fehler, marke}` mit `art` `protokoll` (Zeilen, Fehlerzeilen, erste Fehlerzeile als `text`), `mail` („Betreff · erster Satz“ ohne Anrede und Zitat, gleicher Satz entfällt) oder `chat` (wörtlich, höchstens 140 Zeichen); `marke` `fehler`, `frage` oder leer. `claude` ist `{id, text}` der geltenden Zusammenfassung von Claude oder `null` (auch wenn ein Beleg für Claude ausgenommen ist); „Stimmt nicht“ verwirft sie (`POST /api/einordnungen/{id}/verwerfen`) und trägt den Handgriff `stimmt_nicht` ein. Messung nur für den Betreiber: `GET /api/eingang/kurzfassung?tage` → `{zeilen, mit_claude, verworfen, anteil_claude, anteil_stimmt_nicht}` (`Speicher.kurzfassung_messung`). Texte unter `web.kurz.*`.
- Zeile (#175, Entwurf Variante A, vom Betreiber gewählt): oben der Absender, darunter die Kurzfassung in einem Satz (Chat in Anführungszeichen, Protokoll als „Protokoll, n Zeilen: keine Fehler / m Fehler – erste Fehlerzeile“); Betreff und Rohauszug entfallen, steht der Betreff schon oben als Name, entfällt er in der Kurzfassung. Darunter eine kleine Zeile, an die Zeile angesetzt: höchstens eine Marke (Fehler vor „wartet auf dich“ vor „Frage an dich“) und die Herkunft, mit ✦ „Einschätzung von Claude“ und „Stimmt nicht“, sonst „aus festen Regeln“. „Stimmt nicht“ zeigt sofort wieder die Regel-Fassung.

### Unterhaltung

- **Karte mit der Bewertung (#293, Entwurf A):** Hat Claude die Unterhaltung bewertet und die Bewertung die neueste Nachricht gekannt, steht am Anfang die Karte „✦ Claude: …“: bei einer Antwort auf den Betreiber Beantwortet?, Offen, Am Zug, Nächster Schritt (Kopf „Antwort auf deine Nachricht vom …“), sonst Kurzfassung und Kernpunkte; darunter „Warum“, den Handgriffen der Unterhaltung (Erledigt, Später, Wichtig, Nicht persönlich, nur bei einem Gegenüber; die Leiste über dem Verlauf entfällt dann, nach „Stimmt nicht“ steht sie wieder dort), „Stimmt nicht“ und „Stützt sich auf:“ mit je einem Verweis auf die Nachrichten. Sie ersetzt die älteren Einschätzungs- und Zusammenfassungskarten. Der Verlauf zeigt jede Nachricht als Auszug (Regel-Auszug, ohne ✦; mit `nachricht.extrakt.text` der Extrakt von Claude, mit ✦, ab #295), das Original auf „Original zeigen“. Ohne Bewertung bleibt die Unterhaltung wie bisher. Am Rechner (ab 1100 px) zeigt die rechte Spalte ohne Wahl die erste Unterhaltung der Liste (Vorschau, Adresse bleibt `#/eingang`), wie im Entwurf A.
- Nachrichten in zeitlicher Folge, eigene rechts, fremde links.
- Kopf und Absender: Namen bekannter Personen führen zur Seite der Person (#88).
- Einschätzung und Zusammenfassung, als solche gekennzeichnet, mit „stimmt nicht“ zum Ändern.
- Zusagen von Claude (#90) im Abschnitt „Zusagen“, gebaut wie an der Person; der Verweis „Nachricht · …“ springt zur Nachricht, wenn sie zur Unterhaltung gehört, sonst führt er zu deren Unterhaltung.
- „In der Original-App öffnen“, soweit der Kanal das hergibt.
- Antworten (#120, Spec `docs/specs/fast/antworten-web-unterhaltung.md`, Variante A): Ein offener Entwurf von Claude steht als getönte Karte „✦ Entwurf von Claude – noch nicht gesendet“ direkt unter der beantworteten Mail, mit An (Schloss, nicht änderbar), Von, Betreff „Re: …“, Text, Annahmen (gelb hervorgehoben: „Angenommen, nicht belegt: … – bitte prüfen.“, #339), Stilzeile mit „Stil ansehen“, Belegen und „Senden …“, „Bearbeiten“, „Verwerfen“. Mit Funden steht darüber die Schutzkarte „Prüfe diesen Entwurf genau“, „Bearbeiten“ wird Hauptknopf; ein veralteter Entwurf zeigt nur den Hinweis und „Verwerfen“. Unter der jüngsten eingehenden Mail einer direkten Mail-Unterhaltung ohne offenen Entwurf steht „Deine Antwort“ (Textfeld, vorbelegt aus dem Stil; „Als Entwurf behalten“). Gesendet wird nur über die Rückfrage am Knopf („Diese Mail jetzt senden?“), mit einem Einmal-Schlüssel je geöffneter Rückfrage; danach steht „Gesendet an {Adresse}. Steht im Ausgang.“ Woher die Seite die Entwürfe kennt: Feld `entwuerfe` in `GET /api/unterhaltungen/{id}` (nur für die Sitzung), dann `GET /api/nachrichten/{id}/entwuerfe`.
- Bei direkten Unterhaltungen: „Ich warte auf Antwort“ (letzte Nachricht von mir, Gegenknopf „Nicht mehr warten“) oder „Erledigt, keine Antwort nötig“ (letzte Nachricht an mich, Gegenknopf „Wieder offen“), #87.
- „‹ Zurück“ führt dorthin, wo man herkam (Today, Überblick, Inbox, Termin, Suche, Person); bei direkt geöffneter Adresse oder nach dem Neuladen in die Inbox. Dieselbe Funktion `rueckweg(standard)` gilt für Termin (Standard Meets) und Person (Standard People); die Seite führt dazu einen kleinen Weg-Stapel, der bei einer schon bekannten Adresse zurückschneidet (kein Kreis Unterhaltung ↔ Person). Suchwort und Treffer der Suche sowie der Filter der Inbox bleiben beim Rückweg erhalten (#99).
- Verweise [n] im Überblick und der Verweis im Beleg eines Termins öffnen `#/unterhaltung/<id>/nachricht/<nachrichten-id>`: Die Unterhaltung lädt frühere Abschnitte nach, rückt die Nachricht in die Mitte, setzt den Fokus und hebt sie etwa 3 Sekunden hervor (Klasse `markiert`). Unbekannte Nummer: die Unterhaltung öffnet sich wie sonst (#99).

### Personen

- Liste mit Suche; Sortierung nach letztem Kontakt.
- Offene Vorschläge zum Zusammenführen oben, mit „Ja, dieselbe Person“ und „Nein“; jede Karte nennt den Grund („Warum: …“) und verlinkt beide Namen (#88).

### Person

- Reihenfolge nach dem Entwurf (#62, #88, #352): unter dem Namen die Zeile „Hinweis an Claude“ (#353), dann, was Claude zusammengefasst hat („Woher du sie kennst“, Zusammenfassung, Akte #334), dann Unterhaltungen (die 3 neuesten, „Alle anzeigen“ lädt den Rest), Termine (Kommende ab heute, Vergangene bis gestern, je bis 5), „Wer ist das?“ (#89), Merkmale (entfällt ohne), „Dein Stil“ (#121, zugeklappt, entfällt ohne Wert), dann Notiz, Offenes, Kennungen, Kontakt. „Woher du sie kennst“ (#69): erster Kontakt aus Regeln, Woher-Text mit Herkunft, vom Betreiber änderbar; Zusammenfassung und Akte entfallen ohne Inhalt.
- Dein Stil (#121, `docs/specs/fast/antworten-web-stil-setup.md`): beim Öffnen zugeklappt, eine Zeile „Dein Stil: Sie · „Hallo“ · „Viele Grüße“ · mittel · Deutsch“; ein Tipp klappt auf (#359). Aufgeklappt: Du oder Sie, Anrede, Gruß (mit Unterschrift), Länge und Sprache aus dem Stilprofil (#118, `GET /api/personen/{id}/stil`), je Zeile „Ändern“; Zeilen ohne Wert entfallen. Geänderte Merkmale tragen „von dir geändert am …“. Darunter „Ermittelt aus {n} Mails …“ oder, solange das allgemeine Profil gilt (weniger als zwei Mails), „Gilt, bis du einer Person zweimal geschrieben hast.“ „Ändern“ öffnet den Block „{Merkmal} ändern“ mit „Sichern“ (`…/stil/aendern`, gesendet werden nur geänderte Felder und erst, wenn alle gültig sind; ein Feld ohne Wert, das leer bleibt, zählt als unverändert, ohne Änderung geht kein Aufruf) und „Wie ermittelt“ (`…/stil/zuruecksetzen`); bei ungültiger Eingabe oder Fehler des Dienstes bleibt der Block offen mit „web.fehler“. Scheitert beim Gruß der zweite Aufruf nach einem gelungenen ersten, liest die Seite den Stil neu, zeigt den gespeicherten Stand und öffnet den Block wieder mit der Meldung. Texte unter `web.stil.*`.
- Einträge von Claude (#90, `docs/specs/fast/web-app-claude-eintraege.md`): jeder trägt sichtbar und im `aria-label` „von Claude“, die stützenden Nachrichten als Verweise „Nachricht · <Zeit>“ zur Unterhaltung und „Stimmt nicht“ (entfernt genau diesen Eintrag; bei Fehler bleibt er, die Meldung erscheint). Merkmale von Claude stehen als Marken neben den eigenen, die Zusammenfassung bekommt Verweise statt der Zahl. Abschnitt „Notiz“: die eigene Notiz („von dir“) mit „Notiz bearbeiten“ (leer löscht sie), darunter die Notizen von Claude und einmal der Hinweis; ohne beides nur „Notiz bearbeiten“. Abschnitt „Zusagen“ (nur wenn es welche gibt): Richtung, Text, „bis <Tag>“, „Erledigt“ bzw. „Wieder öffnen“; offene zuerst, abgehakte durchgestrichen darunter; `zusagen_voll` erscheint an der Zeile. Texte unter `web.eintrag.*`.
- „Wer ist das?“ (#89, `docs/specs/fast/web-app-wer-ist-das.md`): vermutete LinkedIn-Treffer mit Grund und „Passt“ / „Falsche Person“ (bei mehreren der Hinweis, keiner vorgewählt; abgelehnte verschwinden), ein bestätigter als „LinkedIn-Profil verknüpft“. Ohne Ergebnis stehen die Suchwörter und was hinausgeht vor dem Tipp; „Ändern“ erlaubt andere Wörter, „Im Internet nachschlagen“ sucht erst auf Tipp. Das Ergebnis „von Claude“ mit Quellen (Link nur bei `http`/`https`), Unklarem und Datum; „Passt“ / „Falsche Person“, bestätigt „Stimmt nicht“. Fehler des Dienstes erscheinen mit seinem Text im Bereich; bei „Nicht für Claude“ gibt es keinen Knopf. Der LinkedIn-Verweis öffnet nur einen neuen Tab.
- „‹ Zurück“ führt dorthin, woher man kam (Today, Inbox, Unterhaltung, Meets, Termin, People); nach dem Neuladen zu People.
- Schalter „Nicht für Claude“, darunter die Erklärung „Claude sieht diese Person nicht und entwirft ihr keine Antworten.“ (#121).
- „Trennen“ für falsch zusammengeführte Kennungen, „Person vergessen“ (ganz unten, mit Rückfrage auf der Seite; Nachrichten bleiben).

### Termine

- Kommende Termine aus beiden Kalendern (privat und dienstlich), alle werden verknüpft.
- Termin-Seite: Herkunft mit Stufe (sicher, vermutet, bestätigt) und Beleg; Teilnehmer mit Kurzfassung der Vorgeschichte; vermutete Herkunft bestätigen oder verwerfen.

### Termine, gebaut (Paket 6g, #22)

Spec: `docs/specs/fast/web-app-termine.md`. Adressen `#/termine` und `#/termine/<Nummer>`; die Seite „Heute“ verlinkt ihre Termine dorthin.

Im Dienst gebaut (#93): Meets und Today zeigen nur einmalige Termine mit mindestens einer externen Person. `GET /api/termine?extern=1` liefert diese Auswahl, `heute` filtert ebenso; Termine ohne bekannte Teilnehmer kommen mit `teilnehmer_unbekannt` mit, damit die Seite sie erkennbar zeigen kann. Die Anzeige folgt nach der Wahl des Entwurfs (A oder B) im Issue. Seit #412 zählen Termine ganz ohne bekannte Beteiligte nicht mehr (nur noch Buchungstermine und Termine mit einer externen Person); eigene Erinnerungen erscheinen nicht mehr. Welche Kalender-Konten zählen, legt der Betreiber je Konto fest (Merkmal `fuer_meets`, Vorgabe: alle).

### Suche

Volltext über alles, Treffer nach Unterhaltung gebündelt. Ohne Netz nur über den Vorrat.

Im Dienst gebaut (#92): `GET /api/suche/alles?q=` und `POST /api/suche/alles` `{q, anzahl}` liefern Nachrichten, Personen und Termine in einer Anfrage, nach Art getrennt (Einzelheiten in `docs/umsetzung.md`, Schnittstelle).

Die Seite (#92, Spec `docs/specs/fast/web-app-suche-alles.md`, Variante A des Entwurfs) ruft `POST /api/suche/alles` auf und zeigt untereinander die Bereiche Unterhaltungen, Personen und Termine, je mit kleiner Überschrift samt Zahl; Bereiche ohne Treffer fehlen. Darüber die Zählzeile „3 Unterhaltungen · 2 Personen · 1 Termin“ (nur Bereiche mit Treffern). Unterhaltungen gebündelt mit Kanalzeichen und gelb markierten Fundstellen (Tipp: `#/unterhaltung/<id>`), Personen mit „Gefunden im Namen / in der Kennung / im Merkmal“ und „zuletzt …“ (Tipp: `#/personen/<id>`), Termine mit Titel, Beginn (ganztags ohne Uhrzeit) und Konto (Tipp: `#/termine/<id>`). „Weitere Treffer laden“ je Bereich: Unterhaltungen blättern über `POST /api/suche` mit `vor`, Personen und Termine holen `/api/suche/alles` mit größerer `anzahl` (höchstens 200) und hängen die neuen an. Das Suchwort steht nie in Adresse, Titel oder Browser-Speicher; Leer-, Fehler- und Ohne-Netz-Zustand wie zuvor.

### Einstellungen

- Quellen und ihr Zustand, letzter erfolgreicher Abruf; je Konto der Schalter „Nicht für Claude“.
- **Gruppen:** Liste aller Gruppen-Chats mit „einlesen“ oder „nicht einlesen“; neue Gruppen stehen als „noch nicht entschieden“ oben. Wird eine Gruppe abgewählt, sagt die App vorher, was geschieht: Es kommt nichts Neues mehr, die gespeicherten Nachrichten werden nach 30 Tagen gelöscht, bis dahin lässt sich die Abwahl zurücknehmen.
- **Antworten (#182):** direkt nach „Gruppen“. Schalter „Claude bereitet Antworten vor“ (Vorgabe an; gespeichert im Dienst, `GET /api/antworten`, `POST /api/antworten/aendern` mit `{"vorbereiten": true|false}`). Je Mail-Konto „Senden eingerichtet“ oder „nur lesen“ mit dem Verweis „Senden einrichten“ auf `docs/betrieb.md#senden-einrichten`. Darunter „Dein Stil allgemein“: „Für neue Kontakte“ und „Unterschrift“ mit „Ändern“ (Stilprofil ohne Person, `/api/stil`); beide Zeilen stehen auch ohne ermittelten Wert da („–“).
- **Gelernt (#246, Variante B):** Abschnitt „Gelernt“ nach „Antworten“ (Stand „{n} Regeln wirken · {x} % richtig sortiert“, Link „Gelernt ansehen ›“) und die Seite `#/einstellungen/gelernt`: je geltender Absender-Regel (`GET /api/regeln`) Name, Adresse → Rundschreiben, „Seit … · Beleg: dein „Nicht persönlich“ vom … · betrifft n Unterhaltungen“, „Beispiele ansehen“ (höchstens drei Betreffs mit Datum, `betrifft` und `beispiele` je Regel, nie Nachrichtentext) und „Zurücknehmen“ mit Rückfrage („{n} Unterhaltungen stehen danach wieder unter …“, `POST /api/regeln/{id}/zurueck`). Darunter „Wie gut es sortiert · letzte 30 Tage“ (`GET /api/lernen/messung`, nur „Regeln allein“; „mit Claude“ folgt mit #247). Ohne Regel: „Noch nichts gelernt.“ Wartende Vorschläge folgen mit #247.
- Dieses Gerät: Mitteilungen ein und aus, Vorrat löschen, abmelden.
- Passkeys und angemeldete Geräte, einzeln entziehbar.
- Zugänge von Claude, einzeln widerrufbar, mit letztem Zugriff. Der Abschnitt steht immer da, auch ohne Zugang. Darunter klappt „Claude verbinden“ eine Anleitung in fünf Schritten auf (#100); Schritt 2 zeigt die Adresse der Instanz mit `/mcp` und „Kopieren“. Die Adresse kommt aus `INBOX_ADRESSE` (`GET /api/zugaenge` liefert sie als Feld `adresse`); ist sie nicht eingestellt, steht dort ein Satz statt der Adresse.
- Version, „Auf Neueres prüfen“, „Aktualisieren“.

## Anmeldung

- **Nur mit Passkey** (Fingerabdruck, Gesicht oder Geräte-Code). Kein Passwort.
- Erstes Gerät: einmaliger, kurzlebiger Code vom Server. Weitere Geräte: von einem angemeldeten Gerät aus koppeln.
- „Anmelden“ führt mit dem Link „Ich habe einen Code“ zu „Erstes Gerät einrichten“; dort nennt der Satz beide Wege zum Code (vom Server oder von einem angemeldeten Gerät über Setup › Angemeldete Geräte › Gerät hinzufügen).
- Unangemeldet zeigt die Adresse nur die Anmeldung.
- Einzelheiten in [Sicherheit](sicherheit.md#zugang).

## Ohne Netz

Entscheidung: Die App hält **die letzten 30 Tage** bereit.

- Die App selbst kommt aus dem Vorrat des Service Workers.
- Nachrichten, Personen und Termine der letzten 30 Tage liegen in der Datenbank des Browsers (IndexedDB; hier ist die Menge der Grund) und werden bei jedem Start abgeglichen.
- Ohne Netz: lesen und im Vorrat suchen. Ändern (bestätigen, einstufen) zunächst nur mit Netz.
- Folge: Auf einem verlorenen Handy liegen 30 Tage Nachrichten, geschützt durch die Sperre des Geräts. Abmelden aus der Ferne stoppt den Nachschub, löscht aber nichts. „Vorrat löschen“ gibt es je Gerät.
- **Löschregeln auf dem Gerät** (Entscheidung vom 24.12.2026, Spec `specs/feature/web-app-vorrat.md`): „Abmelden“ auf diesem Gerät löscht den Vorrat, mit Ansage. Antwortet der Dienst auf den Abgleich mit seiner eigenen 401 (JSON, `fehler: anmeldung`), also nach Entzug des Geräts oder Ablauf der Sitzung, löscht das Gerät den Vorrat; Netzfehler, 5xx, Umleitungen und fremde Seiten löschen nie. Nach „Person vergessen“ gleicht das Gerät sofort ab, andere beim nächsten Start. Der Abgleich ersetzt den Vorrat ganz (ganz oder gar nicht), so verschwinden auch geleerte Gruppen.
- **Gebaut (#57, Paket 4f-3):** Ohne Netz lesen Heute, Überblick, Eingang und Unterhaltung aus dem Vorrat (`inbox/oberflaeche/vorrat.js`); Personen, Person, Termine und Suche folgen mit #58. Die Leiste zeigt „Ohne Netz · Stand von {Zeit des letzten Abgleichs}“, Knöpfe, die etwas ändern, sind gesperrt („Nur mit Netz“). Eine Antwort des Dienstes oder das Ereignis `online` hebt das auf. Ein Abgleich, der vor einem Löschen begann, verwirft sein Ergebnis.
- **Hängendes Netz (#391):** Antwortet das Netz gar nicht (kein Fehler, keine Antwort; etwa hinter einem Filter oder in schwachem Funknetz), wartet die App nicht unbegrenzt. Der Worker gibt Seite und Texte nach 2 Sekunden aus dem Cache, der Start wartet auf `/api/texte` und `/api/anmeldung/geraete` höchstens 4 Sekunden und startet sonst ohne Netz aus dem Vorrat; ohne Netz wartet jeder Leseabruf höchstens 2 Sekunden auf den Dienst. Vorher blieb die Seite in diesem Fall weiß.
- **Grenzen des Lesens ohne Netz:** Die Unterhaltung zeigt ohne Netz keine Einträge (`eintraege` ist leer; der Schnappschuss enthält sie nicht). „Wartet auf dich“ gilt ohne Netz so, wie es der Dienst zur Zeit des letzten Schnappschusses berechnet hat; es rückt ohne Abgleich nicht nach (etwa wenn die Antwortfrist inzwischen abgelaufen ist). Älter als 30 Tage fehlt.
- Der Schalter „Mitteilungen auf diesem Gerät“ unter „Dieses Gerät“ ist mit dem Web-Push gekommen (#26, unten „Mitteilungen“).
- Was als „Nicht für Claude“ gilt, liegt trotzdem im Vorrat; die Ausnahme betrifft nur Claude.

## Mitteilungen

Web-Push bei drei Anlässen (entschieden am 24.12.2026, #64; gebaut in #27), je Anlass ein Schalter unter Setup › Mitteilungen (Vorgabe an):

- **Überblick des Tages ist fertig:** Claude hat für einen Tag einen Überblick abgelegt, der noch nicht gemeldet ist. Ersetzt Claude ihn am selben Tag, kommt keine zweite Mitteilung.
- **Eine ausgewählte Person hat geschrieben:** eine neue eingehende Nachricht einer Person mit „Sofort melden“ (Schalter an der Person, Vorgabe: niemand). Höchstens eine Mitteilung je Minute, auch bei mehreren Nachrichten; was vor dem Einschalten kam, meldet nicht.
- **Eine Quelle fällt länger aus:** ein Konto ist seit mehr als 30 Minuten gestört, einmal je Störung. „Angehalten“ zählt nicht.

Neue Gruppen und Termine melden sich nicht; neue Gruppen zeigt Setup. Ein Wächter im Dienst prüft die Anlässe jede Minute (nur mit `INBOX_ADRESSE`). Er merkt sich, was er schon geprüft hat, auch wenn ein Schalter aus ist; nach dem Einschalten kommt nichts nachträglich, erst der nächste neue Anlass. Beim ersten Lauf nach dem Update gilt Vorhandenes als gemeldet, nur eine schon länger gestörte Quelle meldet einmal. Der Schalter des Geräts (#26) bleibt die Hauptsperre: ohne Abo geht nichts hinaus.

Die Mitteilung selbst enthält **keinen Nachrichtentext**, nur den Anlass, weil Mitteilungen über die Dienste von Apple und Google laufen und auf dem Sperrbildschirm stehen.

**Schnittstelle (#26, Teil 1b):** nur mit Sitzung, der Schlüssel der Instanz genügt nicht (ein Abo gehört einem Gerät). `GET /api/mitteilungen` meldet `verfuegbar` (nur mit `INBOX_ADRESSE`), den öffentlichen Schlüssel und ob dieses Gerät angemeldet ist. `POST /api/mitteilungen/anmelden` (`endpoint`, `p256dh`, `auth`, wie `PushSubscription.toJSON()` sie trägt), `…/abmelden` und `…/probe` (nur an dieses Gerät; Antwort `gesendet`, `entfernt`, `fehler`, `grund`). Ein ungültiger Endpunkt oder Schlüssel ist `eingabe` (400), fehlende Adresse `mitteilung_aus` (409). `GET /api/mitteilungen` nennt dazu die Schalter (`anlaesse`: `ueberblick`, `person`, `quelle`); `POST /api/mitteilungen/anlaesse` mit genau `{"anlass": …, "an": true|false}` setzt einen, Unbekanntes ist `eingabe` (#27). „Sofort melden“ setzt `POST /api/personen/{id}/aendern` mit `sofort_melden`; es steht im Verlauf der Person, bleibt beim Zusammenführen an, wenn es an einer der beiden stand, und Claude kann es nicht ändern. Von Hand: `python -m inbox mitteilung probe` sendet an alle angemeldeten Geräte; Ausgang 0 nur, wenn mindestens eines die Probe angenommen hat.

**Schalter und Worker (#26, Teil 2, #180):** Unter Einstellungen › Dieses Gerät steht der Schalter „Mitteilungen auf diesem Gerät“ (Variante A, vom PO gewählt), nur wenn der Dienst `verfuegbar` meldet. Zustände: aus (Erklärsatz), an (Satz und Knopf „Probe senden“), vom Browser blockiert (Schalter gesperrt, Erklärung) und iPhone ohne Home-Bildschirm (kein Schalter, nur die Erklärung, wie man die App ablegt). Ob das Gerät angemeldet ist, sagt der Dienst. Einschalten fragt die Erlaubnis des Browsers erst beim Tipp, abonniert mit dem öffentlichen Schlüssel der Instanz und meldet das Abo an; Ausschalten kündigt es im Browser und meldet es ab. Der Service Worker (`sw.js`) zeigt bei `push` den Text zum Anlass aus dem Katalog (`web.hinweis.mitteilung.<anlass>`, Titel `web.mitteilung.app`) in der Sprache des Geräts, für einen unbekannten Anlass ohne Text; ein Tipp holt ein offenes Fenster der App nach vorn oder öffnet `/`. Tests: `tests/test_mitteilungen_ui.py` (Chromium, Abo und Erlaubnis gestubbt, Push über CDP).

## Hinweise

Alle Hinweise kommen aus gemeinsamen Bausteinen in `inbox/oberflaeche/hinweise.js`, geordnet nach Reichweite (Entwurf „Richtung A“, #62; Spec `docs/specs/fast/web-app-hinweise.md`, #86):

| Reichweite | Baustein | Regeln |
|---|---|---|
| Ganze App | Leiste oben (`#leiste`) | deckend, nicht schließbar, höchstens eine (Ohne Netz vor Neue Version), höchstens ein Knopf, `role=status` nur gefüllt |
| Eine Seite | Karte (`karten()`) | unter der Überschrift, höchstens zwei, Achtung vor Hinweis, Gleiches gebündelt; Achtung `role=alert`, Hinweis `role=status` |
| Eine Stelle | Zeile am Ort (`ort()`) | eine je Stelle, neue ersetzt alte; Fehler, Erledigt, Hinweis |
| Eine Handlung | Rückfrage (`rueckfrage()`) | Fokus auf „Abbrechen“, Escape bricht ab, Rot nur bei endgültig |
| Eine Liste | Leerstelle (`leerstelle()`) | Text, Tipp, Weg |
| Ein Knopf | gesperrt (`sperren()`) | bleibt fokussierbar, „Nur mit Netz“ per `aria-describedby` |
| Außerhalb der App | Mitteilung (`mitteilungText()`) | nur drei Texte, kein Name, kein Nachrichtentext |

Stand: Die Bausteine, ihre Texte (`web.hinweis.*`) und Tests sind da. Die bestehenden Seiten nutzen sie noch nicht (Umstellung als eigenes Issue unter #80). Ohne Funktion bleiben „Ohne Netz“, „Neue Version“, Mitteilungen und „Gemeldet/Zurücknehmen“ (folgen in #55, #57, #58, #26).

## Installierbar und Versionshinweis (#55)

Spec: `docs/specs/feature/web-app-installierbar.md`.

- **Manifest und Symbole:** `/manifest.webmanifest` (als Wörterbuch in `inbox/seiten.py`) und die Symbole `/symbol-192.png`, `/symbol-512.png`, `/symbol-apple.png` (Gestaltung „Zusammenfluss“, #149: drei Linien laufen auf Grün zu einem Punkt; Vorlage `docs/artifacts/app-symbol/b-stroeme.svg`, auch als Symbol im Browser-Tab über `<link rel="icon">`). Alles ohne Sitzung, nur GET; die Inhaltsrichtlinie erlaubt dazu `manifest-src 'self'` und `worker-src 'self'`.
- **Hülle und Version:** Die Liste `HUELLE` in `inbox/seiten.py` nennt alle Dateien der Hülle. Ihre Version ist SHA-256 (12 Hexzeichen) über Pfad und Inhalt, beim Start berechnet; sie steht in `sw.js` und als `<meta name="huellenversion">` in `index.html`. Gleiche Dateien ergeben gleiche Bytes von `sw.js`, daher kein Phantom-Update nach einem Neustart.
- **Service Worker (`sw.js`):** legt die Hülle und die Texte in `huelle-<version>` ab und löscht ältere Caches dieser Art. Die Seite kommt mit Netz vom Dienst, ohne Netz oder nach 2 Sekunden ohne Antwort aus dem Cache; `/api/texte` ebenso mit Netz zuerst (#391). Andere Wege unter `/api/` und Anfragen außer GET fasst er nie an. Kein Sofort-Übernehmen: Ein neuer Worker wartet auf `{art: 'uebernehmen'}`.
- **Prüfen (`version.js`):** beim Start, wenn die App wieder sichtbar wird (höchstens alle 6 Stunden, nur mit Netz) und mit „Auf Neueres prüfen“ in den Einstellungen. Neues zeigt die Leiste oben „Neue Version bereit“ mit „Aktualisieren“; der Tipp übernimmt den neuen Worker und lädt genau einmal neu.
- **Betrieb:** Die Vorlage `betrieb/nginx-inbox.conf` lässt die neuen Wege mit derselben Drosselung wie `/app.js` durch.

## Stand der Technik nach Paket 4b

Spec: `docs/specs/fast/web-app-grundgeruest.md` (#57). Gebaut sind Anmeldeseite, Rahmen und Navigation; Heute und die übrigen Seiten folgen; der Eingang steht seit Paket 4c, die Unterhaltung seit 4c-2, Personen und Person seit 4d, die Suche seit 4d-2, Einstellungen (Quellen und Gruppen) seit 4e-1 (siehe `docs/umsetzung.md`).

- **Auslieferung:** `inbox/seiten.py` liefert `index.html`, `app.js`, `app.css` und die übrige Hülle (siehe oben) aus `inbox/oberflaeche/`. Diese Pfade sind ohne Anmeldung offen, die Daten-Schnittstelle bleibt hinter der Anmeldung.
- **Inhaltsrichtlinie:** streng, nur eigene Quellen, kein Inline-Skript, kein nachgeladenes Fremdes.
- **Seiten und Hash-Adressen:** Die App wählt die Seite über den Teil hinter `#/`. Die Anmeldung liegt unter `#/anmelden`, das Einrichten des ersten Geräts unter `#/erstes-geraet`, im Rahmen folgen `#/heute` (Startseite), `#/ueberblick`, `#/eingang`, `#/termine`, `#/personen`, `#/suche`, `#/einstellungen`; zum Einrichten führt auch die Ausgabe von `python -m inbox code` (`Einrichten unter: {adresse}/#/erstes-geraet`).
- **Navigation (Gestaltung A, #85):** Rahmen nur für angemeldete Geräte; unangemeldet zeigt die Adresse nur die Anmeldung. Fünf Punkte Today · Inbox · Meets · People · Setup (die Seitenüberschriften heißen ebenso, in Deutsch und Englisch). Am Handy eine schwebende Glasleiste unten, die Suche ein runder Knopf rechts daneben; ab 768 px eine Glasseitenleiste links mit „Suche“ vor Setup. Die Leiste prüft nach dem Zeichnen und bei Größenänderung selbst, ob jeder Name passt und jeder Eintrag mindestens 44 px breit bleibt; sonst zeigt sie nur Symbole (Klasse `nur`), die Namen bleiben als Beschriftung. Die rote Zahl an Setup zählt gestörte Quellen (aus `/api/heute`), ohne Störung fehlt sie; der Name lautet dann „Setup, N Quellen gestört“. Noch nicht umgestellt: die Optik der Einzelseiten (Karten, Listen, Knöpfe) folgt in einem eigenen Schritt unter #80.
- **Texte:** alle sichtbaren Texte aus dem Katalog (`web.*`), deutsch und englisch.
- **Tests:** `tests/test_oberflaeche*.py` (Leiste: `test_oberflaeche_leiste.py`) mit Playwright in Chromium, Firefox und WebKit, dazu Kontrast mit `axe-playwright-python`. Browser einmalig einrichten: `.venv/bin/python -m playwright install`.

## Eigenheiten, die aus den Vorprojekten bekannt sind

Von Anfang an beachten: Höhenausgleich der abgelegten App auf dem iPhone, kein Überrollen, Eingabefelder mindestens 16 px, Tippflächen mindestens 44 px, Versionshinweis ohne Phantom-Updates, Bitte um dauerhaften Speicher, großer Vorrat in IndexedDB, Kontrastprüfung hell und dunkel, Tests der Oberfläche in Chromium, Firefox und WebKit.

- **Seite Vorgänge (#333, Entwurf aus #287):** Navigationspunkt „Vorgänge“ (Marke „neu“ am Rechner, roter Punkt am Handy, wenn irgendwo Neues ist). Die Liste (`#/vorgaenge`) zeigt je Vorgang Name, „Am Zug: du (n)“, nächste Frist und „n neu“; zuerst die, bei denen der Betreiber am Zug ist. Am Rechner (ab 1100 px) steht der gewählte Vorgang rechts (ohne Wahl der erste), am Handy ersetzt er die Liste (`#/vorgaenge/{id}`, „‹ Vorgänge“). Der Vorgang zeigt „✦ Stand heute“ (die Akte von Claude; Überschriften und „Offen: …“ werden zu Zeilen, „Beleg“-Verweise auf die Nachrichten, auf die sie sich stützt) und die Zeitleiste über alle Kanäle mit „Beleg“ je Auszug. „Neu“ zählt eingehende Nachrichten seit dem letzten Öffnen (Lesemarke in der Inbox, nie an den Quellen). **Pflegen (#335, Entwurf A aus #296):** Oben in der Liste steht je offenem Vorschlag die Karte „Gehört das zusammen?“ mit Belegen, „Zusammenlegen“ (Rückfrage mit Folgen und Name des Ziels; das ältere der beiden bleibt) und „Getrennt lassen“. Am Vorgang hat das Menü „⋯“ „Umbenennen“ und „Mit anderem zusammenlegen …“ (der geöffnete Vorgang bleibt). Zusammengelegt wird nur nach dem Tipp in der Rückfrage. „Stimmt nicht“ und frühere Fassungen gehören zu #336.
- **„Gehört nicht dazu“ (#418):** Jeder Eintrag der Zeitleiste eines Vorgangs hat den Knopf „Gehört nicht dazu“ (mindestens 44 px hoch). Ein Tipp nimmt die Nachricht aus dem Vorgang (`POST /api/vorgaenge/{id}/nachrichten/{nachricht}/zurueck`) und lädt neu; sie kommt nie wieder hinein. Hat Claude die Nachricht zugeordnet, steht sein Grund (ein Satz) unter dem Auszug.
- **Unterlagen und Termine am Vorgang (#424):** Zwischen „Stand heute“ und der Zeitleiste stehen „Unterlagen“ (Anhänge der Nachrichten des Vorgangs, neueste zuerst: Name, Absender, Tag, Beleg) und „Termine“ (Termine, deren Herkunft, nicht verworfen, auf eine Nachricht des Vorgangs zeigt: Link zur Termin-Seite, Ort, Beleg). Ohne Eintrag fehlt der Abschnitt. Nur lesend; `GET /api/vorgaenge/{id}` liefert dazu `unterlagen` und `termine`. Texte `web.vorgaenge.unterlagen` und `web.vorgaenge.termine` (wörtlich aus #406). Tests: `tests/test_vorgang_unterlagen_termine.py`, Browser: `tests/test_oberflaeche_vorgang_unterlagen.py`.
