"""Überträgt die Zugänge gewählter Quellen aus der Zugangsdatei in die Einstellungen der Instanz (#107). Kein Wert erscheint
in der Ausgabe.

Am Server als root, im Ordner der Software (Ablauf je Stufe in docs/betrieb.md):
    python betrieb/zugaenge_uebernehmen.py <Zugangsdatei> <Einstellungen> --postfach kurz ... --kalender kurz ... [--linkedin]

Übertragen werden je Postfach nur die Angaben zum Lesen (nie SMTP), je Kalender die Angaben aus
`einstellungen.KALENDER_ANGABEN`, von LinkedIn nur der Schlüssel; der Kurzname kommt in die Liste dazu. Vorhandene
Angaben derselben Quelle werden ersetzt, alle übrigen Zeilen bleiben, wie sie sind. `alt=neu` statt `kurz` überträgt die
Quelle unter einem anderen Kurznamen: Ein Kurzname gilt für alle Kanäle nur einmal, sonst startet der Dienst nicht (#172).
Geschrieben wird erst, wenn sich die neue Fassung laden lässt und die gewählten Quellen enthält: dann liegt die alte
Fassung als `<Einstellungen>.vorher-<Zeit>` daneben (Rechte 600), und die Datei wird in einem Schritt ersetzt (Rechte 600,
Besitzer wie vorher).
"""
from __future__ import annotations

import argparse
import os
import sys
import tempfile
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from inbox import einstellungen  # noqa: E402

LESE_ANGABEN = ("HOST", "PORT", "BENUTZER", "PASSWORT", "ADRESSEN", "BEZEICHNUNG", "GESENDET")
LINKEDIN = "INBOX_LINKEDIN_TOKEN"
VERGEBEN = {"linkedin", "imessage"}  # so heißen die Konten dieser Kanäle


def werte(text: str) -> dict[str, str]:
    """Zeilen NAME=wert, der Wert wörtlich (wie betrieb/einstellungen.beispiel es verlangt)."""
    zeilen = (z.rstrip("\r") for z in text.split("\n") if z.strip() and not z.lstrip().startswith("#"))
    return dict(z.split("=", 1) for z in zeilen if "=" in z)


def _kurznamen(werte_: dict, liste: str) -> list[str]:
    return [k.strip() for k in werte_.get(liste, "").split(",") if k.strip()]


def _teil(kurz: str) -> str:
    return kurz.upper().replace("-", "_") + "_"


def _paar(angabe: str) -> tuple[str, str]:
    """`alt=neu` oder `kurz`: der Kurzname in der Zugangsdatei und der in den Einstellungen."""
    alt, _, neu = angabe.partition("=")
    return alt, neu or alt


def quellen(zugaenge: dict, postfaecher, kalender, linkedin: bool) -> tuple[dict, list[str]]:
    """Neue Werte je Name (None: die Angabe entfällt) und die Zeilen der Ausgabe. KeyError nennt eine fehlende Quelle."""
    neu, bericht = {}, []
    for art, liste, vorsatz, angaben, namen in (
            ("Postfach", "INBOX_POSTFAECHER", einstellungen.POSTFACH_VORSATZ, LESE_ANGABEN, postfaecher),
            ("Kalender", "INBOX_KALENDER", einstellungen.KALENDER_VORSATZ, einstellungen.KALENDER_ANGABEN, kalender)):
        for alt, kurz in map(_paar, namen):
            if alt not in _kurznamen(zugaenge, liste):
                raise KeyError(f"{art} {alt}")
            teil = {vorsatz + _teil(kurz) + a: zugaenge.get(vorsatz + _teil(alt) + a) for a in angaben}
            neu |= teil
            bericht.append(f"{art} {kurz}: {sum(w is not None for w in teil.values())} Angaben")
    if linkedin:
        kurz = (_kurznamen(zugaenge, "INBOX_LINKEDIN") or [""])[0]
        neu[LINKEDIN] = zugaenge.get("INBOX_LINKEDIN_" + _teil(kurz) + "TOKEN") if kurz else None
        if neu[LINKEDIN] is None:
            raise KeyError("LinkedIn")
        bericht.append("LinkedIn: 1 Angabe")
    return neu, bericht


def fassung(alt: str, neu: dict, listen: dict[str, list[str]]) -> str:
    """Die neue Fassung: Zeilen der Quellen an ihrer Stelle ersetzt (oder angehängt), Kurznamen ohne Doppel dazu."""
    neu = dict(neu)
    for liste, namen in listen.items():
        if namen:
            neu[liste] = ",".join(dict.fromkeys(_kurznamen(werte(alt), liste) + list(namen)))
    zeilen, gesehen = [], set()
    for zeile in alt.splitlines(keepends=True):
        name = zeile.split("=", 1)[0] if "=" in zeile and not zeile.lstrip().startswith("#") else None
        if name not in neu:
            zeilen.append(zeile)
            continue
        if name not in gesehen and neu[name] is not None:
            zeilen.append(f"{name}={neu[name]}\n")
        gesehen.add(name)
    dazu = [f"{n}={w}\n" for n, w in neu.items() if n not in gesehen and w is not None]
    if dazu and zeilen and not zeilen[-1].endswith("\n"):
        zeilen[-1] += "\n"
    return "".join(zeilen + dazu)


def pruefen(text: str, postfaecher, kalender, linkedin: bool) -> str:
    """Leer, wenn sich die Fassung laden lässt und die gewählten Quellen enthält; sonst die Art des Fehlers, nie ein Wert."""
    try:
        geladen = einstellungen.laden(werte(text))
    except Exception as f:  # noqa: BLE001
        angaben = getattr(f, "angaben", {})
        return " ".join([getattr(f, "code", "ungültig"), *[str(angaben[k]) for k in ("postfach", "kalender") if k in angaben]])
    namen = [q.kurzname for q in (*geladen.postfaecher, *geladen.kalender)]
    if doppelt := sorted({n for n in namen if n in VERGEBEN or namen.count(n) > 1}):
        return "Kurzname doppelt: " + ", ".join(doppelt)
    fehlt = (set(postfaecher) - {p.kurzname for p in geladen.postfaecher}) | (set(kalender) - {k.kurzname for k in geladen.kalender})
    return "unvollständig" if fehlt or (linkedin and not geladen.linkedin_token) else ""


def schreiben(datei: Path, alt: bytes, text: str) -> None:
    """Sichert die alte Fassung daneben und ersetzt die Datei in einem Schritt, mit Rechten 600 und demselben Besitzer."""
    info = datei.stat()
    sicherung = datei.with_name(f"{datei.name}.vorher-{datetime.now():%Y%m%d-%H%M%S-%f}")
    with os.fdopen(os.open(sicherung, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as f:
        f.write(alt)
    nummer, neu = tempfile.mkstemp(dir=datei.parent, prefix=f".{datei.name}.")  # entsteht mit Rechten 600
    try:
        with os.fdopen(nummer, "w", encoding="utf-8") as f:
            f.write(text)
            if (os.fstat(nummer).st_uid, os.fstat(nummer).st_gid) != (info.st_uid, info.st_gid):
                os.fchown(nummer, info.st_uid, info.st_gid)
        os.replace(neu, datei)
    except BaseException:
        Path(neu).unlink(missing_ok=True)
        raise


def uebernehmen(zugangsdatei, datei, postfaecher=(), kalender=(), linkedin: bool = False) -> tuple[int, list[str]]:
    """Überträgt die gewählten Quellen. Antwort: (Ende, Zeilen der Ausgabe)."""
    if not (postfaecher or kalender or linkedin):
        return 1, ["Keine Quelle gewählt; nichts geschrieben"]
    try:
        neu, bericht = quellen(werte(Path(zugangsdatei).read_text("utf-8")), postfaecher, kalender, linkedin)
    except KeyError as f:
        return 1, [f"Fehlt in der Zugangsdatei: {f.args[0]}; nichts geschrieben"]
    postfaecher, kalender = ([_paar(n)[1] for n in namen] for namen in (postfaecher, kalender))
    datei = Path(datei)
    alt = datei.read_bytes()
    text = fassung(alt.decode("utf-8"), neu, {"INBOX_POSTFAECHER": postfaecher, "INBOX_KALENDER": kalender})
    grund = pruefen(text, postfaecher, kalender, linkedin)
    if grund:
        return 1, [f"Die neue Fassung lässt sich nicht laden ({grund}); nichts geschrieben"]
    schreiben(datei, alt, text)
    return 0, bericht


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description="Zugänge gewählter Quellen in die Einstellungen der Instanz übertragen.")
    p.add_argument("zugaenge", type=Path)
    p.add_argument("einstellungen", type=Path)
    p.add_argument("--postfach", action="extend", nargs="+", default=[])
    p.add_argument("--kalender", action="extend", nargs="+", default=[])
    p.add_argument("--linkedin", action="store_true")
    a = p.parse_args(argv)
    ende, zeilen = uebernehmen(a.zugaenge, a.einstellungen, a.postfach, a.kalender, a.linkedin)
    print(*zeilen, sep="\n")
    return ende


if __name__ == "__main__":
    sys.exit(main())
