"""Schreiben der Notiz in einen einmaligen Termin (#76): die zweite Ausnahme von „Nur lesen an den Quellen“ (die erste ist
das Ablegen in „Gesendet“, siehe senden.py).

Es gibt nur GET und PUT, nur für Kalender der Art `caldav`, nur auf Adressen im Host des Kalenders (wie `_erlaubt` im Abruf), ohne
Weiterleitung aus diesem Host; Zugangsdaten gehen nur wie beim Abruf. Geändert wird allein die Eigenschaft DESCRIPTION; alle
anderen Zeilen bleiben Byte für Byte, SEQUENCE und Teilnehmer werden nie angefasst. Geschrieben wird nur mit If-Match auf den
gelesenen ETag; bei 412 wird einmal neu gelesen, danach bleibt der Termin unberührt. Termine werden weder angelegt noch
verschoben oder gelöscht. Der Grund eines Fehlers steht im Schreibzustand, nie ein Zugangsdatum und nie Terminhalt. Der
Konnektor bindet dieses Modul nicht ein und hat kein Schreibwerkzeug dafür.
"""
from __future__ import annotations

import asyncio
import base64
import re
import urllib.error
import urllib.request

from . import abruf_mail, termin_notiz
from .abruf_kalender import MAX_ANTWORT, _erlaubt, _NurHeimat
from .abruf_mail import Gestoert
from .einstellungen import Kalender
from .speicher import Speicher

VERBEN = ("GET", "PUT")
_FEHLER_CODES = {401: "anmeldung", 403: "anmeldung", 404: "termin", 429: "pause", 412: "veraendert"}


def _http(zugang: Kalender, verb: str, adresse: str, kopf: dict | None = None, daten: bytes | None = None) -> tuple[int, dict, bytes]:
    """Eine Anfrage; Antwort (Status, Kopfzeilen in Kleinbuchstaben, Inhalt). Fehlerstatus werden zu `Gestoert`."""
    if verb not in VERBEN or zugang.art != "caldav" or not _erlaubt(adresse, zugang.adresse):
        raise Gestoert("verbindung")
    kopf = {"User-Agent": "unified-inbox", **(kopf or {})}
    kopf["Authorization"] = "Basic " + base64.b64encode(f"{zugang.benutzer}:{zugang.passwort}".encode()).decode()
    anfrage = urllib.request.Request(adresse, data=daten, headers=kopf, method=verb)
    try:
        with urllib.request.build_opener(_NurHeimat(zugang.adresse)).open(anfrage, timeout=abruf_mail.WARTEN_NETZ) as antwort:
            return antwort.status, {k.lower(): w for k, w in antwort.headers.items()}, antwort.read(MAX_ANTWORT)
    except urllib.error.HTTPError as f:
        raise Gestoert(_FEHLER_CODES.get(f.code, "antwort")) from None
    except (OSError, ValueError):
        raise Gestoert("verbindung") from None


def _maskieren(text: str) -> str:
    """Wert einer Texteigenschaft (RFC 5545): Rückstrich, Semikolon, Komma und Zeilenumbruch maskieren."""
    return text.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\r\n", "\n").replace("\n", "\\n")


def _entmaskieren(wert: str) -> str:
    return re.sub(r"\\(.)", lambda m: "\n" if m.group(1) in "nN" else m.group(1), wert, flags=re.S)


def _falten(zeile: str, ende: str) -> str:
    """Zeilen höchstens 75 Oktette, Fortsetzung mit einem Leerzeichen; nie mitten in einem Zeichen."""
    teile, aktuell = [], ""
    for z in zeile:
        if len((aktuell + z).encode()) > 75:
            teile.append(aktuell)
            aktuell = " "
        aktuell += z
    return ende.join([*teile, aktuell])


def _trenne(logisch: str) -> tuple[str, str]:
    """Kopf (Name und Parameter) und Wert einer Inhaltszeile; ein Doppelpunkt in Anführungszeichen trennt nicht."""
    zitat = False
    for k, z in enumerate(logisch):
        zitat ^= z == '"'
        if z == ":" and not zitat:
            return logisch[:k], logisch[k + 1:]
    return logisch, ""


def _zeilen(text: str) -> list[list[str]]:
    teile = re.split(r"(\r?\n)", text)
    zeilen = [[teile[i], teile[i + 1] if i + 1 < len(teile) else ""] for i in range(0, len(teile), 2)]
    return zeilen[:-1] if zeilen and zeilen[-1] == ["", ""] else zeilen


def _beschreibung(zeilen: list[list[str]]) -> tuple:
    """(von, bis, Kopf, Wert) der DESCRIPTION des ersten Termins, Zeilen gefaltet gelesen; ohne sie (None, Einfügestelle, "", "")."""
    tiefe, fund, stelle, i = [], None, None, 0
    while i < len(zeilen):
        j = i + 1
        while j < len(zeilen) and zeilen[j][0][:1] in (" ", "\t"):
            j += 1
        kopf, wert = _trenne(zeilen[i][0] + "".join(z[0][1:] for z in zeilen[i + 1:j]))
        name = kopf.split(";")[0].upper()
        if name == "BEGIN":
            if tiefe == ["VCALENDAR", "VEVENT"] and stelle is None:
                stelle = i  # neue Eigenschaften gehören vor die erste Unterkomponente (VALARM)
            tiefe.append(wert.strip().upper())
        elif name == "END":
            if tiefe[-2:] == ["VCALENDAR", "VEVENT"]:
                return fund or (None, i if stelle is None else stelle, "", "")
            tiefe = tiefe[:-1]
        elif name == "DESCRIPTION" and tiefe == ["VCALENDAR", "VEVENT"] and fund is None:
            fund = (i, j, kopf, wert)
        i = j
    raise Gestoert("antwort")


def _geaendert(text: str, abschnitt: str) -> str | None:
    """Der Termin mit neuem Abschnitt in DESCRIPTION; None, wenn sich nichts ändert."""
    zeilen = _zeilen(text)
    von, bis, kopf, wert = _beschreibung(zeilen)
    ende = zeilen[bis - 1 if von is not None else bis][1] or "\r\n"
    alt = _entmaskieren(wert) if von is not None else ""
    neu = termin_notiz.einsetzen(alt, abschnitt)
    if neu == alt:
        return None
    zeile = [_falten(f"{kopf or 'DESCRIPTION'}:{_maskieren(neu)}", ende), ende] if neu else None
    if von is None:
        zeilen.insert(bis, zeile)
    else:
        zeilen[von:bis] = [zeile] if zeile else []
    return "".join("".join(z) for z in zeilen)


def _versuch(zugang: Kalender, adresse: str, abschnitt: str) -> tuple[bool, str]:
    """Liest, ändert und schreibt einmal; (wurde geschrieben, neuer ETag). 412 wird zu `Gestoert('veraendert')`."""
    _, kopf, roh = _http(zugang, "GET", adresse)
    etag = kopf.get("etag", "")
    if not etag:
        raise Gestoert("antwort")  # ohne ETag nie schreiben
    try:
        neu = _geaendert(roh.decode("utf-8"), abschnitt)
    except UnicodeDecodeError:
        raise Gestoert("antwort") from None
    if neu is None:
        return False, etag
    _, kopf, _ = _http(zugang, "PUT", adresse, {"If-Match": etag, "Content-Type": "text/calendar; charset=utf-8"}, neu.encode("utf-8"))
    return True, kopf.get("etag") or _http(zugang, "GET", adresse)[1].get("etag", "")


def _noetig(zustand: dict | None, zugang: Kalender, abschnitt: str) -> bool:
    """Ob geschrieben werden muss; False, wenn der Abschnitt schon so geschrieben wurde. Sonst `Gestoert` mit dem Grund."""
    if zugang.art != "caldav":
        raise Gestoert("art")
    if not zustand or not zustand["adresse"]:
        raise Gestoert("adresse")
    return not (abschnitt and zustand["pruefwert"] == termin_notiz.pruefwert(abschnitt))


def _netz(zugang: Kalender, adresse: str, abschnitt: str) -> tuple[bool, str]:
    """Der blockierende Teil: schreibt mit höchstens zwei Versuchen (bei 412 einmal neu lesen); (geschrieben, neuer ETag)."""
    for versuch in (1, 2):
        try:
            return _versuch(zugang, adresse, abschnitt)
        except Gestoert as g:
            if g.grund != "veraendert" or versuch == 2:
                raise
    raise Gestoert("veraendert")  # unerreichbar


def _festhalten(speicher: Speicher, konto_id: int, kennung: str, folge: str, abschnitt: str, ergebnis) -> dict:
    """Hält Ausgang oder Fehler im Schreibzustand fest; `ergebnis` ist (geschrieben, ETag) oder der `Gestoert`."""
    if isinstance(ergebnis, Gestoert):
        if speicher.schreibzustand(konto_id, kennung, folge):
            speicher.schreibzustand_setzen(konto_id, kennung, folge, fehler=ergebnis.grund)
        return {"ergebnis": "fehler", "fehler": ergebnis.grund}
    geschrieben, etag = ergebnis
    speicher.schreibzustand_setzen(konto_id, kennung, folge, etag=etag, pruefwert=termin_notiz.pruefwert(abschnitt) if abschnitt else "", fehler="")
    return {"ergebnis": "geschrieben" if geschrieben else "unveraendert"}


def notiz_setzen(speicher: Speicher, konto_id: int, zugang: Kalender, kennung: str, folge: str, abschnitt: str) -> dict:
    """Setzt den Abschnitt (leer: entfernt ihn) in der Notiz eines einmaligen Termins. Adresse und ETag kommen aus dem
    Schreibzustand. Antwort {ergebnis: geschrieben|unveraendert|fehler, fehler: Grund}; ein Fehler stoppt nichts weiter."""
    zustand = speicher.schreibzustand(konto_id, kennung, folge)
    try:
        if not _noetig(zustand, zugang, abschnitt):
            return {"ergebnis": "unveraendert"}
        ergebnis = _netz(zugang, zustand["adresse"], abschnitt)
    except Gestoert as g:
        ergebnis = g
    return _festhalten(speicher, konto_id, kennung, folge, abschnitt, ergebnis)


async def notiz_setzen_async(speicher: Speicher, konto_id: int, zugang: Kalender, kennung: str, folge: str, abschnitt: str) -> dict:
    """Wie `notiz_setzen`, aber das Netz läuft in einem Thread; der Speicher wird nur im Thread der Ereignisschleife berührt."""
    zustand = speicher.schreibzustand(konto_id, kennung, folge)
    try:
        if not _noetig(zustand, zugang, abschnitt):
            return {"ergebnis": "unveraendert"}
        ergebnis = await asyncio.to_thread(_netz, zugang, zustand["adresse"], abschnitt)
    except Gestoert as g:
        ergebnis = g
    return _festhalten(speicher, konto_id, kennung, folge, abschnitt, ergebnis)
