"""Schreiben der Parallel-Termine im dienstlichen Google-Kalender (#76): die dritte Ausnahme von „Nur lesen an den Quellen“
(neben dem Ablegen in „Gesendet“ und der Notiz per CalDAV).

Die Inbox legt nur eigene, stumme Termine an: ohne Gäste, `visibility=private`, `transparency=transparent`, ohne Erinnerungen,
mit `sendUpdates=none`, in Darstellung B (15 Minuten ab Terminbeginn, Titel „ⓘ“ mit bis zu zwei Namen, Beschreibung je Person).
Jeder Termin hat eine feste, aus Kennung und folge des Originals abgeleitete `id` und den privaten Merker `inbox_parallel=1`.

Technische Sperre: Vor jedem Ändern oder Löschen liest das Modul den Termin (`events.get`) und verweigert (Grund `sperre`), wenn der
Merker fehlt oder `inbox_original` und `inbox_folge` nicht zum Original passen. Geändert werden nur Titel, Beschreibung und Zeit,
und nur, wenn der ETag noch der ist, den die Inbox zuletzt geschrieben hat (sonst `veraendert`). Fremde Termine, Gäste und
Einladungen berührt nichts hiervon; es gibt nur die Verben GET, POST, PATCH und DELETE, nur für Kalender der Art `google` und nur
auf Adressen im Host des Kalenders. Der Grund eines Fehlers ist ein Kurzcode, nie ein Zugangsdatum und nie Terminhalt. Der
Konnektor bindet dieses Modul nicht ein und hat kein Schreibwerkzeug dafür.
"""
from __future__ import annotations

import base64
import hashlib
import json
import urllib.request
from datetime import datetime, timedelta, timezone
from urllib.parse import quote, urlencode

from . import google_kalender, termin_notiz, texte
from .abruf_kalender import _erlaubt, _NurHeimat
from .abruf_mail import Gestoert
from .einstellungen import Kalender

VERBEN = ("GET", "POST", "PATCH", "DELETE")
MERKER, ORIGINAL, FOLGE = "inbox_parallel", "inbox_original", "inbox_folge"
FARBE = "8"  # Grafit: der Parallel-Termin ist als „von der Inbox“ erkennbar
BLOCK = timedelta(minutes=15)
NAMEN_HOECHSTENS = 2
_CODES = {401: "anmeldung", 404: "fehlt", 409: "vorhanden", 410: "fehlt", 412: "veraendert", 429: "pause"}


def kennung(original: str, folge: str, salz: str = "") -> str:
    """Die feste `id` des Parallel-Termins (Base32hex, klein: a–v und 0–9) aus Kennung und folge des Originals. Eine gelöschte
    id bleibt bei Google vergeben; hat die Inbox selbst gelöscht, legt sie unter einem anderen `salz` neu an."""
    roh = hashlib.sha256(f"{original}\n{folge}{chr(10) + salz if salz else ''}".encode()).digest()
    return "ui" + base64.b32hexencode(roh).decode().rstrip("=").lower()


def _zeit(z: datetime) -> str:
    return z.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def inhalt(personen: list[dict], beginn: str, sprache: str = "de") -> dict:
    """Titel, Beschreibung und Zeit des Parallel-Termins. `personen`: [{name, woher, zuletzt}]; `beginn`: Zeitpunkt mit Zone."""
    namen = [n for p in personen if (n := termin_notiz.bereinigen(p.get("name"))[:60])]
    rest = len(namen) - NAMEN_HOECHSTENS
    titel = texte.text(sprache, "google.parallel_titel", namen=", ".join(namen[:NAMEN_HOECHSTENS]))
    if rest > 0:
        titel += texte.text(sprache, "google.parallel_weitere", n=rest)
    start = datetime.fromisoformat(beginn)
    return {"summary": titel, "description": "\n".join([*termin_notiz.zeilen(personen, sprache), texte.text(sprache, "google.parallel_hinweis")]),
            "beginn": _zeit(start), "ende": _zeit(start + BLOCK)}


def _koerper(e: dict) -> dict:
    return {"summary": e["summary"], "description": e["description"], "start": {"dateTime": e["beginn"]}, "end": {"dateTime": e["ende"]}}


class Schreiber:
    """Ein Durchgang gegen einen Kalender; das Zugangszeichen wird beim ersten Schreiben geholt (ein POST je Durchgang)."""

    def __init__(self, zugang: Kalender):
        self.zugang, self._zeichen = zugang, None

    def _http(self, verb: str, adresse: str, koerper: dict | None = None, kopf: dict | None = None) -> dict:
        """Eine Anfrage; Antwort als Wörterbuch (bei 204 leer). Fehlerstatus werden zu `Gestoert` mit Kurzcode."""
        if verb not in VERBEN or self.zugang.art != "google" or not _erlaubt(adresse, self.zugang.adresse):
            raise Gestoert("verbindung")
        self._zeichen = self._zeichen or google_kalender._zeichen(self.zugang)  # noqa: SLF001
        daten = json.dumps(koerper).encode() if koerper is not None else None
        anfrage = urllib.request.Request(adresse, data=daten, method=verb, headers={
            "Authorization": "Bearer " + self._zeichen, "Accept": "application/json", "User-Agent": "unified-inbox",
            **({"Content-Type": "application/json"} if daten else {}), **(kopf or {})})
        status, roh = google_kalender._senden(anfrage, _NurHeimat(self.zugang.adresse))  # noqa: SLF001
        antwort = google_kalender._json(roh) or {}  # noqa: SLF001
        if status < 400:
            return antwort
        if status == 403:
            gruende = {e.get("reason") for e in (antwort.get("error") or {}).get("errors") or [] if isinstance(e, dict)}
            raise Gestoert("pause" if gruende & google_kalender._KONTINGENT else "recht")  # noqa: SLF001
        raise Gestoert(_CODES.get(status, "antwort"))

    def _adresse(self, ereignis_id: str = "", **abfrage) -> str:
        adresse = self.zugang.adresse + ("/" + quote(ereignis_id, safe="") if ereignis_id else "")
        return adresse + ("?" + urlencode(abfrage) if abfrage else "")

    def _lesen(self, ereignis_id: str) -> dict | None:
        """Der Termin oder None, wenn es ihn nicht gibt; ein abgesagter (vom Betreiber gelöschter) kommt mit status=cancelled."""
        try:
            return self._http("GET", self._adresse(ereignis_id))
        except Gestoert as g:
            if g.grund == "fehlt":
                return None
            raise

    @staticmethod
    def _sperre(ereignis: dict, original: str | None = None, folge: str | None = None) -> None:
        """Die technische Sperre: nur Termine mit dem Merker der Inbox (und, wenn genannt, zu diesem Original)."""
        privat = (ereignis.get("extendedProperties") or {}).get("private") or {}
        if privat.get(MERKER) != "1" or (original is not None and (privat.get(ORIGINAL) != original or privat.get(FOLGE, "") != folge)):
            raise Gestoert("sperre")

    def anlegen(self, original: str, folge: str, e: dict, salz: str = "") -> tuple[str, str]:
        """Legt den Parallel-Termin an; (id, ETag). Gibt es die id schon (auch als gelöschter Eintrag), `Gestoert('vorhanden')`."""
        ereignis_id = kennung(original, folge, salz)
        koerper = {"id": ereignis_id, **_koerper(e), "visibility": "private", "transparency": "transparent", "colorId": FARBE,
                   "reminders": {"useDefault": False, "overrides": []},
                   "extendedProperties": {"private": {MERKER: "1", ORIGINAL: original, FOLGE: folge}}}
        antwort = self._http("POST", self._adresse(sendUpdates="none"), koerper)
        return ereignis_id, antwort.get("etag", "")

    def _vorhanden(self, ereignis_id: str, original: str, folge: str) -> dict:
        """Der Parallel-Termin, gelesen und durch die Sperre geprüft; `entfernt`, wenn der Betreiber ihn gelöscht hat."""
        ist = self._lesen(ereignis_id)
        if ist is None or ist.get("status") == "cancelled":
            raise Gestoert("entfernt")
        self._sperre(ist, original, folge)
        return ist

    def aendern(self, ereignis_id: str, original: str, folge: str, e: dict, etag: str) -> str:
        """Setzt Titel, Beschreibung und Zeit; neuer ETag. `etag`: der zuletzt geschriebene, sonst `veraendert`."""
        ist = self._vorhanden(ereignis_id, original, folge)
        if ist.get("etag") != etag:
            raise Gestoert("veraendert")
        return self._http("PATCH", self._adresse(ereignis_id, sendUpdates="none"), _koerper(e), {"If-Match": ist.get("etag", "*")}).get("etag", "")

    def uebernehmen(self, original: str, folge: str, e: dict, salz: str = "") -> tuple[str, str]:
        """Für den Fall, dass die id schon vergeben ist (Zustand verloren): (id, ETag), wenn der Termin genau so schon dasteht;
        sonst `veraendert` (er wird nie überschrieben), `entfernt`, wenn er gelöscht ist."""
        ereignis_id = kennung(original, folge, salz)
        ist = self._vorhanden(ereignis_id, original, folge)
        try:  # Google nennt die Zeit in der Zeitzone des Kalenders: nach dem Zeitpunkt vergleichen, nicht nach dem Text
            zeiten = [_zeit(datetime.fromisoformat(ist[feld]["dateTime"])) for feld in ("start", "end")]
        except (KeyError, TypeError, ValueError):
            raise Gestoert("veraendert") from None
        if (ist.get("summary"), ist.get("description"), *zeiten) != (e["summary"], e["description"], e["beginn"], e["ende"]):
            raise Gestoert("veraendert")
        return ereignis_id, ist.get("etag", "")

    def loeschen(self, ereignis_id: str, original: str, folge: str) -> None:
        """Entfernt den Parallel-Termin; gibt es ihn nicht (mehr), geschieht nichts."""
        ist = self._lesen(ereignis_id)
        if ist is not None and ist.get("status") != "cancelled":
            self._sperre(ist, original, folge)
            self._entfernen(ist)

    def _entfernen(self, ist: dict) -> None:
        self._http("DELETE", self._adresse(ist["id"], sendUpdates="none"), None, {"If-Match": ist.get("etag", "*")})

    def alle_entfernen(self) -> int:
        """Entfernt jeden Parallel-Termin des Kalenders (Suche über den Merker, ohne Zeitgrenze); Zahl der entfernten."""
        gefunden, abfrage = [], {"privateExtendedProperty": f"{MERKER}=1", "maxResults": "2500"}
        for _ in range(google_kalender.SEITEN_HOECHSTENS):
            seite = self._http("GET", self._adresse(**abfrage))
            gefunden += [e["id"] for e in seite.get("items") or [] if isinstance(e, dict) and isinstance(e.get("id"), str)]
            if not isinstance(seite.get("nextPageToken"), str):
                break
            abfrage["pageToken"] = seite["nextPageToken"]
        zahl = 0
        for ereignis_id in gefunden:
            ist = self._lesen(ereignis_id)  # die Sperre gilt auch hier: erst lesen, dann prüfen, dann löschen
            if ist is not None and ist.get("status") != "cancelled":
                self._sperre(ist)
                self._entfernen(ist)
                zahl += 1
        return zahl
