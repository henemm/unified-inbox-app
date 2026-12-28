"""Der Job nach dem Abruf eines Kalenders (#76): gleicht die Notizen einmaliger Termine mit den Angaben zur Person ab.

Er läuft nur für Kalender der Art caldav mit dem Schalter notiz=ja und nach einem gelungenen Abruf desselben Kalenders. Der
Abschnitt (termin_notiz) nennt je externer Person Name, Herkunft und letztes Thema, nur aus Tatsachen des Speichers. Personen mit
„Nicht für Claude“ (Person oder Konto), vergessene und nicht zugeordnete Kennungen erscheinen nie. Serientermine, abgesagte,
Termine ohne solche Person und Termine in der Vergangenheit werden nie neu beschrieben; ein vorhandener Abschnitt wird dort
entfernt, wo keine Person mehr bleibt. Steht der Schalter auf nein, entfernt der Job alle eigenen Abschnitte und löscht den
Schreibzustand. Ein Fehler hier lässt den Abruf grün; Schreibfehler stehen als Kurzcode im Schreibzustand.
"""
from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timezone

from . import abruf_kalender, schreiben_kalender, texte
from .einstellungen import Kalender
from .regeln import Fehler
from .speicher import Speicher

_LOG = logging.getLogger("inbox.abruf")


def notiz_fehler(speicher: Speicher, konto_id: int) -> int:
    """Zahl der Termine eines Kalenders, deren Notiz zuletzt nicht geschrieben werden konnte (für die Anzeige der Konten)."""
    return sum(1 for z in speicher.schreibzustaende(konto_id) if z["fehler"] not in ("", "entfernt", "weg"))  # „entfernt“: der Betreiber wollte es so, „weg“: die Inbox hat selbst gelöscht


def _vergangen(termin: dict, jetzt: datetime) -> bool:
    ende = termin["ende"] or termin["beginn"]
    if termin["ganztags"]:
        return ende[:10] < jetzt.date().isoformat()
    return ende < jetzt.strftime("%Y-%m-%dT%H:%M:%SZ")


def _thema(speicher: Speicher, person_id: int) -> str:
    gefunden = speicher.unterhaltungen(person=person_id, anzahl=1, fuer_claude=True)["unterhaltungen"]
    return gefunden[0]["titel"] if gefunden else ""


async def _personen(speicher: Speicher, termin: dict) -> list[dict]:
    """Die externen Personen eines Termins, die Claude sehen darf, mit Name, Herkunft und letztem Thema. Nach jeder Person kommt
    der Dienst dran (#490): Ein Termin mit vielen Gästen brauchte an der Instanz sonst bis 280 ms am Stück."""
    personen, gesehen = [], set()
    for kennung in [termin["veranstalter"], *termin["teilnehmer"]]:
        person = kennung and kennung["person"]
        if not person or person["id"] in gesehen or not speicher._ist_extern(kennung["art"], kennung["wert"], kennung["eigen"]):  # noqa: SLF001
            continue
        gesehen.add(person["id"])
        await asyncio.sleep(0)
        try:
            p = speicher.person(person["id"], fuer_claude=True)
        except Fehler:
            continue  # verborgen oder vergessen: erscheint nie
        personen.append({"name": p["name"], "woher": p["woher"]["text"] or "", "zuletzt": _thema(speicher, p["id"])})
    return personen


async def _wunsch(speicher: Speicher, konto_id: int, jetzt: datetime) -> tuple[dict, set]:
    """({(Kennung, folge): Abschnitt}, Schlüssel vergangener Termine mit Abschnitt, die unberührt bleiben)."""
    try:
        speicher.konto(konto_id, fuer_claude=True)
        frei = True
    except Fehler:
        frei = False  # das Konto ist „Nicht für Claude“: nie schreiben, vorhandenes entfernen
    wunsch, unberuehrt = {}, set()
    for t in speicher.termine(konto=konto_id):
        if t["folge"]:
            continue
        schluessel = (t["kennung"], t["folge"])
        abschnitt = schreiben_kalender.termin_notiz.abschnitt(await _personen(speicher, t)) if frei else ""
        if abschnitt and _vergangen(t, jetzt):
            unberuehrt.add(schluessel)
        else:
            wunsch[schluessel] = abschnitt
    return wunsch, unberuehrt


async def _abschalten(speicher: Speicher, konto_id: int, zugang: Kalender) -> dict:
    """Schalter nein: entfernt alle eigenen Abschnitte; der Schreibzustand wird erst gelöscht, wenn keiner mehr offen ist."""
    zahlen, offen = {"geschrieben": 0, "entfernt": 0, "fehler": 0}, False
    for z in speicher.schreibzustaende(konto_id):
        if not z["pruefwert"] or zugang.art != "caldav" or z["fehler"] == "termin":
            continue  # ohne Prüfwert nichts zu entfernen; ein an der Quelle verschwundener Termin hat nichts mehr zu entfernen
        ergebnis = await schreiben_kalender.notiz_setzen_async(speicher, konto_id, zugang, z["kennung"], z["folge"], "")
        fehler = ergebnis["ergebnis"] == "fehler"
        zahlen["fehler" if fehler else "entfernt"] += 1
        offen = offen or fehler
    if not offen:
        speicher.schreibzustand_loeschen(konto_id)
    return zahlen


async def notizen_abgleichen(speicher: Speicher, konto_id: int, zugang: Kalender, jetzt: datetime | None = None) -> dict:
    """Ein Durchgang für einen Kalender. Antwort: {geschrieben, entfernt, fehler}."""
    if not zugang.notiz or zugang.art != "caldav":
        return await _abschalten(speicher, konto_id, zugang)
    wunsch, unberuehrt = await _wunsch(speicher, konto_id, jetzt or datetime.now(timezone.utc))
    zahlen = {"geschrieben": 0, "entfernt": 0, "fehler": 0}
    for z in speicher.schreibzustaende(konto_id):
        schluessel = (z["kennung"], z["folge"])
        abschnitt = wunsch.get(schluessel, "")
        if schluessel not in wunsch and schluessel not in unberuehrt and (z["fehler"] == "termin" or not z["pruefwert"]):
            speicher.schreibzustand_entfernen(konto_id, *schluessel)  # der Termin ist weg und es ist nichts mehr zu entfernen
            continue
        if schluessel in unberuehrt or (not abschnitt and (not z["pruefwert"] or z["fehler"] == "termin")):
            continue
        ergebnis = await schreiben_kalender.notiz_setzen_async(speicher, konto_id, zugang, *schluessel, abschnitt)
        if ergebnis["ergebnis"] == "fehler":
            zahlen["fehler"] += 1
        elif ergebnis["ergebnis"] == "geschrieben":
            zahlen["geschrieben" if abschnitt else "entfernt"] += 1
    return zahlen


async def abrufen(speicher: Speicher, konto_id: int, zugang: Kalender, **angaben) -> dict:
    """Der Abruf eines Kalenders (`abruf_kalender.abrufen`) und danach der Job; ein Fehler im Job lässt den Abruf grün."""
    ergebnis = await abruf_kalender.abrufen(speicher, konto_id, zugang, **angaben)
    try:
        await notizen_abgleichen(speicher, konto_id, zugang, angaben.get("jetzt"))
    except Exception as f:  # noqa: BLE001 – nur die Art des Fehlers, nie sein Text: Er könnte Inhalte enthalten
        _LOG.error("Notiz %s: unerwarteter Fehler %s", zugang.kurzname, type(f).__name__)
    return ergebnis
