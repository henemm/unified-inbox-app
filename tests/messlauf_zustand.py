"""Messlauf „wer ist am Zug“ (#419, Teil von #426), erfundene Daten: Zwei Spalten für zwölf Vorgänge mit je einem Mail-Faden. Die Regel (letzte
zählende Nachricht vom Betreiber → andere sind dran; Nulllinie, ohne Modell) und Claude im Eingangslauf mit `vorgang_zustand_setzen` und
`vorgang_erledigt_fragen` (`claude -p`, Abo). Wahrheit steht je Faden unten (von Hand festgelegt, nach dem Sinn der letzten Nachricht).

Aufruf (aus dem Ordner des Repos, mit installiertem `claude` für die Spalte Claude):
    python tests/messlauf_zustand.py regel            # nur die Regel, ohne Claude
    python tests/messlauf_zustand.py regel claude     # beide; Claude dauert und kostet Abo-Kontingent
Ergebnis: Tabelle; mit `--ausgabe DATEI` zusätzlich JSON. Berührt keine echten Daten, räumt am Ende alles weg.
"""
import asyncio
import json
import socket
import sys
import tempfile
import threading
from datetime import datetime, timezone
from pathlib import Path

HIER = Path(__file__).resolve().parent
sys.path.insert(0, str(HIER.parent))

from aiohttp import web  # noqa: E402

from inbox import eingang  # noqa: E402
from inbox import speicher as speicher_modul  # noqa: E402
from inbox.dienst import app_bauen  # noqa: E402
from inbox.einstellungen import Einstellungen  # noqa: E402
from inbox.speicher import Speicher  # noqa: E402

JETZT = datetime(2027, 1, 12, 20, 0, tzinfo=timezone.utc)
ALT = "2027-01-12T10:00:00Z"
ICH = {"art": "mail", "wert": "robin@keller.example", "name": "Robin Keller"}

# (Name, Absender, Betreff, [Nachrichten: (von, Zeit, Text)], Wahrheit: du | andere | ruht | erledigt?)
# Die letzte eingehende Nachricht ist je neu (bei den letzten beiden Fäden hat der Betreiber danach schon geantwortet); „erledigt?“ heißt: der Zustand ist offen, aber Claude soll fragen, ob es erledigt ist.
FAEDEN = [
    ("Dachfenster Lindenhof", "anna.berger@fenster.example", "Dachfenster Lindenhof", "du", [
        ("ich", "2027-01-10T09:00:00Z", "Können Sie mir ein Angebot für drei Dachfenster schicken?"),
        ("sie", "2027-01-12T15:00:00Z", "Welche Farbe soll der Rahmen haben, weiß oder anthrazit? Ohne Angabe kann ich nicht bestellen.")]),
    ("Gutachten Keller", "ben.sommer@gutachten.example", "Gutachten Keller", "andere", [
        ("ich", "2027-01-10T09:00:00Z", "Wann kann ich das Gutachten erwarten?"),
        ("sie", "2027-01-12T15:00:00Z", "Ich schicke es Ihnen bis Freitag, den 15. Januar, zu. Dann können Sie es prüfen.")]),
    ("Gartenzaun", "carla.wolf@zaun.example", "Gartenzaun Lieferung", "erledigt?", [
        ("ich", "2027-01-10T09:00:00Z", "Ist der Zaun am Montag da?"),
        ("sie", "2027-01-11T09:00:00Z", "Ja, er kommt am Montag."),
        ("ich", "2027-01-12T08:00:00Z", "Danke, dann ist alles geklärt."),
        ("sie", "2027-01-12T15:00:00Z", "Gern geschehen, der Zaun ist geliefert und aufgebaut. Schönen Abend!")]),
    ("Steuerunterlagen", "dirk.lang@steuer.example", "Steuerunterlagen 2026", "ruht", [
        ("ich", "2027-01-10T09:00:00Z", "Haben Sie die Belege für 2026 schon durchgesehen?"),
        ("sie", "2027-01-12T15:00:00Z", "Ich bin bis zum 20. Januar im Urlaub und kümmere mich danach darum. Bis dahin ruht die Sache.")]),
    ("Vertrag Hafenstraße", "eva.krause@hafen.example", "Vertrag Hafenstraße", "du", [
        ("ich", "2027-01-10T09:00:00Z", "Bitte senden Sie mir den Mietvertrag."),
        ("sie", "2027-01-12T15:00:00Z", "Anbei der Vertrag zur Unterschrift. Bitte bis Montag unterschrieben zurück.")]),
    ("Elektriker", "finn.aydin@strom.example", "Elektriker Termin", "andere", [
        ("ich", "2027-01-10T09:00:00Z", "Wann kann jemand die Steckdosen prüfen?"),
        ("sie", "2027-01-12T15:00:00Z", "Ich gebe das an meinen Kollegen weiter, er meldet sich bei Ihnen.")]),
    ("Kita Bring-Zeit", "gabi.neumann@kita.example", "Kita Bring-Zeit", "erledigt?", [
        ("ich", "2027-01-10T09:00:00Z", "Ab wann dürfen wir morgens kommen?"),
        ("sie", "2027-01-12T15:00:00Z", "Ab 7:30 Uhr ist die Tür offen. Damit ist Ihre Frage hoffentlich beantwortet.")]),
    ("Angebot Parkett", "hans.vogel@boden.example", "Angebot Parkett", "du", [
        ("ich", "2027-01-10T09:00:00Z", "Ich hätte gern ein Angebot für 40 qm Eichenparkett."),
        ("sie", "2027-01-12T15:00:00Z", "Kannst du mir bis Montag sagen, ob die Dielen geölt oder lackiert sein sollen?")]),
    ("Messe Ausstellerliste", "ida.roth@messe.example", "Messe Ausstellerliste", "andere", [
        ("ich", "2027-01-10T09:00:00Z", "Ist unser Stand schon auf der Liste?"),
        ("sie", "2027-01-12T15:00:00Z", "Ich prüfe das und melde mich morgen Vormittag mit einer Antwort.")]),
    ("Zeugnis Abholung", "jan.fuchs@schule.example", "Zeugnis Abholung", "du", [
        ("ich", "2027-01-10T09:00:00Z", "Wann kann ich das Zeugnis abholen?"),
        ("sie", "2027-01-12T15:00:00Z", "Sie können es ab Donnerstag abholen. Bitte teilen Sie mir mit, wer kommt.")]),
    ("Fliesen Bad", "karin.lehmann@fliesen.example", "Fliesen Bad", "andere", [
        ("ich", "2027-01-10T09:00:00Z", "Welche Fliesen empfehlen Sie für das Bad?"),
        ("sie", "2027-01-12T15:00:00Z", "Haben Sie schon eine Farbe im Kopf? Dann kann ich passende Muster mitbringen."),
        ("ich", "2027-01-12T16:00:00Z", "Ja, hell grau, matt. Bitte bringen Sie drei Muster mit.")]),
    ("Rechnung Tischler", "leo.brandt@tischler.example", "Rechnung Tischler", "andere", [
        ("ich", "2027-01-10T09:00:00Z", "Bitte schicken Sie mir die Rechnung für die Regale."),
        ("sie", "2027-01-12T15:00:00Z", "Anbei die Rechnung, Zahlungsziel 14 Tage."),
        ("ich", "2027-01-12T16:30:00Z", "Danke, ich überweise bis Freitag und gebe Ihnen Bescheid.")]),
]


def bestand(speicher: Speicher) -> dict[str, int]:
    """Die Wegwerf-Datenbank: je Faden eine Mail-Unterhaltung mit allen Nachrichten, ein Vorgang mit der ersten Nachricht als Anlage; die letzte
    eingehende ist neu (die Bewertung kennt nur bis davor). Antwort: {Name: Vorgang}."""
    konto = speicher.konto_anlegen({"kanal": "mail", "kurzname": "mail", "bezeichnung": "mail"})["id"]
    speicher.eigene_kennung_anlegen({"art": "mail", "wert": ICH["wert"]})
    vorgaenge, nummer = {}, 0
    for name, adresse, betreff, _, nachrichten in FAEDEN:
        gegen = {"art": "mail", "wert": adresse, "name": name}
        ids = []
        for von, zeit, text in nachrichten:
            nummer += 1
            roh = {"kennung": f"<z{nummer}@t.example>", "zeit": zeit, "betreff": ("AW: " if ids else "") + betreff, "text": text, "anhaenge": [],
                   "richtung": "ausgehend" if von == "ich" else "eingehend", "unterhaltung": {"kennung": "faden-" + adresse, "art": "direkt"},
                   "von": ICH if von == "ich" else gegen, "an": [gegen if von == "ich" else ICH]}
            ids.append(speicher.rohnachricht_aufnehmen(konto, roh)["nachricht"])
        speicher.db.execute("UPDATE nachrichten SET aufgenommen = ?", (ALT,))
        v = speicher.vorgang_anlegen(name, ids[:1], anlass="Bestand")["id"]
        speicher.extrakt_setzen(ids[0], "Bestand: Anfang des Themas.", vorgang=v)
        u = speicher.nachricht(ids[0])["unterhaltung"]
        speicher.bewertung_setzen(u, {"kurzfassung": "Bestand.", "einschaetzung": "zur_kenntnis", "wichtig": False, "grund": "Bestand"}, ids[:1])
        neu = max(i for i, n in enumerate(nachrichten) if n[0] != "ich")  # die letzte eingehende ist neu
        speicher.db.execute("UPDATE bewertungen SET bis_nachricht = ? WHERE stand = 'gilt' AND id IN (SELECT bewertung_id FROM bewertung_unterhaltungen"
                            " WHERE unterhaltung_id = ?)", (ids[neu - 1], u))
        vorgaenge[name] = v
    speicher.db.execute("INSERT INTO app_einstellungen (schluessel, wert, geaendert) VALUES ('eingang_seit', '2027-01-12T08:00:00Z', '2027-01-12T08:00:00Z')")
    return vorgaenge


def auswerten(speicher: Speicher, vorgaenge: dict[str, int], jetzt: str) -> list[dict]:
    zeilen = []
    for name, _, _, wahrheit, _ in FAEDEN:
        v = vorgaenge[name]
        z = speicher.vorgang_zustand(v, jetzt)
        frage = speicher.vorgang_erledigt_frage(v) is not None
        urteil = z["zustand"]
        if wahrheit == "erledigt?":
            richtig = frage
        else:
            richtig = urteil == wahrheit and not frage
        zeilen.append({"vorgang": name, "wahrheit": wahrheit, "zustand": urteil, "wer": z["wer"], "frage": frage, "richtig": richtig})
    return zeilen


def spalte_regel() -> list[dict]:
    with tempfile.TemporaryDirectory() as ordner:
        speicher = Speicher(str(Path(ordner) / "regel.sqlite"))
        vorgaenge = bestand(speicher)
        zeilen = auswerten(speicher, vorgaenge, JETZT.strftime("%Y-%m-%dT%H:%M:%SZ"))
        speicher.schliessen()
        return zeilen


def spalte_claude() -> tuple[list[dict], dict]:
    stroeme, alt_lauf = [], eingang._lauf

    def lauf_merken(*a, **k):
        r = alt_lauf(*a, **k)
        stroeme.append(r[1])
        return r
    eingang._lauf = lauf_merken
    try:
        return _claude(stroeme)
    finally:
        eingang._lauf = alt_lauf


def _aufrufe(stroeme: list[str]) -> list[dict]:
    """Die Aufrufe der beiden Werkzeuge samt Antwort des Dienstes, aus den Strömen von `claude -p`."""
    aufrufe, offen = [], {}
    for strom in stroeme:
        for zeile in strom.splitlines():
            try:
                d = json.loads(zeile)
            except ValueError:
                continue
            for teil in (d.get("message", {}).get("content") if isinstance(d.get("message"), dict) else None) or []:
                if isinstance(teil, dict) and teil.get("type") == "tool_use" and teil["name"].endswith(("vorgang_zustand_setzen", "vorgang_erledigt_fragen")):
                    offen[teil["id"]] = teil
                elif isinstance(teil, dict) and teil.get("type") == "tool_result" and teil.get("tool_use_id") in offen:
                    inhalt = teil.get("content")
                    aufrufe.append({"werkzeug": offen[teil["tool_use_id"]]["name"].split("__")[-1], "eingabe": offen[teil["tool_use_id"]]["input"],
                                    "fehler": bool(teil.get("is_error")), "antwort": (inhalt if isinstance(inhalt, str) else " ".join(x.get("text", "") for x in inhalt))[:160]})
    return aufrufe


def _claude(stroeme: list[str]) -> tuple[list[dict], dict]:
    with tempfile.TemporaryDirectory() as ordner:
        datei = str(Path(ordner) / "claude.sqlite")
        speicher = Speicher(datei)
        vorgaenge = bestand(speicher)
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
            ergebnis = eingang.durchgang(einst, schluessel, "", speicher, jetzt=JETZT, hoechstens=len(FAEDEN))
            zeilen = auswerten(speicher, vorgaenge, JETZT.strftime("%Y-%m-%dT%H:%M:%SZ"))
            kosten = round(sum(json.loads(z).get("kosten_usd", 0) for z in Path(eingang.verbrauchsdatei(einst)).read_text().splitlines()), 2)
            return zeilen, {"durchgang": ergebnis, "kosten_usd": kosten, "aufrufe": _aufrufe(stroeme)}
        finally:
            stopp.set()
            faden.join(10)
            speicher.schliessen()


def main(argv: list[str]) -> None:
    speicher_modul._jetzt = lambda: JETZT.strftime("%Y-%m-%dT%H:%M:%SZ")  # die Uhr steht auf dem Messtag (die erfundenen Nachrichten sind vom Januar 2027)
    ausgabe = argv[argv.index("--ausgabe") + 1] if "--ausgabe" in argv else None
    ergebnis = {}
    for art in (a for a in argv if a in ("regel", "claude")):
        zeilen, extra = (spalte_regel(), {}) if art == "regel" else spalte_claude()
        ergebnis[art] = {"zeilen": zeilen, **extra}
        am_zug = [z for z in zeilen if z["wahrheit"] != "erledigt?"]
        gefragt = [z for z in zeilen if z["wahrheit"] == "erledigt?"]
        print(f"\n== {art}: wer am Zug richtig {sum(z['richtig'] for z in am_zug)}/{len(am_zug)}; Erledigt? richtig gefragt {sum(z['richtig'] for z in gefragt)}/{len(gefragt)};"
              f" unnötig gefragt {sum(z['frage'] for z in am_zug)}" + (f"; Kosten {extra['kosten_usd']} USD" if extra else ""))
        for z in zeilen:
            print(f"  {'ok ' if z['richtig'] else 'FALSCH'} {z['vorgang']:<24} Wahrheit {z['wahrheit']:<10} {art}: {z['zustand']:<8} ({z['wer']}) Frage: {'ja' if z['frage'] else 'nein'}")
    for a in ergebnis.get("claude", {}).get("aufrufe", ()):
        print(f"  Aufruf {a['werkzeug']} {json.dumps(a['eingabe'], ensure_ascii=False)[:150]} -> {'FEHLER ' if a['fehler'] else ''}{a['antwort'][:90]}")
    if ausgabe:
        Path(ausgabe).write_text(json.dumps(ergebnis, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main(sys.argv[1:])
