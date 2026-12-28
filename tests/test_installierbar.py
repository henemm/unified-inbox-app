"""Web-App installierbar, Dienst-Seite (docs/specs/feature/web-app-installierbar.md, #55, AC-1 bis AC-3, AC-7 Texte, AC-8). Alle Daten sind erfunden."""
import json
import re
import shutil

import pytest

from inbox import seiten, texte
from inbox.dienst import app_bauen
from inbox.einstellungen import Einstellungen
from passkey import ADRESSE
from test_dienst import SCHLUESSEL
from test_seiten import RICHTLINIE
from test_betrieb import BETRIEB

NEUE_WEGE = {"/manifest.webmanifest": "application/manifest+json", "/sw.js": "text/javascript", "/version.js": "text/javascript",
             "/symbol-192.png": "image/png", "/symbol-512.png": "image/png", "/symbol-apple.png": "image/png",
             "/symbol-maske-512.png": "image/png"}
TEXT_SCHLUESSEL = ("version.titel", "version.stand", "version.pruefen", "version.aktuell", "version.nur")


def dienst_aus(aiohttp_client, speicher, ordner=None):
    if ordner is not None:
        seiten.ORDNER = ordner
    return aiohttp_client(app_bauen(Einstellungen(daten=":memory:", schluessel=SCHLUESSEL, adresse=ADRESSE), speicher))


@pytest.fixture
async def dienst(aiohttp_client, monat):
    return await dienst_aus(aiohttp_client, monat[0])


@pytest.fixture
def kopie(tmp_path, monkeypatch):
    ziel = tmp_path / "oberflaeche"
    shutil.copytree(seiten.ORDNER, ziel)
    monkeypatch.setattr(seiten, "ORDNER", ziel)
    return ziel


async def test_manifest_und_symbole_ohne_sitzung(dienst):  # AC-1
    for pfad, art in NEUE_WEGE.items():
        antwort = await dienst.get(pfad)
        assert antwort.status == 200, pfad
        assert antwort.headers["Content-Type"].startswith(art), (pfad, antwort.headers["Content-Type"])
    m = await (await dienst.get("/manifest.webmanifest")).json()
    assert m["display"] == "standalone" and m["start_url"] == "/" and m["scope"] == "/" and m["name"] and m["short_name"]
    groessen = {(s["sizes"], s.get("purpose", "any")) for s in m["icons"]}
    assert {("192x192", "any"), ("512x512", "any"), ("512x512", "maskable")} <= groessen
    for s in m["icons"]:
        assert (await dienst.get(s["src"])).status == 200, s["src"]
    html = await (await dienst.get("/")).text()
    assert '<link rel="manifest" href="/manifest.webmanifest">' in html
    assert re.search(r'<link rel="apple-touch-icon" href="/symbol-apple\.png">', html)
    assert re.search(r'<meta name="theme-color" content="#[0-9a-fA-F]{6}">', html)
    assert ADRESSE not in json.dumps(m)  # keine Adresse der Instanz


async def test_richtlinie_und_nur_huelle_ohne_sitzung(dienst):  # AC-2
    erwartet = RICHTLINIE + "; manifest-src 'self'; worker-src 'self'"
    for pfad in NEUE_WEGE:
        k = (await dienst.get(pfad)).headers
        assert k["Content-Security-Policy"] == erwartet, pfad
        assert k["X-Content-Type-Options"] == "nosniff", pfad
    for pfad in NEUE_WEGE:  # offen ist nur GET
        assert (await dienst.post(pfad, json={}, headers={"Origin": ADRESSE})).status in (401, 404, 405), pfad
    assert "Content-Security-Policy" in (await dienst.get("/")).headers
    assert "manifest-src 'self'" in (await dienst.get("/")).headers["Content-Security-Policy"]


async def test_sw_version_stabil_und_abhaengig_von_der_huelle(aiohttp_client, monat, kopie):  # AC-3
    erster = await dienst_aus(aiohttp_client, monat[0])
    a = await erster.get("/sw.js")
    assert a.headers["Cache-Control"] == "no-cache" and a.headers["Service-Worker-Allowed"] == "/"
    text = await a.text()
    assert "__VERSION__" not in text
    assert text == await (await erster.get("/sw.js")).text()
    meta = re.search(r'<meta name="huellenversion" content="([0-9a-f]{12})">', await (await erster.get("/")).text()).group(1)
    assert meta in text
    zweiter = await dienst_aus(aiohttp_client, monat[0])  # Neustart des Dienstes, gleiche Hülle
    assert text == await (await zweiter.get("/sw.js")).text()
    (kopie / "app.css").write_text((kopie / "app.css").read_text(encoding="utf-8") + "\n/* neu */\n", encoding="utf-8")
    dritter = await dienst_aus(aiohttp_client, monat[0])
    neu = await (await dritter.get("/sw.js")).text()
    assert neu != text and meta not in neu


def test_texte_version_in_beiden_sprachen():  # AC-7
    for sprache in ("de", "en"):
        for k in TEXT_SCHLUESSEL:
            assert texte.KATALOGE[sprache]["web." + k]
    assert texte.text("de", "web.version.stand", v="abc") == "Die Version „abc“ · aktuell"  # #551
    assert texte.text("en", "web.version.stand", v="abc") == "The version “abc” · up to date"
    assert texte.text("de", "web.version.nur", v="abc") == "Die Version „abc“"
    assert texte.text("en", "web.version.nur", v="abc") == "The version “abc”"
    assert texte.text("de", "web.version.wort", v="abc") == "die Version „abc“"
    assert texte.text("en", "web.version.wort", v="abc") == "the version “abc”"
    assert texte.text("de", "web.version.pruefen") == "Auf Neueres prüfen"


def test_nginx_laesst_neue_wege_durch():  # AC-8
    konf = re.sub(r"#.*", "", (BETRIEB / "nginx-inbox.conf").read_text(encoding="utf-8"))
    for pfad in ("/hinweise.js", "/version.js", "/installieren.js", "/vorrat.js", "/fahrtenschreiber.js", "/sw.js", "/manifest.webmanifest", "/symbol-192.png", "/symbol-512.png",
                 "/symbol-apple.png"):
        zeile = re.search(rf"location = {re.escape(pfad)}\s*\{{([^}}]*)\}}", konf)
        assert zeile, pfad
        assert "limit_req zone=inbox_web burst=60 nodelay" in zeile.group(1), pfad
        assert "proxy_pass http://127.0.0.1:8747" in zeile.group(1), pfad


async def test_endgueltiges_symbol(dienst):  # #149: Symbol „Zusammenfluss“, auch im Browser-Tab
    import struct
    html = await (await dienst.get("/")).text()
    assert '<link rel="icon" type="image/png" href="/symbol-192.png">' in html
    for pfad, kante in (("/symbol-192.png", 192), ("/symbol-512.png", 512), ("/symbol-apple.png", 180)):
        daten = await (await dienst.get(pfad)).read()
        assert daten[:8] == b"\x89PNG\r\n\x1a\n", pfad
        assert struct.unpack(">II", daten[16:24]) == (kante, kante), pfad
        assert len(daten) > 2500, pfad  # nicht mehr das schlichte Platzhalter-Bild


async def test_manifest_vollstaendig_nach_standard(dienst):  # PWA-01, #476
    """Alle Felder des Standards; das maskierbare Symbol ist eine eigene Datei, nicht das gewöhnliche Symbol unter anderem Zweck."""
    m = await (await dienst.get("/manifest.webmanifest")).json()
    assert m["id"] == "/" and m["lang"] == "de" and m["display"] == "standalone"
    assert re.fullmatch(r"#[0-9a-fA-F]{6}", m["background_color"]) and re.fullmatch(r"#[0-9a-fA-F]{6}", m["theme_color"])
    nach_zweck = {}
    for s in m["icons"]:
        assert s["type"] == "image/png"
        nach_zweck.setdefault(s.get("purpose", "any"), []).append(s)
    assert {s["sizes"] for s in nach_zweck["any"]} >= {"192x192", "512x512"}
    assert {s["src"] for s in nach_zweck["maskable"]}.isdisjoint({s["src"] for s in nach_zweck["any"]})
    assert any(s["sizes"] == "512x512" for s in nach_zweck["maskable"])
    for s in m["icons"]:  # jede Datei ist ein PNG in der angegebenen Größe
        koerper = await (await dienst.get(s["src"])).read()
        breite = int.from_bytes(koerper[16:20], "big")
        assert koerper[:8] == b"\x89PNG\r\n\x1a\n" and f"{breite}x{breite}" == s["sizes"], s["src"]
    assert (await dienst.get("/symbol-apple.png")).status == 200


async def test_apple_angaben_der_installierten_app(dienst):  # #442 Punkt 1
    html = await (await dienst.get("/")).text()
    assert '<meta name="apple-mobile-web-app-capable" content="yes">' in html
    assert '<meta name="mobile-web-app-capable" content="yes">' in html
    assert re.search(r'<meta name="apple-mobile-web-app-status-bar-style" content="(default|black-translucent)">', html)
    assert re.search(r'<meta name="apple-mobile-web-app-title" content="[^"]+">', html)
