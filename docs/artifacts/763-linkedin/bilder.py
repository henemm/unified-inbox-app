"""Bilder für #763: LinkedIn heute und zwei Möglichkeiten, in der echten App mit erfundenen Daten.

Aufruf: python docs/artifacts/763-linkedin/bilder.py (braucht die Abhängigkeiten der App und Playwright mit Chromium).
Die App läuft unverändert. „Heute“ sind echte Bildschirme; die Entwürfe setzt ein Skript aus den Klassen der echten Seite zusammen.
A: LinkedIn-Kontakte in der Suche finden und ansehen. B: offene LinkedIn-Anfragen als Liste in Contacts.
Alle Namen, Tage und Notizen sind erfunden.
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
from inbox.speicher import Speicher  # noqa: E402
from passkey import Passkey  # noqa: E402

HANDY = {"width": 390, "height": 844}
JETZT = "2026-12-14T10:20:00+01:00"
WORT = "Seidel"

HILFE = """
const m = (tag, k, ...t) => { const x = document.createElement(tag); if (k) x.className = k; x.append(...t); return x; };
const knopf = (text, k = 'knopf') => { const x = m('button', k, text); x.type = 'button'; return x; };
const verweis = (k, ...t) => { const x = m('a', k, ...t); x.href = '#/'; return x; };
const zeile = (name, ...unter) => m('li', '', verweis('', m('b', '', name), ...unter.map((u) => m('small', 'nebenzeile', u))));
const seite = (k, zurueck, titel, ...teile) => {
  const haupt = document.querySelector('main');
  haupt.className = k;
  haupt.replaceChildren(verweis('zurueck', '‹ ' + zurueck), m('h1', '', titel), ...teile);
};
"""

STIL = """
body { font-family: -apple-system, "Liberation Sans", sans-serif; }
a.zurueck { display: inline-block; min-height: 44px; line-height: 44px; color: var(--ac); font-weight: 600; text-decoration: none; }
ul.personenliste small.nebenzeile { display: block; font-size: 14px; color: var(--mu); }
"""

A_SUCHE = """
document.querySelector('.suche-seite .summe').textContent = '2 LinkedIn-Kontakte';
const platz = document.querySelector('.suche-seite .summe').parentElement;
[...platz.children].slice(3).forEach((x) => x.remove());
const h = m('h2', 'abschnitt', 'LinkedIn-Kontakte ', m('small', '', '· 2'));
platz.append(m('section', '', h, m('ul', 'personenliste',
  zeile('Hannes Seidel', 'Verbunden seit März 2019', 'Noch keine Nachricht in deiner Inbox'),
  zeile('Petra Seidel', 'Verbunden seit Juni 2023 · Anfrage kam von dir', 'Noch keine Nachricht in deiner Inbox'))));
"""

A_KONTAKT = """
seite('personen-seite', 'Suche', 'Hannes Seidel',
  m('div', 'karte wer-treffer', m('p', 'klein', m('span', 'marke', 'LinkedIn-Kontakt')),
    m('p', '', 'Verbunden seit März 2019'), m('p', 'klein', 'Noch keine Nachricht in deiner Inbox'),
    m('div', 'knoepfe', knopf('Auf LinkedIn ansehen ↗'), knopf('In Contacts aufnehmen', 'knopf haupt'))),
  m('section', '', m('h2', '', 'Wer ist das?'), m('p', 'leise', 'Noch nichts nachgeschlagen.'),
    m('p', '', 'Gesucht wird nach: ', m('b', '', 'Hannes Seidel')), m('p', 'klein', 'Es geht nur der Name hinaus.'),
    m('div', 'knoepfe', knopf('Nachschlagen', 'knopf haupt'), knopf('Suchwörter ändern'))));
"""

B_CONTACTS = """
const z = verweis('zuordnungen-zeile', m('span', 'text', m('b', '', 'Offene LinkedIn-Anfragen'), m('small', '', '4 noch nicht verbunden, 2 mit Notiz')),
  m('b', 'zahl', '4'), m('span', 'pfeil', '›'));
document.querySelector('.zuordnungen-zeile').after(z);
"""

B_LISTE = """
const anfrage = (name, tag, notiz) => m('div', 'karte', m('p', '', m('b', '', name)), m('p', 'klein', 'Anfrage vom ' + tag),
  ...(notiz ? [m('p', '', '„' + notiz + '“')] : []), m('div', 'knoepfe', knopf('Auf LinkedIn ansehen ↗'), knopf('Erledigt')));
seite('personen-seite', 'Contacts', 'Offene LinkedIn-Anfragen',
  m('p', 'leise-satz', 'Noch nicht verbunden. Annehmen oder ablehnen geht nur in LinkedIn.'),
  anfrage('Mara Thiel', '9. Dezember', 'Wir saßen beim Gründerabend am selben Tisch. Ich würde gern wegen des Förderantrags sprechen.'),
  anfrage('Niklas Born', '2. Dezember', 'Danke für deinen Vortrag, ich hätte eine Frage dazu.'),
  anfrage('Lena Falk', '27. November', ''), anfrage('Tom Reuter', '14. November', ''));
"""


async def main() -> None:
    speicher = Speicher(":memory:")
    beispiel.anlegen(speicher)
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

        async def bild(name: str, pfad: str, bau: str = "", wort: str = "") -> None:
            k = await b.new_context(viewport=HANDY, device_scale_factor=2, color_scheme="light", locale="de-DE", timezone_id="Europe/Berlin",
                                    service_workers="block", bypass_csp=True)
            await k.add_cookies([{"name": "__Host-sitzung", "value": sitzung, "domain": "localhost", "path": "/", "secure": True,
                                  "httpOnly": True, "sameSite": "Strict"}])
            s = await k.new_page()
            await s.clock.install(time=datetime.fromisoformat(JETZT))
            await s.goto(adresse + pfad)
            await s.wait_for_timeout(1500)
            if wort:
                await s.fill("#suchwort", wort)
                await s.wait_for_timeout(1200)
            await s.add_style_tag(content=STIL)
            if bau:
                await s.evaluate("() => {" + HILFE + bau + "}")
            await s.wait_for_timeout(300)
            await s.screenshot(path=str(HIER / f"{name}.png"))
            await k.close()

        await bild("heute-suche", "/#/suche", wort=WORT)
        await bild("a-suche", "/#/suche", A_SUCHE, wort=WORT)
        await bild("a-kontakt", "/#/suche", A_KONTAKT)
        await bild("heute-contacts", "/#/personen")
        await bild("b-contacts", "/#/personen", B_CONTACTS)
        await bild("b-liste", "/#/personen", B_LISTE)
        await b.close()
    await runner.cleanup()


if __name__ == "__main__":
    asyncio.run(main())
