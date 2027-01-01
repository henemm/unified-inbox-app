"""Durchlauf zu #774 mit erfundenen Daten (tests/beispiel.py): Ein privater Signal-Chat steht als ausgewählte, gefüllte Gruppe „Mia & Mia“
da. Der nächste Abruf (echter Abrufer gegen einen nachgestellten Beeper, ohne neue Nachricht) macht ihn direkt; danach bewertet ihn der
Eingangslauf neu. Claude ist der Ersatz aus den Tests.

Aufruf: python docs/artifacts/774-signal-direkt/bilder.py (braucht Playwright mit Chromium); schreibt ablauf.png (hell, 390 breit).
"""
import asyncio
import base64
import re
import socket
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

HIER = Path(__file__).resolve().parent
sys.path[:0] = [str(HIER.parents[2]), str(HIER.parents[2] / "tests")]

from aiohttp import web  # noqa: E402
from playwright.async_api import async_playwright  # noqa: E402

import beispiel  # noqa: E402
import inbox.speicher as sp  # noqa: E402
from inbox import abruf_beeper, abruf_mail, eingang  # noqa: E402
from inbox.dienst import ANMELDUNG, app_bauen  # noqa: E402
from inbox.einstellungen import Einstellungen  # noqa: E402
from passkey import Passkey  # noqa: E402
from test_abruf_beeper import ICH, KONTO_SIG, ZUGANG, Ersatz, chat, person  # noqa: E402
from test_eingangslauf import JETZT, JETZT_S, Claude, zeit  # noqa: E402

MIA = [person(f"@mia{i}:beeper.local", "Mia Sommer", f"+491510000001{i}") for i in (1, 2)]
CHAT = "!mia:beeper.local"
TEXTE = [(MIA[0], "Kommst du am Samstag zum Gartenfest?"), (ICH, "Ja, gern. Soll ich etwas mitbringen?"), (MIA[0], "Einen Salat, wenn du magst.")]


def bewerten(claude, eingabe):
    text, fehler = claude.werkzeug("bewertung_lesen", {"unterhaltung": eingabe["unterhaltung"]})
    assert not fehler, text
    belege = sorted({int(n) for n in re.findall(r"Nachricht (\d+)", text)})
    text, fehler = claude.werkzeug("bewertung_schreiben", {
        "unterhaltung": eingabe["unterhaltung"], "kurzfassung": "Mia wünscht sich für Samstag einen Salat von dir.", "einschaetzung": "zur_kenntnis",
        "wichtig": False, "grund": "Mia hat auf deine Frage geantwortet", "belege": belege[-20:],
        "antwort": {"beantwortet": "ja", "reaktion": "zusage", "am_zug": "niemand", "naechster_schritt": "Salat mitbringen"}})
    assert not fehler, text


async def main() -> None:
    sp._jetzt = lambda: JETZT_S
    pfad = str(Path(tempfile.mkdtemp()) / "inbox.sqlite")
    s = sp.Speicher(pfad)
    beispiel.anlegen(s)
    konto = abruf_beeper.konto_einrichten(s, "signal")
    u = s.gruppe_melden(konto, {"kennung": CHAT, "titel": "Mia & Mia"})["id"]
    s.gruppe_waehlen(u, True)
    for i, (von, text) in enumerate(TEXTE):
        s.rohnachricht_aufnehmen(konto, {"kennung": f"s{i}", "unterhaltung": {"kennung": CHAT, "art": "gruppe"}, "zeit": zeit(10 - i), "text": text,
                                         "richtung": "ausgehend" if von is ICH else "eingehend", "von": None if von is ICH else abruf_beeper._kennung(von, "signal")})
    s.db.execute("UPDATE nachrichten SET aufgenommen = ?", (zeit(10),))
    s.sichere_zusammenfuehren()
    for runde in (False, True):
        for o in s.bewertung_offen(JETZT_S, rundschreiben=runde, anzahl=500):
            n = [n["id"] for n in s.nachrichten(o["unterhaltung"], anzahl=50, fuer_claude=True)["nachrichten"]]
            s.bewertung_setzen(o["unterhaltung"], {"kurzfassung": "In der Gruppe „Mia & Mia“ geht es um ein Gartenfest." if o["unterhaltung"] == u else "Nichts Neues.",
                                                   "einschaetzung": "zur_kenntnis", "wichtig": False, "grund": "Gruppe"}, n)
    beeper = Ersatz()
    beeper.chats = [chat(CHAT, "Mia & Mia", "group", MIA, zeit(8), KONTO_SIG, "Signal")]
    beeper.nachrichten = {}
    abruf_beeper.ADRESSE = beeper.adresse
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

    def stand():
        k = s.unterhaltung(u)
        return {x: k[x] for x in ("art", "titel", "anzahl")} | {"person": k["gegenueber"]["person"]["name"], "bewertung": (k["bewertung"] or {}).get("kurzfassung")}

    async with async_playwright() as pw:
        b = await pw.chromium.launch()

        async def bild(titel, weg):
            k = await b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, color_scheme="light", locale="de-DE",
                                    timezone_id="Europe/Berlin", service_workers="block", bypass_csp=True)
            await k.add_cookies([{"name": "__Host-sitzung", "value": sitzung, "domain": "localhost", "path": "/", "secure": True,
                                  "httpOnly": True, "sameSite": "Strict"}])
            p = await k.new_page()
            await p.clock.set_fixed_time(datetime.fromisoformat("2026-12-24T11:00:00+01:00"))
            await p.goto(f"{adresse}/#/{weg}")
            await p.wait_for_timeout(1500)
            if weg == "eingang":
                await p.get_by_text("Mia", exact=False).first.scroll_into_view_if_needed()
            bilder.append((titel, await p.screenshot()))
            await k.close()

        print("vorher:", stand())
        await bild("1 · Vorher: Gruppe „Mia & Mia“", f"unterhaltung/{u}")
        jetzt = JETZT if isinstance(JETZT, datetime) else datetime.now(timezone.utc)
        assert await abruf_mail.lauf(s, konto, abruf_beeper.Zugang(ZUGANG, "signal"), abruf=abruf_beeper.abrufen, jetzt=jetzt) == ""
        print("nach dem Abruf:", stand(), "fällig:", s.bewertung_offen(JETZT_S, anzahl=500))
        e = eingang.durchgang(einst, "k" * 40, "", s, ausfuehren=Claude(pfad, bewerten, schluessel=zugang), jetzt=JETZT)
        print("Durchgang:", e, "danach:", stand(), "fällig:", s.bewertung_offen(JETZT_S, anzahl=500))
        await bild("2 · Nach Abruf und neuer Einschätzung", f"unterhaltung/{u}")
        await bild("3 · In der Inbox", "eingang")
        seite = await b.new_page(viewport={"width": 1290, "height": 910})
        await seite.set_content("<body style='margin:20px;display:flex;gap:30px;font:600 17px system-ui;background:#fff'>" + "".join(
            f"<div>{t}<br><img width=390 style='margin-top:10px;border:1px solid #ccc' src='data:image/png;base64,{base64.b64encode(d).decode()}'></div>" for t, d in bilder))
        await seite.wait_for_timeout(300)
        await seite.screenshot(path=str(HIER / "ablauf.png"))
        await b.close()
    await runner.cleanup()
    beeper.stoppen()


if __name__ == "__main__":
    asyncio.run(main())
