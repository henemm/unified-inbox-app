# Mini-Spec: Verweis „Im Original öffnen“ für WhatsApp, Signal, iMessage und LinkedIn (#212)

Folge von #170: Der Pfeil ↗ in der Zeile erscheint, sobald die letzte Nachricht eine Adresse trägt. Mail liefert sie schon. Hier
kommen die übrigen Kanäle dazu, aber nur dort, wo es eine bekannte Adresse gibt, die die Unterhaltung öffnet. Was nicht geht,
wird in der Doku genannt, nicht erfunden.

## Scope

Dateien: `inbox/regeln.py` (neue Funktion `original_adresse`), `inbox/annahme_imessage.py` (setzt `adresse` je Rohnachricht),
Tests `tests/test_regeln.py` (oder bestehende Regel-Tests), `tests/test_annahme_imessage.py`, Doku `docs/kanaele.md`,
`docs/web-app.md`, `docs/umsetzung.md`. Keine Änderung an Oberfläche, Speicher oder Textkatalog (der Pfeil aus #170 zeigt sich von
selbst, `ORIGINAL_SCHEMATA` enthält die Schemata schon). Keine neue Abhängigkeit, keine neue Berechtigung, keine neuen Schlüssel.

## Was gebaut wird

1. **Eine Stelle für alle Kanäle:** `regeln.original_adresse(kanal, art, beteiligte)` liefert die Adresse oder einen leeren Text.
   Nur für eine direkte Unterhaltung mit genau einem Gegenüber; Gruppen und unbekannte Kennungen ergeben leer. Nichts wird an der
   Quelle verändert, die Adresse öffnet nur.
2. **WhatsApp:** Kennung ist eine Telefonnummer → `https://wa.me/<Ziffern ohne +>` (öffnet die Unterhaltung mit der Nummer, nicht
   die einzelne Nachricht). Ohne Nummer leer.
3. **Signal:** Kennung ist eine Telefonnummer → `https://signal.me/#p/<+Nummer, prozentkodiert>` (öffnet die Unterhaltung mit der
   Nummer, nicht die einzelne Nachricht). Ohne Nummer leer (Signal-Nutzernamen haben kein bekanntes Schema ohne Nutzernamen-Link).
4. **iMessage:** Kennung ist Telefonnummer oder Mailadresse → `imessage://<prozentkodiert>` (öffnet die Unterhaltung in
   „Nachrichten“). Die iMessage-Annahme setzt `adresse` auf jeder Rohnachricht einer direkten Unterhaltung.
5. **LinkedIn: kein Verweis.** Die amtliche Datenschnittstelle liefert nur eine eigene Gesprächskennung, keine Adresse, die in
   LinkedIn die Unterhaltung öffnet; die Profiladresse öffnete das Profil statt der Unterhaltung. Deshalb bleibt `adresse` leer und
   die Zeile zeigt keinen Pfeil.
6. **WhatsApp und Signal aus Beeper:** Der Abrufer dafür besteht noch nicht (Beeper-Paket #5). Die Regel aus Punkt 2 und 3 ist fertig
   und getestet; der Abrufer ruft sie auf, sobald er gebaut wird.
7. **Gmail im Browser geprüft, nicht gebaut:** Ein Verweis über `rfc822msgid:` setzt voraus, dass das Konto ein Gmail-Konto ist und
   im Browser das passende Konto angemeldet ist; beides weiß der Dienst nicht. Mail behält `message://` (Apple Mail).

## Sichtbare Änderung

Bei iMessage-Unterhaltungen erscheint der Pfeil „Im Original öffnen“ (bestehender Text). Bei WhatsApp und Signal erscheint er, sobald
der Beeper-Abrufer gebaut ist. Bei LinkedIn bleibt es ohne Pfeil. Keine neuen Texte.

## Acceptance Criteria

- **AC-1:** Given eine direkte WhatsApp-Unterhaltung mit der erfundenen Nummer +49 151 5550101 / When `original_adresse` gefragt wird / Then lautet die Adresse genau `https://wa.me/491515550101`; bei Gruppe, ohne Nummer oder mit mehr als einem Gegenüber ein leerer Text.
- **AC-2:** Given eine direkte Signal-Unterhaltung mit der erfundenen Nummer +49 151 5550101 / When gefragt wird / Then lautet die Adresse genau `https://signal.me/#p/%2B491515550101`; ohne Nummer (etwa Nutzername) ein leerer Text.
- **AC-3:** Given eine direkte iMessage-Unterhaltung mit einer Nummer oder einer Mailadresse / When die Annahme die Zeile abbildet / Then trägt die Rohnachricht `adresse` `imessage://%2B491515550101` bzw. `imessage://anna%40beispiel.example`; bei einer Gruppe bleibt `adresse` leer.
- **AC-4:** Given LinkedIn als Kanal (auch mit gültigem Profil) / When gefragt wird / Then ist die Adresse ein leerer Text, und der Abrufer setzt keine `adresse`.
- **AC-5:** Given jede gelieferte Adresse / When `originalAdresse` der Oberfläche sie prüft / Then ergibt sie ein bekanntes Schema (`https:` oder `imessage:`); der Speicher trägt sie als `letzte.adresse` in die Unterhaltungszeile (Pfeil aus #170 erscheint).
- **AC-6:** Given eine Kennung mit Sonderzeichen (`/`, `?`, `#`, Leerzeichen, `javascript:`) / When gefragt wird / Then enthält die Adresse nur prozentkodierte Zeichen oder ist leer; nie ein anderes Ziel als das genannte.
- **AC-7:** Given die Doku / When sie gelesen wird / Then nennt sie je Kanal, was der Pfeil öffnet (Unterhaltung, nicht einzelne Nachricht) oder warum keiner erscheint (LinkedIn), und den Befund zu Gmail.

## Test Plan

Unit: `tests/test_regeln*.py` (AC-1, 2, 4, 6), `tests/test_annahme_imessage.py` (AC-3), `tests/test_eingang.py` (AC-5, Speicher gibt
Adresse weiter), vorhandener Oberflächentest für den Pfeil deckt AC-5 Anzeige. Nur erfundene Daten (Nummern 555-Bereich,
`beispiel.example`). Nichts auf echten Geräten.

## Known Limitations

Der Pfeil öffnet bei WhatsApp, Signal und iMessage die Unterhaltung, nie die einzelne Nachricht (keine Schnittstelle dafür). Der
Beeper-Abrufer ist noch nicht gebaut (#5). LinkedIn ohne Pfeil. Gmail im Browser nicht gebaut (siehe oben).

## Definition of Done

Neue Tests zuerst rot, dann grün; alle bisherigen Tests grün; Doku aktualisiert; PR mit `Closes #212`.
