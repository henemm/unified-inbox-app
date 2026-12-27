"""Bilder „Heute“ für #406: die heutige Seite Vorgänge, der Eingang und eine Person mit dem erfundenen Korpus aus #287.

Aufruf: .venv/bin/python docs/artifacts/406-vorgaenge-konzepte/heute.py (braucht Playwright mit Chromium). Alle Daten sind erfunden;
Vorgänge, Auszüge, Akten und Bewertungen werden hier so angelegt, wie der Eingangslauf sie schreiben würde.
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
sys.path.insert(0, str(WURZEL / "docs/artifacts/claude-beim-eingang"))

from aiohttp import web  # noqa: E402
from playwright.async_api import async_playwright  # noqa: E402

import messlauf  # noqa: E402
from inbox.dienst import ANMELDUNG, app_bauen  # noqa: E402
from inbox.einstellungen import Einstellungen  # noqa: E402
from inbox.speicher import Speicher  # noqa: E402
from passkey import Passkey  # noqa: E402

RECHNER, HANDY = {"width": 1280, "height": 900}, {"width": 390, "height": 844}
T = lambda tage: (date.today() + timedelta(days=tage)).isoformat()  # noqa: E731
D = lambda tage: (date.today() + timedelta(days=tage)).strftime("%-d.%-m.")  # noqa: E731

# Auszug je eingehender Nachricht (Korpus-Kennung → Sätze, in der Reihenfolge der eingehenden Nachrichten)
AUSZUG = {
    "a21": ["Will zusätzlich die 2. Etage umbauen lassen und fragt, ob der Zeitplan bis Ende März hält."],
    "a22": ["Fragt, ob die Bauleitung in den 48.600 € enthalten ist und ab wann der Umbau beginnen kann."],
    "a23": ["Geschäftsführung hat intern grünes Licht gegeben; Beauftragung folgt nach dem Angebot."],
    "a24": ["Schickt den Grundriss der 1. Etage; Wand zwischen 1.04 und 1.05 ist inzwischen entfernt."],
    "a25": ["Schickt den Planungsvertrag zur Unterschrift, zurück bis Dienstag."],
    "a06": ["Schlüsselübergabe Freitag 10:00 vor Ort, Zähler werden gemeinsam abgelesen."],
    "a07": ["Abwesenheitsnotiz: Umzugsfirma bis 18. nicht im Haus, Vertretung genannt."],
    "a08": ["Moin.", "Zählerschrank von 1998, neue Unterverteilung nötig.", "Fragt nach Begehung Donnerstag 16 Uhr.",
            "Bittet um den Grundriss mit den Steckdosen."],
    "a09": ["Hilft am Umzugstag, ist um 9 Uhr in der Hafenstraße."],
    "a10": ["Zustellfehler: Anfrage an die Umzugsfirma kam nicht an (Adresse falsch)."],
}
VORGAENGE = [
    ("Büroumbau Nordlicht", ["a21", "a22", "a23", "a24", "a25"],
     "Offen: Rückfrage zur Bauleitung (in den 48.600 € oder extra?) und Baubeginn; dazu Wunsch nach der 2. Etage.\n"
     "Am Zug: **Du:** Rückfrage von Dr. Albers beantworten, Vertrag unterschreiben.\n"
     "Frist: Planungsvertrag unterschrieben zurück **bis {f}**.\n"
     "Nächster Schritt: Albers antworten (Bauleitung nach Aufwand, stand schon im Angebot), dann Vertrag prüfen.\n"
     "Gut zu wissen: Auf LinkedIn hat Dr. Hartmann gesagt, die Geschäftsführung habe grünes Licht gegeben."),
    ("Umzug Büro Hafenstraße 12", ["a06", "a07", "a08", "a09", "a10"],
     "Offen: Angebot der Umzugsfirma fehlt (eine Anfrage kam nicht an, die andere liegt bei der Vertretung).\n"
     "Am Zug: **Du:** Begehung mit Mehmet bestätigen, Grundriss schicken.\n"
     "Nächster Schritt: Vertretung der Umzugsfirma anrufen, sonst wird es bis 1.2. knapp.\n"
     "Erledigt: Schlüsselübergabe steht (Freitag 10:00), Ida hilft am Umzugstag."),
]
BEWERTUNG = {
    "a22": {"kurzfassung": "Dr. Albers fragt, ob die Bauleitung in den 48.600 € steckt und ab wann ihr beginnen könnt.",
            "einschaetzung": "antwort_auf_dich", "wichtig": True, "grund": "Rückfrage zu deinem Angebot",
            "antwort": {"beantwortet": "nein", "reaktion": "rueckfrage", "am_zug": "du",
                        "naechster_schritt": "Bauleitung nach Aufwand bestätigen, Baubeginn nennen"}},
    "a25": {"kurzfassung": "Planungsvertrag zur Unterschrift, zurück bis Dienstag.", "einschaetzung": "wartet_auf_dich",
            "wichtig": True, "grund": "Frist", "kernpunkte": [{"art": "frist", "text": "Planungsvertrag zurück", "datum": T(7)}]},
    "a21": {"kurzfassung": "Will zusätzlich die 2. Etage umbauen und fragt nach dem Zeitplan bis Ende März.",
            "einschaetzung": "wartet_auf_dich", "wichtig": True, "grund": "Frage an dich"},
    "a08": {"kurzfassung": "Mehmet will Donnerstag 16 Uhr zur Begehung kommen und bittet um den Grundriss.",
            "einschaetzung": "wartet_auf_dich", "wichtig": False, "grund": "Frage und Bitte an dich"},
    "a07": {"kurzfassung": "Abwesend bis 18.; Vertretung Maik Peters genannt.", "einschaetzung": "antwort_auf_dich", "wichtig": False,
            "grund": "Abwesenheitsnotiz", "antwort": {"beantwortet": "nein", "reaktion": "abwesend", "am_zug": "du",
                                                      "naechster_schritt": "Vertretung anrufen"}},
    "a24": {"kurzfassung": "Grundriss der 1. Etage im Anhang; eine Wand ist inzwischen entfernt.", "einschaetzung": "antwort_auf_dich",
            "wichtig": False, "grund": "Antwort auf deine Bitte", "antwort": {"beantwortet": "ja", "reaktion": "info", "am_zug": "niemand",
                                                                             "naechster_schritt": "nichts zu tun"}},
}


def verschoben(daten):
    """Zeiten des Korpus auf heute verschieben (wie claude-beim-eingang/heute.py), damit „neu“ und Fristen wie im Alltag rechnen."""
    abstand = date.today() - messlauf.TAG
    for u in daten:
        for n in u["nachrichten"]:
            n["zeit"] = (datetime.fromisoformat(n["zeit"]) + abstand).isoformat()
    return daten


def wissen_anlegen(speicher, daten, zuordnung):
    nach_id = {u["id"]: u for u in daten}
    for kennung, angaben in BEWERTUNG.items():
        ein = [n["db"] for n in nach_id[kennung]["nachrichten"] if n["von"] != "ich"]
        speicher.bewertung_setzen(zuordnung[kennung], angaben, ein)
    for name, kennungen, akte in VORGAENGE:
        alle = [n["db"] for k in kennungen for n in nach_id[k]["nachrichten"] if n["von"] != "ich"]
        v = speicher.vorgang_anlegen(name, alle[:2])["id"]
        for k in kennungen:
            ein = [n for n in nach_id[k]["nachrichten"] if n["von"] != "ich"]
            for n, satz in zip(ein, AUSZUG[k]):
                treffer = speicher.personen_liste(n["von"].get("name", "")) if n["von"].get("name") else []
                speicher.extrakt_setzen(n["db"], satz, person=treffer[0]["id"] if treffer else None, vorgang=v)
        speicher.akte_schreiben("vorgang", v, akte.replace("{f}", D(7)), alle[:6])
    svenja = next(p["id"] for p in speicher.personen_liste("Hartmann"))
    belege = [n["db"] for k in ("a21", "a23", "a24", "a25") for n in nach_id[k]["nachrichten"] if n["von"] != "ich"]
    speicher.akte_schreiben("person", svenja, "Partnerin der Nordlicht Kanzlei, Ansprechpartnerin für den Büroumbau.\n"
                            f"Offen zwischen euch: Planungsvertrag bis {D(7)}, Frage zur 2. Etage.\n"
                            "Kanäle: E-Mail (Büro) und LinkedIn.", belege)
    return svenja


async def main():
    daten = verschoben(messlauf.korpus())
    speicher = Speicher(":memory:")
    zuordnung = messlauf.aufnehmen(speicher, daten)
    svenja = wissen_anlegen(speicher, daten, zuordnung)
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    adresse = f"http://localhost:{port}"
    app = app_bauen(Einstellungen(daten=":memory:", schluessel="x" * 40, adresse=adresse), speicher)
    runner = web.AppRunner(app)
    await runner.setup()
    await web.TCPSite(runner, "127.0.0.1", port).start()
    anmeldung = app[ANMELDUNG]
    seiten = [("vorgaenge", "/#/vorgaenge", RECHNER), ("eingang", "/#/eingang", RECHNER), ("person", f"/#/personen/{svenja}", RECHNER),
              ("ueberblick", "/#/heute", RECHNER), ("vorgaenge-handy", "/#/vorgaenge", HANDY)]
    async with async_playwright() as pw:
        b = await pw.chromium.launch()
        for name, pfad, groesse in seiten:
            aufgabe = anmeldung.aufgabe_anlegen(anmeldung.code_ausstellen()["code"], "Bilder")["aufgabe"]
            sitzung = anmeldung.anlegen(Passkey().anlegen(aufgabe, herkunft=adresse, rp_id=anmeldung.rp_id))
            k = await b.new_context(viewport=groesse, color_scheme="light", locale="de-DE", service_workers="block")
            await k.add_cookies([{"name": "__Host-sitzung", "value": sitzung, "domain": "localhost", "path": "/", "secure": True,
                                  "httpOnly": True, "sameSite": "Strict"}])
            s = await k.new_page()
            await s.goto(adresse + pfad)
            await s.wait_for_timeout(1800)
            if name == "eingang":  # so sieht der Betreiber den Eingang: nach Dringlichkeit
                await s.get_by_role("button", name="Nach Dringlichkeit").click()
                await s.wait_for_timeout(1200)
            await s.screenshot(path=str(HIER / f"heute-{name}.png"), full_page=False)
            await k.close()
        await b.close()
    await runner.cleanup()


if __name__ == "__main__":
    asyncio.run(main())
