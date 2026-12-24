"""Anmeldung mit Passkey (WebAuthn, docs/specs/feature/anmeldung.md): Prüfung der Antworten, Aufgaben, Kopplungs-Codes,
Sitzungen. Gespeichert wird in `Speicher`; Web-Schnittstelle und Bestätigungsseite des Konnektors rufen diese Methoden auf.

Geprüft wird nur ES256 auf P-256 und ohne Herstellernachweis. Jede Abweisung ist dieselbe (`anmeldung`) und nennt keinen
Grund; kaputte Eingaben führen nie zu einem internen Fehler. Geheimnisse (Code, Sitzung, Aufgabe) stehen nur als
Prüfwert (SHA-256) in der Datenbank und nie im Protokoll.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from urllib.parse import urlsplit

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec

from .bremse import UNBEKANNT, Fehlversuche
from .regeln import Fehler
from .speicher import Speicher

AUFGABE_GILT = timedelta(minutes=2)
AUFGABEN_HOECHSTENS = 1000  # offene Aufgaben je Weg und Zweck; darüber wird eine neue abgelehnt, keine verdrängt
WEGE = ("web", "oauth")  # Seite der Web-App, Bestätigungsseite der Claude-App
CODE_GILT = timedelta(minutes=10)
CODE_ZIFFERN = 8
CODE_FEHLVERSUCHE = 5  # je Herkunft; danach ist sie `CODE_SPERRE` lang für Codes gesperrt
CODE_SPERRE = timedelta(minutes=10)
CODE_FEHLVERSUCHE_GESAMT = 500  # aus allen Herkünften; danach verfallen alle offenen Codes
SITZUNG_RUHE = timedelta(days=14)  # so lange darf eine Sitzung unbenutzt bleiben
SITZUNG_HOECHSTENS = timedelta(days=90)  # so lange gilt sie höchstens nach der Anmeldung
SITZUNG_SCHREIBEN = timedelta(hours=1)  # Gebrauch wird höchstens so oft gespeichert
NAME_HOECHSTENS = 60
_ANWESEND, _GEPRUEFT, _MIT_SCHLUESSEL = 0x01, 0x04, 0x40
_CBOR_TIEFE = 4
# Was eine kaputte Antwort beim Lesen auslösen kann; das alles wird zu `anmeldung`.
_KAPUTT = (ValueError, TypeError, KeyError, IndexError, AttributeError, OverflowError, RecursionError, InvalidSignature)
_ZEIT = "%Y-%m-%dT%H:%M:%SZ"


def _abgelehnt() -> Fehler:
    return Fehler("anmeldung")


@contextmanager
def _abweisen():
    """Jeder Fehler beim Prüfen wird zur einen Abweisung, ohne Grund und ohne Spur ins Protokoll."""
    try:
        yield
    except _KAPUTT:
        raise _abgelehnt() from None


def _b64(text) -> bytes:
    if not isinstance(text, str):
        raise TypeError
    return base64.b64decode(text + "=" * (-len(text) % 4), altchars=b"-_", validate=True)


def _b64e(daten: bytes) -> str:
    return base64.urlsafe_b64encode(daten).rstrip(b"=").decode()


def _pruefwert(daten: bytes) -> str:
    return hashlib.sha256(daten).hexdigest()


def _zeit(wert: datetime) -> str:
    return wert.strftime(_ZEIT)


def _zeit_lesen(text: str) -> datetime:
    return datetime.strptime(text, _ZEIT).replace(tzinfo=timezone.utc)


def _cbor(b: bytes, i: int, tiefe: int):
    """Kleiner CBOR-Leser: ganze Zahlen, Bytes, Text, Liste, Verzeichnis, mit bestimmter Länge. Alles andere wird abgelehnt."""
    if tiefe > _CBOR_TIEFE or i >= len(b):
        raise ValueError
    art, n = b[i] >> 5, b[i] & 31
    i += 1
    if 24 <= n <= 26:
        laenge = 1 << (n - 24)
        if i + laenge > len(b):
            raise ValueError
        n, i = int.from_bytes(b[i:i + laenge], "big"), i + laenge
    elif n > 26:
        raise ValueError
    if art == 0:
        return n, i
    if art == 1:
        return -1 - n, i
    if art in (2, 3):
        if i + n > len(b):
            raise ValueError
        return (b[i:i + n] if art == 2 else b[i:i + n].decode()), i + n
    if art == 4:
        liste = []
        for _ in range(n):
            wert, i = _cbor(b, i, tiefe + 1)
            liste.append(wert)
        return liste, i
    if art == 5:
        verzeichnis = {}
        for _ in range(n):
            schluessel, i = _cbor(b, i, tiefe + 1)
            verzeichnis[schluessel], i = _cbor(b, i, tiefe + 1)
        return verzeichnis, i
    raise ValueError


def cbor_lesen(roh: bytes):
    """Ein ganzer CBOR-Wert; Reste dahinter, Unbekanntes und Kaputtes ergeben `anmeldung`."""
    with _abweisen():
        wert, ende = _cbor(roh, 0, 0)
        if ende != len(roh):
            raise ValueError
        return wert


def _felder(antwort, *namen: str) -> list[bytes]:
    """Die genannten Felder aus `response` einer Antwort (`PublicKeyCredential.toJSON()`), aus base64url gelesen."""
    teil = antwort["response"]
    if not isinstance(teil, dict):
        raise TypeError
    return [_b64(teil[name]) for name in namen]


def _schluessel(ad: bytes) -> tuple[str, str, str]:
    """Kennung und öffentlicher Schlüssel aus den Daten beim Anlegen; nur ES256 auf P-256."""
    if len(ad) < 55:
        raise ValueError
    laenge = int.from_bytes(ad[53:55], "big")
    if not 0 < laenge <= 1023 or len(ad) < 55 + laenge:
        raise ValueError
    cose, _ = _cbor(ad, 55 + laenge, 0)
    if not isinstance(cose, dict) or (cose.get(1), cose.get(3), cose.get(-1)) != (2, -7, 1):
        raise ValueError
    x, y = cose.get(-2), cose.get(-3)
    if not (isinstance(x, bytes) and isinstance(y, bytes) and len(x) == len(y) == 32):
        raise ValueError
    # Liegt der Punkt nicht auf der Kurve, lehnt die Bibliothek hier ab.
    ec.EllipticCurvePublicNumbers(int.from_bytes(x, "big"), int.from_bytes(y, "big"), ec.SECP256R1()).public_key()
    return _b64e(ad[55:55 + laenge]), x.hex(), y.hex()


class Anmeldung:
    """Alles zur Anmeldung. `adresse` ist INBOX_ADRESSE; ohne sie lehnt jede Anmeldung ab. `uhr` ersetzt in Tests die Zeit."""

    def __init__(self, speicher: Speicher, adresse: str, uhr=None):
        self.speicher = speicher
        self.adresse = adresse
        self.rp_id = (urlsplit(adresse).hostname or "") if adresse else ""
        self._uhr = uhr or (lambda: datetime.now(timezone.utc))
        self.fehlversuche = Fehlversuche(CODE_FEHLVERSUCHE, CODE_SPERRE.total_seconds())
        self._fehlversuche_gesamt = 0  # falsche Code-Eingaben bei offenen Codes seit dem letzten Verfall aller Codes

    def _jetzt(self) -> datetime:
        return self._uhr().replace(microsecond=0)

    def _bereit(self) -> None:
        if not self.rp_id:
            raise _abgelehnt()

    # ---- Kopplungs-Codes --------------------------------------------------------------------------------------

    def code_ausstellen(self) -> dict:
        """Neuer Code für ein Gerät: acht Ziffern, zehn Minuten, einmal. Gespeichert wird nur sein Prüfwert."""
        code = f"{secrets.randbelow(10 ** CODE_ZIFFERN):0{CODE_ZIFFERN}d}"
        jetzt = self._jetzt()
        bis = _zeit(jetzt + CODE_GILT)
        self.speicher.code_anlegen(_pruefwert(code.encode()), bis, _zeit(jetzt))
        return {"code": code, "bis": bis}

    def _code_einloesen(self, code, herkunft: str) -> int:
        """Löst einen Code ein. Eine gesperrte Herkunft wird abgelehnt wie bei einem falschen Code, ohne Prüfung."""
        jetzt = self._jetzt()
        if self.fehlversuche.gesperrt(herkunft, jetzt.timestamp()):
            raise _abgelehnt()
        nummer = None
        if isinstance(code, str) and len(code) == CODE_ZIFFERN and code.isascii() and code.isdigit():
            nummer = self.speicher.code_einloesen(_pruefwert(code.encode()), _zeit(jetzt))
        if nummer is None:
            self.fehlversuche.fehler(herkunft, jetzt.timestamp())
            # Der Code ist das einzige erratbare Geheimnis: Nach vielen Fehlern insgesamt gilt keiner der offenen mehr.
            # Ohne offenen Code gibt es nichts zu erraten; solche Fehler zählen nicht mit.
            if self.speicher.codes_offen(_zeit(jetzt)):
                self._fehlversuche_gesamt += 1
                if self._fehlversuche_gesamt >= CODE_FEHLVERSUCHE_GESAMT:
                    self.speicher.codes_verwerfen()
                    self._fehlversuche_gesamt = 0
            raise _abgelehnt()
        return nummer

    # ---- Aufgaben ---------------------------------------------------------------------------------------------

    def _aufgabe(self, zweck: str, weg: str, code_id: int | None = None, name: str | None = None) -> dict:
        if weg not in WEGE:
            raise _abgelehnt()
        wert = secrets.token_bytes(32)
        jetzt = self._jetzt()
        if not self.speicher.aufgabe_anlegen(_pruefwert(wert), zweck, weg, code_id, name, _zeit(jetzt + AUFGABE_GILT),
                                             _zeit(jetzt), AUFGABEN_HOECHSTENS):
            raise _abgelehnt()
        return {"aufgabe": _b64e(wert), "rp_id": self.rp_id}

    def aufgabe_anmelden(self, weg: str = "web") -> dict:
        """Aufgabe zum Anmelden; `weg` sagt, wo sie entsteht (`web` Web-App, `oauth` Bestätigungsseite der Claude-App)."""
        self._bereit()
        return self._aufgabe("anmelden", weg)

    def aufgabe_anlegen(self, code, name, herkunft: str = UNBEKANNT) -> dict:
        """Aufgabe zum Anlegen eines Passkeys; braucht einen gültigen Code (der damit verbraucht ist) und einen Gerätenamen.
        Falsche Codes zählen je `herkunft` (inbox/bremse.py)."""
        self._bereit()
        if not isinstance(name, str) or not 1 <= len(name.strip()) <= NAME_HOECHSTENS:
            raise _abgelehnt()
        return self._aufgabe("anlegen", "web", self._code_einloesen(code, herkunft), name.strip())

    def _einloesen(self, client: bytes, zweck: str, weg: str = "web"):
        """Prüft die Angaben des Browsers und verbraucht die Aufgabe, gleich wie die übrige Prüfung ausgeht."""
        daten = json.loads(client)
        if not isinstance(daten, dict):
            raise TypeError
        aufgabe = self.speicher.aufgabe_verbrauchen(_pruefwert(_b64(daten["challenge"])))
        typ = "webauthn.create" if zweck == "anlegen" else "webauthn.get"
        if (aufgabe is None or aufgabe["zweck"] != zweck or aufgabe["weg"] != weg or aufgabe["bis"] < _zeit(self._jetzt()) or daten.get("type") != typ
                or daten.get("origin") != self.adresse or daten.get("crossOrigin")):
            raise ValueError
        return aufgabe

    def _kopf(self, ad: bytes) -> tuple[int, int]:
        """Vertrauenspartner, Anwesenheit und Prüfung (Face ID, Code) aus den Daten des Passkeys; dazu Merkmale und Zähler."""
        if len(ad) < 37 or not hmac.compare_digest(ad[:32], hashlib.sha256(self.rp_id.encode()).digest()):
            raise ValueError
        if not ad[32] & _ANWESEND or not ad[32] & _GEPRUEFT:
            raise ValueError
        return ad[32], int.from_bytes(ad[33:37], "big")

    # ---- Anlegen, Anmelden, Bestätigen, Abmelden -----------------------------------------------------------------

    def anlegen(self, antwort) -> str:
        """Legt einen Passkey an und gibt den Wert der neuen Sitzung zurück."""
        self._bereit()
        with _abweisen():
            client, objekt = _felder(antwort, "clientDataJSON", "attestationObject")
            aufgabe = self._einloesen(client, "anlegen")
            ad = cbor_lesen(objekt)["authData"]
            if not isinstance(ad, bytes):
                raise TypeError
            merkmale, zaehler = self._kopf(ad)
            if not merkmale & _MIT_SCHLUESSEL:
                raise ValueError
            kennung, x, y = _schluessel(ad)
        wert = _b64e(secrets.token_bytes(32))
        if not self.speicher.passkey_anlegen(kennung, x, y, zaehler, aufgabe["name"], _pruefwert(wert.encode()), _zeit(self._jetzt())):
            raise _abgelehnt()
        return wert

    def bestaetigen(self, antwort, weg: str = "web") -> int:
        """Prüft eine Antwort zum Anmelden, ohne eine Sitzung anzulegen (Bestätigungsseite des Konnektors), und gibt die
        Nummer des Passkeys zurück. Die Aufgabe muss über denselben `weg` entstanden sein."""
        self._bereit()
        with _abweisen():
            client, ad, unterschrift = _felder(antwort, "clientDataJSON", "authenticatorData", "signature")
            self._einloesen(client, "anmelden", weg)
            _, zaehler = self._kopf(ad)
            passkey = self.speicher.passkey(antwort["id"]) if isinstance(antwort["id"], str) else None
            if passkey is None:
                raise ValueError
            schluessel = ec.EllipticCurvePublicNumbers(int(passkey["x"], 16), int(passkey["y"], 16), ec.SECP256R1()).public_key()
            schluessel.verify(unterschrift, ad + hashlib.sha256(client).digest(), ec.ECDSA(hashes.SHA256()))
            # Zähler 0 auf beiden Seiten ist erlaubt (iCloud); sonst muss er steigen, sonst ist der Schlüssel kopiert.
            if (zaehler or passkey["zaehler"]) and zaehler <= passkey["zaehler"]:
                raise ValueError
        self.speicher.passkey_benutzt(passkey["id"], zaehler, _zeit(self._jetzt()))
        return passkey["id"]

    def anmelden(self, antwort) -> str:
        """Prüft eine Antwort zum Anmelden und gibt den Wert der neuen Sitzung zurück."""
        nummer = self.bestaetigen(antwort)
        wert = _b64e(secrets.token_bytes(32))
        self.speicher.sitzung_anlegen(_pruefwert(wert.encode()), nummer, _zeit(self._jetzt()))
        return wert

    def abmelden(self, wert) -> None:
        if isinstance(wert, str) and wert.isascii():
            self.speicher.sitzung_beenden(_pruefwert(wert.encode()), _zeit(self._jetzt()))

    # ---- Sitzungen und Geräte ------------------------------------------------------------------------------------

    def sitzung_pruefen(self, wert) -> int | None:
        """Nummer des Passkeys, wenn die Sitzung gilt; sonst None. Gebrauch verlängert sie (gespeichert höchstens stündlich)."""
        if not self.rp_id or not isinstance(wert, str) or not wert or not wert.isascii():
            return None
        pruefwert = _pruefwert(wert.encode())
        zeile = self.speicher.sitzung(pruefwert)
        if zeile is None:
            return None
        jetzt = self._jetzt()
        zuletzt = _zeit_lesen(zeile["zuletzt"])
        if jetzt > zuletzt + SITZUNG_RUHE or jetzt > _zeit_lesen(zeile["angelegt"]) + SITZUNG_HOECHSTENS:
            self.speicher.sitzung_beenden(pruefwert, _zeit(jetzt))
            return None
        if jetzt - zuletzt >= SITZUNG_SCHREIBEN:
            self.speicher.sitzung_benutzt(pruefwert, _zeit(jetzt))
        return zeile["passkey_id"]

    def geraete(self, sitzung=None) -> list[dict]:
        """Die Passkeys ohne Schlüssel und Kennung; `aktuell` trägt der Passkey der genannten Sitzung."""
        aktuell = self.sitzung_pruefen(sitzung) if sitzung is not None else None
        return [{"nummer": z["id"], "name": z["name"], "angelegt": z["angelegt"], "zuletzt": z["zuletzt"],
                 "entzogen": z["entzogen"], "aktuell": z["id"] == aktuell} for z in self.speicher.passkeys()]

    def entziehen(self, nummer) -> None:
        """Entzieht einen Passkey: Er meldet sich nicht mehr an, und alle seine Sitzungen sind beendet. Das letzte Gerät
        lässt sich nicht entziehen: Sonst käme der Betreiber nur noch mit einem Code vom Server wieder hinein."""
        aktive = [z["id"] for z in self.speicher.passkeys() if z["entzogen"] is None]
        if len(aktive) == 1 and str(nummer) == str(aktive[0]):
            raise Fehler("letztes_geraet")
        self.speicher.passkey_entziehen(nummer, _zeit(self._jetzt()))
