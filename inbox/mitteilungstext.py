"""Was in einer Mitteilung steht (#732): Name und Inhalt je Anlass, nach festen Regeln und ohne Modell.

Ergebnis sind die Angaben der Nutzlast (titel, gruppe, text, anhang, nr, …). Feste Wörter (Kanal, „Bild“, „Wichtig“)
setzt der Service Worker in der Sprache des Geräts ein. Alles hier ist Inhalt von Nachrichten: nur Daten, nie ins
Protokoll, und nur verschlüsselt hinaus (inbox/mitteilungen.py). Gekürzt wird nach Zeichen, nie mitten in einem Emoji;
so passt jede Nutzlast mit Abstand in einen Datensatz (4096 Byte).
"""
from __future__ import annotations

import re
import unicodedata

from . import kurz
from .regeln import Fehler
from .stil import ohne_zitat

NAME_HOECHSTENS = 80  # Zeichen für Name, Gruppe, Titel und Ort
TEXT_HOECHSTENS = 300  # Zeichen für den Inhalt; mehr zeigt kein Sperrbildschirm
# Ab hier beginnt die Signatur: der Trenner „-- “, eine Grußformel allein in ihrer Zeile oder der Gruß des Geräts.
_SIGNATUR = re.compile(r"^\s*(--|__+|((mit\s+)?((viele[n]?|beste[n]?|liebe|freundliche[n]?|herzliche[n]?)\s+)?gr(ü|ue)(ß|ss)(e|en)?|vg|lg|mfg|"
                       r"(best|kind)(\s+regards)?|regards|cheers)\s*[,!.]?|(gesendet von|sent from) .*)\s*$", re.IGNORECASE)


def kuerzen(text, hoechstens: int = TEXT_HOECHSTENS) -> str:
    """Eine Zeile von höchstens `hoechstens` Zeichen, an der Wortgrenze gekürzt, mit „…“."""
    text = " ".join(str(text or "").split())
    if len(text) <= hoechstens:
        return text
    ende = hoechstens - 1
    wort = text.rfind(" ", ende // 2, ende + 1)
    if wort > 0:
        ende = wort
    else:  # ein Wort ohne Ende: nie zwischen Zeichen und Zusatz (Akzent, Hautfarbe, Verbinder) trennen
        while ende and (unicodedata.category(text[ende])[0] == "M" or text[ende] in "\u200d\ufe0f" or text[ende - 1] == "\u200d"
                        or "\U0001F3FB" <= text[ende] <= "\U0001F3FF" or "\U0001F1E6" <= text[ende] <= "\U0001F1FF"):
            ende -= 1
    return text[:ende].rstrip(" ,;:–-") + "…"


def _eigene_zeilen(text: str) -> str:
    """Die Zeilen einer Mail ohne Zitat und Signatur. Ein Gruß in der ersten Zeile ist der Inhalt, keine Signatur."""
    zeilen = []
    for zeile in ohne_zitat(text):
        if _SIGNATUR.match(zeile) and any(z.strip() for z in zeilen):
            break
        zeilen.append(zeile)
    return "\n".join(zeilen)


def _anhang(anhaenge: list[dict]) -> str:
    art = str(anhaenge[0].get("art") or "").lower()
    return "bild" if art.startswith("image/") else "sprache" if art.startswith("audio/") else "video" if art.startswith("video/") else "datei"


def inhalt(nachricht: dict, mail: bool) -> dict:
    """{text} einer Nachricht; ohne Text {anhang}: was es ist. Bei Mail steht der Betreff vorn."""
    text = nachricht["text"]
    if mail:
        text = _eigene_zeilen(text)
        betreff = " ".join(nachricht["betreff"].split())
        if betreff:
            text = f"{betreff} – {text}" if text.strip() else betreff
    ergebnis = {"text": kuerzen(text)} if text.strip() else {}
    if not ergebnis and nachricht["anhaenge"]:
        ergebnis = {"anhang": _anhang(nachricht["anhaenge"])}
    return ergebnis


def _name(von: dict | None) -> str:
    if not von:
        return ""
    return kuerzen((von["person"] or {}).get("name") or von["name"] or von["wert"], NAME_HOECHSTENS)


def nachricht(speicher, nummern: list[int], wichtig: bool = False) -> dict:
    """Die Angaben zu den neuen Nachrichten `nummern` einer Unterhaltung: Absender und Inhalt der jüngsten, bei Gruppen
    die Gruppe. Bei einer wichtigen sagt die Einschätzung von Claude, worum es geht und was zu tun ist, wo es sie gibt."""
    n = speicher.mitteilung_nachricht(nummern[-1])
    angaben = {"nr": n["unterhaltung"], "kanal": n["kanal"], "titel": _name(n["von"]), **inhalt(n, n["kanal"] == "mail")}
    if n["gruppe"]:
        angaben["gruppe"] = kuerzen(n["gruppe"], NAME_HOECHSTENS)
    if len(nummern) > 1:
        angaben["zahl"] = len(nummern)
    lang = len(angaben.get("text", "")) > kurz.SCHWELLE
    bewertung = speicher.bewertung(n["unterhaltung"]) if wichtig or lang else None
    if bewertung and bewertung["bis_nachricht"] >= nummern[-1]:
        schritt = (bewertung["antwort"] or {}).get("naechster_schritt") or "" if wichtig else ""
        angaben["text"] = kuerzen(" → ".join(t for t in (bewertung["kurzfassung"], schritt) if t))
        angaben.pop("anhang", None)
    elif lang and (zusammen := speicher.kurz_lesen(nummern[-1])):
        angaben["text"] = kuerzen(zusammen)
    return angaben


def wartet_auf_kurzfassung(speicher, nummern: list[int]) -> bool:
    """Ob die jüngste Nachricht lang ist, Claude sie sehen darf und noch nichts Kurzes da ist; dann ist es gewünscht."""
    nummer = nummern[-1]
    n = speicher.mitteilung_nachricht(nummer)
    if len(inhalt(n, n["kanal"] == "mail").get("text", "")) <= kurz.SCHWELLE or speicher.kurz_lesen(nummer) is not None:
        return False
    bewertung = speicher.bewertung(n["unterhaltung"])
    if bewertung and bewertung["bis_nachricht"] >= nummer:
        return False
    try:
        speicher.nachricht(nummer, fuer_claude=True)
    except Fehler:
        return False  # „Nicht für Claude“: nur Name und Textanfang
    speicher.kurz_wuenschen(nummer)
    return True


def vorgang(speicher, nummer: int) -> dict:
    """Titel des Vorgangs und der nächste Schritt: der erste offene Punkt, sonst „Stand heute“."""
    angaben = {"nr": nummer, "titel": kuerzen(speicher.vorgang(nummer)["name"], NAME_HOECHSTENS)}
    offen = [p["text"] for p in speicher.vorgang_punkte(nummer) if p["art"] == "offen"]
    if not offen:
        try:
            offen = [speicher.akte("vorgang", nummer)["text"]]
        except Fehler:
            offen = []  # es gibt noch keine Akte
    if offen and offen[0]:
        angaben["text"] = kuerzen(offen[0])
    return angaben


def termin(t: dict) -> dict:
    angaben = {"nr": t["id"], "beginn": t["beginn"], "titel": kuerzen(t["titel"], NAME_HOECHSTENS)}
    if t["ort"].strip():
        angaben["ort"] = kuerzen(t["ort"], NAME_HOECHSTENS)
    return angaben


def ueberblick(speicher) -> dict:
    """Die ersten Punkte des neuesten Überblicks."""
    u = speicher.ueberblick()
    punkte = [a["text"] for abschnitt in (u["abschnitte"] if u else []) for a in abschnitt["aussagen"]]
    return {"text": kuerzen(" · ".join(punkte[:3]))} if punkte else {}


def quelle(speicher, konto: str) -> dict:
    if konto == "eingang":  # keine Quelle mit Namen: die Einschätzung durch Claude steht aus
        return {"quelle": "eingang"}
    return {"text": kuerzen(speicher.konto(int(konto))["bezeichnung"], NAME_HOECHSTENS)}
