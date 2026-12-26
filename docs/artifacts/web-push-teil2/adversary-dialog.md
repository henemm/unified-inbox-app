# Adversary Dialog — web-push-teil2
Spec: docs/specs/fast/web-push.md
Datum: 2026-12-26 07:19

## Checkliste
- [ ] **AC-1:** Given ein Gerät mit Sitzung und eingestellter `INBOX_ADRESSE` / When es sich per Schalter anmeldet / Then liegt genau ein Abo für dieses Gerät vor, und `GET /api/mitteilungen` meldet es als angemeldet.
- [ ] **AC-2:** Given Aufrufe ohne gültige Sitzung / When eine der vier Routen aufgerufen wird / Then lehnt der Dienst ab, und es entsteht kein Abo.
- [ ] **AC-3:** Given ein Endpunkt mit `http`, Loopback, privater oder roher IP-Adresse oder über 512 Zeichen / When er angemeldet werden soll / Then wird er abgelehnt, und es wird nie eine Anfrage dorthin gesendet.
- [ ] **AC-4:** Given der Testvektor aus RFC 8291, Anhang A / When die Nutzlast verschlüsselt wird / Then entsteht genau der Text des Vektors (bei festem Zufallswert), und der Empfängerschlüssel kann ihn wieder entschlüsseln.
- [ ] **AC-5:** Given ein Abo / When gesendet wird / Then trägt die Anfrage einen gültigen VAPID-Kopf (ES256, `aud` gleich Ursprung des Endpunkts, `exp` höchstens 12 Stunden), und die Nutzlast enthält nur den Anlass, nie Nachrichtentext.
- [ ] **AC-6:** Given ein Abo, dessen Push-Dienst mit 404 oder 410 antwortet / When gesendet wird / Then ist das Abo gelöscht; bei anderen Fehlern bleibt es bestehen.
- [ ] **AC-7:** Given ein entzogenes Gerät / When der Entzug geschieht / Then sind seine Abos weg und bekommen keine Mitteilung mehr.
- [ ] **AC-8:** Given ein angemeldetes Gerät / When „Probe senden“ getippt wird / Then geht die Probe nur an dieses Gerät, andere Geräte bekommen nichts.
- [ ] **AC-9:** Given ein Browser mit Worker / When eine Push-Nachricht mit Anlass `probe` ankommt / Then zeigt der Worker eine Mitteilung mit dem Text des Katalogs in der Sprache der Seite; ein Tipp darauf öffnet oder fokussiert die App.
- [ ] **AC-10:** Given die Seite Einstellungen / When sie geladen wird / Then zeigt sie den Schalter in den vier Zuständen des Entwurfs (aus, an mit Probe, blockiert, iPhone ohne Home-Bildschirm), und Ein- und Ausschalten wirken auf das Abo.
- [ ] **AC-11:** Given kein Gerät ist angemeldet oder `INBOX_ADRESSE` fehlt / When gesendet werden soll / Then geht nichts hinaus, und die Meldung nennt den Grund.
- [ ] **AC-12:** Given der Textkatalog / When er geprüft wird / Then haben alle neuen Texte Deutsch und Englisch, und kein Text steht im Code.

## Dialog

### Runde 1
**Adversary:**
**Implementierer:**

### Runde 2
**Adversary:**
**Implementierer:**

## Herkunft der Vorbedingungen

<!-- vom Prüfer auszufüllen, siehe `precondition_origins.py` -->

## Verdict
