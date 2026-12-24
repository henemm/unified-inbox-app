"""Probe zu #107: Gelesen-Zustand der Postfächer festhalten und vergleichen. Ausgabe sind nur Zahlen, nie Inhalte oder Namen.

Aufruf im Ordner des Repos; die Zugänge kommen aus der Umgebung wie beim Dienst (am Server über
`systemd-run -p EnvironmentFile=…`, siehe docs/betrieb.md):
    python docs/context/proben/gelesen.py stand <Datei> [--name kurzname ...]
    python docs/context/proben/gelesen.py vergleich <vorher> <nachher>

Am Postfach nur LOGIN, LIST, EXAMINE, `UID FETCH 1:* (UID FLAGS)` und LOGOUT: kein SELECT, kein STORE, kein Inhalt,
kein Kopf. Nicht wählbare Ordner bleiben zu, leere werden ohne FETCH gezählt. Die Stand-Datei (Rechte 600) nennt je
Postfach den Kurznamen, je Ordner Gültigkeits-Kennung, nächste Nummer und Zahl, Namen und Kennzeichen nur als Prüfsumme.
`vergleich` urteilt `GLEICH` (Ende 0), wenn an den Nachrichten von vorher nichts geändert, verschwunden, neu
nummeriert oder weggefallen ist; neue Nachrichten zählen nicht. Sonst `ABWEICHUNG` (Ende 1).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from inbox import einstellungen  # noqa: E402
from inbox.abruf_mail import _LISTE, Gestoert, ImapPostfach  # noqa: E402

_NUMMER = re.compile(rb"\bUID (\d+)")
_KENNZEICHEN = re.compile(rb"\bFLAGS \(([^)]*)\)")
ZAHLEN = ("ordner", "nachrichten", "geaendert", "verschwunden", "neu", "neu_nummeriert", "ordner_fehlen", "ungelesen_vorher",
          "ungelesen_nachher")
ABWEICHUNGEN = ("geaendert", "verschwunden", "neu_nummeriert", "ordner_fehlen")  # neue Nachrichten zählen nicht


def pruefsumme(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8", "surrogateescape")).hexdigest()[:16]


def _ordner(postfach: ImapPostfach) -> list[str]:
    """Namen aller wählbaren Ordner, wie der Server sie schreibt."""
    namen = []
    for zeile in postfach._befehl("antwort", postfach.imap.list):
        kopf, name = (zeile[0], zeile[1]) if isinstance(zeile, tuple) else (zeile, None)
        treffer = _LISTE.match(kopf) if isinstance(kopf, bytes) else None
        if not treffer or b"\\noselect" in treffer.group("kennzeichen").lower():
            continue
        if name is None:
            name = treffer.group("name").strip()
            if len(name) >= 2 and name[:1] == name[-1:] == b'"':
                name = re.sub(rb"\\(.)", rb"\1", name[1:-1])
        namen.append(name.decode("ascii", "replace"))
    return namen


def _ordner_messen(postfach: ImapPostfach, name: str) -> dict:
    """Öffnet den Ordner mit EXAMINE und liest je Nummer nur die Kennzeichen."""
    gueltigkeit, hoechste = postfach.oeffnen(name)
    try:
        zahl = int(postfach.imap.response("EXISTS")[1][0])
    except (TypeError, ValueError, IndexError):
        raise Gestoert("antwort") from None
    nachrichten = {}
    for block in postfach._befehl("antwort", postfach.imap.uid, "FETCH", "1:*", "(UID FLAGS)") if zahl else []:
        kopf = block[0] if isinstance(block, tuple) else block
        nummer, kennzeichen = _NUMMER.search(kopf or b""), _KENNZEICHEN.search(kopf or b"")
        if nummer and kennzeichen:
            # \Recent gehört zur Sitzung (jeder fremde SELECT ändert es), nicht zur Nachricht: zählt nicht mit.
            worte = sorted(w for w in kennzeichen.group(1).decode("ascii", "replace").split() if w.lower() != "\\recent")
            nachrichten[nummer.group(1).decode()] = [pruefsumme(" ".join(worte)), int("\\seen" in [w.lower() for w in worte])]
    return {"gueltigkeit": gueltigkeit, "naechste": hoechste + 1, "zahl": zahl, "nachrichten": nachrichten}


def _postfach_messen(zugang: einstellungen.Postfach, verbinden=None) -> dict:
    postfach = ImapPostfach(zugang, verbinden)
    try:
        postfach.anmelden()
        ordner = {pruefsumme(name): _ordner_messen(postfach, name) for name in _ordner(postfach)}
        postfach.abmelden()
        return {"ordner": ordner}
    except Gestoert as f:
        return {"gestoert": f.grund}
    finally:
        postfach.trennen()


def _schreiben(datei: Path, werte: dict) -> None:
    nummer, neu = tempfile.mkstemp(dir=datei.parent)  # entsteht mit Rechten 600
    try:
        with os.fdopen(nummer, "w", encoding="utf-8") as f:
            json.dump({"postfaecher": werte}, f, indent=1, sort_keys=True)
        os.replace(neu, datei)
    except BaseException:
        Path(neu).unlink(missing_ok=True)
        raise


def stand(datei, namen=(), umgebung=None, verbinden=None) -> list[str]:
    """Hält den Stand der Postfächer (ohne `namen`: aller) in `datei` fest. Liefert die Zeilen der Ausgabe."""
    zugaenge = [p for p in einstellungen.laden(umgebung).postfaecher if not namen or p.kurzname in namen]
    werte = {p.kurzname: _postfach_messen(p, verbinden) for p in zugaenge}
    _schreiben(Path(datei), werte)
    zeilen = [f"{n}: unbekannt" for n in namen if n not in werte]
    for kurz, w in werte.items():
        if "gestoert" in w:
            zeilen.append(f"{kurz}: gestört ({w['gestoert']})")
            continue
        alle = [n for o in w["ordner"].values() for n in o["nachrichten"].values()]
        zeilen.append(f"{kurz}: Ordner {len(w['ordner'])}, Nachrichten {len(alle)}, ungelesen {sum(1 - n[1] for n in alle)}")
    return zeilen


def _ordner_vergleichen(alt: dict, neu: dict | None, z: dict) -> None:
    """Zählt einen Ordner von vorher; ungelesen nur unter den Nachrichten, die es vorher und nachher gibt."""
    z["nachrichten"] += len(alt["nachrichten"])
    if neu is None:
        z["ordner_fehlen"] += 1
        return
    if neu["gueltigkeit"] != alt["gueltigkeit"]:  # die Nummern gelten nicht mehr: einzeln nicht vergleichbar
        z["neu_nummeriert"] += 1
        return
    vorher, nachher = alt["nachrichten"], neu["nachrichten"]
    beide = vorher.keys() & nachher.keys()
    z["geaendert"] += sum(vorher[n][0] != nachher[n][0] for n in beide)
    z["verschwunden"] += len(vorher.keys() - nachher.keys())
    z["neu"] += len(nachher.keys() - vorher.keys())
    z["ungelesen_vorher"] += sum(1 - vorher[n][1] for n in beide)
    z["ungelesen_nachher"] += sum(1 - nachher[n][1] for n in beide)


def vergleich(vorher, nachher) -> dict:
    """Vergleicht zwei Stand-Dateien: {postfaecher: Zahlen je Kurzname, zeilen, urteil, ende}. Ein gestörtes oder
    fehlendes Postfach lässt sich nicht vergleichen und ergibt `ABWEICHUNG`, ebenso ein Vergleich ohne Postfach."""
    alt, neu = (json.loads(Path(d).read_text("utf-8"))["postfaecher"] for d in (vorher, nachher))
    ergebnis, zeilen, gleich = {}, [], bool(alt)
    for kurz, a in alt.items():
        n = neu.get(kurz)
        grund = a.get("gestoert") or ("fehlt nachher" if n is None else n.get("gestoert"))
        if grund:
            zeilen.append(f"{kurz}: kein Vergleich ({grund})")
            gleich = False
            continue
        z = dict.fromkeys(ZAHLEN, 0) | {"ordner": len(a["ordner"])}
        for name, ordner in a["ordner"].items():
            _ordner_vergleichen(ordner, n["ordner"].get(name), z)
        gleich = gleich and not any(z[k] for k in ABWEICHUNGEN)
        ergebnis[kurz] = z
        zeilen.append(f"{kurz}: Ordner {z['ordner']}, Nachrichten vorher {z['nachrichten']}, geändert {z['geaendert']}, "
                      f"verschwunden {z['verschwunden']}, neu {z['neu']}, neu nummeriert {z['neu_nummeriert']}, "
                      f"Ordner fehlen {z['ordner_fehlen']}, ungelesen vorher {z['ungelesen_vorher']}, nachher {z['ungelesen_nachher']}")
    urteil = "GLEICH" if gleich else "ABWEICHUNG"
    return {"postfaecher": ergebnis, "zeilen": [*zeilen, urteil], "urteil": urteil, "ende": 0 if gleich else 1}


def main(argv=None, verbinden=None) -> int:
    p = argparse.ArgumentParser(description="Gelesen-Zustand der Postfächer festhalten und vergleichen (nur Zahlen).")
    befehle = p.add_subparsers(dest="befehl", required=True)
    s = befehle.add_parser("stand")
    s.add_argument("datei", type=Path)
    s.add_argument("--name", action="extend", nargs="+", default=[])
    v = befehle.add_parser("vergleich")
    v.add_argument("vorher", type=Path)
    v.add_argument("nachher", type=Path)
    a = p.parse_args(argv)
    if a.befehl == "stand":
        print(*stand(a.datei, a.name, verbinden=verbinden), sep="\n")
        return 0
    ergebnis = vergleich(a.vorher, a.nachher)
    print(*ergebnis["zeilen"], sep="\n")
    return ergebnis["ende"]


if __name__ == "__main__":
    sys.exit(main())
