"""Rendert die Ansichten des Entwurfs #523 hell als Bilder (Playwright, Chromium)."""
import asyncio
import pathlib

from playwright.async_api import async_playwright

HIER = pathlib.Path(__file__).parent.resolve()
ANSICHTEN = ("angebot", "frage", "sperr-a", "sperr-b", "einst-a", "einst-b")


async def main():
    async with async_playwright() as pw:
        b = await pw.chromium.launch()
        for name in ANSICHTEN:
            s = await b.new_page(viewport={"width": 390, "height": 844}, color_scheme="light", device_scale_factor=2)
            await s.goto(f"file://{HIER}/schirm.html?s={name}")
            ganz = name.startswith("einst")  # Einstellungen ganz zeigen, ohne die Leiste, die sonst den letzten Satz verdeckt
            if ganz:
                await s.evaluate("document.querySelector('nav').style.display='none'")
            await s.screenshot(path=f"{HIER}/{name}.png", full_page=ganz)
            await s.close()
        s = await b.new_page(viewport={"width": 1320, "height": 100}, color_scheme="light", device_scale_factor=2)
        await s.goto(f"file://{HIER}/entwurf.html")
        await s.screenshot(path=f"{HIER}/entwurf.png", full_page=True)
        await b.close()

asyncio.run(main())
