"""Zeitgrenze je Test und Erkennung „Browser nicht installiert“ (#327).

Hängt ein Test (Browser startet nicht, Seite antwortet nie, Rechner überlastet), soll der Lauf mit einer klaren Meldung
enden statt still zu warten."""
import signal
from contextlib import contextmanager


class ZeitgrenzeUeberschritten(Exception):
    """Der Test hat die erlaubte Zeit überschritten."""


@contextmanager
def zeitgrenze(sekunden: int, name: str):
    """Bricht den laufenden Test nach `sekunden` ab (SIGALRM im Hauptfaden; auch ein wartender Ereignisschleifen-Aufruf
    wird unterbrochen). Ohne SIGALRM (z. B. Windows) oder außerhalb des Hauptfadens gilt keine Grenze."""
    if not hasattr(signal, "SIGALRM"):
        yield
        return

    def melden(*_):
        raise ZeitgrenzeUeberschritten(
            f"Test {name} nach {sekunden} s abgebrochen: hängt vermutlich (Browser startet nicht, Seite antwortet nie "
            f"oder Rechner überlastet). Grenze ändern: Umgebungsvariable TEST_ZEITGRENZE (Sekunden, 0 = aus).")

    try:
        alt = signal.signal(signal.SIGALRM, melden)
    except ValueError:  # nicht im Hauptfaden
        yield
        return
    signal.alarm(sekunden)
    try:
        yield
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, alt)


def browser_nicht_installiert(fehler: Exception) -> bool:
    """Nur ein fehlendes Browser-Programm lässt einen Test überspringen; ein Start, der hängt oder abstürzt, ist ein Fehler."""
    return "Executable doesn't exist" in str(fehler)
