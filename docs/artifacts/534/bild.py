"""Gesamtbild entwurf.png aus entwurf.html (hell). Aufruf: .venv/bin/python docs/artifacts/534/bild.py"""
import asyncio
from pathlib import Path

from playwright.async_api import async_playwright

HIER = Path(__file__).resolve().parent


async def main():
    async with async_playwright() as pw:
        b = await pw.chromium.launch()
        s = await b.new_page(viewport={"width": 1340, "height": 900}, color_scheme="light")
        await s.goto((HIER / "entwurf.html").as_uri())
        await s.wait_for_timeout(800)
        await s.screenshot(path=str(HIER / "entwurf.png"), full_page=True)
        await b.close()


asyncio.run(main())
