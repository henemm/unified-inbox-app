"""Durchlauf zu #353 mit erfundenen Daten: echter Dienst, echte Seite, echter Eingangsdurchgang mit nachgestelltem `claude`.

Aufruf aus dem Repo: PYTHONPATH=.:tests python docs/artifacts/person-hinweis-353/durchlauf.py
"""
import asyncio
import socket
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from aiohttp import web
from playwright.async_api import async_playwright

import beispiel
from inbox import eingang
from inbox.dienst import ANMELDUNG, app_bauen
from inbox.einstellungen import Einstellungen
from inbox.nachschlagen import _ausfuehren
from inbox.speicher import Speicher
from test_oberflaeche import HANDY, SITZUNG, sitzung_direkt

ZIEL = Path(__file__).parent
TEXT = "Ergänze: Wir kennen uns auch vom Nachbarschaftsfest 2025."


async def main():
    ordner = tempfile.mkdtemp()
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    adresse = f"http://localhost:{port}"
    einst = Einstellungen(daten=f"{ordner}/inbox.sqlite", adresse=adresse, port=port,
                          claude_befehl=str(Path("tests/claude_ersatz.py").resolve()))
    speicher = Speicher(einst.daten)
    beispiel.anlegen(speicher)
    p = speicher.personen(fuer_claude=True)[0]["id"]
    n = speicher._kontakt_nachricht(p, True)["nachricht"]
    speicher.woher_schreiben(p, "Ihr plant gemeinsam den Büroumzug.", [n])
    _, schluessel = speicher.zugang_anlegen("schluessel", "Eingangslauf")
    app = app_bauen(einst, speicher)
    runner = web.AppRunner(app)
    await runner.setup()
    await web.TCPSite(runner, "127.0.0.1", port).start()
    async with async_playwright() as pw:
        b = await pw.chromium.launch()
        k = await b.new_context(viewport=HANDY, color_scheme="light", locale="de-DE", device_scale_factor=2)
        await k.add_cookies([{"name": SITZUNG, "value": sitzung_direkt(adresse, app[ANMELDUNG]), "domain": "localhost",
                              "path": "/", "secure": True, "httpOnly": True, "sameSite": "Strict"}])
        s = await k.new_page()
        await s.goto(f"{adresse}/#/personen/{p}")
        zeile = s.locator('[data-abschnitt="hinweis"]')
        await zeile.get_by_role("textbox").wait_for()
        await s.locator('[data-abschnitt="woher"]').wait_for()
        print(await zeile.get_by_role("button", name="An Claude geben").bounding_box(), await zeile.get_by_role("button", name="An Claude geben").evaluate("e => [getComputedStyle(e).textIndent, getComputedStyle(e).padding, e.scrollWidth]"))
        await s.screenshot(path=str(ZIEL / "nachweis-1-ruhe.png"))
        await zeile.get_by_role("textbox").click()
        await zeile.get_by_role("textbox").fill(TEXT)
        await s.screenshot(path=str(ZIEL / "nachweis-2-schreiben.png"))
        await zeile.get_by_role("button", name="An Claude geben").click()
        await zeile.get_by_text("Wird eingearbeitet").wait_for()
        await s.screenshot(path=str(ZIEL / "nachweis-3-wartet.png"))

        def lauf():
            eigener = Speicher(einst.daten)
            try:
                return eingang.durchgang(einst, schluessel, "", eigener, ausfuehren=_ausfuehren, hoechstens=0,
                                         jetzt=datetime.now(timezone.utc))
            finally:
                eigener.schliessen()

        print(await asyncio.to_thread(lauf))
        print(speicher.person(p)["hinweis"])
        print(eingang.verbrauchsdatei(einst).read_text())
        await zeile.get_by_text("eingearbeitet:").wait_for(timeout=20000)
        await zeile.get_by_text("✓").wait_for(timeout=20000)
        await s.get_by_text("Nachgestellt: " + TEXT).wait_for()
        await s.screenshot(path=str(ZIEL / "nachweis-4-eingearbeitet.png"))
        await b.close()
    await runner.cleanup()


asyncio.run(main())
