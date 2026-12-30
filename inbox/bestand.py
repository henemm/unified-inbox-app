"""Automatischen Bestand entfernen (#718): Was vor #704 aufgenommen wurde und der Eingang heute ablehnen würde.

Entschieden wird allein mit der Methode des Eingangs (`Speicher._automatisch_abgelehnt`): Aus jeder gespeicherten Nachricht entsteht
wieder die Rohnachricht, die der Abruf geliefert hätte. Eine Unterhaltung geht nur, wenn der Eingang jede ihrer Nachrichten ablehnt
und nichts sie hält (`_haelt`). Was sich aus dem Gespeicherten nicht mehr sicher sagen lässt, bleibt stehen.

`pruefen` ändert nichts, `entfernen` löscht in einer einzigen Änderung, `zurueckholen` holt das Entfernte aus der Sicherung wieder.
Alle Ausgaben sind Zahlen, nie Inhalte. Aufruf: `python -m inbox bestand …`, Ablauf in docs/betrieb.md."""
from __future__ import annotations

import sqlite3
from collections import Counter
from pathlib import Path

from . import regeln
from .regeln import Fehler
from .speicher import Speicher

ENTFERNT = "bestand_entfernt"  # Vermerk im Verlauf je entfernter Unterhaltung; daran erkennt `zurueckholen`, was fehlt

# Was der Betreiber selbst angelegt oder entschieden hat (je Unterhaltung :u): Das hält sie, auch wo der Eingang nur neue Nachrichten kennt.
_BETREIBER = (
    "SELECT 1 FROM wartend WHERE unterhaltung_id = :u AND wer = 'ich'",
    "SELECT 1 FROM person_hinweise WHERE unterhaltung_id = :u",
    "SELECT 1 FROM einordnungen WHERE unterhaltung_id = :u AND wer = 'ich'",
    "SELECT 1 FROM handgriffe WHERE unterhaltung_id = :u AND art = 'original_antworten' AND zurueck IS NULL",
    "SELECT 1 FROM ausgang WHERE unterhaltung = :u",
    "SELECT 1 FROM entwuerfe WHERE unterhaltung_id = :u AND (herkunft = 'betreiber' OR geaendert = 1)",
    "SELECT 1 FROM vorgang_herausnahmen WHERE unterhaltung_id = :u AND zurueck_am = ''",
    "SELECT 1 FROM belege b JOIN einordnungen e ON e.id = b.einordnung_id JOIN nachrichten n ON n.id = b.nachricht_id"
    " WHERE n.unterhaltung_id = :u AND e.wer = 'ich'",
    "SELECT 1 FROM herkunft h JOIN nachrichten n ON n.id = h.nachricht_id WHERE n.unterhaltung_id = :u AND h.wer = 'ich'",
    "SELECT 1 FROM vorgang_zuordnungen z JOIN nachrichten n ON n.id = z.nachricht_id WHERE n.unterhaltung_id = :u AND z.wer = 'ich'",
    "SELECT 1 FROM vorgang_belege b JOIN vorgaenge v ON v.id = b.vorgang_id JOIN nachrichten n ON n.id = b.nachricht_id"
    " WHERE n.unterhaltung_id = :u AND v.wer = 'ich'",
    "SELECT 1 FROM akte_belege b JOIN akten a ON a.id = b.akte_id JOIN nachrichten n ON n.id = b.nachricht_id"
    " WHERE n.unterhaltung_id = :u AND a.wer = 'ich' AND a.stand = 'gilt'",
)
# Ein Kontakt, den der Betreiber gepflegt hat, ohne ihn zu bestätigen (Name, Notiz, Merkmal, Ausnahme …).
_GEPFLEGT = (
    "SELECT 1 FROM beteiligte b JOIN kennungen k ON k.id = b.kennung_id JOIN personen p ON p.id = k.person_id"
    " WHERE b.unterhaltung_id = :u AND k.eigen = 0 AND (p.notiz != '' OR p.nicht_fuer_claude = 1 OR p.sofort_melden IS NOT NULL"
    " OR EXISTS (SELECT 1 FROM merkmale m WHERE m.person_id = p.id)"
    " OR EXISTS (SELECT 1 FROM verlauf v WHERE v.gegenstand = 'person' AND v.gegenstand_id = p.id AND v.wer = 'ich'))")


def _rohnachrichten(speicher: Speicher, u: sqlite3.Row, eigene: list[str]) -> list[dict]:
    """Die Nachrichten einer Unterhaltung als Rohnachrichten, älteste zuerst. Die Art steht nur an der Unterhaltung und stammt von
    ihrer ersten Mail; für jede weitere Mail gilt, was ohne ihre Kopfzeilen noch feststeht (sonst `direkt`, also persönlich)."""
    db = speicher.db

    def angabe(z) -> dict:
        return {"art": z["art"], "wert": z["wert"], "name": z["name"]}

    beteiligte = [angabe(z) for z in db.execute("SELECT k.* FROM beteiligte b JOIN kennungen k ON k.id = b.kennung_id"
                                                " WHERE b.unterhaltung_id = ?", (u["id"],))]
    ergebnis, erste = [], None
    for n in db.execute("SELECT * FROM nachrichten WHERE unterhaltung_id = ? ORDER BY zeit, id", (u["id"],)).fetchall():
        von = db.execute("SELECT * FROM kennungen WHERE id = ?", (n["absender_id"],)).fetchone()
        an = [angabe(z) | {"rolle": z["rolle"]} for z in db.execute(
            "SELECT k.*, e.rolle FROM empfaenger e JOIN kennungen k ON k.id = e.kennung_id WHERE e.nachricht_id = ?", (n["id"],))]
        art, adressen = u["art"], sorted(z["wert"] for z in an)
        gleich = erste == (n["absender_id"], adressen)
        if erste is None:
            erste = (n["absender_id"], adressen)
        elif u["kanal"] == "mail" and not (art == "rundschreiben" and gleich):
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
    if u["art"] != "an_mich" and db.execute("SELECT 1 FROM nachrichten WHERE unterhaltung_id = :u AND richtung = 'ausgehend'", werte).fetchone():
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
    if any(db.execute(sql, werte).fetchone() for sql in _BETREIBER):
        return "vom_betreiber"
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


def entfernen(speicher: Speicher) -> dict:
    """Entfernt, was `pruefen` nennt, in einer Änderung: alles oder nichts. Abhängiges geht nach den Regeln für gelöschte Belege
    (`Speicher._nachrichten_loeschen`). An den Quellen ändert sich nichts. Antwort wie `pruefen`, dazu `nachrichten`."""
    with speicher._schreiben() as db:
        ergebnis = pruefen(speicher)
        ergebnis["nachrichten"] = 0
        for nummer, regel in ergebnis["entfernen"]:
            geloescht = speicher._nachrichten_loeschen(nummer)
            db.execute("DELETE FROM unterhaltungen WHERE id = ?", (nummer,))
            speicher._vermerken("dienst", "unterhaltung", nummer, ENTFERNT, nachrichten=geloescht, regel=regel)
            ergebnis["nachrichten"] += geloescht
        # Eine Bewertung an einer bleibenden Unterhaltung desselben Verlaufs, deren Belege alle gingen: kein Wert der KI ohne Beleg.
        db.execute("DELETE FROM bewertungen WHERE wer = 'claude' AND NOT EXISTS (SELECT 1 FROM bewertung_belege WHERE bewertung_id = bewertungen.id)"
                   " AND EXISTS (SELECT 1 FROM bewertung_unterhaltungen WHERE bewertung_id = bewertungen.id)" if ergebnis["entfernen"] else "SELECT 1")
    return ergebnis
