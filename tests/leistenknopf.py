"""Knopf der Handgriff-Leiste für die Tests: liegt er hinter ⋯ (Design Schritt 5, #527), öffnet das Klicken das Menü."""

import re


class leistenknopf:
    """Knopf der Handgriff-Leiste; liegt er hinter ⋯ (Design Schritt 5, #527), öffnet das Klicken das Menü."""

    def __init__(self, detail, name):
        self.ort = detail.locator("button").filter(has_text=re.compile(f"^{re.escape(name)}$"))

    async def count(self):
        return await self.ort.count()

    async def wait_for(self):
        await self.ort.first.wait_for(state="attached")

    async def click(self):
        for _ in range(20):  # das Menü wird nach jedem Handgriff neu gezeichnet und ist dann wieder zu
            knopf = self.ort.first
            await knopf.wait_for(state="attached")
            if await knopf.is_visible():
                try:
                    return await knopf.click(timeout=500)
                except Exception:  # noqa: BLE001 – neu gezeichnet, nochmal
                    continue
            menue = knopf.locator("xpath=ancestor::details[contains(@class,'mehr')]")
            if await menue.count():
                await menue.locator("summary").click()
            await knopf.page.wait_for_timeout(50)
        await self.ort.first.click()

    async def focus(self):
        await self.ort.first.wait_for(state="attached")
        if not await self.ort.first.is_visible():
            await self.ort.first.locator("xpath=ancestor::details[contains(@class,'mehr')]").locator("summary").click()
        await self.ort.first.focus()


async def knopf_texte(bereich) -> list[str]:
    """Texte aller Knöpfe der Leiste, auch der hinter ⋯, in der Reihenfolge des Dokuments."""
    return await bereich.locator("button").evaluate_all("els => els.map(e => e.textContent.trim())")
