"""Web-Push auf dem Gerät (#26): Schlüssel nach VAPID (RFC 8292), Verschlüsselung nach RFC 8291 (aes128gcm) und Senden.

Eine Mitteilung trägt ihren Anlass (ANLAESSE), dazu Name und Inhalt (#732, inbox/mitteilungstext.py), nur verschlüsselt
und nie ins Protokoll; feste Wörter holt der Service Worker aus dem Textkatalog. Wann ein Anlass eintritt, prüft der Wächter
(#27, nach Wahl B in #523 jedes Ereignis sofort, ohne eigene Ruhezeit: die regelt das Gerät). Abos legt nur ein Gerät mit Sitzung an (inbox/dienst.py), je
Passkey höchstens eines. Endpunkte werden geprüft, bevor sie gespeichert oder angefragt werden: nur `https`, kein
Loopback, kein privates Netz, keine rohe IP (Schutz vor Anfragen ins eigene Netz). Antwortet der Push-Dienst mit 404
oder 410, ist das Abo abgelaufen und fällt weg; andere Fehler werden nur gezählt.
"""
from __future__ import annotations

import asyncio
import base64
import ipaddress
import json
import logging
import os
import re
from datetime import datetime, time, timedelta, timezone
from urllib.parse import urlsplit

import aiohttp
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from . import kurz, mitteilungstext

ANLAESSE = ("probe", "nachricht", "wichtig", "vorgang", "nachfassen", "termin", "ueberblick", "quelle")
ENDPUNKT_HOECHSTENS = 512  # Zeichen
VAPID_GILT = timedelta(hours=12)  # höchstens so lange gilt der Kopf (RFC 8292 erlaubt bis 24 Stunden)
TTL = 24 * 3600  # Sekunden, die der Push-Dienst eine Mitteilung für ein gerade nicht erreichbares Gerät aufhebt
DATENSATZ = 4096  # Größe eines Datensatzes nach RFC 8188; eine Mitteilung passt immer in einen
SENDEN_ZEIT = 15  # Sekunden je Anfrage an einen Push-Dienst
WAECHTER_TAKT_WARTEND = 5  # Sekunden, solange eine Mitteilung auf ihre Zusammenfassung wartet
WAECHTER_TAKT = 60  # Sekunden zwischen zwei Läufen des Wächters (#27)
AUSFALL_NACH = timedelta(minutes=30)  # so lange gestört, dann meldet eine Quelle (#27)
TERMIN_VORHER = timedelta(minutes=30)  # so lange vor dem Beginn meldet sich ein Termin (#523)
NACHFASSEN_AB = time(7, 30)  # Nachfassen hängt am Tag: frühestens dann (Ortszeit der Instanz), sonst käme es um Mitternacht (#523)
# Namen, die nur im eigenen Netz aufgelöst werden (RFC 6761, 6762, 8375 und verbreitete Gewohnheit).
_LOKALE_ENDUNGEN = ("localhost", "local", "internal", "lan", "home.arpa", "intranet")
_NAME = re.compile(r"^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$")
_B64URL = re.compile(r"^[A-Za-z0-9_-]+={0,2}$")
_LOG = logging.getLogger("inbox.mitteilungen")
_ZAHLEN = {"zahl", "nr"}  # die übrigen Angaben sind Texte
_ANGABEN = _ZAHLEN | {"kanal", "beginn", "titel", "gruppe", "text", "anhang", "ort", "quelle"}


def _b64e(daten: bytes) -> str:
    return base64.urlsafe_b64encode(daten).rstrip(b"=").decode()


def _b64d(text, laenge: int) -> bytes:
    """base64url mit genau `laenge` Byte; sonst ValueError."""
    if not isinstance(text, str) or not _B64URL.fullmatch(text):
        raise ValueError("schluessel")
    roh = base64.urlsafe_b64decode(text.rstrip("=") + "=" * (-len(text.rstrip("=")) % 4))
    if len(roh) != laenge:
        raise ValueError("schluessel")
    return roh


def _punkt(schluessel: ec.EllipticCurvePublicKey) -> bytes:
    return schluessel.public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)


def _empfaenger(p256dh) -> tuple[bytes, ec.EllipticCurvePublicKey]:
    """Der öffentliche Schlüssel des Browsers: 65 Byte, ein Punkt auf P-256."""
    roh = _b64d(p256dh, 65)
    if roh[0] != 4:
        raise ValueError("schluessel")
    try:
        return roh, ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), roh)
    except ValueError:
        raise ValueError("schluessel") from None


def endpunkt_pruefen(endpoint) -> str:
    """Gibt den Endpunkt zurück, wenn er angefragt werden darf; sonst ValueError."""
    if not isinstance(endpoint, str) or not endpoint or len(endpoint) > ENDPUNKT_HOECHSTENS:
        raise ValueError("endpunkt")
    if not endpoint.isascii() or any(ord(z) <= 32 or z in "\\#" for z in endpoint):
        raise ValueError("endpunkt")
    try:
        teile = urlsplit(endpoint)
        teile.port  # noqa: B018 – prüft den Port (ValueError, wenn er keiner ist)
    except ValueError:
        raise ValueError("endpunkt") from None
    if teile.scheme != "https" or "@" in teile.netloc or not teile.hostname:
        raise ValueError("endpunkt")
    host = teile.hostname.rstrip(".")
    try:
        ipaddress.ip_address(host)
    except ValueError:
        pass
    else:
        raise ValueError("endpunkt")  # rohe IP, gleich welche
    namen = host.split(".")
    if len(namen) < 2 or namen[-1].isdigit() or not all(_NAME.fullmatch(n) for n in namen):
        raise ValueError("endpunkt")  # Name ohne Punkt, verkürzte oder als Zahl geschriebene IPv4
    if any(host == e or host.endswith("." + e) for e in _LOKALE_ENDUNGEN):
        raise ValueError("endpunkt")
    return endpoint


def _ursprung(endpoint: str) -> str:
    teile = urlsplit(endpoint)
    port = teile.port
    return f"{teile.scheme}://{teile.hostname}" + (f":{port}" if port and port != 443 else "")


def verschluesseln(klartext: bytes, p256dh: str, auth: str, *, salt: bytes | None = None,
                   server_schluessel: ec.EllipticCurvePrivateKey | None = None) -> bytes:
    """Verschlüsselt eine Nutzlast für ein Abo nach RFC 8291 (aes128gcm, ein Datensatz). `salt` und `server_schluessel`
    gibt nur der Test vor (Testvektor); sonst sind beide je Mitteilung neu und zufällig."""
    ua_roh, ua = _empfaenger(p256dh)
    geheim_auth = _b64d(auth, 16)
    if len(klartext) + 1 + 16 > DATENSATZ:
        raise ValueError("zu_lang")
    salt = os.urandom(16) if salt is None else salt
    server = server_schluessel or ec.generate_private_key(ec.SECP256R1())
    as_roh = _punkt(server.public_key())
    geteilt = server.exchange(ec.ECDH(), ua)
    ikm = HKDF(hashes.SHA256(), 32, geheim_auth, b"WebPush: info\x00" + ua_roh + as_roh).derive(geteilt)
    cek = HKDF(hashes.SHA256(), 16, salt, b"Content-Encoding: aes128gcm\x00").derive(ikm)
    nonce = HKDF(hashes.SHA256(), 12, salt, b"Content-Encoding: nonce\x00").derive(ikm)
    inhalt = AESGCM(cek).encrypt(nonce, klartext + b"\x02", None)  # 0x02: letzter Datensatz, ohne Auffüllen
    return salt + DATENSATZ.to_bytes(4, "big") + bytes([len(as_roh)]) + as_roh + inhalt


async def _http_senden(endpoint: str, kopf: dict, koerper: bytes) -> int:
    """Der echte Versand: eine POST-Anfrage, ohne Weiterleitungen zu folgen; zurück kommt nur der Status."""
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=SENDEN_ZEIT)) as sitzung:
        async with sitzung.post(endpoint, headers=kopf, data=koerper, allow_redirects=False) as antwort:
            return antwort.status


class Mitteilungen:
    """Abos und Senden. `adresse` ist INBOX_ADRESSE (Betreff des VAPID-Kopfs); ohne sie ist nichts verfügbar.
    `sender` ersetzt in Tests den Versand (async (endpoint, kopf, koerper) -> Status), `uhr` die Zeit."""

    def __init__(self, speicher, adresse: str, sender=None, uhr=None):
        self.speicher = speicher
        self.adresse = adresse or ""
        self._sender = sender or _http_senden
        self._uhr = uhr or (lambda: datetime.now(timezone.utc))
        self._privat: ec.EllipticCurvePrivateKey | None = None
        self.anstossen = None  # stößt die Zusammenfassung an (inbox/kurz.py); None: es wird nie gewartet

    def verfuegbar(self) -> bool:
        return bool(self.adresse)

    def _zeit(self) -> str:
        return self._uhr().astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    # ---- Schlüssel des Dienstes ---------------------------------------------------------------------------------

    def _schluessel(self) -> ec.EllipticCurvePrivateKey:
        """Das VAPID-Schlüsselpaar; beim ersten Bedarf erzeugt und in der Datenbank abgelegt (eine Zeile)."""
        if self._privat is None:
            neu = ec.generate_private_key(ec.SECP256R1()).private_numbers().private_value.to_bytes(32, "big")
            gespeichert = self.speicher.push_schluessel(_b64e(neu), self._zeit())
            self._privat = ec.derive_private_key(int.from_bytes(_b64d(gespeichert, 32), "big"), ec.SECP256R1())
        return self._privat

    def oeffentlicher_schluessel(self) -> str:
        """Der öffentliche Teil (65 Byte, base64url), den der Browser beim Abonnieren als applicationServerKey braucht."""
        return _b64e(_punkt(self._schluessel().public_key()))

    def vapid_kopf(self, endpoint: str) -> str:
        """Kopf `Authorization` nach RFC 8292: ein JWT (ES256) für den Ursprung des Endpunkts, höchstens 12 Stunden gültig."""
        kopf = _b64e(json.dumps({"typ": "JWT", "alg": "ES256"}, separators=(",", ":")).encode())
        ablauf = int((self._uhr() + VAPID_GILT).timestamp())
        inhalt = _b64e(json.dumps({"aud": _ursprung(endpoint), "exp": ablauf, "sub": self.adresse},
                                  separators=(",", ":")).encode())
        zeichen = self._schluessel().sign(f"{kopf}.{inhalt}".encode(), ec.ECDSA(hashes.SHA256()))
        r, s = decode_dss_signature(zeichen)
        unterschrift = _b64e(r.to_bytes(32, "big") + s.to_bytes(32, "big"))
        return f"vapid t={kopf}.{inhalt}.{unterschrift}, k={self.oeffentlicher_schluessel()}"

    # ---- Abos ------------------------------------------------------------------------------------------------------

    def anmelden(self, passkey_id: int, endpoint, p256dh, auth) -> None:
        """Legt das Abo dieses Geräts an und ersetzt ein früheres; ein Endpunkt gehört nur zu einem Gerät. ValueError,
        wenn Endpunkt oder Schlüssel nicht passen oder Mitteilungen nicht verfügbar sind."""
        if not self.verfuegbar():
            raise ValueError("nicht_verfuegbar")
        endpunkt_pruefen(endpoint)
        _empfaenger(p256dh)
        _b64d(auth, 16)
        if not self.speicher.push_abo_setzen(passkey_id, endpoint, p256dh, auth, self._zeit()):
            raise ValueError("geraet")

    def abmelden(self, passkey_id: int) -> None:
        self.speicher.push_abo_entfernen(passkey_id)

    def angemeldet(self, passkey_id: int) -> bool:
        return bool(self.speicher.push_abos(passkey_id))

    # ---- Senden ----------------------------------------------------------------------------------------------------

    async def senden(self, anlass, nur_passkey_id: int | None = None, angaben: dict | None = None) -> dict:
        """Sendet den Anlass an alle Abos (oder nur an das eines Geräts), mit `angaben` nur aus _ANGABEN.
        Ergebnis: gesendet, entfernt (abgelaufen, 404 oder 410), fehler (alles andere) und `grund`, wenn gar nichts hinausging
        (`nicht_verfuegbar`, `keine_geraete`)."""
        if not isinstance(anlass, str) or anlass not in ANLAESSE:
            raise ValueError("anlass")
        angaben = angaben or {}
        if set(angaben) - _ANGABEN or not all(isinstance(w, int if k in _ZAHLEN else str) for k, w in angaben.items()):
            raise ValueError("angaben")
        ergebnis = {"gesendet": 0, "entfernt": 0, "fehler": 0, "grund": None}
        if not self.verfuegbar():
            return {**ergebnis, "grund": "nicht_verfuegbar"}
        abos = self.speicher.push_abos(nur_passkey_id)
        if not abos:
            return {**ergebnis, "grund": "keine_geraete"}
        # Umlaute unverändert (kleiner); ein halbes Zeichen aus einer Quelle wird zu „?“ statt den Versand zu verhindern.
        nutzlast = json.dumps({"anlass": anlass, **angaben}, ensure_ascii=False, separators=(",", ":")).encode("utf-8", "replace")
        for abo in abos:
            try:
                endpunkt_pruefen(abo["endpoint"])
                koerper = verschluesseln(nutzlast, abo["p256dh"], abo["auth"])
                kopf = {"Authorization": self.vapid_kopf(abo["endpoint"]), "Content-Encoding": "aes128gcm",
                        "Content-Type": "application/octet-stream", "TTL": str(TTL)}
                status = await self._sender(abo["endpoint"], kopf, koerper)
            except (ValueError, aiohttp.ClientError, asyncio.TimeoutError, OSError):
                status = None
            if status in (404, 410):
                self.speicher.push_abo_verwerfen(abo["id"])
                ergebnis["entfernt"] += 1
            elif isinstance(status, int) and 200 <= status < 300:
                ergebnis["gesendet"] += 1
            else:
                ergebnis["fehler"] += 1
        if ergebnis["fehler"]:
            # Nur die Zahl, nie der Endpunkt: Er ist so gut wie eine Adresse des Geräts.
            _LOG.warning("Mitteilung %s: %d von %d nicht angenommen", anlass, ergebnis["fehler"], len(abos))
        return ergebnis

    # ---- Wächter (#27, #523): die Anlässe -------------------------------------------------------------------------

    async def pruefen(self) -> list[str]:
        """Ein Lauf des Wächters: schreibt die Merker fort und sendet, was fällig ist und dessen Schalter an ist: je neuer
        Unterhaltung, je Vorgang, Termin und Quelle eine Mitteilung. Beim ersten Lauf gilt Vorhandenes als gemeldet; nur eine
        schon lange gestörte Quelle meldet. Fehlt im Merker ein Anlass (Merker von vor #523), gilt für ihn dasselbe. Zurück:
        die Anlässe der gesendeten Mitteilungen."""
        if not self.verfuegbar():
            return []
        alt = self.speicher.mitteilung_merker()
        merker = alt or {}
        jetzt = self._uhr().astimezone(timezone.utc)
        schalter = self.speicher.mitteilung_anlaesse()
        neu, faellig = self._nachrichten_lage(merker, jetzt, schalter)
        for teil in (self._vorgaenge_lage(merker, jetzt), self._termine_lage(merker, jetzt)):
            neu.update(teil[0])
            faellig += teil[1]
        faellig, neu["wartet"] = self._zusammenfassen_lassen(merker.get("wartet", []), faellig, schalter, jetzt)
        self.speicher.mitteilung_merker_setzen(neu)
        gesendet = []
        for anlass in schalter:
            for a, angaben in faellig:
                if a == anlass and schalter[a]:
                    await self.senden(a, angaben=self._angaben(a, angaben))
                    gesendet.append(a)
        for a, was in faellig:
            if a in ("nachricht", "wichtig"):
                for nummer in was:
                    self.speicher.kurz_entfernen(nummer)
        return gesendet

    def _zusammenfassen_lassen(self, wartend: list, faellig: list, schalter: dict, jetzt: datetime) -> tuple[list, list]:
        """Hält lange Nachrichten zurück, bis die Zusammenfassung da oder die Geduld (kurz.GEDULD) um ist: (jetzt fällig, weiter
        wartend). Was aus derselben Unterhaltung dazukommt, wird eine Mitteilung; „wichtig“ nimmt die wartende „nachricht“ auf."""
        posten: dict = {}  # (Anlass, Unterhaltung): [Nummern, wartet seit]
        sofort = []
        for anlass, was, seit in [*wartend, *((a, w, None) for a, w in faellig)]:
            if anlass not in ("nachricht", "wichtig"):
                sofort.append((anlass, was))
                continue
            if anlass == "wichtig" and not schalter["wichtig"]:
                if not seit:
                    continue  # frisch: dieselbe Nachricht steht schon unter „nachricht“
                anlass = "nachricht"  # Schalter während des Wartens aus: nicht mit „wichtig“ verschwinden
            try:
                u = self.speicher.mitteilung_nachricht(was[-1])["unterhaltung"]
            except Exception:  # noqa: BLE001 – nicht lesbar: die Mitteilung geht trotzdem hinaus
                sofort.append((anlass, was))
                continue
            gewartet = posten.get(("nachricht", u), [None, None])[1]  # nur was wartet; Frisches trennt die Lage selbst
            alt = posten.pop(("nachricht", u)) if anlass == "wichtig" and gewartet else None
            vorher = posten.get((anlass, u)) or alt
            nummern, beginn = vorher or [[], seit]
            posten[(anlass, u)] = [sorted({*nummern, *was, *(alt[0] if alt else [])}), beginn or seit]
        weiter = []
        for (anlass, _), (nummern, seit) in posten.items():
            seit = seit or jetzt.strftime("%Y-%m-%dT%H:%M:%SZ")
            alter = jetzt - datetime.strptime(seit, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
            if self.anstossen and schalter[anlass] and alter < kurz.GEDULD and self._braucht_zeit(nummern):
                weiter.append([anlass, nummern, seit])
            else:
                sofort.append((anlass, nummern))
        if weiter and self.speicher.kurz_offen():
            try:
                self.anstossen()
            except OSError as fehler:  # nach der Geduld geht der Textanfang hinaus
                _LOG.error("Zusammenfassung nicht angestoßen: %s", type(fehler).__name__)
        return sofort, weiter

    def _braucht_zeit(self, nummern: list) -> bool:
        try:
            return bool(self.speicher.push_abos(None)) and self.speicher.kurz_moeglich() and mitteilungstext.wartet_auf_kurzfassung(self.speicher, nummern)
        except Exception as fehler:  # noqa: BLE001 – nur die Art des Fehlers, nie Inhalt
            _LOG.error("Mitteilung ohne Zusammenfassung: %s", type(fehler).__name__)
            return False

    def _angaben(self, anlass: str, was) -> dict:
        """Name und Inhalt zu einem fälligen Anlass. Lassen sie sich nicht lesen, geht die Mitteilung ohne sie hinaus."""
        try:
            if anlass in ("nachricht", "wichtig"):
                return mitteilungstext.nachricht(self.speicher, was, wichtig=anlass == "wichtig")
            if anlass in ("vorgang", "nachfassen"):
                return mitteilungstext.vorgang(self.speicher, was)
            if anlass == "termin":
                return mitteilungstext.termin(was)
            if anlass == "quelle":
                return mitteilungstext.quelle(self.speicher, was)
            return mitteilungstext.ueberblick(self.speicher)
        except Exception as fehler:  # noqa: BLE001 – nur die Art des Fehlers: Seine Meldung könnte Inhalt nennen
            _LOG.error("Mitteilung %s ohne Inhalt: %s", anlass, type(fehler).__name__)
            return {}

    def _nachrichten_lage(self, merker: dict, jetzt: datetime, schalter: dict) -> tuple[dict, list]:
        """Neue Nachricht, wichtige Nachricht, Überblick und Quelle: (Merker, [(Anlass, was)])."""
        erster = "nachricht" not in merker
        lage = self.speicher.mitteilung_lage(merker.get("nachricht", 0), jetzt.strftime("%Y-%m-%dT%H:%M:%SZ"), merker.get("bewertung", 0))
        grenze = jetzt - AUSFALL_NACH
        alte_quellen = merker.get("quellen", {})
        quellen = {konto: seit for konto, seit in lage["gestoert"].items()
                   if seit and datetime.strptime(seit, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc) <= grenze}
        wartet = lage.get("bewertung_seit")  # Eingangslauf (#292): älteste offene Bewertung älter als 30 Minuten gilt als Ausfall
        if wartet and datetime.strptime(wartet, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc) <= grenze:
            quellen["eingang"] = alte_quellen.get("eingang") or wartet  # die Störung behält ihren Beginn: einmal je Störung
        faellig = []
        if not erster:
            wichtig = {**(lage["wichtig"] if "bewertung" in merker else {}), **lage["person"]}
            doppelt = wichtig if schalter["wichtig"] else {}  # dieselbe Nachricht nicht zweimal im selben Lauf
            for u, nummern in lage["neu"].items():  # was nach dem Wichtigen kam (Gruppe), geht nicht darin unter
                rest = [n for n in nummern if n > max(doppelt.get(u, [0]))]
                if rest:
                    faellig.append(("nachricht", rest))
            faellig += [("wichtig", nummern) for nummern in wichtig.values()]
            if lage["ueberblick"] > merker.get("ueberblick", ""):
                faellig.append(("ueberblick", None))
        faellig += [("quelle", k) for k, s in quellen.items() if alte_quellen.get(k) != s]
        return {"ueberblick": max(lage["ueberblick"], merker.get("ueberblick", "")), "nachricht": lage["nachricht"],
                "bewertung": lage["bewertung"], "quellen": quellen}, faellig

    def _vorgaenge_lage(self, merker: dict, jetzt: datetime) -> tuple[dict, list]:
        """Ein Vorgang wechselt zu dir; Nachfassen wird fällig, gemeldet frühestens um NACHFASSEN_AB: (Merker, [(Anlass, Nummer)])."""
        lage = self.speicher.mitteilung_vorgaenge(jetzt.strftime("%Y-%m-%dT%H:%M:%SZ"))
        du = set(lage["du"]) - set(merker.get("du", lage["du"]))
        nachfassen = lage["nachfassen"]
        if jetzt.astimezone(self.speicher.zeitzone).time() < NACHFASSEN_AB and "nachfassen" in merker:
            nachfassen = merker["nachfassen"]  # vor halb acht bleibt der Stand von gestern, das Neue kommt dann
        neu = set(nachfassen) - set(merker.get("nachfassen", nachfassen))
        faellig = [("vorgang", n) for n in sorted(du)] + [("nachfassen", n) for n in sorted(neu)]
        return {"du": lage["du"], "nachfassen": nachfassen}, faellig

    def _termine_lage(self, merker: dict, jetzt: datetime) -> tuple[dict, list]:
        """Jeder Termin mit Uhrzeit, TERMIN_VORHER vor seinem Beginn, je Zeitpunkt einmal: (Merker, [(Anlass, Termin)]). Je Lauf
        geht der früheste neue Beginn hinaus, mit jedem Termin darin; ein späterer bleibt ungemerkt und kommt im nächsten Lauf."""
        termine = self.speicher.mitteilung_termine(jetzt.strftime("%Y-%m-%dT%H:%M:%SZ"),
                                                   (jetzt + TERMIN_VORHER).strftime("%Y-%m-%dT%H:%M:%SZ"))
        bald = {t["beginn"] for t in termine}
        gemeldet = set(merker.get("termine", bald)) & bald
        neu = sorted(bald - gemeldet)[:1]
        return {"termine": sorted(gemeldet | set(neu))}, [("termin", t) for t in termine if t["beginn"] in neu]

    async def waechter(self) -> None:
        """Prüft jede Minute; ein Fehler beendet den Wächter nicht, der nächste Lauf versucht es erneut."""
        while True:
            wartet = None
            try:
                await self.pruefen()
                wartet = (self.speicher.mitteilung_merker() or {}).get("wartet")
            except Exception:  # noqa: BLE001
                _LOG.exception("Wächter der Mitteilungen")
            await asyncio.sleep(WAECHTER_TAKT_WARTEND if wartet else WAECHTER_TAKT)
