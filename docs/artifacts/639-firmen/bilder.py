"""Bilder für #639: die Ansicht „Firmen“ unter People, heute und in zwei Entwürfen, in der echten App mit erfundenen Daten.

Aufruf: python docs/artifacts/639-firmen/bilder.py (braucht die Abhängigkeiten der App und Playwright mit Chromium).
Die App läuft unverändert. „Heute“ sind echte Bildschirme; die Entwürfe stellt ein Skript aus den Teilen der echten Seite um,
mit den Klassen und Farben der App. Grundlage ist Entwurf A aus #636 (gewählt, noch nicht gebaut): Personen zuerst,
Aufräumen hinter „Zuordnungen prüfen“. Alle Firmen, Personen, Adressen und Nachrichten sind erfunden (Endung `.example`).
"""
import asyncio
import socket
import sys
from datetime import date, datetime, timedelta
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
JETZT = "2026-11-30T10:20:00+01:00"  # der Tag nach dem Beispielmonat, damit „zuletzt“ nah wirkt

# Weitere erfundene Ansprechpartner, je eine Mail an „Mail Büro“: (Name, Adresse, Tag im Monat, Uhrzeit, Betreff, Text).
MAILS = (
    ("Tim Brückner", "tim.brueckner@steuerberatung-voss.example", 26, "09:12", "Stunden der Aushilfe Dezember",
     "Hallo Herr Keller, für die Lohnabrechnung Dezember brauche ich bis 3.12. die Stunden der Aushilfe.\n\n"
     "Viele Grüße\nTim Brückner\nLohnbuchhaltung · Steuerberatung Voss"),
    ("Sabine Kraft", "s.kraft@steuerberatung-voss.example", 22, "11:40", "Jahresabschluss 2025: Kontoauszüge",
     "Guten Tag, für den Jahresabschluss fehlen noch die Kontoauszüge Oktober und November. Frist ist der 15. Januar.\n\n"
     "Sabine Kraft\nSekretariat · Steuerberatung Voss"),
    ("Maren Albrecht", "maren.albrecht@albrecht-holzbau.example", 16, "14:05", "Abschlagsrechnung Lindenhof",
     "Hallo Robin, anbei die erste Abschlagsrechnung zum Dachstuhl Lindenhof.\n\nMaren Albrecht\nBüro · Albrecht Holzbau GmbH"),
    ("Leni Hofmann", "leni.hofmann@buero-keller.example", 28, "08:30", "Urlaubsplanung Januar",
     "Hi Robin, ich trage mich für den 5. bis 9. Januar ein, passt das?\n\nLeni"),
)

HILFE = """
const m = (tag, k, ...t) => { const x = document.createElement(tag); if (k) x.className = k; x.append(...t); return x; };
const seite = document.querySelector('.personen-seite');
const teil = (k) => seite.querySelector(k);
const titel = [...seite.querySelectorAll('h2')];
const knopf = (text, haupt) => { const b = m('button', 'knopf' + (haupt ? ' haupt' : ''), text); b.type = 'button'; return b; };
// Umschalter „Personen | Firmen“ wie die Ansichtswahl der Inbox (#357), hier über der Liste von People.
const umschalter = (wahl) => m('div', 'ansicht', ...['Personen', 'Firmen'].map((w) => {
  const b = knopf(w); b.setAttribute('aria-pressed', String(w === wahl)); return b; }));
// Die Zeile aus Entwurf A von #636.
const zuordnung = (klein, zahl) => m('a', 'zuordnung', m('span', 'text', m('b', '', 'Zuordnungen prüfen'), m('small', '', klein)),
  ...(zahl ? [m('span', 'zahl', zahl)] : []), m('span', 'pfeil', '›'));
const zeile = (name, klein, marke) => m('li', '', m('a', '', m('b', '', name), ...(marke ? [' ', m('span', 'marke', marke)] : []),
  m('small', 'nebenzeile', klein)));
const liste = (...z) => m('ul', 'personenliste', ...z);
// Beide Listen alphabetisch (PO 29.12.2026): nach dem Namen, wie er dasteht, in deutscher Ordnung.
const abc = () => seite.querySelectorAll('.personenliste').forEach((u) => [...u.children]
  .sort((x, y) => x.querySelector('b').textContent.localeCompare(y.querySelector('b').textContent, 'de')).forEach((li) => u.append(li)));
// Die Liste der Firmen, nach deinem Bezug gruppiert, in jeder Gruppe alphabetisch.
const firmen = () => [
  m('h2', '', 'Beteiligt'),
  liste(zeile('Beirat Lindenau', 'Karin Oswald und 2 weitere · zuletzt 15. Nov.'),
        zeile('Büro Keller', 'Leni Hofmann, Paul Frank · zuletzt vor 2 Tagen')),
  m('h2', '', 'Dienstleister'),
  liste(zeile('Albrecht Holzbau', 'Jonas Albrecht, Maren Albrecht · zuletzt 16. Nov.'),
        zeile('Steuerberatung Voss', 'Dr. Helene Voss, Tim Brückner, Sabine Kraft · zuletzt vor 4 Tagen', 'Wartet auf dich'),
        zeile('Yilmaz Elektro', 'Mehmet Yilmaz · zuletzt 6. Nov.')),
];
const ZUORDNUNG = ['1 Firma angelegt, 1 Frage', '1'];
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
.personen-seite .ansicht { display: flex; flex-wrap: wrap; gap: 8px; margin: 4px 0 12px; }
.personen-seite .ansicht.bezug button { flex: 1 1 40%; }
.personen-seite .ansicht button { flex: 1; min-height: 44px; padding: 8px 12px; font: inherit; font-weight: 600; color: var(--ac);
  background: transparent; border: 1px solid var(--tint); border-radius: 14px; }
.personen-seite .ansicht button[aria-pressed="true"] { background: var(--tint); }
.zurueck-neu { display: inline-flex; align-items: center; min-height: 44px; color: var(--ac); font-weight: 600; text-decoration: none; }
.leise-neu { margin: 2px 0 10px; font-size: 15px; color: var(--mu); }
.firma-zeile { display: flex; align-items: center; gap: 10px; margin: 0 0 6px; padding: 10px 14px; min-height: 44px; border-radius: 14px;
  background: var(--tint); color: inherit; text-decoration: none; }
.firma-zeile .text { flex: 1 1 auto; } .firma-zeile b { color: var(--ac); } .firma-zeile small { color: var(--mu); font-size: 14px; }
.firma-zeile .pfeil { font-size: 20px; color: var(--mu); }
.knoepfe-neu { display: flex; justify-content: flex-end; gap: 10px; margin-top: 10px; }
.plus-neu { position: fixed; right: 18px; bottom: 104px; width: 56px; height: 56px; border-radius: 99px; border: 0; background: var(--ac);
  color: #fff; font-size: 30px; line-height: 1; box-shadow: 0 6px 18px rgba(0,0,0,.18); }
.claude-kopf { margin: 0 0 6px; font-weight: 700; }
.verweis-neu { color: var(--ac); font-size: 14px; white-space: nowrap; }
.karte p { margin: 0 0 8px; } .karte p:last-child { margin-bottom: 0; }
"""

# Grundlage aller Entwürfe: Entwurf A aus #636, Personen zuerst, Aufräumen hinter einer Zeile.
GRUNDLAGE = """
['.vorschlaege', '.zusammengefuehrt', '.verschieden'].forEach((k) => teil(k)?.remove());
titel.find((h) => h.textContent === 'Alle')?.remove();
"""

# Entwurf A (Empfehlung): Umschalter „Personen | Firmen“ über der Liste.
A_PERSONEN = GRUNDLAGE + """
seite.querySelector('h1').after(umschalter('Personen'));
teil('#personen-suche').after(zuordnung(...ZUORDNUNG));
abc();
"""
A_FIRMEN = GRUNDLAGE + """
seite.querySelector('h1').after(umschalter('Firmen'));
const suche = teil('#personen-suche'); suche.placeholder = 'Firma suchen'; suche.setAttribute('aria-label', 'Firma suchen');
teil('.personenliste').replaceWith(m('div', '', ...firmen()));
suche.after(zuordnung(...ZUORDNUNG));
const plus = m('button', 'plus-neu', '+'); plus.setAttribute('aria-label', 'Firma anlegen'); document.body.append(plus);
"""
# Die Seite einer Firma (gleich in A und B).
FIRMA = """
const belegt = (text, ...belege) => m('p', '', text, ...belege.flatMap((b) => [' ', m('a', 'verweis-neu', b)]));
const z = (name, klein, marke) => zeile(name, klein, marke);
seite.replaceChildren(
  m('a', 'zurueck-neu', '‹ People'),
  m('h1', '', 'Steuerberatung Voss'),
  m('p', 'leise-neu', 'Dienstleister · steuerberatung-voss.example'),
  m('div', 'karte', m('p', 'claude-kopf', '✦ Was gerade läuft'),
    belegt('Lohn Dezember: Tim Brückner braucht bis 3. Dezember die Stunden der Aushilfe.', 'Mail vom 26. Nov.'),
    belegt('Jahresabschluss 2025: Es fehlen die Kontoauszüge Oktober und November, Frist 15. Januar.', 'Mail vom 22. Nov.'),
    m('p', 'klein leise', 'Von Claude. Dr. Helene Voss ist „Nicht für Claude“, ihre Nachrichten fehlen hier.')),
  m('h2', '', 'Ansprechpartner'),
  liste(z('Dr. Helene Voss', 'Steuerberaterin · zuletzt 10. Nov., Mail'),
        z('Tim Brückner', 'Lohnbuchhaltung · zuletzt vor 4 Tagen, Mail', 'Wartet auf dich'),
        z('Sabine Kraft', 'Sekretariat · zuletzt 22. Nov., Mail')),
  m('div', 'knoepfe-neu', knopf('Person hinzufügen')),
  m('h2', '', 'Vorgänge'),
  m('div', 'karte', m('p', '', m('span', 'marke vorgang', 'Jahresabschluss 2025'), ' ', m('span', 'marke vorgang', 'Lohn Dezember'))),
  m('h2', '', 'Zuletzt'),
  liste(z('Stunden der Aushilfe Dezember', 'Tim Brückner · Mail · vor 4 Tagen'),
        z('Jahresabschluss 2025: Kontoauszüge', 'Sabine Kraft · Mail · 22. Nov.'),
        z('Umsatzsteuer-Voranmeldung Oktober', 'Dr. Helene Voss · Mail · 10. Nov.')),
  m('h2', '', 'Dein Bezug'),
  m('div', 'ansicht bezug', ...['Beteiligt', 'Dienstleister', 'Kunde', 'Sonstiges'].map((w) => {
    const b = knopf(w); b.setAttribute('aria-pressed', String(w === 'Dienstleister')); return b; })),
  m('h2', '', 'Adressen der Firma'),
  m('div', 'karte', m('p', '', 'steuerberatung-voss.example'),
    m('p', 'klein leise', 'Schreibt jemand Neues von dieser Adresse, ordnet Claude ihn der Firma zu. Ist es nicht klar, fragt Claude.')),
);
window.scrollTo(0, 0);
"""
# Ansicht „Zuordnungen“: oben die Frage „Eine Firma?“ für den unklaren Fall, darunter, was Claude selbst angelegt hat (PO 29.12.2026:
# „Wenn es klar ist, soll Claude zusammenlegen!“), mit Rückgängig, wie bei den zusammengeführten Personen (#361).
VORSCHLAG = """
seite.replaceChildren(
  m('a', 'zurueck-neu', '‹ People'),
  m('h1', '', 'Zuordnungen'),
  m('p', 'leise-neu', 'Hier prüfst du, wen Claude für dieselbe Person hält, wer zu einer Firma gehört, und nimmst Zuordnungen zurück.'),
  m('h2', '', 'Eine Firma? · 1'),
  m('div', 'karte', m('p', '', m('b', '', 'Beirat Lindenau')),
    m('p', '', 'Karin Oswald und Uwe Brandt schreiben von lindenau-online.example.'),
    m('p', 'grund', 'Unklar: Die Adresse kann auch ein Mailanbieter sein. Beide Signaturen nennen „Beirat Lindenau“.'),
    m('p', 'belege', m('a', 'verweis-neu', 'Mail vom 3. Nov.'), ' ', m('a', 'verweis-neu', 'Mail vom 15. Nov.')),
    m('p', 'klein leise', 'Dein Bezug: Beteiligt (änderbar)'),
    m('div', 'knoepfe-neu', knopf('Nein'), knopf('Firma anlegen', true))),
  m('h2', '', 'Firma angelegt · letzte 14 Tage · 1'),
  m('div', 'karte', m('p', '', m('b', '', 'Albrecht Holzbau'), ' ', m('span', 'marke', '✦ von Claude')),
    m('p', '', 'Jonas Albrecht (Inhaber) und Maren Albrecht (Büro), heute angelegt als Dienstleister.'),
    m('p', 'grund', 'Warum: gleiche Adresse albrecht-holzbau.example, beide Signaturen nennen „Albrecht Holzbau GmbH“.'),
    m('p', 'belege', m('a', 'verweis-neu', 'Mail vom 2. Nov.'), ' ', m('a', 'verweis-neu', 'Mail vom 16. Nov.')),
    m('div', 'knoepfe-neu', knopf('Rückgängig'))),
  m('h2', '', 'Dieselbe Person?'),
  m('p', 'klein leise', 'Keine offenen Fragen.'),
);
"""
# Die Seite einer Person, oben die Firmen, zu denen sie gehört (hier zwei).
PERSON = """
const kopf = seite.querySelector('h1');
const firma = (name, rolle) => m('a', 'firma-zeile', m('span', 'text', m('b', '', name), m('small', '', rolle)), m('span', 'pfeil', '›'));
kopf.after(firma('Albrecht Holzbau', 'Inhaber'), firma('Holzbau-Innung Lindenau', 'Vorstand'));
"""

# Entwurf B (Alternative für die Firmen-Ansicht): derselbe Umschalter, eine Liste ohne Gruppen, alphabetisch, der Bezug in der Zeile.
B_FIRMEN = GRUNDLAGE + """
seite.querySelector('h1').after(umschalter('Firmen'));
const suche = teil('#personen-suche'); suche.placeholder = 'Firma suchen'; suche.setAttribute('aria-label', 'Firma suchen');
teil('.personenliste').replaceWith(liste(
  zeile('Albrecht Holzbau', 'Dienstleister · Jonas Albrecht, Maren Albrecht · zuletzt 16. Nov.'),
  zeile('Beirat Lindenau', 'Beteiligt · Karin Oswald und 2 weitere · zuletzt 15. Nov.'),
  zeile('Büro Keller', 'Beteiligt · Leni Hofmann, Paul Frank · zuletzt vor 2 Tagen'),
  zeile('Steuerberatung Voss', 'Dienstleister · Dr. Helene Voss, Tim Brückner, Sabine Kraft · zuletzt vor 4 Tagen', 'Wartet auf dich'),
  zeile('Yilmaz Elektro', 'Dienstleister · Mehmet Yilmaz · zuletzt 6. Nov.')));
suche.after(zuordnung(...ZUORDNUNG));
const plus = m('button', 'plus-neu', '+'); plus.setAttribute('aria-label', 'Firma anlegen'); document.body.append(plus);
"""

def anlegen() -> tuple[Speicher, dict]:
    """Der Beispielmonat, dazu weitere Ansprechpartner der erfundenen Firmen mit je einer Mail."""
    s = Speicher(":memory:")
    welt = beispiel.anlegen(s)
    start = date.fromisoformat(beispiel.ERSTER_TAG)
    for nr, (name, adresse, tag, uhr, betreff, text) in enumerate(MAILS, 1):
        domain = adresse.split("@")[1]
        zeit = (start + timedelta(days=tag - 2)).isoformat() + f"T{uhr}:00+01:00"
        s.rohnachricht_aufnehmen(welt["konten"]["mail-arbeit"], {
            "kennung": f"<firma{nr}@{domain}>", "unterhaltung": {"kennung": f"faden:firma{nr}", "titel": betreff, "art": "direkt"},
            "zeit": zeit, "von": {"art": "mail", "wert": adresse, "name": name},
            "an": [{"art": "mail", "wert": beispiel.ICH_ARBEIT, "name": beispiel.ICH}],
            "betreff": betreff, "text": text, "original": f"INBOX/firma{nr}", "anhaenge": [], "termin_kennung": ""})
    return s, welt


async def main() -> None:
    speicher, welt = anlegen()
    jonas = welt["personen"]["Jonas Albrecht"]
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

        async def bild(name: str, pfad: str, bau: str = "", lang: bool = False) -> str:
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

        print(await bild("heute-people", "/#/personen"))
        print(await bild("heute-person", f"/#/personen/{jonas}"))
        await bild("a-personen", "/#/personen", A_PERSONEN)
        await bild("a-firmen", "/#/personen", A_FIRMEN)
        await bild("a-firma", "/#/personen", FIRMA, lang=True)
        await bild("a-zuordnungen", "/#/personen", VORSCHLAG, lang=True)
        await bild("a-person", f"/#/personen/{jonas}", PERSON)
        await bild("b-firmen", "/#/personen", B_FIRMEN)
        await b.close()
    await runner.cleanup()


if __name__ == "__main__":
    asyncio.run(main())
