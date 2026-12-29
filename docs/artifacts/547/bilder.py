"""Entwurfsbilder für #547 (dieselbe Person bzw. derselbe Vorgang je Dienst in eigener Zeile), hell, 390 und 1280 breit.

Aufruf: python docs/artifacts/547/bilder.py (braucht die Abhängigkeiten der App und Playwright mit Chromium).
„Heute“ ist die echte App mit dem erfundenen Beispielmonat (tests/beispiel.py), Uhr fest auf Donnerstag, 12.11.2026, 10:00.
Die Varianten sind dieselbe App; was es noch nicht gibt, setzt ein Skript mit den Klassen und Farben der App in die Seite.
Alle Personen, Firmen und Nachrichten sind erfunden.
"""
import asyncio
import socket
import sys
from datetime import datetime
from pathlib import Path

HIER = Path(__file__).resolve().parent
WURZEL = HIER.parents[2]
sys.path[:0] = [str(WURZEL), str(WURZEL / "tests")]

from aiohttp import web  # noqa: E402
from playwright.async_api import async_playwright  # noqa: E402

import beispiel  # noqa: E402
from inbox.dienst import ANMELDUNG, app_bauen  # noqa: E402
from inbox.einstellungen import Einstellungen  # noqa: E402
from inbox.speicher import Speicher  # noqa: E402
from passkey import Passkey  # noqa: E402

TAG = "2026-11-12"
GROESSEN = {"390": {"width": 390, "height": 844}, "1280": {"width": 1280, "height": 800}}

HILFE = (HIER / "eingriffe.js").read_text(encoding="utf-8")
# Name → (zusammenführen?, Vorgang anlegen?, Eingriff in die Seite)
BILDER = {
    "heute": (False, False, ""),
    "a-frage": (False, False, "await personA();"),
    "a-danach": (True, False, ""),
    "b-hinweis": (False, False, "hinweisB();"),
    "c-vorgang": (False, True, "vorgangC();"),
}


MONAT = beispiel.daten()
MONAT["nachrichten"] = [(k, r) for k, r in MONAT["nachrichten"] if r["zeit"] < TAG]  # der Monat bis zum Tag im Bild
beispiel.daten = lambda erster_tag="": MONAT


def bestand(speicher: Speicher, zusammen: bool, vorgang: bool) -> None:
    beispiel.anlegen(speicher)
    if zusammen:
        speicher.vorschlag_entscheiden(speicher.vorschlaege()[0]["id"], True)
    if vorgang:
        ids = [z["id"] for z in speicher.db.execute(
            "SELECT n.id FROM nachrichten n JOIN unterhaltungen u ON u.id = n.unterhaltung_id WHERE u.titel IN"
            " ('Leitungsführung Lindenhof', 'Einladung: Baubesprechung Lindenhof') OR u.quelle_kennung = 'wa-chat-mehmet'")]
        speicher.vorgang_anlegen("Umbau Lindenhof", ids)


async def bild(name: str, zusammen: bool, vorgang: bool, eingriff: str) -> None:
    speicher = Speicher(":memory:")
    bestand(speicher, zusammen, vorgang)
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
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
        for breite, groesse in GROESSEN.items():
            k = await b.new_context(viewport=groesse, device_scale_factor=2, color_scheme="light", locale="de-DE",
                                    timezone_id="Europe/Berlin", service_workers="block", bypass_csp=True)
            await k.add_cookies([{"name": "__Host-sitzung", "value": sitzung, "domain": "localhost", "path": "/", "secure": True,
                                  "httpOnly": True, "sameSite": "Strict"}])
            s = await k.new_page()
            await s.clock.set_fixed_time(datetime.fromisoformat(f"{TAG}T10:00:00+01:00"))
            await s.goto(adresse + "/#/eingang")
            await s.locator("li[data-unterhaltung]").first.wait_for()
            await s.wait_for_timeout(700)
            if eingriff:
                await s.evaluate("(async () => {" + HILFE + "\n" + eingriff + "})()")
                await s.wait_for_timeout(300)
            await s.screenshot(path=str(HIER / f"{name}-{breite}.png"))
            await k.close()
        await b.close()
    await runner.cleanup()


async def main() -> None:
    import inbox.speicher as sp
    sp._jetzt = lambda: f"{TAG}T09:00:00Z"
    nur = sys.argv[1:] or list(BILDER)
    for name in nur:
        await bild(name, *BILDER[name])


if __name__ == "__main__":
    asyncio.run(main())
