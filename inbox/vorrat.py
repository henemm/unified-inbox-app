"""Schnappschuss für den Vorrat der Web-App: die letzten 30 Tage in einem Stück (Issue #56, Paket 4f-2).

Nur lesend und nur über die Methoden des Speichers, die auch die übrigen Seiten benutzen; es gibt hier keine zweite
Stelle für Handlungen. Der Vorrat wird beim Gerät ersetzt, nicht nachgezogen: Was auf dem Dienst gelöscht ist (Person
vergessen, geleerte Gruppen), fehlt deshalb einfach im nächsten Schnappschuss. Voraussetzung dafür ist, dass der Stand
bei beiden Löschungen weiterzählt; das tut jede wirksame Änderung (`Speicher._schreiben`).
"""
from __future__ import annotations

import asyncio
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

from . import regeln
from .speicher import ABSCHNITT_HOECHSTENS, Speicher

TAGE_ZURUECK = 30  # so weit reicht der Vorrat
TAGE_VORAUS = 14  # Termine: so weit voraus zeigt die Seite Termine
FORMAT = 7  # Form des Schnappschusses (#58, 3: Verlauf je Person #380, 4: ohne „heute“ #421, 5: `kontakt_rang` #652, 6: `inbox_bleibt` #716, 7: LinkedIn bleibt #749); ein Vorrat in anderer Form wird beim Abgleich ganz neu geladen
OFFEN = ("wartet_auf_mich", "ich_warte")


def _alle(abschnitt, schluessel: str, **angaben) -> list[dict]:
    """Blättert einen Abschnitt-Aufruf des Speichers bis zum Ende durch."""
    liste, marke = [], None
    while True:
        seite = abschnitt(vor=marke, anzahl=ABSCHNITT_HOECHSTENS, **angaben)
        liste += seite[schluessel]
        marke = seite["weiter"]
        if not marke:
            return liste


def _nachrichten(speicher: Speicher, unterhaltung: int, seit: str) -> list[dict]:
    """Die Nachrichten ab `seit`, älteste zuerst; der Speicher liefert abschnittsweise die jüngsten zuerst."""
    liste, marke = [], None
    while True:
        seite = speicher.nachrichten(unterhaltung, vor=marke, anzahl=ABSCHNITT_HOECHSTENS)
        liste = seite["nachrichten"] + liste
        marke = seite["weiter"]
        if not marke or seite["nachrichten"][0]["zeit"] < seit:
            return [n for n in liste if n["zeit"] >= seit]


def _ids(liste: list[dict]) -> list[int]:
    return [x["id"] for x in liste]


def _person(speicher: Speicher, n: int, liste: dict, jetzt: str) -> dict:
    """Eine Person für den Vorrat (#58): dazu ihre Zeile der Seite Personen samt Stelle (`rang`, `kontakt_rang` für die Suche), die Nummern ihrer
    Unterhaltungen und der offenen (nach den Regeln des Speichers, nicht im Browser nachgebaut) und „Wer ist das?“."""
    nummern = speicher.nummern_der_person(n, jetzt)  # nur die Nummern, ohne jede Zeile aufzubauen (#432)
    return {"person": speicher.person(n), "verlauf": _alle(lambda **a: speicher.verlauf(n, **a), "eintraege"), "liste": liste[n],
            "unterhaltungen": nummern["unterhaltungen"], "offen": nummern["offen"],
            "nachschlagen": speicher.nachschlagen_vorschlag(n)}


def _termin(speicher: Speicher, termin_id: int, jetzt: str) -> dict:
    """Ein Termin wie auf der Seite Termin (Kontakt je Teilnehmer); `offen` nur als Nummern, die Unterhaltungen liegen schon im Vorrat."""
    termin = speicher.termin(termin_id, jetzt)
    return {**termin, "offen": {w: _ids(termin["offen"][w]) for w in OFFEN}}


def schnappschuss(speicher: Speicher, jetzt: str | None = None) -> dict:
    """Alles, was ein Gerät für die letzten 30 Tage braucht. Nicht darin: Einstellungen, Zugänge, Geräte, Kopplungscodes.
    „Nicht für Claude“ gehört dem Betreiber und liegt deshalb im Vorrat. `jetzt` nur für Proben.
    In einem Abruf des Speichers wie die Bereiche (#447): Was er je Unterhaltung erfragt (Verlauf, Zeile), fragt er einmal (#432)."""
    with speicher._ein_abruf():  # noqa: SLF001
        return _schnappschuss(speicher, jetzt)


def _schnappschuss(speicher: Speicher, jetzt: str | None) -> dict:
    jetzt = regeln.zeitpunkt_lesen(jetzt) if jetzt else datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    stand = speicher.stand()  # zuerst: Ändert sich währenddessen etwas, fragt das Gerät beim nächsten Mal erneut
    ab = datetime.fromisoformat(jetzt[:-1] + "+00:00").astimezone(speicher.zeitzone).date()
    seit = regeln.offen_seit(jetzt, TAGE_ZURUECK)
    # Über den Eingang: dieselben Unterhaltungen seit `seit`, dazu `wartet_auf_dich` nach dessen Regel (#57).
    unterhaltungen = _alle(speicher.eingang, "unterhaltungen", tage=TAGE_ZURUECK, jetzt=jetzt)
    verlaeufe: dict[int, dict] = {}  # je Person nur einmal berechnet, gilt für alle ihre Unterhaltungen (#380)
    for u in unterhaltungen:
        v = verlaeufe.get(u["id"]) or speicher.personenverlauf(u["id"])
        u["verlauf"] = v
        if v["person"]:
            verlaeufe.update({x["id"]: v for x in v["unterhaltungen"]})
        u["nachrichten"] = _nachrichten(speicher, u["id"], seit)
        u["einordnungen"] = speicher.einordnungen_zur_seite(u["id"])
    # Der Eingang führt einen Verlauf als eine Zeile (#382); ohne Netz soll aber jede seiner Unterhaltungen aufgehen (Link, Person).
    # Die übrigen liegen deshalb mit im Vorrat, als `im_verlauf` markiert: Eingang, Bereiche und Zählung überspringen sie.
    vorhanden = {u["id"] for u in unterhaltungen}
    for u in list(unterhaltungen):
        for x in u["verlauf"]["unterhaltungen"]:
            if x["id"] not in vorhanden:
                vorhanden.add(x["id"])
                if x["letzte_zeit"] < seit:
                    continue  # nichts außerhalb der 30 Tage; vor dem Aufbau geprüft, an der Instanz die meisten (#432)
                m = {**speicher.unterhaltung(x["id"], wartet=u["wartet_auf_dich"]), "im_verlauf": True}
                m["verlauf"] = u["verlauf"]
                m["nachrichten"] = _nachrichten(speicher, x["id"], seit)
                m["einordnungen"] = speicher.einordnungen_zur_seite(x["id"])
                unterhaltungen.append(m)
    geschuetzt = speicher._inbox_geschuetzt()  # noqa: SLF001 – ohne Netz gilt derselbe Schutz wie im Dienst (#716)
    for u in unterhaltungen:
        u["inbox_bleibt"] = not u.get("im_verlauf") and speicher.inbox_bleibt(u["id"], geschuetzt, jetzt)
    kontakt = {x["id"]: rang for rang, x in enumerate(speicher.personen_liste(nach_kontakt=True))}
    liste = {x["id"]: {**x, "rang": rang, "kontakt_rang": kontakt[x["id"]]} for rang, x in enumerate(speicher.personen_liste())}
    personen = [_person(speicher, n, liste, jetzt) for n in speicher.personen_in([u["id"] for u in unterhaltungen])]
    termine = [_termin(speicher, x["id"], jetzt)
               for x in speicher.termine((ab - timedelta(days=TAGE_ZURUECK)).isoformat(), (ab + timedelta(days=TAGE_VORAUS)).isoformat())]
    return {"stand": stand, "format": FORMAT, "unterhaltungen": unterhaltungen, "personen": personen, "termine": termine,
            "ueberblick": {"ueberblick": speicher.ueberblick(ausfuehrlich=True), "ausnahmen": speicher.ausnahmen(), "heute": speicher.tag_heute()}}


class Rechner:
    """Rechnet den Vorrat auf einer eigenen Lesekopie der Datenbank in einem eigenen Thread, damit der Dienst währenddessen
    weiter antwortet (#414): Der Vorrat braucht auf einer echten Instanz Sekunden bis Minuten, und der Dienst bearbeitet seine
    Anfragen in einer Schleife. Gleichzeitige Anfragen teilen sich eine Rechnung; solange der Stand gleich bleibt, gilt das
    letzte Ergebnis. Ohne Lesekopie (Datenbank im Arbeitsspeicher) wird wie früher gleich gerechnet."""

    def __init__(self, speicher: Speicher):
        self.speicher = speicher
        self.pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="vorrat")
        self.leser: Speicher | None = None
        self.laufend: asyncio.Future | None = None
        self.letzter: dict | None = None

    def _rechnen(self) -> dict:  # im Thread
        if self.leser is None:
            self.leser = self.speicher.lesekopie()
        return schnappschuss(self.leser)

    async def holen(self) -> dict:
        if self.letzter is not None and self.letzter["stand"] == self.speicher.stand():
            return self.letzter
        if not self.speicher.lesekopie_moeglich():
            return schnappschuss(self.speicher)
        if self.laufend is None or self.laufend.done():
            self.laufend = asyncio.get_running_loop().run_in_executor(self.pool, self._rechnen)
        ergebnis = await asyncio.shield(self.laufend)
        self.letzter = ergebnis
        return ergebnis

    async def schliessen(self) -> None:
        if self.laufend is not None and not self.laufend.done():
            await asyncio.gather(self.laufend, return_exceptions=True)
        if self.leser is not None:
            await asyncio.get_running_loop().run_in_executor(self.pool, self.leser.schliessen)
        self.pool.shutdown(wait=False)
