"""Beeper-Probe: betrieb/beeper-probe/beeper-probe (Einrichtung) und probe.py (Messung, Wächter).

Das echte Skript läuft in einem Pseudo-Terminal gegen einen nachgebauten Beeper-Dienst auf 127.0.0.1 mit erfundenen
Konten. Fenster, `systemctl`, `sudo`, `journalctl`, das Beeper-Werkzeug und das Meldeprogramm sind Attrappen; sie
fragen den Nachbau nach ihrer Antwort, der so alle Aufrufe und Anfragen in einer Reihenfolge mitschreibt.
`BEEPER_PROBE_QUELLE` nennt einen anderen Ordner mit den beiden Programmen (etwa die installierte Fassung)."""
import fcntl
import getpass
import importlib.util
import json
import os
import re
import select
import shutil
import signal
import struct
import subprocess
import sys
import termios
import threading
import time
import urllib.parse
from datetime import date, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

WURZEL = Path(__file__).resolve().parents[1]
IM_REPO = WURZEL / "betrieb" / "beeper-probe"
QUELLE = Path(os.environ.get("BEEPER_PROBE_QUELLE") or IM_REPO)
# Die Einrichtung läuft nur auf dem Linux-Server; wo diese Programme fehlen (macOS), läuft die Prüfung nur auf GitHub.
FEHLT = [p for p in ("flock", "ss", "jq", "curl", "pgrep") if shutil.which(p) is None]
pytestmark = pytest.mark.skipif(bool(FEHLT), reason=f"nur Linux, hier fehlt: {', '.join(FEHLT)}")

ZEITGRENZE = 15  # Sekunden je Lauf eines Programms
ZUGANG = "erfundener-zugang"
NETZE = {"signal": "Signal", "whatsapp": "WhatsApp"}
EINHEITEN = ("beeper-server.service", "beeper-probe-waechter.timer", "beeper-probe-messung.timer")
KONF = {"LEITSTAND": "leitstand-beispiel", "MELDE_BENUTZER": "beispielnutzer", "MELDE_PROGRAMM": "{stubs}/melder"}
CHAT = "!erfunden:beispiel.local"
WARNTEXT = "Your account is temporarily banned"
# Die feste Leseliste des Messprogramms (nur GET, Pfad ohne Suchangaben).
LESELISTE = {
    "konten": r"/v1/accounts",
    "chatliste": r"/v1/chats",
    "chat": r"/v1/chats/[^/]+",
    "nachrichten": r"/v1/chats/[^/]+/messages",
    "suche": r"/v1/messages/search",
}

# Eine Attrappe für alle Namen: meldet ihren Aufruf dem Nachbau und gibt dessen Antwort weiter.
ATTRAPPE = """#!{py} -IS
import http.client, json, os, sys
v = http.client.HTTPConnection("127.0.0.1", {port}, timeout=60)
v.request("POST", "/_attrappe", json.dumps([os.path.basename(sys.argv[0]), sys.argv[1:]]))
a = json.loads(v.getresponse().read())
sys.stdout.write(a["aus"])
sys.stderr.write(a["err"])
sys.exit(a["rc"])
"""
# Echtes ss, aber nur die Zeile des Nachbaus: Fremde Programme auf dem Rechner entscheiden nicht über den Test.
SS = """#!/bin/bash
{ss} "$@" | grep -F "127.0.0.1:{port} "
cat {tmp}/ss-zusatz 2>/dev/null
exit 0
"""
# Die feste Pause von zwei Sekunden beim Warten auf den Dienst verkürzen, sonst nichts.
SLEEP = """#!/bin/bash
[ "$1" = 2 ] && set -- 0.02
exec {sleep} "$@"
"""
# Macht das Pseudo-Terminal zum steuernden Terminal (/dev/tty) und startet dann das Skript.
STARTER = ("import fcntl, os, sys, termios; fcntl.ioctl(0, termios.TIOCSCTTY, 0); "
           "os.execvp(sys.argv[1], sys.argv[1:])")


def konto(netz, status="connected", kennung=1, text=""):
    """Status als Text oder als Folge: je Anfrage nach den Konten ein Schritt, der letzte bleibt; None = kein Konto."""
    folge = [status] if status is None or isinstance(status, str) else list(status)
    return {"netz": netz, "id": f"{netz}-{kennung}", "folge": folge, "text": text}


class Nachbau:
    """Beeper-Dienst und Antwortgeber der Attrappen in einem; `protokoll` hält alles in der Reihenfolge fest."""

    def __init__(self, tmp: Path):
        self.tmp, self.stand, self.bhome = tmp, tmp / "stand", tmp / "beeper"
        self.ziel = self.bhome / ".beeper" / "targets" / "probe.json"
        self.stubs, self.protokoll, self.antworten = tmp / "stubs", [], []
        self.konten = [konto("signal"), konto("whatsapp")]
        self.setup, self.geraet = "ready", ["ready"]        # geraet: Folge wie bei den Konten
        self.gesund, self.code_ok, self.registrieren = True, True, False
        self.fehlercode, self.umleitung, self.cli_kaputt = 0, "", ()
        self.kopplungen = {}                                # Netz -> Liste aus (Exit-Code, Status danach)
        self.plaetze = {}                                   # Netz -> (Status der lokalen Brücke, Status sonst)
        self.aelteste, self.prozess, self.ausgabe = {}, None, ""
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), self._griff())
        self.server.daemon_threads = True
        self.port = self.server.server_address[1]
        self.api = f"http://127.0.0.1:{self.port}"
        threading.Thread(target=self.server.serve_forever, args=(0.05,), daemon=True).start()
        self._ordner_anlegen()

    def _ordner_anlegen(self):
        for ordner in (self.stand, self.ziel.parent, self.stubs):
            ordner.mkdir(parents=True)
        self.ziel.write_text(json.dumps({"auth": {"accessToken": ZUGANG}}))
        attrappe = ATTRAPPE.format(py=sys.executable, port=self.port)
        for name in ("whiptail", "systemctl", "sudo", "journalctl", "beeper", "melder"):
            self._programm(name, attrappe)
        self._programm("ss", SS.format(ss=shutil.which("ss"), port=self.port, tmp=self.tmp))
        self._programm("sleep", SLEEP.format(sleep=shutil.which("sleep")))
        self.konf()

    def _programm(self, name, text):
        (self.stubs / name).write_text(text)
        (self.stubs / name).chmod(0o755)

    def konf(self, ohne=None, zeichen='"'):
        zeilen = [f"{k}={zeichen}{v.format(stubs=self.stubs)}{zeichen}\n" for k, v in KONF.items() if k != ohne]
        (self.tmp / "probe.conf").write_text("# Einstellungen\n\n" + "".join(zeilen))

    # --- HTTP ---
    def _griff(self):
        nachbau = self

        class Griff(BaseHTTPRequestHandler):
            def log_message(self, *_):
                pass

            def antworte(self):
                rumpf = self.rfile.read(int(self.headers.get("content-length") or 0))
                if self.path == "/_attrappe":
                    status, inhalt = 200, nachbau.attrappe(*json.loads(rumpf))
                else:
                    nachbau.protokoll.append(("anfrage", (self.command, self.path)))
                    status, inhalt = nachbau.beeper(self.command, self.path, self.headers.get("authorization"))
                daten = json.dumps(inhalt).encode()
                try:
                    self.send_response(status)
                    if status == 302:
                        self.send_header("location", nachbau.umleitung)
                    self.send_header("content-length", str(len(daten)))
                    self.end_headers()
                    self.wfile.write(daten)
                except OSError:
                    pass  # Attrappe wurde inzwischen beendet (Zeitgrenze, geschlossenes Fenster)

            do_GET = do_POST = do_PUT = do_DELETE = do_PATCH = antworte

        return Griff

    def beeper(self, methode, adresse, kopf):
        teile = urllib.parse.urlsplit(adresse)
        if teile.path == "/v1/info":
            return (200, {}) if self.gesund else (503, {})
        if teile.path.startswith("/v1/app/setup"):
            return self._anmeldung(methode, teile.path.rpartition("/")[2])
        if self.umleitung and teile.path == "/v1/accounts":
            return 302, {}
        if self.fehlercode or kopf != f"Bearer {ZUGANG}":
            return self.fehlercode or 401, {}
        return self._lesen(teile.path, urllib.parse.parse_qs(teile.query)) if methode == "GET" else (404, {})

    def _anmeldung(self, methode, schritt):
        if methode == "GET":
            return 200, {"state": "needs-login" if self.setup == "needs-login" else self._weiter(self.geraet)}
        if schritt == "response" and not self.code_ok:
            return 400, {}
        if schritt == "response" and self.registrieren:
            return 200, {"registrationRequired": True, "leadToken": "l", "setupRequestID": "a",
                         "usernameSuggestions": ["probe-beispiel"]}
        if schritt in ("response", "register"):
            self.setup = "ready"
            return 200, {"matrix": {"accessToken": ZUGANG}}
        return 200, {"setupRequestID": "a"}

    def _lesen(self, pfad, suche):
        chats = [{"id": CHAT, "network": NETZE[n], "type": "single", "unreadCount": 2,
                  "lastActivity": "2026-12-01T10:00:00Z", "lastReadMessageSortKey": "7"} for n in NETZE]
        if pfad == "/v1/accounts":
            stand = [(k, self._weiter(k["folge"])) for k in self.konten]
            return 200, [{"accountID": k["id"], "network": NETZE[k["netz"]], "status": s, "statusText": k["text"]}
                         for k, s in stand if s is not None]
        if pfad == "/v1/chats":
            return 200, {"items": chats, "hasMore": False}
        if pfad == "/v1/messages/search":
            kennung, vor = suche["accountIDs"][0], suche["dateBefore"][0]
            return 200, {"items": [{"accountID": kennung}] if self.aelteste.get(kennung, "9") < vor else []}
        if pfad.endswith("/messages"):
            return 200, {"items": [{"id": "1"}]}
        return (200, chats[0]) if pfad.startswith("/v1/chats/") else (404, {})

    @staticmethod
    def _weiter(folge):
        return folge.pop(0) if len(folge) > 1 else folge[0]

    # --- Attrappen ---
    def attrappe(self, name, angaben):
        rc, aus, err = 0, "", ""
        if name == "whiptail":
            rc, err = self._fenster(angaben)
        else:
            self.protokoll.append((name, angaben))
        if name == "beeper":
            rc, aus = self._werkzeug(angaben)
        elif name == "sudo":
            rc = 1
        return {"rc": rc, "aus": aus, "err": err}

    def _fenster(self, angaben):
        f = {"art": "", "titel": "", "text": "", "knoepfe": []}
        rest = list(angaben)
        while rest:
            wort = rest.pop(0)
            if wort == "--title":
                f["titel"] = rest.pop(0)
            elif wort.endswith("-button"):
                f["knoepfe"].append(rest.pop(0))
            elif wort in ("--msgbox", "--yesno", "--inputbox", "--infobox"):
                f["art"], f["text"] = wort[2:], rest.pop(0)
        eingriffe = [a[0] for a in self.aufrufe("systemctl") if EINHEITEN[0] in a]
        f["beeper_an"] = bool(eingriffe) and eingriffe[-1] in ("start", "enable")
        self.protokoll.append(("fenster", f))
        vorgabe = {"Anmeldung bei Beeper": "probe@beispiel.example", "Code aus der Mail": "123456"}
        return self._reaktion(f), vorgabe.get(f["titel"], "") if f["art"] == "inputbox" else ""

    def _reaktion(self, f):
        """Exit-Code des Fensters: der erste passende Eintrag aus `antworten` (einmal), sonst 0."""
        alles = "\n".join([f["titel"], f["text"], *f["knoepfe"]])
        eintrag = next((e for e in self.antworten if e[0] in alles), None)
        if not eintrag:
            return 0
        self.antworten.remove(eintrag)
        return eintrag[1]() if callable(eintrag[1]) else eintrag[1]

    def _werkzeug(self, angaben):
        befehl = " ".join(angaben)
        if befehl in self.cli_kaputt:
            return 1, ""
        if befehl.startswith("targets show"):
            return (0 if self.ziel.exists() else 1), ""
        if befehl.startswith("targets add"):
            self.ziel.write_text("{}")
        elif befehl == "verify status --json":
            return 0, json.dumps({"verification": {"state": self._weiter(self.geraet)}})
        elif befehl == "bridges list --json":
            liste = [b for n in NETZE for b in self._bruecken(n)]
            return 0, json.dumps({"success": True, "data": liste, "error": None})
        elif befehl.startswith("accounts add"):
            return self._koppeln("signal" if "signal" in befehl else "whatsapp"), ""
        return 0, "{}" if "--json" in angaben else ""

    def _bruecken(self, netz):
        """Zwei Einträge je Netz wie beim echten Werkzeug. Es zählt der lokale: Ein Konto belegt dort den Platz, ob
        verbunden oder nicht. Cloud-Eintrag und verschachteltes Konto sagen mit Absicht das Gegenteil."""
        belegt = any(k["netz"] == netz and k["folge"][0] is not None for k in self.konten)
        lokal, sonst = ("limit_reached", "available") if belegt else ("available", "limit_reached")
        lokal, sonst = self.plaetze.get(netz, (lokal, sonst))
        gleich = {"type": netz, "network": NETZE[netz], "displayName": NETZE[netz], "activeAccountCount": 1,
                  "supportsMultipleAccounts": False}
        return [{"id": netz, "provider": "cloud", "status": sonst, "accounts": [], **gleich},
                {"id": f"local-{netz}", "provider": "local", **({"status": lokal} if lokal else {}), **gleich,
                 "accounts": [{"id": i, "status": sonst} for i in (f"local-konto-{netz}", f"local-{netz}")]}]

    def _koppeln(self, netz):
        folge = self.kopplungen.get(netz) or []
        rc, status = folge.pop(0) if folge else (0, "connected")
        if status is not None:
            self.konten = [k for k in self.konten if k["netz"] != netz] + [konto(netz, status)]
        return rc

    # --- Läufe ---
    def umgebung(self, **mehr):
        return {"PATH": f"{self.stubs}:{os.environ['PATH']}", "HOME": str(self.tmp), "LANG": "C.UTF-8",
                "TERM": "xterm", "BP_TEST": "1", "BP_KONF": str(self.tmp / "probe.conf"), "BP_STAND": str(self.stand),
                "BP_API": self.api, "BP_BHOME": str(self.bhome), "BP_CLI": str(self.stubs / "beeper"),
                "BP_PY": str(QUELLE / "probe.py"), "BP_HC": str(self.stubs / "melder"), "BP_GRENZE": "60",
                "BP_WARTE_VERBUNDEN": "0", "BP_WARTE_KOPPELN": "0", "BP_WARTE_GERAET": "1", "BP_TAKT": "0.1",
                "BEEPER_PROBE_API": self.api, "BEEPER_PROBE_STAND": str(self.stand),
                "BEEPER_PROBE_ZIEL": str(self.ziel), "BEEPER_PROBE_KONF": str(self.tmp / "probe.conf"),
                "BEEPER_PROBE_DATEN": str(self.tmp / "daten"), "BEEPER_PROBE_DIENST": "active"} | mehr

    def einrichten(self, **mehr):
        """Führt `beeper-probe einrichten` im Pseudo-Terminal aus und liefert den Exit-Code."""
        meister, sklave = os.openpty()
        fcntl.ioctl(sklave, termios.TIOCSWINSZ, struct.pack("HHHH", 40, 120, 0, 0))
        befehl = [sys.executable, "-c", STARTER, "bash", str(QUELLE / "beeper-probe"), "einrichten"]
        self.prozess = subprocess.Popen(befehl, stdin=sklave, stdout=sklave, stderr=sklave, start_new_session=True,
                                        env=self.umgebung(**mehr))
        os.close(sklave)
        try:
            self.ausgabe = self._mitlesen(meister, time.monotonic() + ZEITGRENZE)
        finally:
            try:
                os.killpg(self.prozess.pid, signal.SIGKILL)  # auch den verwaisten Zeitwächter
            except ProcessLookupError:
                pass
            self.prozess.wait()
            os.close(meister)
        return self.prozess.returncode

    def _mitlesen(self, meister, ende):
        roh, gedrueckt = b"", False
        while True:
            fertig = self.prozess.poll() is not None
            assert time.monotonic() < ende, f"Einrichtung hängt; zuletzt: {self.protokoll[-3:]}"
            if select.select([meister], [], [], 0 if fertig else 0.05)[0]:
                try:
                    roh += os.read(meister, 65536)
                    continue
                except OSError:  # Terminal zu
                    pass
            if fertig:
                return roh.decode("utf-8", "replace")
            if not gedrueckt and "Enter drücken".encode() in roh:
                gedrueckt = True
                os.write(meister, b"\n")

    def probe(self, befehl, **mehr):
        return subprocess.run([sys.executable, str(QUELLE / "probe.py"), befehl], env=self.umgebung(**mehr),
                              capture_output=True, text=True, timeout=ZEITGRENZE)

    # --- Auswertung ---
    def aufrufe(self, name):
        return [a for n, a in self.protokoll if n == name]

    def gekoppelt(self):
        return [a[2] for a in self.aufrufe("beeper") if a[:2] == ["accounts", "add"]]

    def fenster(self, titel=None):
        """Fenster, die auf einen Knopf warten (ohne reine Anzeigen)."""
        return [f for f in self.aufrufe("fenster") if f["art"] != "infobox" and titel in (None, f["titel"])]

    def titel(self):
        return [f["titel"] for f in self.fenster()]

    def datei(self, name):
        pfad = self.stand / name
        return pfad.read_text() if pfad.exists() else ""

    def zeile(self, name):
        return json.loads(self.datei(name).splitlines()[-1])


@pytest.fixture
def nachbau(tmp_path):
    n = Nachbau(tmp_path)
    yield n
    n.server.shutdown()
    n.server.server_close()


def laeuft(n, netze="signal,whatsapp"):
    """Die Probe läuft: Zustand, Dienst und beide Zeitgeber."""
    assert re.fullmatch(rf"laeuft seit \S+ netze={netze}\n", n.datei("zustand")), n.datei("ablauf.log")
    for einheit in EINHEITEN:
        assert letzter_eingriff(n, einheit)[0] == "enable"


def letzter_eingriff(n, einheit):
    treffer = [a for a in n.aufrufe("systemctl") if einheit in a and a[0] not in ("is-active", "show", "status")]
    assert treffer, f"{einheit} kommt im Protokoll von systemctl nicht vor"
    return treffer[-1]


def beendet(n, schritt):
    """Die Einrichtung endete an diesem Schritt, und Dienst samt Zeitgebern sind als Letztes ausgeschaltet worden."""
    for einheit in EINHEITEN:
        assert letzter_eingriff(n, einheit)[:2] == ["disable", "--now"]
    assert re.search(rf"abbruch schritt={re.escape(schritt)} ", n.datei("ablauf.log")), n.datei("ablauf.log")
    assert re.fullmatch(rf"(abgebrochen|angehalten) \S+ {re.escape(schritt)}\n", n.datei("zustand"))
    assert not [f["titel"] for f in n.fenster() if "Beeper ist wieder ausgeschaltet" in f["text"] and f["beeper_an"]]


def beide_reihenfolgen(*paare):
    return [p for paar in paare for p in dict.fromkeys((paar, (paar[1], paar[0], *paar[2:])))]


def ein_netz(n, netz, *kennungen):
    """Dieses Netz hat genau diese Kennungen (Status oder (Status, Warntext)), das andere ist verbunden."""
    paare = [k if isinstance(k, tuple) else (k, "") for k in kennungen]
    n.konten = [konto(netz, s, i, t) for i, (s, t) in enumerate(paare, 1)] + [konto(anderes(netz))]


def anderes(netz):
    return "whatsapp" if netz == "signal" else "signal"


def absaetze(*teile):
    return "\n\n".join(teile)


# --- Einrichtung: verbundene Netze überspringen (AC-1 bis AC-5) ---

@pytest.mark.parametrize("kennungen", [("connected",), ("connected", "disabled"), ("disabled", "connected")])
def test_ac1_verbundene_netze_werden_nicht_gekoppelt(nachbau, kennungen):
    ein_netz(nachbau, "whatsapp", *kennungen)
    rc = nachbau.einrichten()
    assert nachbau.gekoppelt() == []
    assert nachbau.titel() == ["Beeper-Probe: Einrichtung", "Fertig"]
    assert rc == 0
    laeuft(nachbau)


@pytest.mark.parametrize("anfang", ["connecting", "disconnected", None])
@pytest.mark.parametrize("netz", NETZE)
def test_ac2_wartet_auf_ein_netz_das_erst_hochfaehrt(nachbau, netz, anfang):
    ein_netz(nachbau, netz, [anfang] * 5 + ["connected"])
    nachbau.einrichten(BP_WARTE_VERBUNDEN="10")
    assert nachbau.gekoppelt() == []
    laeuft(nachbau)


def test_ac3_nur_whatsapp_wird_gekoppelt(nachbau):
    nachbau.konten = [konto("signal")]
    nachbau.einrichten()
    assert nachbau.gekoppelt() == ["local-whatsapp"]
    assert nachbau.fenster("Signal") == []
    laeuft(nachbau)


@pytest.mark.parametrize("kennungen", [("disconnected",), ("reconnect_required", "disabled")])
@pytest.mark.parametrize("netz", NETZE)
def test_ac4_belegter_platz_wird_nicht_gekoppelt(nachbau, netz, kennungen):
    ein_netz(nachbau, netz, *kennungen)
    rc = nachbau.einrichten(BP_WARTE_VERBUNDEN="1")
    assert nachbau.gekoppelt() == []
    hinweis_belegt(nachbau, netz)
    assert rc != 0


def hinweis_belegt(n, netz):
    name = NETZE[netz]
    letztes = n.fenster()[-1]
    assert letztes["titel"] == f"{name} ist nicht erreichbar"
    assert letztes["text"] == absaetze(
        f"{name} ist bei Beeper schon angemeldet, aber gerade nicht verbunden. Damit keine zweite Anmeldung "
        "entsteht, wird nichts neu gekoppelt.",
        "Beeper ist wieder ausgeschaltet und liest nichts mit. Du musst nichts tun: Claude sieht es und meldet sich.")
    beendet(n, f"{netz}-belegt")


@pytest.mark.parametrize("danach", ["connected", ["connecting", "connecting", "connected"]])
@pytest.mark.parametrize("netz", NETZE)
def test_ac5_fehler_beim_koppeln_aber_verbunden_gilt_als_gelungen(nachbau, netz, danach):
    ein_netz(nachbau, netz, None)
    nachbau.kopplungen[netz] = [(1, danach)]
    nachbau.einrichten(BP_WARTE_KOPPELN="10")
    assert nachbau.gekoppelt() == [f"local-{netz}"]
    assert not [f for f in nachbau.fenster() if "Neuen Code zeigen" in f["knoepfe"]]
    laeuft(nachbau)


@pytest.mark.parametrize("netz", NETZE)
def test_fehler_beim_koppeln_und_platz_belegt_fuehrt_zum_hinweis(nachbau, netz):
    ein_netz(nachbau, netz, None)
    nachbau.kopplungen[netz] = [(1, "disconnected")]
    nachbau.einrichten()
    assert nachbau.gekoppelt() == [f"local-{netz}"]
    hinweis_belegt(nachbau, netz)


@pytest.mark.parametrize("netz", NETZE)
def test_fehler_beim_koppeln_und_platz_frei_zeigt_neuen_code(nachbau, netz):
    ein_netz(nachbau, netz, None)
    nachbau.kopplungen[netz] = [(1, None), (0, "connected")]
    nachbau.einrichten()
    assert nachbau.gekoppelt() == [f"local-{netz}"] * 2
    assert len([f for f in nachbau.fenster() if "Neuen Code zeigen" in f["knoepfe"]]) == 1
    laeuft(nachbau)


@pytest.mark.parametrize("lokal, sonst, koppelt", [
    ("available", "limit_reached", True), ("limit_reached", "available", False),
    (None, "available", False), ("neuer_status", "available", False)])
def test_platz_zaehlt_nur_am_eintrag_der_lokalen_bruecke(nachbau, lokal, sonst, koppelt):
    """Weder der Cloud-Eintrag noch ein verschachteltes Konto zählt; ein unbekannter Status gilt als belegt."""
    ein_netz(nachbau, "whatsapp", None)
    nachbau.plaetze["whatsapp"] = (lokal, sonst)
    nachbau.einrichten()
    assert nachbau.gekoppelt() == (["local-whatsapp"] if koppelt else [])
    if koppelt:
        laeuft(nachbau)
    else:
        hinweis_belegt(nachbau, "whatsapp")


@pytest.mark.parametrize("belegt", NETZE)
def test_ein_belegtes_netz_verhindert_auch_die_kopplung_des_anderen(nachbau, belegt):
    nachbau.konten = [konto(belegt, "disconnected")]
    nachbau.einrichten()
    assert nachbau.gekoppelt() == []
    hinweis_belegt(nachbau, belegt)


@pytest.mark.parametrize("kennungen", beide_reihenfolgen(("connected", ("disabled", WARNTEXT))))
@pytest.mark.parametrize("netz", NETZE)
def test_warntext_haelt_die_einrichtung_an(nachbau, netz, kennungen):
    ein_netz(nachbau, netz, *kennungen)
    assert nachbau.einrichten() != 0
    assert nachbau.gekoppelt() == []
    assert re.fullmatch(rf"angehalten \S+ {netz}:warntext\n", nachbau.datei("zustand"))
    assert all(letzter_eingriff(nachbau, e)[:2] == ["disable", "--now"] for e in EINHEITEN)
    letztes = nachbau.fenster()[-1]
    assert (letztes["titel"], letztes["beeper_an"]) == ("Einrichtung beendet", False)
    assert WARNTEXT not in nachbau.ausgabe + nachbau.datei("ablauf.log")


def test_unlesbare_konten_werden_nicht_gekoppelt(nachbau):
    nachbau.fehlercode = 500
    nachbau.einrichten()
    assert nachbau.gekoppelt() == []
    beendet(nachbau, "konten")


# --- Zusammengefasster Zustand je Netz (AC-6 bis AC-8) ---

@pytest.mark.parametrize("kennungen", beide_reihenfolgen(("connected", "disabled")))
@pytest.mark.parametrize("netz", NETZE)
def test_ac6_waechter_laesst_abgeschaltete_zweite_kennung_gelten(nachbau, netz, kennungen):
    ein_netz(nachbau, netz, *kennungen)
    assert nachbau.probe("waechter").returncode == 0
    assert nachbau.datei("halt.log") == ""
    assert nachbau.zeile("waechter.jsonl")["konten"][netz] == "connected"


@pytest.mark.parametrize("kennungen", [("disabled",), *beide_reihenfolgen(
    ("disabled", "disabled"), ("connected", "reconnect_required"), ("disabled", "reconnect_required"),
    ("connected", ("disabled", WARNTEXT)), ("disabled", ("connected", WARNTEXT)),
    ("connected", ("connected", WARNTEXT)))])
@pytest.mark.parametrize("netz", NETZE)
def test_ac7_waechter_haelt_an(nachbau, netz, kennungen):
    ein_netz(nachbau, netz, *kennungen)
    nachbau.probe("waechter")
    assert nachbau.datei("halt.log"), "Wächter hat nicht angehalten"
    assert nachbau.zeile("halt.log")["grund"].startswith(f"{netz}:")


@pytest.mark.parametrize("eins, zwei, zusammen", beide_reihenfolgen(
    ("connected", "disabled", "connected"), ("disabled", "disabled", "disabled"),
    ("connected", "connecting", "connecting"), ("connecting", "disconnected", "disconnected"),
    ("connected", "disconnected", "disconnected"), ("disconnected", "disabled", "disconnected"),
    ("disconnected", "reconnect_required", "reconnect_required")))
def test_konten_nennt_je_netz_eine_zeile(nachbau, eins, zwei, zusammen):
    ein_netz(nachbau, "signal", eins, zwei)
    lauf = nachbau.probe("konten")
    assert lauf.returncode == 0
    assert sorted(lauf.stdout.splitlines()) == [f"signal {zusammen}", "whatsapp connected"]


def test_konten_verraet_einen_warntext_ohne_seinen_wortlaut(nachbau):
    ein_netz(nachbau, "signal", "connected", ("disabled", WARNTEXT))
    lauf = nachbau.probe("konten")
    assert sorted(lauf.stdout.splitlines()) == ["signal warntext", "whatsapp connected"]


def test_ein_frueher_abgelegter_lesetoken_wird_nicht_mehr_benutzt(nachbau):
    (nachbau.stand / "lesetoken").write_text("anderer-zugang")
    assert nachbau.probe("konten").returncode == 0


@pytest.mark.parametrize("fehlercode, erwartet", [(401, True), (403, True), (500, False)])
def test_konten_meldet_abgelehnten_zugang_mit_eigenem_code(nachbau, fehlercode, erwartet):
    nachbau.fehlercode = fehlercode
    rc = nachbau.probe("konten").returncode
    assert rc != 0 and (rc == 3) is erwartet


@pytest.mark.parametrize("kennungen", beide_reihenfolgen(("connected", "disabled")))
@pytest.mark.parametrize("netz", NETZE)
def test_ac8_messung_nutzt_die_aktive_kennung(nachbau, netz, kennungen):
    ein_netz(nachbau, netz, *kennungen)
    aktiv, alt = (f"{netz}-{1 + kennungen.index(s)}" for s in ("connected", "disabled"))
    nachbau.aelteste = {aktiv: "2026-10-10T08:00:00Z", alt: "2019-05-05T08:00:00Z"}
    nachbau.probe("messen")
    wert = nachbau.zeile("messwerte.jsonl")
    assert "fehler" not in wert
    assert wert["konten"] == {netz: "connected", anderes(netz): "connected"}
    tag = date.fromisoformat(wert["rueckblick"][netz])
    assert date(2026, 10, 10) <= tag <= date(2026, 10, 10) + timedelta(days=2)
    assert not [p for _, p in nachbau.aufrufe("anfrage") if f"accountIDs={alt}" in p]


@pytest.mark.parametrize("tage", beide_reihenfolgen(("2026-10-10", "2026-03-03")))
def test_rueckblick_bei_zwei_aktiven_kennungen_nimmt_den_fruehesten_tag(nachbau, tage):
    ein_netz(nachbau, "signal", "connected", "connected")
    nachbau.aelteste = {f"signal-{i}": f"{tag}T08:00:00Z" for i, tag in enumerate(tage, 1)}
    nachbau.probe("messen")
    tag = date.fromisoformat(nachbau.zeile("messwerte.jsonl")["rueckblick"]["signal"])
    assert date(2026, 3, 3) <= tag <= date(2026, 3, 5)


# --- Nur lesen (AC-9, AC-9b) ---

def art_der_anfrage(methode, adresse):
    pfad = adresse.partition("?")[0]
    return next((art for art, muster in LESELISTE.items() if methode == "GET" and re.fullmatch(muster, pfad)), None)


def test_ac9_messung_und_waechter_stellen_nur_anfragen_der_leseliste(nachbau):
    nachbau.aelteste = {"signal-1": "2026-10-10T08:00:00Z"}
    for befehl in ("messen", "waechter"):
        assert nachbau.probe(befehl).returncode == 0
    arten = {anfrage: art_der_anfrage(*anfrage) for anfrage in nachbau.aufrufe("anfrage")}
    assert [a for a, art in arten.items() if art is None] == []
    assert set(arten.values()) == set(LESELISTE)  # die Messung kam überall vorbei, der Test prüft also etwas


def test_ac9_einrichtung_holt_keinen_anderen_zugang(nachbau):
    nachbau.einrichten()
    erlaubt = {("GET", "/v1/info"), ("GET", "/v1/app/setup"), ("GET", "/v1/accounts")}
    assert set(nachbau.aufrufe("anfrage")) <= erlaubt


def test_ac9_befehl_lesetoken_gibt_es_nicht_mehr(nachbau):
    lauf = nachbau.probe("lesetoken")
    assert nachbau.aufrufe("anfrage") == []
    assert lauf.returncode != 0 and "Aufruf:" in lauf.stderr


@pytest.fixture
def probe_modul(nachbau, monkeypatch):
    for name, wert in nachbau.umgebung().items():
        if name.startswith("BEEPER_PROBE_"):
            monkeypatch.setenv(name, wert)
    monkeypatch.setattr(sys, "dont_write_bytecode", True)
    angabe = importlib.util.spec_from_file_location("beeper_probe_messung", QUELLE / "probe.py")
    modul = importlib.util.module_from_spec(angabe)
    angabe.loader.exec_module(modul)
    return modul


NICHT_GELISTET = [
    ("POST", "/v1/chats/x/messages"), ("POST", "/v1/chats/x/read"), ("POST", "/v1/accounts"),
    ("POST", "/oauth/register"), ("PUT", "/v1/chats/x"), ("PATCH", "/v1/chats/x"), ("DELETE", "/v1/chats/x"),
    ("DELETE", "/v1/accounts"), ("GET", "/"), ("GET", "/v1/info"), ("GET", "/v1/app/setup"),
    ("GET", "/oauth/authorize"), ("GET", "/v1/accounts/x"), ("GET", "/v1/chats/x/read"),
    ("GET", "/v1/chats/x/messages/1"), ("GET", "/v1/messages"), ("GET", "/v2/accounts"), ("GET", "/v1/chats/"),
    ("GET", "/v1/chats//messages"), ("GET", "//v1/accounts"),
    # Umgehungsversuche
    ("GET", "/v1/chats/../oauth"), ("GET", "/v1/chats/.."), ("GET", "/v1/chats/../messages"),
    ("GET", "/v1/chats/%2e%2e"), ("GET", "/v1/chats/%2E%2E/messages"), ("GET", "/v1/chats/x%2Fread"),
    ("GET", "/v1/chats/..%2f..%2foauth"), ("GET", "/v1/accounts?x=1"), ("GET", "/v1/chats/x?y=/messages"),
    ("GET", "/v1/chats/x#y"), ("GET", "/v1/accounts\n"), ("GET", "http://127.0.0.1:{port}/v1/accounts"),
    ("GET", "@127.0.0.1:{port}/v1/accounts"),
]


@pytest.mark.parametrize("methode, pfad", NICHT_GELISTET)
def test_ac9b_nicht_gelistete_anfrage_geht_nie_hinaus(nachbau, probe_modul, methode, pfad):
    with pytest.raises(Exception):  # noqa: B017  welche Ausnahme, bleibt der Umsetzung überlassen
        probe_modul.anfrage(methode, pfad.format(port=nachbau.port), ZUGANG)
    assert nachbau.aufrufe("anfrage") == []


@pytest.mark.parametrize("pfad", ["/v1/accounts", "/v1/chats", "/v1/chats/%21erfunden%3Abeispiel.local",
                                  "/v1/chats/%21erfunden%3Abeispiel.local/messages"])
def test_ac9b_gelistete_anfrage_kommt_an(nachbau, probe_modul, pfad):
    assert probe_modul.anfrage("GET", pfad, ZUGANG)[0] == 200
    assert nachbau.aufrufe("anfrage") == [("GET", pfad)]


def test_ac9b_folgt_keiner_umleitung(nachbau, probe_modul):
    nachbau.umleitung = "/oauth/authorize"
    assert probe_modul.anfrage("GET", "/v1/accounts", ZUGANG)[0] == 302
    assert nachbau.aufrufe("anfrage") == [("GET", "/v1/accounts")]


# --- Geräteprüfung (AC-10) ---

@pytest.mark.parametrize("folge", [["initializing"] * 6 + ["ready"], ["needs-first-sync"] * 6 + ["ready"],
                                   ["initializing"], ["needs-first-sync"]])
def test_ac10_abgleich_verlangt_keine_bestaetigung(nachbau, folge):
    """Auch wenn der Abgleich länger dauert als die Wartezeit, geht es ohne Aufforderung weiter."""
    nachbau.geraet = list(folge)
    nachbau.einrichten()
    assert nachbau.fenster("Neues Gerät bestätigen") == []
    assert ["verify"] not in nachbau.aufrufe("beeper")
    laeuft(nachbau)


@pytest.mark.parametrize("folge", [["needs-verification"], ["initializing"] * 5 + ["needs-verification"]])
def test_fehlende_bestaetigung_wird_weiter_verlangt(nachbau, folge):
    """Auch wenn sie erst nach dem Abgleich verlangt wird."""
    nachbau.geraet = list(folge)
    nachbau.einrichten(BP_WARTE_GERAET="10")
    assert len(nachbau.fenster("Neues Gerät bestätigen")) == 1
    assert ["verify"] in nachbau.aufrufe("beeper")


def ohne_anmeldung(n):
    n.ziel.unlink()
    n.setup, n.konten = "needs-login", []


def test_neu_angelegtes_konto_bekommt_seinen_schluessel(nachbau):
    ohne_anmeldung(nachbau)
    nachbau.registrieren, nachbau.geraet = True, ["initializing"]
    nachbau.einrichten()
    assert ["verify", "reset-recovery-key", "--yes", "--json"] in nachbau.aufrufe("beeper")
    assert nachbau.fenster("Neues Gerät bestätigen") == []
    laeuft(nachbau)


# --- Abbruch (AC-11, AC-13) ---

def fall(name, schritt, *vorbereitungen, **umgebung):
    return pytest.param(schritt, vorbereitungen, umgebung, id=name)


def antwort(teil, rc):
    return lambda n: n.antworten.append((teil, rc))


def setze(**werte):
    return lambda n: [setattr(n, name, wert) for name, wert in werte.items()]


def fremde_adresse(n):
    (n.tmp / "ss-zusatz").write_text('LISTEN 0 5 0.0.0.0:23373 0.0.0.0:* users:(("beeper-server",pid=1,fd=3))\n')


def fenster_schliessen(n):
    n.antworten.append(("Los geht's", lambda: os.killpg(n.prozess.pid, signal.SIGHUP) or 0))


def fenster_bleibt_offen(n):
    n.antworten.append(("Los geht's", lambda: n.prozess.wait(ZEITGRENZE)))


@pytest.mark.parametrize("schritt, vorbereitungen, umgebung", [
    fall("willkommen", "willkommen-abgebrochen", antwort("Los geht's", 1)),
    fall("fenster-geschlossen", "willkommen", fenster_schliessen),
    fall("zeitgrenze", "willkommen", fenster_bleibt_offen, BP_GRENZE="1"),
    fall("dienst-startet-nicht", "dienst-startet-nicht", setze(gesund=False)),
    fall("nicht-lokal", "nicht-lokal", fremde_adresse),
    fall("mail", "mail-abgebrochen", ohne_anmeldung, antwort("Tippe die Mail-Adresse", 1)),
    fall("code", "code-abgebrochen", ohne_anmeldung, antwort("Tippe den Code", 1)),
    fall("code-falsch", "code", ohne_anmeldung, setze(code_ok=False)),
    fall("geraetepruefung", "geraetepruefung", setze(geraet=["needs-verification"], cli_kaputt=("verify",))),
    fall("bruecken", "bruecken", setze(konten=[], cli_kaputt=("bridges list --json",))),
    fall("signal-abgebrochen", "signal-abgebrochen",
         setze(konten=[], kopplungen={"signal": [(1, None)]}), antwort("Neuen Code zeigen", 1)),
    fall("signal-dreimal", "signal", setze(konten=[], kopplungen={"signal": [(1, None)] * 3})),
    fall("whatsapp-dreimal", "whatsapp-abgebrochen",
         setze(konten=[], kopplungen={"whatsapp": [(1, None)] * 3}), antwort("Alles beenden", 1)),
])
def test_ac11_nach_jedem_abbruch_ist_alles_aus(nachbau, schritt, vorbereitungen, umgebung):
    for vorbereiten in vorbereitungen:
        vorbereiten(nachbau)
    rc = nachbau.einrichten(**umgebung)
    beendet(nachbau, schritt)
    assert rc != 0
    assert ("Die Zeit für die Einrichtung ist abgelaufen" in nachbau.ausgabe) is ("BP_GRENZE" in umgebung)


@pytest.mark.parametrize("fehlercode", [401, 403])
def test_ac13_abgelehnter_zugang_beendet_die_einrichtung(nachbau, fehlercode):
    nachbau.fehlercode, nachbau.geraet = fehlercode, ["needs-verification"]
    rc = nachbau.einrichten()
    assert nachbau.gekoppelt() == []
    beendet(nachbau, "zugang-abgelehnt")
    assert ["verify"] not in nachbau.aufrufe("beeper")  # der Zugang wird zuerst geprüft
    assert rc != 0


def test_nach_angehalten_gibt_es_keinen_neustart(nachbau):
    (nachbau.stand / "zustand").write_text("angehalten 2026-12-24T10:00:00+01:00 signal:warntext\n")
    assert nachbau.einrichten() != 0
    assert not [a for a in nachbau.aufrufe("systemctl") if a[0] in ("start", "enable", "restart")]
    assert nachbau.datei("zustand").startswith("angehalten")


# --- Texte im Fenster ---

TEXT_SIGNAL = absaetze(
    "Gleich erscheint hier ein QR-Code. Auf dem iPhone:\nSignal öffnen > Einstellungen > Gekoppelte Geräte > "
    "Neues Gerät koppeln, dann den Code scannen.",
    "Fragt Signal nach dem Nachrichtenverlauf, wähle „Nachrichtenverlauf übertragen“. Dann holt Beeper die "
    "Nachrichten der letzten 45 Tage dazu; sonst sieht es nur, was ab jetzt kommt, und Claude kann nicht messen, "
    "wie weit Beeper zurückreicht.",
    "Lass Signal offen, bis die Übertragung fertig ist.")
TEXT_WHATSAPP = absaetze(
    "Gleich erscheint ein neuer QR-Code. Auf dem iPhone:\nWhatsApp öffnen > Einstellungen > Verknüpfte Geräte > "
    "Gerät hinzufügen, dann den Code scannen.",
    "Willst du WhatsApp jetzt nicht verbinden, läuft die Probe nur mit Signal.")
UEBERTRAGUNG = "Lass Signal noch offen, bis dort die Übertragung fertig ist."


def test_text_willkommen_wenn_das_konto_schon_besteht(nachbau):
    nachbau.einrichten()
    assert nachbau.fenster()[0]["text"] == absaetze(
        "Dein Beeper-Konto ist schon angemeldet. Die Einrichtung sieht nach, ob Signal und WhatsApp noch verbunden "
        "sind, und startet dann die Probe. Das dauert wenige Minuten.",
        "Halte dein iPhone bereit, falls doch ein QR-Code zu scannen ist.",
        "Beeper liest danach eine Woche lang mit, die Probe schreibt nichts. Du kannst jederzeit abbrechen, dann "
        "wird Beeper wieder ausgeschaltet.")


def test_text_willkommen_ohne_konto_bleibt(nachbau):
    ohne_anmeldung(nachbau)
    nachbau.einrichten()
    assert nachbau.fenster()[0]["text"].startswith("Das dauert etwa 15 Minuten. Du brauchst nur dein iPhone.")


def test_text_beim_nachsehen(nachbau):
    """Als Fenster ohne Knopf oder als Zeile im Terminal; beides ist recht."""
    nachbau.einrichten()
    texte = [nachbau.ausgabe, *(f["text"] for f in nachbau.aufrufe("fenster"))]
    gezeigt = " ".join(" ".join(texte).split())
    for name in NETZE.values():
        assert f"Einen Moment: Die Einrichtung sieht nach, ob {name} verbunden ist." in gezeigt


def test_texte_der_kopplung(nachbau):
    nachbau.konten = []
    nachbau.einrichten()
    assert nachbau.titel() == ["Beeper-Probe: Einrichtung", "Signal", "WhatsApp", "Fertig"]
    assert [f["text"] for f in nachbau.fenster()[1:3]] == [TEXT_SIGNAL, TEXT_WHATSAPP]


@pytest.mark.parametrize("gekoppelt", [(), ("signal",), ("whatsapp",), ("signal", "whatsapp")])
def test_text_fertig_nennt_die_uebertragung_nur_nach_neuer_kopplung_von_signal(nachbau, gekoppelt):
    nachbau.konten = [konto(n) for n in NETZE if n not in gekoppelt]
    nachbau.einrichten()
    letztes = nachbau.fenster()[-1]
    assert letztes["titel"] == "Fertig"
    assert letztes["text"].startswith("Verbunden: Signal und WhatsApp.")
    assert (UEBERTRAGUNG in letztes["text"]) is ("signal" in gekoppelt)


# --- Einstellungen und Instanzdaten (AC-12) ---

@pytest.mark.parametrize("ohne", [None, *KONF])
def test_einrichtung_meldet_nur_mit_allen_angaben(nachbau, ohne):
    nachbau.konf(ohne)
    nachbau.einrichten()
    laeuft(nachbau)
    ziele = [a[:2] for a in nachbau.aufrufe("melder")]
    assert ziele == ([] if ohne else [["send", KONF["LEITSTAND"]]])
    assert nachbau.aufrufe("sudo") == []


@pytest.mark.parametrize("ohne", [None, *KONF])
def test_waechter_meldet_nur_mit_allen_angaben(nachbau, ohne):
    """Der Dienst ist aus: Der Wächter meldet es einmal, über das Programm und den Benutzer aus den Einstellungen."""
    nachbau.konf(ohne)
    assert nachbau.probe("waechter", BEEPER_PROBE_DIENST="inactive").returncode == 0
    assert nachbau.zeile("waechter.jsonl")["hinweis"] == "dienst-aus"
    gemeldet = [a[:-1] for a in nachbau.aufrufe("sudo")]
    erwartet = ["-u", KONF["MELDE_BENUTZER"], "-H", str(nachbau.stubs / "melder"), "send", KONF["LEITSTAND"]]
    assert gemeldet == ([] if ohne else [erwartet])


@pytest.mark.parametrize("zeichen", ["", "'", '"'])
def test_einstellungen_mit_und_ohne_anfuehrungszeichen(nachbau, zeichen):
    nachbau.konf(zeichen=zeichen)
    nachbau.probe("waechter", BEEPER_PROBE_DIENST="inactive")
    nachbau.einrichten()
    assert [a[-2] for a in nachbau.aufrufe("sudo")] == [KONF["LEITSTAND"]]
    assert [a[1] for a in nachbau.aufrufe("melder")] == [KONF["LEITSTAND"]]


def test_ohne_einstellungsdatei_beginnt_die_einrichtung_nicht(nachbau):
    (nachbau.tmp / "probe.conf").unlink()
    assert nachbau.einrichten() != 0
    assert "probe.conf fehlt" in " ".join(nachbau.ausgabe.split())
    assert nachbau.aufrufe("systemctl") == nachbau.fenster() == []


VERBOTEN = {
    "Heimatpfad": r"/home/|/Users/",
    "IP-Adresse": r"\b(?!127\.0\.0\.1\b)\d{1,3}(?:\.\d{1,3}){3}\b",
    "IPv6-Adresse": r"\b[0-9a-fA-F]{1,4}::|\b(?:[0-9a-fA-F]{1,4}:){4}",
    "Mail-Adresse": r"[\w.+-]+@[\w-]+\.[a-z]{2,}",
    "fremde Domain": r"\b(?!(?:[\w-]+\.)*beeper\.com\b)(?:[\w-]+\.)+(?:com|net|org|de|eu|io|dev|ch|at)\b",
    # Ein fest eingetragener Benutzer außer dem eigenen der Probe, als Aufruf in Bash oder Python.
    "Benutzer": r"""sudo -u ["']?(?!beeper\b)\w|["']-u["'], *["'](?!beeper\b)|^(?:User|Group)=(?!(?:beeper|root)$)""",
}


def test_ac12_keine_daten_der_instanz():
    """Der Fund nennt nur Datei, Zeile und Art, nie den Wert: Die Ausgabe steht öffentlich auf GitHub."""
    muster = dict(VERBOTEN)
    if (ich := getpass.getuser()) not in ("root", "runner", "beeper"):
        muster["eigener Benutzername"] = rf"\b{re.escape(ich)}\b"
    dateien = [d for d in sorted(QUELLE.iterdir()) if d.is_file()]
    assert {"beeper-probe", "probe.py"} <= {d.name for d in dateien}
    funde = [f"{d.name}:{nummer}: {art}" for d in dateien
             for nummer, zeile in enumerate(d.read_text().splitlines(), 1)
             for art, m in muster.items() if re.search(m, zeile)]
    assert funde == []


def test_ac12_vorlagen_liegen_im_repo():
    dienste = {"beeper-server.service", *(f"beeper-probe-{n}.{art}" for n in ("waechter", "messung")
                                          for art in ("service", "timer"))}
    assert {p.name for p in IM_REPO.glob("*.service")} | {p.name for p in IM_REPO.glob("*.timer")} == dienste
    beispiel = (IM_REPO / "beeper-probe.beispiel").read_text()
    assert all(re.search(rf"^#?\s*{name}=", beispiel, re.M) for name in KONF)
