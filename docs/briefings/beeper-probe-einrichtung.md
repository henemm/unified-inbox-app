---
spec_file: docs/specs/fast/beeper-probe-einrichtung.md
spec_sha256: 0df55d17ef69a48d26c5a9947aff3518426f0b58b2c56c77b68a9a5476ddbef7
spec_frozen_sha256: 1139b2f88654c7fc522c162e1535081132efda29690f1f2da57c2867bc24b44d
---

# PO-Briefing: beeper-probe-einrichtung

- **Spec:** docs/specs/fast/beeper-probe-einrichtung.md
- **Issue:** #5
- **Erstellt:** 2026-12-25

## Was gebaut wird

Ein neuer Probelauf nutzt bestehende Signal- und WhatsApp-Kopplungen ohne erneutes Scannen weiter.

## Sichtbare Änderung

- **Heute:** Die Einrichtung hielt das verbundene WhatsApp für gescheitert und brach ab.
- **Danach:** Verbundene Netze werden übersprungen. Beispiel: Ist nur Signal verbunden und WhatsApp frei, erscheint nur der WhatsApp-Code. Ist ein Platz belegt, aber nicht verbunden, meldet ein eigenes Fenster „nicht erreichbar“ und endet. Lehnt Beeper den gespeicherten Zugang ab, endet die Einrichtung ebenfalls.
- **Was wegfällt oder schlechter wird:** Die Titel „Schritt 1 von 2“ und „Schritt 2 von 2“ und der Satz „Signal ist verbunden. Jetzt WhatsApp:“ entfallen. Die Probe, dass der Zugang nicht schreiben kann, entfällt. Bei belegtem, unverbundenem Netz startet auch mit dem anderen keine Messung.

## Definition of Done

Alle Tests sind grün, die neue Fassung samt Meldeeinstellung liegt auf dem Server, Beeper bleibt aus.

## Wie geprüft wird

Tests nutzen einen nachgebauten Beeper; wie sich das echte verhält, beweisen sie nicht.

## Kritische Anmerkungen

- Voller Zugang, vom Tech Lead entschieden: Senden verhindert nur unser Programm, nicht Beeper.
- Bei abgelehntem Zugang legt die Spec nicht fest, was das Fenster dir sagt.
- Ticket-Wortlaut nicht abrufbar; geprüft gegen Auftrag, Kurzfassung und dokumentierte Entscheidungen.

## Freigabe-Frage

Keine – Ampel gruen.

## Ampel

Ampel: gruen
