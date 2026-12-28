"""Lange lesende Abrufe in einem eigenen Thread auf einer eigenen Lesekopie der Datenbank (#490), wie der Vorrat seit #414.

Der Dienst bearbeitet seine Anfragen in einer Schleife; was dort am Stück rechnet, hält alle anderen Anfragen an. Die Lesekopie
ist eine zweite Verbindung auf dieselbe Datei, die nichts schreiben kann (`PRAGMA query_only`): Sie sieht alles, was der Dienst
schon geschrieben hat, und eine Handlung kann darüber nie laufen (die gehören an eine Stelle, den Speicher des Dienstes). Ohne
Lesekopie (Datenbank im Arbeitsspeicher, in Tests) wird wie früher gleich gerechnet.
"""
from __future__ import annotations

import asyncio
from concurrent.futures import ThreadPoolExecutor
from typing import Callable, TypeVar

from .speicher import Speicher

T = TypeVar("T")


class Lesefaden:
    def __init__(self, speicher: Speicher):
        self.speicher = speicher
        self.pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="lesen")
        self.leser: Speicher | None = None

    def _im_faden(self, aufruf: Callable[[Speicher], T]) -> T:
        if self.leser is None:
            self.leser = self.speicher.lesekopie()
            self.leser.db.execute("PRAGMA query_only = ON")
        return aufruf(self.leser)

    async def lesen(self, aufruf: Callable[[Speicher], T]) -> T:
        """`aufruf(speicher)` auf der Lesekopie im eigenen Thread; Fehler kommen wie beim direkten Aufruf an."""
        if not self.speicher.lesekopie_moeglich():
            return aufruf(self.speicher)
        return await asyncio.get_running_loop().run_in_executor(self.pool, self._im_faden, aufruf)

    async def schliessen(self) -> None:
        if self.leser is not None:
            await asyncio.get_running_loop().run_in_executor(self.pool, self.leser.schliessen)
        self.pool.shutdown(wait=True)
