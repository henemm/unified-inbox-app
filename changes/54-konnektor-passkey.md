bump: minor

### Konnektor: Anmeldung der Claude-App mit Passkey
- #54, #6: Die Claude-App verbindet den Konnektor ohne eigenen Schlüssel. Sie meldet sich selbst an, der Besitzer bestätigt auf einer Seite des Dienstes mit seinem Passkey, danach liest Claude mit einem Zugang, der eine Stunde gilt, sich erneuern lässt und jederzeit widerrufen werden kann. Ohne Passkey-Bestätigung entsteht kein Zugang; der Schlüssel für Claude Code bleibt unverändert.
