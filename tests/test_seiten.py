"""Auslieferung der Web-App (docs/specs/fast/web-app-grundgeruest.md, AC-1 bis AC-5). Alle Daten sind erfunden."""
import re
from pathlib import Path

import pytest

from inbox import texte
from inbox.dienst import app_bauen
from inbox.einstellungen import Einstellungen
from passkey import ADRESSE
from test_dienst import SCHLUESSEL, WURZEL

OBERFLAECHE = WURZEL / "inbox" / "oberflaeche"
OFFEN = {"/": "text/html", "/app.js": "text/javascript", "/app.css": "text/css", "/robots.txt": "text/plain",
         "/api/texte": "application/json"}
GESCHLOSSEN = ("/index.html", "/api/stand", "/api/personen", "/api/anmeldung/geraete", "/app.png", "/api/texte/de")
RICHTLINIE = ("default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self'; connect-src 'self'; "
              "base-uri 'none'; form-action 'none'; frame-ancestors 'none'; trusted-types worker; "
              "require-trusted-types-for 'script'")  # #110


@pytest.fixture
async def dienst(aiohttp_client, monat):
    speicher, _ = monat
    return await aiohttp_client(app_bauen(Einstellungen(daten=":memory:", schluessel=SCHLUESSEL, adresse=ADRESSE), speicher))


def web_schluessel(sprache: str) -> set[str]:
    return {k for k in texte.KATALOGE[sprache] if k.startswith(("web.", "stoerung."))}


async def test_offene_pfade_ohne_sitzung(dienst):  # AC-1
    for pfad, art in OFFEN.items():
        antwort = await dienst.get(pfad)
        assert antwort.status == 200, pfad
        assert antwort.headers["Content-Type"].startswith(art), (pfad, antwort.headers["Content-Type"])


async def test_alles_andere_bleibt_geschlossen(dienst):  # AC-1
    for pfad in GESCHLOSSEN:
        assert (await dienst.get(pfad)).status == 401, pfad
    for pfad in OFFEN:  # offen ist nur GET
        assert (await dienst.post(pfad, json={}, headers={"Origin": ADRESSE})).status in (401, 404, 405), pfad


async def test_koepfe_der_ausgelieferten_dateien(dienst):  # AC-2
    for pfad in OFFEN:
        k = (await dienst.get(pfad)).headers
        assert k["Content-Security-Policy"] == RICHTLINIE + "; manifest-src 'self'; worker-src 'self'", pfad  # #55
        assert k["Cache-Control"] == "no-store", pfad
        assert k["X-Robots-Tag"] == "noindex, nofollow", pfad
        assert k["X-Content-Type-Options"] == "nosniff", pfad


async def test_seite_ohne_inline_und_fremde_adressen(dienst):  # AC-2
    html = await (await dienst.get("/")).text()
    assert not re.search(r"<script(?![^>]*\bsrc=)[^>]*>\s*\S", html), "Inline-Skript"
    assert " style=" not in html and "<style" not in html, "Inline-Stil"
    assert not re.search(r"\son\w+\s*=", html), "Ereignis-Attribut im HTML"
    assert not re.search(r"(?:src|href|action)=[\"']?(?:https?:)?//", html), "Fremde Adresse"
    css = await (await dienst.get("/app.css")).text()
    assert "@import" not in css and not re.search(r"url\(\s*[\"']?(?:https?:)?//", css)


async def test_suchmaschinen_gesperrt(dienst):  # AC-3
    assert "Disallow: /" in await (await dienst.get("/robots.txt")).text()
    html = await (await dienst.get("/")).text()
    assert re.search(r'<meta name="robots" content="noindex, nofollow">', html)
    titel = re.search(r"<title>(.*?)</title>", html, re.S).group(1).lower()
    for wort in ("inbox", "nachricht", "mail", "posteingang", "unified"):
        assert wort not in titel and wort not in re.sub(r"<[^>]+>", " ", html).lower(), wort


@pytest.mark.parametrize("sprache", ["de", "en"])
async def test_texte_je_sprache(dienst, sprache):  # AC-4
    antwort = await dienst.get("/api/texte", headers={"Accept-Language": sprache})
    erwartet = {k: v for k, v in texte.KATALOGE[sprache].items() if k.startswith(("web.", "stoerung."))}
    assert erwartet and await antwort.json() == erwartet


def test_kataloge_gleich():  # AC-4
    assert web_schluessel("de") == web_schluessel("en") and web_schluessel("de")
    for k in web_schluessel("de"):
        platzhalter = lambda s: sorted(re.findall(r"\{(\w*)\}", s))  # noqa: E731
        assert platzhalter(texte.KATALOGE["de"][k]) == platzhalter(texte.KATALOGE["en"][k]), k


def test_keine_sichtbaren_texte_im_code():  # AC-5
    html = (OBERFLAECHE / "index.html").read_text(encoding="utf-8")
    sichtbar = re.sub(r"<(script|style|title)\b.*?</\1>", "", html, flags=re.S)
    assert not re.sub(r"\s+", "", re.sub(r"<[^>]*>", "", sichtbar)), "Text im HTML"
    js = (OBERFLAECHE / "app.js").read_text(encoding="utf-8")
    for zeile in js.splitlines():
        if zeile.lstrip().startswith(("//", "*", "/*", "import")):
            continue
        for literal in re.findall(r"""(["'`])((?:\\.|(?!\1).)*)\1""", zeile):
            wert = literal[1]
            assert not re.search(r"[A-Za-zÄÖÜäöüß]{3,}\s+[A-Za-zÄÖÜäöüß]{3,}", wert) or "/" in wert or "." in wert, (zeile, wert)


def test_skripte_der_web_app_schreiben_kein_html_und_fuehren_nichts_aus():  # #110 AC-9
    ordner = Path(__file__).parent.parent / "inbox" / "oberflaeche"
    stellen = re.compile(r"innerHTML|outerHTML|insertAdjacentHTML|document\.write|\beval\s*\(|new\s+Function|srcdoc")
    for datei in ordner.glob("*.js"):
        assert not stellen.search(datei.read_text(encoding="utf-8")), datei.name


def test_worker_laden_nur_ueber_die_richtlinie():  # #110 AC-9: Skript-Adressen nur als TrustedScriptURL
    ordner = Path(__file__).parent.parent / "inbox" / "oberflaeche"
    roh = re.compile(r"""\.register\(\s*['"`]|new\s+(Shared)?Worker\s*\(|importScripts""")
    for datei in ordner.glob("*.js"):
        assert not roh.search(datei.read_text(encoding="utf-8")), datei.name
    version = (ordner / "version.js").read_text(encoding="utf-8")
    assert "createPolicy('worker'" in version and "createScriptURL" in version and "register(adresse(" in version
