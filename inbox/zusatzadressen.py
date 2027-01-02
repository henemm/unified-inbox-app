"""Vorhandene Zusatzadressen (`name+etwas@…`) einer eigenen Adresse werden eigene Adressen (#368).

Neue legt der Eingang gleich so an (`Speicher._kennung`). Aus den früher gespeicherten hat der Dienst Personen gemacht; die löst
`uebernehmen` beim Start auf. Was dabei geht (Person, Vorschläge mit den Entscheidungen dazu, Schreibstil, Verlauf), steht als Abbild im
Verlauf, `zuruecknehmen` stellt es wieder her. Eine Person, an der der Betreiber etwas festgelegt hat oder deren Adresse zu einem Vorgang
oder Termin gehört, bleibt samt ihrer Adresse, wie sie ist. Unterhaltungen und Nachrichten rührt beides nicht an.
Aufruf: `python -m inbox zusatzadressen …`, docs/betrieb.md."""
from __future__ import annotations

import json
import sqlite3

from . import bestand
from .speicher import NUMMERN_EINMALIG, Speicher

UEBERNOMMEN = "zusatz_eigen"  # Vermerke im Verlauf der Kennung, der erste mit dem Abbild
ZURUECK = "zusatz_eigen_zurueck"
_GEHT_MIT = {"kennungen", "vorschlaege", "stilprofile"}  # was an einer Person hängen darf, ohne dass sie bleibt; es steht im Abbild

# Festlegungen zu einem Absender und Termine: Was davon auf eine Adresse zeigt, lässt sie, wie sie ist.
_HAELT_KENNUNG = (("persoenliche_absender", "kennung_id"), ("absender_regeln", "kennung_id"), ("handgriffe", "absender_id"),
                  ("termine", "veranstalter_id"), ("teilnehmer", "kennung_id"))


def _gruppen(speicher: Speicher) -> list[tuple[int | None, list[int]]]:
    """(Person oder nichts, ihre Zusatzadressen) für jede Zusatzadresse einer eigenen Adresse, die noch nicht als eigene gilt. Was
    einmal zurückgenommen wurde, bleibt es."""
    db = speicher.db
    zurueck = {k for (a,) in db.execute("SELECT angaben FROM verlauf WHERE gegenstand = 'kennung' AND art = ?", (ZURUECK,))
               for k in json.loads(a)["kennungen"]}
    gruppen: dict = {}
    for z in db.execute("SELECT id, wert, person_id FROM kennungen WHERE art = 'mail' AND eigen = 0 AND instr(wert, '+') > 0 ORDER BY id"):
        if z["id"] not in zurueck and speicher._eigene_grundform("mail", z["wert"]) is not None:
            gruppen.setdefault(z["person_id"] or -z["id"], []).append(z["id"])
    return [(person if person > 0 else None, kennungen) for person, kennungen in gruppen.items()]


def _bleibt(speicher: Speicher, person: int | None, kennungen: list[int]) -> bool:
    """Hat der Betreiber an der Adresse oder ihrer Person etwas festgelegt, oder hängt mehr an ihr als diese Adressen?"""
    db, liste = speicher.db, json.dumps(kennungen)
    if any(db.execute(f"SELECT 1 FROM {t} WHERE {spalte} IN (SELECT value FROM json_each(?))", (liste,)).fetchone()
           for t, spalte in _HAELT_KENNUNG):
        return True
    if db.execute("SELECT 1 FROM kennungen WHERE verborgen = 1 AND id IN (SELECT value FROM json_each(?))", (liste,)).fetchone():
        return True  # auch ohne Person: Sonst sähe Claude neue Unterhaltungen mit ihr
    unterhaltungen = [z[0] for z in db.execute(
        "SELECT unterhaltung_id FROM beteiligte WHERE kennung_id IN (SELECT value FROM json_each(?))", (liste,))]
    if any(db.execute(sql, {"u": u}).fetchone() for u in unterhaltungen for sql in bestand._WISSEN):
        return True
    if person is None:
        return False
    # Die höchste Nummer bekäme die nächste neue Person, und was sich andere Stellen dazu merken, träfe die falsche (wie in
    # `bestand.pruefen`): Sie bleibt, bis es eine neuere Person gibt. Wen Claude nicht sieht, der bleibt, damit nichts sichtbar wird.
    if (db.execute("SELECT MAX(id) FROM personen").fetchone()[0] == person
            or db.execute("SELECT 1 FROM verborgene_personen WHERE id = ?", (person,)).fetchone()):
        return True
    zeile = speicher._selbst_entstanden(person)
    if (zeile is None or zeile["sofort_melden"] is not None
            or db.execute("SELECT 1 FROM kennungen WHERE person_id = ? AND id NOT IN (SELECT value FROM json_each(?))", (person, liste)).fetchone()
            or db.execute("SELECT 1 FROM stilprofile WHERE person_id = ? AND coalesce(aenderung, '') != ''", (person,)).fetchone()
            or db.execute("SELECT 1 FROM verlauf WHERE gegenstand = 'person' AND gegenstand_id = ? AND wer = 'ich'"
                          " AND art != 'vorschlag_verworfen'", (person,)).fetchone()):
        return True
    tabellen = [z[0] for z in db.execute("SELECT name FROM sqlite_master WHERE type = 'table'") if z[0] not in _GEHT_MIT]
    return any(db.execute(f'SELECT 1 FROM "{t}" WHERE "{f["from"]}" = ?', (person,)).fetchone()
               for t in tabellen for f in db.execute(f'PRAGMA foreign_key_list("{t}")').fetchall() if f["table"] == "personen")


def _abbild(db: sqlite3.Connection, person: int) -> dict:
    """Alles, was mit der Person geht, als Zeilen."""
    def zeilen(sql: str) -> list[dict]:
        return [dict(z) for z in db.execute(sql, {"p": person})]

    return {"personen": zeilen("SELECT * FROM personen WHERE id = :p"),
            "vorschlaege": zeilen("SELECT * FROM vorschlaege WHERE :p IN (person_a, person_b) ORDER BY id"),
            "vorschlag_belege": zeilen("SELECT b.* FROM vorschlag_belege b JOIN vorschlaege v ON v.id = b.vorschlag_id"
                                       " WHERE :p IN (v.person_a, v.person_b)"),
            # Woran `zuruecknehmen` erkennt, dass eine Nummer noch dieselbe Person meint.
            "paare": zeilen("SELECT id, erstellt FROM personen WHERE id IN (SELECT person_a FROM vorschlaege WHERE :p IN (person_a, person_b)"
                            " UNION SELECT person_b FROM vorschlaege WHERE :p IN (person_a, person_b))"),
            "stilprofile": zeilen("SELECT * FROM stilprofile WHERE person_id = :p ORDER BY id"),
            "verlauf": zeilen("SELECT * FROM verlauf WHERE gegenstand = 'person' AND gegenstand_id = :p ORDER BY id")}


def pruefen(speicher: Speicher) -> dict:
    """Was `uebernehmen` täte, nur als Zahlen und ohne etwas zu ändern: {adressen, personen, vorschlaege, geblieben}."""
    gruppen = _gruppen(speicher)
    gehen = [(p, k) for p, k in gruppen if not _bleibt(speicher, p, k)]
    personen = json.dumps([p for p, _ in gehen if p is not None])
    return {"adressen": sum(len(k) for _, k in gehen), "personen": sum(p is not None for p, _ in gehen),
            "vorschlaege": speicher.db.execute("SELECT COUNT(*) FROM vorschlaege WHERE person_a IN (SELECT value FROM json_each(?1))"
                                               " OR person_b IN (SELECT value FROM json_each(?1))", (personen,)).fetchone()[0],
            "geblieben": sum(len(k) for _, k in gruppen) - sum(len(k) for _, k in gehen)}


def uebernehmen(speicher: Speicher) -> dict:
    """Macht die vorhandenen Zusatzadressen zu eigenen Adressen und löst ihre Personen auf, alles oder nichts. Ein zweiter Lauf ändert
    nichts. Antwort wie `pruefen`."""
    if not _gruppen(speicher):
        return {"adressen": 0, "personen": 0, "vorschlaege": 0, "geblieben": 0}
    with speicher._schreiben() as db:
        ergebnis = pruefen(speicher)
        for person, kennungen in _gruppen(speicher):
            if _bleibt(speicher, person, kennungen):
                continue
            zeilen = _abbild(db, person) if person is not None else {}
            staende = [dict(db.execute("SELECT id, person_id, stand FROM kennungen WHERE id = ?", (k,)).fetchone()) for k in kennungen]
            db.executemany("UPDATE kennungen SET eigen = 1, person_id = NULL, stand = '' WHERE id = ?", [(k,) for k in kennungen])
            if person is not None:  # wie bei `eigene_kennung_anlegen`: Der Verlauf geht mit, die Nummer kann neu vergeben werden
                db.execute("DELETE FROM verlauf WHERE gegenstand = 'person' AND gegenstand_id = ?", (person,))
                db.execute("DELETE FROM personen WHERE id = ?", (person,))
            speicher._vermerken("dienst", "kennung", kennungen[0], UEBERNOMMEN, kennungen=kennungen, staende=staende, zeilen=zeilen)
    return ergebnis


def _einsetzen(speicher: Speicher, tabelle: str, zeile: dict, **anders) -> int | None:
    """Setzt eine Zeile wieder ein, mit ihrer Nummer, wenn die noch frei ist. Antwort: ihre Nummer, nichts, wenn es sie schon gibt."""
    db, werte = speicher.db, zeile | anders
    if "id" in werte and db.execute(f"SELECT 1 FROM {tabelle} WHERE id = ?", (werte["id"],)).fetchone():
        werte["id"] = speicher._nummer_neu(tabelle) if tabelle in NUMMERN_EINMALIG else None
    lauf = db.execute(f"INSERT OR IGNORE INTO {tabelle} ({', '.join(werte)}) VALUES ({', '.join('?' * len(werte))})", list(werte.values()))
    return lauf.lastrowid if lauf.rowcount else None


def zuruecknehmen(speicher: Speicher) -> dict:
    """Stellt alles wieder her, was `uebernehmen` aufgelöst hat; danach bleibt es dabei, auch nach dem nächsten Start. Ein Vorschlag mit
    einer Person, die es nicht mehr gibt, kommt nicht wieder. Antwort: {adressen, personen, vorschlaege}."""
    ergebnis = {"adressen": 0, "personen": 0, "vorschlaege": 0}
    with speicher._schreiben() as db:
        vermerke = [(z["gegenstand_id"], json.loads(z["angaben"])) for z in db.execute(
            "SELECT gegenstand_id, angaben FROM verlauf v WHERE gegenstand = 'kennung' AND art = ?1 AND NOT EXISTS (SELECT 1 FROM verlauf r"
            " WHERE r.gegenstand = 'kennung' AND r.gegenstand_id = v.gegenstand_id AND r.art = ?2 AND r.id > v.id) ORDER BY id",
            (UEBERNOMMEN, ZURUECK)).fetchall()]
        # Erst alle Personen: Ein Vorschlag braucht beide. Eine inzwischen neu vergebene Nummer wird umgeschrieben; weil auch zwei
        # Abbilder dieselbe tragen können, gehört zur Nummer immer, wann die Person entstanden ist.
        wieder = {(z["id"], z["erstellt"]): _einsetzen(speicher, "personen", z) for _, a in vermerke for z in a["zeilen"].get("personen", ())}
        for erste, a in vermerke:
            neu = {z["id"]: wieder[z["id"], z["erstellt"]] for z in a["zeilen"].get("personen", ())}
            paare = {z["id"]: wieder.get((z["id"], z["erstellt"])) or next((n for (n,) in db.execute(
                "SELECT id FROM personen WHERE id = ? AND erstellt = ?", (z["id"], z["erstellt"]))), None) for z in a["zeilen"].get("paare", ())}
            for z in a["staende"]:
                db.execute("UPDATE kennungen SET eigen = 0, person_id = ?, stand = ? WHERE id = ?",
                           (neu.get(z["person_id"]), z["stand"], z["id"]))
            for z in a["zeilen"].get("verlauf", ()):
                _einsetzen(speicher, "verlauf", z, gegenstand_id=neu[z["gegenstand_id"]])
            for z in a["zeilen"].get("stilprofile", ()):
                _einsetzen(speicher, "stilprofile", z, person_id=neu[z["person_id"]])
            for z in a["zeilen"].get("vorschlaege", ()):
                if None in (paar := [paare.get(z[seite]) for seite in ("person_a", "person_b")]):
                    continue
                paar.sort()
                nummer = _einsetzen(speicher, "vorschlaege", z, person_a=paar[0], person_b=paar[1])
                if nummer is None:
                    continue
                ergebnis["vorschlaege"] += 1
                db.executemany("INSERT INTO vorschlag_belege (vorschlag_id, nachricht_id) SELECT ?, id FROM nachrichten WHERE id = ?",
                               [(nummer, b["nachricht_id"]) for b in a["zeilen"]["vorschlag_belege"] if b["vorschlag_id"] == z["id"]])
            speicher._vermerken("dienst", "kennung", erste, ZURUECK, kennungen=a["kennungen"])
            ergebnis["adressen"] += len(a["kennungen"])
        if vermerke:  # auch was nur vorerst blieb (höchste Nummer): Nach dem Zurücknehmen übernimmt kein Start mehr etwas davon
            for _, kennungen in _gruppen(speicher):
                speicher._vermerken("dienst", "kennung", kennungen[0], ZURUECK, kennungen=kennungen)
        ergebnis["personen"] = len(wieder)
    return ergebnis
