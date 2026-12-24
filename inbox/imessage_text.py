"""Text aus dem verpackten Feld `attributedBody` einer iMessage (typedstream). Reine Funktion ohne Abhängigkeiten.

Sie wird auf dem Server (Annahme, Paket 10a) und im Programm auf dem iMac (Paket 10c) benutzt. Nach dem Wort
`NSString` folgt das Zeichen „+“, dann die Länge in einem Byte; ist es 0x81, folgen 2 Bytes, bei 0x82 4 Bytes, jeweils
little-endian. Danach steht der Text in UTF-8. Lässt sich nichts lesen, ist das Ergebnis leer, nie ein Fehler.
"""
from __future__ import annotations

import base64
import binascii

_WORT = b"NSString"
_ABSTAND = 16  # so weit nach dem Wort darf das „+“ höchstens stehen
_LAENGEN = {0x81: 2, 0x82: 4}  # Kennbyte -> Zahl der folgenden Längenbytes


def _bytes(wert) -> bytes:
    if isinstance(wert, (bytes, bytearray)):
        return bytes(wert)
    if isinstance(wert, str):
        try:
            return base64.b64decode(wert, validate=True)
        except (binascii.Error, ValueError):
            return b""
    return b""


def text_aus_attributed_body(wert) -> str:
    """Liest den Text aus `attributedBody` (base64-Text oder rohe Bytes); leer, wenn nichts zu lesen ist."""
    daten = _bytes(wert)
    stelle = daten.find(_WORT)
    if stelle < 0:
        return ""
    plus = daten.find(b"+", stelle + len(_WORT), stelle + len(_WORT) + _ABSTAND)
    if plus < 0 or plus + 1 >= len(daten):
        return ""
    kenn, anfang = daten[plus + 1], plus + 2
    if kenn in _LAENGEN:
        roh = daten[anfang:anfang + _LAENGEN[kenn]]
        if len(roh) != _LAENGEN[kenn]:
            return ""
        laenge, anfang = int.from_bytes(roh, "little"), anfang + _LAENGEN[kenn]
    elif kenn < 0x80:
        laenge = kenn
    else:
        return ""
    if anfang + laenge > len(daten):
        return ""  # abgeschnitten
    try:
        return daten[anfang:anfang + laenge].decode("utf-8")
    except UnicodeDecodeError:
        return ""
