"""Bilder „Heute“ für #448: Eingang in beiden Ansichten mit dem erfundenen Beispielmonat (tests/beispiel.py).

Aufruf: .venv/bin/python docs/artifacts/448-rundschreiben/heute.py [heute|nachher] (braucht Playwright mit Chromium).
Alle Daten sind erfunden. Zusätzlich eine direkte Werbemail eines erfundenen Anbieters, von Claude als Rundschreiben eingestuft.
"""
import asyncio
import socket
import sys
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

RECHNER, HANDY = {"width": 640, "height": 1500}, {"width": 390, "height": 844}


SAMMEL_JS = """
([ansicht, variante]) => {
  const liste = document.querySelector('.bereiche');
  const zeilen = [...liste.querySelectorAll('ul.eingang > li')];
  const marke = (li) => li.querySelector('.marke-einordnung')?.textContent || '';
  document.querySelectorAll('nav, .tabs, .untere-leiste').forEach((n) => { n.style.display = 'none'; });
  if (ansicht === 'dringlichkeit') {
    const m = (tag, k, t) => { const x = document.createElement(tag); if (k) x.className = k; x.textContent = t; return x; };
    const erl = zeilen.filter((li) => /Wolfgang|Familie/.test(li.querySelector('.kopf b')?.textContent || ''));
    erl.forEach((li) => { const h = li.parentElement.previousElementSibling; const z = h.querySelector('.anzahl'); z.textContent = String(+z.textContent - 1); li.remove(); });
    const satz = document.querySelector('button.sammel.satz');
    satz.querySelector('b').textContent = 'Rundschreiben und Werbung · 8';
    const hh = m('h2', 'abschnitt', ''); hh.append(m('span', '', 'Gesammelt'));
    const b = document.createElement('button'); b.type = 'button'; b.className = 'sammel';
    const inh = m('span', 'inhalt', ''); inh.append(m('b', '', 'Erledigt'), m('span', 'namen', 'Wolfgang Sommer, Familie Sommer'));
    b.append(inh, m('span', 'anzahl', '2'));
    satz.after(hh, b);
    return 0;
  }
  const weg = zeilen.filter((li) => /Rundschreiben|Werbung|Meldung/.test(marke(li)));
  const namen = (ls) => { const n = [...new Set(ls.map((li) => li.querySelector('.kopf b')?.textContent))]; return n.slice(0, 3).join(', ') + (n.length > 3 ? ` und ${n.length - 3} weitere` : ''); };
  const zeile = (name, titel, text, zahl) => { const b = document.createElement('button'); b.type = 'button'; b.className = 'sammel';
    const m = (tag, k, t) => { const x = document.createElement(tag); if (k) x.className = k; x.textContent = t; return x; };
    const inhalt = m('span', 'inhalt', ''); inhalt.append(m('b', '', titel), m('span', 'namen', text)); b.append(inhalt, m('span', 'anzahl', String(zahl))); return b; };
  const h2 = (t) => { const h = document.createElement('h2'); h.className = 'abschnitt'; const sp = document.createElement('span'); sp.textContent = t; h.append(sp); return h; };
  const erledigt = zeilen.filter((li) => /Wolfgang|Familie/.test(li.querySelector('.kopf b')?.textContent || ''));
  const eNamen = 'Wolfgang Sommer, Familie Sommer';
  const sammelNamen = namen(weg);
  weg.forEach((li) => li.remove());
  if (ansicht === 'dringlichkeit') { document.querySelectorAll('button.sammel.satz').forEach((b) => b.remove()); }
  erledigt.forEach((li) => li.remove());
  const ort = liste;
  if (variante === 'b') {
    ort.append(h2('Abgelegt'), zeile('a', 'Rundschreiben, Werbung und Erledigtes', `${weg.length} Rundschreiben und Meldungen, 2 erledigt`, weg.length + 2));
  } else {
    ort.append(h2('Gesammelt'), zeile('s', 'Rundschreiben und Werbung', sammelNamen, weg.length), zeile('e', 'Erledigt', eNamen, 2));
  }
  document.querySelectorAll('.eingang-seite .abschnitt .anzahl').forEach(() => {});
  return weg.length;
}
"""

OFFEN_JS = """
() => {
  const knopfZu = document.querySelector('.bereich-zurueck');
  const titel = document.querySelector('.bereich-titel');
  titel.textContent = 'Rundschreiben und Werbung';
  const alle = document.createElement('button'); alle.type = 'button'; alle.className = 'knapp voll'; alle.style.margin = '10px 0 4px';
  alle.textContent = 'Alle abhaken';
  titel.after(alle);
  const zeilen = document.querySelectorAll('ul.eingang > li');
  zeilen.forEach((li) => {
    const doch = [...li.querySelectorAll(':scope > button.knapp')].find((b) => /persönlich/.test(b.textContent));
    const e = document.createElement('button'); e.type = 'button'; e.className = 'knapp'; e.textContent = 'Erledigt';
    if (doch) doch.before(e); else li.append(e);
  });
}
"""


async def entwurf(s, ansicht, name):
    """Der Entwurf: dieselbe Seite, per Skript so umgesetzt, wie sie nach der Änderung aussehen soll (nur Anordnung und Texte)."""
    for variante in ("a", "b"):
        if variante == "b" and ansicht != "neueste":
            continue
        await s.goto(s.url)
        await s.reload()
        await s.wait_for_timeout(1200)
        await s.get_by_role("button", name="Neueste zuerst" if ansicht == "neueste" else "Nach Dringlichkeit").click()
        await s.wait_for_timeout(900)
        await s.evaluate(SAMMEL_JS, [ansicht, variante])
        await s.screenshot(path=str(HIER / f"entwurf-{variante}-{ansicht}-{name}.png"), full_page=True)
    if ansicht == "dringlichkeit":
        await s.goto(s.url)
        await s.reload()
        await s.wait_for_timeout(1200)
        await s.get_by_role("button", name="Nach Dringlichkeit").click()
        await s.wait_for_timeout(900)
        await s.locator("button.sammel.satz").first.click()
        await s.wait_for_timeout(900)
        await s.evaluate(OFFEN_JS)
        await s.screenshot(path=str(HIER / f"entwurf-a-offen-{name}.png"), full_page=True)


async def main(vorsatz: str):
    speicher = Speicher(":memory:")
    beispiel.anlegen(speicher)
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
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
        for name, groesse in (("rechner", RECHNER),):
            k = await b.new_context(viewport=groesse, color_scheme="light", locale="de-DE", service_workers="block")
            await k.add_cookies([{"name": "__Host-sitzung", "value": sitzung, "domain": "localhost", "path": "/", "secure": True,
                                  "httpOnly": True, "sameSite": "Strict"}])
            s = await k.new_page()
            for ansicht, knopf in (("neueste", "Neueste zuerst"), ("dringlichkeit", "Nach Dringlichkeit")):
                await s.goto(adresse + "/#/eingang")
                await s.wait_for_timeout(1500)
                await s.get_by_role("button", name=knopf).click()
                await s.wait_for_timeout(1000)
                if vorsatz == "entwurf":
                    await entwurf(s, ansicht, name)
                    continue
                await s.screenshot(path=str(HIER / f"{vorsatz}-{ansicht}-{name}.png"), full_page=True)
            await k.close()
        await b.close()
    await runner.cleanup()


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1] if len(sys.argv) > 1 else "heute"))
