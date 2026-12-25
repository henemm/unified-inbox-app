"""Schnappschuss für den Vorrat der Web-App: die letzten 30 Tage in einem Stück (Issue #56, Paket 4f-2).

Nur lesend und nur über die Methoden des Speichers, die auch die übrigen Seiten benutzen; es gibt hier keine zweite
Stelle für Handlungen. Der Vorrat wird beim Gerät ersetzt, nicht nachgezogen: Was auf dem Dienst gelöscht ist (Person
vergessen, geleerte Gruppen), fehlt deshalb einfach im nächsten Schnappschuss. Voraussetzung dafür ist, dass der Stand
bei beiden Löschungen weiterzählt; das tut jede wirksame Änderung (`Speicher._schreiben`).
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from . import regeln
from .speicher import ABSCHNITT_HOECHSTENS, Speicher

TAGE_ZURUECK = 30  # so weit reicht der Vorrat
TAGE_VORAUS = 14  # Termine: so weit voraus zeigt die Seite Termine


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


def schnappschuss(speicher: Speicher, jetzt: str | None = None) -> dict:
    """Alles, was ein Gerät für die letzten 30 Tage braucht. Nicht darin: Einstellungen, Zugänge, Geräte, Kopplungscodes.
    „Nicht für Claude“ gehört dem Betreiber und liegt deshalb im Vorrat. `jetzt` nur für Proben."""
    jetzt = regeln.zeitpunkt_lesen(jetzt) if jetzt else datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    stand = speicher.stand()  # zuerst: Ändert sich währenddessen etwas, fragt das Gerät beim nächsten Mal erneut
    ab = datetime.fromisoformat(jetzt[:-1] + "+00:00").astimezone(speicher.zeitzone).date()
    seit = regeln.offen_seit(jetzt, TAGE_ZURUECK)
    # Über den Eingang: dieselben Unterhaltungen seit `seit`, dazu `wartet_auf_dich` nach dessen Regel (#57).
    unterhaltungen = _alle(speicher.eingang, "unterhaltungen", tage=TAGE_ZURUECK, jetzt=jetzt)
    for u in unterhaltungen:
        u["nachrichten"] = _nachrichten(speicher, u["id"], seit)
        u["einordnungen"] = speicher.einordnungen_zur_seite(u["id"])
    personen = [{"person": speicher.person(n), "verlauf": _alle(lambda **a: speicher.verlauf(n, **a), "eintraege")}
                for n in speicher.personen_in([u["id"] for u in unterhaltungen])]
    termine = speicher.termine((ab - timedelta(days=TAGE_ZURUECK)).isoformat(), (ab + timedelta(days=TAGE_VORAUS)).isoformat())
    return {"stand": stand, "unterhaltungen": unterhaltungen, "personen": personen, "termine": termine,
            "heute": speicher.heute(jetzt=jetzt),
            "ueberblick": {"ueberblick": speicher.ueberblick(ausfuehrlich=True), "ausnahmen": speicher.ausnahmen()}}
