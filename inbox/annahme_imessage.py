"""Annahme für iMessage (Paket 10a, docs/specs/feature/imessage-annahme.md): Der iMac schiebt seine Zeilen hierher.

Ein eigener, eng begrenzter Empfangsweg neben der Lese-Schnittstelle: nur im privaten Netz, mit eigenem Schlüssel, der
nur einliefern kann. Drei Riegel in dieser Reihenfolge: die Bindung an die Adresse im privaten Netz (`betreiben`), die
Absenderadresse und der Schlüssel (`_pruefen`). Alles Übrige bekommt dieselbe Antwort wie die Auffangroute des
Hauptdienstes. Ins Protokoll kommt nur die Fehlerart, nie ein Text, eine Adresse, ein Name oder ein Schlüssel.
"""
from __future__ import annotations

import asyncio
import hmac
import ipaddress
import json
import logging
import time
from collections import deque
from datetime import datetime, timedelta, timezone

from aiohttp import web

from . import dienst, regeln
from .einstellungen import Einstellungen
from .imessage_text import text_aus_attributed_body
from .regeln import Fehler
from .speicher import Speicher

KANAL = "imessage"
MARKE = "/annahme/imessage/marke"
STAPEL = "/annahme/imessage/stapel"
GRUPPEN = "/annahme/imessage/gruppen"
STAPEL_HOECHSTENS = 200  # Nachrichten je Stapel
GRUPPEN_HOECHSTENS = 500  # Gruppen je Liste
GROESSE_HOECHSTENS = 256 * 1024  # Bytes je Stapel
GRUPPE_STIL = 43  # `style` einer Gruppe in chat.db
BINDEN_VERSUCHE = 12
BINDEN_WARTEN_ERST = 1.0  # Sekunden; danach wächst die Wartezeit bis BINDEN_WARTEN_HOECHSTENS
BINDEN_WARTEN_HOECHSTENS = 60
_NETZE = (ipaddress.ip_network("100.64.0.0/10"), ipaddress.ip_network("127.0.0.1/32"), ipaddress.ip_network("::1/128"))
_APPLE = datetime(2001, 1, 1, tzinfo=timezone.utc)  # Beginn der Zeitrechnung in chat.db (Nanosekunden ab hier)
_FRUEHESTENS = datetime(1990, 1, 1, tzinfo=timezone.utc)
_LOG = logging.getLogger("inbox.annahme")
_EINSTELLUNGEN = web.AppKey("annahme_einstellungen", Einstellungen)
_SPEICHER = web.AppKey("annahme_speicher", Speicher)
_KONTO = web.AppKey("annahme_konto", int)
_GRENZE = web.AppKey("annahme_grenze", object)


def konto_einrichten(speicher: Speicher) -> int:
    konto = next((k for k in speicher.konten() if (k["kanal"], k["kurzname"]) == (KANAL, KANAL)), None)
    return (konto or speicher.konto_anlegen({"kanal": KANAL, "kurzname": KANAL, "bezeichnung": "iMessage"}))["id"]


def absender_erlaubt(adresse) -> bool:
    """Nur das private Netz (100.64.0.0/10) und Loopback. Weitergeleitete Köpfe zählen nicht."""
    if not isinstance(adresse, str):
        return False
    try:
        ip = ipaddress.ip_address(adresse)
    except ValueError:
        return False
    return any(ip in netz for netz in _NETZE)


ROWID_HOECHSTENS = 2 ** 63  # was SQLite als Ganzzahl führt; darüber ist die Zeile unbrauchbar


def binden_wartezeiten(erst: float, versuche: int) -> list[float]:
    return [min(erst * 2 ** i, BINDEN_WARTEN_HOECHSTENS) for i in range(versuche)]


def rueckblick_ab(monate: int, jetzt: datetime | None = None) -> datetime:
    jetzt = jetzt or datetime.now(timezone.utc)
    jahr, monat = divmod(jetzt.year * 12 + jetzt.month - 1 - monate, 12)
    return jetzt.replace(year=jahr, month=monat + 1, day=min(jetzt.day, 28))


def _mengengrenze(je_minute: int, uhr):
    zeiten: deque[float] = deque()

    def erlaubt() -> bool:
        jetzt = uhr()
        while zeiten and jetzt - zeiten[0] >= 60:
            zeiten.popleft()
        if len(zeiten) >= je_minute:
            return False
        zeiten.append(jetzt)
        return True
    return erlaubt


def _auffang(anfrage: web.Request) -> web.Response:
    return dienst._fehler_antwort(anfrage, Fehler("anmeldung"))


def _abgelehnt(art: str, status: int) -> web.Response:
    _LOG.warning("Annahme iMessage abgelehnt: %s", art)
    return web.json_response({"fehler": art}, status=status)


@web.middleware
async def _pruefen(anfrage: web.Request, handler):
    """Absender, Schlüssel und Menge, bevor irgendetwas gelesen wird."""
    if not absender_erlaubt(anfrage.remote):
        _LOG.warning("Annahme iMessage abgewiesen: absender")
        return _auffang(anfrage)
    if not dienst.schluessel_passt(anfrage.app[_EINSTELLUNGEN].annahme_schluessel, anfrage.headers.get("Authorization", "")):
        _LOG.warning("Annahme iMessage abgewiesen: schluessel")
        return _auffang(anfrage)  # zählt nicht zur Mengengrenze: ein Fremder sperrt den iMac nicht aus
    if not anfrage.app[_GRENZE]():
        return _abgelehnt("anfragen", 429)
    try:
        return await handler(anfrage)
    except web.HTTPException:
        raise
    except Exception as f:  # noqa: BLE001 – nur die Art des Fehlers, nie sein Text (er könnte Inhalte enthalten)
        _LOG.error("Annahme iMessage: intern (%s)", type(f).__name__)
        return web.json_response({"fehler": "intern"}, status=500)


def _ganzzahl(wert) -> bool:
    return isinstance(wert, int) and not isinstance(wert, bool)


def _stelle(z) -> dict | None:
    """`rowid` und `guid` einer Zeile, wenn beide brauchbar sind; daran rückt die Marke vor."""
    if isinstance(z, dict) and _ganzzahl(z.get("rowid")) and 0 <= z["rowid"] < ROWID_HOECHSTENS and isinstance(z.get("guid"), str) and z["guid"]:
        return {"rowid": z["rowid"], "guid": z["guid"]}
    return None


def _zeit(wert) -> datetime:
    """Zeit aus chat.db (Nanosekunden ab 2001) als Zeitpunkt; nur von 1990 bis einen Tag in der Zukunft."""
    if not _ganzzahl(wert):
        raise Fehler("eingabe")
    grenzen = [int((g - _APPLE) / timedelta(microseconds=1)) * 1000
               for g in (_FRUEHESTENS, datetime.now(timezone.utc) + timedelta(days=1))]
    if not grenzen[0] <= wert <= grenzen[1]:
        raise Fehler("eingabe")
    return _APPLE + timedelta(microseconds=wert // 1000)


def _anhaenge(wert) -> list[dict]:
    """Nur Name, Art und Größe; der Inhalt eines Anhangs wird nie übernommen."""
    if wert is None:
        return []
    if not isinstance(wert, list) or not all(isinstance(a, dict) for a in wert):
        raise Fehler("eingabe")
    ergebnis = []
    for a in wert:
        groesse = a.get("total_bytes")
        if groesse is not None and not (_ganzzahl(groesse) and 0 <= groesse < 2 ** 63):
            raise Fehler("eingabe")
        ergebnis.append({"name": regeln.text_lesen(a.get("name"), 300, "eingabe", kuerzen=True),
                         "art": regeln.text_lesen(a.get("mime_type"), 100, "eingabe", kuerzen=True), "groesse": groesse})
    return ergebnis


def _abbilden(z, vorwahl: str) -> dict:
    """Eine Zeile aus chat.db als Rohnachricht des Speichers; Fehler("eingabe"), wenn sie nicht brauchbar ist."""
    if not isinstance(z, dict) or _stelle(z) is None or z.get("is_from_me") not in (0, 1):
        raise Fehler("eingabe")
    guid = regeln.text_lesen(z["guid"], 1000, "eingabe", pflicht=True)
    chat = regeln.text_lesen(z.get("chat_identifier"), 1000, "eingabe", pflicht=True)
    text = z.get("text")
    if text is not None and not isinstance(text, str):
        raise Fehler("eingabe")
    beteiligte = z.get("participants") or []
    handle = z.get("handle") or ""
    if not isinstance(beteiligte, list):
        raise Fehler("eingabe")
    for kennung in [*beteiligte, *([handle] if handle else [])]:
        regeln.kennung_lesen(KANAL, kennung, vorwahl)  # wirft Fehler, wenn die Kennung nicht taugt
    von_mir = bool(z["is_from_me"])
    art = "gruppe" if z.get("style") == GRUPPE_STIL else "direkt"
    gegenueber = list(dict.fromkeys([*beteiligte, *([handle] if handle else [])]))
    return {"adresse": regeln.original_adresse(KANAL, art, gegenueber, vorwahl),"kennung": guid, "zeit": _zeit(z.get("date")), "richtung": "ausgehend" if von_mir else "eingehend",
            "text": text or text_aus_attributed_body(z.get("attributedBody")), "anhaenge": _anhaenge(z.get("attachments")),
            "von": None if von_mir or not handle else {"art": KANAL, "wert": handle},
            "unterhaltung": {"kennung": chat, "titel": regeln.text_lesen(z.get("display_name"), 300, "eingabe", kuerzen=True),
                             "art": art,
                             "beteiligte": [{"art": KANAL, "wert": k} for k in beteiligte]}}


def _einliefern(speicher: Speicher, konto: int, zeilen: list) -> dict:
    """Bildet die Zeilen ab und nimmt sie mit der neuen Marke in einer Transaktion auf."""
    alte = speicher.konto_marke(konto)
    marke, rohnachrichten, uebersprungen, ungueltig, gruppen = dict(alte), [], 0, 0, {}
    for z in zeilen:
        stelle = _stelle(z)
        if stelle and stelle["rowid"] > marke.get("rowid", -1):
            marke = stelle
        if isinstance(z, dict) and z.get("is_reaction"):
            uebersprungen += 1  # Reaktionen erscheinen nicht in der Inbox
            continue
        try:
            roh = _abbilden(z, speicher.landesvorwahl)
        except Fehler:
            ungueltig += 1
            continue
        chat = roh["unterhaltung"]
        if chat["art"] == "gruppe":  # die Teilnehmer der jüngsten Zeile und die jüngste Zeit zählen (#404)
            bisher = gruppen.get(chat["kennung"])
            if bisher is None or roh["zeit"] >= bisher["zuletzt"]:
                gruppen[chat["kennung"]] = {"kennung": chat["kennung"], "titel": chat["titel"], "mitglieder": chat["beteiligte"],
                                            "zuletzt": roh["zeit"]}
        rohnachrichten.append(roh)
    for gruppe in gruppen.values():
        try:
            speicher.gruppe_melden(konto, gruppe)
        except Fehler:  # unter dieser Kennung steht schon ein direkter Chat
            continue
    if ungueltig:
        _LOG.warning("Annahme iMessage: ungueltig (%d Zeilen)", ungueltig)
    ergebnis = speicher.abschnitt_aufnehmen(konto, rohnachrichten, marke if marke != alte else None)
    nicht_gewaehlt = sum(e["grund"] in ("gruppe_nicht_ausgewaehlt", "automatisch") for e in ergebnis["ergebnisse"])  # #704
    return {"aufgenommen": ergebnis["aufgenommen"], "doppelt": ergebnis["doppelt"],
            "uebersprungen": uebersprungen + ungueltig + nicht_gewaehlt, "marke": marke}


async def _stapel_lesen(anfrage: web.Request) -> list | web.Response:
    """Die Zeilen des Stapels oder die Ablehnung; zu große Stapel, bevor der Inhalt gelesen wird."""
    if anfrage.content_length is not None and anfrage.content_length > GROESSE_HOECHSTENS:
        return _abgelehnt("zu_gross", 413)
    try:
        daten = json.loads(await anfrage.read())
    except web.HTTPRequestEntityTooLarge:
        return _abgelehnt("zu_gross", 413)
    except ValueError:
        return _abgelehnt("ungueltig", 400)
    if not isinstance(daten, dict) or set(daten) != {"nachrichten"} or not isinstance(daten["nachrichten"], list):
        return _abgelehnt("ungueltig", 400)
    if len(daten["nachrichten"]) > STAPEL_HOECHSTENS:
        return _abgelehnt("zu_gross", 413)
    return daten["nachrichten"]


async def _stapel(anfrage: web.Request) -> web.Response:
    zeilen = await _stapel_lesen(anfrage)
    if isinstance(zeilen, web.Response):
        return zeilen
    speicher, konto = anfrage.app[_SPEICHER], anfrage.app[_KONTO]
    ergebnis = _einliefern(speicher, konto, zeilen)
    speicher.konto_zustand_setzen(konto, "laeuft")  # Lebenszeichen, auch bei einem leeren Stapel
    return web.json_response(ergebnis)


def gruppen_einliefern(speicher: Speicher, konto: int, gruppen: list) -> dict:
    """Die Gruppenliste des iMac (#404): je Gruppe Kennung, Titel, Teilnehmer und Zeit der letzten Nachricht, nie Text.
    Sie macht Gruppen samt Angaben für ihre Karte bekannt, auch ohne neue Nachricht; Unbrauchbares wird übersprungen."""
    gemeldet = 0
    for g in gruppen:
        try:
            if not isinstance(g, dict) or not isinstance(g.get("participants") or [], list):
                raise Fehler("eingabe")
            speicher.gruppe_melden(konto, {
                "kennung": regeln.text_lesen(g.get("chat_identifier"), 1000, "eingabe", pflicht=True),
                "titel": regeln.text_lesen(g.get("display_name"), 300, "eingabe", kuerzen=True),
                "mitglieder": [{"art": KANAL, "wert": k} for k in g.get("participants") or [] if isinstance(k, str)],
                "zuletzt": _zeit(g.get("date"))})
        except Fehler:
            continue
        gemeldet += 1
    return {"gemeldet": gemeldet}


async def _gruppen(anfrage: web.Request) -> web.Response:
    try:
        daten = json.loads(await anfrage.read())
    except web.HTTPRequestEntityTooLarge:
        return _abgelehnt("zu_gross", 413)
    except ValueError:
        return _abgelehnt("ungueltig", 400)
    if not isinstance(daten, dict) or set(daten) != {"gruppen"} or not isinstance(daten["gruppen"], list):
        return _abgelehnt("ungueltig", 400)
    if len(daten["gruppen"]) > GRUPPEN_HOECHSTENS:
        return _abgelehnt("zu_gross", 413)
    return web.json_response(gruppen_einliefern(anfrage.app[_SPEICHER], anfrage.app[_KONTO], daten["gruppen"]))


async def _marke(anfrage: web.Request) -> web.Response:
    monate = anfrage.app[_EINSTELLUNGEN].imessage_rueckblick_monate
    return web.json_response({"marke": anfrage.app[_SPEICHER].konto_marke(anfrage.app[_KONTO]),
                              "rueckblick_ab": rueckblick_ab(monate).isoformat()})


async def _nichts(anfrage: web.Request) -> web.Response:
    return _auffang(anfrage)


def app_bauen(einstellungen: Einstellungen, speicher: Speicher, konto_id: int, uhr=time.monotonic) -> web.Application:
    """Der Annahmeweg: nur die drei Routen, ohne Lese-Schnittstelle und ohne Zugriffsprotokoll (es nennte Adressen)."""
    app = web.Application(middlewares=[_pruefen], client_max_size=GROESSE_HOECHSTENS, handler_args={"access_log": None})
    app[_EINSTELLUNGEN], app[_SPEICHER], app[_KONTO] = einstellungen, speicher, konto_id
    app[_GRENZE] = _mengengrenze(einstellungen.annahme_anfragen_je_minute, uhr)
    app.on_response_prepare.append(dienst._koepfe)
    app.router.add_get(MARKE, _marke, expect_handler=dienst._erwartung)
    app.router.add_post(STAPEL, _stapel, expect_handler=dienst._erwartung)
    app.router.add_post(GRUPPEN, _gruppen, expect_handler=dienst._erwartung)
    app.router.add_route("*", "/{rest:.*}", _nichts, expect_handler=dienst._erwartung)
    return app


async def betreiben(einstellungen: Einstellungen, speicher: Speicher, konto_id: int) -> None:
    """Startet den Annahmeweg und läuft, bis der Dienst endet. Ist die Adresse noch nicht da (privates Netz fehlt),
    versucht er es in wachsenden Abständen erneut und gibt nach BINDEN_VERSUCHE mit einer Meldung auf."""
    runner = web.AppRunner(app_bauen(einstellungen, speicher, konto_id), access_log=None)
    await runner.setup()
    try:
        wartezeiten = binden_wartezeiten(BINDEN_WARTEN_ERST, BINDEN_VERSUCHE)
        for nummer, warten in enumerate(wartezeiten, 1):
            site = web.TCPSite(runner, einstellungen.annahme_host, einstellungen.annahme_port)
            try:
                await site.start()
            except OSError:
                await site.stop()
                _LOG.warning("Annahme iMessage: binden fehlgeschlagen (Versuch %d)", nummer)
                if nummer < len(wartezeiten):
                    await asyncio.sleep(warten)
                continue
            await asyncio.Event().wait()  # läuft, bis der Dienst die Aufgabe beendet
        _LOG.error("Annahme iMessage: binden aufgegeben")
    finally:
        await runner.cleanup()


def stille_pruefen(speicher: Speicher, konto_id: int, frist_sekunden: float, jetzt: datetime) -> None:
    """Läuft das Konto, hat sich der iMac aber länger als die Frist nicht gemeldet, wird es „gestört“ mit Grund „still“.
    Ein Konto, das sich nie gemeldet hat, und jeder andere Zustand bleiben unberührt; aufheben tut der nächste Stapel."""
    konto = speicher.konto(konto_id)
    if konto["zustand"] != "laeuft" or not konto["letzter_abruf"]:
        return
    zuletzt = datetime.strptime(konto["letzter_abruf"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    if jetzt - zuletzt > timedelta(seconds=frist_sekunden):
        speicher.konto_zustand_setzen(konto_id, "gestoert", "still")
        _LOG.warning("Annahme iMessage: still")


async def stille_schleife(speicher: Speicher, konto_id: int, frist_sekunden: float, takt: float = 60, jetzt=None) -> None:
    """Prüft im Takt, ob der iMac still ist; ein Fehler in einem Durchlauf beendet die Schleife nicht."""
    jetzt = jetzt or (lambda: datetime.now(timezone.utc))
    while True:
        try:
            stille_pruefen(speicher, konto_id, frist_sekunden, jetzt())
        except Exception as f:  # noqa: BLE001 – nur die Art des Fehlers, nie sein Text
            _LOG.error("Annahme iMessage: Stilleprüfung (%s)", type(f).__name__)
        await asyncio.sleep(takt)


def anhaengen(app: web.Application, einstellungen: Einstellungen, speicher: Speicher) -> None:
    """Hängt den Annahmeweg an den Hauptdienst: Er startet und endet mit ihm. Ohne Adresse oder Schlüssel geschieht nichts.
    Vor `on_cleanup` des Hauptdienstes aufrufen, damit der Weg endet, bevor der Speicher schließt."""
    schluessel = einstellungen.annahme_schluessel
    if schluessel and hmac.compare_digest(schluessel.encode(), einstellungen.schluessel.encode()):
        raise Fehler("annahme_schluessel")  # derselbe Schlüssel öffnete sonst beide Wege; er wird nie genannt
    if not (einstellungen.annahme_host and schluessel):
        return
    konto_id, aufgaben = konto_einrichten(speicher), []

    async def starten(app):
        aufgaben.append(asyncio.create_task(betreiben(einstellungen, speicher, konto_id)))
        aufgaben.append(asyncio.create_task(stille_schleife(speicher, konto_id, einstellungen.annahme_stille_minuten * 60)))

    async def enden(app):
        for aufgabe in aufgaben:
            aufgabe.cancel()
        await asyncio.gather(*aufgaben, return_exceptions=True)

    app.on_startup.append(starten)
    app.on_cleanup.append(enden)
