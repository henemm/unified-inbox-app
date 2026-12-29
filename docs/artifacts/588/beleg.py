"""Beleg für #588: die Karte „Dieselbe Person?“ nach der Behebung, in der echten App mit erfundenen Daten.

Aufruf: python docs/artifacts/588/beleg.py (braucht die Abhängigkeiten der App und Playwright mit Chromium).
Gleiche Daten wie im Bildschirmfoto zu #415: gleicher Name auf beiden Seiten, zwei Mails derselben Unterhaltung am selben Tag.
Erst versucht Claude eine Begründung mit Nachrichtennummern (der Dienst lehnt ab), dann ohne. Alle Daten sind erfunden (`.example`).
"""
import asyncio
import socket
import sys
from datetime import datetime
from pathlib import Path

HIER = Path(__file__).resolve().parent
WURZEL = HIER.parents[2]
sys.path.insert(0, str(WURZEL))
sys.path.insert(0, str(WURZEL / "tests"))

from aiohttp import web  # noqa: E402
from playwright.async_api import async_playwright  # noqa: E402

import beispiel  # noqa: E402
from inbox.dienst import ANMELDUNG, app_bauen  # noqa: E402
from inbox.einstellungen import Einstellungen  # noqa: E402
from inbox.speicher import Fehler, Speicher  # noqa: E402
from passkey import Passkey  # noqa: E402

HANDY = {"width": 390, "height": 844}
JETZT = "2026-12-28T10:20:00+01:00"
PERSOENLICH, SUPPORT, PORTAL = "niko@berger-design.example", "support@berger-design.example", "berger-design@hilfe-portal.example"

def anlegen() -> tuple[Speicher, int, int]:
    """Der Beispielmonat und dazu Niko Berger: eine persönliche Adresse, eine Sammeladresse und eine Helpdesk-Adresse der Firma.
    Sammel- und Helpdesk-Adresse sind schon eine Person; mit der persönlichen Adresse bilden sie einen offenen Vorschlag,
    zu dem Claude unsicher ist. Antwort: (Speicher, Vorschlag, Nummer der bleibenden Person)."""
    s = Speicher(":memory:")
    beispiel.anlegen(s)
    konto = s.db.execute("SELECT id FROM konten WHERE kanal = 'mail' ORDER BY id").fetchone()[0]
    ich = {"art": "mail", "wert": beispiel.ICH_ARBEIT, "name": beispiel.ICH}
    nummer = iter(range(1, 100))

    def mail(von, text, faden, zeit, betreff, ausgehend=False):
        andere = {"art": "mail", "wert": von, "name": "Niko Berger"}
        return s.rohnachricht_aufnehmen(konto, {
            "kennung": f"<niko-{next(nummer)}@berger-design.example>", "unterhaltung": {"kennung": faden, "titel": betreff, "art": "direkt"},
            "zeit": zeit, "von": ich if ausgehend else andere, "an": [andere if ausgehend else ich], "betreff": betreff, "text": text})["nachricht"]

    a = mail(PERSOENLICH, "Hallo Robin, anbei die drei Entwürfe für das Logo.\n\nNiko", "niko-logo", "2026-12-10T09:12:00+01:00", "Logo-Entwürfe")
    b1 = mail(SUPPORT, "Ihre Anfrage ist eingegangen. Wir melden uns.", "niko-anfrage", "2026-12-12T08:30:00+01:00", "Ihre Anfrage")
    b2 = mail(SUPPORT, "Weitergeleitet: Logo-Entwürfe", "niko-anfrage", "2026-12-12T08:41:00+01:00", "Ihre Anfrage", ausgehend=True)
    mail(PORTAL, "Neue Antwort zu Ihrer Anfrage.", "niko-portal", "2026-12-14T15:02:00+01:00", "Neue Antwort")
    sammel = s.db.execute("SELECT person_id FROM kennungen WHERE wert = ?", (SUPPORT,)).fetchone()[0]
    s.kennung_zuordnen(sammel, {"art": "mail", "wert": PORTAL})
    (v,) = [v for v in s.vorschlaege(fuer_claude=True) if v["personen"][0]["name"] == "Niko Berger"]
    try:
        s.vorschlag_beurteilen(v["id"], "zweifel", f"In {b2} und {a} geht es um dieselben Logo-Entwürfe, aber support@ ist eine Sammeladresse.", [a, b1, b2])
        raise SystemExit("Begründung mit Nachrichtennummern wurde angenommen")
    except Fehler as f:
        print("abgelehnt:", f)
    s.vorschlag_beurteilen(v["id"], "zweifel", "Beide Mails drehen sich um dieselben Logo-Entwürfe, aber support@ ist eine Sammeladresse.", [a, b1, b2])
    bleibt = s.db.execute("SELECT person_id FROM kennungen WHERE wert = ?", (PERSOENLICH,)).fetchone()[0]
    return s, v["id"], bleibt



async def main() -> None:
    speicher, _, _ = anlegen()
    with socket.socket() as so:
        so.bind(("127.0.0.1", 0))
        port = so.getsockname()[1]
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

        async def bild(name: str, weg: str, ausschnitt: str = "") -> None:
            k = await b.new_context(viewport=HANDY, device_scale_factor=2, color_scheme="light", locale="de-DE", timezone_id="Europe/Berlin",
                                    service_workers="block", bypass_csp=True)
            await k.add_cookies([{"name": "__Host-sitzung", "value": sitzung, "domain": "localhost", "path": "/", "secure": True,
                                  "httpOnly": True, "sameSite": "Strict"}])
            s = await k.new_page()
            await s.clock.set_fixed_time(datetime.fromisoformat(JETZT))
            await s.goto(adresse + weg)
            await s.wait_for_timeout(1500)
            await s.wait_for_timeout(200)
            if ausschnitt:
                await s.locator(ausschnitt).first.screenshot(path=str(HIER / f"{name}.png"))
            await k.close()

        await bild("karte-behoben", "/#/personen", ausschnitt=".vorschlaege")
        await b.close()
    await runner.cleanup()


if __name__ == "__main__":
    asyncio.run(main())
