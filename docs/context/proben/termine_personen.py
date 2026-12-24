"""Probe zur Erkundung (#105): Wie viele Termine kann der Dienst mit mindestens einer anderen, erkennbaren Person
verbinden, und auf welchem Weg?

    python docs/context/proben/termine_personen.py <Pfad der Datenbank> [--stichtag JJJJ-MM-TT]

Die Datenbank wird nur lesend geöffnet (URI mit mode=ro). Ausgegeben werden nur Zahlen, Anteile in Prozent und die
Kurznamen der Konten, nie Titel, Namen, Adressen oder Kennungen.
"""
from __future__ import annotations

import argparse
import re
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from inbox import regeln  # noqa: E402

WEGE = ("termine", "kalender", "einladung", "titel", "regeln", "claude", "ohne_person", "vorname")
SPALTEN = ("Termine", "Kalender", "Einladung", "Titel", "Regeln", "+Claude", "ohne Person", "nur Vorname")
GEZAEHLT = "t.folge = '' AND t.ganztags = 0 AND t.abgesagt = 0"

# Weg 1: Veranstalter oder Teilnehmer aus dem Kalender, die nicht dem Betreiber gehören.
SQL_KALENDER = """
    SELECT t.id FROM termine t JOIN kennungen k ON k.id = t.veranstalter_id WHERE k.eigen = 0
    UNION SELECT tn.termin_id FROM teilnehmer tn JOIN kennungen k ON k.id = tn.kennung_id
    WHERE tn.quelle = 'kalender' AND k.eigen = 0"""

# Absender und Empfänger der Belegnachricht einer Herkunft; die Bedingung an die Herkunft wird eingesetzt.
SQL_BELEG = """
    SELECT h.termin_id FROM herkunft h JOIN nachrichten n ON n.id = h.nachricht_id
    JOIN kennungen k ON k.id = n.absender_id WHERE k.eigen = 0 AND h.stufe != 'verworfen' AND ({bedingung})
    UNION SELECT h.termin_id FROM herkunft h JOIN empfaenger e ON e.nachricht_id = h.nachricht_id
    JOIN kennungen k ON k.id = e.kennung_id WHERE k.eigen = 0 AND h.stufe != 'verworfen' AND ({bedingung})"""

# Weg 2: die Einladung, die der Dienst selbst verknüpft hat. Weg 4: was Claude vermutet hat, auch wenn bestätigt.
EINLADUNG = "h.grundlage = 'einladung' AND h.wer = 'dienst'"
CLAUDE = "h.wer = 'claude' OR (h.grundlage != 'einladung' AND h.stufe IN ('vermutet', 'bestaetigt'))"


def oeffnen(pfad: str) -> sqlite3.Connection:
    """Nur lesend; eine fehlende Datei wird nicht angelegt, sondern ist ein Fehler."""
    db = sqlite3.connect(Path(pfad).resolve().as_uri() + "?mode=ro", uri=True)
    db.row_factory = sqlite3.Row
    return db


def menge(db: sqlite3.Connection, sql: str) -> set[int]:
    return {z[0] for z in db.execute(sql)}


def namen(db: sqlite3.Connection) -> tuple[set[str], set[str]]:
    """Namensschlüssel der Personen mit mindestens einer nicht eigenen Kennung: mehrwortige und einwortige getrennt."""
    voll, einzeln = set(), set()
    for (name,) in db.execute("SELECT DISTINCT p.name FROM personen p JOIN kennungen k ON k.person_id = p.id WHERE k.eigen = 0"):
        schluessel = regeln.namensschluessel(name)
        if schluessel:
            voll.add(schluessel)
            continue
        # Ein Wort allein gibt `namensschluessel` nichts her; verdoppelt liefert es dasselbe Wort nach derselben Regel.
        woerter = set(regeln.namensschluessel(f"{name} {name}").split())
        if len(woerter) == 1:
            einzeln |= woerter
    return voll, einzeln


def im_titel(titel: str, voll: set[str], einzeln: set[str]) -> tuple[bool, bool]:
    """Enthält der Titel als zusammenhängende Wortfolge einen mehrwortigen oder einen einwortigen Namen?"""
    woerter = [w for w in re.split(r"[^\w-]+", titel) if w]
    laengen = {len(s.split()) for s in voll}
    treffer = any(regeln.namensschluessel(" ".join(woerter[i:i + n])) in voll
                  for n in laengen for i in range(len(woerter) - n + 1))
    vorname = any(set(regeln.namensschluessel(f"{w} {w}").split()) & einzeln for w in woerter)
    return treffer, vorname


def leer() -> dict:
    return {"kommend": dict.fromkeys(WEGE, 0), "vergangen": dict.fromkeys(WEGE, 0)}


def messen(pfad: str, stichtag: str) -> dict:
    """Zählt die einmaligen, nicht ganztägigen, nicht abgesagten Termine je Konto und gesamt, kommend und vergangen."""
    db = oeffnen(pfad)
    try:
        kalender = menge(db, SQL_KALENDER)
        einladung = menge(db, SQL_BELEG.format(bedingung=EINLADUNG))
        claude = menge(db, SQL_BELEG.format(bedingung=CLAUDE))
        voll, einzeln = namen(db)
        ergebnis = {"gesamt": leer(), "konten": {}, "ausgelassen": dict(zip(("serie", "ganztags", "abgesagt"), db.execute(
            "SELECT COUNT(*) FILTER (WHERE folge != ''), COUNT(*) FILTER (WHERE ganztags = 1),"
            " COUNT(*) FILTER (WHERE abgesagt = 1) FROM termine").fetchone()))}
        for t in db.execute("SELECT t.id, t.titel, t.beginn, k.kurzname, k.kanal FROM termine t JOIN konten k ON k.id = t.konto_id"
                            f" WHERE {GEZAEHLT} ORDER BY k.kurzname, t.id"):
            konto = ergebnis["konten"].setdefault(t["kurzname"], {"kanal": t["kanal"], **leer()})
            titel, vorname = im_titel(t["titel"], voll, einzeln)
            wege = {"kalender": t["id"] in kalender, "einladung": t["id"] in einladung, "titel": titel, "vorname": vorname}
            wege["regeln"] = wege["kalender"] or wege["einladung"] or titel
            wege["claude"] = not wege["regeln"] and t["id"] in claude
            wege["ohne_person"] = not wege["regeln"] and not wege["claude"]
            zeit = "kommend" if t["beginn"] >= stichtag else "vergangen"
            for gruppe in (konto[zeit], ergebnis["gesamt"][zeit]):
                gruppe["termine"] += 1
                for weg, ja in wege.items():
                    gruppe[weg] += ja
        return ergebnis
    finally:
        db.close()


def zeile(name: str, zeit: str, zahlen: dict) -> str:
    """Eine Zeile der Tabelle: die Zahl je Weg und ihr Anteil an allen Terminen der Gruppe."""
    gesamt = zahlen["termine"]
    felder = [str(gesamt)] + [f"{zahlen[w]} ({round(100 * zahlen[w] / gesamt) if gesamt else 0} %)" for w in WEGE[1:]]
    return f"{name:<24} {zeit:<10} " + " ".join(f"{f:>12}" for f in felder)


def ausgabe(ergebnis: dict, stichtag: str) -> str:
    kopf = f"{'Konto':<24} {'Zeit':<10} " + " ".join(f"{s:>12}" for s in SPALTEN)
    zeilen = [f"Stichtag {stichtag}; gezählt: einmalige, nicht ganztägige, nicht abgesagte Termine.", kopf]
    for kurzname, konto in sorted(ergebnis["konten"].items()):
        for zeit in ("kommend", "vergangen"):
            zeilen.append(zeile(f"{kurzname} ({konto['kanal']})", zeit, konto[zeit]))
    for zeit in ("kommend", "vergangen"):
        zeilen.append(zeile("gesamt", zeit, ergebnis["gesamt"][zeit]))
    a = ergebnis["ausgelassen"]
    zeilen.append(f"Nicht gezählt (gesamt): Serien {a['serie']}, ganztägig {a['ganztags']}, abgesagt {a['abgesagt']}.")
    return "\n".join(zeilen)


def main(argv: list[str] | None = None) -> int:
    teile = argparse.ArgumentParser(description="Wie viele Termine haben eine erkennbare Person?")
    teile.add_argument("datenbank")
    teile.add_argument("--stichtag", default=datetime.now(timezone.utc).date().isoformat())
    args = teile.parse_args(argv)
    stichtag = datetime.strptime(args.stichtag, "%Y-%m-%d").date().isoformat()
    print(ausgabe(messen(args.datenbank, stichtag), stichtag))
    return 0


if __name__ == "__main__":
    sys.exit(main())
