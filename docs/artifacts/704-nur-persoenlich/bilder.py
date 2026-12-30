"""Bilder für #704: Die Inbox nur für persönliche Kommunikation, heute und in zwei Entwürfen, in der echten App mit erfundenen Daten.

Aufruf: python docs/artifacts/704-nur-persoenlich/bilder.py (braucht die Abhängigkeiten der App und Playwright mit Chromium).
Die App läuft unverändert. „Heute“ sind echte Bildschirme; die Entwürfe stellt ein Skript in der echten Seite um, mit den Klassen
und Farben der App. Alle Personen, Adressen und Nachrichten sind erfunden (tests/beispiel.py, Endung `.example`), auch die
Sicherheitsmeldung und die TAN-SMS, die hier für die beiden Fälle aus dem Auftrag stehen.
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
JETZT = "2026-12-29T19:10:00+01:00"

# Namen der Absender, die nach dem Grundsatz automatisch sind (in den erfundenen Daten); die Entwürfe nehmen ihre Zeilen heraus.
AUTOMATISCH = ("Kontoschutz", "SignDienst", "Paketbote", "Stadtwerke", "Projektraum", "Buchhandlung", "Stadtbücherei", "Kalender")


def anlegen() -> Speicher:
    """Der Beispielmonat ab 2.12., dazu eine Sicherheitsmeldung und eine TAN-SMS am 29.12., bewertet wie im Auftrag gezeigt."""
    s = Speicher(":memory:")
    angelegt = beispiel.anlegen(s, "2026-12-02")
    mail, sms = angelegt["konten"]["mail-privat"], angelegt["konten"]["imessage"]
    meldung = s.rohnachricht_aufnehmen(mail, {
        "kennung": "<sicherheit.1@kontoschutz.example>", "unterhaltung": {"kennung": "faden:sicherheit", "titel": "Sicherheitshinweis: neues vertrautes Gerät", "art": "automatisch"},
        "zeit": "2026-12-29T18:30:00+01:00", "von": {"art": "mail", "wert": "no-reply@kontoschutz.example", "name": "Kontoschutz"},
        "an": [{"art": "mail", "wert": beispiel.ICH_PRIVAT, "name": beispiel.ICH}], "betreff": "Sicherheitshinweis: neues vertrautes Gerät",
        "text": "Ein neues vertrautes Gerät wurde deinem Konto hinzugefügt. Warst du das, ist nichts zu tun.", "original": "INBOX/sicherheit.1"})
    for nr, (uhr, tan) in enumerate((("18:49", "482913"), ("18:51", "730264")), 1):
        s.rohnachricht_aufnehmen(sms, {
            "kennung": f"imessage-chat-signdienst:{nr}", "unterhaltung": {"kennung": "imessage-chat-signdienst", "titel": "", "art": "direkt",
                                                                           "beteiligte": [{"art": "imessage", "wert": "SignDienst", "name": ""}]},
            "zeit": f"2026-12-29T{uhr}:00+01:00", "richtung": "eingehend", "von": {"art": "imessage", "wert": "SignDienst", "name": ""},
            "an": [{"art": "telefon", "wert": beispiel.ICH_TELEFON, "name": beispiel.ICH}], "text": f"Ihre SignDienst TAN: {tan}"})
    nr = meldung["unterhaltung"]
    belege = [n["id"] for n in s.nachrichten(nr, anzahl=20)["nachrichten"]]
    s.bewertung_setzen(nr, {"kurzfassung": "Kontoschutz: neues vertrautes Gerät am 29.12. um 18:30; nur prüfen, falls du das nicht warst.",
                            "einschaetzung": "meldung_braucht_dich", "wichtig": False, "grund": "erfunden", "kernpunkte": []}, belege)
    return s


STIL = """
body { font-family: -apple-system, "Liberation Sans", sans-serif; }
.e-ort { display: flex; align-items: center; gap: 12px; width: 100%; margin: 4px 0 14px; padding: 12px 14px; text-align: left; font: inherit;
  color: var(--ink); background: var(--sf); border: 1px solid var(--li); border-radius: 14px; }
.e-ort .inhalt { display: flex; flex-direction: column; gap: 2px; flex: 1; }
.e-ort small { color: var(--mu); font-size: 14px; }
.e-ort .anzahl { color: var(--mu); }
.e-satz { margin: 0 2px 10px; font-size: 14px; color: var(--mu); }
"""

# Entwurf: aus der Inbox fällt alles Automatische, das Band oben und der Block „Gesammelt“.
NUR_PERSOENLICH = """
const auto = %s;
document.querySelectorAll('.alarm').forEach((x) => x.remove());
document.querySelectorAll('ul.eingang > li').forEach((li) => { if (auto.some((a) => li.textContent.includes(a))) li.remove(); });
const ges = [...document.querySelectorAll('h2.abschnitt')].find((h) => h.textContent.includes('Gesammelt'));
if (ges) { let x = ges.nextElementSibling; while (x && x.matches('button.sammel')) { const n = x.nextElementSibling; x.remove(); x = n; } ges.remove(); }
document.querySelectorAll('nav a[href="#/eingang"] b.neu').forEach((b) => { b.textContent = '1'; });
""" % repr(list(AUTOMATISCH))

# In beiden Entwürfen zählt die Inbox nur Persönliches (hier bleibt Ida); in der Suche ist „Suche“ gewählt.
NAV_ENTWURF = """
document.querySelectorAll('nav a[href="#/eingang"] b.neu').forEach((b) => { b.textContent = '1'; });
"""
NAV_SUCHE = """
const ein = document.querySelector('nav a[href="#/eingang"]'), su = document.querySelector('nav a[href="#/suche"]');
if (ein && su) { ein.removeAttribute('aria-current'); su.setAttribute('aria-current', 'page'); }
"""

# Möglichkeit A: Automatisches nur über die Suche, hier mit dem Suchwort „TAN“.
SUCHE_TAN = """
const f = document.querySelector('#suchwort'); f.value = 'TAN'; f.dispatchEvent(new Event('input', { bubbles: true }));
await new Promise((r) => setTimeout(r, 1200));
""" + NAV_ENTWURF

# Möglichkeit B: auf der leeren Suchseite oben ein eigener Ort „Automatisches“, nicht gezählt, ohne Punkt.
SUCHE_ORT = """
const f = document.querySelector('#suchwort');
const ort = document.createElement('button'); ort.type = 'button'; ort.className = 'e-ort';
ort.innerHTML = '<span class="inhalt"><b>Automatisches</b><small>Codes, Sicherheitsmeldungen, Rundschreiben, Bestätigungen</small></span>'
  + '<span class="anzahl">%d ›</span>';
f.after(ort);
const satz = document.createElement('p'); satz.className = 'e-satz';
satz.textContent = 'Was die Regeln als automatisch erkennen, steht hier statt in der Inbox.';
ort.after(satz);
""" + NAV_ENTWURF.replace('%', '%%')

# Möglichkeit B, geöffnet: die heutige Sammelliste mit neuem Titel, oben die Sicherheitsmeldung und die TAN-SMS, ohne „Braucht dich“.
ORT_OFFEN = """
const zeilen = [...document.querySelectorAll('ul.eingang > li')].filter((li) => ['SignDienst', 'Kontoschutz'].some((a) => li.textContent.includes(a)));
zeilen.forEach((li) => li.querySelectorAll('.marke-braucht').forEach((m) => m.remove()));
const html = zeilen.map((li) => li.outerHTML);
document.querySelector('button.sammel').click();
await new Promise((r) => setTimeout(r, 1500));
const ul = document.querySelector('ul.eingang');
ul.insertAdjacentHTML('afterbegin', html.join(''));
const vorbild = [...ul.children].slice(html.length).find((li) => li.querySelector(':scope > button.knapp'));
const knoepfe = vorbild ? [...vorbild.querySelectorAll(':scope > button.knapp')] : [];
[...ul.children].slice(0, html.length).forEach((li) => knoepfe.forEach((k) => li.append(k.cloneNode(true))));
[...document.querySelectorAll('ul.eingang span')].filter((m) => m.textContent.trim() === 'Braucht dich').forEach((m) => m.remove());
document.activeElement && document.activeElement.blur();
const h = document.querySelector('h1'); if (h) h.textContent = 'Automatisches';
const unter = [...document.querySelectorAll('h2, h3')].find((x) => x.textContent.includes('Rundschreiben'));
if (unter) unter.remove();
const zurueck = [...document.querySelectorAll('main a, main button')].find((a) => a.textContent.trim().endsWith('Eingang'));
if (zurueck) zurueck.textContent = zurueck.textContent.replace('Eingang', 'Suche');
""" + NAV_ENTWURF + NAV_SUCHE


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
    async with async_playwright() as pw:
        b = await pw.chromium.launch()

        async def bild(name: str, ziel: str = "#/eingang", bau: str = "", warten: str = "h2, .eingang", ganz: bool = True) -> None:
            k = await b.new_context(viewport=HANDY, device_scale_factor=2, color_scheme="light", locale="de-DE", timezone_id="Europe/Berlin",
                                    service_workers="block", bypass_csp=True)
            await k.add_cookies([{"name": "__Host-sitzung", "value": sitzung, "domain": "localhost", "path": "/", "secure": True,
                                  "httpOnly": True, "sameSite": "Strict"}])
            s = await k.new_page()
            await s.clock.set_fixed_time(datetime.fromisoformat(JETZT))
            await s.goto(f"{adresse}/{ziel}")
            await s.locator(warten).first.wait_for()
            await s.wait_for_timeout(900)
            await s.add_style_tag(content=STIL)
            if bau:
                await s.evaluate("async () => {" + bau + "}")
            await s.wait_for_timeout(300)
            if ganz:  # Seite so hoch wie ihr Inhalt, damit die Leiste unten unten steht und keine Zeile verdeckt
                hoch = await s.evaluate("() => document.documentElement.scrollHeight")
                await s.set_viewport_size({"width": HANDY["width"], "height": max(HANDY["height"], hoch)})
                await s.wait_for_timeout(200)
            breit = await s.evaluate("() => document.documentElement.scrollWidth - innerWidth")
            print(f"{name}: {breit} px zu breit")
            await s.screenshot(path=str(HIER / f"{name}.png"))
            await k.close()

        for auftrag in AUFTRAEGE:
            await bild(*auftrag)
        await b.close()
    await runner.cleanup()


AUFTRAEGE = [
    ("heute-handy",),
    ("entwurf-inbox", "#/eingang", NUR_PERSOENLICH),
    ("a-suche", "#/suche", SUCHE_TAN, "#suchwort"),
    ("b-suche", "#/suche", SUCHE_ORT % 10, "#suchwort"),
    ("b-offen", "#/eingang", ORT_OFFEN),
]

if __name__ == "__main__":
    if sys.argv[1:]:
        AUFTRAEGE = [a for a in AUFTRAEGE if a[0] in sys.argv[1:]]
    asyncio.run(main())
