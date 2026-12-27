"""Bilder „Heute“ für #361 (mit dem Zusatz `nachher`: Stand nach Entwurf A, der Dienst führt Mehmet Yilmaz selbst zusammen): Seite Personen mit „Dieselbe Person?“ und eine zusammengeführte Person, mit dem erfundenen
Beispielmonat (tests/beispiel.py), am Rechner, hell.

Aufruf: .venv/bin/python docs/artifacts/personen-zusammenfuehren-361/heute.py (braucht Playwright mit Chromium).
"""
import asyncio
import socket
import sys
from pathlib import Path

HIER = Path(__file__).resolve().parent
sys.path.insert(0, str(HIER.parents[2]))
sys.path.insert(0, str(HIER.parents[2] / "tests"))

from aiohttp import web  # noqa: E402
from playwright.async_api import async_playwright  # noqa: E402

import beispiel  # noqa: E402
from inbox.dienst import ANMELDUNG, app_bauen  # noqa: E402
from inbox.einstellungen import Einstellungen  # noqa: E402
from inbox.speicher import Speicher  # noqa: E402
from passkey import Passkey  # noqa: E402

RECHNER = {"width": 1280, "height": 860}


async def main():
    speicher = Speicher(":memory:")
    beispiel.anlegen(speicher)
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    adresse = f"http://localhost:{port}"
    app = app_bauen(Einstellungen(daten=":memory:", schluessel="x" * 40, adresse=adresse), speicher)
    runner = web.AppRunner(app)
    await runner.setup()
    await web.TCPSite(runner, "127.0.0.1", port).start()
    anmeldung = app[ANMELDUNG]
    async with async_playwright() as pw:
        b = await pw.chromium.launch()
        aufgabe = anmeldung.aufgabe_anlegen(anmeldung.code_ausstellen()["code"], "Entwurf")["aufgabe"]
        sitzung = anmeldung.anlegen(Passkey().anlegen(aufgabe, herkunft=adresse, rp_id=anmeldung.rp_id))
        k = await b.new_context(viewport=RECHNER, color_scheme="light", locale="de-DE", service_workers="block")
        await k.add_cookies([{"name": "__Host-sitzung", "value": sitzung, "domain": "localhost", "path": "/", "secure": True,
                              "httpOnly": True, "sameSite": "Strict"}])
        s = await k.new_page()
        if "nachher" in sys.argv:
            speicher.sichere_zusammenfuehren()
            pid = speicher.zusammenfuehrungen()[0]["person"]["id"]
            await s.goto(adresse + "/#/personen")
            await s.wait_for_timeout(1500)
            await s.screenshot(path=str(HIER / "nachher-personen.png"))
            await s.goto(adresse + f"/#/personen/{pid}")
            await s.wait_for_timeout(1500)
            await s.screenshot(path=str(HIER / "nachher-person.png"), full_page=True)
            await s.locator(".zusammen").get_by_role("button").click()
            await s.wait_for_timeout(1500)
            await s.screenshot(path=str(HIER / "nachher-getrennt.png"))
            await k.close()
            await b.close()
            await runner.cleanup()
            return
        await s.goto(adresse + "/#/personen")
        await s.wait_for_timeout(1500)
        await s.screenshot(path=str(HIER / "heute-personen.png"))  # Ausschnitt der Inhaltsspalte: heute-personen-ausschnitt.png
        v = speicher.vorschlaege()[0]
        ergebnis = speicher.vorschlag_entscheiden(v["id"], True)
        await s.goto(adresse + f"/#/personen/{ergebnis['person']['id']}")
        await s.wait_for_timeout(1500)
        await s.screenshot(path=str(HIER / "heute-person.png"), full_page=True)
        await k.close()
        await b.close()
    await runner.cleanup()


asyncio.run(main())
