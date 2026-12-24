"""Wegwerf-Probe: Passkey-Prüfung nur mit Standardbibliothek und cryptography (ES256, Attestation none)."""
import base64, hashlib, hmac, json
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec

class Abgelehnt(Exception): pass
def b64(s): return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))
def b64e(b): return base64.urlsafe_b64encode(b).rstrip(b"=").decode()

def cbor(b, i=0, tiefe=0):
    """Kleiner Leser: ganze Zahlen, Bytes, Text, Liste, Verzeichnis. Alles andere wird abgelehnt."""
    if tiefe > 4 or i >= len(b): raise Abgelehnt("cbor")
    art, n = b[i] >> 5, b[i] & 31; i += 1
    if 24 <= n <= 26:
        l = 1 << (n - 24)
        if i + l > len(b): raise Abgelehnt("cbor")
        n = int.from_bytes(b[i:i + l], "big"); i += l
    elif n > 26: raise Abgelehnt("cbor")
    if art == 0: return n, i
    if art == 1: return -1 - n, i
    if art in (2, 3):
        if i + n > len(b): raise Abgelehnt("cbor")
        return (b[i:i + n] if art == 2 else b[i:i + n].decode()), i + n
    if art == 4:
        aus = []
        for _ in range(n):
            w, i = cbor(b, i, tiefe + 1); aus.append(w)
        return aus, i
    if art == 5:
        aus = {}
        for _ in range(n):
            k, i = cbor(b, i, tiefe + 1); w, i = cbor(b, i, tiefe + 1); aus[k] = w
        return aus, i
    raise Abgelehnt("cbor")

def _client(roh, typ, aufgabe, herkunft):
    c = json.loads(roh)
    if c.get("type") != typ: raise Abgelehnt("typ")
    if not hmac.compare_digest(b64(c.get("challenge", "")), aufgabe): raise Abgelehnt("aufgabe")
    if c.get("origin") != herkunft or c.get("crossOrigin"): raise Abgelehnt("herkunft")

def _kopf(ad, rp):
    if len(ad) < 37 or ad[:32] != hashlib.sha256(rp.encode()).digest(): raise Abgelehnt("rp")
    if not ad[32] & 1: raise Abgelehnt("nicht anwesend")
    if not ad[32] & 4: raise Abgelehnt("nicht geprüft (Face ID/Code)")
    return ad[32], int.from_bytes(ad[33:37], "big")

def anlegen(antwort, aufgabe, herkunft, rp):
    _client(b64(antwort["clientDataJSON"]), "webauthn.create", aufgabe, herkunft)
    ad = cbor(b64(antwort["attestationObject"]))[0]["authData"]
    flags, zaehler = _kopf(ad, rp)
    if not flags & 64: raise Abgelehnt("kein Schlüssel")
    l = int.from_bytes(ad[53:55], "big"); kennung = ad[55:55 + l]
    k = cbor(ad, 55 + l)[0]
    if (k.get(1), k.get(3), k.get(-1)) != (2, -7, 1): raise Abgelehnt("nur ES256")
    ec.EllipticCurvePublicNumbers(int.from_bytes(k[-2], "big"), int.from_bytes(k[-3], "big"), ec.SECP256R1()).public_key()
    return {"id": b64e(kennung), "x": k[-2].hex(), "y": k[-3].hex(), "zaehler": zaehler}

def anmelden(antwort, aufgabe, herkunft, rp, schluessel):
    cd, ad = b64(antwort["clientDataJSON"]), b64(antwort["authenticatorData"])
    _client(cd, "webauthn.get", aufgabe, herkunft)
    _, z = _kopf(ad, rp)
    pub = ec.EllipticCurvePublicNumbers(int(schluessel["x"], 16), int(schluessel["y"], 16), ec.SECP256R1()).public_key()
    try: pub.verify(b64(antwort["signature"]), ad + hashlib.sha256(cd).digest(), ec.ECDSA(hashes.SHA256()))
    except InvalidSignature: raise Abgelehnt("unterschrift") from None
    if (z or schluessel["zaehler"]) and z <= schluessel["zaehler"]: raise Abgelehnt("zähler")
    return z
