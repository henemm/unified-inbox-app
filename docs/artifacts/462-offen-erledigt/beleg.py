"""Durchlauf für #462 mit dem fertigen Umbau: aufklappen, Beleg ansehen, wieder öffnen, Rückgängig. Alle Daten sind erfunden (siehe bilder.py)."""
import asyncio
import socket
from datetime import datetime

from aiohttp import web
from playwright.async_api import async_playwright

from bilder import ANMELDUNG, HANDY, HIER, JETZT, RECHNER, Einstellungen, Passkey, anlegen, app_bauen


async def main() -> None:
    speicher, vorgang, punkt, protokoll = anlegen()
    speicher.punkt_schreiben(vorgang, "offen", None, [protokoll], punkt=punkt, entfaellt=True)
    with socket.socket() as so:
        so.bind(("127.0.0.1", 0))
        port = so.getsockname()[1]
    adresse = f"http://localhost:{port}"
    app = app_bauen(Einstellungen(daten=":memory:", schluessel="x" * 40, adresse=adresse), speicher)
    runner = web.AppRunner(app)
    await runner.setup()
    await web.TCPSite(runner, "127.0.0.1", port).start()
    anmeldung = app[ANMELDUNG]
    aufgabe = anmeldung.aufgabe_anlegen(anmeldung.code_ausstellen()["code"], "Bilder")["aufgabe"]
    sitzung = anmeldung.anlegen(Passkey().anlegen(aufgabe, herkunft=adresse, rp_id=anmeldung.rp_id))
    async with async_playwright() as pw:
        b = await pw.chromium.launch()
        for name, groesse, farbe in (("handy", HANDY, "light"), ("rechner", RECHNER, "light"), ("dunkel", HANDY, "dark")):
            k = await b.new_context(viewport=groesse, device_scale_factor=2, color_scheme=farbe, locale="de-DE", timezone_id="Europe/Berlin", service_workers="block")
            await k.add_cookies([{"name": "__Host-sitzung", "value": sitzung, "domain": "localhost", "path": "/", "secure": True, "httpOnly": True, "sameSite": "Strict"}])
            s = await k.new_page()
            fehler = []
            s.on("pageerror", lambda e: fehler.append(str(e)))
            await s.clock.set_fixed_time(datetime.fromisoformat(JETZT))
            await s.goto(f"{adresse}/#/vorgaenge/{vorgang}")
            klappe = s.locator("details.punkte-erledigt")

            async def bild(teil: str) -> None:
                await s.locator("[data-abschnitt=offen]").evaluate("(o) => o.scrollIntoView({ block: 'center' })")
                await s.wait_for_timeout(300)
                await s.screenshot(path=str(HIER / f"fertig-{name}-{teil}.png"))

            await klappe.wait_for()
            await bild("zu")
            await klappe.locator("summary").click()
            await bild("auf")
            await klappe.get_by_role("button", name="Wieder öffnen").click()
            await s.locator(f"[data-abschnitt=offen] > ul > li[data-punkt='{punkt}']").wait_for()
            await bild("wieder")
            await s.get_by_role("button", name="Rückgängig").click()
            await klappe.wait_for()
            print(name, "Rückgängig stellt „1 erledigt“ wieder her; Seitenfehler:", fehler)
            await k.close()
        await b.close()
    await runner.cleanup()


if __name__ == "__main__":
    asyncio.run(main())
