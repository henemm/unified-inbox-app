"""Setzt die Bilder von bilder.py nebeneinander (Heute neben Entwurf), als Bild und als Seite."""
import asyncio
from pathlib import Path

from playwright.async_api import async_playwright

HIER = Path(__file__).resolve().parent
BLAETTER = {
    "vergleich-1": [("Heute", "heute"), ("Entwurf: ein ruhiger Tag, drei Anlässe", "a1-drei-zeilen"), ("Entwurf: nur ein Anlass", "c-eine-zeile"),
                    ("Ohne Anlass gibt es keine Karte", "d-ohne-anlass")],
    "vergleich-2": [("Heute", "heute"), ("A (Empfehlung): voller Tag, drei Zeilen und „weitere“", "a2-voll-zu"), ("A aufgeklappt", "a3-voll-offen"),
                    ("B: Zahl im Kopf führt zur Liste", "b-voll-kopf")],
}


async def main() -> None:
    async with async_playwright() as pw:
        b = await pw.chromium.launch()
        for name, bilder in BLAETTER.items():
            teile = "".join(f'<figure><figcaption>{t}</figcaption><div><img src="{f}.png"></div></figure>' for t, f in bilder)
            html = ("<style>body{margin:0;padding:24px;background:#fff;font:600 20px -apple-system,sans-serif;display:flex;gap:24px}"
                    "figure{margin:0;width:390px}figcaption{height:56px}div{height:520px;overflow:hidden;border:1px solid #ddd}img{width:390px}</style>" + teile)
            (HIER / f"{name}.html").write_text(html)
            s = await b.new_page(viewport={"width": 24 + 414 * len(bilder), "height": 640}, device_scale_factor=2)
            await s.goto(f"file://{HIER}/{name}.html")
            await s.wait_for_timeout(300)
            await s.screenshot(path=str(HIER / f"{name}.png"))
        await b.close()


asyncio.run(main())
