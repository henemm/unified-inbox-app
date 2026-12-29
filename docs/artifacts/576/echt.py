"""Belegbilder für #576: die gebaute Karte „Heute dran“ in der echten App (mit erfundenen Daten, Uhr fest auf 14:20), in der echten App mit erfundenen Daten.

Aufruf: python docs/artifacts/564/bilder.py (braucht die Abhängigkeiten der App und Playwright mit Chromium).
Die App läuft unverändert; ihr Überblick kommt aus HEUTE, die Alternativen setzt ein Skript an die Stelle der Karte, mit den
Klassen und Farben der App. Alle Personen, Firmen und Nachrichten sind erfunden. Der Tag im Bild ist Donnerstag, 19.11.2026.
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

TAG = "2026-11-19"
HANDY = {"width": 390, "height": 760}
JONAS = {"art": "mail", "wert": beispiel.JONAS_MAIL, "name": "Jonas Albrecht"}
MEHMET = {"art": "telefon", "wert": beispiel.MEHMET_TELEFON, "name": "Mehmet Yilmaz"}
ICH = {"art": "mail", "wert": beispiel.ICH_ARBEIT, "name": beispiel.ICH}

HEUTE = [("Wesentliches seit gestern", ["Ida hat den Saal für Papas 70. angezahlt.", "Die Bestellung der Buchhandlung liegt in der Abholstation."]),
         ("Wartet auf dich", ["Jonas Albrecht braucht bis heute Abend die Freigabe der Mehrkosten."])]

# Kurzfassungen, wie Claude sie beim Eingang schreibt: Anfang des letzten Nachrichtentexts → (Satz, Einschätzung, wichtig, Kernpunkte)
BEWERTUNGEN = {
    "Können Sie mir die Mehrkosten": ("Braucht bis heute Abend die Freigabe der Mehrkosten für die Gauben.", "wartet_auf_dich", True,
                                      [{"art": "frist", "text": "Mehrkosten für die Gauben freigeben", "datum": TAG}]),
    "Bis zur Begehung": ("Fragt nach den Maßen der Gauben für den Leitungsplan.", "wartet_auf_dich", True, [{"art": "frage", "text": "Maße der Gauben"}]),
    "Hallo Robin, ich besetze": ("Fragt, ob du diese Woche Zeit für ein Gespräch hast.", "wartet_auf_dich", False, [{"art": "frage", "text": "Gespräch diese Woche"}]),
    "Danke fürs Einrichten": ("Bedankt sich, der Router läuft.", "zur_kenntnis", False, []),
}

HILFE = """
const m = (tag, k, ...t) => { const x = document.createElement(tag); if (k) x.className = k; x.append(...t); return x; };
const kopf = (titel, rechts) => m('div', 'kartenkopf', m('h2', '', titel), m('span', 'neu-rechts', rechts || ''));
const zeile = (marke, art, text, quelle) => m('li', 'neu-zeile', m('span', 'neu-text', m('b', '', text), m('small', '', quelle)),
  marke ? m('span', art, marke) : '', m('span', 'neu-pfeil', '›'));
const liste = (...z) => m('ul', 'neu-liste', ...z);
const satz = (text, quelle) => m('li', 'neu-satz', text + ' ', m('small', '', quelle));
const knoepfe = (...k) => m('div', 'neu-knoepfe', ...k.map(([t, voll]) => m('button', voll ? 'knapp voll' : 'knapp', t)));
const links = (...l) => m('p', 'karten-links', ...l.map((t) => { const a = m('a', '', t); a.href = '#'; return a; }));
const setzen = (...teile) => { const o = document.querySelector('.eingang-oben > div:last-child'); o.replaceChildren(...(teile.length ? [m('section', 'karte ueberblick', ...teile)] : [])); };
"""
STIL = """
body { font-family: -apple-system, "Liberation Sans", sans-serif; }
.neu-rechts { font-size: 14px; color: var(--mu); }
.neu-liste { list-style: none; margin: 4px 0 0; padding: 0; }
.neu-zeile { display: flex; align-items: center; gap: 8px; min-height: 52px; padding: 6px 0; border-top: 1px solid var(--linie); }
.neu-zeile:first-child { border-top: 0; }
.neu-text { flex: 1 1 auto; } .neu-text b { display: block; font-weight: 600; line-height: 1.3; } .neu-text small, .neu-satz small { color: var(--mu); font-size: 14px; }
.neu-zeile > .marke, .neu-pfeil { flex: none; }
.neu-pfeil { color: var(--mu); font-size: 20px; }
.neu-satz { margin: 8px 0; line-height: 1.4; }
.neu-knoepfe { display: flex; gap: 8px; justify-content: flex-end; margin-top: 10px; } .neu-knoepfe button { margin: 0; }
.neu-mehr { display: block; width: 100%; min-height: 44px; margin: 6px 0 0; border: 0; background: none; color: var(--gr, #1f6b57); font: inherit; font-weight: 600; text-align: center; }
.neu-alle { color: var(--gr, #1f6b57); font-weight: 600; }
.neu-entwurf { margin: 8px 0 0; padding: 10px 12px; background: var(--sf); border-radius: 12px; }
.neu-entwurf small { display: block; color: var(--mu); font-size: 14px; }
"""
BAUTEN = {
    "a1-drei-zeilen": ("14:20", """setzen(kopf('Heute dran · 3', ''), liste(
        zeile('bis heute', 'marke-frist', 'Mehrkosten für die Gauben freigeben', 'Mail von Jonas A., 08:12'),
        zeile('zugesagt', 'marke', 'Entwurf der Einladung an Ida schicken', 'deine Mail vom 16.11.'),
        zeile('15:30', 'marke-gruen', 'Begehung Lindenhof', 'mit Jonas A. und Mehmet Y.')));"""),
    "a2-voll-zu": ("14:20", """setzen(kopf('Heute dran · 7', ''), liste(
        zeile('überfällig', 'marke-frist', 'Angebot Dachfenster unterschreiben', 'Mail von Jonas A., seit 24.12.'),
        zeile('bis heute', 'marke-frist', 'Mehrkosten für die Gauben freigeben', 'Mail von Jonas A., 08:12'),
        zeile('bis heute', 'marke-frist', 'Rechnung Elektro prüfen', 'Mail von Mira K., gestern')),
        m('button', 'neu-mehr', '4 weitere ansehen'));"""),
    "a3-voll-offen": ("14:20", """setzen(kopf('Heute dran · 7', ''), liste(
        zeile('überfällig', 'marke-frist', 'Angebot Dachfenster unterschreiben', 'Mail von Jonas A., seit 24.12.'),
        zeile('bis heute', 'marke-frist', 'Mehrkosten für die Gauben freigeben', 'Mail von Jonas A., 08:12'),
        zeile('bis heute', 'marke-frist', 'Rechnung Elektro prüfen', 'Mail von Mira K., gestern'),
        zeile('zugesagt', 'marke', 'Entwurf der Einladung an Ida schicken', 'deine Mail vom 16.11.'),
        zeile('zugesagt', 'marke', 'Maße der Gauben an Mehmet schicken', 'dein Chat vom 27.12.'),
        zeile('15:30', 'marke-gruen', 'Begehung Lindenhof', 'mit Jonas A. und Mehmet Y.'),
        zeile('18:00', 'marke-gruen', 'Telefon mit Ida', 'Kalender privat')),
        m('button', 'neu-mehr', 'Weniger zeigen'));"""),
    "b-voll-kopf": ("14:20", """setzen(kopf('Heute dran', m('a', 'neu-alle', 'Alle 7 ›')), liste(
        zeile('überfällig', 'marke-frist', 'Angebot Dachfenster unterschreiben', 'Mail von Jonas A., seit 24.12.'),
        zeile('bis heute', 'marke-frist', 'Mehrkosten für die Gauben freigeben', 'Mail von Jonas A., 08:12'),
        zeile('bis heute', 'marke-frist', 'Rechnung Elektro prüfen', 'Mail von Mira K., gestern')));"""),
    "c-eine-zeile": ("14:20", """setzen(kopf('Heute dran · 1', ''), liste(
        zeile('15:30', 'marke-gruen', 'Begehung Lindenhof', 'mit Jonas A. und Mehmet Y.')));"""),
    "d-ohne-anlass": ("14:20", "setzen();"),
}


def bestand() -> dict:
    """Der Beispielmonat bis zum Tag im Bild, dazu die Nachrichten dieses Tages."""
    monat = beispiel.daten()
    monat["nachrichten"] = [(k, r) for k, r in monat["nachrichten"] if r["zeit"] < TAG]

    def neu(konto, faden, kennung, zeit, von, text, **mehr):
        monat["nachrichten"].append((konto, {"kennung": kennung, "unterhaltung": {"kennung": faden, "titel": mehr.get("betreff", ""), "art": "direkt"},
                                             "zeit": f"{TAG}T{zeit}:00+01:00", "von": von, "an": [ICH], "text": text, **mehr}))

    neu("mail-arbeit", "faden:lindenhof-protokoll", "<lindenhof-protokoll.2@albrecht-holzbau.example>", "08:12", JONAS,
        "Können Sie mir die Mehrkosten für die Gauben bis heute Abend freigeben? Dann bestelle ich morgen früh das Holz.\n\nJonas Albrecht",
        betreff="Re: Protokoll Baubesprechung Lindenhof")
    neu("whatsapp", "wa-chat-mehmet", "wa-chat-mehmet:3", "11:40", MEHMET, "Bis zur Begehung heute brauche ich noch die Maße der Gauben. Haben Sie die da?")
    monat["termine"].append(("kalender-arbeit", {
        "kennung": "begehung-lindenhof@buero-keller.example", "titel": "Begehung Lindenhof", "beginn": f"{TAG}T15:30:00+01:00",
        "ende": f"{TAG}T16:30:00+01:00", "ort": "Lindenhof 3, Baustellencontainer", "teilnehmer": [JONAS, ICH]}))
    return monat


def bewerten(speicher: Speicher) -> None:
    for z in speicher.db.execute("SELECT id, unterhaltung_id, text FROM nachrichten").fetchall():
        for anfang, (kurz, einschaetzung, wichtig, punkte) in BEWERTUNGEN.items():
            if z["text"].startswith(anfang):
                speicher.bewertung_setzen(z["unterhaltung_id"], {"kurzfassung": kurz, "einschaetzung": einschaetzung, "wichtig": wichtig,
                                                                 "grund": kurz, "kernpunkte": punkte}, [z["id"]])


def eintragen(speicher: Speicher, voll: bool) -> None:
    """Fristen, Zusage und (schon vorhandenen) Termin so, wie Claude sie ablegt."""
    z = {r["text"][:12]: r for r in speicher.db.execute("SELECT id, unterhaltung_id, text FROM nachrichten").fetchall()}
    a = z["Können Sie m"]
    b = z["Bis zur Bege"]
    v = speicher.vorgang_anlegen("Gaubenumbau Lindenhof", [a["id"], b["id"]])["id"]
    speicher.punkt_schreiben(v, "offen", "Mehrkosten für die Gauben freigeben", [a["id"]], frist=TAG)
    speicher.einordnung_setzen("zusage", {"unterhaltung": b["unterhaltung_id"]}, "von_mir", "Maße der Gauben an Mehmet schicken", [b["id"]],
                               angaben={"bis": TAG})
    if voll:
        speicher.punkt_schreiben(v, "offen", "Angebot Dachfenster unterschreiben", [b["id"]], frist="2026-11-17")
        speicher.punkt_schreiben(v, "offen", "Rechnung Elektro prüfen", [b["id"]], frist=TAG)


async def main() -> None:
    import inbox.speicher as sp
    sp._jetzt = lambda: f"{TAG}T13:20:00Z"  # der Dienst rechnet mit der festen Uhr des Bildes (14:20 Uhr Berlin)
    for name, voll, klick in (("echt-ruhig", False, False), ("echt-voll-zu", True, False), ("echt-voll-offen", True, True)):
        monat = bestand()
        beispiel.daten = lambda erster_tag="", m=monat: m
        speicher = Speicher(":memory:")
        beispiel.anlegen(speicher)
        bewerten(speicher)
        eintragen(speicher, voll)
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
            k = await b.new_context(viewport=HANDY, device_scale_factor=2, color_scheme="light", locale="de-DE", timezone_id="Europe/Berlin",
                                    service_workers="block", bypass_csp=True)
            await k.add_cookies([{"name": "__Host-sitzung", "value": sitzung, "domain": "localhost", "path": "/", "secure": True,
                                  "httpOnly": True, "sameSite": "Strict"}])
            s = await k.new_page()
            await s.clock.set_fixed_time(datetime.fromisoformat(f"{TAG}T14:20:00+01:00"))
            await s.goto(adresse + "/#/eingang")
            await s.locator(".karte.heute-dran").wait_for()
            if klick:
                await s.locator(".dran-mehr").click()
            await s.wait_for_timeout(500)
            await s.screenshot(path=str(HIER / f"{name}.png"))
            await b.close()
        await runner.cleanup()


if __name__ == "__main__":
    asyncio.run(main())
