"""Ein kleiner Passkey zum Testen (ES256, ohne Herstellernachweis), wie ihn ein Browser über WebAuthn liefert.

Er baut die Antworten zum Anlegen und Anmelden so, wie `PublicKeyCredential.toJSON()` sie schickt, und lässt sich für
Gegenproben gezielt verfälschen. Kein Netz, keine echten Geräte; alle Namen sind erfunden.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
from datetime import datetime, timedelta, timezone

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec

ANWESEND, GEPRUEFT, MIT_SCHLUESSEL = 0x01, 0x04, 0x40
ADRESSE = "https://inbox.example"
RP_ID = "inbox.example"


def b64e(daten: bytes) -> str:
    return base64.urlsafe_b64encode(daten).rstrip(b"=").decode()


def b64d(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def cbor(wert) -> bytes:
    """CBOR-Erzeuger für ganze Zahlen, Bytes, Text, Listen und Verzeichnisse (mehr braucht WebAuthn hier nicht)."""
    def kopf(art: int, n: int) -> bytes:
        if n < 24:
            return bytes([art << 5 | n])
        for zusatz, laenge in ((24, 1), (25, 2), (26, 4), (27, 8)):
            if n < 1 << (8 * laenge):
                return bytes([art << 5 | zusatz]) + n.to_bytes(laenge, "big")
        raise ValueError(n)

    if isinstance(wert, int):
        return kopf(0, wert) if wert >= 0 else kopf(1, -1 - wert)
    if isinstance(wert, bytes):
        return kopf(2, len(wert)) + wert
    if isinstance(wert, str):
        roh = wert.encode()
        return kopf(3, len(roh)) + roh
    if isinstance(wert, list):
        return kopf(4, len(wert)) + b"".join(cbor(w) for w in wert)
    if isinstance(wert, dict):
        return kopf(5, len(wert)) + b"".join(cbor(k) + cbor(w) for k, w in wert.items())
    raise TypeError(type(wert))


def client_daten(typ: str, aufgabe: str, herkunft: str = ADRESSE, quer: bool = False, **mehr) -> bytes:
    return json.dumps({"type": typ, "challenge": aufgabe, "origin": herkunft, "crossOrigin": quer, **mehr}).encode()


class Passkey:
    """Ein Passkey mit eigenem Schlüssel. `zaehler_steigt=False` verhält sich wie iCloud-Passkeys (Zähler immer 0)."""

    def __init__(self, zaehler_steigt: bool = False):
        self.schluessel = ec.generate_private_key(ec.SECP256R1())
        self.kennung = os.urandom(16)
        self.zaehler = 0
        self.zaehler_steigt = zaehler_steigt

    @property
    def id(self) -> str:
        return b64e(self.kennung)

    def cose(self, alg: int = -7, crv: int = 1, kty: int = 2, punkt: tuple[bytes, bytes] | None = None) -> dict:
        zahlen = self.schluessel.public_key().public_numbers()
        x, y = punkt or (zahlen.x.to_bytes(32, "big"), zahlen.y.to_bytes(32, "big"))
        return {1: kty, 3: alg, -1: crv, -2: x, -3: y}

    def anlegen(self, aufgabe: str, *, typ: str = "webauthn.create", herkunft: str = ADRESSE, rp_id: str = RP_ID,
                quer: bool = False, flags: int = ANWESEND | GEPRUEFT | MIT_SCHLUESSEL, cose: dict | None = None,
                kennung: bytes | None = None, objekt: bytes | None = None, client: bytes | None = None) -> dict:
        kennung = self.kennung if kennung is None else kennung
        auth = (hashlib.sha256(rp_id.encode()).digest() + bytes([flags]) + self.zaehler.to_bytes(4, "big") + bytes(16)
                + len(kennung).to_bytes(2, "big") + kennung + cbor(self.cose() if cose is None else cose))
        if objekt is None:
            objekt = cbor({"fmt": "none", "attStmt": {}, "authData": auth})
        cd = client if client is not None else client_daten(typ, aufgabe, herkunft, quer)
        return {"id": b64e(kennung), "rawId": b64e(kennung), "type": "public-key",
                "response": {"clientDataJSON": b64e(cd), "attestationObject": b64e(objekt)}}

    def anmelden(self, aufgabe: str, *, typ: str = "webauthn.get", herkunft: str = ADRESSE, rp_id: str = RP_ID,
                 quer: bool = False, flags: int = ANWESEND | GEPRUEFT, zaehler: int | None = None,
                 unterschreiber: ec.EllipticCurvePrivateKey | None = None, kennung: bytes | None = None) -> dict:
        if zaehler is None:
            if self.zaehler_steigt:
                self.zaehler += 1
            zaehler = self.zaehler
        auth = hashlib.sha256(rp_id.encode()).digest() + bytes([flags]) + zaehler.to_bytes(4, "big")
        cd = client_daten(typ, aufgabe, herkunft, quer)
        unterschrift = (unterschreiber or self.schluessel).sign(auth + hashlib.sha256(cd).digest(), ec.ECDSA(hashes.SHA256()))
        kennung = self.kennung if kennung is None else kennung
        return {"id": b64e(kennung), "rawId": b64e(kennung), "type": "public-key",
                "response": {"clientDataJSON": b64e(cd), "authenticatorData": b64e(auth), "signature": b64e(unterschrift),
                             "userHandle": None}}


class Uhr:
    """Einstellbare Uhr: Tests stellen die Zeit vor, statt zu warten."""

    def __init__(self, start: datetime | None = None):
        self.jetzt = start or datetime(2026, 12, 23, 9, 0, tzinfo=timezone.utc)

    def __call__(self) -> datetime:
        return self.jetzt

    def vor(self, **dauer) -> None:
        self.jetzt += timedelta(**dauer)
