"""Entwurfsbilder zu #353: echte Personenseite mit erfundenen Daten, die Varianten per Skript hineingesetzt.

Aufruf aus dem Repo: PYTHONPATH=.:tests python docs/artifacts/person-hinweis-353/bilder.py
"""
import asyncio
import base64
import socket
from pathlib import Path

from aiohttp import web
from playwright.async_api import async_playwright

import beispiel
from inbox.anmeldung import Anmeldung  # noqa: F401
from inbox.dienst import ANMELDUNG, app_bauen
from inbox.einstellungen import Einstellungen
from inbox.speicher import Speicher
from test_dienst import SCHLUESSEL
from test_oberflaeche import HANDY, RECHNER, SITZUNG, sitzung_direkt
from test_vorgaenge_web import _aufbau

ZIEL = Path(__file__).parent
HINWEIS = "Ergänze: Wir kennen uns auch vom Nachbarschaftsfest 2025."
WOHER = "Ihr plant seit dem Frühjahr gemeinsam den Büroumzug; die erste Nachricht war eine Anfrage zum Angebot."
WOHER_NEU = "Ihr kennt euch vom Nachbarschaftsfest 2025 und plant seit dem Frühjahr gemeinsam den Büroumzug."
AKTE = ("## Wer ist das\nInhaber der Musterfirma, dein Partner beim Büroumzug [{0}].\n\n"
        "## Offen zwischen euch\n- **Du bist dran:** Termin bestätigen [{1}]\n- **Er ist dran:** Angebot nachreichen [{1}]")

FELD = """<label style="display:block;font-weight:600;font-size:14px;margin:10px 0 4px">Was soll Claude ergänzen oder richtigstellen?</label>
<textarea rows="3" style="display:block;width:100%;box-sizing:border-box;padding:10px 12px;font:inherit;font-size:16px;border:1px solid var(--mu);border-radius:12px;background:var(--sf)">{h}</textarea>
<button class="knapp voll">An Claude geben</button> <button class="knapp">Abbrechen</button>"""
WARTET = """<div style="margin-top:10px;padding:10px 12px;border:1px dashed var(--mu);border-radius:12px;background:var(--sf)">
<p style="margin:0;font-size:14px"><b>Dein Hinweis</b> „{h}“</p>
<p class="klein leise" style="margin:4px 0 6px">⏳ Claude arbeitet ihn ein, meist in wenigen Minuten.</p>
<button class="knapp">Zurücknehmen</button></div>"""
FERTIG = """<p class="klein" style="margin:8px 0"><span class="marke">✓ mit deinem Hinweis</span>
<span class="leise">von dir, 27. Dez.: „{h}“</span></p>"""


async def main():
    speicher = Speicher(":memory:")
    beispiel.anlegen(speicher)
    _, n, _, p = _aufbau(speicher)
    speicher.woher_schreiben(p, WOHER, n[:1])
    speicher.akte_schreiben("person", p, AKTE.format(n[0], n[1]), n[:2])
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

        async def seite(groesse):
            k = await b.new_context(viewport=groesse, color_scheme="light", locale="de-DE", device_scale_factor=2, bypass_csp=True)
            await k.add_cookies([{"name": SITZUNG, "value": sitzung_direkt(adresse, app[ANMELDUNG]), "domain": "localhost",
                                  "path": "/", "secure": True, "httpOnly": True, "sameSite": "Strict"}])
            s = await k.new_page()
            await s.goto(f"{adresse}/#/personen/{p}")
            await s.locator('[data-abschnitt="akte"]').wait_for()
            await s.locator('[data-abschnitt="woher"]').wait_for()
            # Navigation am Handy ausblenden, damit sie in keinem Ausschnitt liegt
            await s.add_style_tag(content="nav { display: none !important }")
            return s

        async def variante(groesse, art, stand):
            """Liefert die Ausschnitte (Kopf, Akte, Woher) als PNG."""
            s = await seite(groesse)
            text = {"knopf": "", "feld": FELD, "wartet": WARTET, "fertig": FERTIG}.get(stand, "").format(h=HINWEIS)
            await s.evaluate("""([art, stand, text, neu]) => {
                const woher = document.querySelector('[data-abschnitt="woher"]');
                const akte = document.querySelector('[data-abschnitt="akte"]');
                const knopf = () => { const k = document.createElement('button'); k.className = 'knapp'; k.textContent = 'Hinweis an Claude'; return k; };
                const block = (html) => { const d = document.createElement('div'); d.innerHTML = html; return d; };
                if (stand === 'fertig') woher.querySelector('.einordnung p').textContent = neu;
                if (art === 'a') {
                    const e = woher.querySelector('.einordnung');
                    if (stand === 'knopf') e.append(' ', knopf()); else e.append(block(text));
                    akte.append(knopf());
                }
                if (art === 'b') {
                    const d = block(stand === 'knopf' ? '<p style="margin:0;font-weight:700">Hinweis an Claude</p>' + text : text);
                    d.className = 'karte'; d.id = 'b-karte';
                    if (stand === 'knopf') d.innerHTML = '<label style="display:block;font-weight:700">Hinweis an Claude</label><input placeholder="Was soll Claude ergänzen oder richtigstellen?" style="box-sizing:border-box;width:100%;margin:6px 0;padding:11px 12px;font:inherit;font-size:16px;border:1px solid var(--mu);border-radius:12px;background:var(--sf)"><button class="knapp">An Claude geben</button>';
                    document.querySelector('.person-inhalt').prepend(d);
                }
            }""", [art, stand, text, WOHER_NEU])
            teile = []
            for wahl in ('#b-karte', '[data-abschnitt="akte"]', '[data-abschnitt="woher"]'):
                ort = s.locator(wahl)
                if await ort.count():
                    teile.append((wahl, await ort.screenshot()))
            await s.context.close()
            return teile

        def spalte(titel, teile, breite):
            inhalt = []
            for wahl, png in teile:
                if "woher" in wahl:
                    inhalt.append('<p class="luecke">⋯ Unterhaltungen, Termine, Wer ist das ⋯</p>')
                inhalt.append(f'<img src="data:image/png;base64,{base64.b64encode(png).decode()}" style="width:100%">')
            return f'<section style="width:{breite}px"><h2>{titel}</h2>{"".join(inhalt)}</section>'

        async def blatt(datei, spalten, richtung="row"):
            s = await b.new_page(viewport={"width": 200, "height": 200}, device_scale_factor=1.5)
            await s.set_content(f"""<style>body{{margin:0;padding:24px;background:#fff;font:15px system-ui;display:inline-flex;
                flex-direction:{richtung};gap:28px;align-items:flex-start}}h2{{font-size:19px;margin:0 0 10px}}section{{background:#f4f5f3;padding:12px;border-radius:14px}}
                img{{display:block}}.luecke{{text-align:center;color:#777;font-size:13px}}</style>{"".join(spalten)}""")
            await s.screenshot(path=str(ZIEL / datei), full_page=True)
            await s.close()

        heute = await variante(HANDY, "heute", "")
        for art, name in (("a", "A"), ("b", "B")):
            spalten = [spalte("Heute", heute, 358)]
            for stand, titel in (("knopf", "Ruhezustand"), ("feld", "Schreiben"), ("wartet", "Wartet"), ("fertig", "Eingearbeitet")):
                if art == "b" and stand == "feld":
                    continue
                spalten.append(spalte(f"{name}: {titel}", await variante(HANDY, art, stand), 358))
            await blatt(f"entwurf-handy-{art}.png", spalten)
        breit = [spalte("Heute", await variante(RECHNER, "heute", ""), 1040),
                 spalte("A (Empfehlung): Knopf am Kasten und an der Akte, hier beim Schreiben", await variante(RECHNER, "a", "feld"), 1040),
                 spalte("B: ein Feld je Person oben, hier im Ruhezustand", await variante(RECHNER, "b", "knopf"), 1040)]
        await blatt("entwurf-breit.png", breit, "column")
        await b.close()
    await runner.cleanup()


asyncio.run(main())
