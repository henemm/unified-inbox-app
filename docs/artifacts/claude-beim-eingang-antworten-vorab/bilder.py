import asyncio, sys
from pathlib import Path
from playwright.async_api import async_playwright
HIER = Path(sys.argv[1])
async def main():
    async with async_playwright() as pw:
        b = await pw.chromium.launch()
        s = await b.new_page(viewport={"width": 1400, "height": 900}, color_scheme="light")
        await s.goto((HIER / "entwurf.html").as_uri())
        for el in await s.locator("section.frame").all():
            await el.screenshot(path=str(HIER / f"entwurf-{await el.get_attribute('id')}.png"))
        await b.close()
asyncio.run(main())
