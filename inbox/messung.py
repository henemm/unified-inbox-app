"""Messung der Abrufe der Web-App (#450): Dauer, Zahl der Datenbankabfragen und längste Blockade der Anfrage-Schleife je Weg.

Läuft auf einer Kopie der Datenbank, nie auf der Datei des laufenden Dienstes: Für „nach neuem Stand“ zählt die Messung den Stand
weiter. Ausgegeben werden nur Wege (Nummern als {id}) und Zahlen, nie Inhalte. Aufruf: `python -m inbox messen <Kopie der Datei>`.

Je Weg drei Läufe: `kalt` (erster Abruf nach dem Start), `warm` (gleicher Stand) und `neu` (nach einer Änderung, wie sie der
Eingangslauf jede Minute macht; das ist im Betrieb der Normalfall). Die Blockade misst ein Wächter, der alle 10 ms aufwacht: Wie
viel später als geplant er drankam, so lange antwortete der Dienst niemandem.
"""
from __future__ import annotations

import asyncio
import secrets
import sys
import time
from datetime import date, timedelta

from aiohttp.test_utils import TestClient, TestServer

from . import vorrat
from .einstellungen import Einstellungen

TAKT = 0.01  # so oft wacht der Wächter der Schleife auf


class Zaehler:
    """Zählt die Abfragen einer Verbindung (sqlite3 meldet jede Anweisung an den Rückruf)."""

    def __init__(self, db):
        self.zahl = 0
        db.set_trace_callback(self._eins)

    def _eins(self, _anweisung: str) -> None:
        self.zahl += 1


class Waechter:
    """Längste Verspätung der Anfrage-Schleife seit dem letzten `zuruecksetzen()`."""

    def __init__(self):
        self.laengste = 0.0
        self._aufgabe: asyncio.Task | None = None

    async def _laufen(self) -> None:
        while True:
            vorher = time.perf_counter()
            await asyncio.sleep(TAKT)
            self.laengste = max(self.laengste, time.perf_counter() - vorher - TAKT)

    def starten(self) -> None:
        self._aufgabe = asyncio.create_task(self._laufen())

    def zuruecksetzen(self) -> None:
        self.laengste = 0.0

    async def beenden(self) -> None:
        self._aufgabe.cancel()


def _wege(n: dict) -> list[tuple[str, str, dict | None]]:
    """Die Abrufe der Web-App (inbox/oberflaeche/app.js) mit den Nummern aus `n`: (Name, Pfad, Körper für POST)."""
    heute = date.today()
    u, p, v, t, nachricht = n["u"], n["p"], n["v"], n["t"], n["n"]
    wege = [
        ("start: stand", "/api/stand", None), ("start: konten", "/api/konten", None), ("start: gruppen", "/api/gruppen", None),
        ("start: zugaenge", "/api/zugaenge", None), ("start: antworten", "/api/antworten", None), ("start: stil", "/api/stil", None),
        ("start: texte", "/api/texte", None),
        ("inbox: bereiche", "/api/eingang/bereiche?anzahl=20", None),
        ("inbox: bereiche offen", "/api/eingang/bereiche?anzahl=200", None),
        ("inbox: liste", "/api/eingang?anzahl=20", None), ("inbox: ausgeblendet", "/api/eingang/ausgeblendet", None),
        ("vorgaenge", "/api/vorgaenge", None),
        ("personen: liste", "/api/personenliste", None), ("personen: vorschlaege", "/api/vorschlaege", None),
        ("personen: zusammenfuehrungen", "/api/zusammenfuehrungen", None),
        ("personen: verschieden", "/api/vorschlaege?stand=verschieden", None),
        ("heute", "/api/heute", None), ("heute: ueberblick", "/api/ueberblick", None),
        ("meets", f"/api/termine?von={heute}&bis={heute + timedelta(days=14)}&extern=1", None),
        ("einstellungen: ausgang", "/api/ausgang?anzahl=200", None), ("einstellungen: regeln", "/api/regeln", None),
        ("einstellungen: lernen", "/api/lernen/messung", None),
        ("suche", "/api/suche", {"q": "termin", "anzahl": 50}), ("suche: alles", "/api/suche/alles", {"q": "termin", "anzahl": 50}),
    ]
    if u:
        wege += [("unterhaltung", f"/api/unterhaltungen/{u}", None), ("unterhaltung: verlauf", f"/api/unterhaltungen/{u}/verlauf", None),
                 ("unterhaltung: nachrichten", f"/api/unterhaltungen/{u}/verlauf/nachrichten?anzahl=20", None),
                 ("unterhaltung: einordnungen", f"/api/unterhaltungen/{u}/einordnungen", None)]
    if nachricht:
        wege.append(("unterhaltung: entwuerfe", f"/api/nachrichten/{nachricht}/entwuerfe", None))
    if v:
        wege.append(("vorgang", f"/api/vorgaenge/{v}", None))
    if p:
        wege += [("person", f"/api/personen/{p}", None), ("person: akte", f"/api/personen/{p}/akte", None),
                 ("person: wartet", f"/api/offen/wartet-auf-mich?person={p}", None), ("person: ich warte", f"/api/offen/ich-warte?person={p}", None),
                 ("person: unterhaltungen", f"/api/unterhaltungen?anzahl=50&person={p}", None),
                 ("person: termine", f"/api/termine?person={p}&von={heute}&anzahl=5", None),
                 ("person: nachschlagen", f"/api/personen/{p}/nachschlagen", None), ("person: stil", f"/api/personen/{p}/stil", None)]
    if t:
        wege.append(("termin", f"/api/termine/{t}", None))
    return wege


async def _nummern(c: TestClient, kopf: dict) -> dict:
    """Je eine Nummer für die Seiten mit Nummer: die oberste Zeile der jeweiligen Liste."""
    async def erste(pfad, *schluessel):
        r = await c.get(pfad, headers=kopf)
        daten = await r.json() if r.status == 200 else {}
        for s in schluessel:
            daten = daten.get(s) if isinstance(daten, dict) else (daten[0] if daten else None)
            if daten is None:
                return None
        return daten
    heute = date.today() + timedelta(days=14)
    u = await erste("/api/eingang?anzahl=1", "unterhaltungen", 0, "id")
    nachricht = None
    if u:
        r = await c.get(f"/api/unterhaltungen/{u}/nachrichten?anzahl=1", headers=kopf)
        liste = (await r.json()).get("nachrichten", []) if r.status == 200 else []
        nachricht = liste[0]["id"] if liste else None
    return {"u": u, "n": nachricht, "p": await erste("/api/personenliste", "personen", 0, "id"),
            "v": await erste("/api/vorgaenge", "vorgaenge", 0, "id"),
            "t": await erste(f"/api/termine?bis={heute}&anzahl=1&absteigend=1", "termine", 0, "id")}


def _neuer_stand(speicher) -> None:
    """Zählt den Stand weiter, als hätte sich etwas geändert (nur auf der Kopie): Alles Gemerkte verfällt."""
    speicher.db.execute("UPDATE stand SET nummer = nummer + 1 WHERE id = 1")


async def _ein_lauf(c, kopf, pfad, koerper, zaehler, waechter) -> tuple[int, float, int, float]:
    zaehler.zahl = 0
    waechter.zuruecksetzen()
    vorher = time.perf_counter()
    r = await (c.post(pfad, json=koerper, headers=kopf) if koerper is not None else c.get(pfad, headers=kopf))
    await r.read()
    dauer = time.perf_counter() - vorher
    await asyncio.sleep(2 * TAKT)  # der Wächter soll die Blockade noch zählen
    return r.status, dauer, zaehler.zahl, waechter.laengste


async def messen(datei: str) -> list[dict]:
    """Misst alle Wege auf der Datei `datei` (eine Kopie!) und gibt je Weg die drei Läufe zurück."""
    from aiohttp import web

    from .dienst import SITZUNG_WERT, SPEICHER, app_bauen  # erst hier: dienst zieht viel nach sich
    schluessel = secrets.token_urlsafe(32)
    app = app_bauen(Einstellungen(daten=datei, schluessel=schluessel))

    @web.middleware
    async def als_sitzung(anfrage, handler):  # Ausgang und Entwürfe gibt es nur mit Sitzung: die Messung tritt als eine auf
        anfrage[SITZUNG_WERT] = "messung"
        return await handler(anfrage)
    app.middlewares.append(als_sitzung)
    speicher = app[SPEICHER]
    zaehler, waechter, kopf = Zaehler(speicher.db), Waechter(), {"Authorization": f"Bearer {schluessel}"}
    ergebnis = []
    async with TestClient(TestServer(app)) as c:
        waechter.starten()
        wege = _wege(await _nummern(c, kopf))
        _neuer_stand(speicher)
        for name, pfad, koerper in wege:  # kalt: erster Abruf jedes Wegs, nach dem Start
            ergebnis.append({"weg": name, "kalt": await _ein_lauf(c, kopf, pfad, koerper, zaehler, waechter)})
        for zeile, (_, pfad, koerper) in zip(ergebnis, wege):
            zeile["warm"] = await _ein_lauf(c, kopf, pfad, koerper, zaehler, waechter)
        for zeile, (_, pfad, koerper) in zip(ergebnis, wege):
            _neuer_stand(speicher)
            zeile["neu"] = await _ein_lauf(c, kopf, pfad, koerper, zaehler, waechter)
        ergebnis.append(await _vorrat_messen(speicher, waechter))
        await waechter.beenden()
    return ergebnis


async def _vorrat_messen(speicher, waechter) -> dict:
    """Der Vorrat rechnet im eigenen Thread (#414): gemessen werden seine Dauer und was er der Schleife derweil wegnimmt."""
    _neuer_stand(speicher)

    def rechnen() -> tuple[float, int]:  # im Thread, auf einer eigenen Verbindung wie `vorrat.Rechner`
        leser = speicher.lesekopie()
        zaehler = Zaehler(leser.db)
        vorher = time.perf_counter()
        vorrat.schnappschuss(leser)
        dauer = time.perf_counter() - vorher
        leser.schliessen()
        return dauer, zaehler.zahl

    waechter.zuruecksetzen()
    dauer, zahl = await asyncio.get_running_loop().run_in_executor(None, rechnen)
    lauf = (200, dauer, zahl, waechter.laengste)
    return {"weg": "vorrat (Nebenfaden)", "kalt": lauf, "warm": lauf, "neu": lauf}


def tabelle(ergebnis: list[dict]) -> str:
    """Eine Zeile je Weg: Dauer in ms (kalt/warm/neu), Abfragen und längste Blockade der Schleife beim Lauf „neu“."""
    zeilen = [f"{'Weg':32} {'Status':>6} {'kalt ms':>8} {'warm ms':>8} {'neu ms':>8} {'Abfr.':>7} {'Block ms':>9}"]
    for z in ergebnis:
        status, _, abfragen, block = z["neu"]
        zeilen.append(f"{z['weg']:32} {status:>6} {z['kalt'][1] * 1000:>8.0f} {z['warm'][1] * 1000:>8.0f} {z['neu'][1] * 1000:>8.0f}"
                      f" {abfragen:>7} {block * 1000:>9.0f}")
    return "\n".join(zeilen)


def main(angaben: list[str]) -> int:
    if len(angaben) != 1:
        print("Aufruf: python -m inbox messen <Kopie der Datenbank>", file=sys.stderr)
        return 2
    print(tabelle(asyncio.run(messen(angaben[0]))))
    return 0
