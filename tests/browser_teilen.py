"""Ein Browser je Testlauf und Browserart (#466).

Jeder Browserstart meldet sich beim Fenster-Dienst des Rechners an (am Mac bleibt je Start ein Mach-Port liegen, der
WindowServer kam so ans Limit, henemm-infra#1019). Die Tests teilen sich deshalb je Lauf einen Browser je Art; jeder Test
bekommt darin nur einen neuen, danach geschlossenen Kontext, ohne gemeinsame Cookies, Speicher oder Service Worker.
Alles läuft auf der Ereignisschleife des ganzen Laufs (`asyncio_default_test_loop_scope = session`, pytest.ini)."""
playwright_api = None
_treiber = None
_browser: dict[tuple, object] = {}
starts: list[tuple] = []  # je tatsächlichem Browserstart ein Eintrag (Art, Optionen), für Auswertungen


async def browser_holen(art: str, **optionen):
    """Der Browser der Art `art` (chromium, firefox, webkit); gestartet wird er nur beim ersten Mal oder nach einem Absturz."""
    global _treiber
    from playwright import async_api
    schluessel = (art, tuple(sorted(optionen.items())))
    b = _browser.get(schluessel)
    if b is not None and b.is_connected():
        return b
    if _treiber is None:
        _treiber = await async_api.async_playwright().start()
    b = await getattr(_treiber, art).launch(timeout=60000, **optionen)
    starts.append(schluessel)
    _browser[schluessel] = b
    return b


async def alle_schliessen() -> None:
    global _treiber
    for b in list(_browser.values()):
        try:
            await b.close()
        except Exception:  # noqa: BLE001 - schon beendet
            pass
    _browser.clear()
    if _treiber is not None:
        await _treiber.stop()
        _treiber = None
