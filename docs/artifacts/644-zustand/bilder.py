"""Bilder für #644: den Zustand eines Vorgangs ändern, heute und in drei Entwürfen, in der echten App mit erfundenen Daten.

Aufruf: python docs/artifacts/644-zustand/bilder.py (braucht die Abhängigkeiten der App und Playwright mit Chromium).
Die App läuft unverändert. „Heute“ sind echte Bildschirme; die Entwürfe stellt ein Skript in der echten Seite um, mit den Klassen
und Farben der App. Alle Personen, Adressen und Nachrichten sind erfunden (tests/beispiel.py, Endung `.example`).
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

HANDY, RECHNER = {"width": 390, "height": 760}, {"width": 1280, "height": 760}
JETZT = "2026-12-29T12:00:00+01:00"

STIL = """
body { font-family: -apple-system, "Liberation Sans", sans-serif; }
.z-leiste { display: grid; grid-template-columns: repeat(4, 1fr); gap: 4px; width: 100%; padding: 4px; background: var(--sf);
  border: 1px solid var(--li); border-radius: 16px; }
.z-leiste button { display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 2px; min-height: 52px; margin: 0;
  padding: 4px 6px; font: inherit; font-size: 13px; font-weight: 600; line-height: 1.2; color: var(--mu); background: transparent; border: 0; border-radius: 12px; }
.z-leiste svg, .z-reihe svg, .z-segment svg { width: 22px; height: 22px; display: block; flex: none; }
.gewaehlt.du { color: #8A4B08 !important; background: #FBEFD9 !important; }
.gewaehlt.andere, .gewaehlt.erledigt { color: var(--ac) !important; background: var(--tint) !important; }
.gewaehlt.ruht { color: var(--ink) !important; background: #E4E8E2 !important; }
.z-satz { margin: 0 2px; font-size: 14px; color: var(--mu); }
.z-reihe { display: flex; gap: 4px; margin-left: auto; }
.z-reihe button { flex: none; display: grid; place-items: center; width: 44px; height: 44px; margin: 0; padding: 0; color: var(--mu); background: var(--sf);
  border: 1px solid var(--li); border-radius: 12px; }
.z-segment { display: flex; gap: 2px; width: 100%; padding: 4px; background: var(--sf); border: 1px solid var(--li); border-radius: 16px; }
.z-segment button { width: auto; flex: 1 0 44px; white-space: nowrap; display: flex; align-items: center; justify-content: center; gap: 8px; min-width: 44px; min-height: 44px; margin: 0 !important; padding: 0;
  font: inherit; font-size: 14px; font-weight: 600; color: var(--mu); background: transparent; border: 0; border-radius: 12px; }
.z-segment .gewaehlt { flex: 1 0 auto; padding: 0 8px; }
.z-wer { margin: 0 2px; font-size: 14px; line-height: 1.3; color: var(--mu); } .z-wer b { display: block; color: #8A4B08; }
@media (min-width: 768px) {
  .z-leiste { width: 400px; } .z-segment { width: auto; } .z-reihe { margin-left: 0; } .zustand-kopf { gap: 6px 14px; }
}
"""

HILFE = """
const m = (tag, k, ...t) => { const x = document.createElement(tag); if (k) x.className = k; x.append(...t); return x; };
const PFADE = {
  du: '<circle cx="12" cy="12" r="9"/><path d="M12 7.5v5.5M12 16.3v.1"/>',
  andere: '<path d="M7 3.5h10M7 20.5h10M8.2 3.5V7l3.8 5-3.8 5v3.5M15.8 3.5V7L12 12l3.8 5v3.5"/>',
  ruht: '<path d="M5 6h6l-6 7h6M13 11h6l-6 7h6"/>',
  erledigt: '<path d="M5 12.8 9.8 17.5 19.5 7"/>' };
const zeichen = (z) => { const s = m('span'); s.innerHTML = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round">' + PFADE[z] + '</svg>'; return s.firstChild; };
const KURZ = { du: 'Du', andere: 'Andere', ruht: 'Ruht', erledigt: 'Erledigt' };
const kopf = document.querySelector('.zustand-kopf');
const satz = kopf.querySelector('.marke').textContent;
const knoepfe = (wahl, mitWort) => Object.keys(KURZ).map((z) => m('button', z + (z === wahl ? ' gewaehlt' : ''), zeichen(z), ...(mitWort(z) ? [mitWort(z)] : [])));
const ohneRuhen = () => { const k = document.querySelector('.karte.naechster .knoepfe'); if (k) { k.querySelector('[data-zustand=ruht]')?.remove(); if (!k.children.length) k.remove(); } };
const leiste = (wahl, text) => kopf.replaceChildren(m('div', 'z-leiste', ...knoepfe(wahl, (z) => KURZ[z])), m('p', 'z-satz', text));
"""

ENTWURF_A = "leiste('du', satz); ohneRuhen();"
A_RUHT = """
leiste('ruht', 'Ruht bis Mo., 4.1.');
document.querySelector('.karte.naechster')?.remove();
document.querySelector('.handgriff-hinweis')?.remove();
const h = m('div', 'handgriff-hinweis', m('span', 'text', 'Ruht bis Mo.,\\u00a04.1.'), m('button', 'link', 'Anderer Tag'), m('button', 'link', 'Rückgängig'));
document.querySelector('main').append(h);
"""
A_BLATT = A_RUHT + """
h.remove();
const wahl = (a, b) => m('button', 'wahl', m('span', '', a), ...(b ? [m('small', '', b)] : []));
const d = m('dialog', 'spaeter-blatt', m('h2', '', 'Ruhen lassen bis …'), m('div', 'wahlen', wahl('Morgen', 'Mi., 30.12.'), wahl('Nächste Woche', 'Mo., 4.1.'),
  wahl('In einem Monat', 'Fr., 29.1.'), wahl('Tag wählen …')), m('form', '', m('button', 'knapp', 'Schließen')));
document.body.append(d); d.showModal(); document.activeElement.blur();
"""
ENTWURF_B = """
const [wer, seit] = satz.split(' · ');
const marke = m('p', 'z-wer', m('b', '', wer), seit);
kopf.style.flexWrap = 'nowrap';
kopf.replaceChildren(marke, m('div', 'z-reihe', ...knoepfe('du', () => '')));
ohneRuhen();
"""
ENTWURF_C = "kopf.replaceChildren(m('div', 'z-segment', ...knoepfe('du', (z) => z === 'du' ? m('span', 'z-wer', m('b', '', satz.split(' · ')[0]), satz.split(' · ')[1]) : ''))); ohneRuhen();"


def anlegen() -> tuple[Speicher, int]:
    """Der Beispielmonat ab 7.12., daraus vier Vorgänge; beim Dachausbau ist der Betreiber dran."""
    s = Speicher(":memory:")
    beispiel.anlegen(s, "2026-12-07")
    alle = {}
    for u in s.unterhaltungen(anzahl=200, fuer_claude=True)["unterhaltungen"]:
        for n in s.nachrichten(u["id"], anzahl=200, fuer_claude=True)["nachrichten"]:
            alle.setdefault((n.get("betreff") or n["text"])[:200], []).append(n["id"])

    def finde(*teile: str) -> list[int]:
        return [i for text, ids in alle.items() if any(t in text for t in teile) for i in ids]

    dach = finde("Angebot Dachstuhl", "Leitungsführung", "Stau", "Danke für heute", "Protokoll Baubesprechung", "aktuellen Grundriss")
    rest = [ids[0] for ids in alle.values() if ids[0] not in dach]
    v = s.vorgang_anlegen("Dachausbau Lindenhof", dach, anlass="Gehört zusammen.")["id"]
    frage = finde("Leitungsführung")[:1]
    s.vorgang_zustand_setzen(v, "du", frage, "Mehmet Yilmaz wartet auf die Lage der Gauben für die Leitungen im Dachgeschoss.")
    s.akte_schreiben("vorgang", v, "**Stand:** Das Angebot für den Dachstuhl liegt vor, die Baubesprechung war am 16.12. Offen sind die Mehrkosten "
                     "der Gauben.\n**Am Zug:** Du: Lage der Gauben an Mehmet Yilmaz schicken.\n**Nächster Schritt:** Freigabe von Jonas Albrecht zu Punkt 4 abwarten.", dach)
    for name, zustand, bis in (("Sommerfest Nachbarschaft", "andere", None), ("Jahresabschluss 2026", "andere", None), ("Umzug Büro", "ruht", "2027-01-18")):
        nr = s.vorgang_anlegen(name, [rest.pop()], anlass="Gehört zusammen.")["id"]
        s.vorgang_zustand_waehlen(nr, zustand, bis)
    with s._schreiben() as db:  # der Zustand gilt seit dem 19.12., nicht erst seit dem Anlegen für die Bilder
        db.execute("UPDATE vorgang_zustaende SET seit = '2026-12-19T09:00:00Z' WHERE vorgang_id = ?", (v,))
    return s, v


async def main() -> None:
    speicher, vorgang = anlegen()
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

        async def bild(name: str, groesse: dict, bau: str = "", auf: bool = False) -> None:
            k = await b.new_context(viewport=groesse, device_scale_factor=2, color_scheme="light", locale="de-DE", timezone_id="Europe/Berlin",
                                    service_workers="block", bypass_csp=True)
            await k.add_cookies([{"name": "__Host-sitzung", "value": sitzung, "domain": "localhost", "path": "/", "secure": True,
                                  "httpOnly": True, "sameSite": "Strict"}])
            s = await k.new_page()
            await s.clock.set_fixed_time(datetime.fromisoformat(JETZT))
            await s.goto(f"{adresse}/#/vorgaenge/{vorgang}")
            await s.locator(".zustand-kopf .marke").wait_for()
            await s.wait_for_timeout(800)
            await s.add_style_tag(content=STIL)
            if auf:
                await s.locator(".zustand-menue summary").click()
            if bau:
                await s.evaluate("() => {" + HILFE + bau + "}")
            await s.wait_for_timeout(200)
            zu_klein = await s.evaluate("() => [...document.querySelectorAll('.z-leiste button, .z-reihe button, .z-segment button')]"
                                        ".map((x) => x.getBoundingClientRect()).filter((r) => r.width < 44 || r.height < 44).length")
            breit = await s.evaluate("() => document.documentElement.scrollWidth - innerWidth")
            hoehe = await s.evaluate("() => Math.round(document.querySelector('.zustand-kopf').getBoundingClientRect().height)")
            text = await s.locator('.zustand-kopf').inner_text()
            print(f"{name}: {text!r} Kopf {hoehe} px hoch, {zu_klein} Flächen unter 44 px, {breit} px zu breit")
            # am Rechner nur der Vorgang (rechte Spalte), sonst ist auf der Seite nichts zu lesen
            await s.screenshot(path=str(HIER / f"{name}.png"), **({"clip": {"x": 705, "y": 0, "width": 575, "height": 500}} if groesse is RECHNER else {}))
            await k.close()

        await asyncio.gather(
            bild("heute-handy", HANDY),
            bild("heute-handy-auf", HANDY, auf=True),
            bild("heute-rechner", RECHNER, auf=True),
            bild("a-handy", HANDY, ENTWURF_A),
            bild("a-handy-ruht", HANDY, A_RUHT),
            bild("a-handy-blatt", HANDY, A_BLATT),
            bild("a-rechner", RECHNER, ENTWURF_A),
            bild("b-handy", HANDY, ENTWURF_B),
            bild("c-handy", HANDY, ENTWURF_C),
        )
        await b.close()
    await runner.cleanup()


if __name__ == "__main__":
    asyncio.run(main())
