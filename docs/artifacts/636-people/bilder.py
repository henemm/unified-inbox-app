"""Bilder für #636: die Seite People heute und in zwei Entwürfen, in der echten App mit erfundenen Daten.

Aufruf: python docs/artifacts/636-people/bilder.py (braucht die Abhängigkeiten der App und Playwright mit Chromium).
Die App läuft unverändert. „Heute“ ist ein echter Bildschirm; die Entwürfe stellt ein Skript aus den Teilen der echten Seite um,
mit den Klassen und Farben der App. Alle Personen, Adressen und Nachrichten sind erfunden (Endung `.example`, Nummern 0171 39200…).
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
JETZT = "2026-12-29T10:20:00+01:00"

# Erfundene Personen, die Claude zusammengeführt hat: je eine Mail-Adresse und eine Nummer, zunächst zwei Kontakte.
ZUSAMMEN = ("Anna Brandt", "Benedikt Ohm", "Carla Weiß", "David Lorenz", "Elif Kaya", "Felix Maurer", "Greta Lang", "Hannes Roth",
            "Inga Petersen", "Jakob Stein", "Klara Busch", "Lukas Wendt", "Marie Falk", "Nils Hartmann", "Oskar Vogt", "Paula Dietz",
            "Quirin Hahn", "Ronja Pohl", "Sven Adler", "Tilda Moser")

MIT_KONTAKT = ("Ida Sommer", "Jonas Albrecht", "Wolfgang Sommer")

HILFE = """
const m = (tag, k, ...t) => { const x = document.createElement(tag); if (k) x.className = k; x.append(...t); return x; };
const seite = document.querySelector('.personen-seite');
const teil = (k) => seite.querySelector(k);
const titel = [...seite.querySelectorAll('h2')];
"""
STIL = """
body { font-family: -apple-system, "Liberation Sans", sans-serif; }
.zuordnung { display: flex; align-items: center; gap: 12px; margin: 12px 0 4px; padding: 12px 14px; min-height: 44px; border-radius: 14px;
  background: var(--sf, #fff); border: 1px solid var(--linie, #D3D9D0); color: inherit; text-decoration: none; }
.zuordnung .text { flex: 1 1 auto; min-width: 0; } .zuordnung b { display: block; }
.zuordnung small { display: block; font-size: 14px; color: var(--mu); }
.zuordnung .pfeil { flex: none; font-size: 22px; color: var(--mu); }
.zuordnung .zahl { flex: none; min-width: 24px; height: 24px; padding: 0 7px; border-radius: 99px; background: var(--ac); color: #fff;
  font-size: 13px; font-weight: 700; display: grid; place-items: center; }
.marke-zus { font-size: 13px; color: var(--ac); font-weight: 600; }
.zurueck-neu { display: inline-flex; align-items: center; min-height: 44px; color: var(--ac); font-weight: 600; text-decoration: none; }
.leise-neu { margin: 2px 0 10px; font-size: 14px; color: var(--mu); }
"""

# Entwurf A: die Personen zuerst; die ganze Aufräumarbeit hinter einer Zeile „Zuordnungen prüfen“, die in eine eigene Ansicht führt.
ENTWURF_A = """
['.vorschlaege', '.zusammengefuehrt', '.verschieden'].forEach((k) => teil(k)?.remove());
titel.find((h) => h.textContent === 'Alle')?.remove();
const zeile = m('a', 'zuordnung', m('span', 'text', m('b', '', 'Zuordnungen prüfen'),
  m('small', '', '2 offene Fragen · 23 von Claude zusammengeführt')), m('span', 'zahl', '2'), m('span', 'pfeil', '›'));
teil('#personen-suche').after(zeile);
"""

# Entwurf A, nach dem Tipp auf die Zeile: die eigene Ansicht „Zuordnungen“ mit den drei Teilen von heute, die Fragen zuerst.
ZUORDNUNGEN = """
const kopf = seite.querySelector('h1');
kopf.textContent = 'Zuordnungen';
const zurueck = m('a', 'zurueck-neu', '‹ People');
kopf.before(zurueck);
kopf.after(m('p', 'leise-neu', 'Hier prüfst du, wen Claude für dieselbe Person hält, und nimmst Zusammenführungen zurück.'));
['#personen-suche', '.personenliste:not(.zusammengefuehrt .personenliste)'].forEach((k) => seite.querySelectorAll(k).forEach((x) => {
  if (!x.closest('.zusammengefuehrt')) x.remove(); }));
titel.find((h) => h.textContent === 'Alle')?.remove();
"""

# Entwurf B: die Personen zuerst, ohne eigene Ansicht. Oben eine zugeklappte Zeile „Dieselbe Person? · 2“; Zusammengeführtes
# steht nicht mehr als eigener Abschnitt da, sondern als Marke an der Zeile der Person (14 Tage).
ENTWURF_B = """
['.zusammengefuehrt', '.verschieden'].forEach((k) => teil(k)?.remove());
titel.find((h) => h.textContent === 'Alle')?.remove();
const v = teil('.vorschlaege');
const zu = m('a', 'zuordnung', m('span', 'text', m('b', '', 'Dieselbe Person? · 2'),
  m('small', '', 'Claude fragt nach. Tippen zeigt die Fragen hier.')), m('span', 'pfeil', '⌄'));
v.replaceWith(zu);
const namen = new Set(%s);
for (const li of teil('.personenliste').children) {
  const b = li.querySelector('b');
  if (b && namen.has(b.textContent)) b.after(' ', m('span', 'marke-zus', '✦ zusammengeführt'));
}
"""


def anlegen() -> tuple[Speicher, list[str]]:
    """Der Beispielmonat, dazu 20 Personen, die Claude am 27.12. aus je zwei Kontakten zusammengeführt hat, und zwei offene Fragen."""
    s = Speicher(":memory:")
    beispiel.anlegen(s)
    for n, name in enumerate(ZUSAMMEN):
        kurz = name.lower().replace(" ", ".").replace("ß", "ss")
        a = s.person_anlegen({"name": name, "kennungen": [{"art": "mail", "wert": f"{kurz}@post.example"}]})["id"]
        b = s.person_anlegen({"name": name, "kennungen": [{"art": "telefon", "wert": f"+4917139201{n:02d}"}]})["id"]
        with s._schreiben():
            s._zusammenfuehren(s._person_zeile(a), s._person_zeile(b), "claude", text="Gleicher Name, dieselbe Unterschrift.")
    # Drei Personen mit Kontakt im November, bei denen Claude eine zweite Adresse dazugenommen hat: so zeigt Entwurf B die Marke oben.
    for n, name in enumerate(MIT_KONTAKT):
        alt = s.db.execute("SELECT id FROM personen WHERE name = ? AND aufgegangen_in IS NULL", (name,)).fetchone()[0]
        neu = s.person_anlegen({"name": name, "kennungen": [{"art": "telefon", "wert": f"+4917139202{n:02d}"}]})["id"]
        with s._schreiben():
            s._zusammenfuehren(s._person_zeile(alt), s._person_zeile(neu), "claude", text="Gleicher Name, dieselbe Unterschrift.")
    # Zwei offene Fragen „Dieselbe Person?“: Svenja Thal (neue Mail-Adresse) und Karin Oswald (neue Nummer).
    svenja = s.db.execute("SELECT id FROM personen WHERE name = 'Svenja Thal' AND aufgegangen_in IS NULL").fetchone()[0]
    svenja_2 = s.person_anlegen({"name": "Svenja Thal", "kennungen": [{"art": "mail", "wert": "svenja@thal-atelier.example"}]})["id"]
    karin = s.db.execute("SELECT id FROM personen WHERE name = 'Karin Oswald' AND aufgegangen_in IS NULL").fetchone()[0]
    karin_2 = s.person_anlegen({"name": "Karin Oswald", "kennungen": [{"art": "telefon", "wert": "+491713920188"}]})["id"]
    with s._schreiben():
        s._vorschlag(svenja, svenja_2, "gleicher_name")
        s._vorschlag(karin, karin_2, "gleicher_name")
    return s, list(ZUSAMMEN) + list(MIT_KONTAKT)


async def main() -> None:
    speicher, namen = anlegen()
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

        async def bild(name: str, bau: str = "", lang: bool = False) -> str:
            k = await b.new_context(viewport=HANDY, device_scale_factor=2, color_scheme="light", locale="de-DE", timezone_id="Europe/Berlin",
                                    service_workers="block", bypass_csp=True)
            await k.add_cookies([{"name": "__Host-sitzung", "value": sitzung, "domain": "localhost", "path": "/", "secure": True,
                                  "httpOnly": True, "sameSite": "Strict"}])
            s = await k.new_page()
            await s.clock.set_fixed_time(datetime.fromisoformat(JETZT))
            await s.goto(adresse + "/#/personen")
            await s.wait_for_timeout(1500)
            await s.add_style_tag(content=STIL)
            if bau:
                await s.evaluate("() => {" + HILFE + bau + "}")
            await s.wait_for_timeout(200)
            inhalt = await s.evaluate("() => [...document.querySelectorAll('.personen-seite h1, .personen-seite h2, .personen-seite b')]"
                                      ".map((x) => x.tagName + ' ' + x.textContent).join('\\n')")
            if lang:
                hoehe = await s.evaluate("() => document.documentElement.scrollHeight")
                await s.set_viewport_size({"width": HANDY["width"], "height": hoehe})
                await s.wait_for_timeout(300)
            await s.screenshot(path=str(HIER / f"{name}.png"))
            await k.close()
            return inhalt

        print(await bild("heute"))
        await bild("heute-ganz", lang=True)
        await bild("a-people", ENTWURF_A)
        await bild("a-zuordnungen", ZUORDNUNGEN)
        await bild("b-people", ENTWURF_B % repr(namen).replace("'", '"'))
        await b.close()
    await runner.cleanup()


if __name__ == "__main__":
    asyncio.run(main())
