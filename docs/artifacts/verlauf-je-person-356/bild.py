"""Gesamtbild entwurf-voll.png aus entwurf.html (hell). Aufruf: .venv/bin/python docs/artifacts/verlauf-je-person-356/bild.py"""
import asyncio
from pathlib import Path

from playwright.async_api import async_playwright

HIER = Path(__file__).resolve().parent


async def main():
    async with async_playwright() as pw:
        b = await pw.chromium.launch()
        s = await b.new_page(viewport={"width": 1560, "height": 900}, color_scheme="light")
        await s.goto((HIER / "entwurf.html").as_uri())
        await s.wait_for_timeout(800)
        await s.screenshot(path=str(HIER / "entwurf-voll.png"), full_page=True)
        await b.close()


asyncio.run(main())
