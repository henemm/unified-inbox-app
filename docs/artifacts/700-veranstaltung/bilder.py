"""Bilder für #700: „Kennst du sie von dort?“ je Veranstaltung, heute und in zwei Entwürfen (Regel b vom 29.12.2026:
nur Kontakte, deren Anfrage erst nach der Veranstaltung kam), in der echten App mit erfundenen Daten.

Aufruf: python docs/artifacts/700-veranstaltung/bilder.py (braucht die Abhängigkeiten der App und Playwright mit Chromium).
Die App läuft unverändert. „Heute“ ist ein echter Bildschirm; die Entwürfe setzt ein Skript aus den Klassen der echten Seite
zusammen (Karte, Häkchen-Liste und Knöpfe wie beim Zusammenführen, #415; Karte unten wie „Neue Version“, BED-01).
Veranstaltung, Personen und Zahlen sind erfunden.
"""
import asyncio
import json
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

# Regel b: nur wer erst am Tag der Veranstaltung oder danach angefragt hat; Svenja Thal ist eine Person des Beispielmonats.
NEU = ("Mara Thiel", "Niklas Born", "Svenja Thal")
TAGE = ("17. Nov.", "18. Nov.", "18. Nov.")
SVENJA = 10

HILFE = """
const m = (tag, k, ...t) => { const x = document.createElement(tag); if (k) x.className = k; x.append(...t); return x; };
const NAMEN = __NAMEN__;
const TAGE = __TAGE__;
function liste(n) {
  const ul = m('ul', 'wahl');
  NAMEN.slice(0, n).forEach((name, i) => {
    const k = document.createElement('input'); k.type = 'checkbox'; k.checked = true;
    const unter = m('small', '', 'LinkedIn · Anfrage am ' + TAGE[i]);
    ul.append(m('li', '', m('label', '', k, m('span', 'text', m('b', '', name), unter))));
  });
  return ul;
}
function karte(mitKopf) {
  const knopfNein = m('button', 'knopf', 'Nein'); knopfNein.type = 'button';
  const knopfJa = m('button', 'knopf haupt', '3 eintragen'); knopfJa.type = 'button';
  return m('div', 'karte', ...(mitKopf ? [m('b', '', 'Gründerabend · Di., 17. November')] : []),
    m('p', 'leise-satz', 'Nach dem Gründerabend haben 3 Leute auf LinkedIn angefragt. Kennst du sie von dort?'),
    liste(3),
    m('p', 'grund', '⚙︎ Warum: Ihre Anfrage kam erst am Abend oder danach. Wer schon vorher angefragt hatte, steht nicht hier.'),
    m('div', 'knoepfe', knopfNein, knopfJa),
    m('p', 'leise-satz', 'An jeder angehakten Person steht dann „Woher du sie kennst: Gründerabend, 17.11.2026“.'));
}
"""

STIL = """
body { font-family: -apple-system, "Liberation Sans", sans-serif; }
.karte .zu { display: block; margin: 4px 0 6px; min-height: 44px; padding: 0; border: 0; background: none; color: var(--ac); font: inherit; font-weight: 600; }
.zeile-unten { position: fixed; left: 12px; right: 12px; bottom: calc(76px + env(safe-area-inset-bottom)); z-index: 30; display: flex; gap: 12px;
  align-items: center; padding: 12px 16px; border-radius: 14px; background: #1F2A22; color: #fff; }
.zeile-unten span { flex: 1 1 auto; } .zeile-unten b { color: #9BE3B0; }
"""

# Entwurf A, People: die vorhandene Zeile „Zuordnungen prüfen“ zählt die Veranstaltung mit.
A_PEOPLE = """
const z = document.querySelector('.zuordnungen-zeile');
z.hidden = false;
z.replaceChildren(m('span', 'text', m('b', '', 'Zuordnungen prüfen'), m('small', '', '1 Veranstaltung: Kennst du sie von dort?')),
  m('b', 'zahl', '1'), m('span', 'pfeil', '›'));
"""

# Entwurf A, Zuordnungen: ganz oben ein Abschnitt „Woher du sie kennst“ mit der Karte je Veranstaltung.
A_ZUORDNUNGEN = """
const satz = document.querySelector('.personen-seite > .leise-satz');
document.querySelectorAll('.personen-seite .leer').forEach((x) => x.remove());
satz.after(m('section', 'vorschlaege', m('h2', '', 'Woher du sie kennst · 1'), karte(true)));
"""

A_DANACH = """
const satz = document.querySelector('.personen-seite > .leise-satz');
document.body.append(m('div', 'zeile-unten', m('span', '', '3 eingetragen: Gründerabend'), m('b', '', 'Rückgängig')));
"""

# Entwurf C: kein Sammelvorschlag; nur an der Person, im leeren Abschnitt „Woher du sie kennst“, eine leise Frage.
C_PERSON = """
const w = document.querySelector('[data-abschnitt=woher]');
w.querySelectorAll(':scope > div > *').forEach((x) => x.remove());
const nein = m('button', 'knapp', 'Nein'); nein.type = 'button';
const ja = m('button', 'knapp', 'Ja, von dort'); ja.type = 'button';
w.querySelector(':scope > div').append(m('p', '', 'Vom Gründerabend am 17. Nov.?'),
  m('p', 'klein leise', '⚙︎ Die LinkedIn-Anfrage kam am Tag danach.'), nein, ja);
w.scrollIntoView({ block: 'center' });
"""


def anlegen() -> Speicher:
    """Der Beispielmonat; die Häufung selbst gibt es heute noch nicht, deshalb stehen die neuen Kontakte nur in den Entwürfen."""
    s = Speicher(":memory:")
    beispiel.anlegen(s)
    return s


async def main() -> None:
    speicher = anlegen()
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
    hilfe = HILFE.replace("__NAMEN__", json.dumps(NEU, ensure_ascii=False)).replace("__TAGE__", json.dumps(TAGE, ensure_ascii=False))
    async with async_playwright() as pw:
        b = await pw.chromium.launch()

        async def bild(name: str, pfad: str, bau: str = "", lang: bool = False) -> None:
            k = await b.new_context(viewport=HANDY, device_scale_factor=2, color_scheme="light", locale="de-DE", timezone_id="Europe/Berlin",
                                    service_workers="block", bypass_csp=True)
            await k.add_cookies([{"name": "__Host-sitzung", "value": sitzung, "domain": "localhost", "path": "/", "secure": True,
                                  "httpOnly": True, "sameSite": "Strict"}])
            s = await k.new_page()
            await s.clock.set_fixed_time(datetime.fromisoformat(JETZT))
            await s.goto(adresse + pfad)
            await s.wait_for_timeout(1500)
            await s.add_style_tag(content=STIL)
            if bau:
                await s.evaluate("() => {" + hilfe + bau + "}")
            await s.wait_for_timeout(300)
            if lang:
                hoehe = await s.evaluate("() => document.documentElement.scrollHeight")
                await s.set_viewport_size({"width": HANDY["width"], "height": max(hoehe, HANDY["height"])})
                await s.wait_for_timeout(300)
            await s.screenshot(path=str(HIER / f"{name}.png"))
            await k.close()

        await bild("heute-people", "/#/personen")
        await bild("heute-zuordnungen", "/#/personen/zuordnungen")
        await bild("a-people", "/#/personen", A_PEOPLE)
        await bild("a-zuordnungen", "/#/personen/zuordnungen", A_ZUORDNUNGEN, lang=True)
        await bild("a-danach", "/#/personen/zuordnungen", A_DANACH)
        await bild("heute-person", f"/#/personen/{SVENJA}", "document.querySelector('[data-abschnitt=woher]').scrollIntoView({ block: 'center' });")
        await bild("c-person", f"/#/personen/{SVENJA}", C_PERSON)
        await b.close()
    await runner.cleanup()


if __name__ == "__main__":
    asyncio.run(main())
