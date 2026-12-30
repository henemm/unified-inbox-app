"""Automatischen Bestand entfernen (#718): Was vor #704 aufgenommen wurde und der Eingang heute ablehnen würde.

Entschieden wird allein mit der Methode des Eingangs (`Speicher._automatisch_abgelehnt`): Aus jeder gespeicherten Nachricht entsteht
wieder die Rohnachricht, die der Abruf geliefert hätte. Eine Unterhaltung geht nur, wenn der Eingang jede ihrer Nachrichten ablehnt
und nichts sie hält (`_haelt`). Was sich aus dem Gespeicherten nicht mehr sicher sagen lässt, bleibt stehen.

`pruefen` ändert nichts, `entfernen` löscht in einer einzigen Änderung, `zurueckholen` holt das Entfernte aus der Sicherung wieder.
Alle Ausgaben sind Zahlen, nie Inhalte. Aufruf: `python -m inbox bestand …`, Ablauf in docs/betrieb.md."""
from __future__ import annotations

import json
import sqlite3
from collections import Counter
from contextlib import closing
from pathlib import Path

from . import regeln, texte
from .regeln import Fehler
from .speicher import Speicher

ENTFERNT = "bestand_entfernt"  # Vermerk im Verlauf je entfernter Unterhaltung; daran erkennt `zurueckholen`, was fehlt
ZURUECK = "bestand_zurueckgeholt"

# Was der Betreiber selbst angelegt oder entschieden hat (je Unterhaltung :u): Das hält sie, auch wo der Eingang nur neue Nachrichten kennt.
_BETREIBER = (
    "SELECT 1 FROM wartend WHERE unterhaltung_id = :u AND wer = 'ich'",
    "SELECT 1 FROM person_hinweise WHERE unterhaltung_id = :u",
    "SELECT 1 FROM einordnungen WHERE unterhaltung_id = :u AND wer = 'ich'",
    # „Im Original antworten“ gilt dem Absender, nicht nur dieser einen Unterhaltung: Die Antwort selbst liegt womöglich nicht hier.
    "SELECT 1 FROM handgriffe WHERE unterhaltung_id = :u AND art = 'original_antworten' AND zurueck IS NULL",
    "SELECT 1 FROM handgriffe h JOIN nachrichten a ON a.unterhaltung_id = h.unterhaltung_id JOIN kennungen k ON k.id = a.absender_id"
    " JOIN nachrichten n ON n.absender_id = a.absender_id"
    " WHERE h.art = 'original_antworten' AND h.zurueck IS NULL AND k.eigen = 0 AND n.unterhaltung_id = :u",
    "SELECT 1 FROM ausgang WHERE unterhaltung = :u",
    "SELECT 1 FROM entwuerfe WHERE unterhaltung_id = :u AND (herkunft = 'betreiber' OR geaendert = 1)",
    "SELECT 1 FROM vorgang_herausnahmen WHERE unterhaltung_id = :u AND zurueck_am = ''",
    "SELECT 1 FROM belege b JOIN einordnungen e ON e.id = b.einordnung_id JOIN nachrichten n ON n.id = b.nachricht_id"
    " WHERE n.unterhaltung_id = :u AND e.wer = 'ich'",
    "SELECT 1 FROM herkunft h JOIN nachrichten n ON n.id = h.nachricht_id WHERE n.unterhaltung_id = :u AND h.wer = 'ich'",
)
# Woraus ein Vorgang oder eine Akte besteht: Ohne den Beleg verschwände dort auch, was der Betreiber daran geschrieben hat.
_WISSEN = tuple(f"SELECT 1 FROM {tabelle} b JOIN nachrichten n ON n.id = b.nachricht_id WHERE n.unterhaltung_id = :u" for tabelle in (
    "vorgang_belege", "vorgang_zuordnungen", "vorgang_zuordnung_belege", "vorgang_punkt_belege", "vorgang_zustand_belege",
    "vorgang_erledigt_frage_belege", "vorgang_vorschlag_belege", "akte_belege", "akte_vorschlag_belege"))
# Ein Kontakt, den der Betreiber gepflegt hat, ohne ihn zu bestätigen (Name, Notiz, Merkmal, Ausnahme …).
_GEPFLEGT = (
    "SELECT 1 FROM beteiligte b JOIN kennungen k ON k.id = b.kennung_id JOIN personen p ON p.id = k.person_id"
    " WHERE b.unterhaltung_id = :u AND k.eigen = 0 AND (p.notiz != '' OR p.nicht_fuer_claude = 1 OR p.sofort_melden IS NOT NULL"
    " OR EXISTS (SELECT 1 FROM merkmale m WHERE m.person_id = p.id)"
    " OR EXISTS (SELECT 1 FROM verlauf v WHERE v.gegenstand = 'person' AND v.gegenstand_id = p.id AND v.wer = 'ich'))")

# Verweist eine Mail ohne Kennzeichen der Quelle auf eine, die hier nicht liegt, kann das eine eigene sein (wie `gesendet_fehlt` im Eingang).
_VERWEIST_AUF_UNBEKANNTES = (
    "SELECT 1 FROM verweise v WHERE v.unterhaltung_id = :u AND NOT EXISTS"
    " (SELECT 1 FROM nachrichten n WHERE n.konto_id = v.konto_id AND n.quelle_kennung = v.kennung)")


def _rohnachrichten(speicher: Speicher, u: sqlite3.Row, eigene: list[str]) -> list[dict]:
    """Die Nachrichten einer Unterhaltung als Rohnachrichten, älteste zuerst. Die Art steht nur an der Unterhaltung und stammt von
    ihrer ersten Mail; für jede weitere Mail gilt, was ohne ihre Kopfzeilen noch feststeht (sonst `direkt`, also persönlich)."""
    db = speicher.db

    def angabe(z) -> dict:
        return {"art": z["art"], "wert": z["wert"], "name": z["name"]}

    beteiligte = [angabe(z) for z in db.execute("SELECT k.* FROM beteiligte b JOIN kennungen k ON k.id = b.kennung_id"
                                                " WHERE b.unterhaltung_id = ?", (u["id"],))]
    ergebnis = []
    for n in db.execute("SELECT * FROM nachrichten WHERE unterhaltung_id = ? ORDER BY zeit, id", (u["id"],)).fetchall():
        von = db.execute("SELECT * FROM kennungen WHERE id = ?", (n["absender_id"],)).fetchone()
        an = [angabe(z) | {"rolle": z["rolle"]} for z in db.execute(
            "SELECT k.*, e.rolle FROM empfaenger e JOIN kennungen k ON k.id = e.kennung_id WHERE e.nachricht_id = ?", (n["id"],))]
        art, adressen = u["art"], sorted(z["wert"] for z in an)
        if ergebnis and u["kanal"] == "mail":
            art = "automatisch" if n["automatisch"] else regeln.mail_einstufen({}, von["wert"] if von else "", True, adressen, eigene, n["betreff"])
        roh = {"kennung": n["quelle_kennung"], "zeit": n["zeit"], "richtung": n["richtung"], "betreff": n["betreff"], "text": n["text"],
               "an": an, "automatisch": bool(n["automatisch"]), "unterhaltung": {"art": art, "beteiligte": beteiligte}}
        if von is not None:
            roh["von"] = angabe(von)
        if u["kanal"] == "mail":
            roh["verweise"] = []  # die eigene Kennung führt schon zur Unterhaltung
            # Ein Rundschreiben mit sichtbaren Empfängern hatte Listen-Kennzeichen (`regeln.mail_einstufen`); ohne ist es offen.
            roh["liste"] = art == "rundschreiben" and any(z["rolle"] != "blindkopie" for z in an)
        else:
            roh["unterhaltung"]["kennung"] = u["quelle_kennung"]
        ergebnis.append(roh)
    return ergebnis


def _abgelehnt(speicher: Speicher, u: sqlite3.Row, roh: dict) -> bool:
    konto = {"id": u["konto_id"], "kanal": u["kanal"]}
    return speicher._automatisch_abgelehnt(konto, roh, roh["unterhaltung"], roh["kennung"], roh.get("verweise"), roh["richtung"],
                                           roh["betreff"], roh["text"], roh["automatisch"], roh.get("liste", False))


def _regel(u: sqlite3.Row, roh: dict) -> str:
    """Name der Regel für die Zählung; entschieden hat schon der Eingang."""
    if roh["unterhaltung"]["art"] in ("an_mich", "rundschreiben", "automatisch"):
        return roh["unterhaltung"]["art"]
    von = roh.get("von") or {"art": "", "wert": ""}
    return "automatisch" if roh["automatisch"] else (
        regeln.automatisch_erkannt(u["kanal"], von["art"], von["wert"], roh["betreff"], roh["text"]) or "filter")


def _haelt(speicher: Speicher, u: sqlite3.Row) -> str:
    """Was die Unterhaltung über den Schutz des Eingangs hinaus hält, sonst leer. Der erste Treffer zählt."""
    db, werte = speicher.db, {"u": u["id"]}
    if u["art"] == "gruppe":
        return "gruppe"
    ohne = "" if u["art"] != "an_mich" else " AND NOT EXISTS (SELECT 1 FROM empfaenger e WHERE e.nachricht_id = n.id)"  # (#736)
    if db.execute("SELECT 1 FROM nachrichten n WHERE unterhaltung_id = :u AND richtung = 'ausgehend'" + ohne, werte).fetchone():
        return "eigene_nachricht"
    fremde = [z[0] for z in db.execute("SELECT b.kennung_id FROM beteiligte b JOIN kennungen k ON k.id = b.kennung_id"
                                       " WHERE b.unterhaltung_id = :u AND k.eigen = 0 UNION SELECT n.absender_id FROM nachrichten n"
                                       " JOIN kennungen k ON k.id = n.absender_id WHERE n.unterhaltung_id = :u AND k.eigen = 0", werte)]
    absender = {z[0] for z in db.execute("SELECT DISTINCT absender_id FROM nachrichten WHERE unterhaltung_id = :u", werte)}
    if any(db.execute("SELECT 1 FROM kennungen WHERE id = ? AND person_id IS NOT NULL AND stand = 'bestaetigt'", (k,)).fetchone() for k in fremde):
        return "bestaetigter_kontakt"
    if any(speicher._angeschrieben(k, True) for k in fremde if k in absender):
        return "angeschrieben"
    if speicher._wichtig(u["id"]):
        return "wichtig"
    if speicher._spaeter_marke(u["id"]):
        return "spaeter"
    if u["kanal"] == "mail" and u["art"] == "direkt" and db.execute(_VERWEIST_AUF_UNBEKANNTES, werte).fetchone():
        return "verweis_unbekannt"
    if any(db.execute(sql, werte).fetchone() for sql in _BETREIBER):
        return "vom_betreiber"
    if any(db.execute(sql, werte).fetchone() for sql in _WISSEN):
        return "vorgang_oder_akte"
    return "gepflegter_kontakt" if db.execute(_GEPFLEGT, werte).fetchone() else ""


def pruefen(speicher: Speicher) -> dict:
    """Entscheidet über jede Unterhaltung, ohne etwas zu ändern. Antwort: {gesamt, entfernen [(Unterhaltung, Regel)], gehalten
    {Grund: Zahl} (Unterhaltungen, die eine Regel trifft, die aber bleiben), regeln, mit_kontakt: dieselben Zahlen nur für
    Unterhaltungen mit einem Kontakt, den der Dienst selbst angelegt oder der Betreiber bestätigt hat}."""
    db = speicher.db
    eigene = [z[0] for z in db.execute("SELECT wert FROM kennungen WHERE art = 'mail' AND eigen = 1")]
    # Nummern werden ohne AUTOINCREMENT vergeben: Ginge die höchste, bekäme die nächste Nachricht ihre Nummer, und was sich Seite,
    # Mitteilungen und Bewertungen dazu merken, träfe die falsche. Darum bleibt, was die höchste Nummer trägt.
    letzte = {db.execute("SELECT MAX(id) FROM unterhaltungen").fetchone()[0],
              *(z[0] for z in db.execute("SELECT unterhaltung_id FROM nachrichten ORDER BY id DESC LIMIT 1"))}
    ergebnis = {"gesamt": 0, "entfernen": [], "regeln": Counter(), "gehalten": Counter(), "mit_kontakt": {"regeln": Counter(), "gehalten": Counter()}}
    for u in db.execute("SELECT u.*, k.kanal FROM unterhaltungen u JOIN konten k ON k.id = u.konto_id WHERE u.anzahl > 0 ORDER BY u.id").fetchall():
        ergebnis["gesamt"] += 1
        nachrichten = _rohnachrichten(speicher, u, eigene)
        abgelehnt = [_abgelehnt(speicher, u, roh) for roh in nachrichten]
        haelt = _haelt(speicher, u)
        if nachrichten and all(abgelehnt) and not haelt and u["id"] not in letzte:
            topf, name = "regeln", _regel(u, nachrichten[0])
            ergebnis["entfernen"].append((u["id"], name))
        elif any(abgelehnt) or u["art"] in ("automatisch", "rundschreiben", "an_mich"):
            topf, name = "gehalten", haelt or ("nicht_jede_nachricht" if any(abgelehnt) and not all(abgelehnt)
                                               else "hoechste_nummer" if all(abgelehnt) else "schutz_des_eingangs")
        else:
            continue
        ergebnis[topf][name] += 1
        if db.execute("SELECT 1 FROM beteiligte b JOIN kennungen k ON k.id = b.kennung_id WHERE b.unterhaltung_id = ? AND k.eigen = 0"
                      " AND k.person_id IS NOT NULL AND k.stand IN ('sicher', 'bestaetigt')", (u["id"],)).fetchone():
            ergebnis["mit_kontakt"][topf][name] += 1
    return ergebnis


def _oeffnen(sicherung: str) -> sqlite3.Connection:
    """Eine Sicherung, nur zum Lesen."""
    alt = sqlite3.connect(Path(sicherung).resolve().as_uri() + "?mode=ro&immutable=1", uri=True)
    alt.row_factory = sqlite3.Row
    return alt


def _sicherung_pruefen(speicher: Speicher, sicherung: str) -> None:
    """Ist die Datei eine eigene, unversehrte Sicherung genau dieses Standes? Sonst `Fehler("bestand_sicherung")`."""
    def zeilen(db: sqlite3.Connection) -> dict:
        namen = [z[0] for z in db.execute("SELECT name FROM sqlite_master WHERE type = 'table' ORDER BY name")]
        return {name: db.execute(f'SELECT COUNT(*) FROM "{name}"').fetchone()[0] for name in namen}

    def merkmal(db: sqlite3.Connection) -> tuple:  # zählt bei jeder Änderung weiter
        return db.execute("SELECT nummer FROM stand WHERE id = 1").fetchone()[0], db.execute("SELECT MAX(id) FROM verlauf").fetchone()[0]

    db = speicher.db
    try:
        eigene = db.execute("PRAGMA database_list").fetchone()[2]
        if eigene and Path(eigene).samefile(sicherung):
            raise Fehler("bestand_sicherung")
        with closing(_oeffnen(sicherung)) as alt:
            if [z[0] for z in alt.execute("PRAGMA integrity_check")] != ["ok"] or merkmal(alt) != merkmal(db) or zeilen(alt) != zeilen(db):
                raise Fehler("bestand_sicherung")
    except (sqlite3.Error, OSError, TypeError):
        raise Fehler("bestand_sicherung") from None


def entfernen(speicher: Speicher, sicherung: str) -> dict:
    """Entfernt, was `pruefen` nennt, in einer Änderung: alles oder nichts, und nur mit einer geprüften Sicherung dieses Standes. Abhängiges geht nach den Regeln für gelöschte Belege
    (`Speicher._nachrichten_loeschen`). An den Quellen ändert sich nichts. Antwort wie `pruefen`, dazu `nachrichten`."""
    with speicher._schreiben() as db:
        _sicherung_pruefen(speicher, sicherung)
        ergebnis = pruefen(speicher)
        ergebnis["nachrichten"], stand = 0, speicher.stand()  # derselbe wie in der Sicherung
        weg = json.dumps([nummer for nummer, _ in ergebnis["entfernen"]])
        bewertungen = [z[0] for z in db.execute("SELECT DISTINCT b.bewertung_id FROM bewertung_belege b JOIN nachrichten n ON n.id = b.nachricht_id"
                                                " WHERE n.unterhaltung_id IN (SELECT value FROM json_each(?))", (weg,))]
        for nummer, regel in ergebnis["entfernen"]:
            geloescht = speicher._nachrichten_loeschen(nummer)
            db.execute("DELETE FROM unterhaltungen WHERE id = ?", (nummer,))
            speicher._vermerken("dienst", "unterhaltung", nummer, ENTFERNT, nachrichten=geloescht, regel=regel, stand=stand)
            ergebnis["nachrichten"] += geloescht
        # Kein Wert der KI ohne Beleg: Eine Bewertung an einer bleibenden Unterhaltung desselben Verlaufs geht, wenn alle ihre Belege gingen.
        db.executemany("DELETE FROM bewertungen WHERE id = ? AND wer = 'claude' AND NOT EXISTS (SELECT 1 FROM bewertung_belege WHERE bewertung_id = ?)",
                       [(b, b) for b in bewertungen])
    return ergebnis


def _uebernehmen(speicher: Speicher, zeile: sqlite3.Row, tabelle: str, **anders) -> int | None:
    """Schreibt eine Zeile der Sicherung in dieselbe Tabelle, soweit es ihre Spalten noch gibt; `anders` ersetzt Werte. Was es schon
    gibt, bleibt. Eine eigene Nummer (`id`) behält sie, wenn die noch frei ist. Antwort: ihre Nummer, bei nichts Neuem nichts."""
    db = speicher.db
    werte = {k: zeile[k] for k in zeile.keys()} | anders
    namen = [z[1] for z in db.execute(f"PRAGMA table_info({tabelle})") if z[1] in werte]
    if "id" in namen and db.execute(f"SELECT 1 FROM {tabelle} WHERE id = ?", (werte["id"],)).fetchone():
        namen.remove("id")
    lauf = db.execute(f"INSERT OR IGNORE INTO {tabelle} ({', '.join(namen)}) VALUES ({', '.join('?' * len(namen))})", [werte[n] for n in namen])
    return lauf.lastrowid if lauf.rowcount else None


def _noch_da(speicher: Speicher, alt: sqlite3.Connection, extrakt: sqlite3.Row) -> dict:
    """Person und Vorgang eines Auszugs, soweit es sie noch gibt. Eine Nummer kann seither neu vergeben sein, darum zählt auch der
    Zeitpunkt des Anlegens."""
    def bleibt(tabelle: str, nummer: int | None) -> int | None:
        sql = f"SELECT erstellt FROM {tabelle} WHERE id = ?"
        hier, dort = speicher.db.execute(sql, (nummer,)).fetchone(), alt.execute(sql, (nummer,)).fetchone()
        return nummer if hier and dort and hier[0] == dort[0] else None

    return {"person_id": bleibt("personen", extrakt["person_id"]), "vorgang_id": bleibt("vorgaenge", extrakt["vorgang_id"])}


def _unterhaltung_zurueck(speicher: Speicher, alt: sqlite3.Connection, nummer: int) -> int:
    """Holt eine Unterhaltung aus der Sicherung: Nachrichten mit Empfängern und Anhängen, Beteiligte, Verweise, Erledigt, die Bewertung
    samt Belegen und die Handgriffe des Betreibers. Antwort: Zahl der zurückgeholten Nachrichten."""
    db = speicher.db

    def zeilen(tabelle: str, spalte: str, wert: int) -> list:
        return alt.execute(f"SELECT * FROM {tabelle} WHERE {spalte} = ?", (wert,)).fetchall()

    u = zeilen("unterhaltungen", "id", nummer)[0]
    da = db.execute("SELECT id FROM unterhaltungen WHERE konto_id = ? AND quelle_kennung = ?", (u["konto_id"], u["quelle_kennung"])).fetchone()
    ziel = da[0] if da else _uebernehmen(speicher, u, "unterhaltungen")
    neu = {}  # Nummer der Nachricht in der Sicherung -> hier
    for n in zeilen("nachrichten", "unterhaltung_id", nummer):
        if (nachricht := _uebernehmen(speicher, n, "nachrichten", unterhaltung_id=ziel)) is None:
            continue  # inzwischen wieder da
        neu[n["id"]] = nachricht
        for tabelle in ("empfaenger", "signaturen", "anhaenge", "extrakte"):
            for z in zeilen(tabelle, "nachricht_id", n["id"]):
                _uebernehmen(speicher, z, tabelle, nachricht_id=nachricht, **(_noch_da(speicher, alt, z) if tabelle == "extrakte" else {}))
    for tabelle in ("beteiligte", "verweise"):
        for z in zeilen(tabelle, "unterhaltung_id", nummer):
            _uebernehmen(speicher, z, tabelle, unterhaltung_id=ziel)
    for z in zeilen("erledigt", "unterhaltung_id", nummer):
        if z["nachricht_id"] in neu:
            _uebernehmen(speicher, z, "erledigt", unterhaltung_id=ziel, nachricht_id=neu[z["nachricht_id"]])
    for b in zeilen("bewertungen", "unterhaltung_id", nummer) if da is None else ():
        belege = [neu[z["nachricht_id"]] for z in zeilen("bewertung_belege", "bewertung_id", b["id"]) if z["nachricht_id"] in neu]
        if belege and b["bis_nachricht"] in neu:
            bewertung = _uebernehmen(speicher, b, "bewertungen", unterhaltung_id=ziel, bis_nachricht=neu[b["bis_nachricht"]])
            db.executemany("INSERT INTO bewertung_belege (bewertung_id, nachricht_id) VALUES (?, ?)", [(bewertung, n) for n in belege])
            db.execute("INSERT INTO bewertung_unterhaltungen (bewertung_id, unterhaltung_id) VALUES (?, ?)", (bewertung, ziel))
    db.executemany("UPDATE handgriffe SET unterhaltung_id = ? WHERE id = ? AND unterhaltung_id IS NULL",
                   [(ziel, z["id"]) for z in zeilen("handgriffe", "unterhaltung_id", nummer)])
    db.execute("UPDATE unterhaltungen SET (anzahl, erste_zeit, letzte_zeit) = (SELECT COUNT(*), MIN(zeit), MAX(zeit) FROM nachrichten"
               " WHERE unterhaltung_id = ?1) WHERE id = ?1", (ziel,))
    speicher._vermerken("dienst", "unterhaltung", nummer, ZURUECK, nachrichten=len(neu))
    return len(neu)


def zurueckholen(speicher: Speicher, sicherung: str, nur: list[int] | None = None) -> dict:
    """Holt aus der Sicherung wieder, was `entfernen` gelöscht hat (nach den Vermerken im Verlauf; `nur`: allein diese Nummern), ohne
    das seither Dazugekommene anzufassen. Alles oder nichts, ein zweiter Lauf ändert nichts. Nicht zurück kommen Claudes
    Einordnungen und Verknüpfungen mit Terminen, Überblick und Vorschlägen; sie stehen in der Sicherung. Antwort: {unterhaltungen, nachrichten}."""
    try:
        with closing(_oeffnen(sicherung)) as alt, speicher._schreiben() as db:
            fehlt = {z[0]: z[1] for z in db.execute(  # Nummer -> Stand der Sicherung, mit der sie zuletzt entfernt wurde
                "SELECT v.gegenstand_id, json_extract(v.angaben, '$.stand') FROM verlauf v WHERE v.art = ?1 AND v.id = (SELECT MAX(id)"
                " FROM verlauf WHERE gegenstand = 'unterhaltung' AND gegenstand_id = v.gegenstand_id AND art IN (?1, ?2))", (ENTFERNT, ZURUECK))}
            if nur is not None and not set(nur) <= set(fehlt):
                raise Fehler("unbekannt")
            # Jede Sicherung holt nur, was mit ihr entfernt wurde: Eine ältere kennt vielleicht auch das Übrige, aber nicht so, wie es ging.
            stand = alt.execute("SELECT nummer FROM stand WHERE id = 1").fetchone()[0]
            holen = [nummer for nummer in (fehlt if nur is None else dict.fromkeys(nur)) if fehlt[nummer] == stand]
            passt = db.execute("SELECT 1 FROM verlauf WHERE art = ? AND json_extract(angaben, '$.stand') = ?", (ENTFERNT, stand)).fetchone()
            if (fehlt and not passt) or (nur is not None and len(holen) < len(set(nur))):
                raise Fehler("eingabe")
            geholt = [_unterhaltung_zurueck(speicher, alt, nummer) for nummer in holen]
    except (sqlite3.DatabaseError, IndexError, TypeError):  # keine Datenbank, eine andere oder eine, in der die Unterhaltung fehlt
        raise Fehler("eingabe") from None
    return {"unterhaltungen": len(geholt), "nachrichten": sum(geholt)}


def kommando(speicher: Speicher, angaben: list[str]) -> str:
    """`bestand pruefen | entfernen <Sicherung> | zurueckholen <Sicherung> [Nummer …]`; die Ausgabe nennt nur Zahlen."""
    def zahlen(topf: Counter) -> str:
        return ", ".join(f"{name} {zahl}" for name, zahl in topf.most_common()) or "0"

    if angaben == ["pruefen"] or (len(angaben) == 2 and angaben[0] == "entfernen"):
        x = pruefen(speicher) if angaben == ["pruefen"] else entfernen(speicher, angaben[1])
        return texte.text(texte.VORGABE, "betrieb.bestand_" + angaben[0], gesamt=x["gesamt"], entfernen=len(x["entfernen"]),
                          nachrichten=x.get("nachrichten", 0), regeln=zahlen(x["regeln"]), gehalten=zahlen(x["gehalten"]),
                          kontakt_regeln=zahlen(x["mit_kontakt"]["regeln"]), kontakt_gehalten=zahlen(x["mit_kontakt"]["gehalten"]))
    if len(angaben) >= 2 and angaben[0] == "zurueckholen" and all(a.isascii() and a.isdigit() for a in angaben[2:]):
        x = zurueckholen(speicher, angaben[1], [int(a) for a in angaben[2:]] or None)
        return texte.text(texte.VORGABE, "betrieb.bestand_zurueckholen", **x)
    raise SystemExit(texte.text(texte.VORGABE, "betrieb.bestand_aufruf"))
