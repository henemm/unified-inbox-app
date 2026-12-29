"""Durchlauf zu #640 mit erfundenen Daten: echter Dienst, echte Seite, echter Eingangsdurchgang mit dem echten `claude`.

Aufruf aus dem Repo: PYTHONPATH=.:tests python docs/artifacts/640/durchlauf.py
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
from inbox.speicher import Speicher
from test_oberflaeche import HANDY, SITZUNG, sitzung_direkt

ZIEL = Path(__file__).parent
TEXT = "Ich kenne {name} über das Startup Blaukraut, da waren wir mal zusammen im Gründerteam. Unterlagen von damals schuldet mir {name} noch."


async def main():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    adresse = f"http://localhost:{port}"
    einst = Einstellungen(daten=f"{tempfile.mkdtemp()}/inbox.sqlite", adresse=adresse, port=port)
    speicher = Speicher(einst.daten)
    beispiel.anlegen(speicher)
    p = speicher.personen(fuer_claude=True)[0]
    n = speicher._kontakt_nachricht(p["id"], True)["nachricht"]
    speicher.akte_schreiben("person", p["id"], "## Stand\nIhr plant gemeinsam den Büroumzug.", [n])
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
        await s.goto(f"{adresse}/#/personen/{p['id']}")
        zeile = s.locator('[data-abschnitt="hinweis"]')
        await zeile.get_by_role("textbox").click()
        await zeile.get_by_role("textbox").fill(TEXT.format(name=p["name"].split()[0]))
        await zeile.get_by_role("button", name="An Claude geben").click()
        await zeile.get_by_text("Wird eingearbeitet").wait_for()

        def lauf():
            eigener = Speicher(einst.daten)
            try:
                return eingang.durchgang(einst, schluessel, "", eigener, hoechstens=0, jetzt=datetime.now(timezone.utc))
            finally:
                eigener.schliessen()

        print(await asyncio.to_thread(lauf))
        print(eingang.verbrauchsdatei(einst).read_text())
        person = speicher.person(p["id"])
        print("Hinweis:", person["hinweis"], "\nWoher:", person["woher"]["text"], person["woher"].get("hinweis_am"), [x["id"] for x in person["woher"]["belege"]],
              "\nZusammenfassungen:", [z["text"] for z in person["zusammenfassungen"]], "\nAkte:", speicher.person_akte_seite(p["id"])["akte"]["text"])
        await zeile.get_by_text("✓").wait_for(timeout=20000)
        await s.locator('[data-abschnitt="woher"]').get_by_text("von dir").wait_for()
        await s.screenshot(path=str(ZIEL / "nachweis.png"))
        await b.close()
    await runner.cleanup()


asyncio.run(main())
