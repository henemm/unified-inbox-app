"""Anmeldung mit Passkey an der Schnittstelle (docs/specs/feature/anmeldung.md, AC-8 bis AC-23). Alle Daten sind erfunden."""
import os
import re
import subprocess
import sys
from http.cookies import SimpleCookie

import pytest

from inbox import texte
from inbox.anmeldung import Anmeldung
from inbox.dienst import ANMELDUNG, app_bauen
from inbox.einstellungen import Einstellungen
from inbox.regeln import Fehler
from inbox.speicher import Speicher
from passkey import ADRESSE, Passkey, Uhr
from test_dienst import MIT, PFADE, SCHLUESSEL, WURZEL

HERKUNFT = {"Origin": ADRESSE}
COOKIE = "__Host-sitzung"
OHNE_SITZUNG = ("/api/anmeldung/aufgabe", "/api/anmeldung/anlegen", "/api/anmeldung/anmelden")
MIT_SITZUNG = (("POST", "/api/anmeldung/abmelden"), ("GET", "/api/anmeldung/geraete"), ("POST", "/api/anmeldung/code"),
               ("POST", "/api/anmeldung/geraete/1/entziehen"))
ABGEWIESEN = {"fehler": "anmeldung", "meldung": texte.text("de", "fehler.anmeldung")}


@pytest.fixture
def uhr():
    return Uhr()


@pytest.fixture
async def mit_adresse(aiohttp_client, monat, uhr):
    speicher, _ = monat
    return await aiohttp_client(app_bauen(Einstellungen(daten=":memory:", schluessel=SCHLUESSEL, adresse=ADRESSE), speicher, uhr=uhr))


def keks(antwort) -> SimpleCookie:
    """Das Cookie aus der Antwort; der Krug des Test-Programms wird geleert, damit nur gesendet wird, was der Test will."""
    gesammelt = SimpleCookie()
    for zeile in antwort.headers.getall("Set-Cookie", []):
        gesammelt.load(zeile)
    return gesammelt


def sitzung_aus(client, antwort) -> str:
    client.session.cookie_jar.clear()
    return keks(antwort)[COOKIE].value


async def schicken(client, pfad: str, daten=None, sitzung: str | None = None, koepfe=None, methode: str = "post"):
    koepfe = {**HERKUNFT, **(koepfe or {})}
    if sitzung is not None:
        koepfe["Cookie"] = f"{COOKIE}={sitzung}"
    antwort = await getattr(client, methode)(pfad, json=daten, headers={k: v for k, v in koepfe.items() if v is not None})
    client.session.cookie_jar.clear()
    return antwort


async def geraet_anlegen(client, pk: Passkey, name: str = "Telefon Dachs", code: str | None = None) -> str:
    code = code or client.app[ANMELDUNG].code_ausstellen()["code"]
    aufgabe = await schicken(client, "/api/anmeldung/aufgabe", {"zweck": "anlegen", "code": code, "name": name})
    assert aufgabe.status == 200, await aufgabe.text()
    antwort = await schicken(client, "/api/anmeldung/anlegen", pk.anlegen((await aufgabe.json())["aufgabe"]))
    assert antwort.status == 200, await antwort.text()
    return sitzung_aus(client, antwort)


async def geraet_anmelden(client, pk: Passkey, status: int = 200) -> str | None:
    aufgabe = await schicken(client, "/api/anmeldung/aufgabe", {"zweck": "anmelden"})
    assert aufgabe.status == 200
    antwort = await schicken(client, "/api/anmeldung/anmelden", pk.anmelden((await aufgabe.json())["aufgabe"]))
    assert antwort.status == status, await antwort.text()
    if status != 200:
        assert await antwort.json() == ABGEWIESEN
        return None
    return sitzung_aus(client, antwort)


async def mit_keks(client, pfad: str, sitzung: str):
    antwort = await client.get(pfad, headers={"Cookie": f"{COOKIE}={sitzung}"})
    client.session.cookie_jar.clear()
    return antwort


async def test_anlegen_setzt_ein_geschuetztes_sitzungs_cookie(mit_adresse, monat):
    speicher, _ = monat
    pk = Passkey()
    code = mit_adresse.app[ANMELDUNG].code_ausstellen()["code"]
    aufgabe = await schicken(mit_adresse, "/api/anmeldung/aufgabe", {"zweck": "anlegen", "code": code, "name": "Telefon Dachs"})
    daten = await aufgabe.json()
    assert aufgabe.status == 200 and daten["rp_id"] == "inbox.example"
    antwort = await schicken(mit_adresse, "/api/anmeldung/anlegen", pk.anlegen(daten["aufgabe"]))
    assert antwort.status == 200
    gesetzt = keks(antwort)[COOKIE]
    assert gesetzt["secure"] and gesetzt["httponly"] and gesetzt["samesite"] == "Strict" and gesetzt["path"] == "/"
    assert not gesetzt["domain"]  # __Host- verlangt: ohne Domain
    assert len(gesetzt.value) >= 40
    assert speicher.db.execute("SELECT name FROM passkeys").fetchone()[0] == "Telefon Dachs"
    assert gesetzt.value not in "\n".join(speicher.db.iterdump())
    assert (await mit_keks(mit_adresse, "/api/konten", gesetzt.value)).status == 200
    # Derselbe Passkey ein zweites Mal (AC-13)
    code = mit_adresse.app[ANMELDUNG].code_ausstellen()["code"]
    aufgabe = await schicken(mit_adresse, "/api/anmeldung/aufgabe", {"zweck": "anlegen", "code": code, "name": "Nochmal"})
    zweimal = await schicken(mit_adresse, "/api/anmeldung/anlegen", pk.anlegen((await aufgabe.json())["aufgabe"]))
    assert zweimal.status == 401 and await zweimal.json() == ABGEWIESEN
    assert speicher.db.execute("SELECT COUNT(*) FROM passkeys").fetchone()[0] == 1


async def test_anmelden_und_abmelden(mit_adresse):
    pk = Passkey()
    await geraet_anlegen(mit_adresse, pk)
    sitzung = await geraet_anmelden(mit_adresse, pk)
    assert (await mit_keks(mit_adresse, "/api/konten", sitzung)).status == 200
    antwort = await schicken(mit_adresse, "/api/anmeldung/abmelden", sitzung=sitzung)
    assert antwort.status == 200
    geloescht = keks(antwort)[COOKIE]
    assert geloescht.value == "" and (geloescht["max-age"] == "0" or "1970" in geloescht["expires"])
    assert geloescht["secure"] and geloescht["path"] == "/"
    nachher = await mit_keks(mit_adresse, "/api/konten", sitzung)
    assert nachher.status == 401 and await nachher.json() == ABGEWIESEN


async def test_falsche_eingaben_bei_den_offenen_endpunkten(mit_adresse):
    for pfad in OHNE_SITZUNG:
        for daten in (None, [], "text", {"zweck": "loeschen"}, {"zweck": "anlegen"}, {"zweck": "anlegen", "code": "00000000", "name": "x"}):
            antwort = await schicken(mit_adresse, pfad, daten)
            assert antwort.status == 401 and await antwort.json() == ABGEWIESEN, (pfad, daten)
        roh = await mit_adresse.post(pfad, data=b"\xff\xfe kein json", headers=HERKUNFT)
        assert roh.status == 401 and await roh.json() == ABGEWIESEN
        assert (await mit_adresse.get(pfad)).status == 401  # nur POST


async def test_mit_sitzung_ist_alles_lesbar_wie_mit_dem_schluessel(mit_adresse):
    sitzung = await geraet_anlegen(mit_adresse, Passkey())
    for pfad in PFADE:
        mit_schluessel = await mit_adresse.get(pfad, headers=MIT)
        mit_sitzung = await mit_keks(mit_adresse, pfad, sitzung)
        assert mit_sitzung.status == mit_schluessel.status == 200, pfad
        assert await mit_sitzung.json() == await mit_schluessel.json(), pfad
    # AC-20: der Schlüssel der Instanz öffnet weiter alles Lesende, auch mit Adresse
    assert (await mit_adresse.get("/api/stand", headers=MIT)).status == 200


async def test_ohne_gueltige_sitzung_ist_die_antwort_ueberall_dieselbe(mit_adresse, uhr, monat):
    # AC-18: abgelaufene, beendete, erfundene und fremde Sitzungen öffnen nichts, und die Antwort verrät nichts.
    pk = Passkey()
    beendet = await geraet_anlegen(mit_adresse, pk)
    await schicken(mit_adresse, "/api/anmeldung/abmelden", sitzung=beendet)
    abgelaufen = await geraet_anmelden(mit_adresse, pk)
    uhr.vor(days=14, seconds=1)
    falsche = [beendet, abgelaufen, "erfunden", "", abgelaufen + "x", SCHLUESSEL]
    koerper = set()
    pfade = PFADE + ("/index.html", "/api", "/api/gibt-es-nicht", "/mcp", "/api/anmeldung", "/api/anmeldung/gibt-es-nicht")
    for wert in falsche + [None]:
        for pfad in pfade:
            antwort = await (mit_keks(mit_adresse, pfad, wert) if wert is not None else mit_adresse.get(pfad))
            assert antwort.status == 401, (pfad, wert)
            assert await antwort.json() == ABGEWIESEN
            koerper.add(await antwort.read())
        for methode, pfad in MIT_SITZUNG:
            antwort = await schicken(mit_adresse, pfad, sitzung=wert, methode=methode.lower())
            assert antwort.status == 401 and not keks(antwort), (pfad, wert)
            koerper.add(await antwort.read())
    assert len(koerper) == 1


async def test_schreiben_mit_sitzung_nur_von_der_eigenen_herkunft(mit_adresse):
    # AC-19: Ohne `Origin` oder mit fremdem wird ein schreibender Aufruf abgelehnt, auch mit gültiger Sitzung.
    sitzung = await geraet_anlegen(mit_adresse, Passkey())
    for herkunft in (None, "https://fremd.example", "null", "http://inbox.example", ADRESSE + "/", ADRESSE + ".fremd.example"):
        for pfad in ("/api/anmeldung/code", "/api/anmeldung/abmelden", "/api/anmeldung/geraete/1/entziehen"):
            antwort = await schicken(mit_adresse, pfad, sitzung=sitzung, koepfe={"Origin": herkunft})
            assert antwort.status == 401 and await antwort.json() == ABGEWIESEN, (herkunft, pfad)
    assert (await mit_keks(mit_adresse, "/api/konten", sitzung)).status == 200  # Lesen braucht keine Herkunft; Sitzung lebt
    neu = await schicken(mit_adresse, "/api/anmeldung/code", sitzung=sitzung)
    assert neu.status == 200


async def test_angemeldetes_geraet_stellt_einen_code_fuer_das_naechste_aus(mit_adresse):
    # AC-11; acht Ziffern seit #109 (AC-5)
    erstes = await geraet_anlegen(mit_adresse, Passkey(), name="Telefon Dachs")
    antwort = await schicken(mit_adresse, "/api/anmeldung/code", sitzung=erstes)
    daten = await antwort.json()
    assert antwort.status == 200 and len(daten["code"]) == 8 and daten["code"].isdigit() and daten["bis"] == "2026-12-23T09:10:00Z"
    zweites = await geraet_anlegen(mit_adresse, Passkey(), name="Laptop Marder", code=daten["code"])
    assert (await mit_keks(mit_adresse, "/api/stand", zweites)).status == 200


async def test_geraete_auflisten_und_entziehen(mit_adresse):
    # AC-22, AC-23
    dachs, marder = Passkey(), Passkey()
    a = await geraet_anlegen(mit_adresse, dachs, name="Telefon Dachs")
    b = await geraet_anlegen(mit_adresse, marder, name="Laptop Marder")
    antwort = await mit_keks(mit_adresse, "/api/anmeldung/geraete", a)
    liste = (await antwort.json())["geraete"]
    assert [(g["name"], g["aktuell"]) for g in liste] == [("Telefon Dachs", True), ("Laptop Marder", False)]
    assert all(set(g) == {"nummer", "name", "angelegt", "zuletzt", "entzogen", "aktuell"} for g in liste)
    text = await antwort.text()
    assert dachs.id not in text and marder.id not in text
    nummer = liste[0]["nummer"]
    entzogen = await schicken(mit_adresse, f"/api/anmeldung/geraete/{nummer}/entziehen", sitzung=b)
    assert entzogen.status == 200
    assert (await mit_keks(mit_adresse, "/api/stand", a)).status == 401
    assert (await mit_keks(mit_adresse, "/api/stand", b)).status == 200
    await geraet_anmelden(mit_adresse, dachs, status=401)
    await geraet_anmelden(mit_adresse, marder)
    liste = (await (await mit_keks(mit_adresse, "/api/anmeldung/geraete", b)).json())["geraete"]
    assert liste[0]["entzogen"] is not None and liste[1]["entzogen"] is None
    unbekannt = await schicken(mit_adresse, "/api/anmeldung/geraete/99999/entziehen", sitzung=b)
    assert unbekannt.status == 404
    for falsch in ("x", "0", "-1", "1.5"):
        assert (await schicken(mit_adresse, f"/api/anmeldung/geraete/{falsch}/entziehen", sitzung=b)).status == 404


async def test_ohne_adresse_startet_der_dienst_und_lehnt_jede_anmeldung_ab(aiohttp_client, monat):
    # AC-21
    speicher, _ = monat
    ohne = await aiohttp_client(app_bauen(Einstellungen(daten=":memory:", schluessel=SCHLUESSEL), speicher))
    assert (await ohne.get("/api/gesundheit")).status == 200
    assert (await ohne.get("/api/stand", headers=MIT)).status == 200
    code = ohne.app[ANMELDUNG].code_ausstellen()["code"]
    for pfad, daten in (("/api/anmeldung/aufgabe", {"zweck": "anmelden"}),
                        ("/api/anmeldung/aufgabe", {"zweck": "anlegen", "code": code, "name": "Telefon Dachs"}),
                        ("/api/anmeldung/anlegen", Passkey().anlegen("AAAA")), ("/api/anmeldung/anmelden", Passkey().anmelden("AAAA"))):
        for koepfe in ({}, HERKUNFT, {"Origin": "null"}):
            antwort = await ohne.post(pfad, json=daten, headers=koepfe)
            assert antwort.status == 401 and await antwort.json() == ABGEWIESEN, (pfad, koepfe)


def test_python_m_inbox_code_stellt_den_ersten_code_aus(tmp_path):
    # AC-8, seit #109 AC-5: acht Ziffern, zehn Minuten; gespeichert ist nur der Prüfwert, und der Code taugt zum Anlegen.
    pfad = str(tmp_path / "inbox.sqlite")
    umgebung = {**{k: v for k, v in os.environ.items() if not k.startswith("INBOX_")}, "INBOX_DATEN": pfad}
    lauf = subprocess.run([sys.executable, "-m", "inbox", "code"], cwd=WURZEL, capture_output=True, text=True, timeout=20, env=umgebung)
    assert lauf.returncode == 0, lauf.stderr
    codes = re.findall(r"(?<!\d)\d{8}(?!\d)", lauf.stdout)
    assert len(codes) == 1 and "10" in lauf.stdout and "Traceback" not in lauf.stderr
    speicher = Speicher(pfad)
    try:
        assert codes[0] not in "\n".join(speicher.db.iterdump())
        Anmeldung(speicher, ADRESSE).aufgabe_anlegen(codes[0], "Telefon Dachs")
    finally:
        speicher.schliessen()
    falsch = subprocess.run([sys.executable, "-m", "inbox", "code", "nochwas"], cwd=WURZEL, capture_output=True, text=True,
                            timeout=20, env=umgebung)
    assert falsch.returncode != 0 and texte.text("de", "betrieb.aufruf") in falsch.stderr


def test_python_m_inbox_code_nennt_die_adresse_zum_einrichten(tmp_path):
    # Web-App-Grundgerüst (#57), Gegenprüfung F001: Zur Seite „Erstes Gerät“ führt kein Verweis; die Adresse nennt der
    # Server beim Ausgeben des Codes, gebaut aus der Adresse der Instanz.
    umgebung = {**{k: v for k, v in os.environ.items() if not k.startswith("INBOX_")},
                "INBOX_DATEN": str(tmp_path / "inbox.sqlite"), "INBOX_ADRESSE": ADRESSE + "/"}
    lauf = subprocess.run([sys.executable, "-m", "inbox", "code"], cwd=WURZEL, capture_output=True, text=True, timeout=20, env=umgebung)
    assert lauf.returncode == 0, lauf.stderr
    assert ADRESSE + "/#/erstes-geraet" in lauf.stdout and ADRESSE + "//" not in lauf.stdout

async def test_tief_verschachteltes_json_ist_eine_abweisung_kein_absturz(mit_adresse):
    # Gegenprüfung F001: zu tief verschachtelte Eingaben führen zu `anmeldung`, nie zu einem internen Fehler.
    for pfad in OHNE_SITZUNG:
        antwort = await mit_adresse.post(pfad, data=b"[" * 100_000, headers={**HERKUNFT, "Content-Type": "application/json"})
        assert antwort.status == 401 and await antwort.json() == ABGEWIESEN, pfad


async def test_ohne_adresse_lehnen_auch_die_endpunkte_mit_sitzung_ab(aiohttp_client, monat):
    # Gegenprüfung F002 (AC-21): ohne INBOX_ADRESSE antwortet jeder Anmelde-Endpunkt `anmeldung`, auch mit Schlüssel.
    speicher, _ = monat
    ohne = await aiohttp_client(app_bauen(Einstellungen(daten=":memory:", schluessel=SCHLUESSEL), speicher))
    for methode, pfad in MIT_SITZUNG:
        antwort = await getattr(ohne, methode.lower())(pfad, headers={**MIT, **HERKUNFT})
        assert antwort.status == 401 and await antwort.json() == ABGEWIESEN, pfad
    assert (await ohne.get("/api/stand", headers=MIT)).status == 200


# ---- Anmeldung und Verbinden robuster (#109, docs/specs/fast/anmeldung-robuster.md) ---------------------------------

def von(adresse: str) -> dict:
    """Kopf, den der eigene Web-Server aus der Gegenstelle setzt; das Test-Programm spricht über die eigene Maschine."""
    return {"X-Real-IP": adresse}


ENG = OHNE_SITZUNG + ("/oauth/aufgabe", "/oauth/bestaetigen")
ANMELDEN = {"zweck": "anmelden"}


def zu_viele(sprache: str = "de") -> dict:
    return {"fehler": "zu_viele", "meldung": texte.KATALOGE[sprache].get("fehler.zu_viele")}


def falscher(*richtige: str) -> str:
    return next(c for c in (f"{n:08d}" for n in range(100)) if c not in richtige)


def test_textkataloge_haben_zu_viele():
    """AC-6 (#109): Der Fehlertext bei zu vielen Versuchen steht im Katalog, Deutsch und Englisch."""
    assert texte.KATALOGE["de"].get("fehler.zu_viele") == (
        "Zu viele Versuche in kurzer Zeit. Bitte warte eine Minute und versuche es dann noch einmal.")
    assert texte.KATALOGE["en"].get("fehler.zu_viele") == "Too many attempts in a short time. Please wait a minute and try again."


def test_eingabefeld_nimmt_acht_ziffern():
    """AC-5 (#109): Das Feld für den Code auf „Erstes Gerät“ nimmt acht Zeichen (`maxlength` 8)."""
    app = (WURZEL / "inbox" / "oberflaeche" / "app.js").read_text(encoding="utf-8")
    feld = re.search(r"el\('input', \{ id: 'code',[^}]*\}", app).group(0)
    assert re.search(r"maxlength: '?8'?\b", feld), feld


async def test_enge_bremse_je_herkunft_mit_429_in_der_sprache(mit_adresse, uhr):
    """AC-6 (#109): GIVEN eine Herkunft
    WHEN sie die offenen Anmeldeschritte schneller als die enge Bremse (10 je Minute, Vorrat 5) aufruft
    THEN bekommt sie Status 429 mit Fehler `zu_viele` und Text in ihrer Sprache, während eine andere Herkunft zugleich
    normal durchkommt."""
    eine, andere = von("198.51.100.20"), von("198.51.100.21")
    for pfad, daten in [("/api/anmeldung/aufgabe", ANMELDEN)] * 3 + [("/oauth/aufgabe", None)] * 2:
        antwort = await schicken(mit_adresse, pfad, daten, koepfe=eine)
        assert antwort.status == 200, (pfad, await antwort.text())
    for pfad in ENG:  # ein Eimer für alle offenen Anmeldeschritte
        antwort = await schicken(mit_adresse, pfad, ANMELDEN, koepfe={**eine, "Accept-Language": "de-DE,de;q=0.9"})
        assert antwort.status == 429, (pfad, await antwort.text())
        assert await antwort.json() == zu_viele()
    englisch = await schicken(mit_adresse, "/api/anmeldung/anmelden", ANMELDEN, koepfe={**eine, "Accept-Language": "en-US"})
    assert englisch.status == 429
    assert await englisch.json() == zu_viele("en")
    assert (await schicken(mit_adresse, "/api/anmeldung/aufgabe", ANMELDEN, koepfe=andere)).status == 200
    uhr.vor(seconds=6)  # zehn je Minute: nach sechs Sekunden ist wieder einer frei
    assert (await schicken(mit_adresse, "/api/anmeldung/aufgabe", ANMELDEN, koepfe=eine)).status == 200
    assert (await schicken(mit_adresse, "/api/anmeldung/aufgabe", ANMELDEN, koepfe=eine)).status == 429


async def test_gesundheit_und_seiten_ohne_anmeldung_werden_nicht_gebremst(mit_adresse):
    """#109, „Was sich nicht ändern darf“: Gesundheitsprüfung und Seiten ohne Anmeldung bremst der Dienst nicht."""
    eine = von("198.51.100.22")
    for _ in range(5):
        await schicken(mit_adresse, "/api/anmeldung/aufgabe", ANMELDEN, koepfe=eine)
    for pfad in ("/api/gesundheit", "/", "/app.js"):
        for _ in range(150):
            assert (await mit_adresse.get(pfad, headers=eine)).status == 200, pfad


async def test_grosszuegige_bremse_sperrt_die_claude_app_nicht_aus(mit_adresse):
    """AC-7 (#109): GIVEN die Claude-App ruft Konnektor und Anmeldung in üblicher Menge auf (bis 100 Aufrufe am Stück)
    WHEN der Dienst bremst (großzügig: 600 je Minute, Vorrat 100, getrennt von der engen Bremse)
    THEN wird sie nicht ausgesperrt; erst darüber hinaus kommt 429."""
    claude = von("192.0.2.50")
    for _ in range(5):
        assert (await schicken(mit_adresse, "/oauth/aufgabe", koepfe=claude)).status == 200
    assert (await schicken(mit_adresse, "/oauth/aufgabe", koepfe=claude)).status == 429  # eng ist erschöpft
    register = {"client_name": "Claude", "redirect_uris": ["https://claude.ai/api/mcp/auth_callback"],
                "token_endpoint_auth_method": "none", "grant_types": ["authorization_code"], "response_types": ["code"]}
    aufrufe = [("post", "/mcp", {}), ("get", "/.well-known/oauth-protected-resource", None),
               ("get", "/.well-known/oauth-authorization-server", None), ("post", "/oauth/register", register),
               ("get", "/oauth/authorize", None), ("post", "/oauth/token", {})]
    for n in range(100):
        methode, pfad, daten = aufrufe[n % len(aufrufe)]
        antwort = await schicken(mit_adresse, pfad, daten, koepfe=claude, methode=methode)
        assert antwort.status != 429, (n, pfad)
    antwort = await schicken(mit_adresse, "/mcp", {}, koepfe=claude)
    assert antwort.status == 429 and await antwort.json() == zu_viele()
    assert (await schicken(mit_adresse, "/mcp", {}, koepfe=von("192.0.2.51"))).status == 401


async def test_bremse_zaehlt_die_echte_gegenstelle_nicht_mitgeschickte_koepfe(aiohttp_client, monat, uhr):
    """AC-8 (#109): GIVEN eine Anfrage über den eigenen Web-Server
    WHEN sie einen eigenen `X-Forwarded-For` mitschickt
    THEN zählt die Bremse die echte Gegenstelle (hier `X-Real-IP` des Web-Servers bzw. die Verbindung), nicht den Wert."""
    speicher, _ = monat
    roh = await aiohttp_client(app_bauen(Einstellungen(daten=":memory:", schluessel=SCHLUESSEL, adresse=ADRESSE), speicher, uhr=uhr),
                               middlewares=())
    for n in range(5):  # ohne X-Real-IP: die Gegenstelle der Verbindung zählt
        antwort = await schicken(roh, "/api/anmeldung/aufgabe", ANMELDEN, koepfe={"X-Forwarded-For": f"203.0.113.{n}"})
        assert antwort.status == 200
    assert (await schicken(roh, "/api/anmeldung/aufgabe", ANMELDEN, koepfe={"X-Forwarded-For": "203.0.113.99"})).status == 429
    gesetzt = von("198.51.100.30")
    for n in range(5):
        antwort = await schicken(roh, "/api/anmeldung/aufgabe", ANMELDEN, koepfe={**gesetzt, "X-Forwarded-For": f"203.0.113.{n}"})
        assert antwort.status == 200
    antwort = await schicken(roh, "/api/anmeldung/aufgabe", ANMELDEN, koepfe={**gesetzt, "X-Forwarded-For": "203.0.113.50"})
    assert antwort.status == 429


def test_herkunft_aus_gegenstelle_und_kopf():
    """AC-8, AC-9 (#109): `X-Real-IP` gilt nur von der eigenen Maschine (Loopback), `X-Forwarded-For` nie; IPv6 zählt je
    /64-Netz, IPv4 je Adresse, Unlesbares als eine gemeinsame Herkunft „unbekannt“."""
    from inbox.bremse import herkunft

    fremd = {"X-Real-IP": "198.51.100.1", "X-Forwarded-For": "203.0.113.9"}
    assert herkunft("192.0.2.10", fremd) == herkunft("192.0.2.10", {}) == "192.0.2.10"  # ohne Loopback: die Verbindung
    assert herkunft("127.0.0.1", fremd) == herkunft("::1", {"X-Real-IP": "198.51.100.1"}) == "198.51.100.1"
    assert herkunft("127.0.0.1", {"X-Forwarded-For": "203.0.113.9"}) == herkunft("127.0.0.1", {"X-Forwarded-For": "203.0.113.10"})
    assert herkunft("127.0.0.1", {"X-Forwarded-For": "203.0.113.9"}) != herkunft("127.0.0.1", {"X-Real-IP": "203.0.113.9"})
    assert herkunft("192.0.2.10", {}) != herkunft("192.0.2.11", {})
    netz = herkunft("2001:db8:a:b::1", {})
    assert netz == herkunft("2001:db8:a:b:ffff:ffff:ffff:ffff", {}) == herkunft("127.0.0.1", {"X-Real-IP": "2001:db8:a:b::77"})
    assert netz != herkunft("2001:db8:a:c::1", {})
    for kaputt in ((None, {}), ("kaputt", {}), ("127.0.0.1", {"X-Real-IP": "nicht lesbar"}), ("127.0.0.1", {"X-Real-IP": ""})):
        assert herkunft(*kaputt) == "unbekannt", kaputt


async def test_ipv6_aus_einem_64_netz_teilt_eimer_und_fehlversuche(mit_adresse, uhr):
    """AC-9 (#109): GIVEN IPv6-Herkünfte aus demselben /64-Netz
    WHEN sie abwechselnd Anmeldeschritte aufrufen
    THEN teilen sie sich einen Eimer und einen Fehlversuchs-Zähler."""
    netz = [von("2001:db8:5:6::1"), von("2001:db8:5:6::2"), von("2001:db8:5:6:ffff::9")]
    nachbar = von("2001:db8:5:7::1")
    for n in range(5):
        assert (await schicken(mit_adresse, "/api/anmeldung/aufgabe", ANMELDEN, koepfe=netz[n % 3])).status == 200
    assert (await schicken(mit_adresse, "/api/anmeldung/aufgabe", ANMELDEN, koepfe=netz[2])).status == 429
    assert (await schicken(mit_adresse, "/api/anmeldung/aufgabe", ANMELDEN, koepfe=nachbar)).status == 200
    uhr.vor(minutes=1)  # alle Eimer wieder voll
    codes = [mit_adresse.app[ANMELDUNG].code_ausstellen()["code"] for _ in range(2)]
    falsch = falscher(*codes)
    for n in range(5):
        antwort = await schicken(mit_adresse, "/api/anmeldung/aufgabe", {"zweck": "anlegen", "code": falsch, "name": "x"},
                                 koepfe=netz[n % 2])
        assert antwort.status == 401 and await antwort.json() == ABGEWIESEN
    uhr.vor(seconds=6)
    gesperrt = await schicken(mit_adresse, "/api/anmeldung/aufgabe", {"zweck": "anlegen", "code": codes[0], "name": "x"},
                              koepfe=netz[2])
    assert gesperrt.status == 401 and await gesperrt.json() == ABGEWIESEN  # sieht aus wie ein falscher Code
    frei = await schicken(mit_adresse, "/api/anmeldung/aufgabe", {"zweck": "anlegen", "code": codes[1], "name": "x"}, koepfe=nachbar)
    assert frei.status == 200


async def test_fremde_fehlversuche_lassen_den_code_des_betreibers_gelten(mit_adresse, uhr):
    """AC-3 (#109) an der Schnittstelle: GIVEN ein gültiger Code des Betreibers
    WHEN eine fremde Herkunft fünfmal einen falschen Code eingibt
    THEN ist nur sie gesperrt, und der Code des Betreibers gelingt von seiner Herkunft."""
    fremd, betreiber = von("198.51.100.66"), von("192.0.2.10")
    codes = [mit_adresse.app[ANMELDUNG].code_ausstellen()["code"] for _ in range(2)]
    falsch = falscher(*codes)
    for _ in range(5):
        antwort = await schicken(mit_adresse, "/api/anmeldung/aufgabe", {"zweck": "anlegen", "code": falsch, "name": "x"}, koepfe=fremd)
        assert antwort.status == 401
    uhr.vor(seconds=6)
    gesperrt = await schicken(mit_adresse, "/api/anmeldung/aufgabe", {"zweck": "anlegen", "code": codes[0], "name": "x"}, koepfe=fremd)
    assert gesperrt.status == 401 and await gesperrt.json() == ABGEWIESEN
    pk = Passkey()
    aufgabe = await schicken(mit_adresse, "/api/anmeldung/aufgabe", {"zweck": "anlegen", "code": codes[1], "name": "Telefon Dachs"},
                             koepfe=betreiber)
    assert aufgabe.status == 200
    angelegt = await schicken(mit_adresse, "/api/anmeldung/anlegen", pk.anlegen((await aufgabe.json())["aufgabe"]), koepfe=betreiber)
    assert angelegt.status == 200


async def test_aufgabe_der_claude_app_taugt_nicht_fuer_die_web_app_und_umgekehrt(mit_adresse):
    """AC-2 (#109) an der Schnittstelle: GIVEN eine Aufgabe über einen Weg (`/api/anmeldung/aufgabe` = web,
    `/oauth/aufgabe` = oauth) WHEN sie über den anderen eingelöst wird THEN lehnt der Dienst ab, und sie ist verbraucht."""
    pk = Passkey()
    await geraet_anlegen(mit_adresse, pk)
    von_claude = (await (await schicken(mit_adresse, "/oauth/aufgabe")).json())["aufgabe"]
    antwort = await schicken(mit_adresse, "/api/anmeldung/anmelden", pk.anmelden(von_claude))
    assert antwort.status == 401 and await antwort.json() == ABGEWIESEN
    db = mit_adresse.app[ANMELDUNG].speicher.db
    assert db.execute("SELECT COUNT(*) FROM aufgaben").fetchone()[0] == 0  # verbraucht
    von_web = (await (await schicken(mit_adresse, "/api/anmeldung/aufgabe", ANMELDEN)).json())["aufgabe"]
    with pytest.raises(Fehler):
        mit_adresse.app[ANMELDUNG].bestaetigen(pk.anmelden(von_web), weg="oauth")
    assert db.execute("SELECT COUNT(*) FROM aufgaben").fetchone()[0] == 0
    await schicken(mit_adresse, "/oauth/aufgabe")
    await schicken(mit_adresse, "/api/anmeldung/aufgabe", ANMELDEN)
    assert sorted(z[0] for z in db.execute("SELECT weg FROM aufgaben")) == ["oauth", "web"]


def test_bremse_eimer_je_herkunft():
    """AC-6, AC-7 (#109): Token-Eimer je Herkunft; eng 10 je Minute mit Vorrat 5, großzügig 600 je Minute mit Vorrat 100."""
    from inbox.bremse import Bremse

    uhr = Uhr()
    eng = Bremse(je_minute=10, vorrat=5, uhr=uhr)
    assert [eng.erlaubt("a") for _ in range(6)] == [True] * 5 + [False]
    assert eng.erlaubt("b")
    uhr.vor(seconds=6)
    assert eng.erlaubt("a") and not eng.erlaubt("a")
    weit = Bremse(je_minute=600, vorrat=100, uhr=uhr)
    assert all(weit.erlaubt("claude") for _ in range(100)) and not weit.erlaubt("claude")
    uhr.vor(seconds=1)
    assert sum(weit.erlaubt("claude") for _ in range(12)) == 10


def test_bremse_tabelle_bleibt_begrenzt_und_bremst_weiter():
    """AC-10 (#109): GIVEN mehr als 10 000 verschiedene Herkünfte WHEN sie nacheinander ankommen
    THEN bleibt die Zähltabelle bei höchstens 10 000 Einträgen und der Dienst bremst weiter."""
    from inbox.bremse import Bremse

    uhr = Uhr()
    b = Bremse(je_minute=10, vorrat=5, uhr=uhr)
    for n in range(10_500):
        b.erlaubt(f"2001:db8:{n:x}::/64")
        assert len(b) <= 10_000
    assert not all(b.erlaubt("198.51.100.99") for _ in range(6))
    assert len(b) <= 10_000


def test_bremse_verdraengt_zuerst_volle_ruhende_eintraege():
    """AC-10 (#109): Volle, ruhende Eimer fallen zuerst weg; eine leere, aktive Herkunft bleibt gebremst, auch wenn sie
    die älteste ist."""
    from inbox.bremse import Bremse

    uhr = Uhr()
    b = Bremse(je_minute=10, vorrat=5, uhr=uhr)
    for _ in range(5):
        b.erlaubt("198.51.100.1")  # die älteste Herkunft
    for n in range(9_999):
        b.erlaubt(f"2001:db8:{n:x}::/64")
    uhr.vor(seconds=30)  # alle Eimer wieder voll
    assert all(b.erlaubt("198.51.100.1") for _ in range(5)) and not b.erlaubt("198.51.100.1")
    assert b.erlaubt("198.51.100.2")  # neu: verdrängt einen vollen, ruhenden Eintrag
    assert not b.erlaubt("198.51.100.1")
    assert len(b) <= 10_000
