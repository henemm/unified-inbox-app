"""Messlauf der Zuordnung (#418, Teil von #426) am erfundenen Bestand aus #287 (`docs/artifacts/claude-beim-eingang/korpus.json`):
Wie viele neue Unterhaltungen kommen in den richtigen Vorgang? Drei Spalten: heute (Eingangslauf ohne Zuordnung), die Regel (gleiche
Person plus Bezug auf Betreff oder Anhang; die Nulllinie) und Claude mit Zuordnung (`claude -p`, Abo).

Aufruf (aus dem Ordner des Repos, mit installiertem `claude`):
    python tests/messlauf_zuordnung.py regel regel-locker  # nur Regeln, ohne Claude (locker: gemeinsames Wort, nicht im Dienst)
    python tests/messlauf_zuordnung.py heute neu       # die Claude-Spalten (je Unterhaltung ein Lauf, dauert)
Ergebnis (JSON) und Tabelle: Ausgabe; mit `--ausgabe DATEI` zusätzlich als JSON.

Der Bestand: je Thema des Korpus liegt ein Vorgang mit der ersten Unterhaltung des Themas; alle anderen Unterhaltungen der Themen und
zwölf Unterhaltungen ohne Thema, die ähnlich klingen (Umzug, Hafenstraße, Nordlicht, Angebot …), sind neu. Wahrheit: das Feld
„thema“ im Korpus. Ein falsches Zuordnen (anderer Vorgang oder Zuordnung ohne Thema) ist der schwere Fehler. Es berührt keine echten
Daten und räumt am Ende alles weg.
"""
import asyncio
import importlib.util
import json
import re
import socket
import sys
import tempfile
import threading
from datetime import datetime, timezone
from pathlib import Path

HIER = Path(__file__).resolve().parent
REPO = HIER.parent
sys.path.insert(0, str(REPO))

from aiohttp import web  # noqa: E402

from inbox import eingang, konnektor, regeln  # noqa: E402
from inbox.dienst import app_bauen  # noqa: E402
from inbox.einstellungen import Einstellungen  # noqa: E402
from inbox.regeln import Fehler  # noqa: E402
from inbox.speicher import Speicher  # noqa: E402

_spec = importlib.util.spec_from_file_location("korpus_messlauf", REPO / "docs/artifacts/claude-beim-eingang/messlauf.py")
korpus_modul = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(korpus_modul)

NAMEN = {"lindenhof": "Bauprojekt Lindenhof", "umzug-buero": "Büroumzug Hafenstraße 12", "kita-mila": "Kita-Platz Mila",
         "oma-70": "Omas 70. Geburtstag", "nordlicht": "Büroumbau Nordlicht Kanzlei", "steuer-2026": "Jahresabschluss 2026"}
AEHNLICH = re.compile(r"umzug|hafenstra|nordlicht|angebot|etage|büro|grundriss|vertrag|schlüssel|kartons", re.IGNORECASE)
ZUFALL_OHNE_THEMA = 0  # Unterhaltungen ohne Thema und ohne Ähnlichkeit: keine, die ähnlich klingenden sind die härtere Probe
JETZT = datetime(2027, 1, 12, 20, 0, tzinfo=timezone.utc)
ALT = "2027-01-12T10:00:00Z"


def auswahl() -> tuple[list[dict], dict, list[str]]:
    """(Unterhaltungen des Messlaufs, Wahrheit je Kennung, Kennungen der Starter)."""
    daten = korpus_modul.korpus()
    themen = {}
    for u in daten:
        if u["gold"].get("thema") in NAMEN:
            themen.setdefault(u["gold"]["thema"], []).append(u["id"])
    starter = [ids[0] for ids in themen.values()]
    aehnlich = [u["id"] for u in daten if not u["gold"].get("thema") and u["art"] == "direkt"
                and AEHNLICH.search(" ".join([u["titel"], *(n.get("betreff", "") + " " + n["text"] for n in u["nachrichten"])]))][:12]
    gewaehlt = {k for ids in themen.values() for k in ids} | set(aehnlich)
    wahrheit = {k: t for t, ids in themen.items() for k in ids}
    return [u for u in daten if u["id"] in gewaehlt], wahrheit, starter


def bestand(speicher: Speicher, daten: list[dict], wahrheit: dict, starter: list[str]):
    """Die Wegwerf-Datenbank: Korpus aufgenommen, je Thema ein Vorgang mit dem Starter. Antwort: ({Kennung: Unterhaltung}, {Vorgang: Thema})."""
    zuordnung = korpus_modul.aufnehmen(speicher, daten)
    speicher.db.execute("UPDATE nachrichten SET aufgenommen = ?", (ALT,))
    speicher.db.execute("INSERT INTO app_einstellungen (schluessel, wert, geaendert) VALUES ('eingang_seit', '2027-01-12T08:00:00Z', '2027-01-12T08:00:00Z')")  # der Eingangslauf läuft schon
    speicher.sichere_zusammenfuehren()  # gleiche Absender über Kanäle sind schon eine Person, bevor der Lauf beginnt
    vorgaenge = {}
    for kennung in starter:
        u = next(x for x in daten if x["id"] == kennung)
        eingehend = [n["db"] for n in u["nachrichten"] if n["von"] != "ich"]
        alle = [n["db"] for n in u["nachrichten"]]
        v = speicher.vorgang_anlegen(NAMEN[wahrheit[kennung]], eingehend[:1] or alle[:1], anlass="Bestand aus dem Eingang")["id"]
        for nummer in eingehend:
            speicher.extrakt_setzen(nummer, "Bestand: Teil des Vorgangs.", vorgang=v)
        auszug = re.sub(r"\s+", " ", next(n["text"] for n in u["nachrichten"] if n["db"] == (eingehend[:1] or alle[:1])[0]))[:400]
        speicher.akte_schreiben("vorgang", v, f"Stand: {NAMEN[wahrheit[kennung]]}, im Eingang begonnen.\nAnfang: {auszug}", eingehend[:1] or alle[:1])
        speicher.bewertung_setzen(zuordnung[kennung], {"kurzfassung": "Bestand.", "einschaetzung": "zur_kenntnis", "wichtig": False,
                                                       "grund": "Bestand"}, alle[:1])
        # die Bewertung des Starters kennt nur ihn: was danach in seinem Verlauf eingeht, ist neu
        speicher.db.execute("UPDATE bewertungen SET bis_nachricht = ? WHERE stand = 'gilt' AND id IN (SELECT bewertung_id FROM bewertung_unterhaltungen"
                            " WHERE unterhaltung_id = ?)", (max(eingehend or alle), zuordnung[kennung]))
        vorgaenge[v] = wahrheit[kennung]
    return zuordnung, vorgaenge


def vorgaenge_der(speicher: Speicher, unterhaltung: int) -> set[int]:
    """Alle Vorgänge, in denen Nachrichten der Unterhaltung stehen (Auszug, Beleg oder Zuordnung)."""
    zeilen = speicher.db.execute(
        "SELECT e.vorgang_id FROM extrakte e JOIN nachrichten n ON n.id = e.nachricht_id WHERE n.unterhaltung_id = ? AND e.stand = 'gilt' AND e.vorgang_id IS NOT NULL"
        " UNION SELECT b.vorgang_id FROM vorgang_belege b JOIN nachrichten n ON n.id = b.nachricht_id WHERE n.unterhaltung_id = ?", (unterhaltung, unterhaltung))
    return {z[0] for z in zeilen}


def auswerten(speicher, daten, wahrheit, zuordnung, vorgaenge, starter) -> dict:
    """Je neue Unterhaltung: richtig (im Vorgang ihres Themas, in keinem anderen), falsch (in einem falschen Vorgang), verpasst, zu Recht leer."""
    je_thema = {t: v for v, t in vorgaenge.items()}
    zeilen = []
    for u in daten:
        if u["id"] in starter:
            continue
        thema = wahrheit.get(u["id"])
        gefunden = vorgaenge_der(speicher, zuordnung[u["id"]]) & set(vorgaenge)
        if thema and gefunden == {je_thema[thema]}:
            urteil = "richtig"
        elif gefunden - ({je_thema[thema]} if thema else set()):
            urteil = "falsch"
        elif thema:
            urteil = "verpasst"
        else:
            urteil = "zu Recht leer"
        zeilen.append({"id": u["id"], "kanal": u["kanal"], "titel": u["titel"][:50], "thema": thema, "urteil": urteil})
    zaehl = {k: sum(1 for z in zeilen if z["urteil"] == k) for k in ("richtig", "falsch", "verpasst", "zu Recht leer")}
    je_vorgang = {NAMEN[t]: len({speicher.db.execute("SELECT n.unterhaltung_id FROM nachrichten n WHERE n.id = ?", (nr,)).fetchone()[0]
                                 for nr in speicher._vorgang_nachrichten(speicher.db, v)}) for v, t in vorgaenge.items()}
    return {"zaehlung": zaehl, "unterhaltungen_je_vorgang": je_vorgang, "zeilen": zeilen}


def _bezug_locker(neu: dict, alt: dict) -> str | None:
    """Eine lockerere Regel zum Vergleich (nicht im Dienst): gleiche Person und ein gemeinsames längeres Wort aus dem Betreff oder den
    Anhangnamen der alten Nachricht im Betreff oder Text der neuen."""
    lesen = lambda s: {w for w in re.findall(r"[^\W\d_]{7,}", regeln.vergleichstext(s))}  # noqa: E731
    alt_woerter = lesen((alt.get("betreff") or "") + " " + " ".join(a["name"] for a in alt.get("anhaenge") or ()))
    return "nennt" if alt_woerter & lesen((neu.get("betreff") or "") + " " + (neu.get("text") or "")) else None


def spalte_regel(locker: bool = False) -> dict:
    """Die Nulllinie: nacheinander (nach Zeit) die Kandidaten der Regel annehmen, wie der Dienst es täte."""
    daten, wahrheit, starter = auswahl()
    if locker:
        original, regeln.zuordnung_bezug = regeln.zuordnung_bezug, _bezug_locker
    with tempfile.TemporaryDirectory() as ordner:
        speicher = Speicher(str(Path(ordner) / "regel.sqlite"))
        zuordnung, vorgaenge = bestand(speicher, daten, wahrheit, starter)
        neue = sorted((n for u in daten if u["id"] not in starter for n in u["nachrichten"] if n["von"] != "ich"), key=lambda n: (n["zeit"], n["db"]))
        for n in neue:
            for k in speicher.vorgang_zuordnung_kandidaten(n["db"], fuer_claude=True)[:1]:
                try:
                    speicher.vorgang_zuordnen(k["vorgang"]["id"], n["db"], [k["beleg"]], "Regel: " + k["bezug"])
                except Fehler:
                    pass
        ergebnis = auswerten(speicher, daten, wahrheit, zuordnung, vorgaenge, starter)
        speicher.schliessen()
        if locker:
            regeln.zuordnung_bezug = original
        return ergebnis


def spalte_claude(mit_zuordnung: bool) -> dict:
    daten, wahrheit, starter = auswahl()
    alt_werkzeuge, alt_anweisung, alt_regel = eingang.WERKZEUGE, eingang.ANWEISUNG, konnektor._zuordnung_zeilen
    if not mit_zuordnung:  # heute: ohne das Werkzeug, ohne den Absatz der Anweisung, ohne Vorschläge der Regel
        eingang.WERKZEUGE = tuple(w for w in eingang.WERKZEUGE if w != "vorgang_zuordnen")
        eingang.ANWEISUNG = eingang._BEWERTEN + eingang._WISSEN.split("Gehört eine neue eingehende")[0] + eingang._SCHLUSS
        konnektor._zuordnung_zeilen = lambda *a, **k: ([], [])
    stroeme = []
    alt_lauf = eingang._lauf

    def lauf_merken(*a, **k):
        r = alt_lauf(*a, **k)
        stroeme.append(r[1])
        return r
    eingang._lauf = lauf_merken
    try:
        with tempfile.TemporaryDirectory() as ordner:
            datei = str(Path(ordner) / "messlauf.sqlite")
            speicher = Speicher(datei)
            zuordnung, vorgaenge = bestand(speicher, daten, wahrheit, starter)
            _, schluessel = speicher.zugang_anlegen("schluessel", "Messlauf")
            with socket.socket() as s:
                s.bind(("127.0.0.1", 0))
                port = s.getsockname()[1]
            einst = Einstellungen(daten=datei, host="127.0.0.1", port=port)
            bereit, stopp = threading.Event(), threading.Event()

            def dienst():
                async def lauf():
                    runner = web.AppRunner(app_bauen(einst))
                    await runner.setup()
                    await web.TCPSite(runner, "127.0.0.1", port).start()
                    bereit.set()
                    while not stopp.is_set():
                        await asyncio.sleep(0.2)
                    await runner.cleanup()
                asyncio.run(lauf())

            faden = threading.Thread(target=dienst, daemon=True)
            faden.start()
            bereit.wait(20)
            try:
                ergebnis = eingang.durchgang(einst, schluessel, "", speicher, jetzt=JETZT, hoechstens=len(daten))
                aus = auswerten(speicher, daten, wahrheit, zuordnung, vorgaenge, starter)
                aus["durchgang"] = ergebnis
                zaehler, aufrufe = {}, []
                for strom in stroeme:
                    offen = {}
                    for zeile in strom.splitlines():
                        try:
                            d = json.loads(zeile)
                        except ValueError:
                            continue
                        for teil in (d.get("message", {}).get("content") if isinstance(d.get("message"), dict) else None) or []:
                            if isinstance(teil, dict) and teil.get("type") == "tool_use":
                                zaehler[teil["name"]] = zaehler.get(teil["name"], 0) + 1
                                if teil["name"].endswith("vorgang_zuordnen"):
                                    offen[teil["id"]] = teil["input"]
                            elif isinstance(teil, dict) and teil.get("type") == "tool_result" and teil.get("tool_use_id") in offen:
                                inhalt = teil.get("content")
                                aufrufe.append({"eingabe": offen[teil["tool_use_id"]], "fehler": bool(teil.get("is_error")),
                                                "antwort": (inhalt if isinstance(inhalt, str) else " ".join(x.get("text", "") for x in inhalt))[:200]})
                aus["werkzeuge"], aus["zuordnungen"] = zaehler, aufrufe
                aus["verbrauch"] = [{k: z[k] for k in ("art", "ok", "grund", "fehler", "zuege", "dauer_s") if k in z}
                                    for z in map(json.loads, Path(eingang.verbrauchsdatei(einst)).read_text().splitlines())]
                aus["kosten_usd"] = round(sum(json.loads(z).get("kosten_usd", 0) for z in Path(eingang.verbrauchsdatei(einst)).read_text().splitlines()), 2)
                return aus
            finally:
                stopp.set()
                faden.join(10)
                speicher.schliessen()
    finally:
        eingang.WERKZEUGE, eingang.ANWEISUNG, konnektor._zuordnung_zeilen, eingang._lauf = alt_werkzeuge, alt_anweisung, alt_regel, alt_lauf


def main(argv: list[str]) -> None:
    ausgabe = argv[argv.index("--ausgabe") + 1] if "--ausgabe" in argv else None
    arten = [a for a in argv if a in ("regel", "regel-locker", "heute", "neu")]
    ergebnis = {}
    for art in arten:
        ergebnis[art] = spalte_regel(art == "regel-locker") if art.startswith("regel") else spalte_claude(art == "neu")
        e = ergebnis[art]
        print(f"\n== {art}: {e['zaehlung']}  Unterhaltungen je Vorgang: {e['unterhaltungen_je_vorgang']}" + (f"  Kosten {e['kosten_usd']} USD" if "kosten_usd" in e else ""))
        for z in e["zeilen"]:
            print(f"  {z['urteil']:<14} {z['id']} {z['kanal']:<9} {z['thema'] or '–':<12} {z['titel']}")
    if ausgabe:
        Path(ausgabe).write_text(json.dumps(ergebnis, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main(sys.argv[1:])
