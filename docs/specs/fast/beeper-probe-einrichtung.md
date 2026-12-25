---
entity_id: beeper-probe-einrichtung
type: feature
created: 2026-12-25
updated: 2026-12-25
status: entwurf
workflow: beeper-probe-einrichtung
version: "1.0"
tags: [beeper, whatsapp, signal, probe, betrieb]
---

# Beeper-Probe: verbundene Netze überspringen, Programme ins Repo (Issue #5)

## Approval

- [ ] Approved

## Purpose

Im zweiten Lauf hat die Kopplung von Signal und WhatsApp geklappt, die Einrichtung hielt WhatsApp aber für gescheitert und brach ab. Der nächste Lauf nutzt die bestehenden Kopplungen: Er erkennt verbundene Netze, überspringt sie und startet die Messwoche, ohne dass etwas neu gescannt wird. Die Programme der Probe liegen dafür mit Tests im Repo statt nur auf dem Server.

## Source

- **Neu im Repo (bisher nur auf dem Server):** `betrieb/beeper-probe/beeper-probe` (Einrichtung), `betrieb/beeper-probe/probe.py` (Messung, Wächter), `betrieb/beeper-probe/*.service` und `*.timer` (fünf Vorlagen), `betrieb/beeper-probe/beeper-probe.beispiel` (Einstellungen).
- **Neu:** `tests/test_beeper_probe.py`.
- **Geändert:** `docs/kanaele.md`, `docs/betrieb.md`, `docs/offene-entscheidungen.md`.

## Festlegungen

| Thema | Festlegung |
|---|---|
| Netz schon verbunden | Vor dem Koppeln sieht die Einrichtung den Zustand der Konten an. Verbunden heißt: kein Fenster, kein Code, weiter mit dem nächsten Netz. |
| Warten nach dem Start | Bestand die Anmeldung schon, wartet die Einrichtung je Netz bis zu 60 Sekunden auf „verbunden“, bevor sie urteilt. Sonst sähe ein Netz, das nach dem Start erst wieder hochfährt, wie ein nicht gekoppeltes aus. |
| Platz belegt (`limit_reached`) | Ist das Netz nicht verbunden, sein Platz aber belegt, wird nicht gekoppelt. Eigener Hinweis, Ende, Beeper aus; Schritt im Protokoll `<netz>-belegt`. Weitermachen ohne dieses Netz gibt es hier nicht: Ein Konto, das neu verbunden werden will, ist ein Warnzeichen, der Wächter hielte ohnehin an. |
| Fehler beim Koppeln | Nach einem Fehler von `accounts add` zählt der Zustand des Netzes (bis zu 20 Sekunden nachsehen). Verbunden gilt als Erfolg. Sonst: Platz belegt führt zum Hinweis oben, nur ein freier Platz führt zu „Neuen Code zeigen“. |
| Zwei Kennungen je Netz | Je Netz zählt ein Zustand. Eine abgeschaltete Kennung zählt nur, wenn es keine andere gibt. Unter den übrigen zählt der schlechteste Zustand. Warntexte werden an allen Kennungen geprüft. Gilt für Einrichtung, Wächter, Messung und Rückblick. |
| Geräteprüfung | Meldet Beeper nach dem Start nur, dass es noch abgleicht (`initializing`, `needs-first-sync`), ist keine Bestätigung auf einem anderen Gerät nötig; die Einrichtung wartet bis zu 60 Sekunden und macht dann weiter. Bei einem neu angelegten Konto bleibt der Ablauf, wie er ist. |
| Zugang | Entschieden vom Tech Lead am 25.12.2026, steht in `docs/offene-entscheidungen.md`: Beeper Server ohne Bildschirm gibt nur den vollen Zugang aus; einen, der nur lesen darf, stellt dort niemand aus ([Beeper](https://developers.beeper.com/desktop-api/auth), [beeper/cli#84](https://github.com/beeper/cli/issues/84)). Der Versuch, ihn zu holen, und die Schreibprobe entfallen. Stattdessen stellt das Messprogramm nur Anfragen von einer festen Liste (GET: Konten, Chatliste, ein Chat, dessen Nachrichten, Suche); alles andere weist es ab, bevor etwas hinausgeht. Vor jedem Dauerbetrieb prüft eine unabhängige Sitzung den Zugang erneut (#108). |
| Zugang abgelaufen | Andere Nutzer melden, dass Beeper Server den Zugang aus der Anmeldung nach einiger Zeit ablehnt ([beeper/cli#14](https://github.com/beeper/cli/issues/14)). Bestand die Anmeldung schon, prüft die Einrichtung ihn zuerst. Lehnt Beeper ihn ab (401 oder 403), endet sie mit dem Schritt `zugang-abgelehnt`, ohne etwas zu koppeln. |
| Keine Instanzdaten | Leitstand, Benutzer und Programm für Meldungen stehen in `/etc/beeper-probe.conf` (`LEITSTAND`, `MELDE_BENUTZER`, `MELDE_PROGRAMM`). Fehlt eine Angabe, wird nichts gemeldet; die Probe läuft trotzdem. |
| Unverändert | Kein `--login-id`, kein Trennen; nichts senden, nichts als gelesen markieren; nach „angehalten“ kein Neustart; Zeitgrenze 45 Minuten. |

### Texte im Fenster (neu oder geändert)

| Wo | Text |
|---|---|
| Willkommen, Konto besteht schon | „Dein Beeper-Konto ist schon angemeldet. Die Einrichtung sieht nach, ob Signal und WhatsApp noch verbunden sind, und startet dann die Probe. Das dauert wenige Minuten. / Halte dein iPhone bereit, falls doch ein QR-Code zu scannen ist. / Beeper liest danach eine Woche lang mit, die Probe schreibt nichts. Du kannst jederzeit abbrechen, dann wird Beeper wieder ausgeschaltet.“ |
| Beim Nachsehen | „Einen Moment: Die Einrichtung sieht nach, ob Signal verbunden ist.“ (ebenso WhatsApp) |
| Titel der Kopplung | „Signal“ und „WhatsApp“ statt „Schritt 1 von 2“ und „Schritt 2 von 2“; im WhatsApp-Text entfällt „Signal ist verbunden. Jetzt WhatsApp:“ |
| Platz belegt | Titel „Signal ist nicht erreichbar“: „Signal ist bei Beeper schon angemeldet, aber gerade nicht verbunden. Damit keine zweite Anmeldung entsteht, wird nichts neu gekoppelt. / Beeper ist wieder ausgeschaltet und liest nichts mit. Du musst nichts tun: Claude sieht es und meldet sich.“ (ebenso WhatsApp) |
| Fertig | „Lass Signal noch offen, bis dort die Übertragung fertig ist.“ steht nur da, wenn Signal in diesem Lauf gekoppelt wurde. |

## Alternativen

- Neuverbindung mit `--login-id` oder Trennen und neu koppeln: verworfen, unnötige weitere Anmeldungen erhöhen das Sperrrisiko.
- Probe über Beeper Desktop, das einen nur lesenden Zugang ausstellen kann: verworfen, braucht einen Rechner mit Bildschirm und kippt die Entscheidung „Beeper Server auf dem Server“.

## Scope

### Estimated Changes

- Übernahme vorhandener Programme (rund 900 Zeilen) ohne neue Funktion; Änderungen daran etwa +110/−100 Zeilen in zwei Programmdateien. Dazu Tests und Doku.

### Nicht in diesem Paket

Der dritte Lauf selbst (nur auf das Wort des Betreibers), der Abrufer für den Dienst, Gruppen, die unabhängige Prüfung (#108).

## Acceptance Criteria

- **AC-1:** GIVEN Signal und WhatsApp sind verbunden / WHEN die Einrichtung läuft / THEN wird kein Netz gekoppelt, die Probe startet und der Zustand nennt beide Netze.
- **AC-2:** GIVEN die Anmeldung bestand schon und ein Netz verbindet sich erst einige Sekunden nach dem Start / WHEN die Einrichtung läuft / THEN wartet sie und koppelt nicht neu.
- **AC-3:** GIVEN nur Signal ist verbunden und der Platz für WhatsApp ist frei / WHEN die Einrichtung läuft / THEN wird Signal übersprungen und nur WhatsApp gekoppelt.
- **AC-4:** GIVEN der Platz eines Netzes ist belegt und es verbindet sich nicht / WHEN die Einrichtung läuft / THEN erscheint der eigene Hinweis, es wird nicht gekoppelt, Beeper ist aus und das Protokoll nennt `<netz>-belegt`.
- **AC-5:** GIVEN `accounts add` endet mit Fehler, das Netz ist danach aber verbunden / WHEN die Einrichtung urteilt / THEN gilt die Kopplung als gelungen und es gibt keinen weiteren Versuch.
- **AC-6:** GIVEN ein Netz hat eine verbundene und eine abgeschaltete Kennung, in beliebiger Reihenfolge / WHEN der Wächter läuft / THEN hält er nicht an und führt das Netz als verbunden.
- **AC-7:** GIVEN alle Kennungen eines Netzes sind abgeschaltet, oder eine nicht abgeschaltete verlangt ein Neuverbinden, oder eine beliebige trägt einen Warntext / WHEN der Wächter läuft / THEN hält er an.
- **AC-8:** GIVEN ein Netz mit zwei Kennungen / WHEN gemessen wird / THEN nennt die Messung den zusammengefassten Zustand und bestimmt den Rückblick über die aktive Kennung.
- **AC-9:** GIVEN das Messprogramm läuft durch Messung und Wächter / WHEN es Beeper anfragt / THEN kommen dort nur Anfragen von der festen Leseliste an.
- **AC-9b:** GIVEN jemand ruft im Messprogramm Senden, Gelesen-Markieren oder eine andere nicht gelistete Anfrage auf / WHEN sie gestellt werden soll / THEN wird sie abgewiesen und erreicht den Dienst nie.
- **AC-10:** GIVEN ein bestehendes Konto meldet beim Start `initializing` oder `needs-first-sync` / WHEN die Geräteprüfung läuft / THEN erscheint keine Aufforderung, ein anderes Gerät zu bestätigen.
- **AC-11:** GIVEN der Betreiber bricht ab oder ein Schritt scheitert / WHEN die Einrichtung endet / THEN sind Beeper-Dienst und beide Zeitgeber ausgeschaltet.
- **AC-12:** GIVEN die Dateien unter `betrieb/beeper-probe/` / WHEN sie geprüft werden / THEN enthalten sie keine Benutzernamen, Heimatpfade oder Adressen der Instanz.
- **AC-13:** GIVEN die Anmeldung bestand schon und Beeper lehnt den gespeicherten Zugang ab / WHEN die Einrichtung läuft / THEN endet sie mit dem Schritt `zugang-abgelehnt`, koppelt nichts und schaltet Beeper aus.

## Test Plan

`tests/test_beeper_probe.py`: Das echte Skript läuft in einem Pseudo-Terminal gegen einen nachgebauten Beeper-Dienst mit erfundenen Konten; Fenster, `systemctl` und das Beeper-Werkzeug sind Attrappen, die ihre Aufrufe mitschreiben. `probe.py` läuft als echtes Programm gegen denselben Nachbau. Nach dem Ausliefern: installierte Fassung mit der im Repo vergleichen, Skript im Testmodus auf dem Server durchspielen, Beeper-Dienst und Zeitgeber sind aus.

## Definition of Done

- Alle Akzeptanzkriterien sind durch grüne Tests belegt, die vorher rot waren; die übrigen Betriebstests bleiben grün.
- Die neue Fassung ist auf dem Server installiert und stimmt mit dem Repo überein; Beeper-Dienst und beide Zeitgeber sind aus. In `/etc/beeper-probe.conf` sind Leitstand, Benutzer und Programm für Meldungen gesetzt.
- `docs/kanaele.md` beschreibt Ablauf und Zugang so, wie sie sind; die Entscheidung zum Zugang steht in `docs/offene-entscheidungen.md`.
- Issue #5 nennt den Stand und die neuen Texte im Wortlaut; es bleibt offen, bis die Messwoche ausgewertet ist.

## Klarstellungen

Vom Tech Lead am 25.12.2026 beim Schreiben der Tests festgelegt; Umfang und sichtbares Verhalten bleiben.

- **Erst ausschalten, dann Hinweis:** Sagt ein Fenster „Beeper ist wieder ausgeschaltet“, ist Beeper zu diesem Zeitpunkt schon aus, auch wenn das Fenster offen bleibt.
- **Warntext in der Einrichtung:** Trägt eine Kennung einen Warntext, hält die Einrichtung an wie der Wächter (Zustand „angehalten“, kein Koppeln, allgemeiner Abbruchtext).
- **Beide Netze zuerst ansehen:** Bevor das erste Netz gekoppelt wird, steht für beide fest, ob sie verbunden, frei oder belegt sind. Ist eines belegt, wird auch das andere nicht gekoppelt.
- **Geräteprüfung:** Geht der Abgleich in einen anderen Zustand als „bereit“ über, folgt die bisherige Aufforderung zum Bestätigen.
- **Rückblick bei zwei aktiven Kennungen:** Es zählt der früheste Tag.
- **Fehlt die ganze Einstellungsdatei,** endet die Einrichtung wie bisher sofort mit Hinweis.

Nach der ersten Runde der Gegenprüfung am 25.12.2026 ergänzt:

- **Letzter Blick vor dem Start:** Bevor die Probe startet, liest die Einrichtung die Konten noch einmal, auch nach einer gelungenen Kopplung. Ein Warntext hält sie an, auch zwischen den beiden Kopplungen. Jedes Netz der Probe hat bis zu 60 Sekunden Zeit für „verbunden“; danach genügt auch „verbindet sich gerade“ (`connecting`), denn ein Abschalten würde eine laufende Übertragung abbrechen. Jeder andere Zustand führt zum Hinweis „… ist nicht erreichbar“, Schritt `<netz>-belegt`, Beeper aus.
- **Erwartete Netze im Wächter:** Für die Netze, mit denen die Probe gestartet ist, zählt der Wächter „getrennt“ (`disconnected`) und „verschwunden“ von Anfang an, nicht erst, wenn er sie einmal verbunden gesehen hat. „Verbindet sich gerade“ (`connecting`) zählt weiterhin erst, wenn das Netz einmal verbunden war: Nach einer frischen Kopplung kann die Übertragung länger als 30 Minuten dauern, und nach „angehalten“ gibt es keinen neuen Start. Reste eines früheren Laufs zählen nicht. Angehalten wird nach drei Läufen in Folge „getrennt“ oder nach sechs Läufen in Folge ohne Verbindung; ein Wechsel von „verbindet sich gerade“ zu „getrennt“ beginnt für die Dreierfolge neu.
- **Protokollsuche im Wächter:** Sie läuft auch, wenn die Konten nicht lesbar sind. Ein Warnmuster hält dann an; ein Abmeldemuster nur, wenn ein nicht verbundenes Netz bekannt ist.
- **Lesetest:** Eine Chat-Kennung, die nicht auf die Leseliste passt, wird übersprungen und gezählt (`uebersprungen`). Der Rückblick wird auch dann bestimmt, wenn der Lesetest scheitert; scheitert er selbst, versucht es die nächste Messung wieder. Die Leseliste bleibt, wie sie ist.
