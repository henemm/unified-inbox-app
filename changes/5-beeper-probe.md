bump: patch

### Beeper-Probe: verbundene Netze werden übersprungen
- #5: Die Einrichtung der Beeper-Probe erkennt, ob Signal und WhatsApp schon verbunden sind, und koppelt sie dann nicht neu. Ist ein Netz angemeldet, aber nicht erreichbar, sagt sie das und schaltet Beeper aus. Die Programme der Probe liegen jetzt mit Tests im Repo; das Messprogramm stellt nur Anfragen von einer festen Leseliste.
