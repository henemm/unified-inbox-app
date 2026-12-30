# Architektur

## Überblick

```
  Quellen                         Server (ein Dienst)                    Zugänge

  IMAP-Konten  ───────────┐
  Kalender     ───────────┤     ┌─────────────────────────────┐
  Beeper Server ──────────┼──►  │ Abruf je Quelle (nur lesen) │      öffentlich, mit Anmeldung:
   (WhatsApp, Signal,     │     │            │                │      ┌─ Web-App (PWA), Passkey
    LinkedIn)             │     │            ▼                │      │
  Mac zu Hause ───────────┘     │ Speicher: eine Stelle für   │ ◄────┼─ Konnektor (MCP)
   (iMessage, schiebt selbst,   │ alle Handlungen             │      │   für die Claude-App
    über das private Netz)      │            │                │      │
                                │   SQLite (eine Datei)       │      └─ Mitteilungen (Web-Push)
                                └─────────────────────────────┘
                                                                     nur privates Netz:
                                                                     Claude Code, Morgen-Sitzung,
                                                                     Beeper, Verwaltung
```

Seit dem 23.12.2026 sind Web-App und Konnektor aus dem Internet erreichbar (`adr/0002-zugang-im-internet.md`).

## Grundentscheidungen

Bewährte Muster:

- **Python 3.12+, aiohttp, SQLite** aus der Standardbibliothek. Ein Prozess, eine Datei als Datenbank.
- **Eine Stelle für alle Handlungen:** ein Modul `speicher` mit einer Klasse, deren Methoden Web-Schnittstelle und Konnektor gleichermaßen aufrufen. Neue Fähigkeiten kommen zuerst dort hinein, dann in beide Türen.
- **Regeln ohne Datenhaltung** in einem eigenen Modul (Zuordnen von Kennungen, Einstufen von Mails, „wartet auf mich“). Gut zu testen, ohne Netz.
- **Schema-Stufen:** Die Datenbank wächst über eine Liste von Stufen (`PRAGMA user_version`); eine alte Stufe wird nie geändert.
- **Textkatalog** je Sprache (Deutsch, Englisch), kein sichtbarer Text im Code.
- **Konnektor von Hand:** MCP über HTTP als einfache JSON-RPC-Nachricht hinein, JSON heraus, ohne zusätzliche Bibliothek.
- **Web-App ohne Bauschritt:** HTML-Gerüst, ein Stilblatt, ein Skript-Modul, kein Framework. Strenge Inhaltsrichtlinie (nur eigene Quellen).
- **Service Worker, Versionshinweis, Web-Push von Hand:** eigene, kleine Lösungen ohne Fremdbibliothek.
- **Einstellungen aus der Umgebung**, Vorlage im Repo, Werte nur auf dem Server.
- **Sicherung** über die Backup-Schnittstelle von SQLite, täglich, geprüft.
- **Arbeitsablauf:** Spec zuerst, Tests, je Arbeitspaket eine Sitzung (agent-os-openspec).

## Was anders ist als bei einer einfachen Web-App

| Thema | Üblich | Hier | Warum |
|---|---|---|---|
| Zugang | geheimer Link genügt | Passkey für die Web-App, Anmeldung für den Konnektor | Hier liegen alle privaten und geschäftlichen Nachrichten |
| Daten kommen von | Menschen und Claude | fremden Absendern | Inhalte können Anweisungen an eine KI enthalten ([Sicherheit](sicherheit.md)) |
| Sichtbarkeit für Claude | alles | Ausnahmen je Konto und Person | Geschäftliches und Vertrauliches soll draußen bleiben können |
| Hintergrundarbeit | Erinnerungen, Sicherung | dazu dauernder Abruf vieler Quellen | Abruf muss neu aufsetzen können und Ausfälle melden |
| Menge | Hunderte Einträge | Zehntausende Nachrichten | Volltextsuche (FTS5), Blättern statt „alles laden“ |
| Vorrat ohne Netz | wenige Haken | 30 Tage Nachrichten | IndexedDB statt `localStorage` |
| Verbindung | `online`-Ereignis | Frist je Abruf, Vorrat nach kurzer Geduld, Nachfrage alle 15 s ohne Netz, zurück nur mit Antwort | Muster der erprobten Web-Apps Kotoba und Gregor; `online` meldet keinen erreichbaren Dienst (#435) |
| Schreiben durch Claude | fachliche Inhalte | nur Einordnungen im eigenen System | Claude kann über diesen Konnektor nichts nach außen senden |

## Bausteine

### Abruf

Je Quelle ein Abrufer hinter derselben schmalen Schnittstelle:

- `abholen(seit_marke) → neue Rohnachrichten, neue Marke`
- `zustand() → läuft | gestört (seit wann, warum)`

Der Abruf merkt sich je Konto eine **Marke** (bei IMAP: Ordner, UIDVALIDITY, letzte UID; bei Beeper: Zeitpunkt oder Kennung der letzten Nachricht; bei iMessage: letzte Zeilennummer). Nach einem Neustart setzt er dort auf. Jede Rohnachricht trägt eine **Kennung der Quelle**; dieselbe Nachricht zweimal abzuholen ändert nichts.

Die Abrufer laufen als Aufgaben im selben Prozess. Was blockiert (IMAP aus der Standardbibliothek), läuft in einem eigenen Thread. Ein gestörter Abrufer zieht die anderen nicht mit.

**Gruppen:** Der Abrufer für Chats kennt die Liste der Gruppen, speichert aber nur Nachrichten aus ausgewählten Gruppen.

### Vereinheitlichen

Aus der Rohnachricht wird eine Nachricht im gemeinsamen Format ([Datenmodell](datenmodell.md)): Kanal, Unterhaltung, Richtung (von mir, an mich), Absender und Empfänger als Kennungen, Zeitpunkt, Text, Anhänge als Verweis. HTML-Mails werden zu lesbarem Text; das Original bleibt abrufbar.

### Personen zuordnen

Jede Kennung (Adresse, Nummer, Profil) gehört zu höchstens einer Person. Unbekannte Kennungen legen eine neue Person an, außer bei Rundschreiben und automatischen Absendern. Regeln für sicheres Zusammenführen und für Vorschläge stehen im [Datenmodell](datenmodell.md#personen-und-kennungen).

### Termine verknüpfen

Kalender-Einträge aus beiden Kalendern werden eingelesen und über drei Wege mit Nachrichten verbunden: Einladung mit derselben Termin-Kennung (sicher), Teilnehmer-Adressen zu Personen (sicher), Vorschlag von Claude mit Beleg (vermutet).

### Anmeldung

Ein eigenes Modul für Passkeys, Sitzungen und Konnektor-Zugänge. Jede Anfrage an Schnittstelle und Konnektor geht zuerst dort hindurch; es gibt keinen Weg daran vorbei.

Gebaut ist die Anmeldung für die Web-App (`inbox/anmeldung.py`, [Stand der Technik](umsetzung.md#stand-der-technik-nach-paket-4a-anmeldung-mit-passkey)):

- **Aufteilung:** `anmeldung.py` prüft die Passkey-Antworten (ES256 mit `cryptography`, kleiner CBOR-Leser von Hand) und kennt Aufgaben, Codes und Sitzungen; die Datenhaltung liegt in `speicher.py` (Stufe 8), `dienst.py` reicht nur weiter und setzt das Cookie.
- **Ablauf:** Kopplungscode (Kommandozeile oder angemeldetes Gerät) → Aufgabe → Passkey anlegen → Sitzung als Cookie `__Host-sitzung`. Weitere Anmeldung: Aufgabe → Unterschrift → Sitzung.
- **Prüfstelle:** `_zugang` in `dienst.py` öffnet für eine gültige Sitzung oder den Schlüssel der Instanz; alles andere bekommt dieselbe Antwort (401). Schreibende Aufrufe mit Sitzung verlangen den passenden `Origin`.
- **Geheimnisse** (Code, Sitzung) stehen nur als Prüfwert in der Datenbank; eine Aufgabe gilt einmal und kurz.

Dazu kommt die Anmeldung der Claude-App am Konnektor (`inbox/oauth.py`, [Stand der Technik](umsetzung.md#stand-der-technik-nach-paket-5d-anmeldung-der-claude-app-oauth)):

- **Aufteilung:** `oauth.py` führt das Verfahren (OAuth 2.1 mit PKCE, von Hand) und nutzt die Passkey-Prüfung aus `anmeldung.py` für die Bestätigung; `speicher.py` hält Programme, Codes und Zugänge (Stufe 9), `dienst.py` stellt die Adressen bereit.
- **Ablauf:** Programm-Anmeldung (nur Rückweg von claude.ai) → Bestätigungsseite mit Passkey → Code (60 Sekunden, einmal) → Zugang der Art `claude_app` (1 Stunde, erneuerbar, widerrufbar).
- **Prüfstelle:** `_zugang` lässt für `/mcp` auch einen unbefristeten Schlüssel (Claude Code) oder einen nicht abgelaufenen Zugang der Claude-App zu; Sitzung und Schlüssel der Instanz öffnen `/mcp` nicht.

### Zwei Türen

- **Web-Schnittstelle** für die Web-App: JSON, Blättern über Marken, ein Stand-Zähler für „gibt es Neues?“, Abgleich des 30-Tage-Vorrats.
- **Konnektor** für Claude: dieselben Handlungen als Werkzeuge, gefiltert um die Ausnahmen ([Konnektor](konnektor.md)). Gebaut ist das Grundgerüst: `POST /mcp` (MCP als JSON-RPC, von Hand), ein eigener Schlüssel je Zugang (nur als Hash gespeichert, widerrufbar), neun Lese-Werkzeuge (Eingang, Unterhaltung, Quellen, Nachricht, Suche, Personen, Offenes, Termine) mit `fuer_claude=True`, fremde Inhalte zwischen festen Marken, ein Leseprotokoll mit 90 Tagen Aufbewahrung ([Stand der Technik](umsetzung.md#stand-der-technik-nach-paket-5a-konnektor-grundgerüst)).

### Schreiben an Kalendern (#76, ADR 0003)

Zwei Module schreiben an Kalendern, beide abschaltbar und beide ohne Zugriff des Konnektors: `schreiben_kalender.py` (CalDAV, Notiz-Abschnitt einmaliger Termine, Schalter `_NOTIZ`) und `schreiben_google.py` (Google, stumme Parallel-Termine, Schalter `_PARALLEL`). Den Gleichlauf führen `notiz_job.py` und `parallel_job.py` nach einem gelungenen Abruf des Kalenders; ein Fehler dort lässt den Abruf grün, der Kurzcode steht im Schreibzustand (`schreibzustaende`). `schreiben_google` hat eine technische Sperre (Merker plus Original vor jedem Ändern oder Löschen per `events.get`); der Abruf übergeht Parallel-Termine.

### Senden (Ausbaustufe „Antworten“)

Gesendet wird nur über die Web-Schnittstelle: `POST /api/nachrichten/{id}/antwort` (#124) und `POST /api/entwuerfe/{id}/senden` (#201). Beide öffnen nur mit angemeldeter Sitzung und passendem `Origin`; der Schlüssel der Instanz bekommt `nur_sitzung`, der Konnektor erreicht sie nicht und hat kein Werkzeug zum Senden (er importiert `senden` auch mittelbar nicht). `senden.py` arbeitet in Teilen: Eintrag „offen“ im Protokoll, Übermitteln an den SMTP-Server im Nebenfaden, Ergebnis eintragen, dann eine Kopie in „Gesendet“ ablegen (IMAP APPEND, ebenfalls im Nebenfaden), Ablage eintragen. Die Datenbank bleibt im Hauptfaden, weil SQLite an seinen Faden gebunden ist. Die Ablage ist die einzige Stelle, an der der Dienst an einer Quelle schreibt; der Abruf (`abruf_mail.py`) bleibt nur lesend.

Entwürfe (#201) liegen in der Web-Schnittstelle unter `GET`/`POST /api/nachrichten/{id}/entwuerfe` (lesen, selbst anlegen mit `{text}`) und `POST /api/entwuerfe/{id}/aendern` (`{text}`), `…/verwerfen` (leer) und `…/senden` (`{einmal_schluessel}`), alle nur mit Sitzung. Beim Senden kommen Text, Herkunft und `geaendert` aus `entwurf_senden_vorbereiten`, nie aus dem Körper; danach setzt `entwurf_gesendet` den Entwurf auf `gesendet`. Eine Sperre je Entwurf im Dienst gibt jedem zweiten gleichzeitigen Aufruf `laeuft` (409).

Der Ausgang (#181) ist nur lesbar: `GET /api/ausgang?anzahl=N` (1 bis 200, Vorgabe 50; jüngste zuerst, ohne Text, mit `weitere`) und `GET /api/ausgang/{id}` (mit Text, den der Speicher nur ausgibt, wenn er zum Prüfwert passt). Beide nur mit Sitzung; für Claude und den Konnektor gibt es sie nicht, jede andere Methode als GET bekommt 405.

### Keine KI im Dienst

> **Vorgeschlagen zur Ablösung (#287, [`adr/0004-assistenz-mit-sprachmodell.md`](adr/0004-assistenz-mit-sprachmodell.md)):** Nach der Produktentscheidung vom 26.12.2026 („Assistenz mit Sprachmodell“, `produkt.md`) bewertet Claude jede neue Nachricht in einem eigenen Eingangslauf (`claude -p` über das Abo, eigener Prozess, nicht der Dienst). Der Dienst selbst bleibt ohne Modell und prüft Belege; die festen Regeln sind Absicherung und Rückfall. Gilt, sobald der Betreiber das Konzept freigibt.

Auch das Stilprofil (#118, `inbox/stil.py`, Tabelle `stilprofile` seit Datenbank-Stufe 20) entsteht ohne Modell: Wortlisten und Zählregeln über die gesendeten Mails. Claude liest es über den Konnektor (`stil_lesen`) nur und ändert es nicht ([Stand der Technik](umsetzung.md#stand-der-technik-nach-118-stilprofil-nach-regeln-aus-gesendet)).

Der Dienst ruft kein Sprachmodell auf. Alles Unscharfe (zusammenfassen, einschätzen, Herkunft vermuten) macht Claude von außen über den Konnektor und schreibt das Ergebnis mit Beleg zurück. Vorteile: Der Dienst bleibt einfach und prüfbar, er funktioniert auch ohne KI, und es ist immer sichtbar, was Tatsache und was Einschätzung ist.

## „Wer ist das?“ (Teil 14a)

Nachschlagen läuft über `speicher`: `nachschlagen_vorschlag` zeigt vorab, welche Suchwörter (Name, Firma) hinausgingen, und schreibt nichts; `nachschlagen` ruft die übergebene Suche auf und prüft das Ergebnis in `regeln` (Angaben nur mit erreichbarer Quelle, sonst leer); `nachschlagen_entscheiden` bestätigt oder verwirft. Das Ergebnis bleibt „ungeprüft“, bis die Person es bestätigt. Die Tabelle `nachschlagen` hält Stand (`laeuft`, `ungeprueft`, `bestaetigt`, `verworfen`), Suchwörter und Ergebnis; Bestätigen und Verwerfen stehen im Verlauf der Person. Die echte Suche über die Claude-Schnittstelle kommt mit 14b (#44).

## Mitteilungen: sieben Anlässe (#27, #523)

Ein Wächter in `mitteilungen.py` prüft jede Minute (`WAECHTER_TAKT`) sieben Anlässe (Wahl B in #523, jedes Ereignis sofort): neue Nachricht einer Person (nicht automatisch, keine Rundschreiben; nur nicht älter als `MITTEILUNG_FRISCH`, damit nachgeholter Bestand still bleibt), wichtige Nachricht (Claude stuft eine frische Unterhaltung als wichtig ein, oder eine Person mit `personen.sofort_melden` schreibt), ein offener Vorgang wechselt zu „bei dir“, Nachfassen wird fällig (frühestens `NACHFASSEN_AB` 7:30 Ortszeit, weil es am Tag hängt), jeder Termin mit Uhrzeit `TERMIN_VORHER` 30 Minuten vor Beginn (nicht abgesagt, nur Kalender für Meets, je Zeitpunkt einmal), Überblick fertig, eine Quelle ist seit mehr als 30 Minuten gestört (`AUSFALL_NACH`; angehaltene Konten zählen nicht). Eine eigene Ruhezeit gibt es nicht; die regelt das Gerät (iPhone: Fokus). Er läuft nur mit `INBOX_ADRESSE`. Die Merker liegen in `app_einstellungen` und werden auch bei ausgeschaltetem Schalter fortgeschrieben; beim ersten Lauf gilt Vorhandenes als gemeldet, ebenso für einen Anlass, der im Merker noch fehlt. Je Anlass ein Schalter (Vorgabe an), der Geräte-Schalter bleibt die Hauptsperre. Die Nutzlast trägt Name und Inhalt (#732, Regeln in `mitteilungstext.py`, ohne Modell, je Unterhaltung, Vorgang, Termin und Quelle eine Mitteilung), nur Ende-zu-Ende verschlüsselt und nie ins Protokoll; feste Wörter setzt der Service Worker aus dem Textkatalog ein, die Uhrzeit eines Termins in der Zeitzone des Geräts.

## Wissensschicht (ADR 0005, #295)

Was Claude über Nachrichten, Personen und Vorgänge weiß, liegt in der Datenbank (Stufen 38 bis 43): Extrakte je Nachricht, Akten je Person und Vorgang als Markdown mit Verweistabellen, Fassungen statt Überschreiben. Geschrieben wird nur über die Werkzeuge `extrakt_schreiben`, `akte_schreiben` und `vorgang_anlegen`, gelesen über `akten_liste`, `akten_suchen`, `akte_lesen`; der Dienst prüft Belege und Längen. Der Eingangslauf pflegt sie mit, ein Pflegelauf schreibt Akten neu, die sich auf Ausgenommenes oder Gelöschtes stützen. Die Web-App zeigt Marke „Vorgang“ und Auszüge (✦) aus denselben Methoden. Einzelheiten: [Datenmodell](datenmodell.md), [Konnektor](konnektor.md), [ADR 0005](adr/0005-wissensschicht.md).

## Austauschbarkeit

Der unsicherste Teil ist die Anbindung der Chat-Kanäle (Beeper ist jung und nennt seine Schnittstelle selbst experimentell). Deshalb kennt nur der jeweilige Abrufer seine Quelle. Fällt Beeper weg, wird ein Abrufer ersetzt (etwa durch selbst betriebene Brücken); Datenbank, Web-App und Konnektor bleiben.

## Geplanter Aufbau des Repos

```
inbox/                 der Dienst
  speicher.py          eine Stelle für alle Handlungen, Schema-Stufen
  regeln.py            Regeln ohne Datenhaltung
  mitteilungen.py      Wächter für die drei Mitteilungsanlässe (#27)
  anmeldung.py         Passkeys, Sitzungen, Konnektor-Zugänge
  oauth.py             Anmeldung der Claude-App am Konnektor (OAuth)
  bremse.py            Anmeldebremse: Token-Eimer je Herkunft (#109, siehe sicherheit.md)
  dienst.py            Web-Schnittstelle, Auslieferung der Web-App
  konnektor.py         MCP
  abruf/               ein Modul je Quelle (imap, kalender, beeper, imessage)
  texte_de.py, texte_en.py
  web/                 Web-App ohne Bauschritt
mac/                   kleines Programm für den iMac (iMessage)
betrieb/               Vorlagen für den Server
tests/                 nur erfundene Daten
docs/
```
