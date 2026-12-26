"""Bilder „Heute“ für #287: die heutige Web-App mit dem erfundenen Korpus (Eingang, Unterhaltung, Person; Rechner und Handy, hell).

Aufruf: .venv/bin/python docs/artifacts/claude-beim-eingang/heute.py (braucht Playwright mit Chromium). Die Zeiten des Korpus werden
auf heute verschoben, damit „Wartet auf dich“ so rechnet wie im Alltag.
"""
import asyncio
import json
import socket
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

HIER = Path(__file__).resolve().parent
sys.path.insert(0, str(HIER.parents[2]))
sys.path.insert(0, str(HIER.parents[2] / "tests"))
sys.path.insert(0, str(HIER))

from aiohttp import web  # noqa: E402
from playwright.async_api import async_playwright  # noqa: E402

import messlauf  # noqa: E402
from inbox.dienst import ANMELDUNG, app_bauen  # noqa: E402
from inbox.einstellungen import Einstellungen  # noqa: E402
from inbox.speicher import Speicher  # noqa: E402
from passkey import Passkey  # noqa: E402

HANDY, RECHNER = {"width": 390, "height": 844}, {"width": 1280, "height": 860}


def verschoben(daten):
    abstand = date.today() - messlauf.TAG
    for u in daten:
        for n in u["nachrichten"]:
            z = datetime.fromisoformat(n["zeit"]) + abstand
            n["zeit"] = z.isoformat()
    return daten


async def main():
    daten = verschoben(messlauf.korpus())
    speicher = Speicher(":memory:")
    zuordnung = messlauf.aufnehmen(speicher, daten)
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    adresse = f"http://localhost:{port}"
    app = app_bauen(Einstellungen(daten=":memory:", schluessel="x" * 40, adresse=adresse), speicher)
    runner = web.AppRunner(app)
    await runner.setup()
    await web.TCPSite(runner, "127.0.0.1", port).start()
    anmeldung = app[ANMELDUNG]
    jonas = next(p["id"] for p in speicher.personen_liste("Albrecht"))
    seiten = {"eingang": "/#/eingang", "unterhaltung": f"/#/unterhaltung/{zuordnung['a22']}", "person": f"/#/personen/{jonas}"}
    async with async_playwright() as pw:
        b = await pw.chromium.launch()
        for groesse, name in ((RECHNER, "rechner"), (HANDY, "handy")):
            aufgabe = anmeldung.aufgabe_anlegen(anmeldung.code_ausstellen()["code"], "Messlauf")["aufgabe"]
            sitzung = anmeldung.anlegen(Passkey().anlegen(aufgabe, herkunft=adresse, rp_id=anmeldung.rp_id))
            k = await b.new_context(viewport=groesse, color_scheme="light", locale="de-DE", service_workers="block")
            await k.add_cookies([{"name": "__Host-sitzung", "value": sitzung, "domain": "localhost", "path": "/", "secure": True,
                                  "httpOnly": True, "sameSite": "Strict"}])
            s = await k.new_page()
            for seite, pfad in seiten.items():
                await s.goto(adresse + pfad)
                await s.wait_for_timeout(1500)
                await s.screenshot(path=str(HIER / f"heute-{seite}-{name}.png"), full_page=False)
            await k.close()
        await b.close()
    await runner.cleanup()


asyncio.run(main())
