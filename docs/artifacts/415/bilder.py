"""Bilder für #415: Adressen beim Zusammenführen einzeln wählen, heute und in zwei Entwürfen, in der echten App mit erfundenen Daten.

Aufruf: python docs/artifacts/415/bilder.py (braucht die Abhängigkeiten der App und Playwright mit Chromium).
Die App läuft unverändert. „Heute“ sind echte Bildschirme; die Entwürfe setzt ein Skript an die Stelle der Karte bzw. der Adressen,
mit den Klassen und Farben der App. Alle Personen, Firmen, Adressen und Nachrichten sind erfunden (Endung `.example`).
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
JETZT = "2026-12-28T10:20:00+01:00"
PERSOENLICH, SUPPORT, PORTAL = "niko@berger-design.example", "support@berger-design.example", "berger-design@hilfe-portal.example"

HILFE = """
const m = (tag, k, ...t) => { const x = document.createElement(tag); if (k) x.className = k; x.append(...t); return x; };
const knopf = (text, haupt) => { const b = m('button', haupt ? 'knopf haupt' : 'knopf', text); b.type = 'button'; return b; };
const karte = () => document.querySelector('.vorschlaege .karte');
"""
STIL = """
body { font-family: -apple-system, "Liberation Sans", sans-serif; }
.wahl { list-style: none; margin: 6px 0 4px; padding: 0; }
.wahl li { display: flex; align-items: center; gap: 12px; min-height: 52px; border-top: 1px solid var(--linie, #e5e5ea); }
.wahl li:first-child { border-top: 0; }
.wahl .kasten { flex: none; width: 24px; height: 24px; border-radius: 6px; border: 2px solid var(--mu); display: grid; place-items: center;
  color: #fff; font-size: 16px; font-weight: 700; }
.wahl .an .kasten { background: var(--ac); border-color: var(--ac); }
.wahl .text { flex: 1 1 auto; min-width: 0; } .wahl .text b { display: block; font-weight: 500; overflow-wrap: anywhere; }
.wahl .text small { color: var(--mu); font-size: 14px; }
.wahl .aus .text b { color: var(--mu); }
.neu-satz { margin: 6px 0 0; font-size: 14px; color: var(--mu); }
.markiert { outline: 3px solid #F2A93B; outline-offset: 4px; border-radius: 10px; }
.zeile-mit { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
"""

# Entwurf A: in der Karte je Adresse ein Häkchen; Sammeladressen sind nach fester Regel nicht angehakt.
# Mit den Behebungen aus dem Kommentar: Name nur einmal, Claudes Satz ohne Nachrichtennummern, je Unterhaltung ein Beleg.
ENTWURF_A = """
const k = karte();
k.querySelector('b').replaceChildren('Niko Berger');
k.querySelectorAll('small.nebenzeile').forEach((x) => x.remove());
const zeile = (an, adresse, unter) => m('li', an ? 'an' : 'aus', m('span', 'kasten', an ? '✓' : ''),
  m('span', 'text', m('b', '', adresse), m('small', '', unter)));
const wahl = m('ul', 'wahl',
  zeile(true, '""" + PERSOENLICH + """', 'E-Mail · 1 Unterhaltung'),
  zeile(true, '""" + PORTAL + """', 'E-Mail · 1 Unterhaltung'),
  zeile(false, '""" + SUPPORT + """', 'Sammeladresse der Firma · bleibt eigener Kontakt'));
k.querySelector('b').after(m('p', 'neu-satz', 'Diese Adressen gehören zu Niko Berger:'), wahl);
const unsicher = k.querySelector('.unsicher');
if (unsicher) unsicher.textContent = 'Claude ist unsicher: Beide Mails drehen sich um dieselben Logo-Entwürfe, aber support@ ist eine Sammeladresse.';
const belege = k.querySelector('.belege');
if (belege) { const v = [...belege.querySelectorAll('a')]; const gesehen = new Set();
  v.forEach((a) => { if (gesehen.has(a.getAttribute('href'))) a.remove(); gesehen.add(a.getAttribute('href')); }); }
k.querySelector('.knoepfe').replaceChildren(knopf('Nein'), knopf('2 Adressen zusammenführen', true));
k.querySelector('.knoepfe').after(m('p', 'neu-satz', 'Nicht angehakte Adressen bleiben ein eigener Kontakt und werden mit Niko Berger nicht wieder vorgeschlagen.'));
"""

# Danach (Entwurf A): Niko Berger mit zwei Adressen; die Sammeladresse ist ein eigener Kontakt geblieben.
DANACH_A = """
for (const p of document.querySelectorAll('p.kennung')) if (p.textContent.includes('""" + SUPPORT + """')) p.remove();
const ueber = [...document.querySelectorAll('h2')].find((h) => h.textContent.startsWith('Unterhaltungen'));
if (ueber) { ueber.textContent = ueber.textContent.replace('3', '2');
  [...ueber.nextElementSibling.children].filter((x) => x.textContent.includes('Weitergeleitet: Logo')).forEach((x) => x.remove()); }
const gang = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
for (let n = gang.nextNode(); n; n = gang.nextNode()) n.nodeValue = n.nodeValue.replace('3 Unterhaltungen', '2 Unterhaltungen');
"""

# Entwurf B: an der Person je Adresse „Abtrennen“, auch für Adressen, die mit einer Zusammenführung kamen.
ENTWURF_B = """
for (const p of document.querySelectorAll('p.kennung')) {
  p.querySelectorAll('button').forEach((b) => b.closest('span:not(:first-child)')?.remove());
  p.classList.add('zeile-mit');
  p.append(m('span', '', knopf('Abtrennen')));
  if (p.textContent.includes('""" + SUPPORT + """')) p.classList.add('markiert');
}
const titel = [...document.querySelectorAll('h2')].find((h) => h.textContent.trim() === 'Kennungen');
if (titel) titel.nextElementSibling.append(m('p', 'neu-satz', 'Abtrennen macht aus der Adresse wieder einen eigenen Kontakt.'));
"""

# Entwurf B, nach dem Tipp: die Adresse ist weg, unten die Bestätigung mit „Rückgängig“ (Bedienkonzept BED-04).
ENTWURF_B_DANACH = DANACH_A + ENTWURF_B + """
const knopfZ = m('button', 'link', 'Rückgängig'); knopfZ.type = 'button';
const stelle = document.querySelector('.handgriff-hinweis') ?? document.body.appendChild(m('div', 'handgriff-hinweis'));
stelle.replaceChildren(m('span', 'text', 'support@berger-design.example ist wieder ein eigener Kontakt'), knopfZ);
"""

AUSSCHNITT = """() => {
  const oben = document.querySelector('.karte.zusammen').getBoundingClientRect().top - 12;
  const titel = [...document.querySelectorAll('h2')].find((h) => h.textContent.trim() === 'Kennungen');
  let unten = titel.nextElementSibling.getBoundingClientRect().bottom + 12;
  const hinweis = document.querySelector('.handgriff-hinweis');
  if (hinweis && hinweis.childElementCount) {
    hinweis.style.cssText = 'position:absolute; top:' + (unten + 4) + 'px; bottom:auto';
    unten = hinweis.getBoundingClientRect().bottom + 12;
  }
  return { x: 0, y: oben, width: document.documentElement.clientWidth, height: unten - oben };
}"""


def anlegen() -> tuple[Speicher, int, int]:
    """Der Beispielmonat und dazu Niko Berger: eine persönliche Adresse, eine Sammeladresse und eine Helpdesk-Adresse der Firma.
    Sammel- und Helpdesk-Adresse sind schon eine Person; mit der persönlichen Adresse bilden sie einen offenen Vorschlag,
    zu dem Claude unsicher ist. Antwort: (Speicher, Vorschlag, Nummer der bleibenden Person)."""
    s = Speicher(":memory:")
    beispiel.anlegen(s)
    konto = s.db.execute("SELECT id FROM konten WHERE kanal = 'mail' ORDER BY id").fetchone()[0]
    ich = {"art": "mail", "wert": beispiel.ICH_ARBEIT, "name": beispiel.ICH}
    nummer = iter(range(1, 100))

    def mail(von, text, faden, zeit, betreff, ausgehend=False):
        andere = {"art": "mail", "wert": von, "name": "Niko Berger"}
        return s.rohnachricht_aufnehmen(konto, {
            "kennung": f"<niko-{next(nummer)}@berger-design.example>", "unterhaltung": {"kennung": faden, "titel": betreff, "art": "direkt"},
            "zeit": zeit, "von": ich if ausgehend else andere, "an": [andere if ausgehend else ich], "betreff": betreff, "text": text})["nachricht"]

    a = mail(PERSOENLICH, "Hallo Robin, anbei die drei Entwürfe für das Logo.\n\nNiko", "niko-logo", "2026-12-10T09:12:00+01:00", "Logo-Entwürfe")
    b1 = mail(SUPPORT, "Ihre Anfrage ist eingegangen. Wir melden uns.", "niko-anfrage", "2026-12-12T08:30:00+01:00", "Ihre Anfrage")
    b2 = mail(SUPPORT, "Weitergeleitet: Logo-Entwürfe", "niko-anfrage", "2026-12-12T08:41:00+01:00", "Ihre Anfrage", ausgehend=True)
    mail(PORTAL, "Neue Antwort zu Ihrer Anfrage.", "niko-portal", "2026-12-14T15:02:00+01:00", "Neue Antwort")
    sammel = s.db.execute("SELECT person_id FROM kennungen WHERE wert = ?", (SUPPORT,)).fetchone()[0]
    s.kennung_zuordnen(sammel, {"art": "mail", "wert": PORTAL})
    (v,) = [v for v in s.vorschlaege(fuer_claude=True) if v["personen"][0]["name"] == "Niko Berger"]
    # Wie im Bildschirmfoto des Betreibers: Claudes Satz nennt Nachrichtennummern, zwei Belege liegen in derselben Unterhaltung.
    s.vorschlag_beurteilen(v["id"], "zweifel", f"In {b2} und {a} geht es um dieselben Logo-Entwürfe, aber support@ ist eine Sammeladresse.",
                           [a, b1, b2])
    bleibt = s.db.execute("SELECT person_id FROM kennungen WHERE wert = ?", (PERSOENLICH,)).fetchone()[0]
    return s, v["id"], bleibt


async def main() -> None:
    speicher, vorschlag, person = anlegen()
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

        async def bild(name: str, weg: str, bau: str = "", ausschnitt: str = "") -> None:
            k = await b.new_context(viewport=HANDY, device_scale_factor=2, color_scheme="light", locale="de-DE", timezone_id="Europe/Berlin",
                                    service_workers="block", bypass_csp=True)
            await k.add_cookies([{"name": "__Host-sitzung", "value": sitzung, "domain": "localhost", "path": "/", "secure": True,
                                  "httpOnly": True, "sameSite": "Strict"}])
            s = await k.new_page()
            await s.clock.set_fixed_time(datetime.fromisoformat(JETZT))
            await s.goto(adresse + weg)
            await s.wait_for_timeout(1500)
            await s.add_style_tag(content=STIL)
            if bau:
                await s.evaluate("() => {" + HILFE + bau + "}")
            await s.wait_for_timeout(200)
            if ausschnitt:
                await s.locator(ausschnitt).first.screenshot(path=str(HIER / f"{name}.png"))
            else:  # ganze Seite als hohes Fenster, damit Leiste und Hinweis unten stehen wie am Handy
                hoehe = await s.evaluate("() => document.documentElement.scrollHeight")
                await s.set_viewport_size({"width": HANDY["width"], "height": hoehe})
                await s.wait_for_timeout(300)
                # dazu der Ausschnitt, um den es geht: vom Kasten „zusammengeführt“ bis zu den Kennungen, samt Hinweis darunter
                rahmen = await s.evaluate(AUSSCHNITT)
                await s.screenshot(path=str(HIER / f"{name}-ausschnitt.png"), clip=rahmen)
            await k.close()

        await bild("heute-karte", "/#/personen", ausschnitt=".vorschlaege")
        await bild("a-karte", "/#/personen", ENTWURF_A, ausschnitt=".vorschlaege")
        speicher.vorschlag_entscheiden(vorschlag, True, ziel=person)  # heute: „Ja, dieselbe Person“ übernimmt alle drei Adressen
        await bild("heute-person", f"/#/personen/{person}")
        await bild("a-danach", f"/#/personen/{person}", DANACH_A)
        await bild("b-person", f"/#/personen/{person}", ENTWURF_B)
        await bild("b-danach", f"/#/personen/{person}", ENTWURF_B_DANACH)
        await b.close()
    await runner.cleanup()


if __name__ == "__main__":
    asyncio.run(main())
