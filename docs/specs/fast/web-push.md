# Mini-Spec: Web-Push auf dem Gerät (#26)

Die Web-App kann dem Betreiber auf einem Gerät eine kurze Mitteilung zeigen, auch wenn die App geschlossen ist.
In diesem Schritt entsteht der Weg dorthin (Anmelden des Geräts, Senden, Anzeigen, Abmelden). Die Auslöser
(Überblick fertig, Quelle gestört) folgen in einem eigenen Schritt; deshalb im PR `Refs #26`.

## Scope

Dateien: neues Modul `inbox/mitteilungen.py` (VAPID, Verschlüsselung nach RFC 8291, Senden), `inbox/speicher.py`
(neue Schema-Stufe: `push_schluessel`, `push_abos`), `inbox/dienst.py` (vier Routen mit Sitzung), `inbox/__main__.py`
(`mitteilung probe`), `inbox/oberflaeche/sw.js` (push, notificationclick), `inbox/oberflaeche/app.js` (Schalter unter
Einstellungen › Dieses Gerät), `inbox/oberflaeche/app.css` (nur falls nötig), `inbox/texte_de.py`, `inbox/texte_en.py`,
`inbox/seiten.py` (Version des Workers, CSP bleibt), Doku `docs/web-app.md`, `docs/sicherheit.md`, `docs/umsetzung.md`.
Keine neue Abhängigkeit (`cryptography` und `aiohttp` sind vorhanden). Nicht dabei: die Auslöser, Mitteilungen
mit Nachrichtentext, andere Kanäle.

## Was gebaut wird

1. **Schlüssel und Abos:** Der Dienst erzeugt beim ersten Bedarf ein VAPID-Schlüsselpaar (P-256) und legt es in der
   Datenbank ab (eine Zeile). Je Gerät (Passkey) gibt es höchstens ein Abo (`endpoint` eindeutig, `p256dh`, `auth`);
   wird das Gerät entzogen, fallen seine Abos mit weg.
2. **Routen (nur mit gültiger Sitzung):** `GET /api/mitteilungen` (verfügbar ja/nein, öffentlicher Schlüssel, ob dieses
   Gerät angemeldet ist), `POST /api/mitteilungen/anmelden`, `POST /api/mitteilungen/abmelden`, `POST /api/mitteilungen/probe`
   (sendet nur an das Abo dieses Geräts). Ohne `INBOX_ADRESSE` (dient als VAPID-Betreff) ist es nicht verfügbar.
3. **Prüfung des Endpunkts:** nur `https`, höchstens 512 Zeichen, kein Host, der Loopback, privat oder eine rohe IP
   ist (Schutz vor Anfragen ins eigene Netz). Schlüsselgrößen werden geprüft (65 Byte, 16 Byte).
4. **Senden von Hand:** `mitteilungen.senden(anlass)` an alle Abos, Anlass nur `probe | ueberblick | person | quelle`;
   Nutzlast enthält ausschließlich den Anlass, nie Nachrichtentext. Verschlüsselt nach RFC 8291 (aes128gcm), Kopf mit
   VAPID (ES256, `aud`, `exp` ≤ 12 Stunden). Antwortet der Push-Dienst mit 404 oder 410, wird das Abo gelöscht; andere
   Fehler werden gezählt und gemeldet, ohne zu löschen. Der Sender ist in Tests austauschbar. `python -m inbox mitteilung probe`
   löst die Probe aus.
5. **Worker:** `push` holt den Text zum Anlass aus dem Textkatalog (`web.hinweis.mitteilung.<anlass>`, neu `…probe`)
   und zeigt die Mitteilung; `notificationclick` fokussiert ein offenes Fenster oder öffnet `/`.
6. **Oberfläche (Variante A, vom PO gewählt; Wortlaut der Texte im Issue-Kommentar zu #26, Variante B verworfen):** Unter Einstellungen › Dieses Gerät ein Schalter „Mitteilungen
   auf diesem Gerät“ (`role=switch`), bei „an“ zusätzlich „Probe senden“. Zustände: aus, an, vom Browser blockiert (Schalter
   gesperrt, Erklärung), iPhone ohne Home-Bildschirm (kein Schalter, Erklärung). Einschalten fragt die Erlaubnis des Browsers erst
   beim Tipp ab und meldet danach das Abo an. Ausschalten meldet es ab.

## Sichtbare Änderung

Neuer Schalter „Mitteilungen auf diesem Gerät“ mit den vom PO freigegebenen Texten (Erklärsatz: „Ein kurzes Signal, wenn dein Überblick fertig ist, eine ausgewählte Person schreibt oder eine Quelle länger ausfällt. Nie mit Nachrichtentext.“) (Deutsch und Englisch im Textkatalog), Knopf „Probe senden“ und die
Mitteilungstexte aus `web.hinweis.mitteilung.*` samt neuem Probetext. Sonst nichts Neues.

## Acceptance Criteria

- **AC-1:** Given ein Gerät mit Sitzung und eingestellter `INBOX_ADRESSE` / When es sich per Schalter anmeldet / Then liegt genau ein Abo für dieses Gerät vor, und `GET /api/mitteilungen` meldet es als angemeldet.
- **AC-2:** Given Aufrufe ohne gültige Sitzung / When eine der vier Routen aufgerufen wird / Then lehnt der Dienst ab, und es entsteht kein Abo.
- **AC-3:** Given ein Endpunkt mit `http`, Loopback, privater oder roher IP-Adresse oder über 512 Zeichen / When er angemeldet werden soll / Then wird er abgelehnt, und es wird nie eine Anfrage dorthin gesendet.
- **AC-4:** Given der Testvektor aus RFC 8291, Anhang A / When die Nutzlast verschlüsselt wird / Then entsteht genau der Text des Vektors (bei festem Zufallswert), und der Empfängerschlüssel kann ihn wieder entschlüsseln.
- **AC-5:** Given ein Abo / When gesendet wird / Then trägt die Anfrage einen gültigen VAPID-Kopf (ES256, `aud` gleich Ursprung des Endpunkts, `exp` höchstens 12 Stunden), und die Nutzlast enthält nur den Anlass, nie Nachrichtentext.
- **AC-6:** Given ein Abo, dessen Push-Dienst mit 404 oder 410 antwortet / When gesendet wird / Then ist das Abo gelöscht; bei anderen Fehlern bleibt es bestehen.
- **AC-7:** Given ein entzogenes Gerät / When der Entzug geschieht / Then sind seine Abos weg und bekommen keine Mitteilung mehr.
- **AC-8:** Given ein angemeldetes Gerät / When „Probe senden“ getippt wird / Then geht die Probe nur an dieses Gerät, andere Geräte bekommen nichts.
- **AC-9:** Given ein Browser mit Worker / When eine Push-Nachricht mit Anlass `probe` ankommt / Then zeigt der Worker eine Mitteilung mit dem Text des Katalogs in der Sprache der Seite; ein Tipp darauf öffnet oder fokussiert die App.
- **AC-10:** Given die Seite Einstellungen / When sie geladen wird / Then zeigt sie den Schalter in den vier Zuständen des Entwurfs (aus, an mit Probe, blockiert, iPhone ohne Home-Bildschirm), und Ein- und Ausschalten wirken auf das Abo.
- **AC-11:** Given kein Gerät ist angemeldet oder `INBOX_ADRESSE` fehlt / When gesendet werden soll / Then geht nichts hinaus, und die Meldung nennt den Grund.
- **AC-12:** Given der Textkatalog / When er geprüft wird / Then haben alle neuen Texte Deutsch und Englisch, und kein Text steht im Code.

## Test Plan

Unit-Tests (`tests/test_mitteilungen.py`): RFC-8291-Vektor, VAPID-Kopf, Endpunkt-Prüfung, 404/410-Aufräumen, Entzug, Routen mit und ohne Sitzung, Katalog-Vollständigkeit. UI-Tests (Playwright, Chromium, `tests/test_mitteilungen_ui.py`): Schalter in allen Zuständen (Abo per Init-Skript gestubbt), Push per `ServiceWorker.deliverPushMessage` über CDP, Klick auf Mitteilung. Nichts auf echten Geräten.

## Definition of Done

Build grün, neue Unit- und UI-Tests zuerst rot, dann grün; alle bisherigen Tests grün; Durchlauf im Browser belegt; Doku (`docs/web-app.md`, `docs/sicherheit.md`, `docs/umsetzung.md`) aktualisiert; PR mit `Refs #26`.
