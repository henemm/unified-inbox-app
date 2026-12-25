# Mini-Spec: Kanal und Verweis im Eingang (#170)

Im Eingang und in „Heute“ erkennt der Betreiber den Kanal jeder Unterhaltung auf einen Blick und kommt mit einem Tipp ins Original
(Mail-App, WhatsApp, Signal …). Gewählt ist Variante B (PO 25.12.2026, Wortlaut im Issue-Kommentar zu #170; Variante A verworfen).

## Scope

Dateien: `inbox/mail.py` (`adresse` aus der Message-ID), `inbox/speicher.py` (`letzte.adresse` in der Unterhaltungszeile),
`inbox/oberflaeche/app.js` (`zeile()`, Heute-Zeile, gemeinsame Hilfsfunktionen), `inbox/oberflaeche/app.css`, `inbox/texte_de.py`,
`inbox/texte_en.py`, Tests `tests/test_mail.py`, `tests/test_oberflaeche_eingang.py`, `tests/test_oberflaeche_heute.py`, Doku
`docs/web-app.md`, `docs/umsetzung.md`. Keine neue Abhängigkeit. Nicht dabei: Antworten oder Markieren an der Quelle, Verweise für
WhatsApp, Signal, iMessage und LinkedIn aus den Abrufern (diese Abrufer liefern noch keine `adresse`; dort erscheint kein Pfeil),
Verweis auf die einzelne Nachricht in Gmail im Browser.

## Was gebaut wird

1. **Mail liefert die Adresse:** `mail.rohnachricht` setzt `adresse` auf `message://%3C<Message-ID>%3E` (Message-ID ohne spitze
   Klammern, prozentkodiert), wenn die Mail eine Message-ID hat; sonst bleibt sie leer. Nichts wird an der Quelle verändert.
2. **Die Unterhaltungszeile nennt die Adresse der letzten Nachricht:** `letzte.adresse` (Text, leer wenn unbekannt).
3. **Kachel links (Variante B):** statt des einzelnen Zeichens eine Kachel mit Zeichen und darunter dem Kanalwort
   (`web.kanal.*`: E-Mail, WhatsApp, Signal, iMessage, LinkedIn). Kanalwort nicht kleiner als 11 px, Kontrast mindestens 4,5:1.
4. **Konto-Zeile:** nur bei Mail unter dem Anriss „Konto <Bezeichnung>“.
5. **Pfeil rechts:** runder Pfeil ↗ als eigener Link (`aria-label`/Hilfetext „Im Original öffnen“, mindestens 44 × 44 px), nur wenn
   `originalAdresse(letzte.adresse)` ein bekanntes Schema ergibt (`ORIGINAL_SCHEMATA`); sonst kein Pfeil. Der Pfeil öffnet im selben
   Fenster ohne die Unterhaltung zu öffnen (kein Weitergeben des Tipps an die Zeile), `rel="noopener noreferrer"`. Tippen auf die
   übrige Zeile öffnet weiter die Unterhaltung.
6. **Gleich in „Heute“ und im Eingang** über eine gemeinsame Funktion.

## Sichtbare Änderung

Kanal als Kachel mit Wort statt Einzelzeichen, bei Mail das Konto unter dem Anriss, rechts ein Pfeil „Im Original öffnen“. Neue Texte
(Deutsch/Englisch im Textkatalog): `web.eingang.original` = „Im Original öffnen“ / „Open in original“; `web.eingang.konto` =
„Konto {name}“ / „Account {name}“.

## Acceptance Criteria

- **AC-1:** Given eine Mail mit Message-ID `<abc@beispiel.example>` / When sie gelesen wird / Then trägt die Rohnachricht die `adresse` `message://%3Cabc%40beispiel.example%3E`; ohne Message-ID bleibt `adresse` leer.
- **AC-2:** Given eine Unterhaltung, deren letzte Nachricht eine Adresse trägt / When der Eingang geladen wird / Then enthält `letzte.adresse` diese Adresse, sonst einen leeren Text.
- **AC-3:** Given Unterhaltungen aller Kanäle im Eingang und in „Heute“ / When die Zeilen erscheinen / Then zeigt jede links eine Kachel mit Zeichen und dem Kanalwort aus dem Textkatalog, und das Kanalwort ist mindestens 11 px groß.
- **AC-4:** Given eine Mail-Unterhaltung / When die Zeile erscheint / Then steht unter dem Anriss „Konto <Bezeichnung>“; bei anderen Kanälen steht dort keine Konto-Zeile.
- **AC-5:** Given eine letzte Nachricht mit bekannter Adresse (`message:`, `https:`, `whatsapp:`, `sgnl:`, `imessage:`, `linkedin:`) / When die Zeile erscheint / Then gibt es rechts einen Pfeil-Link mit dem Namen „Im Original öffnen“, dessen Ziel genau diese Adresse ist und dessen Tippfläche mindestens 44 × 44 px misst.
- **AC-6:** Given eine letzte Nachricht ohne oder mit unbekannter Adresse (zum Beispiel `javascript:`) / When die Zeile erscheint / Then gibt es keinen Pfeil.
- **AC-7:** Given der Pfeil wird getippt / When der Link folgt / Then öffnet sich nicht zusätzlich die Unterhaltung (Hash bleibt unverändert); Tippen auf die übrige Zeile öffnet die Unterhaltung wie bisher.
- **AC-8:** Given der Textkatalog / When er geprüft wird / Then haben alle neuen Texte Deutsch und Englisch, und kein sichtbarer Text steht im Code.
- **AC-9:** Given Eingang und „Heute“ in Hell und Dunkel auf Handy- und Rechnerbreite / When die Seiten geprüft werden / Then gibt es keine automatisch erkennbaren Kontrast- oder Bedienbarkeitsfehler und kein waagerechtes Scrollen (bestehende Barrierefreiheitsprüfung).

## Test Plan

Unit: `tests/test_mail.py` (AC-1), `tests/test_eingang.py` (AC-2, AC-8). UI (Playwright, Chromium, erfundene Daten):
`tests/test_oberflaeche_eingang.py` und `tests/test_oberflaeche_heute.py` (AC-3 bis AC-7, AC-9), Messung von Schriftgröße und Tippfläche
über `getBoundingClientRect`/`getComputedStyle`. Nichts auf echten Geräten.

## Known Limitations

Verweise für WhatsApp, Signal, iMessage und LinkedIn aus den Abrufern sowie der Verweis auf die einzelne Nachricht in Gmail im Browser sind #212 (Leitstand, 25.12.2026). Die Doku (`docs/web-app.md`, `docs/umsetzung.md`) nennt #212 ebenfalls.

## Definition of Done

Neue Tests zuerst rot, dann grün; alle bisherigen Tests grün; Durchlauf im Browser belegt (Bilder hell im Issue); Doku
(`docs/web-app.md`, `docs/umsetzung.md`) aktualisiert; PR mit `Closes #170`.
