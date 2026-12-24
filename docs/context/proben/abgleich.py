"""Probe zur Erkundung (#25): Wie viele Personen aus Mails und Terminen passen nach Namen zu einem LinkedIn-Kontakt?

    python docs/context/proben/abgleich.py <Einstellungsdatei>

Von den Mails der letzten 24 Monate werden nur die Kopfzeilen geholt (EXAMINE und PEEK), Kalender und LinkedIn nur gelesen.
Alles bleibt im Arbeitsspeicher; ausgegeben werden nur Zahlen. Ein gleicher Name ist ein Vorschlag, kein Beweis: Wie oft er
trügt, misst dieses Programm nicht. Dieselbe Person mit zwei Adressen zählt einmal, wenn der Name gleich ist.
"""
from __future__ import annotations

import argparse
import collections
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import linkedin  # noqa: E402
import quellen  # noqa: E402
from inbox import einstellungen, mail, regeln  # noqa: E402
from inbox.abruf_mail import EINGANG, Gestoert, ImapPostfach, seit_datum  # noqa: E402

JE_ABRUF = 200
_BETEILIGT = re.compile(r'^(?:ATTENDEE|ORGANIZER)((?:;[^:;"]*(?:"[^"]*")?)*):mailto:(\S+)\s*$', re.M | re.I)
_CN = re.compile(r';CN=(?:"([^"]*)"|([^;:]*))', re.I)


@dataclass
class Adresse:
    namen: set[str] = field(default_factory=set)
    empfangen: bool = False
    gesendet: bool = False


Adressen = dict[str, Adresse]


# ---- Quellen -----------------------------------------------------------------------------------------------------

def koepfe(postfach: ImapPostfach, nummern: list[int], gesendet: bool) -> list[dict]:
    ergebnis = []
    for i in range(0, len(nummern), JE_ABRUF):
        menge = ",".join(map(str, nummern[i:i + JE_ABRUF]))
        for block in postfach._befehl("antwort", postfach.imap.uid, "FETCH", menge, "(UID BODY.PEEK[HEADER])"):
            if isinstance(block, tuple):
                ergebnis.append(mail.lesen(block[1], None, "", gesendet))
    return ergebnis


def aus_mails(zugang, jetzt: datetime, verbinden=None) -> tuple[Adressen, int]:
    """Adressen aus persönlichen Mails, nach derselben Regel, nach der im Dienst Personen entstehen."""
    adressen: Adressen = collections.defaultdict(Adresse)
    zahl, postfach = 0, ImapPostfach(zugang, verbinden)
    try:
        postfach.anmelden()
        ordner_gesendet = postfach.ordner_gesendet()
        if ordner_gesendet is None:
            raise Gestoert("ordner_gesendet")
        for ordner, gesendet in ((EINGANG, False), (ordner_gesendet, True)):
            postfach.oeffnen(ordner)
            for roh in koepfe(postfach, postfach.nummern(0, seit_datum(jetzt, quellen.RUECKBLICK)), gesendet):
                zahl += 1
                absender = [] if gesendet or "von" not in roh else [roh["von"]]
                for k in absender + roh.get("an", []):
                    if regeln.person_entsteht(roh["unterhaltung"]["art"], "mail", k["wert"], False, "", False):
                        a = adressen[k["wert"]]
                        a.namen.add(k["name"])
                        a.gesendet |= gesendet
                        a.empfangen |= k in absender
        postfach.abmelden()
    finally:
        postfach.trennen()
    return dict(adressen), zahl


def aus_terminen(kalender, jetzt: datetime) -> tuple[Adressen, list[str]]:
    """Beteiligte mit Mailadresse und die Titel der Termine."""
    adressen: Adressen = collections.defaultdict(Adresse)
    text = re.sub(r"\r?\n[ \t]", "", "\n".join(quellen.ical_texte(kalender, jetzt))).replace("\r", "")
    titel = []
    for termin in re.findall(r"^BEGIN:VEVENT$(.*?)^END:VEVENT$", text, re.M | re.S):
        titel += re.findall(r"^SUMMARY[^:\n]*:(.*)$", termin, re.M)[:1]
        for angaben, adresse in _BETEILIGT.findall(termin):
            try:
                adresse = regeln.mailadresse_lesen(adresse)
            except regeln.Fehler:
                continue
            name = _CN.search(angaben)
            if not regeln.automatischer_absender("mail", adresse):
                adressen[adresse].namen.add((name.group(1) or name.group(2) or "") if name else "")
    return dict(adressen), [t.replace("\\,", ",").replace("\\;", ";").replace("\\n", " ") for t in titel]


# ---- Abgleich ----------------------------------------------------------------------------------------------------

def _locker(schluessel: str) -> frozenset[str]:
    """Wörter des Namens; „Mueller“ gilt wie „Müller“ (dessen Schlüssel „muller“ ist)."""
    return frozenset(re.sub(r"([aou])e", r"\1", w) for w in schluessel.split())


class Kontakte:
    def __init__(self, eintraege: list[dict]):
        self.genau, self.woerter = collections.defaultdict(set), collections.defaultdict(set)
        self.locker: dict[int, frozenset[str]] = {}
        for nr, e in enumerate(eintraege):
            schluessel = regeln.namensschluessel(linkedin._voller_name(e))
            if schluessel:
                self.genau[schluessel].add(nr)
                self.locker[nr] = _locker(schluessel)
                for wort in self.locker[nr]:
                    self.woerter[wort].add(nr)

    def aehnlich(self, schluessel: str) -> set[int]:
        """Kontakte, bei denen ein Name ganz im anderen steckt (zweiter Vorname, Doppelname, Zusatz)."""
        gesucht = _locker(schluessel)
        if len(gesucht) < 2:
            return set()
        nahe = set().union(*(self.woerter.get(w, set()) for w in gesucht))
        return {n for n in nahe if len(self.locker[n]) >= 2 and (self.locker[n] <= gesucht or gesucht <= self.locker[n])}

    def in_titel(self, titel: str) -> bool:
        woerter = _locker(regeln.namensschluessel(titel))
        nahe = set().union(*(self.woerter.get(w, set()) for w in woerter))
        return any(len(self.locker[n]) >= 2 and self.locker[n] <= woerter for n in nahe)


def _name_aus_adresse(adresse: str) -> str:
    """„vorname.nachname@…“ nennt den Namen auch ohne Anzeigenamen."""
    teile = re.split(r"[._]", adresse.split("@")[0].split("+")[0])
    return regeln.namensschluessel(" ".join(teile)) if len(teile) >= 2 and all(len(t) > 1 for t in teile) else ""


def zusammenlegen(teile: list[Adressen]) -> Adressen:
    alle: Adressen = collections.defaultdict(Adresse)
    for adressen in teile:
        for wert, a in adressen.items():
            z = alle[wert]
            z.namen |= a.namen
            z.gesendet |= a.gesendet
            z.empfangen |= a.empfangen
    return dict(alle)


def abgleichen(adressen: Adressen, kontakte: Kontakte, eigene: set[str], ich: str) -> dict:
    """Zahlen für alle Personen und für die, mit denen es Mails in beide Richtungen gibt."""
    personen: dict[str, dict] = {}
    for wert, a in adressen.items():
        namen = {s for s in map(regeln.namensschluessel, a.namen) if s}
        if wert in eigene or (ich and ich in namen):
            continue
        person = personen.setdefault(min(namen) if namen else wert, {"namen": set(), "adressen": set(), "gesendet": False, "empfangen": False})
        person["namen"] |= namen
        person["adressen"].add(wert)
        person["gesendet"] |= a.gesendet
        person["empfangen"] |= a.empfangen

    def stufe(p: dict) -> str:
        namen, aus_adresse = p["namen"], False
        if not namen:
            namen, aus_adresse = {s for s in map(_name_aus_adresse, p["adressen"]) if s}, True
        if not namen:
            return "ohne_vollen_namen"
        genau = set().union(*(kontakte.genau.get(s, set()) for s in namen))
        if genau:
            return "mehrdeutig" if len(genau) > 1 else "genau_ueber_adresse" if aus_adresse else "genau"
        return {0: "kein_kontakt", 1: "aehnlich"}.get(len(set().union(*map(kontakte.aehnlich, namen))), "mehrdeutig")

    def zaehlen(auswahl: list[dict]) -> dict:
        zahlen = collections.Counter(map(stufe, auswahl))
        stufen = ("genau", "genau_ueber_adresse", "aehnlich", "mehrdeutig", "kein_kontakt", "ohne_vollen_namen")
        return {"personen": len(auswahl), **{s: zahlen[s] for s in stufen}}

    return {"alle": zaehlen(list(personen.values())),
            "beide_richtungen": zaehlen([p for p in personen.values() if p["gesendet"] and p["empfangen"]])}


# ---- Ablauf ------------------------------------------------------------------------------------------------------

def _versuch(messung, *angaben):
    """(Ergebnis, „“) oder (nichts, Grund). Von einem Fehler kommt nur die Art heraus; sein Text könnte Inhalte enthalten."""
    try:
        return messung(*angaben), ""
    except (Gestoert, quellen.KalenderFehler, linkedin.LinkedInFehler) as f:
        return None, f.grund
    except Exception as f:  # noqa: BLE001
        return None, type(f).__name__


def _linkedin_lesen(token: str) -> tuple[Kontakte, str]:
    kontakte, profil = linkedin.bestand(token, "CONNECTIONS")[0], linkedin.bestand(token, "PROFILE")[0]
    return Kontakte(kontakte), regeln.namensschluessel(linkedin._voller_name(profil[0])) if profil else ""


def messen(werte: dict[str, str], jetzt: datetime | None = None, verbinden=None) -> dict:
    jetzt, token = jetzt or datetime.now(timezone.utc), werte.get(linkedin.SCHLUESSEL, "")
    postfaecher, kalender = einstellungen.laden(werte).postfaecher, quellen.kalender_laden(werte)
    with ThreadPoolExecutor(max_workers=8) as faeden:
        li = faeden.submit(_versuch, _linkedin_lesen, token)
        aenderungen = faeden.submit(_versuch, lambda: linkedin.aenderungen_zaehlen(linkedin.aenderungen(token, jetzt)))
        mails = [faeden.submit(_versuch, aus_mails, p, jetzt, verbinden) for p in postfaecher]
        termine = [faeden.submit(_versuch, aus_terminen, k, jetzt) for k in kalender]
    gestoert = {n: grund for n, f in [("LinkedIn", li), ("Änderungen", aenderungen), *((f"Postfach {i}", f) for i, f in enumerate(mails, 1)),
                                    *((f"Kalender {i}", f) for i, f in enumerate(termine, 1))] if (grund := f.result()[1])}
    ergebnis: dict = {"gestoert": gestoert, "Änderungen": aenderungen.result()[0]}
    if li.result()[0] is None:
        return ergebnis
    kontakte, ich = li.result()[0]
    eigene = {a.lower() for p in postfaecher for a in p.adressen}
    aus_mail = [f.result()[0] for f in mails if f.result()[0]]
    aus_kalender = [f.result()[0] for f in termine if f.result()[0]]
    titel = [t for _, liste in aus_kalender for t in liste]
    return ergebnis | {
        "Kontakte": {"mit_vollem_namen": len(kontakte.locker), "verschiedene_namen": len(kontakte.genau)},
        "Mails": {"gelesen": sum(z for _, z in aus_mail), **abgleichen(zusammenlegen([a for a, _ in aus_mail]), kontakte, eigene, ich)},
        "Termine": {"beteiligte": abgleichen(zusammenlegen([a for a, _ in aus_kalender]), kontakte, eigene, ich)["alle"],
                    "titel": len(titel), "titel_nennt_kontakt": sum(map(kontakte.in_titel, titel))}}


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("datei", type=Path)
    werte = quellen.datei_lesen(p.parse_args().datei)
    if not werte.get(linkedin.SCHLUESSEL):
        raise SystemExit("Kein LinkedIn-Zugang eingetragen.")
    for name, zahlen in messen(werte).items():
        print(name, zahlen, sep="\n  ")
