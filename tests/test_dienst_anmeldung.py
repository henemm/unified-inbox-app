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
        for daten in (None, [], "text", {"zweck": "loeschen"}, {"zweck": "anlegen"}, {"zweck": "anlegen", "code": "000000", "name": "x"}):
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
    # AC-11
    erstes = await geraet_anlegen(mit_adresse, Passkey(), name="Telefon Dachs")
    antwort = await schicken(mit_adresse, "/api/anmeldung/code", sitzung=erstes)
    daten = await antwort.json()
    assert antwort.status == 200 and len(daten["code"]) == 6 and daten["code"].isdigit() and daten["bis"] == "2026-12-23T09:10:00Z"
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
    # AC-8: sechs Ziffern, zehn Minuten; gespeichert ist nur der Prüfwert, und der Code taugt zum Anlegen.
    pfad = str(tmp_path / "inbox.sqlite")
    umgebung = {**{k: v for k, v in os.environ.items() if not k.startswith("INBOX_")}, "INBOX_DATEN": pfad}
    lauf = subprocess.run([sys.executable, "-m", "inbox", "code"], cwd=WURZEL, capture_output=True, text=True, timeout=20, env=umgebung)
    assert lauf.returncode == 0, lauf.stderr
    codes = re.findall(r"(?<!\d)\d{6}(?!\d)", lauf.stdout)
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
