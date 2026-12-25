"""Web-Push auf dem Gerät, Dienst-Teile (docs/specs/fast/web-push.md, #26, AC-1 bis AC-8, AC-11, AC-12 Texte).

Kein Netz: Der Sender ist ausgetauscht und merkt sich jede Anfrage. Alle Adressen, Schlüssel und Namen sind erfunden;
der Testvektor stammt aus RFC 8291, Anhang A.
"""
import base64
import json
import os
import re
from datetime import timedelta

import aiohttp
import pytest
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import encode_dss_signature
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from inbox import texte
from inbox.anmeldung import Anmeldung
from inbox.dienst import app_bauen
from inbox.einstellungen import Einstellungen
from inbox.mitteilungen import Mitteilungen, verschluesseln
from passkey import ADRESSE, Passkey, Uhr
from test_dienst import MIT, SCHLUESSEL
from test_dienst_anmeldung import geraet_anlegen, schicken

ENDPUNKT = "https://push.example.net/wpush/v2/erfunden-abc123"
ROUTEN = (("GET", "/api/mitteilungen"), ("POST", "/api/mitteilungen/anmelden"), ("POST", "/api/mitteilungen/abmelden"),
          ("POST", "/api/mitteilungen/probe"))
ANLAESSE = ("probe", "ueberblick", "person", "quelle")

# RFC 8291, Anhang A
RFC_KLARTEXT = b"When I grow up, I want to be a watermelon"
RFC_AS_PRIVAT = "yfWPiYE-n46HLnH0KqZOF1fJJU3MYrct3AELtAQ-oRw"
RFC_UA_PRIVAT = "q1dXpw3UpT5VOmu_cf_v6ih07Aems3njxI-JWgLcM94"
RFC_UA_OEFFENTLICH = "BCVxsr7N_eNgVRqvHtD0zTZsEc6-VV-JvLexhqUzORcxaOzi6-AYWXvTBHm4bjyPjs7Vd8pZGH6SRpkNtoIAiw4"
RFC_SALT = "DGv6ra1nlYgDCS1FRnbzlw"
RFC_AUTH = "BTBZMqHH6r4Tts7J_aSIgg"
RFC_NACHRICHT = ("DGv6ra1nlYgDCS1FRnbzlwAAEABBBP4z9KsN6nGRTbVYI_c7VJSPQTBtkgcy27mlmlMoZIIgDll6e3vCYLocInmYWAmS6TlzAC8wEqKK"
                 "6PBru3jl7A_yl95bQpu6cVPTpK4Mqgkf1CXztLVBSt2Ks3oZwbuwXPXLWyouBWLVWGNWQexSgSxsj_Qulcy4a-fN")


def b64e(daten: bytes) -> str:
    return base64.urlsafe_b64encode(daten).rstrip(b"=").decode()


def b64d(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def punkt(schluessel) -> bytes:
    return schluessel.public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)


class Abo:
    """Ein erfundenes Browser-Abo mit eigenem Empfängerschlüssel, so wie PushSubscription.toJSON() es liefert."""

    def __init__(self, endpoint: str = ENDPUNKT):
        self.endpoint = endpoint
        self.privat = ec.generate_private_key(ec.SECP256R1())
        self.p256dh = b64e(punkt(self.privat.public_key()))
        self.auth = b64e(os.urandom(16))

    def json(self) -> dict:
        return {"endpoint": self.endpoint, "expirationTime": None, "keys": {"p256dh": self.p256dh, "auth": self.auth}}

    def entschluesseln(self, koerper: bytes) -> bytes:
        return entschluesseln(koerper, self.privat, b64d(self.auth))


def entschluesseln(koerper: bytes, privat, auth: bytes) -> bytes:
    """Eigene Gegenrechnung nach RFC 8291/8188 (ein Datensatz), unabhängig vom Modul."""
    salt, rs, laenge = koerper[:16], int.from_bytes(koerper[16:20], "big"), koerper[20]
    absender = koerper[21:21 + laenge]
    assert laenge == 65 and rs >= 18
    geheim = privat.exchange(ec.ECDH(), ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), absender))
    ikm = HKDF(hashes.SHA256(), 32, auth, b"WebPush: info\x00" + punkt(privat.public_key()) + absender).derive(geheim)
    cek = HKDF(hashes.SHA256(), 16, salt, b"Content-Encoding: aes128gcm\x00").derive(ikm)
    nonce = HKDF(hashes.SHA256(), 12, salt, b"Content-Encoding: nonce\x00").derive(ikm)
    klar = AESGCM(cek).decrypt(nonce, koerper[21 + laenge:], None).rstrip(b"\x00")
    assert klar.endswith(b"\x02")  # letzter Datensatz
    return klar[:-1]


class Sender:
    """Ersatz für den Versand: merkt sich (endpoint, header, body) und antwortet mit dem eingestellten Status."""

    def __init__(self, status=201):
        self.status = status
        self.anfragen: list[tuple[str, dict, bytes]] = []

    async def __call__(self, endpoint, header, body):
        self.anfragen.append((endpoint, dict(header), bytes(body)))
        antwort = self.status(endpoint) if callable(self.status) else self.status
        if isinstance(antwort, Exception):
            raise antwort
        return antwort

    @property
    def ziele(self) -> list[str]:
        return [a[0] for a in self.anfragen]


def geraet(speicher, name: str) -> int:
    """Legt einen erfundenen Passkey samt Sitzung an und gibt seine Nummer zurück."""
    kennung = b64e(os.urandom(16))
    speicher.passkey_anlegen(kennung, "x", "y", 0, name, b64e(os.urandom(32)), "2026-12-23T09:00:00Z")
    return speicher.passkey(kennung)["id"]


def abos_gesamt(speicher) -> int:
    return speicher.db.execute("SELECT COUNT(*) FROM push_abos").fetchone()[0]


@pytest.fixture
def uhr():
    return Uhr()


@pytest.fixture
def sender():
    return Sender()


@pytest.fixture
def mt(speicher, sender, uhr):
    return Mitteilungen(speicher, ADRESSE, sender=sender, uhr=uhr)


def anmelden(mt, passkey_id: int, abo: Abo) -> None:
    mt.anmelden(passkey_id, abo.endpoint, abo.p256dh, abo.auth)


# ---- AC-1: Anmelden, genau ein Abo je Gerät -----------------------------------------------------------------------

async def test_anmelden_ergibt_genau_ein_abo_je_geraet(mt, speicher, sender):  # AC-1
    a = geraet(speicher, "Telefon Dachs")
    assert mt.verfuegbar() and not mt.angemeldet(a)
    anmelden(mt, a, Abo("https://push.example.net/wpush/alt"))
    neu = Abo("https://push.example.net/wpush/neu")
    anmelden(mt, a, neu)  # das Gerät meldet sich neu an: das alte Abo wird ersetzt
    assert mt.angemeldet(a) and abos_gesamt(speicher) == 1
    await mt.senden("probe")
    assert sender.ziele == [neu.endpoint]


async def test_gleicher_endpunkt_nur_einmal(mt, speicher, sender):  # AC-1, endpoint eindeutig
    a, b = geraet(speicher, "Telefon Dachs"), geraet(speicher, "Rechner Igel")
    abo = Abo()
    anmelden(mt, a, abo)
    anmelden(mt, b, abo)
    assert abos_gesamt(speicher) == 1
    await mt.senden("probe")
    assert sender.ziele == [abo.endpoint]


def test_schluessel_entsteht_einmal_und_bleibt(speicher, sender):  # AC-1, Schlüssel in der Datenbank
    erster = Mitteilungen(speicher, ADRESSE, sender=sender).oeffentlicher_schluessel()
    roh = b64d(erster)
    assert len(roh) == 65 and roh[0] == 4
    ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), roh)  # ein Punkt auf P-256
    assert Mitteilungen(speicher, ADRESSE, sender=sender).oeffentlicher_schluessel() == erster
    assert speicher.db.execute("SELECT COUNT(*) FROM push_schluessel").fetchone()[0] == 1


def test_abmelden_entfernt_das_abo(mt, speicher):  # AC-1 (Ausschalten)
    a = geraet(speicher, "Telefon Dachs")
    anmelden(mt, a, Abo())
    mt.abmelden(a)
    assert not mt.angemeldet(a) and abos_gesamt(speicher) == 0
    mt.abmelden(a)  # zweimal schadet nicht


# ---- AC-3: Prüfung des Endpunkts ----------------------------------------------------------------------------------

@pytest.mark.parametrize("endpoint", [
    "http://push.example.net/wpush/abc",          # kein https
    "https://localhost/wpush/abc",                # Loopback mit Namen
    "https://127.0.0.1/wpush/abc",                # Loopback
    "https://[::1]/wpush/abc",                    # Loopback IPv6
    "https://10.0.0.8/wpush/abc",                 # privat
    "https://172.16.4.2/wpush/abc",               # privat
    "https://192.168.178.1/wpush/abc",            # privat
    "https://203.0.113.9/wpush/abc",              # rohe IP (öffentlich, Dokumentationsnetz)
    "https://[2001:db8::7]/wpush/abc",            # rohe IPv6
    "https://127.1/wpush/abc",                    # verkürzte IPv4 (Browser lesen sie als 127.0.0.1)
    "https://2130706433/wpush/abc",               # IPv4 als eine Zahl
    "https://push.example.net@127.0.0.1/wpush",   # Täuschung mit Nutzerteil
    "https://intranet/wpush/abc",                 # Name ohne Punkt: nur im eigenen Netz auflösbar
    "https://drucker.local/wpush/abc",            # mDNS, eigenes Netz
    "https://push.example.net/" + "a" * 488,      # 513 Zeichen
    "",
    None,
])
async def test_endpunkt_wird_abgelehnt_und_nie_angefragt(mt, speicher, sender, endpoint):  # AC-3
    a = geraet(speicher, "Telefon Dachs")
    abo = Abo()
    with pytest.raises(ValueError):
        mt.anmelden(a, endpoint, abo.p256dh, abo.auth)
    assert not mt.angemeldet(a) and abos_gesamt(speicher) == 0
    await mt.senden("probe")
    assert sender.anfragen == []


def test_endpunkt_mit_genau_512_zeichen_geht(mt, speicher):  # AC-3, Grenze
    a = geraet(speicher, "Telefon Dachs")
    lang = "https://push.example.net/" + "a" * 487
    assert len(lang) == 512
    anmelden(mt, a, Abo(lang))
    assert mt.angemeldet(a)


@pytest.mark.parametrize("p256dh, auth", [
    (b64e(b"\x04" + bytes(63)), b64e(bytes(16))),      # 64 Byte
    (b64e(b"\x04" + bytes(65)), b64e(bytes(16))),      # 66 Byte
    (None, b64e(bytes(16))),
    ("gültig?!", b64e(bytes(16))),                     # kein base64url
    ("p256", b64e(bytes(15))),                         # Platzhalter, wird unten durch einen gültigen Schlüssel ersetzt
    ("p256", b64e(bytes(17))),
    ("p256", None),
])
def test_falsche_schluesselgroessen_werden_abgelehnt(mt, speicher, p256dh, auth):  # AC-3, Schlüsselgrößen
    a = geraet(speicher, "Telefon Dachs")
    if p256dh == "p256":
        p256dh = Abo().p256dh
    with pytest.raises(ValueError):
        mt.anmelden(a, ENDPUNKT, p256dh, auth)
    assert abos_gesamt(speicher) == 0


# ---- AC-4: Verschlüsselung nach RFC 8291 ---------------------------------------------------------------------------

def test_rfc8291_testvektor():  # AC-4
    server = ec.derive_private_key(int.from_bytes(b64d(RFC_AS_PRIVAT), "big"), ec.SECP256R1())
    ergebnis = verschluesseln(RFC_KLARTEXT, RFC_UA_OEFFENTLICH, RFC_AUTH, salt=b64d(RFC_SALT), server_schluessel=server)
    assert ergebnis == b64d(RFC_NACHRICHT)
    empfaenger = ec.derive_private_key(int.from_bytes(b64d(RFC_UA_PRIVAT), "big"), ec.SECP256R1())
    assert entschluesseln(ergebnis, empfaenger, b64d(RFC_AUTH)) == RFC_KLARTEXT


def test_verschluesseln_mit_zufall_ist_je_mal_anders_und_lesbar():  # AC-4
    abo = Abo()
    erstes = verschluesseln(b'{"anlass":"probe"}', abo.p256dh, abo.auth)
    zweites = verschluesseln(b'{"anlass":"probe"}', abo.p256dh, abo.auth)
    assert erstes != zweites and erstes[:16] != zweites[:16]  # eigener Salt, eigener Server-Schlüssel
    assert abo.entschluesseln(erstes) == abo.entschluesseln(zweites) == b'{"anlass":"probe"}'


# ---- AC-5: VAPID-Kopf und Nutzlast ---------------------------------------------------------------------------------

def vapid_pruefen(kopf: str, endpoint_ursprung: str, oeffentlich: str, jetzt) -> dict:
    treffer = re.fullmatch(r"vapid t=([A-Za-z0-9_\-]+\.[A-Za-z0-9_\-]+\.[A-Za-z0-9_\-]+),\s*k=([A-Za-z0-9_\-]+)", kopf)
    assert treffer, kopf
    token, k = treffer.groups()
    assert k == oeffentlich
    teil_kopf, teil_inhalt, teil_unterschrift = token.split(".")
    assert json.loads(b64d(teil_kopf)) == {"typ": "JWT", "alg": "ES256"}
    inhalt = json.loads(b64d(teil_inhalt))
    roh = b64d(teil_unterschrift)
    assert len(roh) == 64  # ES256 nach JWS: r und s je 32 Byte
    schluessel = ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), b64d(k))
    unterschrift = encode_dss_signature(int.from_bytes(roh[:32], "big"), int.from_bytes(roh[32:], "big"))
    try:
        schluessel.verify(unterschrift, f"{teil_kopf}.{teil_inhalt}".encode(), ec.ECDSA(hashes.SHA256()))
    except InvalidSignature:
        pytest.fail("VAPID-Unterschrift passt nicht zum Schlüssel")
    assert inhalt["aud"] == endpoint_ursprung
    assert inhalt["sub"] == ADRESSE
    assert jetzt.timestamp() < inhalt["exp"] <= (jetzt + timedelta(hours=12)).timestamp()
    return inhalt


@pytest.mark.parametrize("endpoint, ursprung", [
    (ENDPUNKT, "https://push.example.net"),
    ("https://push.example.net:8443/wpush/abc?x=1", "https://push.example.net:8443"),
])
def test_vapid_kopf(mt, uhr, endpoint, ursprung):  # AC-5
    vapid_pruefen(mt.vapid_kopf(endpoint), ursprung, mt.oeffentlicher_schluessel(), uhr())


async def test_senden_traegt_vapid_und_nur_den_anlass(mt, speicher, sender, uhr):  # AC-5
    a = geraet(speicher, "Telefon Dachs")
    abo = Abo()
    anmelden(mt, a, abo)
    ergebnis = await mt.senden("ueberblick")
    assert ergebnis["gesendet"] == 1
    [(ziel, kopf, koerper)] = sender.anfragen
    assert ziel == abo.endpoint
    vapid_pruefen(kopf["Authorization"], "https://push.example.net", mt.oeffentlicher_schluessel(), uhr())
    assert kopf["Content-Encoding"] == "aes128gcm"
    assert int(kopf["TTL"]) > 0
    assert json.loads(abo.entschluesseln(koerper)) == {"anlass": "ueberblick"}


@pytest.mark.parametrize("anlass", ANLAESSE)
async def test_jeder_erlaubte_anlass_geht(mt, speicher, sender, anlass):  # AC-5
    a = geraet(speicher, "Telefon Dachs")
    abo = Abo()
    anmelden(mt, a, abo)
    await mt.senden(anlass)
    assert json.loads(abo.entschluesseln(sender.anfragen[0][2])) == {"anlass": anlass}


@pytest.mark.parametrize("anlass", ["Hallo Dachs, wir sehen uns morgen", "", None, "PROBE"])
async def test_anderer_anlass_wird_abgelehnt(mt, speicher, sender, anlass):  # AC-5, nie Nachrichtentext
    anmelden(mt, geraet(speicher, "Telefon Dachs"), Abo())
    with pytest.raises(ValueError):
        await mt.senden(anlass)
    assert sender.anfragen == []


# ---- AC-6: 404/410 räumt auf, andere Fehler nicht -------------------------------------------------------------------

@pytest.mark.parametrize("status", [404, 410])
async def test_abo_weg_bei_404_und_410(mt, speicher, sender, status):  # AC-6
    a = geraet(speicher, "Telefon Dachs")
    anmelden(mt, a, Abo())
    sender.status = status
    ergebnis = await mt.senden("probe")
    assert not mt.angemeldet(a) and abos_gesamt(speicher) == 0
    assert ergebnis["entfernt"] == 1 and ergebnis["gesendet"] == 0


@pytest.mark.parametrize("status", [400, 413, 429, 500, 503, aiohttp.ClientConnectionError("erfunden")])
async def test_abo_bleibt_bei_anderen_fehlern(mt, speicher, sender, status):  # AC-6
    a = geraet(speicher, "Telefon Dachs")
    anmelden(mt, a, Abo())
    sender.status = status
    ergebnis = await mt.senden("probe")
    assert mt.angemeldet(a)
    assert ergebnis["fehler"] == 1 and ergebnis["gesendet"] == 0 and ergebnis["entfernt"] == 0


async def test_gemischt_zaehlt_je_abo(mt, speicher, sender):  # AC-6
    a, b, c = geraet(speicher, "Telefon Dachs"), geraet(speicher, "Rechner Igel"), geraet(speicher, "Tablet Marder")
    weg, gut, kaputt = (Abo(f"https://push.example.net/wpush/{n}") for n in ("weg", "gut", "kaputt"))
    for nummer, abo in ((a, weg), (b, gut), (c, kaputt)):
        anmelden(mt, nummer, abo)
    sender.status = {weg.endpoint: 410, gut.endpoint: 201, kaputt.endpoint: 500}.get
    ergebnis = await mt.senden("probe")
    assert (ergebnis["gesendet"], ergebnis["entfernt"], ergebnis["fehler"]) == (1, 1, 1)
    assert not mt.angemeldet(a) and mt.angemeldet(b) and mt.angemeldet(c)


# ---- AC-7: Entzug des Geräts ---------------------------------------------------------------------------------------

async def test_entzogenes_geraet_verliert_seine_abos(mt, speicher, sender):  # AC-7
    a, b = geraet(speicher, "Telefon Dachs"), geraet(speicher, "Rechner Igel")
    abo_a, abo_b = Abo("https://push.example.net/wpush/a"), Abo("https://push.example.net/wpush/b")
    anmelden(mt, a, abo_a)
    anmelden(mt, b, abo_b)
    Anmeldung(speicher, ADRESSE).entziehen(a)
    assert not mt.angemeldet(a) and mt.angemeldet(b) and abos_gesamt(speicher) == 1
    await mt.senden("probe")
    assert sender.ziele == [abo_b.endpoint]


# ---- AC-8: Probe nur an das eigene Gerät ---------------------------------------------------------------------------

async def test_probe_nur_an_ein_geraet(mt, speicher, sender):  # AC-8
    a, b = geraet(speicher, "Telefon Dachs"), geraet(speicher, "Rechner Igel")
    abo_a, abo_b = Abo("https://push.example.net/wpush/a"), Abo("https://push.example.net/wpush/b")
    anmelden(mt, a, abo_a)
    anmelden(mt, b, abo_b)
    ergebnis = await mt.senden("probe", nur_passkey_id=a)
    assert ergebnis["gesendet"] == 1 and sender.ziele == [abo_a.endpoint]


# ---- AC-11: nichts hinaus, mit Grund -------------------------------------------------------------------------------

async def test_ohne_abo_geht_nichts_hinaus(mt, speicher, sender):  # AC-11
    ergebnis = await mt.senden("probe")
    assert sender.anfragen == [] and ergebnis["gesendet"] == 0 and ergebnis["grund"] == "keine_geraete"
    a, b = geraet(speicher, "Telefon Dachs"), geraet(speicher, "Rechner Igel")
    anmelden(mt, b, Abo())
    ergebnis = await mt.senden("probe", nur_passkey_id=a)  # dieses Gerät hat kein Abo
    assert sender.anfragen == [] and ergebnis["gesendet"] == 0 and ergebnis["grund"] == "keine_geraete"


async def test_ohne_inbox_adresse_nicht_verfuegbar(mt, speicher, sender):  # AC-11
    anmelden(mt, geraet(speicher, "Telefon Dachs"), Abo())
    ohne = Mitteilungen(speicher, "", sender=sender)
    assert not ohne.verfuegbar()
    ergebnis = await ohne.senden("probe")
    assert sender.anfragen == [] and ergebnis["gesendet"] == 0 and ergebnis["grund"] == "nicht_verfuegbar"


# ---- Routen: AC-1, AC-2, AC-3, AC-7, AC-8 ---------------------------------------------------------------------------

@pytest.fixture
async def dienst(aiohttp_client, speicher, uhr, sender):
    app = app_bauen(Einstellungen(daten=":memory:", schluessel=SCHLUESSEL, adresse=ADRESSE), speicher, uhr=uhr,
                    mitteilungen_sender=sender)
    return await aiohttp_client(app)


async def lesen(client, sitzung: str) -> dict:
    antwort = await schicken(client, "/api/mitteilungen", sitzung=sitzung, methode="get")
    assert antwort.status == 200, await antwort.text()
    return await antwort.json()


async def test_routen_anmelden_und_abmelden(dienst, speicher):  # AC-1
    sitzung = await geraet_anlegen(dienst, Passkey(), "Telefon Dachs")
    andere = await geraet_anlegen(dienst, Passkey(), "Rechner Igel")
    daten = await lesen(dienst, sitzung)
    assert daten["verfuegbar"] is True and daten["angemeldet"] is False
    assert len(b64d(daten["schluessel"])) == 65
    antwort = await schicken(dienst, "/api/mitteilungen/anmelden", Abo().json(), sitzung=sitzung)
    assert antwort.status == 200, await antwort.text()
    assert (await lesen(dienst, sitzung))["angemeldet"] is True
    assert (await lesen(dienst, andere))["angemeldet"] is False
    assert abos_gesamt(speicher) == 1
    antwort = await schicken(dienst, "/api/mitteilungen/abmelden", {}, sitzung=sitzung)
    assert antwort.status == 200, await antwort.text()
    assert (await lesen(dienst, sitzung))["angemeldet"] is False and abos_gesamt(speicher) == 0


async def test_routen_ohne_sitzung_lehnen_ab(dienst, speicher, sender):  # AC-2
    sitzung = await geraet_anlegen(dienst, Passkey(), "Telefon Dachs")
    for methode, pfad in ROUTEN:
        daten = Abo().json() if methode == "POST" else None
        ohne = await schicken(dienst, pfad, daten, methode=methode.lower())
        assert ohne.status == 401, (pfad, ohne.status)
        falsch = await schicken(dienst, pfad, daten, sitzung="erfunden-ungueltig", methode=methode.lower())
        assert falsch.status == 401, (pfad, falsch.status)
        if methode == "POST":
            fremd = await schicken(dienst, pfad, daten, sitzung=sitzung, koepfe={"Origin": "https://fremd.example"})
            assert fremd.status == 401, (pfad, fremd.status)  # fremde Seite trotz Cookie
            schluessel = await schicken(dienst, pfad, daten, koepfe=MIT)
            assert schluessel.status in (401, 403), (pfad, schluessel.status)  # kein Gerät: nur mit Sitzung
    assert abos_gesamt(speicher) == 0 and sender.anfragen == []


async def test_route_lehnt_schlechten_endpunkt_ab(dienst, speicher, sender):  # AC-3
    sitzung = await geraet_anlegen(dienst, Passkey(), "Telefon Dachs")
    for endpoint in ("http://push.example.net/wpush/abc", "https://127.0.0.1/wpush/abc", "https://192.168.178.1/x"):
        daten = {**Abo().json(), "endpoint": endpoint}
        antwort = await schicken(dienst, "/api/mitteilungen/anmelden", daten, sitzung=sitzung)
        assert antwort.status == 400, (endpoint, antwort.status)
    assert abos_gesamt(speicher) == 0
    await schicken(dienst, "/api/mitteilungen/probe", {}, sitzung=sitzung)
    assert sender.anfragen == []


async def test_route_probe_nur_an_dieses_geraet(dienst, sender):  # AC-8
    sitzung_a = await geraet_anlegen(dienst, Passkey(), "Telefon Dachs")
    sitzung_b = await geraet_anlegen(dienst, Passkey(), "Rechner Igel")
    abo_a, abo_b = Abo("https://push.example.net/wpush/a"), Abo("https://push.example.net/wpush/b")
    for sitzung, abo in ((sitzung_a, abo_a), (sitzung_b, abo_b)):
        antwort = await schicken(dienst, "/api/mitteilungen/anmelden", abo.json(), sitzung=sitzung)
        assert antwort.status == 200, await antwort.text()
    antwort = await schicken(dienst, "/api/mitteilungen/probe", {}, sitzung=sitzung_a)
    assert antwort.status == 200, await antwort.text()
    assert (await antwort.json())["gesendet"] == 1
    assert sender.ziele == [abo_a.endpoint]
    assert json.loads(abo_a.entschluesseln(sender.anfragen[0][2])) == {"anlass": "probe"}


async def test_route_entziehen_nimmt_abos_mit(dienst, speicher, sender):  # AC-7 über die Schnittstelle
    sitzung_a = await geraet_anlegen(dienst, Passkey(), "Telefon Dachs")
    sitzung_b = await geraet_anlegen(dienst, Passkey(), "Rechner Igel")
    abo_a = Abo("https://push.example.net/wpush/a")
    await schicken(dienst, "/api/mitteilungen/anmelden", abo_a.json(), sitzung=sitzung_a)
    nummer_a = speicher.db.execute("SELECT id FROM passkeys WHERE name = 'Telefon Dachs'").fetchone()[0]
    antwort = await schicken(dienst, f"/api/anmeldung/geraete/{nummer_a}/entziehen", {}, sitzung=sitzung_b)
    assert antwort.status == 200, await antwort.text()
    assert abos_gesamt(speicher) == 0
    await schicken(dienst, "/api/mitteilungen/probe", {}, sitzung=sitzung_b)
    assert sender.anfragen == []


# ---- AC-12: Texte ---------------------------------------------------------------------------------------------------

def test_mitteilungstexte_in_beiden_sprachen():  # AC-12
    for anlass in ANLAESSE:
        schluessel = f"web.hinweis.mitteilung.{anlass}"
        de, en = texte.KATALOGE["de"].get(schluessel), texte.KATALOGE["en"].get(schluessel)
        assert de and en and de != en, schluessel
        assert "{" not in de + en, schluessel
