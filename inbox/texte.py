"""Zugriff auf den Textkatalog je Sprache. Sichtbare Texte stehen nur in texte_de.py und texte_en.py."""
from __future__ import annotations

from . import texte_de, texte_en

KATALOGE = {"de": texte_de.TEXTE, "en": texte_en.TEXTE}
VORGABE = "de"


def text(sprache: str, schluessel: str, /, **angaben) -> str:
    """Text in der gewünschten Sprache; unbekannte Sprache fällt auf Deutsch zurück. Ohne Angaben bleibt die Vorlage
    mit ihren Platzhaltern stehen (wie in `/api/texte`)."""
    katalog = KATALOGE.get(sprache, KATALOGE[VORGABE])
    return katalog[schluessel].format(**angaben) if angaben else katalog[schluessel]


def sprache_aus_kopf(kopf: str | None) -> str:
    """Erste bekannte Sprache aus einem Accept-Language-Kopf."""
    for teil in (kopf or "").split(","):
        kurz = teil.split(";")[0].strip().lower()[:2]
        if kurz in KATALOGE:
            return kurz
    return VORGABE
