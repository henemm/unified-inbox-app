---
spec_file: docs/specs/fast/antworten-web-unterhaltung.md
spec_sha256: ccc926a95c1982897797c785e951934fa4e145ef41c0d8eb4afdc69d11addb43
spec_frozen_sha256: 85414f8fb280c77a9d8c360ee98cfa4f16ea392b0247c2c31e741633eb80a650
---

# PO-Briefing: antworten-web-unterhaltung

- **Spec:** docs/specs/fast/antworten-web-unterhaltung.md
- **Issue:** #120
- **Erstellt:** 2026-12-25

## Was gebaut wird

Unter der Mail erscheinen Antwort-Entwürfe mit Bearbeiten, Verwerfen und Senden nach Rückfrage; eigene Antworten sind möglich.

## Sichtbare Änderung

- **Heute:** Die Unterhaltung zeigt nur Mails. Antworten oder Entwürfe gibt es in der Web-App nicht, Today kennt keine Entwurfs-Marke.
- **Danach:** Unter der beantworteten Mail steht die Karte „Antwort-Entwurf · von Claude“ mit Senden …, Bearbeiten, Verwerfen. „Senden …“ fragt „Diese Mail jetzt senden?“. Danach steht „Gesendet an anna@beispiel.example. Steht im Ausgang.“. Today zeigt „Antwort-Entwurf liegt bereit“.
- **Was wegfällt oder schlechter wird:** Nichts verschwindet. Der Knopf „Ausgang ansehen“ fehlt vorerst, weil die Seite „Ausgang“ noch nicht existiert.

## Definition of Done

Entwurfskarte, Rückfrage, Senden, eigene Antwort und Today-Marke funktionieren im Browser am Handy-Format, belegt durch helle Bilder im Issue.

## Wie geprüft wird

Browser-Tests mit Test-SMTP-Server belegen jede Anforderung; die echte Mail-Zustellung an reale Server prüfen sie nicht.

## Kritische Anmerkungen

- Abweichung: Der Knopf „Ausgang ansehen“ fehlt, obwohl das Issue ihn verlangt; nur der Satz „Steht im Ausgang.“ erscheint.
- Zusatz: Fünf Warntexte (Link, Telefon, Konto, Betrag) und „Sichern“ hat der Tech Lead ergänzt, nicht freigegeben.
- Die Spec ändert zwei Lesefelder im Dienst; das Issue nennt das nicht ausdrücklich.

## Freigabe-Frage

Ist es in Ordnung, dass „Ausgang ansehen“ erst mit der Ausgang-Seite kommt und die ergänzten Warntexte gelten?

## Ampel

Ampel: rot
