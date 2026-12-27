"""Entwurfsbilder zu #353 (Variante B, kompakt): echte Personenseite mit erfundenen Daten, die Varianten per Skript hineingesetzt.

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
from test_oberflaeche import HANDY, SITZUNG, sitzung_direkt
from test_vorgaenge_web import _aufbau

ZIEL = Path(__file__).parent
ZUSAMMEN = "Angebot für den Büroumzug steht noch aus, Start ist im März geplant."
HINWEIS = "Ergänze: Wir kennen uns auch vom Nachbarschaftsfest 2025."
WOHER = "Ihr plant seit dem Frühjahr gemeinsam den Büroumzug; die erste Nachricht war eine Anfrage zum Angebot."
WOHER_NEU = "Ihr kennt euch vom Nachbarschaftsfest 2025 und plant seit dem Frühjahr gemeinsam den Büroumzug."
AKTE = ("## Wer ist das\nInhaber der Musterfirma, dein Partner beim Büroumzug [{0}].\n\n"
        "## Offen zwischen euch\n- **Du bist dran:** Termin bestätigen [{1}]\n- **Er ist dran:** Angebot nachreichen [{1}]")

KNOPF = ('<button aria-label="An Claude geben" style="flex:none;width:44px;height:44px;min-height:0;margin:0;padding:0;border:0;border-radius:12px;'
         'font-size:20px;background:var(--ac);color:var(--auf-ac)">➤</button>')
FELD = ('border:1px solid var(--mu);border-radius:12px;background:var(--sf);font:inherit;font-size:16px;'
        'box-sizing:border-box;width:100%;margin:0;padding:9px 12px')
ZEILE = 'display:flex;align-items:center;gap:8px;min-height:44px;font-size:14px;margin:0'
KURZ = 'flex:1;min-width:0;white-space:nowrap;overflow:hidden;text-overflow:ellipsis'
LINK = 'flex:none;color:var(--ac);text-decoration:underline'
STAENDE = {
    "ruhe": f'<div style="display:flex;gap:8px;align-items:center"><input placeholder="Hinweis an Claude …" style="{FELD};height:44px;min-height:0">{KNOPF}</div>',
    "schreiben": f'<textarea rows="3" style="display:block;{FELD}">{HINWEIS}</textarea>'
                 f'<div style="{ZEILE};justify-content:space-between;margin-top:4px"><span style="{LINK}">Abbrechen</span>{KNOPF}</div>',
    "wartet": f'<p style="{ZEILE}"><span style="{KURZ}">⏳ Wird eingearbeitet: „{HINWEIS}“</span><span style="{LINK}">Zurücknehmen</span></p>',
    "fertig": f'<p style="{ZEILE}"><span style="{KURZ}">✓ In „Woher“ eingearbeitet: „{HINWEIS}“</span>'
              f'<span style="{LINK}">Neuer Hinweis</span></p>',
}
async def main():
    speicher = Speicher(":memory:")
    beispiel.anlegen(speicher)
    _, n, _, p = _aufbau(speicher)
    speicher.woher_schreiben(p, WOHER, n[:1])
    speicher.einordnung_setzen("zusammenfassung", {"person": p}, "", ZUSAMMEN, n[:2])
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

        async def handy(stand):
            """Erster Bildschirm am Handy, Reihenfolge wie in #352 (Variante A), bei `stand` mit Hinweis-Zeile."""
            k = await b.new_context(viewport=HANDY, color_scheme="light", locale="de-DE", device_scale_factor=2, bypass_csp=True)
            await k.add_cookies([{"name": SITZUNG, "value": sitzung_direkt(adresse, app[ANMELDUNG]), "domain": "localhost",
                                  "path": "/", "secure": True, "httpOnly": True, "sameSite": "Strict"}])
            s = await k.new_page()
            await s.goto(f"{adresse}/#/personen/{p}")
            for abschnitt in ("akte", "woher", "zusammenfassung"):
                await s.locator(f'[data-abschnitt="{abschnitt}"]').wait_for()
            await s.evaluate("""([html, stand, neu]) => {
                const von = (a) => document.querySelector(`[data-abschnitt="${a}"]`);
                const inhalt = document.querySelector('.person-inhalt');
                inhalt.prepend(von('woher'), von('zusammenfassung'), von('akte'));
                if (stand === 'fertig') von('woher').querySelector('.einordnung p').textContent = neu;
                if (html) { const d = document.createElement('div'); d.innerHTML = html; inhalt.prepend(d); }
            }""", [STAENDE.get(stand, ""), stand, WOHER_NEU])
            png = await s.screenshot()
            await k.close()
            return png

        spalten = []
        for stand, titel in (("", "Ohne Feld (nach #352)"), ("ruhe", "Ruhe"), ("schreiben", "Schreiben"),
                             ("wartet", "Wartet"), ("fertig", "Eingearbeitet")):
            bild = base64.b64encode(await handy(stand)).decode()
            spalten.append(f'<section><h2>{titel}</h2><img src="data:image/png;base64,{bild}" width="390"></section>')
        s = await b.new_page(viewport={"width": 200, "height": 200}, device_scale_factor=1.5)
        await s.set_content("<style>body{margin:0;padding:24px;background:#fff;font:15px system-ui;display:inline-flex;gap:24px}"
                            "h2{font-size:19px;margin:0 0 10px}img{display:block;border:1px solid #ccc;border-radius:18px}</style>"
                            + "".join(spalten))
        await s.screenshot(path=str(ZIEL / "entwurf-b-kompakt.png"), full_page=True)
        await b.close()
    await runner.cleanup()


asyncio.run(main())
