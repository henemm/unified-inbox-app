---
entity_id: anmeldung
type: feature
created: 2026-12-23
updated: 2026-12-23
status: entwurf
workflow: web-app-passkey
version: "1.0"
tags: [anmeldung, passkey, webauthn, sitzung, kopplungscode, sicherheit, dienst]
---

# Anmeldung mit Passkey im Dienst (Issue #56, Paket 4a von #5)

## Purpose

Der Dienst lässt nur noch zu, wer sich mit einem Passkey angemeldet hat. Das erste Gerät wird mit einem kurzlebigen Code von der Kommandozeile des Servers gekoppelt, jedes weitere mit einem Code, den ein angemeldetes Gerät ausstellt. Eine Anmeldung ergibt eine Sitzung als geschütztes Cookie, die abläuft, sich bei Gebrauch verlängert und mit ihrem Gerät entzogen werden kann. Ohne Sitzung (oder Schlüssel der Instanz) bekommt niemand Daten, und jede Abweisung sieht gleich aus. Die Funktionen nutzt auch die Bestätigungsseite des Konnektors (#54).

## Source

- Issue #5 und Teil-Issue #56
- `docs/sicherheit.md#zugang`, `docs/datenmodell.md#anmeldung-und-zugänge`, `docs/adr/0002-zugang-im-internet.md`
- Vorlage der Prüfung: `docs/context/proben/passkey_pruefung.py`
- Freigabe des Betreibers zu Abhängigkeiten und Seiten: Kommentar in #5 vom 23.12.2026

## Festlegungen

- Neues Modul `inbox/anmeldung.py`: Prüfung der Passkey-Antworten (ES256 mit `cryptography`, ohne Herstellernachweis, kleiner CBOR-Leser nach der Vorlage), Aufgaben, Kopplungs-Codes, Sitzungen. Die Datenhaltung liegt in `inbox/speicher.py`; `inbox/dienst.py` reicht nur weiter (eine Stelle für alle Handlungen).
- Neue Abhängigkeit `cryptography` (freigegeben 23.12.2026), eingetragen in `requirements.in` und den daraus erzeugten Listen.
- Vertrauenspartner (RP-ID) ist der Rechnername aus `INBOX_ADRESSE`, erwartete Herkunft ist `INBOX_ADRESSE` selbst. Fehlt die Einstellung, startet der Dienst trotzdem, aber alle Anmelde-Endpunkte lehnen ab.
- Neue Schema-Stufe (angehängt; wer zuerst nach `main` kommt, nimmt die nächste Nummer, Absprache mit #6):
  - `passkeys`: kennung (eindeutig), x, y, zaehler, name, angelegt, zuletzt, entzogen
  - `kopplungscodes`: pruefwert, bis
  - `aufgaben`: wert, zweck (`anmelden` | `anlegen`), code_id, name, bis
  - `sitzungen`: pruefwert, passkey_id, angelegt, zuletzt, beendet
- Geheimnisse (Code, Sitzung) werden nie im Klartext gespeichert, nur als Prüfwert (SHA-256). Vergleiche zeitkonstant.
- Aufgabe (Challenge): 32 Zufallsbytes, gilt 2 Minuten, wird beim ersten Gebrauch gelöscht, ob die Prüfung gelingt oder nicht. Seit #109 trägt jede Aufgabe ihren Weg (`web` Web-App, `oauth` Bestätigungsseite der Claude-App) und taugt nur für diesen; je Weg und Zweck höchstens 1000 offene, darüber wird eine neue abgelehnt (keine wird verdrängt). Damit ist eine Wiederholung ausgeschlossen, auch bei Passkeys mit Zähler 0 (iCloud).
- Kopplungs-Code: 8 Ziffern (seit #109, vorher 6), gilt 10 Minuten, einmal verwendbar. Den ersten stellt `python -m inbox code` auf der Kommandozeile aus; weitere stellt ein angemeldetes Gerät aus. Bremse (seit #109): Falsche Code-Eingaben zählen je Herkunft; nach 5 Fehlversuchen ist nur diese Herkunft 10 Minuten für Codes gesperrt (Ablehnung wie bei einem falschen Code). Alle offenen Codes verfallen erst nach 500 Fehlversuchen insgesamt (der Code ist das einzige erratbare Geheimnis). Dazu bremst der Dienst die offenen Anmeldeschritte je Herkunft selbst (docs/sicherheit.md, „Bremsen“).
- Sitzung: Cookie `__Host-sitzung` mit `Secure`, `HttpOnly`, `SameSite=Strict`, `Path=/`; Wert aus 32 Zufallsbytes. Verfällt nach 14 Tagen ohne Gebrauch und spätestens 90 Tage nach der Anmeldung. Gebrauch verlängert; `zuletzt` wird höchstens einmal je Stunde geschrieben.
- Schreibende Aufrufe (alles außer GET) mit Sitzung werden nur angenommen, wenn der Kopf `Origin` genau `INBOX_ADRESSE` ist (Schutz gegen fremde Seiten).
- Der Schlüssel der Instanz (`INBOX_SCHLUESSEL`, Bearer) bleibt als zweiter Zugang erhalten. Der Bearer-Zweig für `/mcp` gehört zu #6.
- Fehlschläge bei Anmelden, Anlegen und Code nennen keinen Grund: immer dieselbe Antwort `anmeldung` (401).
- Endpunkte (JSON, unter `/api/anmeldung/`):
  - ohne Sitzung: `POST aufgabe` (Zweck `anmelden`, oder `anlegen` mit Code und Gerätename), `POST anlegen`, `POST anmelden`
  - mit Sitzung: `POST abmelden`, `GET geraete`, `POST code` (Code für ein neues Gerät), `POST geraete/{nummer}/entziehen`
- Sichtbare Texte (Fehlermeldungen, Ausgabe der Kommandozeile) stehen in `inbox/texte_de.py` und `inbox/texte_en.py`.
- Umfang: geschätzt etwa 300 Zeilen App-Code in 6 Dateien (`anmeldung.py` neu, `speicher.py`, `dienst.py`, `__main__.py`, `texte_de.py`, `texte_en.py`) plus Abhängigkeitslisten. Das liegt knapp über der Grenze je Änderung; eine weitere Teilung würde Prüfung und Sitzung trennen, die nur gemeinsam einen prüfbaren Zugang ergeben. Darum bewusst als ein Teil.

## Scope

### In diesem Teil

Tabellen und Schema-Stufe; Prüfung der Passkey-Antworten; Aufgaben; Kopplungs-Codes mit Kommandozeile und Bremse; Anlegen, Anmelden, Abmelden; Sitzungs-Cookie mit Ablauf und Verlängerung; Geräte auflisten und entziehen; Sitzungs-Zweig in `_zugang` mit Herkunftsprüfung; Funktionen für die Bestätigungsseite des Konnektors.

### Nicht in diesem Teil

Seiten der Web-App (4b ff.), Konnektor-Zugänge und Bearer für `/mcp` (#6, 5a), Bremse je Herkunft im Web-Server (Paket 9), andere Verfahren als ES256 (z. B. RS256-Sicherheitsschlüssel), Herstellernachweis.

## Acceptance Criteria

### Prüfung der Passkey-Antworten

- **AC-1:** Eine Antwort zum Anlegen wird nur angenommen, wenn Typ `webauthn.create`, Aufgabe, Herkunft (`INBOX_ADRESSE`, nicht fremdeingebettet) und RP-ID stimmen, der Nutzer anwesend und geprüft war (Face ID, Code) und der Schlüssel ES256 auf P-256 ist; sonst lautet die Antwort `anmeldung`.
- **AC-2:** Eine Antwort zum Anmelden wird nur angenommen, wenn Typ `webauthn.get`, Aufgabe, Herkunft, RP-ID, Anwesenheit, Prüfung und die Unterschrift mit dem gespeicherten Schlüssel stimmen und der Passkey nicht entzogen ist.
- **AC-3:** Zähler: Melden gespeicherter und neuer Zähler beide 0, ist das erlaubt; sonst muss der neue Zähler größer sein, ein gleicher oder kleinerer wird abgelehnt. Nach einer Anmeldung wird der neue Zähler gespeichert.
- **AC-4:** Fehlerhafte oder zu tief verschachtelte CBOR-Daten, fehlende Felder und falsche Längen führen zu `anmeldung`, nie zu einem internen Fehler.

### Aufgaben

- **AC-5:** GIVEN eine ausgestellte Aufgabe / WHEN sie einmal benutzt wurde (gelungen oder nicht) / THEN wird sie bei einer zweiten Antwort mit derselben Aufgabe abgelehnt.
- **AC-6:** Eine Aufgabe älter als 2 Minuten wird abgelehnt. Eine Aufgabe zum Anmelden taugt nicht zum Anlegen und umgekehrt.
- **AC-7:** Sind mehr als 100 Aufgaben offen, fällt die älteste weg; die Tabelle wächst nicht über 100.

### Kopplungs-Code

- **AC-8:** `python -m inbox code` gibt einen 6-stelligen Code und seine Gültigkeit (10 Minuten) aus; gespeichert ist nur sein Prüfwert.
- **AC-9:** Eine Aufgabe zum Anlegen gibt es nur mit gültigem Code und einem Gerätenamen (1 bis 60 Zeichen). Der Code ist damit verbraucht; ein zweiter Gebrauch und ein abgelaufener Code ergeben `anmeldung`.
- **AC-10:** Nach 5 falschen Code-Eingaben verfallen alle offenen Codes; auch ein danach eingegebener richtiger alter Code wird abgelehnt.
- **AC-11:** Ein angemeldetes Gerät stellt über `POST /api/anmeldung/code` einen neuen Code aus.

### Anlegen, Anmelden, Abmelden

- **AC-12:** GIVEN ein gültiger Code / WHEN ein Passkey angelegt wird / THEN steht er mit Name in `passkeys`, und die Antwort setzt eine neue Sitzung.
- **AC-13:** Ein Passkey mit schon bekannter Kennung wird nicht ein zweites Mal angelegt.
- **AC-14:** Eine gelungene Anmeldung setzt das Cookie `__Host-sitzung` mit `Secure`, `HttpOnly`, `SameSite=Strict`, `Path=/`; gespeichert ist nur der Prüfwert der Sitzung.
- **AC-15:** Abmelden beendet die Sitzung und löscht das Cookie; dieselbe Sitzung öffnet danach nichts mehr.

### Sitzung und Zugang

- **AC-16:** Mit gültiger Sitzung sind alle bisherigen lesenden Adressen erreichbar wie mit dem Schlüssel der Instanz.
- **AC-17:** Eine Sitzung, die 14 Tage nicht benutzt wurde, oder deren Anmeldung mehr als 90 Tage zurückliegt, öffnet nichts mehr. Gebrauch verschiebt die 14 Tage; `zuletzt` wird höchstens stündlich geschrieben.
- **AC-18:** Ohne gültige Sitzung und ohne Schlüssel antwortet jeder Pfad außer Gesundheitsprüfung und den drei Anmelde-Endpunkten ohne Sitzung gleich wie heute (401, gleicher Inhalt), auch Pfade, die es nicht gibt; ein Test prüft das über alle Adressen.
- **AC-19:** Ein schreibender Aufruf mit Sitzung ohne `Origin` oder mit fremdem `Origin` wird mit `anmeldung` abgelehnt.
- **AC-20:** Der Schlüssel der Instanz öffnet weiter alle lesenden Adressen.
- **AC-21:** Ohne `INBOX_ADRESSE` startet der Dienst, und alle Anmelde-Endpunkte antworten `anmeldung`.

### Geräte

- **AC-22:** `GET /api/anmeldung/geraete` nennt je Passkey Nummer, Name, angelegt, zuletzt benutzt, entzogen, und welcher Passkey die aktuelle Sitzung trägt; nie Schlüssel oder Kennung.
- **AC-23:** GIVEN zwei Geräte / WHEN eines entzogen wird / THEN sind alle seine Sitzungen beendet, es kann sich nicht mehr anmelden, und das andere bleibt angemeldet.

### Geheimnisse

- **AC-24:** Weder Code noch Sitzung noch Aufgabe erscheinen im Klartext in der Datenbank (Code und Sitzung nur als Prüfwert) oder im Protokoll.

## Known Limitations

Nach der Gegenprüfung am 23.12.2026 (Auslegung des Tech Leads):

- AC-21 gilt ohne Ausnahme: Ohne `INBOX_ADRESSE` antworten alle Anmelde-Endpunkte `anmeldung`, auch `POST /api/anmeldung/code` und `GET /api/anmeldung/geraete` mit dem Schlüssel der Instanz; ohne Adresse lässt sich kein Passkey anlegen. Die Kommandozeile `python -m inbox code` bleibt unberührt.
- Unlesbares oder zu tief verschachteltes JSON an den Anmelde-Endpunkten ergibt `anmeldung`, nie einen internen Fehler (AC-4, AC-18).
- AC-10: Seit #109 zählen Fehlversuche je Herkunft (Sperre nach 5 für 10 Minuten) und insgesamt (Verfall aller offenen Codes nach 500); beide Zähler stehen nur im Speicher des Dienstes und gelten bis zum nächsten Neustart (docs/specs/fast/anmeldung-robuster.md).

## Test Plan

- `tests/test_anmeldung.py`: Prüfung (AC-1 bis AC-4), Aufgaben (AC-5 bis AC-7), Codes (AC-8 bis AC-11), Sitzungen und Geheimnisse (AC-17, AC-24) gegen einen kleinen Test-Authenticator mit `cryptography` (CBOR-Erzeuger im Test), nur erfundene Gerätenamen, ohne Netz. Zeit wird über eine einstellbare Uhr vorgestellt, nicht abgewartet.
- `tests/test_dienst.py` (ergänzt): Endpunkte von Anlegen bis Abmelden (AC-12 bis AC-15), Zugang über alle Adressen ohne, mit abgelaufener, mit beendeter und mit gültiger Sitzung (AC-16 bis AC-21), Cookie-Attribute, Herkunftsprüfung, Geräte und Entzug (AC-22, AC-23), Kommandozeile `code`.
- Alle Tests zuerst rot, dann grün; danach die ganze Testreihe.

## Definition of Done

- Alle AC durch Tests belegt, ganze Testreihe grün, CI grün.
- `cryptography` in `requirements.in` und den erzeugten Listen.
- Unabhängige Gegenprüfung (Adversary) wegen hohen Risikos mit Ergebnis VERIFIED.
- Endgültige Namen der Funktionen an die Sitzung von #6 mitgeteilt; `docs/umsetzung.md` und `docs/datenmodell.md` nachgeführt.
