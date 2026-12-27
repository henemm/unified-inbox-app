"""Durchlauf zu #336 mit erfundenen Daten: echter Dienst, echte Seite, Claude schreibt, der Betreiber ändert, Claude schlägt vor, Übernehmen.

Aufruf aus dem Repo: PYTHONPATH=.:tests python docs/artifacts/akte-vorschlag-336/nachweis.py
"""
import asyncio
import socket
from pathlib import Path

from aiohttp import web
from playwright.async_api import async_playwright

import beispiel
from inbox.dienst import ANMELDUNG, app_bauen
from inbox.einstellungen import Einstellungen
from inbox.speicher import Speicher
from test_dienst import SCHLUESSEL
from test_oberflaeche import RECHNER, SITZUNG, sitzung_direkt
from test_vorgaenge_web import _aufbau

ZIEL = Path(__file__).parent


async def main():
    speicher = Speicher(":memory:")
    beispiel.anlegen(speicher)
    _, n, _, p = _aufbau(speicher)
    for i, text in enumerate(("Inhaber der Musterfirma.", "Inhaber der Musterfirma, Partner beim Büroumzug.",
                              "Inhaber der Musterfirma, Partner beim Büroumzug, siezt dich.")):
        speicher.akte_schreiben("person", p, f"## Wer ist das\n{text} [{n[i % 2]}]", [n[i % 2]])
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    adresse = f"http://localhost:{port}"
    app = app_bauen(Einstellungen(daten=":memory:", schluessel=SCHLUESSEL, adresse=adresse), speicher)
    runner = web.AppRunner(app)
    await runner.setup()
    await web.TCPSite(runner, "127.0.0.1", port).start()
    async with async_playwright() as pw:
        b = await pw.chromium.launch()
        k = await b.new_context(viewport={**RECHNER, "height": 800}, color_scheme="light", locale="de-DE", device_scale_factor=1, bypass_csp=True)
        await k.add_cookies([{"name": SITZUNG, "value": sitzung_direkt(adresse, app[ANMELDUNG]), "domain": "localhost",
                              "path": "/", "secure": True, "httpOnly": True, "sameSite": "Strict"}])
        s = await k.new_page()
        a = s.locator('[data-abschnitt="akte"]')
        await s.goto(f"{adresse}/#/personen/{p}")
        await a.wait_for()
        await a.get_by_role("button", name="Ändern").click()
        await a.locator("textarea").fill("## Wer ist das\nInhaber der Musterfirma, Partner beim Büroumzug. Duzt mich.")
        await a.get_by_role("button", name="Speichern").click()
        await a.locator(".marke", has_text="deine Fassung").wait_for()
        speicher.akte_schreiben("person", p, "## Wer ist das\nInhaber der Musterfirma, Partner beim Büroumzug. Duzt mich.\n- Das Angebot ist eingegangen, die Antwort steht aus [%d]" % n[1], [n[1]])
        await s.reload()
        await a.locator('[data-abschnitt="vorschlag"]').wait_for()
        await a.screenshot(path=str(ZIEL / "nachweis-1-vorschlag.png"))
        await a.get_by_role("button", name="Übernehmen").click()
        await a.locator('[data-abschnitt="vorschlag"]').wait_for(state="detached")
        await a.screenshot(path=str(ZIEL / "nachweis-2-uebernommen.png"))
        await b.close()
    await runner.cleanup()


asyncio.run(main())
