"""Bilder für #564: der Kopf der Inbox heute und in fünf Alternativen, in der echten App mit erfundenen Daten.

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
.neu-entwurf { margin: 8px 0 0; padding: 10px 12px; background: var(--sf); border-radius: 12px; }
.neu-entwurf small { display: block; color: var(--mu); font-size: 14px; }
"""
BAUTEN = {
    "0-weglassen": ("14:20", "setzen();"),
    "1-heute-dran": ("14:20", """setzen(kopf('Heute dran', '3'), liste(
        zeile('bis heute', 'marke-frist', 'Mehrkosten für die Gauben freigeben', 'Mail von Jonas A., 08:12'),
        zeile('zugesagt', 'marke', 'Entwurf der Einladung an Ida schicken', 'deine Mail vom 16.11.'),
        zeile('15:30', 'marke-gruen', 'Begehung Lindenhof', 'mit Jonas A. und Mehmet Y.')));"""),
    "2-seit-du-weg-warst": ("14:20", """setzen(kopf('Seit gestern, 21:10 Uhr', '9 neue'), m('ul', 'neu-liste',
        satz('Jonas braucht bis heute Abend die Freigabe der Mehrkosten.', 'Mail, 08:12'),
        satz('Mehmet fragt nach den Maßen der Gauben.', 'WhatsApp, 11:40'),
        satz('Der Saal für Papas 70. ist angezahlt.', 'Mail von Ida, 07:30')),
        m('p', 'grund', 'Dazu 6 Rundschreiben und Meldungen.'), knoepfe(['Gelesen', true]));"""),
    "3-eine-sache": ("14:20", """setzen(kopf('Als Nächstes', '1 von 3'), m('p', '', m('b', '', 'Jonas Albrecht'), ' braucht bis heute Abend die Freigabe der Mehrkosten für die Gauben.'),
        m('div', 'neu-entwurf', m('small', '', 'Dein Entwurf liegt bereit'), '„Hallo Herr Albrecht, die Mehrkosten sind in Ordnung, bitte bestellen Sie …“'),
        knoepfe(['Später'], ['Erledigt'], ['Ansehen', true]));"""),
    "4a-morgens": ("07:05", """setzen(kopf('Dein Donnerstag', '07:05'), liste(
        zeile('15:30', 'marke-gruen', 'Begehung Lindenhof', 'mit Jonas A. und Mehmet Y.'),
        zeile('zugesagt', 'marke', 'Entwurf der Einladung an Ida schicken', 'deine Mail vom 16.11.')),
        m('p', 'grund', 'Morgen: nichts mit Frist. Samstag: Wochenmarkt mit Ida, 10 Uhr.'));
        /* Um 07:05 gab es die Nachrichten von 08:12 und 11:40 noch nicht. */
        const blatt = (s) => [...document.querySelectorAll('main *')].find((x) => !x.children.length && x.textContent.trim() === s && !x.closest('.ueberblick'));
        const zahl = blatt('7'); let weg = 0;
        for (const uhr of ['11:40', '08:12']) { const z = blatt(uhr)?.closest('li, article, .karte'); if (z) { z.remove(); weg += 1; } }
        if (zahl) zahl.textContent = String(7 - weg);"""),
    "4b-abends": ("18:05", """setzen(kopf('Heute noch offen', '18:05'), liste(
        zeile('bis heute', 'marke-frist', 'Mehrkosten für die Gauben freigeben', 'Mail von Jonas A., 08:12'),
        zeile('zugesagt', 'marke', 'Entwurf der Einladung an Ida schicken', 'deine Mail vom 16.11.')),
        knoepfe(['Alles auf morgen', false], ['Fertig für heute', true]));"""),
    "5-vor-dem-termin": ("15:00", """setzen(kopf('In 30 Minuten: Begehung Lindenhof', ''), m('p', 'grund', 'Lindenhof 3, Baustellencontainer · mit Jonas Albrecht und Mehmet Yilmaz'), liste(
        zeile('offen', 'marke', 'Jonas wartet auf die Freigabe der Mehrkosten', 'Mail von heute, 08:12'),
        zeile('offen', 'marke', 'Mehmet braucht die Maße der Gauben', 'WhatsApp von heute, 11:40'),
        zeile('', '', 'Zuletzt besprochen: Leitungsführung', 'dein Protokoll vom 13.11.')));"""),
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


async def main() -> None:
    monat = bestand()
    beispiel.daten = lambda erster_tag="": monat
    speicher = Speicher(":memory:")
    beispiel.anlegen(speicher)
    bewerten(speicher)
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
    ueberblick = {"ueberblick": {"tag": TAG, "am": f"{TAG}T05:49:00Z", "abschnitte": [
        {"name": n, "aussagen": [{"text": t, "belege": []} for t in texte]} for n, texte in HEUTE]}, "heute": TAG, "ausnahmen": {"unterhaltungen": 0}}
    async with async_playwright() as pw:
        b = await pw.chromium.launch()
        async def bild(name: str, uhr: str, bau: str) -> None:
            k = await b.new_context(viewport=HANDY, device_scale_factor=2, color_scheme="light", locale="de-DE", timezone_id="Europe/Berlin",
                                    service_workers="block", bypass_csp=True)
            await k.add_cookies([{"name": "__Host-sitzung", "value": sitzung, "domain": "localhost", "path": "/", "secure": True,
                                  "httpOnly": True, "sameSite": "Strict"}])
            s = await k.new_page()
            await s.clock.set_fixed_time(datetime.fromisoformat(f"{TAG}T{uhr}:00+01:00"))
            await s.route("**/api/ueberblick", lambda r: r.fulfill(content_type="application/json", body=json.dumps(ueberblick)))
            await s.goto(adresse + "/#/eingang")
            await s.get_by_role("button", name="Nach Dringlichkeit").click()
            await s.wait_for_timeout(1200)
            await s.add_style_tag(content=STIL)
            if bau:
                await s.evaluate("() => {" + HILFE + bau + "}")
            await s.screenshot(path=str(HIER / f"{name}.png"))
            await k.close()

        await asyncio.gather(*(bild(name, uhr, bau) for name, (uhr, bau) in {"heute": ("14:20", ""), **BAUTEN}.items()))
        await b.close()
    await runner.cleanup()


if __name__ == "__main__":
    asyncio.run(main())
