"""Der Job nach dem Abruf eines Google-Kalenders (#76): gleicht die stummen Parallel-Termine mit den Angaben zur Person ab.

Er läuft nur für Kalender der Art google und nach einem gelungenen Abruf desselben Kalenders. Für jeden künftigen, nicht abgesagten und
nicht abgelehnten, nicht ganztägigen Termin der nächsten FENSTER_TAGE Tage mit mindestens einer bekannten externen Person (Regeln wie
in notiz_job) legt er einen Parallel-Termin an (schreiben_google), je Instanz einer Serie einen eigenen. Verschiebt der Organisator
den Termin, folgt der Parallel-Termin; fällt der Termin weg, wird er gelöscht. Hat der Betreiber den Parallel-Termin gelöscht, bleibt
er gelöscht; hat er ihn geändert, wird er nicht mehr überschrieben (Zustand `entfernt` und `veraendert`). Vergangene Termine bleiben
unberührt, ihr Parallel-Termin bleibt als Verlauf stehen. Steht der Schalter auf nein, entfernt der Job alle Parallel-Termine des
Kalenders (Suche über den Merker, auch bei verlorenem Zustand) und löscht den Schreibzustand. Ein Fehler hier lässt den Abruf grün; Schreibfehler stehen als
Kurzcode im Schreibzustand. Die Ablage im Schreibzustand: adresse = Kennung des Parallel-Termins, etag = zuletzt geschriebener,
pruefwert = Prüfwert von Titel, Beschreibung und Zeit. Ein eigener Zustand je Kalender (MERKER) hält fest, ob der Schalter je an war
(dann entfernt „nein“ alle Parallel-Termine, auch wenn einzelne Zustände fehlen; sonst fragt der Job Google nichts) und zählt die
Generation: Eine gelöschte Kennung bleibt bei Google vergeben, darum legt die Inbox nach eigenem Löschen (Schalter nein, Person
fällt weg, Termin verlässt das Fenster) unter einer neuen Kennung neu an. Hat der Betreiber gelöscht, bleibt es gelöscht.
"""
from __future__ import annotations

import asyncio
import json
import logging
from datetime import datetime, timedelta, timezone

from . import abruf_kalender, notiz_job, schreiben_google, termin_notiz
from .abruf_mail import Gestoert
from .einstellungen import Kalender
from .regeln import Fehler
from .speicher import Speicher

_LOG = logging.getLogger("inbox.abruf")
FENSTER_TAGE = 14
RUECKBLICK_TAGE = 60  # so weit zurück sieht der Job Termine, um sie als vergangen abzulegen (auch nach längerer Pause des Dienstes)
_BETREIBER = ("entfernt", "veraendert")  # der Betreiber hat den Parallel-Termin gelöscht oder geändert: nie mehr schreiben
MERKER = ("__parallel__", "")  # Zustand je Kalender: adresse „an“/„aus“ (war der Schalter an?), pruefwert = Ausgabe der Kennungen
WEG = "weg"  # die Inbox hat den Parallel-Termin selbst gelöscht: etag = Zahl der Löschungen (für die nächste Kennung)
_ERLEDIGT = ("", "entfernt", WEG)


def _abgelehnt(termin: dict) -> bool:
    return any(k["eigen"] and k.get("zusage") == "abgesagt" for k in termin["teilnehmer"])


def _wunsch(speicher: Speicher, konto_id: int, jetzt: datetime) -> tuple[dict, set]:
    """({(Kennung, folge): Inhalt des Parallel-Termins}, Schlüssel vergangener Termine, die unberührt bleiben)."""
    try:
        speicher.konto(konto_id, fuer_claude=True)
        frei = True
    except Fehler:
        frei = False  # das Konto ist „Nicht für Claude“: nie schreiben, vorhandenes entfernen
    von, bis = ((jetzt + timedelta(days=t)).date().isoformat() for t in (-RUECKBLICK_TAGE, FENSTER_TAGE))
    wunsch, vorbei = {}, set()
    for t in speicher.termine(von=von, bis=bis):
        if t["konto"]["id"] != konto_id:
            continue
        schluessel = (t["kennung"], t["folge"])
        if notiz_job._vergangen(t, jetzt):  # noqa: SLF001
            vorbei.add(schluessel)
        elif frei and not t["ganztags"] and not _abgelehnt(t) and (personen := notiz_job._personen(speicher, t)):  # noqa: SLF001
            wunsch[schluessel] = schreiben_google.inhalt(personen, t["beginn"])
    return wunsch, vorbei


def _pruefwert(inhalt: dict) -> str:
    return termin_notiz.pruefwert(json.dumps(inhalt, sort_keys=True))


async def _netz(aufruf, *angaben):
    """(Ergebnis, Grund): das Netz läuft in einem Thread; der Speicher wird nur im Thread der Ereignisschleife berührt."""
    try:
        return await asyncio.to_thread(aufruf, *angaben), ""
    except Gestoert as g:
        return None, g.grund


def _salz(generation: int, anzahl: int) -> str:
    return f"{generation}.{anzahl}" if generation or anzahl else ""


def _anzahl(schluessel: tuple, generation: int, ereignis_id: str) -> int:
    """Wie oft die Inbox unter diesem Schlüssel schon selbst gelöscht hat, aus der Kennung des lebenden Parallel-Termins."""
    return next((n for n in range(100) if schreiben_google.kennung(*schluessel, _salz(generation, n)) == ereignis_id), 0)


async def _abschalten(speicher: Speicher, konto_id: int, schreiber: schreiben_google.Schreiber, zahlen: dict) -> dict:
    """Schalter nein: entfernt alle Parallel-Termine, wenn der Schalter je an war; sonst fragt der Job Google nichts."""
    marke = speicher.schreibzustand(konto_id, *MERKER)
    if marke is None or marke["adresse"] != "an":
        return zahlen
    anzahl, grund = await _netz(schreiber.alle_entfernen)
    if grund:
        speicher.schreibzustand_setzen(konto_id, *MERKER, fehler=grund)
        zahlen["fehler"] += 1
        return zahlen
    speicher.schreibzustand_loeschen(konto_id)
    speicher.schreibzustand_setzen(konto_id, *MERKER, adresse="aus", pruefwert=str(int(marke["pruefwert"] or 0) + 1))  # neue Generation
    zahlen["entfernt"] = anzahl
    return zahlen


async def _weg(speicher: Speicher, konto_id: int, schreiber: schreiben_google.Schreiber, schluessel: tuple, z: dict, generation: int,
               zahlen: dict) -> None:
    """Der Termin zum Zustand ist weg oder hat keine Person mehr: Parallel-Termin löschen und die Löschung vermerken."""
    if not z["adresse"] or z["fehler"] == "entfernt":
        if z["fehler"] != WEG:
            speicher.schreibzustand_entfernen(konto_id, *schluessel)  # nichts (mehr) da, oder der Betreiber hat es gelöscht
        return
    _, grund = await _netz(schreiber.loeschen, z["adresse"], *schluessel)
    if grund:
        speicher.schreibzustand_setzen(konto_id, *schluessel, fehler=grund)
        zahlen["fehler"] += 1
        return
    zahlen["entfernt"] += 1
    speicher.schreibzustand_setzen(konto_id, *schluessel, adresse="", etag=str(_anzahl(schluessel, generation, z["adresse"]) + 1),
                                   pruefwert="", fehler=WEG)


async def _anlegen(schreiber: schreiben_google.Schreiber, schluessel: tuple, inhalt: dict, salz: str) -> tuple:
    """((Kennung, ETag) oder None, Grund); ist die Kennung vergeben (Zustand verloren), wird der Termin nur übernommen."""
    ergebnis, grund = await _netz(schreiber.anlegen, *schluessel, inhalt, salz)
    if grund == "vorhanden":
        return await _netz(schreiber.uebernehmen, *schluessel, inhalt, salz)
    return ergebnis, grund


async def _setzen(speicher: Speicher, konto_id: int, schreiber: schreiben_google.Schreiber, schluessel: tuple, inhalt: dict,
                  z: dict | None, generation: int, zahlen: dict) -> None:
    """Legt den Parallel-Termin an oder gleicht ihn an; hält Ausgang oder Fehler im Schreibzustand fest."""
    pruefwert = _pruefwert(inhalt)
    angelegt = bool(z and z["adresse"])
    if angelegt and (z["fehler"] in _BETREIBER or (z["pruefwert"] == pruefwert and not z["fehler"])):
        return
    if angelegt:
        etag, grund = await _netz(schreiber.aendern, z["adresse"], *schluessel, inhalt, z["etag"])
        ereignis_id, art = z["adresse"], "geaendert"
    else:
        salz = _salz(generation, int(z["etag"]) if z and z["fehler"] == WEG else 0)
        ergebnis, grund = await _anlegen(schreiber, schluessel, inhalt, salz)
        (ereignis_id, etag), art = ergebnis or (schreiben_google.kennung(*schluessel, salz), ""), "angelegt"
    if grund:
        # gelöscht oder geändert vom Betreiber: die Kennung merken, damit der Job nicht in jedem Lauf von neuem anlegt
        speicher.schreibzustand_setzen(konto_id, *schluessel, fehler=grund, **({"adresse": ereignis_id} if grund in _BETREIBER else {}))
        zahlen["fehler"] += grund not in _BETREIBER
        return
    speicher.schreibzustand_setzen(konto_id, *schluessel, adresse=ereignis_id, etag=etag, pruefwert=pruefwert, fehler="")
    zahlen[art] += 1


async def parallel_abgleichen(speicher: Speicher, konto_id: int, zugang: Kalender, jetzt: datetime | None = None) -> dict:
    """Ein Durchgang für einen Google-Kalender. Antwort: {angelegt, geaendert, entfernt, fehler}."""
    zahlen = {"angelegt": 0, "geaendert": 0, "entfernt": 0, "fehler": 0}
    if zugang.art != "google":
        return zahlen
    schreiber = schreiben_google.Schreiber(zugang)
    if not zugang.parallel:
        return await _abschalten(speicher, konto_id, schreiber, zahlen)
    marke = speicher.schreibzustand(konto_id, *MERKER)
    if marke is None or marke["adresse"] != "an" or marke["fehler"]:
        speicher.schreibzustand_setzen(konto_id, *MERKER, adresse="an", fehler="", **({} if marke else {"pruefwert": "0"}))
    generation = int((marke or {}).get("pruefwert") or 0)
    wunsch, vorbei = _wunsch(speicher, konto_id, jetzt or datetime.now(timezone.utc))
    zustaende = {(z["kennung"], z["folge"]): z for z in speicher.schreibzustaende(konto_id)}
    zustaende.pop(MERKER, None)
    for schluessel, z in zustaende.items():
        if schluessel in vorbei:
            speicher.schreibzustand_entfernen(konto_id, *schluessel)  # vorbei: der Parallel-Termin bleibt als Verlauf stehen
        elif schluessel not in wunsch:
            await _weg(speicher, konto_id, schreiber, schluessel, z, generation, zahlen)
    for schluessel, inhalt in wunsch.items():
        await _setzen(speicher, konto_id, schreiber, schluessel, inhalt, zustaende.get(schluessel), generation, zahlen)
    return zahlen


async def abrufen(speicher: Speicher, konto_id: int, zugang: Kalender, **angaben) -> dict:
    """Der Abruf eines Kalenders (`abruf_kalender.abrufen`) und danach der Job; ein Fehler im Job lässt den Abruf grün."""
    ergebnis = await abruf_kalender.abrufen(speicher, konto_id, zugang, **angaben)
    try:
        await parallel_abgleichen(speicher, konto_id, zugang, angaben.get("jetzt"))
    except Exception as f:  # noqa: BLE001 – nur die Art des Fehlers, nie sein Text: Er könnte Inhalte enthalten
        _LOG.error("Parallel %s: unerwarteter Fehler %s", zugang.kurzname, type(f).__name__)
    return ergebnis
