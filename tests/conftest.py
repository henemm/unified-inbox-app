"""Gemeinsame Bausteine der Tests. Alle Daten sind erfunden."""
import itertools
import os

import pytest

import testuhr  # noqa: F401 – stellt die Uhr, bevor irgendein Modul von inbox oder ein Test `datetime` einliest (#519)
import beispiel
from zeitgrenze import zeitgrenze
from inbox.speicher import Speicher

_HERKUENFTE = itertools.count(1)


def pytest_addoption(parser):
    parser.addoption("--teil", default="", help="K/N: nur Teil K von N der Testreihe laufen lassen (K ab 1), für gleichzeitige Läufe auf GitHub")


def _gewicht(element):
    """Grobe Laufzeit eines Tests: Browser-Tests starten je Test einen Browser und zählen deshalb mehr."""
    return 8 if "browser" in element.fixturenames else 1


def pytest_collection_modifyitems(config, items):
    """`--teil K/N`: Ganze Testdateien werden nach Gewicht (größte zuerst, immer auf den leichtesten Teil) auf N Teile
    verteilt; jeder Test liegt in genau einem Teil. Die Verteilung hängt nur von den Tests ab, nicht von der Reihenfolge
    der Läufe."""
    angabe = config.getoption("--teil")
    if not angabe:
        return
    k, n = (int(zahl) for zahl in angabe.split("/"))
    if not 1 <= k <= n:
        raise pytest.UsageError("--teil erwartet K/N mit 1 <= K <= N")
    gewicht: dict[str, int] = {}
    for element in items:
        gewicht[element.path.name] = gewicht.get(element.path.name, 0) + _gewicht(element)
    last = [0] * n
    teil_von = {}
    for datei in sorted(gewicht, key=lambda d: (-gewicht[d], d)):
        leichtester = min(range(n), key=lambda i: (last[i], i))
        teil_von[datei] = leichtester + 1
        last[leichtester] += gewicht[datei]
    bleiben = [e for e in items if teil_von[e.path.name] == k]
    config.hook.pytest_deselected(items=[e for e in items if teil_von[e.path.name] != k])
    items[:] = bleiben


async def eigene_herkunft(anfrage, weiter):
    """Jede Anfrage des Test-Programms kommt von einer eigenen erfundenen Herkunft (Dokumentationsnetz 2001:db8::/32, je
    ein eigenes /64-Netz), wie über den eigenen Web-Server mit `X-Real-IP`. So bremst der Dienst (#109) nur Tests, die
    eine Herkunft selbst setzen; wer den Kopf schon mitgibt, behält ihn."""
    if "X-Real-IP" not in anfrage.headers:
        n = next(_HERKUENFTE)
        anfrage.headers["X-Real-IP"] = f"2001:db8:{n >> 16:x}:{n & 0xFFFF:x}::1"
    return await weiter(anfrage)


@pytest.fixture(autouse=True)
def zeitgrenze_je_test(request):
    """Jeder Test endet nach `TEST_ZEITGRENZE` Sekunden (Standard 300, 0 = aus) mit klarer Meldung (#327)."""
    sekunden = int(os.environ.get("TEST_ZEITGRENZE", "300"))
    if not sekunden:
        yield
        return
    with zeitgrenze(sekunden, request.node.nodeid):
        yield


def pytest_configure(config):
    config.addinivalue_line("markers", "ablehnen: der Eingang lehnt Automatisches ab wie im Betrieb (#704)")


@pytest.fixture(autouse=True)
def automatisches_aufnehmen(request, monkeypatch):
    """Übergang (#704): Tests ohne Markierung `ablehnen` nehmen Automatisches noch auf, weil sie die Bereiche „Rundschreiben“ und
    „Meldungen“ prüfen, die mit #716 bis #718 entfallen. Im Betrieb lehnt der Eingang es ab."""
    if request.node.get_closest_marker("ablehnen") is None:
        monkeypatch.setattr(Speicher, "automatisches_ablehnen", False)


@pytest.fixture
def aiohttp_client(aiohttp_client):
    """Wie das Original, aber mit `eigene_herkunft`; `middlewares=()` schaltet es für einen Test ab."""
    async def bauen(app, **angaben):
        angaben.setdefault("middlewares", (eigene_herkunft,))
        return await aiohttp_client(app, **angaben)
    return bauen


@pytest.fixture
def speicher():
    s = Speicher(":memory:")
    yield s
    s.schliessen()


@pytest.fixture
def monat(speicher):
    """Der Beispielmonat (tests/beispiel.py): (Speicher, Nummern zum Nachschlagen)."""
    return speicher, beispiel.anlegen(speicher)


@pytest.fixture(scope="session", autouse=True)
async def _browser_am_ende():
    """Die geteilten Browser (browser_teilen.py) werden einmal am Ende des Laufs beendet."""
    yield
    from browser_teilen import alle_schliessen
    await alle_schliessen()
