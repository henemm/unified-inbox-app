"""Auslieferung der Web-App: die Hülle (Seite, Skripte, Gestaltung, Manifest, Symbole), der Service Worker,
`robots.txt` und die Texte der Seiten.

Die Hülle enthält keine Daten der Instanz und lässt sich deshalb ohne Sitzung öffnen; was dahinter liegt, holt sie
erst nach der Anmeldung über die Schnittstelle. Jede ausgelieferte Datei trägt eine strenge Inhaltsrichtlinie: nur
eigene Skripte, Stile und Verbindungen, kein Inline-Code, keine fremden Adressen.

Die Version der Hülle ist ein Prüfwert über Pfad und Inhalt ihrer Dateien, beim Start berechnet (kein Zeitstempel):
Gleiche Dateien ergeben einen gleichen `sw.js`, sonst meldete der Browser bei jedem Neustart eine neue Version.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from aiohttp import web

from . import aenderungen, texte

ORDNER = Path(__file__).parent / "oberflaeche"
RICHTLINIE = ("default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self'; connect-src 'self'; "
              "base-uri 'none'; form-action 'none'; frame-ancestors 'none'; trusted-types worker; "
              "require-trusted-types-for 'script'; "
              "manifest-src 'self'; worker-src 'self'")
TEXTE = "/api/texte"
WORKER = "/sw.js"
MANIFEST = "/manifest.webmanifest"
AENDERUNGEN = "/aenderungen.json"  # die Notizen (inbox/aenderungen.py), im Vorrat jeder Version
PLATZHALTER = "__VERSION__"
FARBE = "#1F6F5B"  # Akzentfarbe der App (app.css, hell)
# Pfad → (Datei im Ordner `oberflaeche` oder None, Inhaltstyp)
DATEIEN = {"/": ("index.html", "text/html"), "/app.js": ("app.js", "text/javascript"),
           "/app.css": ("app.css", "text/css"), "/hinweise.js": ("hinweise.js", "text/javascript"),
           "/version.js": ("version.js", "text/javascript"), "/installieren.js": ("installieren.js", "text/javascript"),
           "/fahrtenschreiber.js": ("fahrtenschreiber.js", "text/javascript"),
           "/vorrat.js": ("vorrat.js", "text/javascript"),
           "/startfehler.js": ("startfehler.js", "text/javascript"), "/hoehe.js": ("hoehe.js", "text/javascript"),
           "/aenderungen.js": ("aenderungen.js", "text/javascript"),
           AENDERUNGEN: (None, "application/json"),
           "/symbol-192.png": ("symbol-192.png", "image/png"),
           "/symbol-512.png": ("symbol-512.png", "image/png"), "/symbol-maske-512.png": ("symbol-maske-512.png", "image/png"),
           "/symbol-apple.png": ("symbol-apple.png", "image/png"),
           "/robots.txt": (None, "text/plain")}
# Die Hülle in fester Reihenfolge: daraus kommen Version und Cache-Liste des Workers.
HUELLE = ("/", "/app.js", "/hinweise.js", "/version.js", "/installieren.js", "/fahrtenschreiber.js", "/vorrat.js", "/startfehler.js", "/hoehe.js", "/aenderungen.js", AENDERUNGEN, "/app.css", MANIFEST, "/symbol-192.png",
          "/symbol-512.png", "/symbol-maske-512.png", "/symbol-apple.png")
ROBOTS = "User-agent: *\nDisallow: /\n"
# Texte auf Deutsch (Sprache der Instanz-Vorgabe), ohne Adresse der Instanz.
MANIFEST_INHALT = {
    "id": "/", "name": "Eingang", "short_name": "Eingang", "lang": "de", "display": "standalone", "start_url": "/", "scope": "/",
    "background_color": "#F2F4F0", "theme_color": FARBE,
    # Das maskierbare Symbol ist eine eigene, randlose Datei: Das Motiv liegt im sicheren Bereich (Kreis, 80 % der Breite).
    "icons": [{"src": f"/symbol-{g}.png", "sizes": f"{g}x{g}", "type": "image/png", "purpose": "any"} for g in (192, 512)]
             + [{"src": "/symbol-maske-512.png", "sizes": "512x512", "type": "image/png", "purpose": "maskable"}],
}
# Ohne Sitzung erreichbar, nur GET.
OFFEN = (*DATEIEN, MANIFEST, WORKER, TEXTE)


def _ausliefern(inhalt: str | bytes, art: str) -> web.Response:
    if isinstance(inhalt, bytes):
        antwort = web.Response(body=inhalt, content_type=art)
    else:
        antwort = web.Response(text=inhalt, content_type=art, charset="utf-8")
    antwort.headers["Content-Security-Policy"] = RICHTLINIE
    return antwort


def _handler(inhalt: str | bytes, art: str, koepfe: dict | None = None):
    async def handler(anfrage: web.Request) -> web.Response:
        antwort = _ausliefern(inhalt, art)
        antwort.headers.update(koepfe or {})
        return antwort
    return handler


def _lesen(name: str | None) -> str | bytes:
    if name is None:
        return ROBOTS
    if name.endswith(".png"):
        return (ORDNER / name).read_bytes()
    return (ORDNER / name).read_text(encoding="utf-8")


def version_berechnen(inhalte: dict[str, str | bytes]) -> str:
    """SHA-256 über Pfad und Inhalt aller Dateien der Hülle und den Worker selbst, die ersten 12 Hexzeichen."""
    pruef = hashlib.sha256()
    for pfad in sorted(inhalte):
        inhalt = inhalte[pfad]
        daten = inhalt if isinstance(inhalt, bytes) else inhalt.encode("utf-8")
        pruef.update(pfad.encode("utf-8") + b"\0" + len(daten).to_bytes(8, "big") + daten)
    return pruef.hexdigest()[:12]


def huellenstand() -> str:
    """Prüfwert der Hülle ohne die Notizen selbst: `aenderungen.HUELLENSTAND` muss ihn nennen (Test, #441)."""
    inhalte = {p: _lesen(DATEIEN[p][0]) for p in HUELLE if p in DATEIEN and p != AENDERUNGEN}
    manifest = json.dumps(MANIFEST_INHALT, ensure_ascii=False)
    return version_berechnen({**inhalte, MANIFEST: manifest, WORKER: (ORDNER / "sw.js").read_text(encoding="utf-8")})


async def web_texte(anfrage: web.Request) -> web.Response:
    """Alle Texte der Seiten (`web.*`, dazu die Störungsgründe) in der Sprache der Anfrage; Platzhalter bleiben stehen."""
    sprache = texte.sprache_aus_kopf(anfrage.headers.get("Accept-Language"))
    katalog = texte.KATALOGE[sprache]
    antwort = web.json_response({k: v for k, v in katalog.items() if k.startswith(("web.", "stoerung."))})
    antwort.headers["Content-Security-Policy"] = RICHTLINIE
    antwort.headers["Content-Language"] = sprache
    return antwort


def einhaengen(app: web.Application, erwartung) -> None:
    """Liest die Hülle beim Start, berechnet ihre Version und hängt alle offenen Wege ein."""
    inhalte = {pfad: _lesen(name) for pfad, (name, _) in DATEIEN.items()}
    inhalte[AENDERUNGEN] = aenderungen.als_json()
    manifest = json.dumps(MANIFEST_INHALT, ensure_ascii=False)
    worker = (ORDNER / "sw.js").read_text(encoding="utf-8")
    version = version_berechnen({**{p: inhalte[p] for p in HUELLE if p in inhalte}, MANIFEST: manifest, WORKER: worker})
    inhalte["/"] = inhalte["/"].replace(PLATZHALTER, version)
    worker = worker.replace(PLATZHALTER, version).replace("__HUELLE__", json.dumps(list(HUELLE)))
    for pfad, (_, art) in DATEIEN.items():
        app.router.add_get(pfad, _handler(inhalte[pfad], art), expect_handler=erwartung)
    app.router.add_get(MANIFEST, _handler(manifest, "application/manifest+json"), expect_handler=erwartung)
    # Der Browser fragt `sw.js` an seinem HTTP-Cache vorbei nach; gleiche Bytes heißen: kein Update.
    app.router.add_get(WORKER, _handler(worker, "text/javascript", {"Cache-Control": "no-cache", "Service-Worker-Allowed": "/"}),
                       expect_handler=erwartung)
    app.router.add_get(TEXTE, web_texte, expect_handler=erwartung)
