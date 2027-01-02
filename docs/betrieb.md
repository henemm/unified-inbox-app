# Betrieb

Grundriss. Die Schritt-für-Schritt-Anleitung (Teil für den Betreiber in einfacher Sprache, Teil für eine Claude-Sitzung auf dem Server) entsteht im Betriebs-Paket in einfacher Sprache.

## Was wo läuft

| Ort | Was |
|---|---|
| Server | der Dienst (Abruf, Datenbank, Web-App, Konnektor), Beeper Server, tägliche Sicherung, die morgendliche Claude-Sitzung, der Eingangslauf |
| Mac zu Hause | kleines Programm für iMessage, schiebt Neues über das private Netz an den Server |
| Handy, Tablet, Rechner | Web-App über das Internet, Anmeldung mit Passkey |
| Claude-App | Konnektor über das Internet |

## Server

- Ein Systemdienst für den Dienst, einer für Beeper Server, ein Zeitgeber für die Sicherung, einer für den Tagesüberblick.
- Einstellungen in einer Datei außerhalb des Repos; Vorlage mit allen Namen in `betrieb/`.
- **Öffentlich** über den vorhandenen Web-Server, unter eigener Unteradresse: nur Web-App mit Schnittstelle und Konnektor, mit Bremsen gegen zu viele Anfragen.
- **Nicht öffentlich:** Beeper Server, die Annahme für iMessage, Verwaltungsbefehle.
- Platzbedarf grob: Text von Zehntausenden Nachrichten liegt im Bereich weniger hundert Megabyte; Anhänge werden nicht dauerhaft gespeichert.

## Server einrichten

Für eine Claude-Sitzung am Server, als root. Vorausgesetzt sind Linux mit systemd, nginx, certbot, git, curl und Python ab 3.12 samt `venv`. Alle Vorlagen liegen in `betrieb/`. Zu ersetzen sind überall `<ORDNER>` (Ordner der Instanz, voller Pfad), `<BENUTZER>` (Benutzer des Dienstes) und `inbox.example.org` (Adresse der Instanz).

1. **Benutzer ohne Anmeldung:** `useradd --system --user-group --no-create-home --shell /usr/sbin/nologin <BENUTZER>`
2. **Ordner:** `install -d -m 755 <ORDNER>`, dann `git clone https://github.com/henemm/unified-inbox-app <ORDNER>/software`. Wem was gehört:

   | Pfad | Besitzer, Rechte | Warum |
   |---|---|---|
   | `software/`, `python-…/`, `python` | root | der Dienst kann seinen eigenen Code nicht ändern |
   | Einstellungsdatei | root, 600 | systemd liest sie und reicht die Werte weiter |
   | `daten/` | `<BENUTZER>`, 700 | der einzige Ort, an den der Dienst schreibt |
   | `sicherung/` | root, 700 | Datenbank vor jeder Aktualisierung; `taeglich/`: verschlüsselte Tagessicherungen; `bestand/`: einzelne Sicherung mit Ablauftag im Namen (#718) |

   `python-…/`, `daten/` und `sicherung/` legt das Skript in Schritt 5 an.
3. **Einstellungen:** `betrieb/einstellungen.beispiel` kopieren (`install -m 600`); wohin, steht in den ersten Zeilen der Vorlage. Eintragen: `INBOX_DATEN=<ORDNER>/daten/inbox.sqlite`, `INBOX_ADRESSE`, `INBOX_CLAUDE_BEFEHL=aus` (die Suche über Claude Code braucht ein Heimatverzeichnis, das der abgeschottete Dienst nicht sieht). `INBOX_SCHLUESSEL` bleibt leer. Wer dienstliche Termine hat, trägt die Domänen der eigenen Firma in `INBOX_EIGENE_DOMAENEN` ein (kommagetrennt); sonst zählen Kollegen in Meets und Today als extern. Wer Termine über Buchungslinks (Terminplaner) vergibt, trägt deren Titelanfänge in `INBOX_BUCHUNGSTITEL` ein (kommagetrennt, etwa `Erstgespräch:`); solche Termine zählen in Meets und Today immer als extern. Wer an der Person gefragt werden möchte, ob man sich von einer Veranstaltung kennt (#700), trägt die zählenden Kalender in `INBOX_VERANSTALTUNG_KALENDER` ein (Kurznamen, kommagetrennt; leer: aus), dazu bei Bedarf ausschließende Wörter in `INBOX_VERANSTALTUNG_AUSSCHLUSS` (etwa `reise,call`). Jeder einzelne, nicht abgesagte Termin dieser Kalender zählt, wie er auch heißt; nur wer die Fragen auf bestimmte Titel begrenzen will, trägt Wörter in `INBOX_VERANSTALTUNG_WOERTER` ein.
4. **Dienst:** `betrieb/inbox.service` nach `/etc/systemd/system/` kopieren, Platzhalter ersetzen, `systemctl daemon-reload`, `systemctl enable inbox`.
5. **Erster Start:** `bash <ORDNER>/software/betrieb/aktualisieren.sh --ordner <ORDNER> --benutzer <BENUTZER>` baut die Python-Umgebung, legt die Ordner an, startet den Dienst und wartet, bis er gesund ist. Danach antwortet `curl http://127.0.0.1:8747/api/gesundheit` mit `{"ok": true}`; `ss -ltnp` zeigt den Dienst nur auf `127.0.0.1`.
6. **Zertifikat:** `certbot certonly --nginx -d inbox.example.org`, bevor die Seite eingespielt wird (nginx startet nicht mit einem Zertifikat, das es noch nicht gibt). Die Erneuerung läuft danach von selbst.
7. **Web-Server:** `betrieb/nginx-inbox-zone.conf` nach `/etc/nginx/conf.d/`, `betrieb/nginx-inbox.conf` in den Ordner der Seiten, Platzhalter ersetzen (`<ZERTIFIKAT>` ist `fullchain.pem`, `<ZERTIFIKAT-SCHLUESSEL>` ist `privkey.pem` aus dem Ordner von certbot). Vorher `/etc/nginx` sichern, dann `nginx -t` und erst danach `systemctl reload nginx`.
8. **Von außen prüfen:** `/` antwortet 200, `/api/stand` und `/mcp` 401, `/annahme/imessage/marke` und `/api/../annahme/imessage/marke` 404 (mit `curl --path-as-is`).
9. **Adress-Sperre (fail2ban), falls vorhanden:** Sie sperrt über die Zeilen „limiting requests“ im Fehlerprotokoll; die schreiben nur die drei offenen Anmeldeschritte (`/api/anmeldung/aufgabe`, `anlegen`, `anmelden`). Die Adressen, von denen die Claude-App kommt (Anthropic veröffentlicht sie), gehören in die Ausnahmen.

Die Protokolle des Web-Servers enthalten keine Suchwörter: Notiert wird nur der Pfad, und Fehlerzeilen, die die volle Anfrage nennen, sind außer bei den drei offenen Anmeldeschritten abgeschaltet. Wer die Vorlage ändert, muss das erhalten.

**Erstes Gerät und Zugänge.** Die Einstellungsdatei hat keine Form, die eine Shell lesen kann (nicht mit `source` laden). Die Befehle des Dienstes laufen darum über systemd, unter demselben Benutzer; `<EINSTELLUNGEN>` ist der volle Pfad der Datei aus Schritt 3:

```
systemd-run --pipe --wait --collect --uid=<BENUTZER> --gid=<BENUTZER> \
  -p EnvironmentFile=<EINSTELLUNGEN> -p WorkingDirectory=<ORDNER>/software -p UMask=0077 \
  <ORDNER>/python/bin/python -m inbox code
```

Der Code gilt nur kurz; mit ihm legt das erste Gerät in der Web-App seinen Passkey an. Ein Zugang für Claude Code entsteht genauso mit `-m inbox zugang anlegen "<Bezeichnung>"` am Ende; der Schlüssel erscheint genau einmal. `zugang liste` und `zugang widerrufen <Nummer>` gehen ebenso.

**Fahrtenschreiber der Web-App (#444).** Die Seite schreibt auf dem Gerät mit, wie ihre Anfragen ausgingen (Pfad ohne Suchteil und Kennungen, Status, Dauer, Zeitlimit oder Netzfehler, „ohne Netz“/„wieder da“, Version) und schickt es beim nächsten Kontakt an den Dienst; Anfragen, die länger als 5 Sekunden offen sind, stehen als `haengt` darin. Nie darin: Namen, Nachrichten, Suchwörter, Kennungen. Der Dienst hält die Zeilen 7 Tage. Lesen wie die anderen Befehle, mit `-m inbox geraeteprotokoll [Tage]` (eine Zeile je Eintrag, UTC, das Gerät als die ersten 8 Zeichen seiner zufälligen Kennung).

## iMac zu Hause

- Ein Hintergrunddienst, der beim Anmelden startet.
- Einmalige Freigabe „Festplattenvollzugriff“ für dieses Programm.
- Der Mac ist im selben privaten Netz wie der Server.
- Ruhezustand ist unkritisch: Es wird nachgetragen. Damit iMessage zeitnah ankommt, sollte der Mac tagsüber nicht schlafen.

**Anleitung (Einrichten, Prüfen, Entfernen):**

1. **Einrichten:** Im Ordner des Programms auf dem iMac `INBOX_ANNAHME_URL=<Adresse der Annahme> python3 -m imac.einrichten installieren` ausführen; der Schlüssel wird dabei verdeckt abgefragt. Das legt die kleine App „Unified Inbox iMessage“, die Einstellungsdatei (nur für den Besitzer lesbar) und den Startauftrag an und startet ihn.
2. **Festplattenvollzugriff einschalten:** Systemeinstellungen → Datenschutz & Sicherheit → Festplattenvollzugriff → „+“ → im Ordner „Programme“ des Benutzers die App „Unified Inbox iMessage“ hinzufügen und den Schalter einschalten. Das macht der Betreiber selbst; Die App hat einen eigenen kleinen Starter, damit macOS den Zugriff der App und nicht dem Python-Programm zurechnet. Baut „einrichten“ die App neu, ändert sich ihre Signatur und die Freigabe gilt nicht mehr: dann den Eintrag mit „−“ entfernen, mit „+“ neu hinzufügen und einschalten. Also erst einrichten, dann freigeben, und die App danach nicht ohne Not neu einrichten.
3. **Prüfen:** `python3 -m imac.einrichten status` zeigt, ob Hülle, Einstellungen und Auftrag da sind und wie alt die letzte Zeile im Protokoll ist. Auf dem Server steht das Konto „iMessage“ dann auf „läuft“.
4. **Entfernen:** `python3 -m imac.einrichten entfernen` löscht App und Startauftrag; mit `--alles` auch die Einstellungen.

## Einrichtung der Quellen (einmalig)

1. Postfächer (alle): Konten erfassen, app-spezifische Passwörter erzeugen und eintragen; Rückblick 24 Monate.
2. Kalender: ein privater (iCloud) und ein dienstlicher (Google, Art `google`, siehe unten).
3. Beeper: Konto anlegen, Server einrichten, je Netzwerk verbinden (WhatsApp und Signal per QR-Code mit dem Handy, LinkedIn zuletzt).
4. iMac: Programm einrichten (Anleitung im Abschnitt „iMac zu Hause“).
5. Erstes Gerät: Code vom Server holen, Passkey anlegen, Web-App zum Startbildschirm hinzufügen, Mitteilungen einschalten.
6. Gruppen auswählen, Ausnahmen für Claude setzen.
7. Konnektor in der Claude-App verbinden.

### Dienstlicher Google-Kalender (Art `google`)

Die Privatadresse eines Google-Kalenders (Art `abo`) liefert keine fremden Teilnehmer. Die Art `google` liest den
Hauptkalender über Googles Kalender-Schnittstelle (Bereich `calendar.events.owned`). Der Abruf liest nur: Je Durchgang geht ein
POST an Googles Token-Adresse, an den Kalender GET. Schreiben tut nur der Parallel-Termin-Job (siehe unten), und nur mit
`INBOX_KALENDER_<NAME>_PARALLEL=ja`. Entzieht Google die Anmeldung, steht das Konto auf „gestört“
(Grund `anmeldung`); Termine werden dabei nicht gelöscht.

1. Anwendung bei Google, angelegt vom dienstlichen Konto selbst: Nutzertyp „persönlich“ (Ersatz: „intern“, danach
   „extern“ ohne Prüfung), Anwendungstyp „Desktop-App“, Calendar API im Projekt aktivieren, im Zustimmungsbildschirm unter
   „Datenzugriff“ den Bereich `https://www.googleapis.com/auth/calendar.events.owned` hinzufügen (die Anmeldehilfe fragt genau
   diesen). Die angebotene Datei herunterladen.
2. Einmalige Anmeldung auf dem Rechner mit dem Browser des Betreibers. Claude legt die Datei ab und startet im Hintergrund
   `python3 -m inbox.google_kalender --client <Datei> --ziel <Zieldatei> --kurzname <name>`. Das Programm lauscht nur
   auf 127.0.0.1 und gibt nur die Adresse der Anmeldeseite aus; der Betreiber öffnet sie und stimmt zu (Lesen und Anlegen eigener Termine in seinem Kalender).
3. Nach der Rückkehr stehen `INBOX_KALENDER_<NAME>_CLIENT_ID`, `_CLIENT_GEHEIMNIS` und `_ERNEUERUNG` in der
   Zieldatei (Rechte 0600), das Programm endet. Claude überträgt die Zeilen in die Einstellungen der Instanz, setzt
   `INBOX_KALENDER_<NAME>_ART=google` und löscht die Zieldatei und die heruntergeladene Datei.
4. Der Kurzname bleibt der des bisherigen Abo-Kalenders: Kennungen und Folgen stimmen überein, nichts wird doppelt.
   Lehnt Google mit `admin_policy_enforced` ab, muss der Verwalter der Organisation die Anwendung zulassen.
5. **Parallel-Termine (#76, ADR 0003):** `INBOX_KALENDER_<NAME>_PARALLEL=ja` schaltet sie ein (Vorgabe nein). Dann legt die Inbox
   nach jedem Abruf für künftige Termine der nächsten 14 Tage mit mindestens einer bekannten Person einen stummen Termin an
   (15 Minuten ab Beginn, Titel „ⓘ“ mit den Namen, Beschreibung mit Herkunft und letztem Thema). Ohne neue Zustimmung (alter
   Schlüssel mit nur Lesebereich) steht im Konto der Kurzcode `recht`; der Abruf läuft weiter. **Ausschalten:** Schalter auf
   `nein`; beim nächsten Durchgang entfernt die Inbox alle Parallel-Termine (Suche über den Merker). Erst danach den Kalender
   aus den Einstellungen streichen, sonst bleiben sie stehen. Vergangene Parallel-Termine bleiben als Verlauf, bis der Schalter
   auf `nein` steht. Löscht der Betreiber einen Parallel-Termin, bleibt er gelöscht; ändert er ihn, bleibt seine Fassung.
   Hat die Instanz einen Kalender dieser Art schon mit dem alten Lesebereich eingerichtet, ist die Anmeldung (Schritte 2 und 3)
   einmal zu wiederholen.

## Echte Quellen anschließen

Die echten Quellen kommen in Stufen in den Dienst: zuerst ein Postfach, dann die übrigen, danach Kalender und LinkedIn. Jede Stufe beginnt erst mit dem Ja des Betreibers. Die Zugänge liegen schon geschützt am Server, in der Datei, die die Eingabeseite (`docs/context/proben/zugaenge_seite.py`) geschrieben hat (Rechte 600). Zwei Werkzeuge helfen; beide geben nur Kurznamen und Zahlen aus, nie einen Wert, einen Ordner- oder Anmeldenamen:

- `betrieb/zugaenge_uebernehmen.py` überträgt die Angaben der gewählten Quellen in die Einstellungen der Instanz: je Postfach nur die zum Lesen (nie SMTP), je Kalender alle, von LinkedIn nur den Schlüssel. Die übrigen Zeilen bleiben, wie sie sind. Lässt sich die neue Fassung nicht laden oder fehlt ein Kurzname, endet es mit 1 und schreibt nichts; sonst liegt die alte Fassung als `<EINSTELLUNGEN>.vorher-<Zeit>` daneben.
- `docs/context/proben/gelesen.py` hält den Gelesen-Zustand eines Postfachs fest (`stand`: nur EXAMINE und Kennzeichen, Namen nur als Prüfsumme, Rechte 600) und vergleicht zwei Stände (`vergleich`). `GLEICH` (Ende 0) heißt: An den Nachrichten von vorher hat sich nichts geändert, nichts ist verschwunden, kein Ordner ist neu nummeriert oder fehlt; neue Mails zählen nicht.

Ablauf je Stufe, als root im Ordner `<ORDNER>/software`. `<ZUGAENGE>` ist die Zugangsdatei, `<EINSTELLUNGEN>` die Einstellungsdatei aus Schritt 3, `<kurz>` der Kurzname der Quelle. Die Stand-Dateien kommen nach `<ORDNER>/sicherung/` (nur root). Zwischen den beiden Ständen das Postfach nicht in einem Mailprogramm lesen oder markieren, sonst zählt das als Abweichung.

1. **Stand vorher** (die Zugänge kommen hier noch aus der Zugangsdatei):
   ```
   systemd-run --pipe --wait --collect -p EnvironmentFile=<ZUGAENGE> -p WorkingDirectory=<ORDNER>/software -p UMask=0077 \
     <ORDNER>/python/bin/python docs/context/proben/gelesen.py stand <ORDNER>/sicherung/gelesen-vorher.json --name <kurz>
   ```
2. **Übernehmen:** `<ORDNER>/python/bin/python betrieb/zugaenge_uebernehmen.py <ZUGAENGE> <EINSTELLUNGEN> --postfach <kurz>` (spätere Stufen mit weiteren `--postfach`, `--kalender` oder `--linkedin`). Ein Kurzname gilt für alle Kanäle nur einmal; heißt ein Kalender wie ein Postfach, lehnt das Werkzeug ab, und `--kalender <kurz>=<neuer Kurzname>` überträgt ihn unter einem anderen Namen. Die Ausgabe nennt je Quelle die Zahl der übertragenen Angaben.
3. **Neustart:** `systemctl restart inbox`; danach antwortet `curl http://127.0.0.1:8747/api/gesundheit` mit `{"ok": true}`.
4. **Ersten Abruf abwarten:** Das Konto steht in der Web-App auf „läuft“, und `journalctl -u inbox` meldet keinen Fehler zu ihm. Der erste Abruf holt den Rückblick und kann eine Weile dauern.
5. **Stand nachher:** wie Schritt 1, aber mit `-p EnvironmentFile=<EINSTELLUNGEN>` und `gelesen-nachher.json`.
6. **Vergleich:** `<ORDNER>/python/bin/python docs/context/proben/gelesen.py vergleich <ORDNER>/sicherung/gelesen-vorher.json <ORDNER>/sicherung/gelesen-nachher.json`. Bei `GLEICH` ist die Stufe belegt; ins öffentliche Issue kommt nur das Ergebnis (vorher/nachher `GLEICH` oder `UNGLEICH`), nie Stückzahlen oder andere Messzahlen der Instanz, dann die Stand-Dateien und die Sicherung der Einstellungen löschen. Bei `ABWEICHUNG` (oder einem gestörten Postfach) den Dienst anhalten (`systemctl stop inbox`), die alte Fassung zurücklegen (`install -m 600 <EINSTELLUNGEN>.vorher-<Zeit> <EINSTELLUNGEN>`), den Dienst wieder starten und die Ursache klären, bevor es weitergeht.

## Senden einrichten

Ein Mail-Konto ist zunächst „nur lesen“: Der Dienst sendet von ihm nichts. Damit Antworten aus der Web-App hinausgehen, braucht das Postfach in den Einstellungen der Instanz (`<EINSTELLUNGEN>`) einen SMTP-Zugang. Das Werkzeug `betrieb/zugaenge_uebernehmen.py` überträgt ihn bewusst nicht; die Zeilen kommen von Hand dazu, als root und mit Rechten 600.

1. Je Postfach (`<NAME>` ist der Kurzname in Großbuchstaben, `-` als `_`): `INBOX_POSTFACH_<NAME>_SMTP_HOST` (Pflicht, ohne Port), optional `_SMTP_PORT` (Vorgabe 465, sonst STARTTLS), `_SMTP_BENUTZER` und `_SMTP_PASSWORT` (fehlen sie, gelten die des IMAP-Zugangs), `_SMTP_ABLEGEN` (`auto`, `ja` oder `nein`: Kopie in „Gesendet“).
2. **Neustart:** `systemctl restart inbox`; danach antwortet `curl http://127.0.0.1:8747/api/gesundheit` mit `{"ok": true}`.
3. In der Web-App unter Setup › Antworten steht das Konto jetzt auf „Senden eingerichtet“. Die Seite erfährt dabei nur ja oder nein, nie die Zugangsdaten.

Ohne `_SMTP_HOST` bleibt das Konto „nur lesen“; die Web-App sagt dort, dass Claude Code auf dem Server den Postausgang einrichten kann.

## Beeper-Probe (#5)

Nur für die befristete [Probe mit echtem Konto](kanaele.md#probe-mit-echtem-konto-5). Vorausgesetzt sind der Benutzer `beeper` mit Beeper Server und dem Beeper-Werkzeug unter `/var/lib/beeper` sowie `whiptail`, `jq` und `curl`. Alle Dateien liegen in `betrieb/beeper-probe/`. Installiert wird durch eine Claude-Sitzung als root, im Ordner der Software:

1. **Programme:** `install -m 755 betrieb/beeper-probe/beeper-probe /usr/local/sbin/beeper-probe` und `install -D -m 644 betrieb/beeper-probe/probe.py /usr/local/lib/beeper-probe/probe.py`
2. **Vorlagen:** `install -m 644 betrieb/beeper-probe/*.service betrieb/beeper-probe/*.timer /etc/systemd/system/`, dann `systemctl daemon-reload`. **Nichts einschalten:** Das macht erst die Einrichtung.
3. **Einstellungen:** `betrieb/beeper-probe/beeper-probe.beispiel` nach `/etc/beeper-probe.conf` kopieren (`install -m 600`) und eintragen, wohin Meldungen gehen. Fehlt eine Angabe, wird nichts gemeldet; die Probe läuft trotzdem. Eine vorhandene Datei nicht überschreiben, nur ergänzen.
4. **Prüfen:** Installierte Dateien mit dem Repo vergleichen (`cmp`); `systemctl is-active beeper-server beeper-probe-waechter.timer beeper-probe-messung.timer` nennt dreimal `inactive`.

Bedient wird die Probe mit `beeper-probe einrichten` (geführtes Fenster, nur zusammen mit dem Betreiber), `beeper-probe stand` und `beeper-probe halt [Grund]`. Nach einem Anhalten verbindet nichts von selbst neu.

## Beeper-Wächter (#355)

Wacht im Dauerbetrieb über Beeper Server und löst den Wächter und die stündliche Messung der Probe ab (Verhalten: [`kanaele.md`](kanaele.md#dauerbetrieb-355)). Dateien in `betrieb/beeper-waechter/`. Installiert wird durch eine Claude-Sitzung als root, im Ordner der Software:

1. **Programm und Vorlagen:** `install -D -m 755 betrieb/beeper-waechter/waechter.py /usr/local/lib/beeper-waechter/waechter.py`, `install -m 644 betrieb/beeper-waechter/*.service betrieb/beeper-waechter/*.timer /etc/systemd/system/`, `systemctl daemon-reload`.
2. **Einstellungen:** `betrieb/beeper-waechter/beeper-waechter.beispiel` nach `/etc/beeper-waechter.conf` (`install -m 600`); die vier Angaben für Meldungen eintragen (siehe unten, es gibt kein Terminalziel mehr), Schwellen nur, wenn sie von der Vorgabe abweichen. `HEARTBEAT_URL` bleibt leer: Der Wächter hat keinen eigenen BetterStack-Heartbeat (Kontingent voll); `henemm-infra/scripts/monitor.sh` prüft ihn als Teil-Check (henemm-infra#994).
3. **Ablösen der Probe, in dieser Reihenfolge:** Wächter einschalten (`systemctl enable --now beeper-waechter.timer`), einen Lauf abwarten (`python3 /usr/local/lib/beeper-waechter/waechter.py stand` zeigt `wacht` und eine Zeile mit Alter je Netz), dann `systemctl disable --now beeper-probe-waechter.timer beeper-probe-messung.timer`. **Beeper Server bleibt eingeschaltet** (`beeper-server.service` bleibt aktiv und aktiviert).
4. **Prüfen:** `systemctl is-active beeper-server beeper-waechter.timer` nennt zweimal `active`; die Probe-Zeitgeber sind `inactive`.

**Meldungen (#378):** Über Claude MQ (`MELDE_PROGRAMM` = `send.sh` des Servers, `MELDE_BENUTZER` = der Benutzer, der dessen Absender-Schlüssel lesen darf, `MELDE_ABSENDER` = `infra`, `MELDE_EMPFAENGER` = `broadcast`: ohne Sitzung, die sie abholt, und ohne dass eine Sitzung gestartet wird). Aufruf: `send.sh <Absender> <Empfänger> <Priorität> "Beeper-Wächter: <Betreff>" "<Text>"`. Fehlt eine der vier Angaben, wird nichts gemeldet (der Wächter hält trotzdem an). Je Störung genau eine Meldung, bei gutem Zustand eine Ende-Meldung:

| Anlass | Priorität | Ende |
|---|---|---|
| Angehalten wegen Warnzeichen | `high` (auch Telegram) | `low` bei `freigeben` |
| Beeper Server läuft nicht / Zugang abgelehnt / 30 Minuten nicht erreichbar | `high` | `low`, sobald es wieder geht |
| LinkedIn getrennt oder nicht mehr angemeldet (nur mit `LINKEDIN=an`) | `high` | `low`, sobald es wieder angemeldet ist |
| Stille eines Netzes über der Schwelle | `normal` (kein Telegram) | `low`, sobald wieder Aktivität |

Meldungen enthalten nur Netznamen, Zahlen und Zustandswörter, nie Inhalte. Den Meldeweg prüft man ohne Anhalten mit einer Testmeldung `send.sh infra broadcast low "Beeper-Wächter: Test" "Meldeweg-Test"` und `ack.sh <id>`.

**LinkedIn mitbeobachten (#8):** `LINKEDIN=an` in `/etc/beeper-waechter.conf`, mindestens zehn Minuten bevor der Betreiber LinkedIn bei Beeper anmeldet (der Wächter muss zweimal gesehen haben, dass es noch fehlt; sonst kann eine Abmeldezeile aus dem Anmelden selbst als Warnzeichen zählen); ein Neustart ist nicht nötig. Danach `linkedin` in `INBOX_BEEPER_NETZE` ([`kanaele.md`](kanaele.md#linkedin)). In den ersten zwei Wochen täglich `waechter.py stand` ansehen (`linkedin`: Treffer, `verbunden`, und im Lauf einer Trennung `getrennt` mit dem Grund).

Bedient wird er mit `waechter.py stand` und `waechter.py freigeben` (hebt nur den Vermerk „angehalten“ auf; Beeper Server wird dabei nicht gestartet). Die Einrichtung der Probe (`beeper-probe einrichten`) schaltet deren Zeitgeber wieder ein; wer sie für eine neue Kopplung benutzt, schaltet sie danach wieder aus.

## Eingangslauf (#292)

Claude bewertet jede neue eingehende Unterhaltung kurz nach dem Eingang (Konzept: `docs/specs/feature/claude-beim-eingang.md`). Zwei Einheiten unter dem Dienstbenutzer `inbox`, wie die Morgen-Sitzung: `inbox-eingang` (jede Minute ein Durchgang, höchstens sechs persönliche Unterhaltungen, höchstens zwei Läufe gleichzeitig, zwei Minuten Ruhe je Unterhaltung) und `inbox-eingang-sammeln` (stündlich ein Lauf für alle neuen Rundschreiben). Verläufe, deren Zuschnitt sich durch Zusammenführen oder Trennen geändert hat (#356), holt `inbox-eingang` nach der neuen Post nach, höchstens zwei je Durchgang; diese Läufe (Art `verlauf` in der Verbrauchsdatei) bewerten nur, sie schreiben weder Wissen noch Entwürfe. Vorlagen: `betrieb/inbox-eingang.*`, `betrieb/inbox-eingang-sammeln.*`, Einstellungen `betrieb/eingang.beispiel` (Kopie nach `<ORDNER>/eingang.env`, Rechte 600).

**Einschalten, erst nach der Claude-Anmeldung des Benutzers (#235):** (1) Zugang anlegen: `python -m inbox zugang anlegen "Eingangslauf"`, Schlüssel in `eingang.env`; (2) Überwachungs-Adressen eintragen (Durchgang jede Minute, Sammellauf stündlich; sie werden nur nach einem Durchgang ohne Misserfolg aufgerufen); (3) Vorlagen nach `/etc/systemd/system/` kopieren, `<ORDNER>` und `<BENUTZER>` ersetzen, `systemctl daemon-reload && systemctl enable --now inbox-eingang.timer inbox-eingang-sammeln.timer`; (4) Probe: `systemctl start inbox-eingang.service`, danach `python -m inbox eingang auswerten`.

**Lange Nachrichten in Mitteilungen (#732):** Für eine lange Nachricht legt der Dienst die Marke `daten/kurz.anstoss`; `inbox-kurz.path` startet `inbox-kurz.service` (`python -m inbox eingang kurz`): `claude -p` ohne Werkzeuge und Konnektor, Modell Haiku. Nach 45 Sekunden ohne Ergebnis geht der Textanfang hinaus. Gewartet wird nur, wenn der Eingangslauf je lief. Einschalten: Vorlagen `betrieb/inbox-kurz.*` nach `/etc/systemd/system/`, `<ORDNER>` und `<BENUTZER>` ersetzen, `systemctl daemon-reload && systemctl enable --now inbox-kurz.path`.

**Hinweise an Claude sofort (#678):** Nach einem Hinweis des Betreibers auf der Seite einer Person legt der Dienst die Marke `daten/hinweis.anstoss`; `inbox-hinweis.path` startet daraufhin `inbox-hinweis.service` (`python -m inbox eingang hinweise`, gleiche Einstellungen wie der Eingangslauf, eigene Sperre `daten/hinweis.sperre`), der die Marke wegnimmt und die offenen Hinweise abarbeitet. Ohne diese Einheiten greift weiter der Durchgang (jede Minute nach dem Ende des letzten). Einschalten: Vorlagen `betrieb/inbox-hinweis.*` nach `/etc/systemd/system/`, `<ORDNER>` und `<BENUTZER>` ersetzen, `systemctl daemon-reload && systemctl enable --now inbox-hinweis.path`.

**Wie er sich verhält:** Die Warteschlange „zu bewerten“ ist abgeleitet (neue eingehende Nachricht nach der geltenden Bewertung, aufgenommen in den letzten drei Tagen, nichts „Nicht für Claude“). **Bestand beim ersten Einschalten:** Was beim Betreiber unter „Wartet auf dich“ steht, wird einmal nachgeholt, auch wenn es älter als drei Tage ist; sonst zählt nur Post, die seit dem ersten Durchgang aufgenommen wurde (der Rückblick beginnt frühestens dort, ein Erstimport wird nicht bewertet): neue Post zuerst, dann der Bestand, höchstens sechs je Durchgang (gestaffelt), jeder Lauf mit Verbrauchszeile. Die Einschätzung „wartet auf dich“ braucht eine echte Bitte oder Frage an den Betreiber und im Grund deren Nennung; sonst ist es zur Kenntnis, Rundschreiben oder Meldung. Misslingt ein Lauf, bleibt die Unterhaltung in der Warteschlange und wird nach 2, 4, 8 … Minuten (höchstens stündlich) wiederholt, bis sie aus dem Rückblick fällt oder die Obergrenze erreicht ist (#316): Hat Claude genau diese Unterhaltung sechsmal gelesen und nichts abgelegt (rund eine Stunde), ist sie aufgegeben; bei Störungen (Claude oder Konnektor nicht erreichbar, Zeitlimit) und wenn Claude sie gar nicht las, folgt nach 72 Versuchen (rund drei Tage) nur noch einer am Tag, und erst nach 102 (rund ein Monat) ist Schluss. Der Grund des letzten Versuchs bleibt stehen: `eingang auswerten` nennt Zahl und Gründe, die Verbrauchszeile des letzten Versuchs trägt `aufgegeben`. Eine neue Nachricht oder ein anderer Verlauf (Personen zusammengeführt oder getrennt) beginnt von vorn. Eine Nachricht, die zwischen Lesen und Schreiben eintrifft, bleibt in der Warteschlange. Durchgang und Sammellauf laufen nie zugleich (Sperre `daten/eingang.sperre`). Die Erfolgsmeldung bleibt aus, solange etwas nach einem Misserfolg auf den nächsten Versuch wartet. **Ausfall:** Ist die älteste offene Bewertung einer persönlichen Unterhaltung (ohne den nachgeholten Bestand, nur Zeit seit dem ersten Durchgang, nur nach der Ruhezeit) älter als 30 Minuten, meldet der Wächter der Mitteilungen das einmal je Störung wie eine gestörte Quelle („Eine Quelle fällt länger aus“); vor dem ersten Durchgang meldet er nichts, damit eine nicht eingeschaltete Instanz still bleibt. Verbrauch je Lauf (nur Zahlen): `daten/eingang-verbrauch.jsonl`. Scheitert ein Lauf ohne Bewertung, nennt die Zeile unter `fehler` die festen Meldungen abgelehnter Werkzeugaufrufe (nie Inhalte). Eine Seite von `bewertung_lesen` und `unterhaltung_lesen` enthält höchstens rund 40 000 Zeichen Text und samt Köpfen und Empfängern rund 60 000 Zeichen (mindestens eine Nachricht); Auszüge aus Vorgängen sind je Nachricht auf 3000 und zusammen auf rund 20 000 Zeichen begrenzt, Gekürztes und Weggelassenes ist benannt und mit `nachricht_lesen` erreichbar; Älteres kommt mit „weiter“ (sonst sprengt eine lange Unterhaltung die Ausgabegrenze von Claude Code, #316). Gehört sie zu einem Verlauf mit vielen Unterhaltungen derselben Person, nennt jede Seite nur die, aus denen sie Nachrichten zeigt, und die Gesamtzahl; auf der ersten Seite stehen bis zu 20 Einordnungen des Verlaufs, zuerst die der angefragten Unterhaltung, dann die neuesten übrigen.

## Überwachung

Das größte Betriebsrisiko ist nicht der Absturz, sondern **stilles Fehlen**: Ein Kanal liefert nichts mehr, und niemand merkt es.

- Jeder Abruf meldet seinen Zustand und den Zeitpunkt des letzten Erfolgs.
- Bleibt ein Abruf länger aus als für den Kanal üblich, erscheint ein Hinweis auf „Heute“ und es geht eine Mitteilung.
- Die Sicherung meldet ihren Erfolg an eine Überwachungs-Adresse ; bleibt die Meldung aus, fällt das auf.
- Der Tagesüberblick nennt gestörte Quellen an erster Stelle.
- Gehäufte fehlgeschlagene Anmeldungen und neue Zugänge werden gemeldet.

**Antwortzeiten messen (#450).** `python -m inbox messen <Kopie der Datenbank>` baut den Dienst auf einer Kopie und ruft jeden Weg der Web-App ab: Dauer kalt, warm und nach neuem Stand, Zahl der Abfragen und die längste Blockade der Anfrage-Schleife. Nur auf einer Kopie (die Messung zählt den Stand weiter), etwa über die Sicherungsschnittstelle von SQLite; die Ausgabe nennt nur Wege und Zahlen, die Kopie wird danach gelöscht. Zielwerte: jeder Abruf unter 1 s warm, keine Blockade über 200 ms.

**Langsame Abrufe im Betrieb (#461).** Der Dienst vermerkt im Protokoll (`journalctl -u inbox`) jeden Abruf über 1 s als `Langsamer Abruf: <Art> <Weg> <Dauer> ms` und jede Blockade der Anfrage-Schleife über 200 ms als `Schleife blockiert: <Dauer> ms` (`inbox/langsam.py`). Der Weg ist das Muster (etwa `/api/unterhaltungen/{id}`), nie die Adresse mit Nummern oder Suchwörtern; Inhalte stehen nie darin. `henemm-infra/scripts/monitor.sh` warnt, wenn in der letzten Stunde solche Zeilen auftreten; das Nachschlagen im Internet (`/nachschlagen`, wartet absichtlich auf die Suche) zählt dabei nicht.

## Sicherung und Wiederherstellung

- **Täglich** (Zeitgeber `inbox-sicherung.timer`, 03:30 Uhr Serverzeit mit bis zu 10 Minuten Streuung, holt Verpasstes nach) läuft `betrieb/sichern.sh`: Sicherung über die Backup-Schnittstelle von SQLite, `integrity_check`, Verschlüsselung mit **age**, die letzten 14 Stände unter `sicherung/taeglich/` (oder im Ordner aus `INBOX_SICHERUNG_ABLAGE`, etwa wenn der Ordner der Instanz auf einer eigenen Platte liegt; der Klartext entsteht immer im Ordner der Instanz), dann die Kopie außerhalb des Servers, zuletzt die Erfolgsmeldung an die Überwachungs-Adresse.
- **Schlüssel:** Verschlüsselt wird mit einem öffentlichen Schlüssel (`INBOX_SICHERUNG_EMPFAENGER`). Der private Schlüssel entsteht auf dem eigenen Rechner (`age-keygen -o schluessel.txt`) und liegt nie auf dem Server; er gehört zusätzlich an einen zweiten sicheren Ort (ohne ihn ist jede Sicherung wertlos).
- **Kopie:** `INBOX_SICHERUNG_KOPIE_BEFEHL` ist ein Programm mit vollem Pfad, das die verschlüsselte Datei übernimmt und nur dann mit 0 endet, wenn es die Kopie geprüft hat; Ziel und Weg stehen darin, nicht im Repo. Vorlage: `betrieb/kopie.beispiel` (rsync, Prüfsumme am Ziel).
- **Meldung:** Die Adresse `INBOX_SICHERUNG_MELDUNG` wird erst nach geprüfter Sicherung und geprüfter Kopie aufgerufen. Bei jedem Fehler (Datenbank beschädigt, Schlüssel oder Einstellung fehlt, Kopie oder Meldung scheitert) endet das Skript mit 1, und es geht keine Meldung hinaus; die Überwachung schlägt dann an, weil sie ausbleibt.
- **Einrichten** (nur auf dem Server, durch eine Claude-Sitzung als root): `apt install age`; `betrieb/sicherung.beispiel` nach `<ORDNER>/sicherung.env` kopieren (`install -m 600`) und die Werte eintragen; `betrieb/inbox-sicherung.service` und `.timer` nach `/etc/systemd/system/` kopieren (`<ORDNER>` ersetzen); `systemctl daemon-reload && systemctl enable --now inbox-sicherung.timer`; einmal `systemctl start inbox-sicherung.service` und mit `journalctl -u inbox-sicherung` prüfen, dass die Meldung ankam.
- **Wiederherstellen** (die Datenbank des Dienstes wird ersetzt; zuerst prüfen, dass es nötig ist):
  1. Den privaten Schlüssel nur für diesen Schritt als Datei bereitlegen (Besitzer root, 600).
  2. `systemctl stop inbox`, die alte Datenbank samt `-wal` und `-shm` zur Seite legen (nicht löschen).
  3. `bash <ORDNER>/software/betrieb/wiederherstellen.sh --schluessel <SCHLUESSELDATEI> <ORDNER>/sicherung/taeglich/inbox-<Zeit>.sqlite.age <ORDNER>/daten/inbox.sqlite` (oder eine Kopie von außerhalb). Das Skript entschlüsselt, prüft mit `integrity_check` und überschreibt nie ein vorhandenes Ziel.
  4. `chown <BENUTZER>:<BENUTZER> <ORDNER>/daten/inbox.sqlite`, `systemctl start inbox`, `curl http://127.0.0.1:8747/api/gesundheit` prüfen, dann den Schlüssel wieder entfernen.
  5. **Üben:** Dasselbe vor den ersten echten Daten einmal mit einer Wegwerf-Kopie des Ordners (Ziel an einem anderen Ort, ohne den Dienst anzuhalten) durchspielen und das Ergebnis im Issue vermerken. Die Tests (`tests/test_sicherung.py`) belegen denselben Weg mit erfundenen Daten.
- Im schlimmsten Fall lässt sich fast alles neu abholen. Nicht neu abholbar sind Notizen, Merkmale, bestätigte Zuordnungen, Einschätzungen, Auswahl der Gruppen und Ausnahmen. Sie sind der eigentliche Wert der Sicherung.
- Die Sicherung vor einer Aktualisierung (`aktualisieren.sh`, die letzten fünf in `sicherung/`) bleibt davon getrennt und unverschlüsselt auf dem Server; sie gilt nur dem Rückweg.

### Automatischen Bestand entfernen (#718)

Der Eingang lehnt Automatisches seit #704 ab; `python -m inbox bestand …` nimmt heraus, was davor gespeichert wurde. Regeln und Schutz stehen in [Datenmodell](datenmodell.md#automatischen-bestand-entfernen-718). Alle Ausgaben sind Zahlen, an den Quellen ändert sich nichts. Als root, `BESTAND` steht für `sudo -u <BENUTZER> env INBOX_DATEN=<DATENBANK> <ORDNER>/python/bin/python -m inbox bestand` im Ordner `<ORDNER>/software`:

1. **Probelauf auf einer Kopie:** Kopie über die Sicherungsschnittstelle von SQLite anlegen, `<DATENBANK>` ist die Kopie: `BESTAND pruefen`, `BESTAND entfernen <Sicherung>`, `BESTAND zurueckholen <Sicherung>` (die Sicherung ist hier eine zweite Kopie); danach die Kopie löschen.
2. **Anhalten:** das selbsttätige Einspielen neuer Stände pausieren, warten, bis kein Eingangslauf arbeitet, die Zeitgeber `inbox-eingang`, `inbox-eingang-sammeln` und `inbox-morgen` sowie `inbox-hinweis.path` und zuletzt `inbox` anhalten.
3. **Sichern:** über die Sicherungsschnittstelle nach `<ORDNER>/sicherung/bestand/bis-<JJJJMMTT>.sqlite` (Ordner 700, Datei 600, root). Der Tag im Namen ist der letzte Tag der Aufbewahrung (30 Tage); danach löscht sie die tägliche Sicherung (`betrieb/sichern.sh`), die Aufräumregeln der anderen Sicherungen berühren sie nicht.
4. **Entfernen:** die Sicherung für den Benutzer lesbar in den Datenordner kopieren (`install -o <BENUTZER> -m 600`, mit `cmp` vergleichen), `BESTAND entfernen <Kopie>`, die Kopie löschen. Der Befehl prüft sie zuerst (`integrity_check`, derselbe Stand, gleiche Zeilenzahlen in jeder Tabelle) und entfernt sonst nichts; das Entfernen ist eine Änderung, alles oder nichts. Dann alles wieder starten, Gesundheit prüfen, nachmessen (`BESTAND pruefen` nennt 0).

**Zurückholen** innerhalb der 30 Tage, der Dienst steht dabei wie in Schritt 2: die Sicherung für den Benutzer lesbar in den Datenordner kopieren (`install -o <BENUTZER> -m 600`), `BESTAND zurueckholen <Kopie>`, die Kopie löschen. Das holt alles Entfernte in die laufende Datenbank, ohne Neueres anzufassen; mit Nummern dahinter nur diese Unterhaltungen (die Nummern stehen in der Sicherung). Bei mehreren Läufen gehört zu jedem seine Sicherung; sie holt nur, was mit ihr entfernt wurde. Nicht zurück kommen Claudes Einordnungen, Entwürfe und „Wartet auf“-Vermerke, seine Bewertungen anderer, gebliebener Unterhaltungen, die sich nur auf Entferntes stützten, und Verknüpfungen mit Terminen, dem Überblick und den Belegen von Vorschlägen; ein Auszug verliert die Verknüpfung mit einer Person oder einem Vorgang, die es nicht mehr gibt. Ganz auf den alten Stand führt nur der Tausch der Datei wie unter „Wiederherstellen“ ab Schritt 2, dann fehlt alles, was seither dazukam (Nachrichten holt der Abruf neu, eigene Eingaben nicht).

### Zusatzadressen eigener Adressen (#368)

Der Dienst übernimmt sie beim Start, nach der Sicherung durch `aktualisieren.sh`. `python -m inbox zusatzadressen pruefen` zählt, was noch zu übernehmen wäre und was bleibt (nach dem Start 0 zu übernehmen), `python -m inbox zusatzadressen zuruecknehmen` stellt Personen, Vorschläge und Entscheidungen wieder her; danach fasst sie kein Start mehr an. Was zwischen Start und Zurücknehmen einging, behält nur die Gegenseite als beteiligt. Aufruf wie `BESTAND` oben, Ausgabe nur Zahlen.

## Aktualisieren

- Der Dienst: als root `bash <ORDNER>/software/betrieb/aktualisieren.sh --ordner <ORDNER> --benutzer <BENUTZER>`; ein bestimmter Stand mit `--stand <Commit>`. Schema-Stufen laufen von selbst.
  - Die Python-Umgebung entsteht, solange der alte Stand noch läuft. Dann hält der Dienst, die Datenbank wird gesichert und geprüft, der neue Stand startet.
  - Ist er nach 30 Sekunden nicht gesund oder scheitert ein Schritt, kommen alter Stand, alte Umgebung und die gesicherte Datenbank zurück. Was der neue Stand bis dahin geschrieben hat, ist dann weg und wird neu abgeholt.
  - Ausgang 0: läuft oder nichts zu tun. 1: nicht eingespielt, der alte Zustand gilt. 2: Auch der Rückweg ist gescheitert, von Hand nachsehen.
  - Aufgehoben werden die letzten fünf Sicherungen sowie die aktuelle und die vorige Umgebung. Die tägliche Sicherung ersetzt das nicht.
  - Änderungen an `betrieb/inbox.service` und den Vorlagen für nginx spielt das Skript nicht ein; das geschieht von Hand.
  - **Hinweis bei geänderter Vorlage:** Nach jedem Einspielen vergleicht das Skript `inbox.service`, `nginx-inbox.conf` und `nginx-inbox-zone.conf` mit dem Stand, den zuletzt jemand durchgesehen hat (`<ORDNER>/vorlagen.pruefwert`; der erste Lauf merkt ihn sich nur). Weicht eine ab, steht deren Name in `<ORDNER>/vorlage-geaendert` (eine Zeile je Vorlage, für jeden lesbar) und die Ausgabe enthält die Zeile `VORLAGE GEÄNDERT: …`; der Ausgang bleibt 0, eingespielt wird nichts. Die Datei bleibt, bis die Vorlage durchgesehen und von Hand übernommen ist; dann `aktualisieren.sh --ordner <ORDNER> --vorlage-uebernommen` (hält nichts an, ändert nur die beiden Dateien). Die automatische Auslieferung wertet die Datei als Warnung aus (henemm-infra#887).
- Die Web-App kündigt eine neue Version an und wartet auf den Tipp.
- Beeper Server: Aktualisierungen zuerst beobachten, weil sich dessen Schnittstelle ändern kann; der Beeper-Abrufer hat dafür eigene Tests gegen aufgezeichnete, erfundene Antworten.

## Laufende Kosten (grob)

- Server: vorhanden.
- Beeper: kostenlos, solange je Netzwerk ein Konto genügt (drei Netzwerke, fünf sind frei).
- Claude: der Tagesüberblick verbraucht täglich Nutzung aus dem vorhandenen Claude-Abo; die Menge wird im ersten Monat gemessen.
