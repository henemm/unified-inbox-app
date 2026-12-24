# Mini-Spec: Anmeldung und Verbinden robuster (#109)

Folge der Prüfung #108. Drei Teile: Anmeldeschritte bleiben gültig, falsche Kopplungs-Codes von fremder Seite lassen
gültige Codes nicht mehr verfallen (B2), und der Dienst bremst je Herkunft selbst (B7, erster Teil). Einzelheiten zum
vertraulichen Befund stehen nur in der Sicherheitsmeldung.

## Scope

Dateien: `inbox/anmeldung.py`, `inbox/speicher.py` (Migrationsstufe, Aufgaben je Weg), `inbox/dienst.py` (Bremse,
Herkunft, Weg an die Aufgaben), `inbox/oauth.py` (Weg beim Bestätigen), `inbox/texte_de.py` und `inbox/texte_en.py`
(`fehler.zu_viele`), `inbox/oberflaeche/app.js` (`maxlength`), `betrieb/nginx-inbox.conf`, Doku `docs/sicherheit.md`,
`docs/specs/feature/anmeldung.md`. Die Bremse kommt als kleines eigenes Modul `inbox/bremse.py`, wenn das die
Dateigrenze von `dienst.py` schont. Nicht dabei: B3, B4, B6, Meldungen bei Häufungen (#110).

## Was gebaut wird

1. **Anmeldeschritte (Aufgaben):** Jede Aufgabe trägt, über welchen Weg sie entstand (`web` = Seite der Web-App,
   `oauth` = Bestätigungsseite der Claude-App; neue Migrationsstufe, bestehende Zeilen gelten als `web`). Jeder Weg und
   jeder Zweck hat eine eigene Obergrenze offener Aufgaben (`AUFGABEN_HOECHSTENS` je Weg und Zweck, 1000). Ist sie
   erreicht, wird die neue Aufgabe abgelehnt; schon ausgegebene Aufgaben werden nie verdrängt, sie fallen nur weg,
   wenn sie abgelaufen oder verbraucht sind. Beim Einlösen muss der Weg passen (Web-App-Anmeldung nur mit `web`,
   Bestätigung der Claude-App nur mit `oauth`).
2. **Kopplungs-Code (B2):** 8 Ziffern statt 6. Falsche Eingaben zählen je Herkunft: nach 5 Fehlversuchen ist nur diese
   Herkunft 10 Minuten für Codes gesperrt (Ablehnung wie bei einem falschen Code). Alle offenen Codes verfallen erst
   nach 500 Fehlversuchen insgesamt. Begründung: Die Ratechance je Code bleibt gleich, 500 Versuche auf 100 Millionen
   Möglichkeiten sind dieselbe Wahrscheinlichkeit wie bisher 5 auf 1 Million (1 zu 200 000), aber wenige Versuche
   von fremder Seite lassen den Code des Betreibers nicht mehr verfallen.
3. **Bremse im Dienst je Herkunft (B7, erster Teil):** Token-Eimer je Herkunft in `_zugang`. Eng (10 je Minute,
   Vorrat 5) für die offenen Anmeldeschritte (`/api/anmeldung/aufgabe`, `…/anlegen`, `…/anmelden`, `/oauth/aufgabe`,
   `/oauth/bestaetigen`), großzügig (600 je Minute, Vorrat 100) für Konnektor und übrige Claude-App-Pfade (`/mcp`,
   `/oauth/register`, `/oauth/authorize`, `/oauth/token`, die beiden Beschreibungen). Überschreitung: Status 429 mit
   Fehler `zu_viele` (Text im Katalog, Deutsch und Englisch).
4. **Herkunft:** Kommt die Verbindung von der eigenen Maschine (Loopback, also vom eigenen Web-Server), gilt der Kopf
   `X-Real-IP`, den die Vorlage des Web-Servers selbst aus der Gegenstelle setzt; sonst die Gegenstelle der
   Verbindung. Ein vom Aufrufer gesetzter `X-Forwarded-For` wird nie gelesen. IPv6-Adressen zählen je /64-Netz,
   IPv4 je Adresse; Unlesbares zählt als eine gemeinsame Herkunft „unbekannt“.
5. **Begrenzte Zähltabellen:** Eimer und Fehlversuchs-Zähler stehen nur im Speicher des Dienstes, je höchstens
   10 000 Herkünfte; volle, ruhende Einträge (Eimer voll, Sperre abgelaufen) fallen zuerst weg, die am längsten unbenutzten zuerst; aktive Einträge (Eimer nicht voll, Sperre läuft) werden nie verdrängt.
   Ist die Tabelle trotzdem voll, teilen sich neue Herkünfte einen gemeinsamen Eimer (lieber zu streng als offen).
6. **Web-Server-Vorlage:** `/oauth/aufgabe` und `/oauth/bestaetigen` kommen unter die enge Zone `inbox_anmeldung`
   (Vorrat 5); die übrigen Claude-App-Pfade bleiben in `inbox_konnektor`.
7. **Alle Stellen mit sechs Ziffern:** Erzeugung und Prüfung im Dienst, Hinweistext der Kommandozeile und Seite
   Einstellungen (zeigen nur den Code, bleiben wortgleich), Eingabefeld (`maxlength` 8), Doku `docs/sicherheit.md`
   und `docs/specs/feature/anmeldung.md`, Tests.

## Sichtbare Änderung

- Der Kopplungs-Code hat 8 statt 6 Ziffern (Kommandozeile, Einstellungen, Eingabe auf „Erstes Gerät“). Sonst kein
  neues Bild, keine neue Seite.
- Neuer Fehlertext bei zu vielen Versuchen: „Zu viele Versuche in kurzer Zeit. Bitte warte eine Minute und versuche
  es dann noch einmal.“ / „Too many attempts in a short time. Please wait a minute and try again.“

## Acceptance Criteria

- **AC-1:** Given eine Anmeldung auf der Web-App hat ihre Aufgabe bekommen / When danach über die Claude-App-Seite und die Web-App zusammen mehr Aufgaben angefordert werden, als die Obergrenze zulässt / Then gelingt die Anmeldung mit der ersten Aufgabe weiterhin, und überzählige neue Aufgaben werden abgelehnt.
- **AC-2:** Given eine Aufgabe, die über einen Weg entstand / When sie über den anderen Weg eingelöst wird / Then lehnt der Dienst ab, und die Aufgabe ist verbraucht.
- **AC-3:** Given ein gültiger Kopplungs-Code des Betreibers / When eine fremde Herkunft fünfmal und mehr einen falschen Code eingibt / Then ist nur diese Herkunft zehn Minuten gesperrt, und der Code des Betreibers gelingt von seiner Herkunft weiter.
- **AC-4:** Given offene Kopplungs-Codes / When insgesamt 500 falsche Eingaben aus beliebigen Herkünften eingehen / Then verfallen alle offenen Codes, und der Zähler beginnt neu.
- **AC-5:** Given ein neu ausgestellter Kopplungs-Code / When er auf Kommandozeile, Einstellungen oder per Schnittstelle erscheint / Then hat er genau acht Ziffern, und Codes mit sechs Ziffern werden nicht mehr angenommen.
- **AC-6:** Given eine Herkunft / When sie die offenen Anmeldeschritte schneller als die enge Bremse aufruft / Then bekommt sie Status 429 mit Fehler `zu_viele` und Text in ihrer Sprache, während eine andere Herkunft zugleich normal durchkommt.
- **AC-7:** Given die Claude-App ruft Konnektor und Anmeldung in üblicher Menge auf (bis 100 Aufrufe am Stück) / When der Dienst bremst / Then wird sie nicht ausgesperrt.
- **AC-8:** Given eine Anfrage über den eigenen Web-Server / When sie einen eigenen `X-Forwarded-For` oder (ohne Loopback-Gegenstelle) einen eigenen `X-Real-IP` mitschickt / Then zählt die Bremse die echte Gegenstelle, nicht den mitgeschickten Wert.
- **AC-9:** Given IPv6-Herkünfte aus demselben /64-Netz / When sie abwechselnd Anmeldeschritte aufrufen / Then teilen sie sich einen Eimer und einen Fehlversuchs-Zähler.
- **AC-10:** Given mehr als 10 000 verschiedene Herkünfte / When sie nacheinander ankommen / Then bleibt die Zähltabelle bei höchstens 10 000 Einträgen und der Dienst bremst weiter.
- **AC-11:** Given die Vorlage des Web-Servers / When sie geprüft wird / Then stehen `/oauth/aufgabe` und `/oauth/bestaetigen` unter der engen Zone, die übrigen Claude-App-Pfade unter der großzügigen.

## Was darf sich nicht ändern

- Alle Fehlschläge bei Anmeldung und Code lauten weiter gleich (eine Sperre sieht aus wie ein falscher Code).
- Aufgabe gilt 2 Minuten und wird beim ersten Gebrauch verbraucht, auch bei Misserfolg.
- Nur lesen an den Quellen; keine neue Abhängigkeit; Sitzungen, Passkeys und Zugänge unverändert.
- Gesundheitsprüfung und Seiten ohne Anmeldung werden nicht gebremst.

## Test Plan

Zuerst rot, dann grün: `tests/test_anmeldung.py` (Aufgaben je Weg, Codes, Fehlversuche je Herkunft, Gesamtgrenze),
`tests/test_dienst_anmeldung.py` und `tests/test_oauth*.py` (Bremse, 429, Herkunft, /64, Weg über die Schnittstelle),
`tests/test_betrieb.py` (Vorlage des Web-Servers). Bestehende Tests mit sechs Ziffern werden auf acht umgestellt.
Danach die ganze Testreihe einmal.

## Definition of Done

- Alle AC durch Tests belegt, zuerst rot, dann grün; ganze Testreihe grün.
- Gegenprüfung (Adversary) ohne offenen Befund.
- Ausgeliefert, auf der Instanz eingespielt (Dienst und Web-Server), dort Anmeldeseite, Anmeldung und Konnektor
  geprüft; Sicherheitsmeldung danach veröffentlicht oder geschlossen.

## Manuelle Test-Schritte

Keine; alles über automatische Tests, dazu nach dem Einspielen auf der Instanz: Anmeldeseite lädt, Anmeldung und
Konnektor antworten.

## Inline-Test (wird während Implementierung geschrieben)

- [ ] Aufgaben je Weg begrenzt, keine Verdrängung, Weg beim Einlösen geprüft (AC-1, AC-2)
- [ ] Fehlversuche je Herkunft, Gesamtgrenze 500, acht Ziffern (AC-3 bis AC-5)
- [ ] Bremse eng und großzügig, 429 mit Text, Herkunft, /64, begrenzte Tabelle (AC-6 bis AC-10)
- [ ] Vorlage des Web-Servers (AC-11)

## Klarstellungen

Vom Tech Lead nach der Gegenprüfung (2026-12-24):

- **Volle Tabellen (Punkt 5):** „danach die ältesten“ heißt: unter den ruhenden Einträgen die am längsten unbenutzten
  zuerst. Aktive Einträge werden nie verdrängt, sonst könnte ein Angreifer mit vielen Herkünften eine laufende Sperre
  aufheben. Ruht keiner, teilen sich neue Herkünfte den gemeinsamen Eintrag (lieber zu streng als offen).
- **Gesamtgrenze 500:** Es zählen nur Fehler, solange ein Code offen ist; ohne offenen Code gibt es nichts zu erraten.
  Versuche einer gesperrten Herkunft werden nicht geprüft und zählen nicht mit.
- **Restzähler:** Verfallen Codes von selbst, beginnt der Gesamtzähler nicht neu; Restfehler zählen beim nächsten Code
  mit. Das macht die Grenze nur strenger und braucht viele Herkünfte, bleibt deshalb so.
