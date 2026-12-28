"""Rendert die Ansichten des Entwurfs hell als Bilder (Playwright, Chromium)."""
import asyncio
import pathlib
from playwright.async_api import async_playwright

HIER = pathlib.Path(__file__).parent.resolve()


async def main():
    async with async_playwright() as pw:
        b = await pw.chromium.launch()
        for name, breite, hoehe, ganz in [("a", 390, 844, True), ("b", 390, 844, True), ("b", 390, 844, False)] + [
                (n, 390, 844, False) for n in ("a", "quellen", "gruppen", "antworten", "mitteilungen", "zugaenge", "protokoll", "geraete", "neu")] + [("rechner", 1280, 800, False)]:
            s = await b.new_page(viewport={"width": breite, "height": hoehe}, color_scheme="light", device_scale_factor=2)
            await s.goto(f"file://{HIER}/schirm.html?s={name}")
            print(name, await s.evaluate("document.documentElement.scrollHeight"))
            if ganz:
                await s.evaluate("document.querySelector('nav').style.display='none'")
            await s.screenshot(path=f"{HIER}/{name}{'-ganz' if ganz else ''}.png", full_page=ganz)
            await s.close()
        for name in ("entwurf", "unterseiten", "rechner-vergleich"):
            if not (HIER / f"{name}.html").exists():
                continue
            s = await b.new_page(viewport={"width": 1320, "height": 100}, color_scheme="light", device_scale_factor=2)
            await s.goto(f"file://{HIER}/{name}.html")
            await s.screenshot(path=f"{HIER}/{name}.png", full_page=True)
        await b.close()

asyncio.run(main())
