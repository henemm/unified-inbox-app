bump: minor

### Web-App Teil (a): Anmeldung mit Passkey
- #56, #5: Der Dienst lässt nur noch an die Daten, wer sich mit einem Passkey angemeldet hat (oder den Schlüssel der Instanz kennt). Das erste Gerät wird mit einem Code gekoppelt, den `python -m inbox code` ausstellt; weitere Geräte koppelt ein angemeldetes Gerät. Geräte lassen sich auflisten und einzeln entziehen.
