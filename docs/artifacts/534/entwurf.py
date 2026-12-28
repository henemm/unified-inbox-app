"""Bilder für #534 „Personen mit dem Namen zeigen, mit dem du sie ansprichst“: Heute und zwei Möglichkeiten, in der echten
Web-App mit dem erfundenen Beispielmonat (tests/beispiel.py) und ein paar erfundenen Zusatz-Nachrichten in der Gruppe
„Familie Sommer“. Die Möglichkeiten entstehen, indem dieses Skript die Namen auf der Seite nach dem Laden austauscht (nur für
das Bild, die App bleibt unverändert). Hell, Handybreite; danach entwurf.html als Gesamtbild.

Aufruf: .venv/bin/python docs/artifacts/534/entwurf.py (braucht Playwright mit Chromium).
"""
import asyncio
import json
import socket
import sys
from pathlib import Path

HIER = Path(__file__).resolve().parent
sys.path.insert(0, str(HIER.parents[2]))
sys.path.insert(0, str(HIER.parents[2] / "tests"))

from aiohttp import web  # noqa: E402
from playwright.async_api import async_playwright  # noqa: E402

import beispiel  # noqa: E402
from inbox.dienst import ANMELDUNG, app_bauen  # noqa: E402
from inbox.einstellungen import Einstellungen  # noqa: E402
from inbox.speicher import Speicher  # noqa: E402
from passkey import Passkey  # noqa: E402

BRANDT_TELEFON = "+491713920044"  # erfunden, im freigehaltenen Bereich
OHNE_LEISTE = "nav, header { display: none !important; }"

# Welcher Name wo steht: Heute (voller Name), A (Vorname, wo du duzt), B (so, wie du sie anredest).
NAMEN = {
    "a": {"Wolfgang Sommer": "Wolfgang", "Ida Sommer": "Ida S.", "Renate Sommer": "Renate", "Dr. Ida Brandt": "Ida B.",
          "Karin Oswald": "Karin"},
    "b": {"Wolfgang Sommer": "Wolfgang", "Ida Sommer": "Ida S.", "Renate Sommer": "Renate", "Dr. Ida Brandt": "Ida B.",
          "Karin Oswald": "Karin", "Jonas Albrecht": "Herr Albrecht", "Dr. Helene Voss": "Frau Dr. Voss"},
}
# In der Inbox steht jede Zeile für sich: dort gibt es kein zweites „Ida“ daneben, also kein Anfangsbuchstabe.
ZEILE = {"a": {"Ida Sommer": "Ida"}, "b": {"Ida Sommer": "Ida"}}
WARUM = {
    "heute": "Dr. Ida Brandt hat auf Wolfgang Sommers Frage mit „ich bringe Salat mit“ geantwortet; Renate Sommer kocht Rouladen.",
    "a": "Ida B. hat auf Wolfgangs Frage mit „ich bringe Salat mit“ geantwortet; Renate kocht Rouladen.",
}
SCHRITT = {"heute": "Abwarten, ob sich Renate zur Uhrzeit meldet.", "a": "Abwarten, ob sich Renate zur Uhrzeit meldet."}


def zusatz(speicher: Speicher, konten: dict, erster_tag: str) -> int:
    """Erfundene Zusatz-Nachrichten in „Familie Sommer“: eine zweite Ida mit Titel, deine Frage, eine Bewertung."""
    from datetime import date, timedelta
    tag = (date.fromisoformat(erster_tag) + timedelta(days=14)).isoformat()
    gruppe = {"kennung": "wa-gruppe-familie", "titel": "Familie Sommer", "art": "gruppe", "beteiligte": []}
    ich = {"art": "telefon", "wert": beispiel.ICH_TELEFON, "name": beispiel.ICH}
    neu = [
        (5, "19:30", {"art": "telefon", "wert": BRANDT_TELEFON, "name": "Dr. Ida Brandt"}, "eingehend", "Ich komme auch und bringe Salat mit."),
        (6, "19:42", ich, "ausgehend", "Schön! Passt 13 Uhr auch für Oma?"),
    ]
    for nr, uhr, von, richtung, text in neu:
        speicher.rohnachricht_aufnehmen(konten["whatsapp"], {
            "kennung": f"wa-gruppe-familie:{nr}", "unterhaltung": gruppe, "zeit": f"{tag}T{uhr}:00+01:00", "richtung": richtung,
            "von": von, "an": [], "text": text})
    u = next(x for x in speicher.unterhaltungen(anzahl=100)["unterhaltungen"] if x["titel"] == "Familie Sommer")["id"]
    ids = [n["id"] for n in speicher.nachrichten(u)["nachrichten"]]
    speicher.bewertung_setzen(u, {
        "kurzfassung": "Sonntagsessen bei Sommers: alle kommen, Salat und Rouladen stehen fest.",
        "einschaetzung": "zur_kenntnis", "wichtig": False, "grund": WARUM["heute"], "kernpunkte": [],
        "antwort": {"beantwortet": "nein", "reaktion": "info", "am_zug": "andere",
                    "offen": "Deine Frage, ob 13 Uhr auch für Oma passt, ist noch unbeantwortet.",
                    "naechster_schritt": SCHRITT["heute"]},
    }, ids[-4:])
    return u


# Tauscht Namen auf der Seite: in Textknoten (Kopf, Absender, Belege) und in der Karte von Claude.
UMBAU = """([namen, zeile, warum]) => {
  const ersetzen = (wurzel, tabelle) => {
    const lauf = document.createTreeWalker(wurzel, NodeFilter.SHOW_TEXT);
    const knoten = []; while (lauf.nextNode()) knoten.push(lauf.currentNode);
    const schluessel = Object.keys(tabelle).sort((x, y) => y.length - x.length);
    for (const k of knoten) { let t = k.textContent; for (const s of schluessel) t = t.split(s).join(tabelle[s]); k.textContent = t; }
  };
  document.querySelectorAll('.zeile .kopf b').forEach((b) => ersetzen(b, { ...namen, ...zeile }));
  const u = document.querySelector('.unterhaltung');
  if (!u) return;
  ersetzen(u, namen);
  const w = u.querySelector('.warum');
  if (w && warum) { w.replaceChildren(); const b = document.createElement('b'); b.textContent = 'Warum: '; w.append(b, warum); }
}"""


async def bild(seite, auswahl: str, pfad: Path, rand: int = 12) -> None:
    kaesten = [k for k in [await e.bounding_box() for e in await seite.query_selector_all(auswahl)] if k]
    oben, unten = min(k["y"] for k in kaesten) - rand, max(k["y"] + k["height"] for k in kaesten) + rand
    links, rechts = min(k["x"] for k in kaesten) - rand, max(k["x"] + k["width"] for k in kaesten) + rand
    await seite.screenshot(path=str(pfad), full_page=True, clip={"x": max(0, links), "y": max(0, oben),
                                                                   "width": rechts - max(0, links), "height": unten - max(0, oben)})


async def main(nur_html: bool = False):
    speicher = Speicher(":memory:")
    angelegt = beispiel.anlegen(speicher)
    gruppe = zusatz(speicher, angelegt["konten"], angelegt["erster_tag"])
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    adresse = f"http://localhost:{port}"
    app = app_bauen(Einstellungen(daten=":memory:", schluessel="x" * 40, adresse=adresse), speicher)
    runner = web.AppRunner(app)
    await runner.setup()
    await web.TCPSite(runner, "127.0.0.1", port).start()
    anmeldung = app[ANMELDUNG]
    async with async_playwright() as pw:
        b = await pw.chromium.launch()
        aufgabe = anmeldung.aufgabe_anlegen(anmeldung.code_ausstellen()["code"], "Entwurf")["aufgabe"]
        sitzung = anmeldung.anlegen(Passkey().anlegen(aufgabe, herkunft=adresse, rp_id=anmeldung.rp_id))
        k = await b.new_context(viewport={"width": 390, "height": 844}, color_scheme="light", locale="de-DE", service_workers="block",
                                device_scale_factor=2, bypass_csp=True)
        await k.add_cookies([{"name": "__Host-sitzung", "value": sitzung, "domain": "localhost", "path": "/", "secure": True,
                              "httpOnly": True, "sameSite": "Strict"}])
        s = await k.new_page()
        if nur_html:
            await s.goto(adresse + f"/#/unterhaltung/{gruppe}")
            await s.wait_for_timeout(1500)
            print(await s.inner_html(".unterhaltung"))
            await s.goto(adresse + "/#/eingang")
            await s.wait_for_timeout(1500)
            print(json.dumps([await x.inner_text() for x in await s.query_selector_all(".zeile .kopf b")], ensure_ascii=False))
        else:
            for variante in ("heute", "a", "b"):
                tabelle, zeile = NAMEN.get(variante, {}), ZEILE.get(variante, {})
                warum = WARUM.get(variante, WARUM["a"]) if variante != "heute" else None
                await s.goto(adresse + "/#/eingang")
                await s.reload()
                await s.wait_for_timeout(1200)
                await s.add_style_tag(content=OHNE_LEISTE)
                if variante != "heute":
                    await s.evaluate(UMBAU, [tabelle, zeile, warum])
                await bild(s, AUSWAHL_EINGANG, HIER / f"{variante}-inbox.png")
                if variante == "b":
                    continue  # die Gruppe sieht in B aus wie in A: dort duzt du alle
                await s.goto(adresse + f"/#/unterhaltung/{gruppe}")
                await s.wait_for_timeout(1200)
                await s.add_style_tag(content=OHNE_LEISTE)
                if variante != "heute":
                    await s.evaluate(UMBAU, [tabelle, zeile, warum])
                await bild(s, AUSWAHL_GRUPPE, HIER / f"{variante}-gruppe.png")
        await k.close()
        await b.close()
    await runner.cleanup()


AUSWAHL_EINGANG = ".zeile"
AUSWAHL_GRUPPE = ".unterhaltung > .kopf-unterhaltung, .unterhaltung .einordnungen, .unterhaltung .nachrichten"

if __name__ == "__main__":
    asyncio.run(main(nur_html="--html" in sys.argv))
