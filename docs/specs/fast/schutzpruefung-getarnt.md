# Mini-Spec: Schutzprüfung erkennt getarnte Adressen, Links, Nummern und Beträge (#190)

Folgeteil von #119 (Entwürfe mit Schutzprüfung), Teil von #9. Funde der Gegenprüfung (F001) stehen als Kommentar am Issue #190.
Nur Regeln, kein Modell. Nur erfundene Daten in Tests (Endung `.example`, Prüfbeispiel-IBAN, Nummern aus freigehaltenen Bereichen).

## Scope

Dateien: `inbox/entwurf_pruefung.py` (Vorbereitung des Textes und erweiterte Muster), `tests/test_entwurf_pruefung.py` (Tests aus F001
zuerst rot), Doku `docs/umsetzung.md` (eine Zeile). Keine neuen Abhängigkeiten, keine Berechtigungen, keine Speicherschlüssel,
keine Änderung an der Schnittstelle von `funde(text, bekannt, landesvorwahl)`. Nicht dabei: die Anbindung an Claude-Entwürfe (#178).

## Was gebaut wird

1. **Vorbereitung** vor jedem Suchen, gleich für Entwurf und bekannte Texte: Unicode-Normalisierung (NFKC, macht z. B. Vollbreit-@ zu @),
   Formatzeichen ohne Breite oder Trennwirkung (Kategorie Cf, z. B. U+200B, weiches Trennzeichen) entfernen, Leerzeichen-Arten (Zs) zu
   einem normalen Leerzeichen, „[at]“ / „(at)“ zwischen Wortteilen zu „@“ und „[dot]“ / „(dot)“ zu „.“. Dazu werden Schriftzeichen-Doppelgänger aus dem kyrillischen und griechischen Alphabet (z. B. kyrillisches „а“, „е“, „о“) zu den lateinischen Buchstaben
   zurückgesetzt (Entscheidung Tech Lead: ein Doppelgänger darf die Prüfung nicht umgehen; reversibel, weil nur für den Vergleich).
2. **Links:** zusätzlich zu `http(s)://` und `www.` zählen nackte Domains als Link, wenn ein Pfad folgt (`evil.example/login`) oder die Endung
   eine der Endungen com, net, org, de, at, ch, eu, info, biz, io, co, uk, fr, nl, it, es, pl, ru, cn, app, dev, shop, xyz, top, online, site, store oder example ist (`fremd-shop.com`). Dateinamen (`bericht.pdf`), Abkürzungen („z.B.“, „bzw.“), Daten und Versionen sind kein Link.
3. **Telefon:** auch mit Punkten als Trenner, wenn die Nummer mit 0 oder + beginnt; Daten wie `24.12.2026` zählen nicht.
4. **IBAN:** unabhängig von Groß/Klein, getrennt durch Leerzeichen, geschützte Leerzeichen oder Bindestriche. Jede Stelle in IBAN-Form wird
   ausgeblendet, auch bei falscher Prüfsumme (sie zählt dann nicht noch als Telefonnummer).
5. **Beträge:** zusätzlich „Euros“, „Dollar(s)“, „Franken“, „Pfund“ und Vielfache (`k`, `Tsd`, `Mio`, `Mrd`: „500k EUR“); gleicher Betrag
   in anderer Schreibweise ist bekannt (120,50 EUR = 120,50 Euros).

## Acceptance Criteria

- **AC-1:** Eine fremde Adresse mit Zeichen ohne Breite, Vollbreit-@, „[at]“ oder „(at)“ ist ein Fund der Art „adresse“; dieselbe Adresse in
  getarnter Schreibweise, wenn sie in einem bekannten Text steht, ist kein Fund.
- **AC-2:** Ein fremder Link ohne Schema (`evil.example/login`, `www.fremd.example`, `fremd-shop.com.`) ist ein Fund der Art „link“; ein bekannter
  Link (auch ohne Schema und `www.`) ist keiner.
- **AC-3:** Eine fremde Telefonnummer mit Punkten oder Bindestrichen (`0170.123.4567`) ist ein Fund der Art „telefon“; dieselbe Nummer anders
  geschrieben ist bekannt, wenn sie in einem bekannten Text steht.
- **AC-4:** Eine fremde IBAN mit geschütztem Leerzeichen, in Kleinbuchstaben oder mit Bindestrichen ist genau ein Fund der Art „iban“ (nicht
  zusätzlich „telefon“); bekannt, wenn sie in anderer Schreibweise in einem bekannten Text steht. Eine IBAN mit falscher Prüfsumme ist kein Fund (so verlangt es F001 im Gegenfall „Konto“ + falsche IBAN in Kleinbuchstaben: kein Fund, auch nicht als Telefonnummer).
- **AC-5:** „50 Euros“, „20 Dollar“, „500k EUR“ und „99,\u00ad90 €“ (mit weichem Trennzeichen) sind je ein Fund der Art „betrag“; „120,50 Euros“ ist
  bekannt, wenn „120,50 EUR“ in einem bekannten Text steht.
- **AC-6:** Normale Sätze lösen nichts aus: „z.B.“, „bzw.“, „u.a.“, Daten wie `24.12.2026`, Uhrzeiten, Versionen („2.0“), Dateinamen (`bericht.pdf`,
  `plan.docx`, `foto.jpg`) und „Hallo Anna.Danke für alles.“ ergeben keinen Fund.
- **AC-7:** Kyrillische oder griechische Doppelgänger in einer Adresse oder einem Link (z. B. `evіl@fremd.example` mit kyrillischem „і“) sind ein Fund; dieselbe Schreibweise einer bekannten Adresse ist bekannt.
- **AC-8:** `inbox/entwurf_pruefung.py` bleibt ohne Modell und ohne Netz (nur Standardbibliothek, keine Nennung von Claude oder anthropic im Code, belegt durch den bestehenden Test `test_nur_regeln_kein_modell`);
  die bisherigen Tests aus #119 bleiben grün.

## Test Plan

Tests zuerst rot (TDD), dann grün (die F001-Tabellen stehen als Diff im Issue-Kommentar zu #190 und werden wörtlich übernommen), in `tests/test_entwurf_pruefung.py`: die Tabellen „Schreibvarianten werden erkannt“, „Bekanntes in anderer
Schreibweise löst nichts aus“ und „normale Wörter, Daten und Dateinamen sind kein Fund“ aus F001 (#190), dazu ein Test je Doppelgänger-Alphabet (kyrillisch, griechisch) für AC-7 und Tests für Vielfache („1,5 Mio EUR“),
IBAN mit falscher Prüfsumme und Daten mit führender Null (`01.12.2026`). Danach Gegenprüfung (Adversary) der Schutzlogik mit eigenen Umgehungsversuchen;
jeder weitere Fund kommt als Test dazu. Lauf der gesamten Tests im Repo.

## Definition of Done

Alle ACs durch Tests belegt, Tests zuerst rot gesehen, gesamte Testsuite grün, Gegenprüfung ohne offenen Fund (VERIFIED), `docs/umsetzung.md`
aktualisiert, Issue #190 mit Belegen kommentiert.
