# Entscheidungen des Betreibers

## Entschieden (23.12.2026)

| Nr. | Frage | Entscheidung |
|---|---|---|
| – | Repo | `unified-inbox`, öffentlich (seit 24.12.2026) |
| – | Umfang | erst nur lesen, Antworten als spätere Ausbaustufe |
| 1 | Claude auch vom Handy? | Ja. Konnektor im offenen Internet, lesen und einordnen |
| 1b | Web-App im Internet? | Ja, mit Passkey-Anmeldung |
| 2 | Welche Kalender? | Ein privater (iCloud) und ein dienstlicher (Google); alle Termine werden verknüpft |
| 3 | Welcher Mac für iMessage? | der iMac |
| 4 | Postfächer und Rückblick | alle Postfächer, 24 Monate |
| 5 | Eigener Server? | Nein, bleibt auf dem vorhandenen Server |
| 6 | LinkedIn | **Neu am 23.12.2026:** Abgleich und Recherche sind wahrscheinlich die wichtigste Funktion. Gewünscht: „Wen kenne ich schon?“ und „Wer ist diese Person?“. Zuerst über die amtliche Datenschnittstelle von LinkedIn (#25), vor Signal und WhatsApp. Beeper für LinkedIn ist zurückgestellt (vorher: voll über Beeper) |
| 6a | LinkedIn: wie Treffer erscheinen | Sofort bei der Person, als „vermutet“ gekennzeichnet; ein Tipp bestätigt. LinkedIn-Nachrichten kommen erst nach der Bestätigung dazu. Nicht gewählt: erst nach Bestätigung in einer Liste |
| 6b | LinkedIn: wann nachgeschlagen wird | Nur wenn der Betreiber tippt; Suchwörter (Name und Firma) vorher sichtbar und änderbar. Nicht gewählt: von selbst vor Terminen |
| 7 | Gruppen-Chats | nur ausgewählte Gruppen werden eingelesen |
| 8 | Ohne Netz auf dem Handy | die letzten 30 Tage |
| 9 | Löschen an der Quelle | wird nicht nachvollzogen |
| 10 | Ausnahmen für Claude | je Konto und je Person |
| 11 | Gruppe wieder abwählen | Es kommt sofort nichts Neues mehr; die gespeicherten Nachrichten der Gruppe werden nach 30 Tagen gelöscht. Bis dahin lässt sich die Abwahl zurücknehmen. (Vom Tech Lead entschieden, siehe unten.) |

Begründungen, Abweichungen von der Empfehlung und Folgen: [`adr/0002-zugang-im-internet.md`](adr/0002-zugang-im-internet.md).

## Vom Tech Lead entschieden

Der Betreiber hat am 23.12.2026 festgelegt: Fragen, die er nicht beurteilen kann oder will, entscheidet Claude als Tech Lead nach bewährter Praxis. Solche Entscheidungen stehen hier mit Begründung; der Betreiber kann jede davon jederzeit ändern.

### Was trotz Einstufung in der Inbox bleibt (#716)

- **Entscheidung (Tech Lead, 30.12.2026):** Die Inbox zeigt nur Persönliches (Betreiber, #704). Eine Unterhaltung, in der der Betreiber selbst geschrieben hat oder an der ein bestätigter Kontakt beteiligt ist, bleibt auch dann, wenn Claude oder eine feste Regel sie als Rundschreiben oder Meldung einstuft; ebenso „Doch persönlich“, „Wichtig“ und ein fälliges „Später“. „Nicht persönlich“ (auch die gelernte Regel für den Absender) nimmt sie trotzdem heraus; eine Betreff- oder Domain-Regel nimmt ein beantwortetes älteres Gespräch desselben Verlaufs nicht mit. Mail nur an sich selbst zählt nicht als „selbst geschrieben“.
- **Warum:** Derselbe Schutz wie beim Eingang (#704); ohne Sammelzeile würde ein Irrtum der Einstufung sonst still ein Gespräch verstecken.
- **Umkehrbar:** Ja; nur `Speicher._inbox_bleibt` (ohne Netz liefert der Dienst das Ergebnis je Zeile mit).

### Ein Claude-Feld auf der Vorgangsseite (#681)

Entschieden am 30.12.2026 (Leitstand als Tech Lead): Die Vorgangsseite bekommt genau ein Feld für Claude, „Sag oder frag Claude etwas …“, an der Stelle der bisherigen Frage „Frag Claude zu diesem Vorgang …“ (#425); Antwort und Vorschlagskarte (Übernehmen, Verwerfen, Rückgängig, Verlauf) stehen darunter wie an der Person (Entwurf A; verworfen: Entwurf B mit einem zweiten Feld „Hinweis an Claude …“ oben).

Grund: Der Wunsch des Betreibers in #673 ist genau ein Eingabeweg für Claude je Seite („wenn ich irgendwo etwas für Claude eingebe … kleiner Chat“); zwei ✦-Felder widersprächen dem.

Auflage: Die Frage wird nicht schlechter. Eine feste Regel (`regeln.ist_frage`: Fragezeichen am Ende oder ein Fragewort am Anfang) leitet Fragen auf den bisherigen Frage-Lauf; die Antwort kommt wie bisher mit anklickbaren Belegen. Alles andere ist ein Hinweis an Claude mit Vorschlägen zum Vorgang (Zustand, Stand heute, Name). Zusammenlegen schlägt Claude dort nicht vor, weil es sich nicht rückgängig machen lässt.

### Bestätigungsseite bei Anmeldung aus Claude Code (#513)

Entschieden am 28.12.2026 (Leitstand als Tech Lead): Meldet sich ein Programm mit einem Rückweg über den eigenen Rechner an (Claude Code), zeigt die Passkey-Bestätigungsseite statt Rückweg-Satz und Warnung der Claude-App diese zwei Sätze:

- Deutsch: „Danach geht es zurück zu einem Programm auf diesem Rechner, zum Beispiel Claude Code.“ und „Nur bestätigen, wenn du gerade selbst auf diesem Rechner Claude Code verbindest.“
- Englisch: “Afterwards you return to a program on this computer, such as Claude Code.” and “Only confirm if you are connecting Claude Code on this computer yourself right now.”

Grund: eine Sicherheitswarnung auf einer bestehenden Seite nach demselben Muster wie die heutige („Nur bestätigen, wenn du gerade selbst in der Claude-App verbindest.“), keine Gestaltungsfrage. Der Host `localhost` würde dem Betreiber nichts sagen; die Warnung nennt, was er gerade tun muss, damit ein untergeschobener Link auffällt. Vorbild: Frieda warnt auf ihrer Zustimmungsseite ebenso bei Loopback. Die Seite der Claude-App bleibt unverändert.

### Automatische Antworten: Erinnern, „abwesend“ ohne Datum, Reihenfolge (#282) – gegenstandslos

> **Gegenstandslos seit 26.12.2026, aufgegangen in #287.** #282 ist verworfen; Antworten bewertet Claude (`docs/specs/feature/claude-beim-eingang.md`). Wann erinnert wird und wie lange „abwesend“ gilt, schlägt Claude dort je Fall aus der Nachricht vor. Die drei Punkte bleiben nur zum Nachlesen stehen.

Entschieden am 26.12.2026 vom Tech Lead (Leitstand); der Betreiber kann jede davon ändern. Gründe wie im Konzept (`docs/specs/feature/automatische-antworten.md`). Offen beim Betreiber bleibt nur die Wahl zwischen Entwurf A und B.

- **Erinnern zwei Werktage nach dem Rückkehrtag** (nicht am Rückkehrtag selbst): Wer zurückkommt, hat zuerst einen vollen Posteingang; zwei Werktage Puffer vermeiden, dass die Erinnerung in den Stapel fällt. Umkehrbar: die Frist ist eine Zahl.
- **„Abwesend“ ohne erkennbares Datum gilt 14 Tage oder bis die Person selbst schreibt**, was früher eintritt. Es wird kein Datum geraten; nach der Frist verschwindet der Hinweis von selbst.
- **„An Vertretung schreiben“ kommt erst nach Erkennen, Anzeige und Erinnern** (Bauschritt 7, nicht früher). Das Senden an eine andere Adresse als den Absender ist eine neue Fähigkeit und soll erst auf erprobter Erkennung aufbauen.

### Beeper: voller Zugang, feste Leseliste (#5)

Entschieden am 25.12.2026.

- **Entscheidung:** Die Probe misst mit dem vollen Zugang. Das Messprogramm darf nur Anfragen von einer festen Leseliste stellen; alles andere weist es ab, bevor etwas hinausgeht. Tests belegen, dass Senden und Gelesen-Markieren nie hinausgehen.
- **Warum:** Beeper Server ohne Bildschirm gibt keinen Zugang aus, der nur lesen darf ([Beeper](https://developers.beeper.com/desktop-api/auth), [Meldung bei Beeper](https://github.com/beeper/cli/issues/84)). Der Schutz liegt damit bei unserem Programm statt bei Beeper.
- **Nicht gewählt:** warten, bis Beeper das nachliefert (Termin unbekannt, WhatsApp trennt die Kopplung nach 30 Tagen ohne Verbindung); Beeper auf dem Mac (neue Kopplung nötig, der iMac müsste immer laufen).
- **Vor jedem Dauerbetrieb** prüft eine unabhängige Sitzung den Zugang erneut (#108). Gibt Beeper bis dahin einen reinen Lese-Zugang aus, wird dieser genommen.

### LinkedIn über Beeper nur als Ergänzung (#8)

- **Entscheidung (02.01.2027):** Beeper ergänzt das LinkedIn-Konto der amtlichen Schnittstelle um frühere Nachrichten, statt ein eigenes Konto zu werden. Im Zweifel wartet eine Nachricht auf den amtlichen Weg.
- **Warum:** Beide Wege nennen Unterhaltungen und Personen verschieden; zwei Konten hätten jede Unterhaltung und Person doppelt.
- **Nicht gewählt:** eigenes Konto „LinkedIn (Beeper)“. Das käme wieder in Frage, wenn die amtliche Schnittstelle wegfällt.

### Beeper-Wächter im Dauerbetrieb: Stille melden, Warnzeichen anhalten (#355)

Entschieden am 27.12.2026 vom Tech Lead; der Betreiber kann es ändern.

- **Entscheidung:** Stille eines Netzes über seiner Schwelle (WhatsApp 36 Stunden, Signal 7 Tage) wird nur gemeldet. Angehalten wird bei den Warnzeichen der Probe (Neu-Verbinden verlangt, Sperrtext, Netz verschwunden, Abmeldung bei Stille) und dann der ganze Beeper Server.
- **Warum:** Stille gefährdet das Konto nicht, Anhalten würde beide Netze stilllegen, und Signal hat so wenig Verkehr, dass eine kurze Stille normal ist.
- **Alternative:** Stille ebenfalls zum Anhalten machen (strenger, mehr Fehlalarme). Dazu genügt, die Schwelle zu senken und im Wächter die Stille als Grund zu werten.

### Warnzeichen von LinkedIn trennen nur LinkedIn (#8)

Entschieden am 02.01.2027 vom Tech Lead; der Betreiber kann es ändern.

- **Entscheidung:** Ein Warnzeichen, das sicher nur LinkedIn betrifft, meldet allein LinkedIn bei Beeper ab. Nur wenn das nicht nachweislich gelingt, wird der ganze Beeper Server angehalten.
- **Warum:** LinkedIn meldet fremde Programme häufiger ab; WhatsApp und Signal sollen daran nicht hängen. Das Abmelden ist die einzige Anfrage des Wächters, die etwas verändert; sie betrifft nur die eigene Anmeldung, keine Nachrichten bei LinkedIn.
- **Nicht gewählt:** ein zweiter Beeper Server nur für LinkedIn (rund 430 MB mehr Speicher, doppelte Pflege). Er käme in Frage, wenn sich LinkedIn am echten Konto nicht einzeln trennen lässt.

### Heute: Abhaken und leerer Zustand (#91)

Entschieden am 25.12.2026.

- **Abhaken nur bei Zusagen.** Auf Heute lassen sich nur Zusagen abhaken; „Wartet auf dich“ und „Du wartest“ erledigt der Betreiber in der Unterhaltung (Knöpfe aus #87). Der Betreiber kann das ändern.
- **Leerzeile.** Ist auf Heute nichts offen (weder Wartendes, „Du wartest“, Zusagen noch Termine), steht „Gerade ist nichts offen.“ / „Nothing is open right now.“ Der Betreiber kann den Text ändern.

### Konnektor: wie lange das Leseprotokoll bleibt

- **Entscheidung (23.12.2026):** Das Leseprotokoll des Konnektors wird 90 Tage aufbewahrt; danach löscht der Dienst die Einträge. Es enthält nur Nummern (Zugang, Werkzeug, gelieferte Unterhaltungen, Nachrichten, Personen, Termine), nie Nachrichtentext.
- **Warum:** Lang genug, um einen auffälligen Zugriff auch Wochen später nachzuvollziehen; kurz genug, um nicht dauerhaft ein zweites Abbild des Lesens anzulegen. Ohne Text ist das Protokoll selbst wenig vertraulich. Umkehrbar: Die Frist ist eine Zahl im Dienst.
- **Wo es gebaut wird:** Konnektor (Paket 5).

### Gruppe wieder abwählen

- **Entscheidung:** Wird eine Gruppe abgewählt, kommt sofort nichts Neues mehr hinzu, und Claude bekommt aus ihr nichts mehr. Die schon gespeicherten Nachrichten der Gruppe werden nach 30 Tagen endgültig gelöscht, samt den Einordnungen, die sich nur auf sie stützen. In diesen 30 Tagen lässt sich die Abwahl mit einem Tipp zurücknehmen.
- **Warum:** Der Betreiber hat sich gegen „einlesen und ausblenden“ und für „nur ausgewählte Gruppen“ entschieden; Nachrichten einer nicht gewollten Gruppe sollen also gar nicht hier liegen. Dauerhaft behalten widerspräche dem und dem Grundsatz, nur so viel zu speichern wie nötig. Die Frist schützt vor einem Fehltipp, denn was gelöscht ist, lässt sich nicht sicher neu abholen.
- **Wo es gebaut wird:** Web-App (Paket 4; Löschen nach 30 Tagen und Rücknahme seit #46) und Chat-Kanäle (Paket 7).

### Personen: was von selbst geschieht und was nur vorgeschlagen wird

Entschieden mit Paket 3 (Personen) am 23.12.2026.

- **Eine Person je Adresse oder Nummer, sonst nur Vorschläge.** Von selbst verbindet der Dienst nur, was nachweislich dasselbe ist: dieselbe Adresse, dieselbe Nummer (auch wenn sie bei Signal, WhatsApp und iMessage vorkommt). Alles andere (gleicher Name, Nummer in einer Mail-Signatur, fast gleiche Mailadresse, Vermutung von Claude) ist ein Vorschlag und ändert nichts, bis der Betreiber zustimmt. **Warum:** Eine falsche Zusammenführung zeigt Nachrichten bei der falschen Person; ein übersehener Vorschlag kostet nur einen Tipp.
- **„Nicht dieselbe Person“ gilt dauerhaft.** Verwirft der Betreiber einen Vorschlag oder trennt er zwei Personen wieder, schlägt der Dienst dieses Paar nicht mehr vor. **Warum:** Seine Entscheidung gilt und wird nicht von einer neuen Vermutung überschrieben.
- **Im Zweifel verborgen.** Führt man eine Person mit „Nicht für Claude“ mit einer anderen zusammen, trägt die gemeinsame Person das Kennzeichen. Schon ein offener Vorschlag, der eine Person mit einer ausgenommenen verbindet, verbirgt auch sie vor Claude, bis entschieden ist. Claude sieht eine Person außerdem nur, wenn es mindestens eine Unterhaltung mit ihr sehen darf, und von ihren Adressen nur die, die dort vorkommen. **Warum:** Grundsatz „im Zweifel wird nicht ausgeliefert“.
- **Nur der Betreiber pflegt Personen.** Claude kann Zusammenführungen vorschlagen (mit Beleg), aber weder Personen ändern noch Vorschläge entscheiden, Kennzeichen setzen oder Personen vergessen. Notizen von Claude zu einer Person kommen später als eigene, gekennzeichnete Einträge (Konnektor, Paket 5), nicht in die Notiz des Betreibers.
- **Fristen für „Offenes“** (Entscheidung des Betreibers vom 24.12.2026, #64; umgesetzt in #81). „Wartet auf dich“ gilt ab 24 Stunden ohne Antwort, „Du wartest“ erst ab 2 Tagen (48 Stunden); nach 90 Tagen gilt eine unbeantwortete Unterhaltung nicht mehr als offen, sondern als Geschichte (sonst stünde nach dem ersten Abruf jede unbeantwortete Mail der letzten zwei Jahre in der Liste). Alle drei Zeiten sind je Instanz einstellbar (`INBOX_ANTWORTFRIST_STUNDEN`, `INBOX_WARTEZEIT_STUNDEN`, `INBOX_OFFEN_TAGE`). „Du wartest“ erkennt der Dienst an einem Fragezeichen in der eigenen letzten Nachricht; Bitten ohne Fragezeichen kann der Betreiber selbst als wartend markieren (`POST /api/unterhaltungen/{id}/wartend`), auch das gilt erst nach der Wartezeit. „Wartet auf dich“ kann der Betreiber von Hand abhaken (`POST /api/unterhaltungen/{id}/erledigt`), bis die nächste eingehende Nachricht kommt. **Vom Tech Lead entschieden:** Beides schreibt nur der Betreiber (`wer="ich"`); Claude bekommt dafür kein Werkzeug im Konnektor, der Konnektor liest dieselben Listen mit denselben Regeln. Der Betreiber kann das ändern.
- **„Person vergessen“ merkt sich die Adresse, nicht die Person.** Nach dem Vergessen bleiben die Nachrichten ohne Kontakt, und aus derselben Adresse entsteht von selbst keine neue Person. Dafür bleibt an der Adresse der Vermerk „vergessen“ stehen (und der Name, den die Quelle an den Nachrichten nennt). **Warum:** Sonst wäre die Person mit der nächsten Nachricht wieder da.
- **Noch nicht gebaut: „Funkstille“.** Dafür fehlt die Angabe, nach wie langer Zeit sich das Programm melden soll und für wen; das fragt die Sitzung für die Seite „Heute“ (Paket 8).

### Konnektor: Titel je Werkzeug für die Claude-App (#517)

Entschieden vom Tech Lead am 28.12.2026, nach dem Entwurf im Issue (`docs/artifacts/517-werkzeug-titel/`). Jedes Werkzeug trägt einen kurzen Titel auf Deutsch und Englisch („Bewertung ablegen“ / „Save assessment“); die Claude-App zeigt ihn in Freigaben, der technische Name steht klein darunter. Dazu `serverInfo.title` „Unified Inbox“. Die Titel stehen im Textkatalog (`konnektor.titel.<Name>`), auch für die vier Werkzeuge der Frage zu einem Vorgang. **Warum:** Der Betreiber hat für #12 das Vorgehen seiner laufenden Konnektoren verlangt; BuHa und Paula setzen genau so einen `title` je Werkzeug, und die Wirkung zeigt schon das Lese-Kennzeichen (#480). **Verworfen:** Titel mit „(liest)“ / „(ändert)“ im Text; es zeigte die Wirkung doppelt und wäre länger. Der Betreiber kann das ändern.

### LinkedIn: wie der Abruf arbeitet

Entschieden mit Paket 13a (#39) am 23.12.2026.

- **Der ganze Bestand, einmal je Stunde; dazu seit 27.12.2026 (#11) die Änderungen (Changelog) für neue Nachrichten.** Der Bestand erneuert sich bei LinkedIn mit bis zu rund zwei Tagen Verzug (gemessen: 52 Stunden), die Änderungen führen eine Nachricht binnen Minuten. Aus den Änderungen kommen nur neue Textnachrichten in direkten Unterhaltungen, die der Bestand schon kennt: Die Unterhaltungskennung ist dort dieselbe (nach dem Vorsatz `urn:li:messagingThread:`), Zeit (auf die Sekunde) und Text stimmen überein, und die Richtung folgt aus „Absender = Besitzer“. Damit entsteht dieselbe Kennung wie später im Bestand, also keine Dublette. Gruppen, unbekannte Unterhaltungen und alles andere als reiner Text wartet auf den Bestand, der weiter alles Übrige und den Rückblick liefert. Fällt der Änderungsabruf aus (nicht Schlüssel oder Pause), genügt der Bestand.
- **Keine Marke am Konto, die Kennung ist ein Prüfwert.** LinkedIn nennt keine Kennung je Nachricht; sie wird aus Unterhaltung, Absender, Zeitpunkt und Text gerechnet. Als Absender zählt „ich“ oder „Gegenüber“, damit eine geänderte Profiladresse nichts verdoppelt; nur in Gruppen zählt das Profil oder, wo es fehlt, der Name. **Bekannte Grenzen:** Ändert in einer ausgewählten Gruppe jemand seine Profiladresse, kommen seine Nachrichten im Rückblick noch einmal. Dasselbe gilt dort für eine Nachricht ohne Absenderprofil, wenn später ein zweiter Mensch mit demselben Namen dazukommt. Nennt der Bestand in einem Gespräch zu zweit alte und neue Adresse nebeneinander, gilt es als Gruppe, und Neues daraus kommt nicht mehr herein. Wird ein Text an der Quelle nachträglich geändert, steht danach auch die neue Fassung als eigene Nachricht da; dadurch geht nichts verloren.
- **Kommt in ein Gespräch zu zweit später jemand dazu,** bleibt das schon Gespeicherte, und Neues daraus kommt nicht mehr herein. Zur Auswahl steht es bisher nicht. **Warum:** Aus Gruppen wird nur gespeichert, was ausgewählt ist.
- **Tragen zwei Profile den eigenen Namen gleich oft,** gilt das eigene Profil als nicht bestimmbar: Es werden nur Kontakte gespeichert, und das Konto ist gestört. **Warum:** Lieber keine Nachrichten als solche mit falscher Richtung.
- **Beteiligte ohne Profil:** Ein unbekannter Name zählt als weiteres Gegenüber, das Gespräch gilt dann als Gruppe; ebenso, wenn ein bekannter Name in einer Zeile öfter steht, als es Profile dazu gibt. Als Profil gelten nur Adressen der Form `linkedin.com/in/…`. Hat das einzige Gegenüber kein Profil, wird das Gespräch übergangen; im Protokoll steht nur die Zahl. **Warum:** Ohne Profil lässt sich niemand sicher zuordnen, und eine Gruppe soll nicht unbemerkt eingelesen werden. **Bekannte Grenze:** Heißt jemand ohne Profil genau wie ich oder das Gegenüber und steht nie mit ihm in derselben Zeile, ist er nicht zu unterscheiden.
- **Eigene Profiladresse gewechselt:** Nennt der Bestand danach alte und neue Adresse nebeneinander, gilt die seltenere als fremde Person, und Gespräche mit ihr erscheinen als Gruppe. Neues daraus kommt erst nach der Auswahl; war das Gespräch schon gespeichert, gar nicht.
- **Leeres Postfach oder nie etwas gesendet:** Das eigene Profil ist dann nicht bestimmbar, und das Konto steht auf „gestört“ (Grund `antwort`), obwohl der Abruf klappt. Die Kontakte sind trotzdem da.

### LinkedIn: Abgleich mit Personen

Entschieden mit Paket 13b (#36) am 23.12.2026.

- **Passt ein Name genau zu einem Kontakt und ähnlich zu einem anderen, gelten beide.** Beide stehen als „vermutet“ und mehrdeutig da, keiner wird bevorzugt (anders als eine erste Probe, die genaue Treffer vorzog). **Warum:** So steht es in der Spec, und es ist die vorsichtigere Variante: Der Betreiber sieht alle Kandidaten und entscheidet selbst; ein bevorzugter Treffer könnte den richtigen verdecken.
- **Ein „Nein“ gilt auch später.** Bekommt ein abgelehnter Kontakt danach eine eigene Person (etwa durch eine erste LinkedIn-Nachricht), wird er nicht wieder vermutet und nicht vorgeschlagen; ein „Ja“ bleibt jederzeit möglich. **Warum:** Seine Entscheidung gilt und wird nicht von einer neuen Vermutung überschrieben.
- **Eine zurückgenommene Zusammenführung gilt als „Nein“.** **Warum:** Wer sie zurücknimmt, hält sie für falsch; das gilt für jede Zusammenführung so (Paket 3).

### „Wer ist das?“: Personen mit „Nicht für Claude“

Entschieden mit Paket 14a (#37) am 23.12.2026.

- **Entscheidung:** Für eine Person mit „Nicht für Claude“ gibt es kein Nachschlagen im Internet. Es bleibt nur der LinkedIn-Suchverweis zum Selbstöffnen. Das gilt auch für Personen, die nach den Regeln der Ausnahmen „im Zweifel verborgen“ sind.
- **Warum:** Das Kennzeichen heißt, Claude bekommt nichts über diese Person. Das Nachschlagen läuft über eine Claude-Sitzung, also bekäme sie zumindest Name und Firma. Die vorsichtige Variante lässt sich jederzeit lockern, die andere nicht zurücknehmen.

### „Woher du sie kennst“ (#69)

- **Entscheidung (25.12.2026):** Claude schreibt den Anlass in der Morgen-Sitzung, nach dem Tagesüberblick, für höchstens 15 Personen je Lauf (zuerst die mit erstem Kontakt in den letzten 7 Tagen, dann nach letztem Kontakt). Ohne belegbaren Anlass lässt Claude die Person aus. Einen Sonderlauf für den ganzen Bestand gibt es nicht; der Bestand füllt sich so nach und nach. Der Abgleich mit LinkedIn (#10) gehört nicht dazu.
- **Warum:** Die Morgen-Sitzung läuft ohnehin täglich über das Abo, braucht keinen eigenen Zeitgeber und keine eigenen Zugänge; 15 je Lauf halten Dauer und Verbrauch klein. Der LinkedIn-Abgleich ist eine eigene Aufgabe mit eigenen Regeln. Umkehrbar: Zahl und Zeitpunkt lassen sich ändern, ohne Daten anzufassen.

### Kalender: Parallel-Termine im Google-Kalender (#76)

Der Betreiber hat Darstellung B, die Nutzung ohne Ausnahme für interne Termine und den Verzicht auf das verborgene Feld entschieden (26.12.2026, #76). **Vom Tech Lead entschieden:** (1) Ganztägige Termine bekommen keinen Parallel-Termin, weil ein „Beginn“ fehlt, an dem ein Block von 15 Minuten stehen könnte. (2) Vergangene Termine bleiben unberührt, ihr Parallel-Termin bleibt als Verlauf stehen (erst der Schalter „nein“ entfernt ihn); so geht beim Vorbeigehen eines Termins nichts verloren. (3) Einen eigenen Handgriff „Parallel-Termine entfernen“ im Setup gibt es nicht; der Schalter „nein“ leistet dasselbe. (4) Ein Parallel-Termin, den der Betreiber geändert hat, zählt in der Anzeige des Kontos als Störung, bis er ihn löscht oder den Schalter ausschaltet. Der Betreiber kann das ändern.

### Kalender: abgesagte Termine

- **Entscheidung (24.12.2026):** Ein abgesagter Termin wird ausgeblendet, nicht gelöscht. Er bleibt mit Teilnehmern und seiner Verbindung zu Nachrichten gespeichert; wird die Absage zurückgenommen, erscheint er wieder.
- **Warum:** Löschen ließe sich nicht zurücknehmen und nähme die Herkunft des Termins mit. Umkehrbar: Ob und wie abgesagte Termine zu sehen sind, entscheidet sich mit der Seite „Termine“ (#81).

### Ausgang: Texte für Fehler- und Leerzustände (#181)

Entschieden am 26.12.2026 (Leitstand, Freigabe der Spec `docs/specs/fast/ausgang-web.md`).

- **Entscheidung:** Zu den freigegebenen Texten vom 24.12.2026 kommen: „ja“, „nein“ (Vor dem Senden geändert), „Begonnen {zeit}“, „gestützt auf {anzahl} Nachrichten“, „vom Mail-Server angenommen“, „… Kopie in „Gesendet“ fehlt: {grund}“, „… Kopie in „Gesendet“ nicht bestätigt“, „vom Mail-Server abgelehnt: {grund}“, „nur an einen Teil der Empfänger: {grund}“, „nicht gesendet: {grund}“, „wird gesendet oder brach ab“, „Noch nichts gesendet.“, „Es werden die letzten 200 Sendungen gezeigt.“
- **Warum:** Der Entwurf zeigt nur den Erfolgsfall. Das Protokoll kennt aber auch abgelehnte, teilweise und gescheiterte Sendungen und eine fehlende Kopie in „Gesendet“; der Betreiber soll jeden Fall ehrlich und mit dem Grund sehen statt einer leeren Zeile.
- **Nicht gewählt:** die Fehlerfälle ausblenden (verschweigt, was nicht ankam); nur einen Sammeltext „nicht gesendet“ (verliert den Grund).
- Die Texte stehen im Textkatalog und lassen sich ohne Codeänderung anpassen.

### Mitteilungen: Schwelle, Takt, Vorgabe (#27)

Entschieden am 26.12.2026 (Spec `docs/specs/fast/mitteilungen-anlaesse.md`).

- **Schwelle 30 Minuten:** Eine Quelle meldet erst, wenn sie länger als 30 Minuten gestört ist, einmal je Störung. **Warum:** Kurze Aussetzer (Neustart, kurzer Netzausfall) erledigen sich meist von selbst; eine halbe Stunde ist lang genug, um Lärm zu vermeiden, und kurz genug, dass am selben Morgen noch Zeit zum Handeln bleibt.
- **Takt 1 Minute:** Der Wächter prüft jede Minute. **Warum:** Eine Mitteilung kommt so spätestens eine Minute nach dem Anlass; die Prüfung liest nur Nummern und Zeiten und kostet kaum etwas.
- **Vorgabe „an“ je Anlass:** Alle Schalter stehen anfangs auf an (seit #523 sieben, so im freigegebenen Entwurf B). **Warum:** Ohne angemeldetes Gerät geht ohnehin nichts hinaus (der Schalter des Geräts bleibt die Hauptsperre), und „Sofort melden“ steht anfangs bei niemandem.
- **Wächter statt Haken:** Eine Hintergrundaufgabe prüft die Anlässe, statt in jeden Abruf und in das Ablegen des Überblicks einen Haken zu bauen. **Warum:** eine Stelle statt vieler, und kein Abruf kann wegen einer Mitteilung scheitern.
- Der Betreiber kann jeden dieser Werte ändern.

### Mitteilungen nach Wahl B: Einzelheiten (#523)

Vom Tech Lead entschieden am 28.12.2026, nach der Wahl des Betreibers („B Ruhezeiten gehen über die Einstellungen des Gerätes“).

- **„Sofort melden“ geht in „Wichtige Nachricht“ auf:** Die sieben Schalter aus Entwurf B haben keinen eigenen für ausgewählte Personen. **Warum:** „Sofort melden“ an der Person bleibt so wirksam, ohne einen achten Schalter.
- **Eine Mitteilung je Anlass und Minute, mit Zahl:** Kommen im selben Lauf mehrere Nachrichten, heißt es „3 neue Nachrichten.“ **Warum:** drei gleiche Mitteilungen in derselben Minute sagen nicht mehr als eine.
- **Nur Frisches meldet (2 Stunden):** Nachrichten und Einstufungen, die älter sind, melden sich nicht. **Warum:** Eine neu angeschlossene Quelle holt 30 Tage nach; das soll nicht klingeln.
- **Nachfassen frühestens 7:30:** **Warum:** Nachfassen wird zum Tageswechsel fällig und käme sonst um Mitternacht; das ist keine Ruhezeit, nur der Zeitpunkt, zu dem ein Tagesereignis sinnvoll ist.
- **Termine nur aus Kalendern für Meets, ohne ganztägige:** **Warum:** Ein ganztägiger Termin hat keine Uhrzeit, 30 Minuten vorher gibt es nicht.

## Offen

### LinkedIn: Name aus der Mailadresse

Personen ohne Anzeigenamen (nur `vorname.nachname@…`) werden bisher nicht mit LinkedIn-Kontakten abgeglichen. Ob der Name aus der Adresse als Grundlage für eine Vermutung reichen soll, ist offen (#36).

### LinkedIn: Verzug am echten Konto

Wie schnell eine neue Nachricht oder ein neuer Kontakt im Bestand steht, ist noch nicht gemessen; das geschieht erst nach einer neuen Freigabe des Betreibers (#36).

### Name

„Unified Inbox“ ist ein Arbeitstitel.

### Liste der Postfächer

Entschieden ist „alle“. Welche Konten das im Einzelnen sind, wird bei der Einrichtung erfasst.

### Kommt aus der Erkundung zurück

Diese Fragen entscheidet der Betreiber erst, wenn Messwerte vorliegen:

- Trägt Beeper Server auf dem Linux-Server? Zwischenstand: Er läuft dort ohne Bildschirm; ob er mit verbundenem Signal über eine Woche stabil bleibt, ist offen. Wenn nicht: selbst betriebene Brücken oder Verzicht auf einzelne Kanäle.
- Lässt sich der dienstliche Google-Kalender anbinden (hängt an den Freigaben des Kontos)? Über die Privatadresse des Kalenders geht es grundsätzlich, fremde Teilnehmer liefert dieser Weg aber nicht. Darum liest die Art `google` (#106) über Googles Kalender-Schnittstelle mit Veranstalter und Teilnehmern; offen bleibt, ob die Organisation die Anwendung zulässt.
- Unterstützt die Claude-App für eigene Konnektoren die gewünschte Anmeldung? Ja, über eine Webseite des Dienstes mit Passkey; der ganze Ablauf ist mit erfundenen Daten belegt. Verbunden wird einmal am Rechner, danach steht der Konnektor auch auf dem iPhone bereit. Eine Entscheidung braucht es dafür nicht.

### Kalender: Vorschau und Zeitzone beim Abruf

- **Entscheidung (24.12.2026):** Der Abruf holt Termine 24 Monate zurück und 12 Monate voraus (beides einstellbar). Zeiten ohne Zone gelten in der je Kalender eingestellten Zone, ohne Angabe als UTC.
- **Begründung:** Serien lassen sich nur in einem begrenzten Zeitraum in Einzeltermine auflösen; ein Jahr voraus deckt Planung und Einladungen ab, ohne den Speicher mit Terminen in ferner Zukunft zu füllen. UTC ist die vorsichtige Vorgabe, weil die Instanz keine Ortszeit kennt (nichts Instanzspezifisches im Repo).
- **Umkehrbar:** Ja, beides sind Einstellungen.

### Einstellungen: Texte für Entziehen, Widerrufen, Gerät hinzufügen

- **Entscheidung (24.12.2026, mit Rückmeldung des Leitstands):** Vor „Entziehen“ und „Widerrufen“ fragt die Seite nach (wie bei der Gruppen-Abwahl), „Abmelden“ ohne Rückfrage. Neue Texte, wörtlich:
  - Entziehen: „„{Gerät}“ entziehen? Das Gerät ist danach abgemeldet und kommt nur mit einem neuen Code wieder hinein.“ Knöpfe „Entziehen“, „Abbrechen“.
  - Widerrufen: „„{Zugang}“ widerrufen? Dieser Zugang kann danach nichts mehr lesen. Du kannst Claude später neu verbinden.“ Knöpfe „Widerrufen“, „Abbrechen“.
  - Gerät hinzufügen: „Gib diesen Code auf dem neuen Gerät ein: {code}. Er gilt zehn Minuten und nur einmal.“
  - Letztes Gerät: „Das ist dein letztes Gerät. Füge zuerst ein weiteres Gerät hinzu, sonst kommst du nicht mehr hinein.“; Zugang ohne Zugriff: „Noch kein Zugriff“.
- **Begründung:** Es kann mehrere Zugänge geben; die anderen lesen nach einem Widerruf weiter, deshalb „Dieser Zugang“. Das letzte Gerät lässt sich nicht entziehen, damit sich der Betreiber nicht aussperrt; ein entzogenes Gerät kommt nur mit einem neuen Code (und neuem Passkey) wieder hinein (Test).
- **Umkehrbar:** Ja, es sind nur Texte und eine Sperre im Dienst.

### Web-App: Löschregeln des Vorrats auf dem Gerät

- **Entscheidung (24.12.2026):** (1) „Abmelden“ löscht den Vorrat dieses Geräts, mit Ansage vorher. (2) Ein Gerät löscht seinen Vorrat beim ersten Nein des Dienstes, aber nur bei dessen eigener 401-Antwort (JSON mit `fehler: anmeldung`); Netzfehler, 5xx, Umleitungen und fremde Anmeldeseiten (etwa Hotel-WLAN) löschen nie, mit Test. (3) Nach „Person vergessen“ gleicht das Gerät sofort ab; andere Geräte beim nächsten Start mit Netz. (4) Der Schalter „Mitteilungen“ kommt erst mit Web-Push (#26).
- **Begründung:** Wer sich abmeldet oder dessen Zugang entzogen wurde, soll keine 30 Tage Nachrichten auf dem Gerät zurücklassen, soweit das Gerät es mitbekommt. Ein zu eifriges Löschen (bei Netzproblemen) kostet nur einen neuen Abgleich, ein zu spätes Löschen kostet Vertraulichkeit; deshalb löscht nur die eindeutige Antwort des eigenen Dienstes. Der Vorrat wird nie ohne diese Regeln ausgeliefert (Teil 4f-3).
- **Grenze:** Ein Gerät, das nie wieder Netz hat, behält seinen Vorrat; geschützt nur durch die Gerätesperre (wie in `sicherheit.md`).
- **Umkehrbar:** Ja.

### Web-App: Inbox „Persönlich“ (#87), zusätzliche Texte

- **Entscheidung (25.12.2026, Leitstand als Tech Lead):** Vier Texte kommen zu den im Entwurf freigegebenen hinzu, wörtlich:
  - „{name} gilt jetzt dauerhaft als persönlich.“ / „{name} now always counts as personal.“
  - „Zurücknehmen“ / „Undo“
  - „Nicht mehr warten“ / „Stop waiting“
  - „Wieder offen“ / „Reopen“
- **Begründung:** Sie folgen aus „mit Möglichkeit zum Zurücknehmen“ und „abhaken“ in #87: Jede Festlegung braucht den Gegenknopf mit eigenem Text.
- **Umkehrbar:** Ja, es sind nur Texte im Textkatalog.

### Suche über alles: Bereiche untereinander (Variante A)
- **Entscheidung (vom Tech Lead, #92):** Die Suchseite zeigt Unterhaltungen, Personen und Termine als Bereiche untereinander (in dieser Reihenfolge); Bereiche ohne Treffer fehlen. Treffer sind gelb markiert, Personen nennen, wo der Treffer lag („Gefunden im Namen / in der Kennung / im Merkmal“).
- **Begründung:** Fortsetzung des freigegebenen Entwurfs der Suche plus Bereich Personen nach der Produktentscheidung M1; die Variante B (andere Bedienform) wäre eine neue Bedienung ohne Gewinn.
- **Umkehrbar:** Ja, nur Oberfläche und Texte.

### Später: wann eine zurückgestellte Unterhaltung zurückkommt (#206)

Entschieden am 25.12.2026, im Leitstand bestätigt.

- **Entscheidung:** Eine zurückgestellte Unterhaltung kommt zum gewählten Zeitpunkt zurück, oder früher, sobald eine neue eingehende Nachricht kommt (eigene Antworten holen sie nicht zurück). Sie trägt dann eine Marke „wieder da“. Die Marke bleibt, bis ein weiterer Handgriff an dieser Unterhaltung folgt: Jeder weitere Handgriff (Erledigt, erneut Später oder jeder andere) löst das Später ab; ein erneutes Später ersetzt das alte. Später geht höchstens ein Jahr voraus.
- **Warum:** Eine neue Nachricht soll nie unbemerkt im Zurückgestellten liegen. Die Rückkehr wird beim Lesen berechnet, ohne Zeitgeber im Hintergrund; so kann nichts liegen bleiben, wenn der Dienst eine Weile nicht lief. Dass jeder Handgriff ablöst, hält die Regel einfach: Wer eine Unterhaltung wieder anfasst, hat sie gesehen.
- **Nicht gewählt:** nur der Zeitpunkt holt zurück (neue Nachrichten blieben bis dahin verborgen); nur Erledigt und erneutes Später lösen ab (ein Wichtig oder Nicht persönlich ließe eine alte Marke stehen).
- **Umkehrbar:** Ja; die Regel steht an einer Stelle im Speicher, gespeichert wird nur der Handgriff mit Zeitpunkt.

### Web-App ohne Netz: Hinweistext der Suche und nicht gespeicherte Einträge (#58)

Entschieden am 26.12.2026 (Leitstand des Projekts, als Tech Lead).

- **Entscheidung 1:** Der Hinweis über der Suche im Vorrat lautet: „Suche im Vorrat: Es zählen Wortanfänge der letzten 30 Tage. Mit Netz kann die Suche mehr oder anderes finden.“ (Englisch: “Search in the stored copy: only word beginnings from the last 30 days count. With a connection, the search may find more or different results.”)
- **Warum:** Der Betreiber kennt den „Dienst“ nicht als Wort; „die Suche“ sagt dasselbe in seiner Sprache. „Mehr oder anderes“ ist ehrlich: Mit Netz zählen auch ältere Nachrichten und Wortmitten.
- **Entscheidung 2:** Für Personen, Termine und Unterhaltungen, die nicht im Vorrat liegen, bleibt die vorhandene Fehlerzeile (`web.fehler`); es gibt keinen eigenen Text.
- **Warum:** Es gibt drei Fehlerzweige weniger zu ändern, und der Fall ist selten (nur außerhalb der 30 Tage). Ein eigener Text lässt sich später ohne Umbau ergänzen.
- **Umkehrbar:** Ja; beides sind Texte im Katalog.

### Morgen-Sitzung auf dem Server unter eigenem Konto (#235)

Entschieden am 26.12.2026 (Tech Lead, mit Zustimmung des Betreibers zum eigenen Zugang).

- **Entscheidung:** Die Morgen-Sitzung läuft auf dem Server unter dem eigenen Benutzer `inbox` (nicht unter dem Arbeitskonto), mit eigenem Konnektor-Zugang „Morgen-Sitzung“ und einer eigenen Claude-Anmeldung per Jahres-Token (`claude setup-token`, ein Jahr gültig). Schlüssel und Token stehen nur in der geschützten Einstellungsdatei der Morgen-Sitzung (Rechte 600). Der Zeitgeber `inbox-morgen.timer` läuft täglich.
- **Warum:** Die Sitzung braucht nur den Konnektor und soll nichts vom Arbeitskonto sehen; der Zugang ist in der Web-App sichtbar und widerrufbar. Ein Jahres-Token hält länger als die normale Anmeldung (diese läuft nach rund vier Wochen ab) und eignet sich für Dienste ohne Aufsicht.
- **Nicht gewählt:** Lauf unter dem Arbeitskonto (zu viel Zugriff); normale Anmeldung (Ablauf nach etwa vier Wochen); Schlüssel mit Kosten je Anfrage (gegen die Vorgabe, nur über das Abo zu arbeiten).
- **Umkehrbar:** Ja; Zugang in der Web-App widerrufen, Zeitgeber ausschalten, Token neu ausstellen. Vor Ablauf im Dezember 2027 den Token erneuern.

- **Entscheidung (#382, 27.12.2026):** Der Kanalfilter im Eingang gilt für den Kanal der Zeile, also den der neuesten zählenden Nachricht des Verlaufs. Wer „WhatsApp“ wählt, sieht eine Person nur, wenn ihre neueste Nachricht über WhatsApp kam.
- **Warum:** Die Zeile trägt das Zeichen dieses Kanals; ein Filter, der eine Zeile mit anderem Zeichen zeigt, wäre verwirrend. Es bleibt eine Zeile je Person.
- **Nicht gewählt:** Filter nach jedem Kanal des Verlaufs (die Zeile erschiene unter mehreren Kanälen mit abweichendem Zeichen).
- **Umkehrbar:** Ja; nur der Filter in `eingang`, `bereiche`, `ausgeblendet` wäre anzupassen.

- **Entscheidung (#419, 27.12.2026):** Eine Wahl des Betreibers („du bist dran“ oder „andere sind dran“) gilt, bis er sie ändert oder bis nach ihr eine zählende Nachricht in den Vorgang kommt; dann gilt wieder die feste Regel und Claude darf neu setzen. „Ruht bis“ gilt bis zum Tag, danach die Regel. Zum Vorgang zählen für die Regel auch die übrigen Nachrichten seiner Mail-Fäden (Chats nur, was im Vorgang steht), damit eine Antwort im selben Faden sofort zählt, ohne auf den nächsten Lauf von Claude zu warten.
- **Warum:** „Seine Wahl gilt“ ohne Ende würde eine Antwort verdecken (der Betreiber wählt „andere sind dran“, die Antwort kommt, und die Zeile bliebe bei „andere“); das wäre eine verpasste Nachricht. Mit dem Ablauf bleibt die Wahl so lange, wie sie stimmen kann.
- **Nicht gewählt:** Eine Wahl, die ewig gilt (verdeckt neue Nachrichten); Zählen nur der Nachrichten, die Claude dem Vorgang zugeordnet hat (die Regel wäre bis zum nächsten Lauf blind).
- **Umkehrbar:** Ja; nur `Speicher.vorgang_zustand` und `_zustand_nachrichten` wären anzupassen.

- **Entscheidung (#770, 01.01.2027):** Der Betreiber hat entschieden, dass die Suche auch LinkedIn-Kontakte ohne Nachricht findet (Entwurf A). Vom Tech Lead: (1) Ein Kontakt erscheint dort nur, wenn er keiner Person gehört, nicht vergessen ist und zu keiner Person als „vermutet“ passt; nach „Falsche Person“ erscheint er selbst. (2) Der Bereich steht in der Suche zuletzt. (3) Das Profil steht nur in der Adresse innerhalb der App hinter dem `#`, nie in einer Adresse zum Dienst.
- **Warum:** (1) Ein vermuteter Kontakt steht schon an der Person und wäre sonst doppelt da. (2) Bei häufigen Namen gibt es viele Kontakte; sie sollen Unterhaltungen, Personen und Termine nicht wegschieben. (3) Adressen landen in Protokollen, wie beim Suchwort.
- **Nicht gewählt:** Alle Kontakte zeigen, auch vermutete (doppelt); Kontakte unter „Personen“ mischen (sie sind noch keine).
- **Umkehrbar:** Ja; es wird nichts gespeichert, nur `Speicher._linkedin_treffer` und die Reihenfolge in der Seite wären anzupassen.

- **Entscheidung (#770, Teil 2, 01.01.2027):** Vom Tech Lead zum Aufnehmen eines LinkedIn-Kontakts: (1) „Rückgängig“ löscht die neue Person nur, solange an ihr und am Profil nichts geschah (Notiz, Name, weitere Adresse, Nachricht, Firma …), sonst wird es mit Grund abgelehnt; eine Firma, die der Dienst selbst zugeordnet hat, zählt nicht, auch nicht beim Abtrennen (#415). (2) Ein früheres „Falsche Person“ gilt auch gegen die neue Person: Das Paar wird nicht wieder vorgeschlagen und nie von selbst zusammengeführt. (3) Claude findet einen aufgenommenen Kontakt weiter als Kontakt, solange es mit der Person keine Unterhaltung gibt; ist sie verborgen oder kommt sie in irgendeiner Unterhaltung vor, die Claude nicht sehen darf, fehlt er.
- **Warum:** (1) Rückgängig darf nie etwas löschen, was der Betreiber danach eingetragen hat. (2) Seine Entscheidung soll er nicht zweimal treffen. (3) Personen ohne Unterhaltung gibt es für Claude nicht; ohne diese Regel verschwände der Kontakt durch das Aufnehmen.
- **Nicht gewählt:** Personen ohne Unterhaltung allgemein für Claude öffnen (das änderte die Regel für alle Personen).
- **Umkehrbar:** Ja; `Speicher.linkedin_person_anlegen`, `linkedin_person_zuruecknehmen` und `_NUR_AUFGENOMMEN`.

- **Entscheidung (#770, Teil 3, 01.01.2027):** Vom Tech Lead zum Nachschlagen am LinkedIn-Kontakt: (1) Das Ergebnis hängt am Profil und wird beim Aufnehmen nicht verschoben, die Person liest es mit. (2) Es gelten die Texte und Knöpfe von „Wer ist das?“ an der Person. (3) Kennt den Kontakt nur ein Konto „Nicht für Claude“ oder passt er zu einer verborgenen Person, ist das Nachschlagen gesperrt. (4) Im Verlauf steht es nicht.
- **Warum:** (1) So bleibt es nach „Rückgängig“ am Kontakt erhalten. (2) Dieselbe Handlung soll überall gleich heißen. (3) Die Suche läuft über Claude. (4) Der Verlauf kennt nur Gegenstände mit Nummer.
- **Nicht gewählt:** Den Kontakt zum Nachschlagen still als Person anlegen (Personen entstehen nur auf Tipp).
- **Umkehrbar:** Ja; Tabelle `linkedin_nachschlagen` und `Speicher._nachschlag_ort`.
