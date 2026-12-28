"""Bilder „Heute“ für den Entwurf #566: die echte Vorgangsseite mit erfundenen Daten, hell, Handy und Rechner.

Aufruf aus dem Repo: `.venv/bin/python docs/artifacts/566/heute.py` (Playwright mit Chromium). Alle Daten sind erfunden (tests/beispiel.py).
"""
import asyncio
import pathlib
import socket
import sys
from datetime import date, timedelta

HIER = pathlib.Path(__file__).parent.resolve()
REPO = HIER.parents[2]
sys.path[:0] = [str(REPO), str(REPO / "tests")]

from aiohttp import web  # noqa: E402
from playwright.async_api import async_playwright  # noqa: E402

import beispiel  # noqa: E402
from inbox.dienst import ANMELDUNG, app_bauen  # noqa: E402
from inbox.einstellungen import Einstellungen  # noqa: E402
from inbox.speicher import Speicher  # noqa: E402
from test_dienst import SCHLUESSEL  # noqa: E402
from test_oberflaeche import SITZUNG, sitzung_direkt  # noqa: E402

AKTE = ("## Stand\nDer Dachausbau im Lindenhof ist beauftragt. Jonas Albrecht liefert das Holz am **Do. 7.1.**, "
        "die Statik ist freigegeben. Offen ist nur noch die Farbe der Dachfenster.\n"
        "Am Zug: **Du:** Farbe der Dachfenster bis Mittwoch nennen.\n"
        "Nächster Schritt: Muster bei Albrecht Holzbau ansehen.")

AUSZUEGE = ["Jonas Albrecht bestätigt den Auftrag für den Dachstuhl.", "Jonas fragt nach der Farbe der Dachfenster.",
            "Du sagst die Farbe bis Mittwoch zu.", "Offen, wer das Gerüst abbaut.", "Die Statik ist freigegeben.",
            "Das Holz kommt am Do. 7.1.", "Angebot über den Dachausbau angenommen.", "Termin für die Besichtigung steht.",
            "Muster der Dachfenster liegen bei Albrecht Holzbau.", "Rechnung für die Anzahlung ist da."]


def daten(speicher):
    tag = date.today() - timedelta(days=27)
    beispiel.anlegen(speicher, (tag - timedelta(days=tag.weekday())).isoformat())
    alle = []
    for u in speicher.unterhaltungen(anzahl=200, fuer_claude=True)["unterhaltungen"]:
        alle += [m["id"] for m in speicher.nachrichten(u["id"], anzahl=200, fuer_claude=True)["nachrichten"]]
        if len(alle) >= 12:
            break
    v = speicher.vorgang_anlegen("Dachausbau Lindenhof", alle[:12])["id"]
    for i, n in enumerate(alle[:10]):  # Claudes Auszug je Nachricht: daraus wird die Zeitleiste und die Belegzeile
        speicher.extrakt_setzen(n, AUSZUEGE[i], vorgang=v)
    for i in range(1, 7):  # sieben Fassungen wie im Bild des Betreibers
        speicher.akte_schreiben("vorgang", v, AKTE + f"\nStand {i}.", alle[:i + 3])
    speicher.akte_schreiben("vorgang", v, AKTE, alle[:10])
    speicher.punkt_schreiben(v, "vereinbart", "Albrecht Holzbau liefert das Holz für den Dachstuhl.", [alle[0]], frist=(date.today() + timedelta(days=3)).isoformat())
    p = speicher.punkt_schreiben(v, "vereinbart", "Du schickst die Farbe der Dachfenster.", [alle[1]], frist=(date.today() + timedelta(days=2)).isoformat())["punkt"]
    speicher.punkt_schreiben(v, "vereinbart", "Du schickst die Farbe der Dachfenster per Mail.", [alle[1], alle[2]], punkt=p,
                             frist=(date.today() + timedelta(days=2)).isoformat())
    speicher.punkt_schreiben(v, "offen", "Wer das Gerüst nach dem Dach abbaut.", [alle[3]])
    speicher.vorgang_zustand_setzen(v, "du", [alle[1]], "Jonas wartet auf die Farbe der Dachfenster.")
    return v


async def main():
    speicher = Speicher(":memory:")
    v = daten(speicher)
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    adresse = f"http://localhost:{port}"
    app = app_bauen(Einstellungen(daten=":memory:", schluessel=SCHLUESSEL, adresse=adresse), speicher)
    runner = web.AppRunner(app)
    await runner.setup()
    await web.TCPSite(runner, "127.0.0.1", port).start()
    async with async_playwright() as pw:
        b = await pw.chromium.launch()
        for name, breite, hoehe in (("heute-handy", 390, 844), ("heute-rechner", 1280, 800)):
            k = await b.new_context(viewport={"width": breite, "height": hoehe}, color_scheme="light", locale="de-DE", device_scale_factor=2)
            await k.add_cookies([{"name": SITZUNG, "value": sitzung_direkt(adresse, app[ANMELDUNG]), "domain": "localhost", "path": "/",
                                  "secure": True, "httpOnly": True, "sameSite": "Strict"}])
            s = await k.new_page()
            await s.goto(f"{adresse}/#/vorgaenge/{v}")
            await s.locator('[data-abschnitt="zeitleiste"]').wait_for()
            await s.wait_for_timeout(600)
            # ganze Akte als ein Bild: am Rechner scrollt die rechte Spalte, am Handy die Seite
            hoch = await s.evaluate("() => Math.max(document.documentElement.scrollHeight, document.querySelector('.detail').scrollHeight)")
            await s.set_viewport_size({"width": breite, "height": min(hoch + 40, 4000)})
            await s.wait_for_timeout(300)
            await s.screenshot(path=str(HIER / f"{name}.png"), full_page=True)
            await k.close()
        await b.close()
    await runner.cleanup()

asyncio.run(main())
