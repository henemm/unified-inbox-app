"""Rendert den Entwurf #566 hell als Bilder (Playwright, Chromium). Aufruf: `.venv/bin/python docs/artifacts/566/aufnehmen.py [dunkel ZIEL]`.

Mit `dunkel ZIEL` entstehen die gleichen Bilder dunkel im Ordner ZIEL (nur zur eigenen Prüfung, nicht für den Betreiber)."""
import asyncio
import pathlib
import sys

from playwright.async_api import async_playwright

HIER = pathlib.Path(__file__).parent.resolve()
SCHEMA = "dark" if sys.argv[1:2] == ["dunkel"] else "light"
ZIEL = pathlib.Path(sys.argv[2]) if SCHEMA == "dark" else HIER

# Name, Variante, Zustand, Breite, ganze Länge
BILDER = [
    ("a-handy", "a", "seite", 390, True), ("b-handy", "b", "seite", 390, True),
    ("a-belege", "a", "belege", 390, False), ("a-original", "a", "original", 390, False), ("a-mehr", "a", "mehr", 390, False),
    ("b-fussnote", "b", "fussnote", 390, False), ("b-punkt", "b", "punkt", 390, False),
    ("a-rechner", "a", "seite", 1280, True), ("b-rechner", "b", "seite", 1280, True), ("a-rechner-belege", "a", "belege", 1280, False),
]


async def main():
    async with async_playwright() as pw:
        b = await pw.chromium.launch()
        for name, v, z, breite, ganz in BILDER:
            s = await b.new_page(viewport={"width": breite, "height": 844 if breite < 768 else 800}, color_scheme=SCHEMA, device_scale_factor=2)
            await s.goto(f"file://{HIER}/schirm.html?v={v}&z={z}")
            await s.wait_for_timeout(200)
            if z == "mehr":
                await s.evaluate("document.querySelector('.claude-fuss').scrollIntoView({block: 'center'})")
            if ganz:  # ganze Länge wie bei „Heute“: am Rechner scrollt die rechte Spalte, am Handy die Seite
                hoch = await s.evaluate("() => Math.max(document.documentElement.scrollHeight, document.querySelector('.detail').scrollHeight)")
                await s.set_viewport_size({"width": breite, "height": min(hoch + 40, 4000)})
                await s.wait_for_timeout(200)
            await s.screenshot(path=str(ZIEL / f"{name}.png"), full_page=ganz)
            await s.close()
        if SCHEMA == "light":
            s = await b.new_page(viewport={"width": 1500, "height": 100}, color_scheme="light", device_scale_factor=1.5)
            await s.goto(f"file://{HIER}/entwurf.html")
            await s.wait_for_timeout(300)
            await s.screenshot(path=str(HIER / "entwurf.png"), full_page=True)
        await b.close()

asyncio.run(main())
