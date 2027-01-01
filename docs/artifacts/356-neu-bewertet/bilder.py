"""Durchlauf zu #356 mit erfundenen Daten (tests/beispiel.py): LinkedIn und Mail derselben Person, je für sich bewertet und alt; nach dem
Zusammenführen bewertet der Eingangslauf den ganzen Verlauf neu. Claude ist der Ersatz aus den Tests, Konnektor und Datenbank sind echt.

Aufruf: python docs/artifacts/356-neu-bewertet/bilder.py (braucht Playwright mit Chromium); schreibt ablauf.png (hell, 390 breit).
"""
import asyncio
import re
import socket
import sys
import tempfile
from datetime import datetime
from pathlib import Path

HIER = Path(__file__).resolve().parent
sys.path[:0] = [str(HIER.parents[2]), str(HIER.parents[2] / "tests")]

from aiohttp import web  # noqa: E402
from playwright.async_api import async_playwright  # noqa: E402

import beispiel  # noqa: E402
import inbox.speicher as sp  # noqa: E402
from inbox import eingang  # noqa: E402
from inbox.dienst import ANMELDUNG, app_bauen  # noqa: E402
from inbox.einstellungen import Einstellungen  # noqa: E402
from passkey import Passkey  # noqa: E402
from test_eingangslauf import JETZT, JETZT_S, Claude, bewerten, zeit  # noqa: E402
from test_personenverlauf import _faeden, _jonas  # noqa: E402

ALT = "2026-11-20T08:00:00Z"
JONAS: set[int] = set()


def einzeln(speicher, u, satz, zug, schritt):
    """Eine Bewertung, wie sie vor dem Zusammenführen entstand: nur aus dieser Unterhaltung."""
    belege = [n["id"] for n in speicher.nachrichten(u, anzahl=200, fuer_claude=True)["nachrichten"]]
    speicher.bewertung_setzen(u, {"kurzfassung": satz, "einschaetzung": "wartet_auf_dich" if zug == "du" else "zur_kenntnis", "wichtig": False,
                                  "grund": "Nur aus diesem Kanal", "antwort": {"beantwortet": "teilweise", "reaktion": "rueckfrage", "am_zug": zug,
                                                                             "naechster_schritt": schritt}}, belege)


def ganzer_verlauf(claude, eingabe):
    """Was ein gehorsamer Lauf tut: lesen (der Dienst liefert den ganzen Verlauf) und bewerten."""
    text, fehler = claude.werkzeug("bewertung_lesen", {"unterhaltung": eingabe["unterhaltung"]})
    assert not fehler, text
    belege = sorted({int(n) for n in re.findall(r"Nachricht (\d+)", text)})
    text, fehler = claude.werkzeug("bewertung_schreiben", {
        "unterhaltung": eingabe["unterhaltung"], "kurzfassung": "Per E-Mail erledigt: Das Protokoll ist bei Jonas.", "einschaetzung": "zur_kenntnis",
        "wichtig": False, "grund": "Die Frage aus LinkedIn ging per E-Mail weiter", "belege": belege[-20:],
        **({"antwort": {"beantwortet": "ja", "reaktion": "zusage", "am_zug": "niemand", "naechster_schritt": "Nichts mehr zu tun"}}
           if eingabe["unterhaltung"] in JONAS else {})})
    assert not fehler, text


async def main() -> None:
    sp._jetzt = lambda: JETZT_S
    pfad = str(Path(tempfile.mkdtemp()) / "inbox.sqlite")
    s = sp.Speicher(pfad)
    nummern = beispiel.anlegen(s)
    s.db.execute("UPDATE nachrichten SET aufgenommen = ?", (zeit(10),))
    s.bewertung_lauf_vermerken(ALT)
    f, jonas = _faeden(s), _jonas(s, nummern)
    JONAS.update(f.values())
    neu = s.kennung_loesen(jonas, {"art": "linkedin", "wert": beispiel.JONAS_LINKEDIN})["neu"]["id"]
    s.sichere_zusammenfuehren()
    for runde in (False, True):
        for o in s.bewertung_offen(JETZT_S, rundschreiben=runde, anzahl=500):
            bewerten(s, o["unterhaltung"])
    einzeln(s, f["linkedin"], "Jonas wartet auf deine Unterlagen.", "du", "Unterlagen weiterleiten")
    s.db.execute("UPDATE nachrichten SET aufgenommen = ?", (ALT,))
    with socket.socket() as so:
        so.bind(("127.0.0.1", 0))
        port = so.getsockname()[1]
    adresse = f"http://localhost:{port}"
    einst = Einstellungen(daten=pfad, schluessel="x" * 40, adresse=adresse, port=port)
    app = app_bauen(einst, s)
    runner = web.AppRunner(app)
    await runner.setup()
    await web.TCPSite(runner, "127.0.0.1", port).start()
    an = app[ANMELDUNG]
    aufgabe = an.aufgabe_anlegen(an.code_ausstellen()["code"], "Bilder")["aufgabe"]
    sitzung = an.anlegen(Passkey().anlegen(aufgabe, herkunft=adresse, rp_id=an.rp_id))
    zugang, _ = s.zugang_anlegen("schluessel", "Eingangslauf")
    bilder = []
    async with async_playwright() as pw:
        b = await pw.chromium.launch()

        async def bild(titel):
            k = await b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, color_scheme="light", locale="de-DE",
                                    timezone_id="Europe/Berlin", service_workers="block", bypass_csp=True)
            await k.add_cookies([{"name": "__Host-sitzung", "value": sitzung, "domain": "localhost", "path": "/", "secure": True,
                                  "httpOnly": True, "sameSite": "Strict"}])
            p = await k.new_page()
            await p.clock.set_fixed_time(datetime.fromisoformat("2026-12-24T11:00:00+01:00"))
            await p.goto(f"{adresse}/#/unterhaltung/{f['linkedin']}")
            await p.wait_for_timeout(1500)
            bilder.append((titel, await p.screenshot()))
            await k.close()

        await bild("1 · Vorher: nur LinkedIn bewertet")
        s.personen_zusammenfuehren(jonas, neu)
        print("fällig nach dem Zusammenführen:", s.bewertung_offen(JETZT_S, anzahl=500))
        await bild("2 · Zusammengeführt, bisher blieb es so")
        claude = Claude(pfad, ganzer_verlauf, schluessel=zugang)
        e = eingang.durchgang(einst, "k" * 40, "", s, ausfuehren=claude, jetzt=JETZT)
        print("Durchgang:", e, "danach fällig:", s.bewertung_offen(JETZT_S, anzahl=500))
        await bild("3 · Nach dem nächsten Durchgang")
        import base64
        seite = await b.new_page(viewport={"width": 1290, "height": 910})
        await seite.set_content("<body style='margin:20px;display:flex;gap:30px;font:600 17px system-ui;background:#fff'>" + "".join(
            f"<div>{t}<br><img width=390 style='margin-top:10px;border:1px solid #ccc' src='data:image/png;base64,{base64.b64encode(d).decode()}'></div>" for t, d in bilder))
        await seite.wait_for_timeout(300)
        await seite.screenshot(path=str(HIER / "ablauf.png"))
        await b.close()
    await runner.cleanup()


if __name__ == "__main__":
    asyncio.run(main())
