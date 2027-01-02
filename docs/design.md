# Design und Bedienung von Inbox und Vorgängen

**Dies ist die eine Quelle für Gestaltung und Bedienung von Inbox, Unterhaltung und Vorgang.** Stand 28.12.2026, Entscheidungen des Betreibers aus #527, #534 und #566 sowie die Karte „Heute dran“ (#576). Alle Daten in den Bildern sind erfunden.

**Vorrang:** Weicht etwas anderes davon ab (`docs/web-app.md`, ältere Entwürfe unter `docs/artifacts/`, Tickets, Code), gilt dieses Dokument. `docs/web-app.md` beschreibt, was gebaut ist; dieses Dokument sagt, was gelten soll.

**Änderungen** nur nach Entscheidung des Betreibers, eingetragen im Abschnitt „Änderungsverzeichnis“ mit Datum und Ticket. Wer einen Umbauschritt baut, hält sich an dieses Dokument, trägt den Stand in der Tabelle „Umbauschritte“ nach und holt vor Änderungen an `docs/web-app.md` oder am Textkatalog den neuesten Hauptstand.

**Bedienkonzept:** Wo und wie ein Hinweis, eine Rückfrage, ein Fenster, eine Handlung oder die Navigation erscheint, regelt das Bedienkonzept in `docs/pwa-standard.md` (BED-01 bis BED-17). Es wird hier nicht wiederholt. Widersprüche stehen im Abschnitt „Verhältnis zum Bedienkonzept“.

## Bilder

Die Bilder liegen unter `docs/design/`; Beschriftungen in den Bildern sind nur sinngemäß, maßgeblich ist der Text dieses Dokuments.

### Am Handy

- **Inbox: Liste** – Je Unterhaltung eine Karte. Ein Tipp öffnet den Chat. ![Inbox-Liste am Handy](design/inbox-liste.png)
  Fünf Karten: Jonas Albrecht mit Link „Vorgang Lindenhof“ und orangem Ausrufezeichen, Ida mit „Braucht dich“ und grünem Punkt, Familie Som… mit grüner Kante und „Termin? So. 13 Uhr“, Mira Kessler mit i-Zeichen, Vogel Gartenbau mit Zahnrad und Zeitungszeichen; unten die Leiste Inbox, Vorgänge (1), Meets, Contacts, Suche.
- **Inbox: Unterhaltung** – Dieselben Karten als Chat. ![Unterhaltung am Handy](design/inbox-b.png)
  Unterhaltung mit Jonas Albrecht: „Braucht dich“ und „Vorgang Lindenhof“, Karte „Stand heute“ (Stand; Am Zug: „Du: Anthrazit oder Weiß, bis Mi., 30.12.“; Knöpfe Erledigt, Später, ⋯), darunter „Unterhaltung · 6 Nachrichten“ als Chat (zwei weiße Blasen von Jonas, grüne Blase „Du“) und „3 ältere zeigen“.
- **Vorgang** – Derselbe Chat unter „Zeitleiste“, mit allen Beteiligten. ![Vorgang am Handy](design/b-handy.png)
  Vorgang „Dachausbau Lindenhof“: „Du bist dran · seit 1 Tag“, Karten „Nächster Schritt“ (Knopf „Ruhen lassen bis …“) und „Stand heute“ (Stand, Am Zug, Nächster Schritt; Fußzeile „Claude · heute 11:43 · 10 Belege ⋯“), Frage-Zeile an Claude, „Vereinbart“ (zwei Einträge mit Frist-Marker), „Offen“ (ein Eintrag), „Zeitleiste · 10 Nachrichten“ als Chat mit iMessage- und E-Mail-Zeichen und „5 ältere zeigen“.

### Am Rechner

- **Inbox** ![Inbox am Rechner](design/inbox-rechner-b.png)
  Drei Spalten: Seitenleiste (Inbox, Vorgänge 1, Meets, Contacts, Suche, Setup), Inbox-Liste mit ausgewählter Karte, rechts die geöffnete Unterhaltung mit Stand-Karte und Chat.
- **Vorgang** ![Vorgang am Rechner](design/b-rechner.png)
  Vorgänge mit Liste „Heute dran · 1“ und rechts dem Vorgang „Dachausbau Lindenhof“ (Nächster Schritt, Stand heute, Frage an Claude, Vereinbart, Offen, Zeitleiste als Chat).

### Was ein Tipp öffnet (am Rechner als Fenster in der Mitte)

- **Tipp auf eine Nachricht** – Genaues Datum und „Gehört nicht dazu“. ![Tipp auf eine Nachricht](design/b-nachricht.png)
  Der Vorgang abgedunkelt, eine Nachricht hervorgehoben, darunter das Fenster „Jonas Albrecht · iMessage / Sonntag, 20. Dezember 2026, 16:15“ mit „Gehört nicht dazu“.
- **„10 Belege“** – Je Nachricht Claudes Zusammenfassung in einem Satz. ![Worauf sich der Stand stützt](design/a-belege.png)
  Unteres Blatt „Worauf sich der Stand stützt“ („10 Nachrichten · Claude hat den Stand heute um 11:43 daraus geschrieben.“) mit fünf Belegen (Dienst-Zeichen, Absender, Zeit, ✦-Satz, Link „Original“) und „5 ältere zeigen“.
- **„Original“** – Im selben Blatt, mit Rückweg. ![Original](design/a-original.png)
  Blatt „Original“ mit Rückweg „‹ Belege“: Absender, Dienst, Zeit, Originaltext im grauen Kasten, „✦ Claude fasst zusammen: …“ und Knopf „In der Unterhaltung öffnen“.
- **⋯ am Stand** – Ändern, Stimmt nicht, Frühere Fassungen. ![Mehr-Menü](design/a-mehr.png)
  Menü am Stand: „Ändern“, „✦ Stimmt nicht · zurück zu Fassung 6“, „Frühere Fassungen (6)“.
- **„10 Belege“ am Rechner** ![Belege am Rechner](design/a-rechner-belege.png)
  Dasselbe Blatt als Fenster in der Mitte über der abgedunkelten Rechner-Ansicht.

### Zum Vergleich: der Vorgang in der App vor dem Umbau (gilt nicht)

Diese beiden Bilder zeigen den überholten Stand (Stand in Spalten, viele „Beleg“-Links, Liste „Fassungen dieser Akte“, große Frage-Karte, eigener „Gehört nicht dazu“-Knopf je Nachricht). Sie sind nur der Vergleich, kein Vorbild.

- Handy: ![Vorgang vor dem Umbau, Handy](design/heute-handy.png)
- Rechner: ![Vorgang vor dem Umbau, Rechner](design/heute-rechner.png)

## Regeln

### Eine Karte für alles

- Liste, Unterhaltung und Vorgang nutzen dieselbe Karte: links das Dienst-Zeichen, darunter das Zeichen des Bereichs, daneben Name und Datum, darunter der Text.
- Das Neueste steht überall oben.

### Chat (Unterhaltung und Vorgang)

- Andere links in Weiß, du rechts in Grün.
- In der Karte steht der Originaltext, ohne ✦.
- Datum und Uhrzeit stehen in der Kopfzeile.
- Das Dienst-Zeichen steht an jeder Nachricht, denn ein Vorgang kann über mehrere Dienste laufen.
- Ein Tipp auf eine Nachricht zeigt das genaue Datum. Steht sie in einem Vorgang, kommen in Unterhaltung und Vorgang „Gehört nicht dazu“ und „Ab hier gehört nichts mehr dazu“ dazu (#616); „Ab hier“ fehlt, wenn danach nichts im Vorgang bliebe.
- Nach dem Trennen steht an der Trennstelle kurz eine Linie „Ab hier nicht mehr in „…““ bzw. „Nicht mehr in „…““ mit „Rückgängig“; nach der Zeit des Rückgängig-Hinweises blendet sie aus, eine bleibende Trennlinie gibt es nicht (#616). Im Vorgang sind die getrennten Nachrichten bis dahin blass und blenden mit der Linie aus; in der Unterhaltung bleiben alle Nachrichten stehen, nur die Marke „Vorgang“ oben fällt weg.
- Ältere Nachrichten sind unten mit „N ältere zeigen“ erreichbar; die Zahl der Nachrichten steht im Kopf („Unterhaltung · N Nachrichten“, „Zeitleiste · N Nachrichten“).

### Inbox-Liste

- **Die Inbox zeigt nur persönliche Unterhaltungen** (Entscheidung des Betreibers 30.12.2026, #704, #716). Kein Band „Meldung braucht dich“, keine Sammelzeile „Rundschreiben und Werbung“; was nach den festen Regeln oder nach Claude Rundschreiben oder Meldung ist, steht nicht in der Liste und zählt nicht an „Inbox“. Es bleibt über die Suche und beim Absender erreichbar. **Ausnahme LinkedIn (#749):** Eine Direktnachricht dort kommt von einer einzelnen Person. Hält Claude sie für Rundschreiben oder Meldung, bleibt sie in der Inbox, ruhig unter „Zur Kenntnis“ und ohne „Braucht dich“; „Aus Inbox entfernen“ und gelernte Regeln nehmen sie heraus. „Zur Kenntnis“ bleibt für Persönliches. Unten stehen unter „Gesammelt“ nur „Erledigt“ und „Später“.
- Zwei Zeilen Text je Karte.
- Höchstens ein Hinweis im Titel, der wichtigste zuerst: Fehler, Braucht dich, Frist, Termin, Vorgang, Entwurf liegt bereit.
- Der Vorgang ist ein Link und führt in den Vorgang.
- Ausnahme: Gehört ein Eintrag zu einem Vorgang und braucht dich, steht der Vorgang im Titel und das orange Ausrufezeichen unter dem Dienst-Zeichen.
- Neues hat einen grünen Punkt am Datum. Er ist die Lesemarke der Unterhaltung (#591, 29.12.2026): Er steht, solange seit dem letzten Öffnen eine neue eingehende Nachricht da ist, verschwindet beim Öffnen und kommt mit der nächsten neuen Nachricht wieder; hast du in der Unterhaltung zuletzt selbst geschrieben, auch am Handy, steht kein Punkt, bis wieder jemand schreibt (automatisch Verschicktes zählt nicht; umfasst die Zeile mehrere Unterhaltungen einer Person, zählt jede für sich; #782, 02.01.2027); die Marke gilt auf allen Geräten, liegt nur im Dienst und markiert an der Quelle nichts als gelesen. Er bedeutet nicht mehr „neu und persönlich“, das zeigt nur noch der Bereich. Dieselbe Zahl steht an „Inbox“ in der Navigation (Unterhaltungen mit Ungesehenem, alle gezählt, nicht nur die gezeigten; #591, 29.12.2026).
- Nur im geöffneten Eintrag: Konto, „Stimmt nicht“ und alle weiteren Hinweise.
- **Beim Wischen steht hinter der Karte, was passiert** (#783, 02.01.2027): nach rechts Haken und „Erledigt“ auf Grün, nach links Uhr und „Später“ auf Grau; unter der Schwelle (80 px) blass, ab der Schwelle kräftig. Ohne Wischen ist nichts zu sehen; Wirkung der Gesten und „Rückgängig“ bleiben.

### Woher ein Text kommt

- ✦ grün: von Claude geschrieben oder eingeschätzt.
- ✦ grau: Claude hat noch nicht gelesen, bis dahin steht der Anfang der Nachricht da.
- ⚙︎ Zahnrad: feste Regel, Claude schaut nicht hin.
- Kein Zeichen: Original oder von dir gesetzt.

### Wichtig

- Grüne Kante links, ohne Wort.
- Von dir markiert: nur die Kante.
- Von Claude eingeschätzt: Kante und ✦ vor dem Namen.

### Namen

- Wen du duzt, steht mit Vornamen da. Wen du siezt oder noch nie angeschrieben hast, mit vollem Namen.
- Du oder Sie erkennt die Inbox aus deinen eigenen Nachrichten. Ohne eigenes Zeichen gilt in Gruppen, in denen du schreibst, Du.
- Was du bei der Person unter „Du oder Sie“ einstellst, geht immer vor.
- Gleicher Vorname in einer Ansicht: „Ida S.“ und „Ida B.“. Titel wie „Dr.“ fallen beim Vornamen weg.
- In Contacts bleibt der volle Name.
- Eigene Karten tragen den Namen „Du“.

### Vorgang

- „Stand“, „Am Zug“ und „Nächster Schritt“ stehen als grüne Überschrift über dem Text, nicht in einer eigenen Spalte.
- Unter dem Stand eine leise Zeile: Claude, Uhrzeit, Zahl der Belege, ⋯.
- Bei „Vereinbart“ und „Offen“ steht „1 Beleg“ oder „2 Belege“. Keine Fußnoten im Text.
- Von Claude beendete Punkte stehen unter der Liste hinter einer Zeile „1 erledigt“; aufgeklappt mit Nachricht, „1 Beleg“ und „Wieder öffnen“ (02.01.2027, #462, Variante B).
- „Ändern“, „Stimmt nicht“ und frühere Fassungen liegen hinter ⋯.
- Die Frage an Claude ist eine Zeile; seit #681 (30.12.2026) ist es das eine Feld „Sag oder frag Claude etwas …“ für Fragen und Hinweise, mit Verlauf und Vorschlagskarte darunter wie an Person und Firma.
- Teile, die es neben dem Design gibt: „Unterlagen“ und „Termine“ bleiben eigene Abschnitte unter „Offen“, jeweils nur, wenn es welche gibt; „Angelegt …“ steht im ⋯-Menü oben im Vorgang.
- **Zustand (#644):** Unter dem Namen steht immer eine Leiste aus vier Zeichen mit kurzem Wort: „Du“ (Ausrufezeichen im Kreis), „Andere“ (Sanduhr), „Ruht“ („zz“), „Erledigt“ (Haken). Gewählt: Du orange, Andere und Erledigt grün, Ruht grau. Darunter der Satz, seit wann oder bis wann er gilt. Bild: `docs/artifacts/644-zustand/a-handy.png`.
- Ein Tipp auf Du, Andere oder Erledigt gilt sofort. Ein Tipp auf „Ruht“ öffnet immer erst die Auswahl „Ruhen lassen bis …“ (Morgen, Nächste Woche, In einem Monat, Tag wählen …), einheitlich mit „Später“ in der Inbox; bis zur Wahl bleibt der alte Zustand.
- Danach steht unten eine einzeilige Zeile mit dem neuen Zustand und „Rückgängig“, das den vorigen Zustand samt Datum, Grund und Belegen wiederherstellt.
- „Zustand ändern“ und „Ruhen lassen bis …“ unter „Nächster Schritt“ entfallen. Die Liste der Vorgänge bleibt ohne Leiste.

### Unterhaltung

- Kopf: ‹ Inbox, Name, ⋯, darunter „Braucht dich“ und der Vorgang-Link.
- Karte „✦ Stand heute“ mit Stand und Am Zug; Knöpfe Erledigt, Später und ⋯. „Ich warte auf Antwort“ steht im ⋯ dieser Karte (seltener Handgriff), ebenso „✦ Einschätzung von Claude stimmt nicht“ (nimmt den Stand von Claude samt „Warum“ zurück; Entscheidung des Betreibers 30.12.2026, #715).
- Erledigt und Später hat jeder geöffnete Eintrag, auch Gruppen und Mails mit mehreren Beteiligten; Wichtig und Persönlich gelten einem Absender und stehen nur bei einem Gegenüber im ⋯ (#715, 30.12.2026). „Aus Inbox entfernen“ steht offen, wo nichts schützt (#736, siehe unten).
- E-Mails zeigen den Betreff fett als erste Zeile des Textes, nur bei E-Mails.

### Aus Inbox entfernen (#717, 30.12.2026)

- Der Handgriff heißt überall „Aus Inbox entfernen“, nie „Nicht persönlich“ (Vorgabe des Betreibers).
- Ein Tipp genügt, ohne Rückfrage: Die Unterhaltung geht aus der Inbox, und der Filter für das Gegenüber gilt sofort; Neues von dort kommt nicht mehr in die App. Der Hinweis unten sagt das und hat „Rückgängig“; später nimmt „Zurücknehmen“ unter „Gelernt“ den Filter weg.
- Wo der Knopf steht (#736, 30.12.2026): offen neben „Erledigt“ und „Später“, wenn nichts die Unterhaltung schützt (kein bestätigter Kontakt, nicht angeschrieben, nicht als persönlich festgelegt, höchstens ein fremder Beteiligter); sonst hinter ⋯, damit bei echten Gesprächen niemand danebentippt. Am Handy darf er in eine zweite Reihe rutschen. Er ist auch ohne fremdes Gegenüber da; Gruppen haben ihn nicht.
- Ohne fremdes Gegenüber (eigene Mail) entsteht kein Filter, der Tipp entfernt diese Unterhaltung. Berichte eigener Geräte lehnt schon der Eingang ab; was trotzdem hereinkommt (fremde Antwortadresse wie beim Kontaktformular, verborgene Empfänger), ist mit Absicht geschützt, und eine Betreff-Regel dort würde echte Anfragen aussperren.
- Kein Filter (der Handgriff gilt dann nur für diese Unterhaltung, der Hinweis sagt dann nur „Aus Inbox entfernt · Name“): bei Gruppen, mehreren Absendern, bestätigtem Kontakt, als persönlich Festgelegtem wo du je geantwortet hast und wen du schon angeschrieben hast. Schreibst du dem Gegenüber später, ruht der Filter.
- Besteht die Unterhaltung nur aus eigenen Mails ohne Antwort (etwa eine Weiterleitung an einen Buchhaltungsdienst), gilt der Filter der Empfängeradresse, auch für künftige eigene Weiterleitungen nur dorthin. Andere eigene Mails an die Adresse und Antworten auf abgelehnte Weiterleitungen kommen weiter an; ohne Weiterleitungs-Betreff (Fwd:, WG:) entsteht kein solcher Filter, wenn an die Adresse schon anderes ging.

### Inbox: Filter

- Die Filter (Dienste, Zeitraum, Reihenfolge) liegen hinter dem Filter-Knopf oben rechts; die Filterzeile über der Liste entfällt.
- Kopf am Handy (#622): Titel, Filter-Knopf und Einstellungs-Knopf auf einer Linie, beide Knöpfe 44 px, gleiche Gestalt (Glas, Rand, Schatten), Filter-Knopf links neben dem Einstellungs-Knopf.
- Kopf der Unterseiten und Karten am Handy (#632): der Einstellungs-Knopf sitzt auf der Mittellinie von „‹ Inbox“; ⋯ im Kopf ist ebenso ein runder 44-px-Glasknopf; in Karten stehen Zeichen, Name und Datum auf einer Linie (Name antippbar über eine unsichtbare 44-px-Fläche).

### Karte „Heute dran“ (#576)

- Oben in der Inbox steht „Heute dran · N“, laufend aktuell berechnet (nicht einmal am Morgen erzeugt), mit höchstens drei Zeilen; die Zahl im Kopf nennt alle.
- Reihenfolge: überfällig oder Frist heute, Zusage heute, nächster Termin heute.
- Je Zeile Titel, darunter die Herkunft, rechts die Marke („überfällig“, „bis heute“, „zugesagt“ oder die Uhrzeit) und ein Pfeil zum Beleg.
- An vollen Tagen darunter „N weitere zeigen“ (Variante A, Entscheidung 28.12.2026): ein Tipp klappt die Karte auf alle Zeilen auf, „Weniger zeigen“ klappt sie zu. Das folgt dem Muster „3 ältere zeigen“; eine eigene Seite entfällt.
- Ohne Anlass gibt es keine Karte. Aufbau, Rand, Farben und Marken wie in der Vorgangsliste.
- Es entfallen: die zwei Sätze vom Morgen, die Seite „Ganzer Überblick“ und der Verweis „Zu den Vorgängen“ auf der Karte. Die Mitteilung am Morgen (#523) kommt nur, wenn etwas ansteht.

### Zeichen je Bereich

| Zeichen | Name | Beschreibung |
|---|---|---|
| Ausrufezeichen im Kreis, orange | **Braucht dich** | Ausrufezeichen. Steht als Wort im Titel, wenn dort kein Vorgang steht. |
| Pfeil zurück, grün | **Antwort** | Pfeil zurück |
| i im Kreis, grau | **Zur Kenntnis** | i im Kreis |
| Punkt, grün | **Neu** | Punkt am Datum (Lesemarke je Unterhaltung, #591) |
| „zz“, grau | **Später** | „zz“ wie Schlummern |
| Wecker, grün | **Wieder da** | Wecker |
| Beleg-Bon, grau | **Meldung** | Beleg |
| Zeitung, grau | **Rundschreiben** | Zeitung |
| Prozentzeichen, grau | **Werbung** | Prozentzeichen |

### Zeichen je Dienst

| Farbe | Symbol | Dienst |
|---|---|---|
| Grün `#1E9E45` | weiße Sprechblase | **iMessage** |
| Dunkeltürkis `#0B7A6B` | weißes „W“ | **WhatsApp** |
| Blau `#3A5BD9` | weißes „S“ | **Signal** |
| Blau `#0A66C2` | weißes „in“ | **LinkedIn** |
| Rostbraun `#B4501E` | weißer Briefumschlag | **E-Mail** |

Je Dienst ein farbiges Quadrat mit Symbol.

### Was ein Tipp öffnet

- **Tipp auf eine Nachricht:** genaues Datum, an Nachrichten im Vorgang „Gehört nicht dazu“ und „Ab hier gehört nichts mehr dazu“ (#616).
- **„10 Belege“:** das Blatt „Worauf sich der Stand stützt“ mit Claudes Zusammenfassung je Nachricht in einem Satz und dem Link „Original“.
- **„Original“:** im selben Blatt, mit Rückweg „‹ Belege“ und dem Knopf „In der Unterhaltung öffnen“.
- **⋯ am Stand:** Ändern, „✦ Stimmt nicht · zurück zu Fassung N“, „Frühere Fassungen (N)“.
- Am Handy öffnet sich das als Blatt von unten, am Rechner als Fenster in der Mitte.

## Umbauschritte

Je Regel der Schritt, der sie baut, und ob er gebaut ist. Die Spalte „Gebaut“ trägt, wer einen Schritt abschließt, nach, und zwar erst nach Abgleich mit den Regeln oben (nicht schon, weil das Ticket geschlossen ist). Am 30.12.2026 je Zeile gegen Code und Tests abgeglichen (#715); die Handlungsregeln des geöffneten Eintrags prüft seitdem ein Test für jede Art (Einzelunterhaltung, Gruppe, Mail, „Zur Kenntnis“, mit und ohne Vorgang, mit „Warum“).

| Schritt | Ticket | Regeln | Gebaut |
|---|---|---|---|
| 1 Zeichen | #548 | Zeichen je Dienst, Zeichen je Bereich als gemeinsamer Baustein | ja |
| 2 Eine Karte | #569 | Eine Karte für alles (Zeichen links, Name und Datum im Kopf, Text); Neuestes oben folgt mit #527, übrige Bereichszeichen der Liste mit #550 | ja (beides nachgezogen, abgeglichen 30.12.2026) |
| 3 Inbox-Liste | #550 | Inbox-Liste (zwei Zeilen, ein Hinweis im Titel, Vorgang als Link, Ausnahme orange !, grüner Punkt, Konto/„Stimmt nicht“ nur im Eintrag), Woher ein Text kommt (✦ grau, ⚙︎) | ja (29.12.2026, abgeglichen 30.12.2026) |
| 4 Wichtig | #570 | Wichtig (nur Kante; von Claude Kante und ✦ vor dem Namen) | ja |
| 5 Unterhaltung | #527 | Unterhaltung (Kopf, „Stand heute“, N Nachrichten, Neuestes oben, „N ältere zeigen“, Tipp zeigt Datum), Betreff fett, „Ich warte auf Antwort“ im ⋯ | ja (29.12.2026); Erledigt und Später auch bei Gruppen und Mails mit mehreren Beteiligten sowie „✦ Stimmt nicht“ hinter ⋯ erst mit #715 (30.12.2026) |
| 6 Namen | #534 | Namen (Dienst und Konnektor mit PR #554, Anzeige in der Web-App mit #534) | ja |
| 7 Stand im Vorgang | #571 | Vorgang: grüne Überschriften, leise Zeile, ⋯-Menü; „Angelegt …“ im ⋯ | ja (29.12.2026) |
| 8 Blätter | #572 | „Worauf sich der Stand stützt“ und „Original“ (ohne ✦-Satz je Beleg, der folgt mit #597; im Original steht der Grund der Zuordnung, aus #574) | ja (29.12.2026) |
| 9 Vereinbart und Offen | #573 | „N Belege“ und ⋯ je Zeile; Abschnitte „Unterlagen“ und „Termine“ unter „Offen“ | ja (29.12.2026, abgeglichen 30.12.2026) |
| 10 Frage an Claude | #565 | Die Frage an Claude als eine Zeile | ja (29.12.2026; seit #681 das eine Feld für Fragen und Hinweise) |
| 11 Zeitleiste als Chat | #574 | Chat im Vorgang aus Originalnachrichten, „Zeitleiste · N Nachrichten“, „ältere zeigen“, Tipp mit „Gehört nicht dazu“ | ja (29.12.2026) |
| Filter | #584 (nach Schritt 3, #550) | Filter hinter dem Filter-Knopf | ja (29.12.2026, abgeglichen 30.12.2026) |
| Heute dran | #576 | Karte „Heute dran“ (PR #578) | ja (29.12.2026, abgeglichen 30.12.2026) |
| Zustand | #648 (Dienst), #649 (Oberfläche) | Leiste aus vier Zeichen, Auswahl bei „Ruht“, Rückgängig (#644) | ja (29.12.2026) |

Reihenfolge der Schritte: 1 → 2 → 3, 4, 5 → 6 → 7 → 8 → 9, 10 → 11. Höchstens zwei Schritte zugleich, weil alle dieselbe Datei der Web-App ändern.

Nicht Teil des Umbaus: die frühere Überblick-Karte oben in der Inbox (#564, durch „Heute dran“ ersetzt), #547 (dieselbe Person je Dienst in eigener Zeile; am 29.12.2026 entschieden: Frage „Dieselbe Person?“ mit Ja/Nein im geöffneten Eintrag, die Liste bleibt unverändert, siehe `docs/web-app.md`) und #462 (von Claude beendete Punkte unter „Offen“).

## Verhältnis zum Bedienkonzept

Das Bedienkonzept (`docs/pwa-standard.md`) gilt für alles, was dieses Dokument nicht ausdrücklich regelt. Berührungspunkte und Widersprüche:

- **BED-07 Fenster und Blätter:** deckt sich mit „Was ein Tipp öffnet“ (Handy Blatt von unten, Rechner Fenster in der Mitte, nie zwei Blätter übereinander). „Original“ ersetzt deshalb das Blatt „Worauf sich der Stand stützt“ im selben Blatt, statt ein zweites zu öffnen.
- **BED-13 Handlungen an einem Eintrag:** häufige Handlungen sichtbar, seltene hinter ⋯ – passt zu Erledigt/Später sichtbar und Ändern, „Stimmt nicht“, Frühere Fassungen hinter ⋯. „Stimmt nicht“ trägt überall das Zeichen ✦, weil es Claudes Text oder Einschätzung bewertet (Vorgabe des Betreibers, 30.12.2026, #715).
- **BED-14 Einzelheiten:** Handy eigene Ansicht mit „Zurück“, Rechner neben der Liste – passt zu Liste, Unterhaltung und Vorgang.
- **BED-10 Navigation:** die Leiste unten (Inbox, Vorgänge, Meets, Contacts, Suche) und am Rechner die Seitenleiste mit Setup gelten wie dort beschrieben.
- **Widerspruch BED-11 (Suche und Filter):** BED-11 stellt Filter „als Feld über der Liste“; dieses Dokument legt die Filter hinter einen Filter-Knopf oben rechts. Es gilt dieses Dokument (Entscheidung des Betreibers vom 28.12.2026 im Gesamtkonzept #566); die Suche über alles bleibt ein eigener Bereich nach BED-11. Die Abweichung ist hier als bewusste Ausnahme festgehalten (Grund: die Liste bleibt ruhiger; Beleg #566, seit 2026-12-28) und an henemm-infra#1022 gemeldet. In `docs/pwa-standard.json` steht sie nicht, weil dort nur `PWA-`-Kennungen möglich sind. Die Kopie `docs/pwa-standard.md` bleibt unverändert.
- **BED-08 Kopfzeile:** „Suche, Filter und Ansichtswahl stehen bei der Liste“ – der Filter-Knopf sitzt oben rechts an der Liste und bleibt damit im Sinne von BED-08.

## Änderungsverzeichnis

| Datum | Ticket | Änderung |
|---|---|---|
| 2027-01-02 | #330 | Termine (Meets und Terminseite): Ist ein Teilnehmer laut automatischer Antwort am Tag des Termins abwesend, steht am Termin ein gelbes Feld „✦ Hinweis von Claude: … ist bis … abwesend, laut automatischer Antwort vom …“ mit Link „Beleg“; ohne Datum oder bei unsicherer Person kein Feld. |
| 2027-01-02 | #783 | Beim Wischen in der Inbox-Liste zeigt die Fläche hinter der Karte die Handlung: rechts Haken und „Erledigt“ auf Grün, links Uhr und „Später“ auf Grau, unter der Schwelle blass, ab der Schwelle kräftig |
| 2027-01-02 | #782 | Kein grüner Punkt, wenn du in der Unterhaltung zuletzt geschrieben hast (Auftrag des Betreibers für Gruppen; für alle Unterhaltungen nach Entscheidung des Leitstands); die Zahl an „Inbox“ folgt |
| 2027-01-01 | #770 | „Wer ist das?“ steht auch auf der Seite eines LinkedIn-Kontakts unter den Knöpfen, mit denselben Texten und Knöpfen wie an der Person (Entwurf A) |
| 2027-01-01 | #770 | „In Contacts aufnehmen“ ist der Hauptknopf auf der Seite eines LinkedIn-Kontakts, rechts neben „Auf LinkedIn ansehen“; danach die neue Person mit „Rückgängig“ unten (Entwurf A) |
| 2027-01-01 | #763, #770 | LinkedIn-Kontakte ohne Nachricht erscheinen in der Suche in einem eigenen Bereich und haben eine eigene Seite mit „Auf LinkedIn ansehen“ (Wahl des Betreibers: Entwurf A, Bilder unter `docs/artifacts/763-linkedin/`) |
| 2026-12-30 | #741 | Doppelte Firmen: Claude schlägt „Zusammenlegen mit“ in der vorhandenen Vorschlagskarte der Firmenseite vor, mit Name und Adressen der anderen; „Übernehmen“ und „Rückgängig“ wie sonst, kein eigener Knopf auf der Seite |
| 2026-12-28 | #566, #527, #534 | Gültiges Design festgelegt (Regeln und Bilder); Zusatzentscheidungen: Filter hinter Filter-Knopf, „Unterlagen“ und „Termine“ unter „Offen“, „Angelegt …“ im ⋯, „Ich warte auf Antwort“ im ⋯ von „Stand heute“, E-Mail-Betreff fett |
| 2026-12-28 | #576 | Karte „Heute dran“, Variante A („N weitere zeigen“), ersetzt die Überblick-Karte vom Morgen |
| 2026-12-28 | #580 | Zusammenführung in dieses Dokument; BED-11 als Ausnahme festgehalten |
| 2026-12-29 | #616 | „Ab hier gehört nichts mehr dazu“ neben „Gehört nicht dazu“, auch in der Unterhaltung; danach kurz eine Linie an der Trennstelle mit „Rückgängig“, die ausblendet (Wahl des Betreibers: Variante „Neu“ mit seiner Ergänzung, keine bleibende Trennlinie) |
| 2026-12-30 | #740 | Der Menüpunkt „People“ heißt „Contacts“ (Leiste, Seitenleiste, Seitentitel, Rückweg), auf Deutsch und Englisch; der Umschalter „Personen“/„Firmen“ bleibt. Die Bilder unter `docs/design/` zeigen noch den alten Namen |
| 2026-12-31 | #746 | Firmenseite: Ansprechpartner sind kompakte Zeilen (Name fett, darunter die Rolle grau als Text), Name und Adressen ebenfalls Text. Ändern und „Entfernen“ hinter ⋯; das Eingabefeld erscheint nur beim Ändern an dieser Zeile (BED-13) |
| 2026-12-31 | #747 | Namen von Ansprechpartnern: Claude schlägt sie in der vorhandenen Vorschlagskarte der Firmenseite vor, je Person „Ansprechpartner umbenennen“ mit „alt → neu“; „Übernehmen“ und „Rückgängig“ wie sonst, kein neues Element |
| 2026-12-30 | #736 | „Aus Inbox entfernen“ steht offen, wo nichts schützt, auch ohne fremdes Gegenüber (dort ohne Filter) |
| 2026-12-30 | #717 | „Nicht persönlich“ heißt „Aus Inbox entfernen“ und legt mit einem Tipp den Filter an; der zweite Knopf „Immer für diesen Absender“ entfällt |
| 2026-12-29 | #644 | Zustand eines Vorgangs als Leiste aus vier Zeichen mit Wort, immer sichtbar; „Ruht“ öffnet immer erst die Auswahl (Wahl des Betreibers: Entwurf A, Weg 2; verworfen: nur Zeichen, Umschalter, „Ruht“ sofort bis Montag) |
| 2026-12-30 | #716 | Inbox zeigt nur Persönliches: Band „Meldung braucht dich“ und Sammelzeile „Rundschreiben und Werbung“ entfallen, die Zahl an „Inbox“ zählt nur Persönliches |
| 2026-12-31 | #749 | Direktnachrichten auf LinkedIn bleiben in der Inbox, auch wenn Claude sie für Werbung oder eine Meldung hält: ruhig unter „Zur Kenntnis“, ohne „Braucht dich“ (Meldung des Betreibers) |
| 2026-12-31 | #754 | Eine Regel für „Braucht dich“: Marke, Gruppe, Liste der Wartenden, „Wartet auf mich“, Firmen und Vorgänge zählen dasselbe wie die Marke; in der Inbox bleibt alles sichtbar |
| 2026-12-31 | #754 | Die Frage-Regel ohne Bewertung von Claude verfällt wie „wartet auf dich“ nach `offen_tage`; ältere Unterhaltungen bleiben ohne die Marke in der Inbox (Entscheidung des Leitstands als übliche Praxis, umkehrbar) |
