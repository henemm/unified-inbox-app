"""Helles Bild des Hinweises nach „Aus Inbox entfernen“ (#717) aus dem erfundenen Beispielmonat: Datei nach `tests/` kopieren
und mit `BILD_ORDNER=<Ziel> python -m pytest tests/<Datei>` aufrufen."""
import os

from inbox import texte
from test_oberflaeche import HANDY, dienst, seite  # noqa: F401 – dienst ist eine Fixture
from test_oberflaeche_eingang import eingang, monat, name  # noqa: F401 – monat ist eine Fixture
from test_oberflaeche_filter import HINWEIS, filterbar, taste_n


async def test_bild(dienst, monat):
    speicher, _ = monat
    u = filterbar(speicher)
    async with seite(dienst, "webkit", HANDY, angemeldet=True, pfad="/#/eingang", ansicht="neueste") as s:
        await eingang(s)
        await taste_n(s, u)
        await s.locator(HINWEIS).get_by_text(texte.text("de", "web.handgriff.hinweis_filter", name=name(u))).wait_for()
        await s.wait_for_timeout(600)
        await s.screenshot(path=os.path.join(os.environ.get("BILD_ORDNER", "."), "hinweis-handy.png"))
