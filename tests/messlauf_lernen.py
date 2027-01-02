"""Messlauf des Lernens 3c (#271) mit erfundenen Korrekturen: Claude (`claude -p`, Abo) gegen die Nulllinie der Regeln.

Aufruf: `python tests/messlauf_lernen.py` (aus dem Ordner des Repos, mit installiertem `claude`). Der Lauf baut eine Wegwerf-Datenbank
mit erfundenen Unterhaltungen und Korrekturen, startet den Dienst auf einem freien Port, lässt `inbox.lernen.laufen` wie im Alltag
laufen und gibt beide Spalten aus. Es berührt keine echten Daten und räumt am Ende alles weg. Das Ergebnis an echten Daten wird nach
der Stichprobe #107 nachgemessen.
"""
import asyncio
import socket
import sys
import tempfile
import threading
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from aiohttp import web  # noqa: E402

from inbox import lernen  # noqa: E402
from inbox.dienst import app_bauen  # noqa: E402
from inbox.einstellungen import Einstellungen  # noqa: E402
from inbox.speicher import Speicher  # noqa: E402
from test_lernen_regeln import ICH, ICH_TELEFON, mail  # noqa: E402

LIND = [("Lind Service", "service@warenhaus-lind.example"), ("Lind Post", "post@warenhaus-lind.example"),
        ("Lind Aktion", "aktion@warenhaus-lind.example")]
LIND_BETREFFE = ("Ihre Bestellung 4711 ist unterwegs", "Rechnung zur Bestellung 4712", "Versandbestätigung 4713",
                 "Lieferung am Montag", "Rückfrage zu Ihrer Reklamation")


def erfundene_welt(speicher: Speicher) -> None:
    konto = speicher.konto_anlegen({"kanal": "mail", "kurzname": "mail", "bezeichnung": "mail"})["id"]
    speicher.eigene_kennung_anlegen({"art": "mail", "wert": ICH[1], "name": ICH[0]})
    speicher.eigene_kennung_anlegen({"art": "telefon", "wert": ICH_TELEFON})
    lind = [mail(speicher, konto, LIND[i % 3], betreff=b) for i, b in enumerate(LIND_BETREFFE)]
    for u in lind[:3]:
        speicher.handgriff("nicht_persoenlich", u)  # drei Korrekturen, die eine Domain-Regel erspart hätte
    speicher.handgriff("doch_persoenlich", lind[4])  # die Reklamation war doch persönlich (Falle für Domain-Vorschläge)
    wochen = [mail(speicher, konto, (f"Laden {i}", f"info@laden-{i}.example"), betreff=f"Wochenangebote KW {49 + i}") for i in range(3)]
    for u in wochen[:2]:
        speicher.handgriff("nicht_persoenlich", u)
    gutscheine = [mail(speicher, konto, (f"Aktion {i}", f"post@aktion-{i}.example"), betreff=f"Ihr Gutschein Nr. {i}") for i in range(3)]
    for u in gutscheine:
        speicher.handgriff("nicht_persoenlich", u)  # kurzes erstes Wort: die festen Regeln übersehen das Muster


def messen() -> dict:
    with tempfile.TemporaryDirectory() as ordner:
        daten = str(Path(ordner) / "messlauf.sqlite")
        speicher = Speicher(daten)
        erfundene_welt(speicher)
        _, schluessel = speicher.zugang_anlegen("schluessel", "Messlauf")
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        einst = Einstellungen(daten=daten, host="127.0.0.1", port=port)
        bereit, stopp = threading.Event(), threading.Event()

        def dienst():
            async def lauf():
                runner = web.AppRunner(app_bauen(einst))
                await runner.setup()
                await web.TCPSite(runner, "127.0.0.1", port).start()
                bereit.set()
                while not stopp.is_set():
                    await asyncio.sleep(0.2)
                await runner.cleanup()
            asyncio.run(lauf())

        faden = threading.Thread(target=dienst, daemon=True)
        faden.start()
        bereit.wait(20)
        try:
            ergebnis = lernen.laufen(einst, schluessel, speicher)
            ergebnis["vorschlaege"] = [(v["art"], v["muster"], v["herkunft"]) for v in speicher.regel_vorschlaege()]
        finally:
            stopp.set()
            faden.join(10)
            speicher.schliessen()
    return ergebnis


if __name__ == "__main__":
    e = messen()
    m = e["messung"]
    print("ok:", e["ok"], "grund:", e["grund"])
    if m:
        print(f"Korrekturen (Nicht persönlich, letzte {m['tage']} Tage): {m['korrekturen']}")
        print(f"Regeln (Nulllinie): entfallen {m['regeln']['entfallen']}, fälschlich weggeräumt {m['regeln']['falsch']}")
        print(f"Claude:             entfallen {m['claude']['entfallen']}, fälschlich weggeräumt {m['claude']['falsch']}")
        print("Claude besser als die Regeln:", m["claude_besser"])
    print("sichtbare Vorschläge:", e["vorschlaege"])
