"""Langsame Abrufe dauerhaft messen (#461, Teil von #450): Der Dienst vermerkt im Protokoll jeden Abruf über `ABRUF_GRENZE` und
jede Blockade der Anfrage-Schleife über `BLOCK_GRENZE`. Vermerkt werden nur Art, Weg (das Muster mit {id}, nie die Adresse mit
Angaben) und Dauer, nie Inhalte. Die Überwachung des Servers warnt, wenn solche Zeilen in der letzten Stunde auftreten
(`docs/betrieb.md`).
"""
from __future__ import annotations

import asyncio
import logging
import time

from aiohttp import web

ABRUF_GRENZE = 1.0  # Sekunden: ein Abruf, der länger braucht, steht im Protokoll
BLOCK_GRENZE = 0.2  # Sekunden: so lange darf die Anfrage-Schleife höchstens stehen, ohne dass es im Protokoll steht
LANG_ERWARTET = frozenset({"/api/vorgaenge/{id}/frage"})  # Wege, die von Haus aus auf einen Lauf von Claude warten (#425): sie zählen nicht als langsam
TAKT = 0.05  # so oft wacht der Wächter der Schleife auf

_LOG = logging.getLogger("inbox.langsam")


def _weg(anfrage: web.Request) -> str:
    """Das Muster des Wegs (etwa /api/unterhaltungen/{id}), nie die Adresse selbst: Sie könnte Suchwörter oder Namen enthalten."""
    ressource = anfrage.match_info.route.resource
    return ressource.canonical if ressource is not None else "(unbekannter Weg)"


@web.middleware
async def dauer(anfrage: web.Request, handler):
    """Misst jeden Abruf; was länger als `ABRUF_GRENZE` braucht, kommt mit Art, Weg und Dauer ins Protokoll."""
    vorher = time.perf_counter()
    try:
        return await handler(anfrage)
    finally:
        sekunden = time.perf_counter() - vorher
        if sekunden > ABRUF_GRENZE and _weg(anfrage) not in LANG_ERWARTET:
            _LOG.warning("Langsamer Abruf: %s %s %d ms", anfrage.method, _weg(anfrage), sekunden * 1000)


async def waechter() -> None:
    """Wacht alle `TAKT` Sekunden auf; kommt er mehr als `BLOCK_GRENZE` zu spät dran, stand die Anfrage-Schleife so lange, und
    das kommt mit der Dauer ins Protokoll. Läuft, bis der Dienst endet."""
    while True:
        vorher = time.perf_counter()
        await asyncio.sleep(TAKT)
        verspaetung = time.perf_counter() - vorher - TAKT
        if verspaetung > BLOCK_GRENZE:
            _LOG.warning("Schleife blockiert: %d ms", verspaetung * 1000)
