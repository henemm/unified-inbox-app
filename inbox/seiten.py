"""Auslieferung der Web-App: die Hülle (Seite, Skript, Gestaltung), `robots.txt` und die Texte der Seiten.

Die Hülle enthält keine Daten der Instanz und lässt sich deshalb ohne Sitzung öffnen; was dahinter liegt, holt sie
erst nach der Anmeldung über die Schnittstelle. Jede ausgelieferte Datei trägt eine strenge Inhaltsrichtlinie: nur
eigene Skripte, Stile und Verbindungen, kein Inline-Code, keine fremden Adressen.
"""
from __future__ import annotations

from pathlib import Path

from aiohttp import web

from . import texte

ORDNER = Path(__file__).parent / "oberflaeche"
RICHTLINIE = ("default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self'; connect-src 'self'; "
              "base-uri 'none'; form-action 'none'; frame-ancestors 'none'")
TEXTE = "/api/texte"
# Pfad → (Datei im Ordner `oberflaeche` oder None, Inhaltstyp)
DATEIEN = {"/": ("index.html", "text/html"), "/app.js": ("app.js", "text/javascript"),
           "/app.css": ("app.css", "text/css"), "/hinweise.js": ("hinweise.js", "text/javascript"), "/robots.txt": (None, "text/plain")}
ROBOTS = "User-agent: *\nDisallow: /\n"
# Ohne Sitzung erreichbar, nur GET.
OFFEN = (*DATEIEN, TEXTE)


def _ausliefern(inhalt: str, art: str) -> web.Response:
    antwort = web.Response(text=inhalt, content_type=art, charset="utf-8")
    antwort.headers["Content-Security-Policy"] = RICHTLINIE
    return antwort


def _datei(name: str | None, art: str):
    inhalt = (ORDNER / name).read_text(encoding="utf-8") if name else ROBOTS

    async def handler(anfrage: web.Request) -> web.Response:
        return _ausliefern(inhalt, art)
    return handler


async def web_texte(anfrage: web.Request) -> web.Response:
    """Alle Texte der Seiten (`web.*`) in der Sprache der Anfrage; Platzhalter bleiben stehen."""
    sprache = texte.sprache_aus_kopf(anfrage.headers.get("Accept-Language"))
    katalog = texte.KATALOGE[sprache]
    antwort = web.json_response({k: v for k, v in katalog.items() if k.startswith("web.")})
    antwort.headers["Content-Security-Policy"] = RICHTLINIE
    antwort.headers["Content-Language"] = sprache
    return antwort


def einhaengen(app: web.Application, erwartung) -> None:
    for pfad, (name, art) in DATEIEN.items():
        app.router.add_get(pfad, _datei(name, art), expect_handler=erwartung)
    app.router.add_get(TEXTE, web_texte, expect_handler=erwartung)
