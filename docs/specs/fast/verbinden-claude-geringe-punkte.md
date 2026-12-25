# Mini-Spec: Verbinden mit Claude, geringe Punkte aus der Prüfung (#110, Paket 1)

Folge der Prüfung #108. Paket 1 behandelt B3 (Warnsatz), B4 (alte Schlüssel erkennen), B6 (Einträge mit nachträglich
ausgenommenen Belegen) und die Trusted-Types-Prüfung. Die Meldung bei gehäuften Fehlanmeldungen und neuen Zugängen
(B7, zweiter Teil) ist Paket 2 und bekommt ein eigenes Issue, weil Paket 1 sonst die Dateigrenze sprengt; #110 bleibt
offen, bis beide Pakete ausgeliefert sind.

## Scope

Dateien: `inbox/oauth.py` (Warnsatz, Richtlinie, Aufruf der Erneuerung), `inbox/speicher.py` (Migrationsstufe,
Erneuerung mit Wiedervorlage, Einträge von Claude), `inbox/seiten.py` (Richtlinie), `inbox/texte_de.py` und
`inbox/texte_en.py` (`oauth.warnung`), Doku `docs/sicherheit.md`, `docs/specs/fast/konnektor-oauth.md`. Nicht dabei:
Meldungen (Paket 2).

## Was gebaut wird

1. **B3, Warnsatz:** Die Bestätigungsseite trägt einen sichtbaren Hinweis, damit ein untergeschobener Verbindungs-Link
   nicht blind bestätigt wird. Wortlaut und Platz stehen erst nach Freigabe des Entwurfs fest (Vorschlag aus #108:
   „Nur bestätigen, wenn du gerade selbst in der Claude-App verbindest.“). Neuer Schlüssel `oauth.warnung` (Deutsch
   und Englisch). Er steht im Seitenkopf wie die übrigen Texte und wird mit `html.escape` eingesetzt.
2. **B4, alter Erneuerungsschlüssel:** Der Zugang merkt sich den zuletzt ersetzten Erneuerungsschlüssel (nur als
   SHA-256) und den Zeitpunkt der Erneuerung (neue Migrationsstufe, zwei Spalten). Wird er wieder vorgelegt:
   - **Doppelte Vorlage durch Netzfehler** (höchstens `WIEDERVORLAGE` = 30 Sekunden nach der Erneuerung und der neue
     Zugangsschlüssel wurde noch nicht benutzt): Der Dienst stellt neue Schlüssel aus; die zuerst ausgestellten
     gelten nicht mehr. Die Frist läuft immer ab der ersten Erneuerung, mehrfache Wiederholung verlängert sie nicht.
   - **Sonst** (später oder nach Gebrauch des neuen Zugangsschlüssels): Der Zugang gilt als gestohlen und wird
     widerrufen (beide Schlüssel); Antwort `invalid_grant` wie bisher. Er erscheint in der Zugangsliste als widerrufen.
   - Fremdes Programm (andere `client_id`), unbekannte oder ältere Schlüssel: nur `invalid_grant`, nichts wird widerrufen.
   Nur eine Generation wird gemerkt.
3. **B6, Einträge von Claude mit ausgenommenen Belegen:** Die Prüfung auf doppelte Zusagen, die Grenze offener Zusagen
   je Bezug und das Ersetzen früherer Einordnungen sehen nur Einträge, die Claude selbst sehen darf (kein Beleg
   nachträglich ausgenommen). Unsichtbare Einträge bleiben unverändert stehen und wirken weder auf Fehlermeldungen
   noch auf Ersetzen. Für den Betreiber ändert sich nichts.
4. **Trusted Types:** Die Richtlinie der Web-App und der Bestätigungsseite erhält `require-trusted-types-for 'script'`.
   Die Skripte nutzen keine Schreibzugriffe auf HTML, Skript oder `eval`; das wird mit einem Test festgehalten, der
   die ausgelieferten Skripte nach diesen Stellen absucht.

## Sichtbare Änderung

Nur der Warnsatz auf der Bestätigungsseite (Entwurf mit erfundenen Daten, Freigabe über den Betreiber, Text wörtlich
im Issue). Sonst keine neue Seite, kein neues Bild.

## Acceptance Criteria

- **AC-1:** Given die Bestätigungsseite einer gültigen Anfrage / When sie ausgeliefert wird / Then enthält sie den freigegebenen Warnsatz in der Sprache der Anfrage, und ein Test hält Deutsch und Englisch fest.
- **AC-2:** Given ein Erneuerungsschlüssel wurde eben eingelöst und die Antwort ging verloren / When derselbe Schlüssel innerhalb von 30 Sekunden noch einmal vorgelegt wird, ohne dass der neue Zugangsschlüssel benutzt wurde / Then bekommt der Aufrufer neue Schlüssel, und nur die zuletzt ausgestellten gelten.
- **AC-3:** Given ein Erneuerungsschlüssel wurde eingelöst / When er nach mehr als 30 Sekunden oder nach Gebrauch des neuen Zugangsschlüssels wieder vorgelegt wird / Then lautet die Antwort `invalid_grant`, der Zugang ist widerrufen, und weder Zugangs- noch Erneuerungsschlüssel öffnen etwas.
- **AC-4:** Given ein alter Schlüssel mit der `client_id` eines anderen Programms oder ein unbekannter Schlüssel / When er vorgelegt wird / Then lautet die Antwort `invalid_grant`, und kein Zugang wird widerrufen.
- **AC-5:** Given Wiederholungen derselben alten Vorlage im Zeitfenster / When die 30 Sekunden seit der ersten Erneuerung vorbei sind / Then gilt AC-3, die Frist wird nie verlängert.
- **AC-6:** Given eine frühere Zusage von Claude, deren Beleg nachträglich ausgenommen wurde / When Claude dieselbe Zusage erneut setzt / Then antwortet der Dienst wie bei einem ersten Eintrag (kein `zusage_doppelt`), und der unsichtbare Eintrag bleibt unverändert.
- **AC-7:** Given höchstens so viele sichtbare offene Zusagen, wie erlaubt sind, plus unsichtbare / When Claude eine weitere setzt / Then zählen nur die sichtbaren (kein `zusagen_voll` wegen unsichtbarer), und der Dienst antwortet bei gleichem Stand wörtlich gleich, ob unsichtbare existieren oder nicht.
- **AC-8:** Given eine frühere Einordnung von Claude gleicher Art und gleichen Bezugs mit nachträglich ausgenommenem Beleg / When Claude eine neue Einordnung setzt / Then bleibt die unsichtbare unverändert (nicht ersetzt, kein Eintrag im Verlauf zu ihr).
- **AC-9:** Given die Richtlinie der Web-App und der Bestätigungsseite / When sie ausgeliefert werden / Then enthalten beide `require-trusted-types-for 'script'`, und die Skripte der Seiten haben keine Schreibzugriffe auf `innerHTML`, `outerHTML`, `insertAdjacentHTML`, `document.write`, `eval`, `new Function` und `srcdoc`.

## Was darf sich nicht ändern

- Die Bestätigungsseite funktioniert wie bisher (Bestätigen, Abbrechen, Fehleranzeige); kein neuer Rückweg.
- Erneuern mit dem aktuellen Schlüssel bleibt einmal gültig und rotiert wie bisher.
- Der Fehlertext an Claude bei ausgenommenen Bezügen bleibt wörtlich gleich dem bei unbekannten Nummern.
- Keine neue Abhängigkeit; Geheimnisse stehen weiter nur als SHA-256 in der Datenbank.

## Test Plan

Zuerst rot, dann grün: `tests/test_oauth.py` (AC-1 bis AC-5, AC-9 Bestätigungsseite), `tests/test_konnektor.py`
(AC-6 bis AC-8), `tests/test_seiten.py` (AC-9 Web-App). Bestehende Prüfung „alter Schlüssel nach Erneuerung“
(`test_erneuern_ersetzt_die_schluessel_desselben_zugangs`) wird an das neue Verhalten angepasst. Danach die ganze
Testreihe einmal; der Warnsatz wird in der Bestätigungsseite im Browser gesehen.

## Definition of Done

- Alle AC durch Tests belegt, zuerst rot, dann grün; ganze Testreihe grün.
- Warnsatz freigegeben und wörtlich im Issue festgehalten; Seite im Browser durchgespielt (Bestätigungsseite mit
  erfundenen Daten, Skript läuft unter der neuen Richtlinie ohne Verstoß).
- Ausgeliefert, Meldungen (Paket 2) als eigenes Issue angelegt.

## Manuelle Test-Schritte

Keine; alles über automatische Tests plus Durchlauf der Bestätigungsseite im Browser.

## Inline-Test (wird während Implementierung geschrieben)

- [ ] Warnsatz in beiden Sprachen auf der Seite (AC-1)
- [ ] Wiedervorlage und Widerruf der Kette (AC-2 bis AC-5)
- [ ] Einträge mit ausgenommenen Belegen zählen nicht (AC-6 bis AC-8)
- [ ] Trusted Types in beiden Richtlinien, keine Schreibzugriffe (AC-9)
