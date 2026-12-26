"""Ein hängender Test endet mit Zeitüberschreitung und klarer Meldung statt still zu warten (#327). Alle Daten sind erfunden."""
import asyncio
import time

import pytest

from zeitgrenze import ZeitgrenzeUeberschritten, browser_nicht_installiert, zeitgrenze


def test_blockierender_aufruf_endet_mit_meldung():
    start = time.monotonic()
    with pytest.raises(ZeitgrenzeUeberschritten, match=r"Test .*meine_probe.* nach 1 s"):
        with zeitgrenze(1, "meine_probe"):
            time.sleep(10)
    assert time.monotonic() - start < 5


def test_wartende_schleife_endet_mit_meldung():
    with pytest.raises(ZeitgrenzeUeberschritten, match="nach 1 s"):
        with zeitgrenze(1, "schleife"):
            asyncio.run(asyncio.sleep(10))


def test_schnelle_arbeit_bleibt_unberuehrt():
    with zeitgrenze(5, "schnell"):
        pass
    time.sleep(0.1)  # der Wecker ist abgeräumt


@pytest.mark.parametrize("text,erwartet", [
    ("BrowserType.launch: Executable doesn't exist at /x/firefox", True),
    ("BrowserType.launch: Timeout 30000ms exceeded.", False),
    ("Target page, context or browser has been closed", False),
])
def test_nur_fehlende_installation_zaehlt_als_nicht_verfuegbar(text, erwartet):
    assert browser_nicht_installiert(Exception(text)) is erwartet
