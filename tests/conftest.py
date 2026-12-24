"""Gemeinsame Bausteine der Tests. Alle Daten sind erfunden."""
import itertools

import pytest

import beispiel
from inbox.speicher import Speicher

_HERKUENFTE = itertools.count(1)


async def eigene_herkunft(anfrage, weiter):
    """Jede Anfrage des Test-Programms kommt von einer eigenen erfundenen Herkunft (Dokumentationsnetz 2001:db8::/32, je
    ein eigenes /64-Netz), wie über den eigenen Web-Server mit `X-Real-IP`. So bremst der Dienst (#109) nur Tests, die
    eine Herkunft selbst setzen; wer den Kopf schon mitgibt, behält ihn."""
    if "X-Real-IP" not in anfrage.headers:
        n = next(_HERKUENFTE)
        anfrage.headers["X-Real-IP"] = f"2001:db8:{n >> 16:x}:{n & 0xFFFF:x}::1"
    return await weiter(anfrage)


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
