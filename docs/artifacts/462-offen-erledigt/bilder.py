"""Bilder für #462: von Claude beendete Punkte unter „Offen“, heute und in zwei Entwürfen, in der echten App mit erfundenen Daten.

Aufruf: python docs/artifacts/462-offen-erledigt/bilder.py (braucht die Abhängigkeiten der App und Playwright mit Chromium).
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
JETZT = "2026-12-18T12:00:00+01:00"
PROTOKOLL = "Protokoll der Baubesprechung an Jonas Albrecht schicken."

STIL = """
body { font-family: -apple-system, "Liberation Sans", sans-serif; }
.e-punkt { display: grid; grid-template-columns: 22px 1fr; column-gap: 10px; }
.e-haken { width: 22px; height: 22px; margin-top: 1px; color: var(--ac); }
.e-haken svg { width: 22px; height: 22px; display: block; }
.e-punkt .punkt-text { color: var(--mu); }
.e-warum { margin: 0; font-size: 14px; line-height: 1.4; color: var(--ink); overflow-wrap: anywhere; }
.e-fuss { display: flex; flex-wrap: wrap; align-items: center; gap: 0 10px; font-size: 14px; color: var(--mu); }
.e-fuss button { margin: 0; }
.e-fuss .stand-belege { padding-left: 0; }
.e-fuss .e-auf { margin-left: auto; padding-right: 0; }
.e-zeile { display: flex; align-items: center; gap: 10px; width: 100%; min-height: 44px; margin: 0; padding: 0; font: inherit; font-size: 15px; color: var(--mu);
  background: none; border: 0; border-top: 1px solid var(--li); border-radius: 0; text-align: left; }
.e-zeile .pfeil { margin-left: auto; font-size: 18px; }
"""

HILFE = """
const m = (tag, k, ...t) => { const x = document.createElement(tag); if (k) x.className = k; x.append(...t); return x; };
const haken = () => { const s = m('span', 'e-haken'); s.innerHTML = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M5 12.8 9.8 17.5 19.5 7"/></svg>'; return s; };
const liste = document.querySelector('[data-abschnitt=offen] ul');
const li = [...liste.children].find((x) => x.textContent.includes('Protokoll der Baubesprechung'));
const erledigt = () => {
  const beleg = li.querySelector('button.stand-belege');
  const wieder = m('button', 'stand-belege e-auf', 'Wieder öffnen');
  li.className = 'e-punkt';
  li.replaceChildren(haken(), m('div', '', li.querySelector('.punkt-text'),
    m('p', 'e-warum', '✦ Erledigt · heute, 08:40 · ', m('b', '', 'Du'), ': „Hallo Herr Albrecht, anbei das Protokoll von gestern. …“'),
    m('div', 'e-fuss', beleg, wieder)));
  liste.append(li);
};
const klappe = (auf) => { const k = m('button', 'e-zeile', haken(), '1 erledigt', m('span', 'pfeil', auf ? '⌃' : '⌄')); liste.after(k); return k; };
"""
ENTWURF_A = "erledigt();"
A_WIEDER = """
liste.append(li);
document.querySelector('main').append(m('div', 'handgriff-hinweis', m('span', 'text', 'Wieder offen'), m('button', 'link', 'Rückgängig')));
"""
ENTWURF_B = "li.remove(); klappe(false);"
B_AUF = "erledigt(); const k = klappe(true); const u = m('ul', 'vorgang-punkte', li); k.after(u);"


def anlegen() -> tuple[Speicher, int, int, int]:
    """Der Beispielmonat ab 7.12. mit dem Vorgang „Dachausbau Lindenhof“ und drei offenen Punkten; den dritten beendet Claude später."""
    s = Speicher(":memory:")
    beispiel.anlegen(s, "2026-12-07")
    alle = [n for u in s.unterhaltungen(anzahl=200, fuer_claude=True)["unterhaltungen"] for n in s.nachrichten(u["id"], anzahl=200, fuer_claude=True)["nachrichten"]]

    def finde(teil: str) -> int:
        return next(n["id"] for n in alle if teil in n["text"])

    lage, frage, protokoll = finde("Lage der Gauben"), finde("Das Protokoll kommt von Ihnen?"), finde("anbei das Protokoll von gestern")
    dach = [lage, frage, protokoll, finde("anbei unser Angebot für den Dachstuhl"), finde("Stehe im Stau")]
    v = s.vorgang_anlegen("Dachausbau Lindenhof", dach, anlass="Gehört zusammen.")["id"]
    s.vorgang_zustand_setzen(v, "du", [lage], "Mehmet Yilmaz wartet auf die Lage der Gauben.")
    s.punkt_schreiben(v, "offen", "Lage der Gauben an Mehmet Yilmaz schicken.", [lage])
    s.punkt_schreiben(v, "offen", "Jonas Albrecht gibt Bescheid, ob Punkt 4 (Gauben, Mehrkosten) in Ordnung ist.", [protokoll], frist="2026-12-18")
    # für die Entwürfe trägt der Punkt schon den neuen Beleg, damit „1 Beleg“ das echte Blatt der App öffnet
    punkt = s.punkt_schreiben(v, "offen", PROTOKOLL, [protokoll])["punkt"]
    with s._schreiben() as db:
        db.execute("UPDATE vorgang_zustaende SET seit = '2026-12-11T15:00:00Z' WHERE vorgang_id = ?", (v,))
        db.execute("UPDATE vorgang_punkte SET am = '2026-12-18T07:52:00Z' WHERE vorgang_id = ?", (v,))
    return s, v, punkt, protokoll


async def main() -> None:
    speicher, vorgang, punkt, protokoll = anlegen()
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

        async def bild(name: str, groesse: dict, bau: str = "", blatt: bool = False) -> None:
            k = await b.new_context(viewport=groesse, device_scale_factor=2, color_scheme="light", locale="de-DE", timezone_id="Europe/Berlin",
                                    service_workers="block", bypass_csp=True)
            await k.add_cookies([{"name": "__Host-sitzung", "value": sitzung, "domain": "localhost", "path": "/", "secure": True,
                                  "httpOnly": True, "sameSite": "Strict"}])
            s = await k.new_page()
            await s.clock.set_fixed_time(datetime.fromisoformat(JETZT))
            await s.goto(f"{adresse}/#/vorgaenge/{vorgang}")
            await s.locator("[data-abschnitt=offen] li").first.wait_for()
            await s.wait_for_timeout(800)
            await s.add_style_tag(content=STIL)
            if bau:
                await s.evaluate("() => {" + HILFE + bau + "}")
            await s.evaluate("() => { const o = document.querySelector('[data-abschnitt=offen]'); o.scrollIntoView({ block: 'start' }); let r = o.parentElement;"
                             " while (r && r.scrollHeight <= r.clientHeight) r = r.parentElement; (r || document.scrollingElement).scrollTop -= 90; }")
            if blatt:
                await s.locator(".e-punkt button.stand-belege").first.click()
                await s.locator("dialog.belege-blatt[open]").wait_for()
            await s.wait_for_timeout(300)
            klein = await s.evaluate("() => [...document.querySelectorAll('.e-punkt button, .e-zeile')].map((x) => x.getBoundingClientRect())"
                                     ".filter((r) => r.width < 44 || r.height < 44).length")
            breit = await s.evaluate("() => document.documentElement.scrollWidth - innerWidth")
            print(f"{name}: {klein} Flächen unter 44 px, {breit} px zu breit")
            await s.screenshot(path=str(HIER / f"{name}.png"), **({"clip": {"x": 705, "y": 0, "width": 575, "height": 620}} if groesse is RECHNER else {}))
            await k.close()

        await bild("a-handy", HANDY, ENTWURF_A)
        await bild("a-handy-beleg", HANDY, ENTWURF_A, blatt=True)
        await bild("a-handy-wieder", HANDY, A_WIEDER)
        await bild("a-rechner", RECHNER, ENTWURF_A)
        await bild("b-handy", HANDY, ENTWURF_B)
        await bild("b-handy-auf", HANDY, B_AUF)
        await bild("b-rechner", RECHNER, ENTWURF_B)
        speicher.punkt_schreiben(vorgang, "offen", None, [protokoll], punkt=punkt, entfaellt=True)  # so beendet Claude heute
        await bild("heute-handy", HANDY)
        await bild("heute-rechner", RECHNER)
        await b.close()
    await runner.cleanup()


if __name__ == "__main__":
    asyncio.run(main())
