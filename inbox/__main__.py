"""Start des Dienstes: python -m inbox. Die Einstellungen kommen aus der Umgebung (betrieb/einstellungen.beispiel).

Zugänge für den Konnektor, bis die Web-App sie zeigt: python -m inbox zugang anlegen "<Bezeichnung>" | liste | widerrufen <Nummer>.
`python -m inbox morgen [auswerten]` ist die Morgen-Sitzung (inbox/morgen.py), `python -m inbox eingang [sammeln|auswerten]` der Eingangslauf (inbox/eingang.py).
`python -m inbox bestand pruefen|entfernen|zurueckholen` nimmt automatischen Bestand heraus (#718, docs/betrieb.md).
`python -m inbox zusatzadressen pruefen|zuruecknehmen` zählt und löst die Übernahme eigener Zusatzadressen (#368, docs/betrieb.md).
`python -m inbox mitteilung probe` sendet eine Probe an alle angemeldeten Geräte (#26).
`python -m inbox geraeteprotokoll [Tage]` zeigt den Fahrtenschreiber der Web-App (#444, nur Technik, 7 Tage).
`python -m inbox code` stellt auf dem Server einen Code zum Koppeln eines Geräts aus (der erste geht nur so)."""
import asyncio
import json
import logging
import sqlite3
import sys
from datetime import datetime, timezone

from aiohttp import web

from . import bestand, eingang, geraeteprotokoll, morgen, texte, zusatzadressen
from .anmeldung import CODE_GILT, Anmeldung
from .dienst import app_bauen
from .einstellungen import laden
from .mitteilungen import Mitteilungen
from .regeln import Fehler
from .speicher import Speicher


def _zugang_befehl(speicher: Speicher, angaben: list[str]) -> str:
    """Führt einen Befehl `zugang …` aus und gibt die Ausgabe zurück. Den Schlüssel zeigt nur `anlegen`, genau einmal."""
    t = lambda name, /, **werte: texte.text(texte.VORGABE, name, **werte)  # noqa: E731
    if len(angaben) == 2 and angaben[0] == "anlegen":
        nummer, schluessel = speicher.zugang_anlegen("schluessel", angaben[1])
        return t("betrieb.zugang_angelegt", nummer=nummer, schluessel=schluessel)
    if angaben == ["liste"]:
        zeilen = [t("betrieb.zugang_zeile", nummer=z["id"], bezeichnung=z["bezeichnung"], angelegt=z["angelegt"],
                    zuletzt=z["zuletzt"] or t("betrieb.zugang_nie"),
                    widerrufen=t("betrieb.zugang_widerrufen_am", zeit=z["widerrufen"]) if z["widerrufen"] else "")
                  for z in speicher.zugaenge()]
        return "\n".join(zeilen) or t("betrieb.zugang_keine")
    if len(angaben) == 2 and angaben[0] == "widerrufen" and angaben[1].isascii() and angaben[1].isdigit():
        speicher.zugang_widerrufen(int(angaben[1]))
        return t("betrieb.zugang_widerrufen", nummer=int(angaben[1]))
    raise SystemExit(t("betrieb.zugang_aufruf"))


def zugang(angaben: list[str], befehl=_zugang_befehl) -> None:
    try:
        speicher = Speicher(laden().daten)
    except Fehler as f:
        raise SystemExit(texte.text(texte.VORGABE, "fehler." + f.code, **f.angaben)) from None
    except sqlite3.Error:
        raise SystemExit(texte.text(texte.VORGABE, "betrieb.daten")) from None
    try:
        print(befehl(speicher, angaben))
    except Fehler as f:
        raise SystemExit(texte.text(texte.VORGABE, "fehler." + f.code, **f.angaben)) from None
    finally:
        speicher.schliessen()


def _herkunft_befehl(speicher: Speicher, angaben: list[str]) -> str:
    """`herkunft buchungslink`: die Regel Buchungslink über den Bestand (#451); Ausgabe nur Zahlen."""
    if angaben != ["buchungslink"]:
        raise Fehler("eingabe")
    x = speicher.buchungslinks_bewerten()
    return texte.text(texte.VORGABE, "betrieb.herkunft_buchungslink", termine=x["termine"], neu=x["neu"],
                      vorher=x["unbekannt_vorher"], nachher=x["unbekannt_nachher"])


def _zusatzadressen_befehl(speicher: Speicher, angaben: list[str]) -> str:
    """`zusatzadressen pruefen | zuruecknehmen` (#368, docs/betrieb.md); Ausgabe nur Zahlen. Übernommen wird beim Start des Dienstes."""
    if angaben not in (["pruefen"], ["zuruecknehmen"]):
        raise Fehler("eingabe")
    return texte.text(texte.VORGABE, "betrieb.zusatzadressen_" + angaben[0], **getattr(zusatzadressen, angaben[0])(speicher))


def herkunft(angaben: list[str]) -> None:
    try:
        speicher = Speicher(laden().daten)
    except Fehler as f:
        raise SystemExit(texte.text(texte.VORGABE, "fehler." + f.code, **f.angaben)) from None
    except sqlite3.Error:
        raise SystemExit(texte.text(texte.VORGABE, "betrieb.daten")) from None
    try:
        print(_herkunft_befehl(speicher, angaben))
    except Fehler as f:
        raise SystemExit(texte.text(texte.VORGABE, "fehler." + f.code, **f.angaben)) from None
    finally:
        speicher.schliessen()


def code() -> None:
    """Gibt einen neuen Kopplungs-Code aus; gespeichert wird nur sein Prüfwert."""
    try:
        einstellungen = laden()
        speicher = Speicher(einstellungen.daten)
    except Fehler as f:
        raise SystemExit(texte.text(texte.VORGABE, "fehler." + f.code, **f.angaben)) from None
    except sqlite3.Error:
        raise SystemExit(texte.text(texte.VORGABE, "betrieb.daten")) from None
    try:
        neu = Anmeldung(speicher, einstellungen.adresse).code_ausstellen()
    finally:
        speicher.schliessen()
    print(texte.text(texte.VORGABE, "betrieb.code", code=neu["code"], bis=neu["bis"], minuten=CODE_GILT.seconds // 60,
                     adresse=einstellungen.adresse))


def geraetelog(angaben: list[str]) -> None:
    """`geraeteprotokoll [Tage]`: eine Zeile je Eintrag, älteste zuerst: Zeit (UTC), Gerät (Kurzform), Art, Felder. Nur Technik."""
    tage = int(angaben[0]) if len(angaben) == 1 and angaben[0].isascii() and angaben[0].isdigit() else geraeteprotokoll.TAGE
    try:
        speicher = Speicher(laden().daten)
    except Fehler as f:
        raise SystemExit(texte.text(texte.VORGABE, "fehler." + f.code, **f.angaben)) from None
    except sqlite3.Error:
        raise SystemExit(texte.text(texte.VORGABE, "betrieb.daten")) from None
    try:
        jetzt = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        for z in speicher.geraeteprotokoll(tage, jetzt):
            zeit = datetime.fromtimestamp(z["t"] / 1000, timezone.utc).strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]
            felder = " ".join(f"{k}={v}" for k, v in json.loads(z["daten"]).items())
            print(f"{zeit} {z['geraet'][:8]} {z['art']}{' ' + felder if felder else ''}")
    finally:
        speicher.schliessen()


MITTEILUNG_SENDER = None  # in Tests der Ersatz für den Versand


def mitteilung(angaben: list[str]) -> int:
    """`mitteilung probe`: sendet eine Probe an alle Geräte mit Abo. Ausgang 0 nur, wenn sie angenommen wurde."""
    t = lambda name, /, **werte: texte.text(texte.VORGABE, name, **werte)  # noqa: E731
    if angaben != ["probe"]:
        raise SystemExit(t("betrieb.mitteilung_aufruf"))
    try:
        einstellungen = laden()
        speicher = Speicher(einstellungen.daten)
    except Fehler as f:
        raise SystemExit(texte.text(texte.VORGABE, "fehler." + f.code, **f.angaben)) from None
    except sqlite3.Error:
        raise SystemExit(t("betrieb.daten")) from None
    try:
        ergebnis = asyncio.run(Mitteilungen(speicher, einstellungen.adresse, sender=MITTEILUNG_SENDER).senden("probe"))
    finally:
        speicher.schliessen()
    if ergebnis["grund"]:
        print(t("betrieb.mitteilung_probe_" + ergebnis["grund"]))
        return 1
    print(t("betrieb.mitteilung_probe_gesendet", gesendet=ergebnis["gesendet"], entfernt=ergebnis["entfernt"], fehler=ergebnis["fehler"]))
    return 0 if ergebnis["gesendet"] else 1


def morgen_sitzung(angaben: list[str]) -> int:
    """Die Morgen-Sitzung (Issue #24); Ausgang 0 nur, wenn ein Überblick abgelegt wurde."""
    try:
        return morgen.kommando(angaben, laden())
    except Fehler as f:
        raise SystemExit(texte.text(texte.VORGABE, "fehler." + f.code, **f.angaben)) from None


def eingangslauf(angaben: list[str]) -> int:
    """Der Eingangslauf (Issue #292); Ausgang 0, wenn nichts misslang."""
    try:
        return eingang.kommando(angaben, laden())
    except Fehler as f:
        raise SystemExit(texte.text(texte.VORGABE, "fehler." + f.code, **f.angaben)) from None


def main() -> None:
    if sys.argv[1:2] == ["zugang"]:
        return zugang(sys.argv[2:])
    if sys.argv[1:2] == ["herkunft"]:
        return herkunft(sys.argv[2:])
    if sys.argv[1:2] == ["zusatzadressen"]:
        return zugang(sys.argv[2:], _zusatzadressen_befehl)
    if sys.argv[1:2] == ["bestand"]:
        return zugang(sys.argv[2:], bestand.kommando)
    if sys.argv[1:2] == ["morgen"]:
        raise SystemExit(morgen_sitzung(sys.argv[2:]))
    if sys.argv[1:2] == ["eingang"]:
        raise SystemExit(eingangslauf(sys.argv[2:]))
    if sys.argv[1:2] == ["geraeteprotokoll"]:
        return geraetelog(sys.argv[2:])
    if sys.argv[1:2] == ["mitteilung"]:
        raise SystemExit(mitteilung(sys.argv[2:]))
    if sys.argv[1:2] == ["messen"]:  # Abrufe der Web-App auf einer Kopie der Datenbank messen (#450)
        from .messung import main as messen
        raise SystemExit(messen(sys.argv[2:]))
    if sys.argv[1:] == ["code"]:
        return code()
    if sys.argv[1:]:
        raise SystemExit(texte.text(texte.VORGABE, "betrieb.aufruf"))
    try:
        einstellungen = laden()
        app = app_bauen(einstellungen)
    except Fehler as f:
        raise SystemExit(texte.text(texte.VORGABE, "fehler." + f.code, **f.angaben)) from None
    except sqlite3.Error:
        raise SystemExit(texte.text(texte.VORGABE, "betrieb.daten")) from None
    # Protokolle des Dienstes enthalten nie Inhalte von Nachrichten. Darum kein Zugriffslog (Adressen enthalten
    # Suchwörter), und die Bibliothek schweigt: Sie schriebe bei fehlerhaften Anfragen deren rohe Zeilen mit, samt
    # Suchwort oder Schlüssel. Unerwartete Fehler meldet der Dienst selbst, nur mit ihrer Art (inbox.dienst).
    logging.getLogger("aiohttp.server").disabled = True
    logging.getLogger("aiohttp.web").disabled = True
    logging.basicConfig(level=logging.WARNING, format="%(asctime)s %(name)s %(message)s")
    web.run_app(app, host=einstellungen.host, port=einstellungen.port, access_log=None)


if __name__ == "__main__":
    main()
