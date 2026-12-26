# Mini-Spec: Mitteilungen – die drei Anlässe (#27)

Der Betreiber bekommt auf dem Gerät eine kurze Mitteilung bei drei Anlässen: Überblick des Tages ist fertig, eine
ausgewählte Person hat geschrieben, eine Quelle fällt länger aus. Je Anlass ein Schalter unter Setup. Entschieden am
24.12.2026 (#64, Issue-Kommentar zu #27); Entwurf: `docs/artifacts/ablauf/entwurf.html` (Abschnitte „Sofort melden“
an der Person und „Mitteilungen“ unter Setup), Wortlaut dort. Der Weg zum Gerät (Abo, Senden, Worker, Geräte-Schalter)
ist #26 und #180; hier kommen nur die Auslöser dazu.

## Scope

Dateien: `inbox/mitteilungen.py` (Wächter, Entprellung), `inbox/speicher.py` (Schema-Stufe 28: `personen.sofort_melden`;
Lesen und Setzen der drei Schalter in `app_einstellungen`; `person_aendern` kennt `sofort_melden`), `inbox/dienst.py`
(Wächter starten, `GET /api/mitteilungen` nennt die Schalter, `POST /api/mitteilungen/anlaesse`),
`inbox/oberflaeche/app.js` (Zeile „Sofort melden“ an der Person, drei Schalter unter Setup), `inbox/texte_de.py`,
`inbox/texte_en.py`, Doku `docs/web-app.md` (Abschnitt Mitteilungen angleichen), `docs/umsetzung.md`,
`docs/offene-entscheidungen.md`. Nicht dabei: Mitteilungen für neue Gruppen oder Termine (entfallen), Nachrichtentext
oder Namen in einer Mitteilung, das Senden selbst (#26).

## Technischer Zuschnitt (ohne Modell, nur Regeln)

- **Ein Wächter statt Haken in jedem Abruf:** eine Hintergrundaufgabe prüft jede Minute (`WAECHTER_TAKT` = 60 s,
  in Tests von Hand aufrufbar) die drei Anlässe und ruft `Mitteilungen.senden(anlass)`. Der Wächter läuft nur, wenn
  Mitteilungen verfügbar sind (`INBOX_ADRESSE`).
- **Überblick:** Gibt es für einen Tag einen geltenden Überblick von Claude, der noch nicht gemeldet ist, kommt
  `ueberblick`. Ein ersetzter Überblick desselben Tags meldet nicht noch einmal. Gemerkt je Tag.
- **Person:** Eine neue eingehende Nachricht (Richtung „von der Person“, Nachrichtennummer größer als die zuletzt
  gemeldete) einer Person mit `sofort_melden` löst `person` aus, höchstens einmal je Minutenlauf, auch bei mehreren
  Nachrichten. Gemerkt als höchste geprüfte Nachrichtennummer. Vorgabe: niemand hat `sofort_melden`.
- **Quelle:** Ein Konto im Zustand `gestoert` seit mehr als 30 Minuten (`AUSFALL_NACH`; Zustand `angehalten` zählt
  nicht, das hat der Betreiber selbst getan) löst `quelle` aus, einmal je Störung. Gemerkt je Konto mit dem Wert
  `zustand_seit`; eine neue Störung hat ein neues `zustand_seit` und meldet wieder, das Ende bei gutem Zustand setzt zurück.
- **Merken auch bei „aus“:** Ist der Schalter eines Anlasses aus, werden die Merker trotzdem fortgeschrieben, nur nichts
  gesendet. Beim ersten Lauf nach dem Update werden vorhandene Überblicke und Nachrichten als schon gemeldet vermerkt;
  danach gilt nur Neues. So gibt es nach dem Einschalten keine Flut.
- **Schalter:** drei Schlüssel in `app_einstellungen` (`mitteilung_ueberblick`, `mitteilung_person`,
  `mitteilung_quelle`), Vorgabe je „an“; der Schalter des Geräts (#26) bleibt die Hauptsperre (aus: kein Abo, nichts geht hinaus).
- **Nie Text:** Die Nutzlast bleibt der Anlass (`{"anlass": …}`), kein Name, kein Betreff, kein Text; der Wächter reicht
  keine Angaben der Nachricht an den Versand weiter.
- **Oberfläche (Entwurf vom 24.12.):** Auf der Seite der Person eine Zeile „Sofort melden“ mit Schalter und dem Satz
  „Mitteilung, wenn {Name} schreibt, ohne Namen und Text“ (Schalter wie „Nicht für Claude“). Unter Setup ein Block
  „Mitteilungen“ mit drei Zeilen und je einem Schalter: „Überblick des Tages ist fertig“, „Eine ausgewählte Person hat
  geschrieben“, „Eine Quelle fällt länger aus“, darunter der Satz „Wen, wählst du an der Person („sofort melden“);
  Vorgabe: niemand. Mitteilungen nennen keinen Namen und keinen Nachrichtentext. Neue Gruppen und Termine melden sich
  nicht; neue Gruppen siehst du nur hier.“ Alle Texte im Textkatalog (Deutsch und Englisch). Der Block zeigt sich nur,
  wenn Mitteilungen verfügbar sind.
- **Zusammenführen:** `sofort_melden` bleibt an, wenn es an einer der beiden Personen stand (wie „Nicht für Claude“).

## Sichtbare Änderung

Zeile „Sofort melden“ an der Person und Block „Mitteilungen“ mit drei Schaltern unter Setup (Wortlaut im Entwurf
vom 24.12.2026); sonst nichts Neues. Kommt eine Mitteilung, trägt sie nur den Anlass-Text aus #26.

## Acceptance Criteria

- **AC-1:** Given ein geltender Überblick von Claude für heute, ein angemeldetes Gerät und der Schalter „Überblick“ an / When der Wächter läuft / Then geht genau eine Mitteilung mit Anlass `ueberblick` hinaus; ersetzt Claude den Überblick desselben Tags, kommt keine zweite.
- **AC-2:** Given eine Person mit `sofort_melden` und eine neue eingehende Nachricht von ihr / When der Wächter läuft / Then geht eine Mitteilung mit Anlass `person` hinaus, in der weder Name noch Betreff noch Text vorkommen; bei mehreren neuen Nachrichten im selben Lauf bleibt es bei einer.
- **AC-3:** Given eine Person ohne `sofort_melden`, eine ausgehende Nachricht oder eine Nachricht, die schon vor dem Setzen da war / When der Wächter läuft / Then geht keine Mitteilung hinaus.
- **AC-4:** Given ein Konto, das 31 Minuten gestört ist / When der Wächter mehrmals läuft / Then geht genau eine Mitteilung mit Anlass `quelle` hinaus; bei 29 Minuten keine; ein angehaltenes Konto löst nie eine aus.
- **AC-5:** Given die Störung endet und später beginnt eine neue, die länger als 30 Minuten dauert / When der Wächter läuft / Then geht für die neue Störung wieder genau eine Mitteilung hinaus.
- **AC-6:** Given ein Schalter eines Anlasses steht auf aus / When dessen Anlass eintritt und der Schalter später eingeschaltet wird / Then ging beim Eintreten nichts hinaus und nach dem Einschalten auch nichts nachträglich, erst der nächste neue Anlass meldet.
- **AC-7:** Given ein frisch aktualisierter Dienst mit vorhandenen Überblicken, Nachrichten und gestörten Konten / When der Wächter zum ersten Mal läuft / Then melden Überblick und Person nichts für Altes; eine bereits länger gestörte Quelle meldet einmal.
- **AC-8:** Given Mitteilungen sind nicht verfügbar (`INBOX_ADRESSE` fehlt) oder kein Gerät ist angemeldet / When ein Anlass eintritt / Then geht nichts hinaus, und der Dienst läuft ohne Fehler weiter.
- **AC-9:** Given die Schnittstelle / When `POST /api/mitteilungen/anlaesse` mit einem bekannten Anlass und `an` als Wahrheitswert kommt, mit Sitzung / Then gilt der Schalter, `GET /api/mitteilungen` nennt ihn; ein unbekannter Anlass oder ein Nicht-Wahrheitswert wird mit `eingabe` abgelehnt, ohne Sitzung lehnt der Dienst ab.
- **AC-10:** Given `POST /api/personen/{id}/aendern` mit `sofort_melden` / When der Betreiber es setzt / Then steht es an der Person, ist im Verlauf vermerkt und bleibt bei einer Zusammenführung an, wenn es an einer der beiden stand; für Claude ist das Feld nicht änderbar.
- **AC-11:** Given die Oberfläche / When Person und Setup geladen werden / Then zeigt die Person die Zeile „Sofort melden“ mit Schalter, Setup zeigt die drei Schalter mit den Wortlauten des Entwurfs; Umschalten wirkt auf den Dienst; ohne verfügbare Mitteilungen fehlt der Block unter Setup.
- **AC-12:** Given der Textkatalog / When er geprüft wird / Then haben alle neuen Texte Deutsch und Englisch, und kein Text steht im Code.

## Test Plan

Unit-Tests (`tests/test_mitteilungen_anlaesse.py`, erfundene Daten, Uhr und Sender ausgetauscht): je Anlass AC-1 bis
AC-8 mit Zeitsprüngen; Routen AC-9; Person AC-10; Katalog AC-12. UI-Tests (Playwright, Chromium,
`tests/test_oberflaeche_mitteilungen_anlaesse.py`): AC-11 mit Dienst im Test. Nichts auf echten Geräten.

## Definition of Done

Build grün, neue Tests zuerst rot, dann grün; alle bisherigen Tests grün; Durchlauf im Browser belegt; `docs/web-app.md`
(Abschnitt Mitteilungen: drei statt vier Anlässe, Schwelle 30 Minuten), `docs/umsetzung.md` und
`docs/offene-entscheidungen.md` („Vom Tech Lead entschieden“: Schwelle 30 Minuten, Takt 1 Minute, Vorgabe „an“ je Anlass,
Wächter statt Haken) aktualisiert. #180 baut parallel an Worker und Geräte-Schalter (`app.js`, `sw.js`): vor dem
Ausliefern auf den neuesten Hauptstand bringen. Umfang etwa 180 bis 250 Zeilen App-Code; wird es mehr, teilen: Dienst
und Schnittstelle zuerst, Oberfläche danach.
