"""Fahrtenschreiber der Web-App (#444, Vorbild: Kotoba `trace.js` und `/api/device-log`, kotoba_line#299).

Hängt die Web-App beim Betreiber, bleibt sonst keine Spur (#435 musste aus den Protokollen des Webservers erschlossen werden).
Darum schreibt die Seite auf dem Gerät mit, was sie tut, und schickt es beim nächsten Kontakt hierher. Es gehört **nur Technik**
hinein, nie Inhalte (docs/sicherheit.md): Pfad ohne Suchteil und ohne Kennungen, Status, Dauer, Art des Fehlers (Stelle und eingebauter Name, nie sein Text), Wechsel „ohne
Netz“/„wieder da“, Version. Die Seite hält das ein; der Dienst prüft es hier noch einmal und lässt nur durch, was in der Zulassung
unten steht. Alles andere, auch ein unbekanntes Feld, fällt weg.

Der Dienst hält die Zeilen 7 Tage (`TAGE`). Lesen: `python -m inbox geraeteprotokoll`."""
import re

TAGE = 7  # so lange bleiben die Zeilen auf dem Dienst
JE_SENDUNG = 500  # so viele Zeilen nimmt der Dienst auf einmal an
HOECHSTENS = 20_000  # so viele Zeilen hält der Dienst insgesamt; die ältesten fallen zuerst weg

_GERAET = re.compile(r"[a-z0-9-]{8,64}")
_VERSION = re.compile(r"[a-z0-9]{1,32}")
_STELLE = re.compile(r"[A-Za-z0-9._-]{1,60}:[0-9]{1,6}")
_SEGMENT = re.compile(r"[a-z][a-z_-]{0,40}")
ERGEBNISSE = ("zeit", "abbruch", "netz")  # statt eines Status: Zeitlimit, vom Programm abgebrochen, sonst kein Netz
_ZEIT_VON, _ZEIT_BIS = 1_700_000_000_000, 4_100_000_000_000  # Millisekunden, grob 2023 bis 2099


def pfad_ohne_inhalt(pfad) -> str | None:
    """Der Pfad einer Anfrage ohne Suchteil und ohne Kennungen: `/api/unterhaltungen/42/verlauf?q=x` wird zu
    `/api/unterhaltungen/:id/verlauf`. Ein Pfadteil bleibt nur, wenn er ein reines Wort ist (kleine Buchstaben, `_`, `-`); jeder
    andere, mit Ziffern oder Großbuchstaben, ist eine Kennung oder ein Name. Was kein Pfad ist, wird zu `?`."""
    if not isinstance(pfad, str):
        return "?"
    teile = pfad.split("?", 1)[0].split("#", 1)[0].split("/")
    if len(pfad) > 300 or teile[0] != "" or len(teile) > 12:
        return "?"
    return "/".join([""] + [t if t == "" or _SEGMENT.fullmatch(t) else ":id" for t in teile[1:]]) or "/"


def _ganz(wert, bis=10_000_000):
    return wert if isinstance(wert, int) and not isinstance(wert, bool) and 0 <= wert <= bis else None


def _wahr(wert):
    return wert if isinstance(wert, bool) else None


def _ergebnis(wert):
    if wert in ERGEBNISSE:
        return wert
    return wert if isinstance(wert, int) and not isinstance(wert, bool) and 100 <= wert <= 599 else None


def _stelle(wert):
    return wert if isinstance(wert, str) and _STELLE.fullmatch(wert) else None


def _version(wert):
    return wert if isinstance(wert, str) and _VERSION.fullmatch(wert) else None


# Art eines JavaScript-Fehlers (#482): nur die eingebauten Namen, nie sein Text.
FEHLERARTEN = ("Error", "TypeError", "RangeError", "ReferenceError", "SyntaxError", "EvalError", "URIError", "DOMException", "AggregateError")


def _fehlerart(wert):
    return wert if wert in FEHLERARTEN else None


def _methode(wert):
    return wert if wert in ("GET", "POST") else None


def _wechsel(wert):
    return wert if wert in ("weg", "da") else None


# Zulassung: je Art der Zeile die Felder, die sie tragen darf, und was jedes prüft (`None` heißt: abgelehnt). Alles andere fällt weg.
_ZULASSUNG = {
    "start": {"v": _version, "online": _wahr, "standalone": _wahr, "sw": _wahr},
    "req": {"p": pfad_ohne_inhalt, "m": _methode, "ms": _ganz, "r": _ergebnis},
    "haengt": {"p": pfad_ohne_inhalt, "m": _methode, "ms": _ganz, "online": _wahr},
    "netz": {"z": _wechsel},
    "online": {}, "offline": {}, "pageshow": {},
    "shown": {"online": _wahr}, "hidden": {"online": _wahr},
    "fehler": {"at": _stelle, "n": _fehlerart},
    "zusage": {"at": _stelle, "n": _fehlerart},  # unbehandelte abgelehnte Zusage (unhandledrejection)
}


def bereinigen(geraet, zeilen) -> tuple[str, list[dict]] | None:
    """Prüft eine Sendung der Seite und gibt sie in der zugelassenen Form zurück (Gerät, Zeilen); ungültig ist `None`.
    Eine Zeile ist `{s: Nummer, t: Zeit in ms, k: Art, d: Felder}`. Unbekannte Arten, falsche Formen und alle Felder außerhalb der
    Zulassung fallen weg, eine einzelne schlechte Zeile verwirft nicht die übrigen."""
    if not isinstance(geraet, str) or not _GERAET.fullmatch(geraet) or not isinstance(zeilen, list) or len(zeilen) > JE_SENDUNG:
        return None
    rein = []
    for z in zeilen:
        if not isinstance(z, dict) or not isinstance(z.get("k"), str):
            continue
        erlaubt = _ZULASSUNG.get(z["k"])
        nummer, zeit = _ganz(z.get("s"), 10**15), z.get("t")
        if erlaubt is None or not nummer or not isinstance(zeit, int) or isinstance(zeit, bool) or not _ZEIT_VON <= zeit <= _ZEIT_BIS:
            continue
        daten = z.get("d") if isinstance(z.get("d"), dict) else {}
        felder = {}
        for feld, pruefen in erlaubt.items():
            wert = pruefen(daten[feld]) if feld in daten else None
            if wert is not None:
                felder[feld] = wert
        rein.append({"s": nummer, "t": zeit, "k": z["k"], "d": felder})
    return geraet, rein
