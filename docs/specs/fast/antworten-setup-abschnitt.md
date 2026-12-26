# Mini-Spec: Setup-Abschnitt „Antworten“ (#182)

Im Setup (Seite Einstellungen) gibt es einen neuen Abschnitt „Antworten“. Der Betreiber schaltet dort ein oder aus,
ob Claude jeden Morgen Antworten vorbereitet, sieht je Mail-Konto, ob Senden eingerichtet ist, und sieht und ändert
seinen allgemeinen Stil (für neue Kontakte) und seine Unterschrift. Teil von #9, abgetrennt von #121; der Ausgang
(Liste und Eintrag) folgt mit #181.

Grundlage: freigegebener Entwurf (#9, Kommentar 8035417002) und Freigabe vom 24.12.2026 mit allen sichtbaren Texten
wörtlich (#9, Kommentar 8035846784, Zeile „Setup“).

## Scope

Dateien: `inbox/speicher.py` (Schema-Stufe 26: Tabelle `app_einstellungen`, zwei Methoden), `inbox/dienst.py`
(zwei Routen), `inbox/oberflaeche/app.js` (Abschnitt in `seiteEinstellungen`, Wiederverwendung von `stilZeile`),
`inbox/oberflaeche/app.css` (nur falls nötig), `inbox/texte_de.py`, `inbox/texte_en.py`, Doku `docs/betrieb.md`
(neuer Abschnitt „Senden einrichten“), `docs/web-app.md`, `docs/umsetzung.md`. Keine neue Abhängigkeit.

Nicht dabei: der Ausgang (Texte „Ausgang“, „Ganzen Ausgang ansehen“ usw., #181), das morgendliche Vorbereiten selbst
(der Schalter wird gespeichert und gelesen; wer ihn beim Vorbereiten auswertet, kommt mit dem Vorbereiten), Einrichten
von SMTP über die Oberfläche (das bleibt in den Einstellungen der Instanz).

## Was gebaut wird

1. **Speicher:** Schema-Stufe 26 legt `app_einstellungen (schluessel TEXT PRIMARY KEY, wert TEXT NOT NULL,
   geaendert TEXT NOT NULL)` an. `antworten_lesen(wer)` liefert `{"vorbereiten": bool}`; fehlt der Schlüssel
   `antworten_vorbereiten`, gilt „an“. `antworten_aendern(wer, vorbereiten)` schreibt den Wert und vermerkt die
   Änderung im Protokoll (`_vermerken`). Beide nur für den Betreiber (`_nur_ich`).
2. **Routen (Sitzung des Betreibers; schreibend mit Origin-Prüfung, wie alle `/api/*`):**
   - `GET /api/antworten` → `{"vorbereiten": bool, "konten": [{"kurzname", "name", "senden": bool}]}`. `konten`
     sind die Mail-Konten (`kanal == "mail"`); `senden` ist wahr, wenn das Postfach gleichen Kurznamens in den
     Einstellungen der Instanz SMTP hat.
   - `POST /api/antworten/aendern` mit Körper genau `{"vorbereiten": true|false}`; anderes wird mit 400 abgelehnt.
3. **Oberfläche:** In `seiteEinstellungen` ein Abschnitt „Antworten“ direkt nach „Gruppen“, in einer Karte:
   - Schalter „Claude bereitet Antworten vor“ (`button.schalter`, `role=switch`, `aria-checked`), darunter der
     Satz „Jeden Morgen für Mails, die auf dich warten. Gesendet wird nur durch deinen Tipp.“ Ein Tipp sendet
     `POST /api/antworten/aendern`; scheitert er, springt der Schalter zurück und es erscheint die übliche Fehlermeldung.
   - Je Mail-Konto eine Zeile mit dem Namen des Kontos und „Senden eingerichtet“ oder „nur lesen“; bei „nur lesen“
     zusätzlich der Verweis „Senden einrichten“ auf den neuen Abschnitt in `docs/betrieb.md` (Link auf die öffentliche
     Doku im Repo). Ohne Mail-Konto entfallen diese Zeilen.
   - „Dein Stil allgemein“ als Zwischenüberschrift; Zeile „Für neue Kontakte“ (Merkmale du_sie, anrede, gruss,
     laenge, sprache) und Zeile „Unterschrift“ (Merkmal unterschrift), beide mit „Ändern“, über die bestehenden
     Bausteine aus #121 (`stilZeile`/`stilBlock`) mit dem Pfad `/api/stil` (GET, `/aendern`, `/zuruecksetzen`
     aus #118). Dafür bekommt `stilZeile` einen optionalen Titel (statt des Namens des ersten Merkmals) und zeigt
     eine Zeile auch ohne Wert (Anzeige „–“), damit Unterschrift und Stil auch ohne ermittelten Wert setzbar sind;
     an der Person bleibt das Verhalten unverändert.
   - Darunter der Satz „Gilt, bis du einer Person zweimal geschrieben hast.“
4. **Texte:** alle neuen sichtbaren Texte im Textkatalog (Deutsch wörtlich aus der Freigabe, Englisch), keiner im Code.

## Sichtbare Änderung

Neuer Abschnitt „Antworten“ im Setup mit den freigegebenen Texten: „Antworten“ · „Claude bereitet Antworten vor“ ·
„Jeden Morgen für Mails, die auf dich warten. Gesendet wird nur durch deinen Tipp.“ · „Senden eingerichtet“ ·
„nur lesen“ · „Senden einrichten“ · „Dein Stil allgemein“ · „Für neue Kontakte“ · „Gilt, bis du einer Person
zweimal geschrieben hast.“ · „Unterschrift“ · „Ändern“. Sonst nichts Neues.

## Acceptance Criteria

- **AC-1:** Given eine frische Datenbank ohne gespeicherten Wert / When `GET /api/antworten` mit Sitzung aufgerufen wird / Then meldet der Dienst `vorbereiten: true`.
- **AC-2:** Given der Betreiber schaltet „Claude bereitet Antworten vor“ aus / When der Dienst neu gestartet und die Seite neu geladen wird / Then steht der Schalter weiter auf aus, und `GET /api/antworten` meldet `vorbereiten: false`; Wiedereinschalten wirkt ebenso.
- **AC-3:** Given ein Aufruf ohne gültige Sitzung oder ein schreibender Aufruf mit fremdem Origin / When `GET /api/antworten` bzw. `POST /api/antworten/aendern` aufgerufen wird / Then lehnt der Dienst ab, und der gespeicherte Wert bleibt unverändert.
- **AC-4:** Given ein Körper, der nicht genau `{"vorbereiten": true|false}` ist (fehlender Schlüssel, Zusatzschlüssel, Text statt Wahrheitswert) / When `POST /api/antworten/aendern` aufgerufen wird / Then antwortet der Dienst mit 400, und der Wert bleibt unverändert.
- **AC-5:** Given zwei erfundene Mail-Konten, eines mit SMTP in den Einstellungen und eines ohne, dazu ein Konto eines anderen Kanals / When der Abschnitt geladen wird / Then zeigt er genau die beiden Mail-Konten, das erste mit „Senden eingerichtet“, das zweite mit „nur lesen“ und dem Verweis „Senden einrichten“ auf den Abschnitt in der Betriebsdoku.
- **AC-6:** Given der allgemeine Stil hat Werte / When der Betreiber an „Für neue Kontakte“ auf „Ändern“ tippt, einen Wert ändert und sichert / Then ruft die Seite `/api/stil/aendern` auf, und die Zeile zeigt danach den neuen Wert samt „von dir geändert am …“.
- **AC-7:** Given keine Unterschrift ist ermittelt / When der Abschnitt geladen wird / Then steht die Zeile „Unterschrift“ trotzdem mit „Ändern“ da, und eine eingegebene Unterschrift wird über `/api/stil/aendern` gespeichert.
- **AC-8:** Given der Abschnitt Stil an einer Person / When die Personenseite geladen wird / Then sieht er aus wie vorher (Titel je Merkmal, Zeilen ohne Wert entfallen); die bestehenden Tests der Personenseite bleiben grün.
- **AC-9:** Given die Seite Einstellungen auf Rechner und Handy / When sie geladen wird / Then steht der Abschnitt „Antworten“ direkt nach „Gruppen“, der Schalter ist per Tastatur bedienbar und meldet seinen Zustand, und die Prüfung auf Barrierefreiheit (axe) findet keinen Verstoß.
- **AC-10:** Given der Textkatalog / When er geprüft wird / Then haben alle neuen Texte Deutsch und Englisch, die deutschen stimmen wörtlich mit der Freigabe überein, und kein sichtbarer Text steht im Code.

## Was darf sich nicht ändern

- Stil an der Person (#121) und die Stil-Routen aus #118 verhalten sich wie bisher.
- Kein Abruf verändert etwas an den Quellen; die Routen lesen nur die Einstellungen der Instanz, nie SMTP-Zugangsdaten
  (die Antwort enthält nur ja/nein je Konto).
- Die übrigen Abschnitte der Einstellungen bleiben in Reihenfolge und Verhalten gleich.

## Test Plan

- Speicher/Dienst (pytest, nur erfundene Daten): Vorgabe an (AC-1), Wert übersteht neues Öffnen der Datenbank (AC-2),
  Ablehnung ohne Sitzung und mit fremdem Origin (AC-3), 400-Fälle (AC-4), Konten-Liste mit SMTP ja/nein und Filter
  auf Mail (AC-5), Schema-Stufe 26 auf bestehender Datenbank.
- UI (Playwright, Rechner und Handy, axe): Abschnitt nach „Gruppen“, Schalter umschalten und nach Neuladen gleich (AC-2, AC-9),
  Konten-Zeilen (AC-5), Ändern des allgemeinen Stils und der Unterschrift (AC-6, AC-7), Personenseite unverändert (AC-8).
- Textkatalog-Test (AC-10).
- Durchlauf als Nutzer im Browser mit erfundenen Daten; helle Bilder (Rechner, Handy) ins Issue.

## Definition of Done

- Alle AC durch Tests belegt, Tests zuerst rot, dann grün; Komplettlauf der betroffenen Tests grün.
- Durchlauf als Nutzer im Browser belegt, helle Bilder von Rechner und Handy im Issue.
- Doku aktualisiert (`docs/betrieb.md` „Senden einrichten“, `docs/web-app.md`, `docs/umsetzung.md`).
- App-Code innerhalb der Grenze (≤ 250 Zeilen, ≤ 5 Dateien ohne Textkatalog und Doku).
