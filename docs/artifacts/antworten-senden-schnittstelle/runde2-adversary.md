# Gegenprüfung Runde 2 – antworten-senden-schnittstelle (#124)

Tests: Zielauf (test_senden_schnittstelle, test_senden, test_speicher, test_konnektor) 153 bestanden, 0 fehlgeschlagen.
Gesamtlauf: 1801 bestanden, 0 fehlgeschlagen, 27 übersprungen (Skips vorbestehend, nicht aus dieser Änderung; Ausgabe im Scratchpad full.txt).

## (1) Behebungen

F-A (Ausnahme in ausgang_ablage nach erfolgtem Senden): WIRKSAM.
- inbox/senden.py:244-250: try/except um speicher.ausgang_ablage; Log nur mit type(fehler).__name__ (Zeile 250), keine Meldung, keine Zugangsdaten. Rückgabe ist der Eintrag aus _ergebnis (gesendet/offen).
- Beleg: tests/test_senden_schnittstelle.py:284 (Route 200, gesendet, ablage offen, genau 1 Mail). Eigener Probelauf: Route mit gestopptem IMAP liefert 200, ergebnis gesendet, ablage fehler, ablage_text "unerwartet: AttributeError" (Artefakt des Probe-Aufbaus, kein Produktionsfehler); kein Geheimnis in Antwort, Log (DEBUG) oder Protokollzeile.
- Nebenwirkung: Die Antwort meldet Erfolg, wenn das Senden erfolgte; ein anschließender Wiederholungsaufruf mit gleichem Schlüssel liefert den gespeicherten Eintrag, sendet nicht erneut. Keine negative Nebenwirkung gefunden.

F-B (Trigger ausgang_nur_ergebnis): WIRKSAM.
- inbox/speicher.py:403-409 (Stufe 17): Ablagefelder nur änderbar, wenn OLD.ablage='offen' und NEW.ergebnis != 'offen'.
- inbox/speicher.py:2711-2720: ausgang_ergebnis setzt bei Nicht-gesendet im selben UPDATE ablage='keine' (CASE), bei gesendet bleibt ablage offen. Das UPDATE besteht den Trigger, weil NEW.ergebnis != 'offen'.
- Migration 16->17 mit echter Stufe-16-Datenbank (Scratchpad mig.py, SCHEMA[0:16] aufgebaut, Zeilen gesendet/offen/fehler eingefügt, dann Speicher() geöffnet): user_version 17; alle Altzeilen ablage='keine'; Alt-gesendet: Ablage nachträglich ändern -> ABORT; Alt-offen: Ablage ohne Ergebnis -> ABORT; Alt-offen später per API auf fehler -> ablage bleibt 'keine'. Neuer Eintrag: Ablage vor Ergebnis -> ABORT; nach Ergebnis gesendet ablage offen; ausgang_ablage('fehler') ok; zweite Ablage (abgelegt/keine/offen) abgelehnt; Ergebnis nachträglich ändern -> ABORT; DELETE -> ABORT; ablage zurück auf offen -> ABORT.

## (2) ACs 1-11

- AC-1 (nur Sitzung; Schlüssel der Instanz 403 nur_sitzung, ohne Zugang 401): PROVEN. inbox/dienst.py:397-402 (antwort_senden, nur_sitzung); tests/test_senden_schnittstelle.py:89. Probe: falsche Sitzung -> 401 anmeldung, keine Mail.
- AC-2 (Konnektor sendet nicht): PROVEN. Test :117; Konnektor erreicht die Route nicht (dienst.py Zugangsprüfung, Zeile 786 Route).
- AC-3 (fremder Origin abgelehnt): PROVEN. Test :135; Route mit expect_handler/_erwartung registriert (dienst.py:789).
- AC-4 (Gerät = Passkey-Name der Sitzung): PROVEN. dienst.py:408-410; Test :145 (Geraet "Telefon Dachs" im Protokoll).
- AC-5 (Kopie in Gesendet): PROVEN. senden.py:151-170 kopie_ablegen, 240-243; Test :157.
- AC-6 (Ablage scheitert, Senden bleibt erfolgt): PROVEN. senden.py:164-168; Test :176 (zwei Ursachen).
- AC-7 (_SMTP_ABLEGEN auto/ja/nein, gmail/office365 selbst): PROVEN. senden.py:34 und 143-148 ablegen_noetig; Tests :194, :202.
- AC-8 (ohne erfolgtes Senden keine Ablage): PROVEN. senden.py:238-243 (Ablage nur bei ablage 'offen' nach Ergebnis gesendet); Probe: abgelehnt -> ablage keine, 0 APPEND.
- AC-9 (Fehlertexte nur_lesen/unbekannt/eingabe, de+en): PROVEN. senden.py:127 nur_lesen; dienst.py:_STATUS; Test :224; Probe: unbekannte Nummer 404, nicht numerische Nummer 404.
- AC-10 (Protokoll unveränderlich): PROVEN. speicher.py:403-409; Test :248, :296; Probe Migration siehe oben.
- AC-11 (Einmal-Schlüssel): PROVEN. senden.py:164-186 _beginnen; Test :274. Eigener Angriff: 4 gleichzeitige Aufrufe mit gleichem Schlüssel bei künstlich langsamem SMTP -> 4 x HTTP 200, genau 1 Mail, 1 Eintrag, 1 APPEND.

## (3) Eigene Angriffe

- Doppelter Einmal-Schlüssel während laufendem Senden: eine Mail, ein Eintrag (s. AC-11). Die drei Parallel-Aufrufe sehen den Eintrag im Zustand ergebnis offen/ablage offen (HTTP 200), also kein Endergebnis. Siehe F-1.
- Unerwartete Ausnahme in uebermitteln: HTTP 500 generisch ("intern"), Eintrag ergebnis fehler, ablage keine, Fehlertext nur "unerwartet: RuntimeError"; die Ausnahmemeldung (mit Passwort in der Probe) taucht weder in Antwort noch Protokoll noch Log auf (dienst.py:93 loggt nur den Typnamen). Wiederholung mit gleichem Schlüssel: 200, kein zweites Senden.
- Logausgabe: bei DEBUG-Log, gescheiterter Ablage: weder SMTP-Passwort noch IMAP-Passwort noch Schlüssel der Instanz in Log, Antwort oder Protokollzeilen.
- Sitzungspflicht: ohne/ungültige Sitzung 401; Schlüssel der Instanz 403; senden.py/dienst.py prüfen SITZUNG_WERT vor dem Lesen des Körpers.
- Reihenfolge Ergebnis/Ablage: direkte UPDATE auf Ablage vor Ergebnis blockiert; Ergebnis+Ablage zugleich erlaubt (siehe F-2).

## Befunde

F-1 (LOW, edge_case, Code reference: inbox/senden.py:164-172): Ein gleichzeitiger Wiederholungsaufruf mit gleichem Einmal-Schlüssel, während das erste Senden noch läuft, bekommt HTTP 200 mit dem Eintrag im Zustand ergebnis "offen" (kein Endergebnis, keine Fehlermeldung). Spec AC-11 verlangt nur eine Mail und einen Eintrag; erfüllt. Spec-Klarstellung nötig: Soll ein Aufrufer bei "offen" auf Wiederholung verwiesen werden? Kein Blocker.

F-2 (LOW, anti_pattern, Code reference: inbox/speicher.py:403-409): Der Trigger prüft nicht, dass die Ablage zum Ergebnis passt. Mit rohem SQL lässt sich ein offener Eintrag in einem UPDATE auf ergebnis 'abgelehnt' mit ablage 'abgelegt' setzen (Probe: OK). Über die Programmwege (ausgang_ergebnis setzt 'keine') nicht erreichbar; nur direkter Datenbankzugriff. Kein Blocker.

Keine Befunde der Schwere MEDIUM oder höher. Geprüfte Dateien: inbox/senden.py, inbox/speicher.py, inbox/dienst.py, inbox/einstellungen.py, tests/test_senden_schnittstelle.py, tests/postfach.py.

VERDICT: VERIFIED
