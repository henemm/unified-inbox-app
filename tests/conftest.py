"""Gemeinsame Bausteine der Tests. Alle Daten sind erfunden."""
import pytest

import beispiel
from inbox.speicher import Speicher


@pytest.fixture
def speicher():
    s = Speicher(":memory:")
    yield s
    s.schliessen()


@pytest.fixture
def monat(speicher):
    """Der Beispielmonat (tests/beispiel.py): (Speicher, Nummern zum Nachschlagen)."""
    return speicher, beispiel.anlegen(speicher)
