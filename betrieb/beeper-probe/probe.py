#!/usr/bin/env python3
"""Beeper-Probe (unified-inbox #5): Messen, Wächter, Zustand der Netze.

Schreibt nur Zahlen, Netzwerknamen und Zustandswörter, nie Inhalte, Namen oder Kennungen
von Chats. Der Zugang dürfte alles; deshalb stellt `anfrage` nur Anfragen von einer festen
Leseliste (GET) und weist alles andere ab, bevor etwas hinausgeht.
"""
import datetime as dt, glob, json, os, re, shlex, shutil, subprocess, sys
import urllib.error, urllib.parse, urllib.request

API = os.environ.get("BEEPER_PROBE_API", "http://127.0.0.1:23373")
STAND = os.environ.get("BEEPER_PROBE_STAND", "/var/lib/beeper-probe")
ZIEL = os.environ.get("BEEPER_PROBE_ZIEL", "/var/lib/beeper/.beeper/targets/probe.json")
DATEN = os.environ.get("BEEPER_PROBE_DATEN", os.pathsep.join(
    ["/var/lib/beeper/daten", "/var/lib/beeper/.beeper/data-dirs/local-servers/default"])).split(os.pathsep)
KONF = os.environ.get("BEEPER_PROBE_KONF", "/etc/beeper-probe.conf")

# Die feste Leseliste: Konten, Chatliste, ein Chat, dessen Nachrichten, Suche. Eine Chat-Kennung ist genau ein
# kodiertes Pfadstück.
STUECK = r"(?:[\w.~!$&'()*+,;=:@-]|%[0-9A-Fa-f]{2})+"
LESELISTE = re.compile(rf"/v1/accounts|/v1/messages/search|/v1/chats(?:/({STUECK})(?:/messages)?)?", re.ASCII)

# Status, die eine Abmeldung oder ein Neu-Koppeln verlangen: sofort anhalten.
STATUS_HALT = {"connection_required", "reconnect_required", "attention_required", "disabled"}
# Zustände von gut nach schlecht; je Netz zählt der schlechteste. Unbekannte stehen gleich nach „verbunden“.
RANG = {"connected": 0, "connecting": 2, "disconnected": 3, **dict.fromkeys(STATUS_HALT, 4)}
# Warnzeichen in Statustext und Protokollen: sofort anhalten.
MUSTER_HALT = re.compile(r"temporar\w*[ _-]?ban|\bbanned\b|\bban(ned)? (for|until)|unofficial|official whatsapp|account (is )?(suspended|restricted)", re.I)
# Nur zusammen mit einem nicht verbundenen Konto ein Grund zum Anhalten, sonst nur gezählt.
MUSTER_ABMELDUNG = re.compile(r"logged[ _-]?out|loggedout|\b402\b", re.I)


def jetzt():
    return dt.datetime.now(dt.timezone.utc)


def iso(t):
    return t.strftime("%Y-%m-%dT%H:%M:%SZ")


class KeinRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


OEFFNER = urllib.request.build_opener(KeinRedirect)


class ZugangAbgelehnt(RuntimeError):
    """Beeper nimmt den gespeicherten Zugang nicht mehr an (401 oder 403)."""


def gelistet(methode, pfad):
    treffer = LESELISTE.fullmatch(pfad)
    if methode != "GET" or not treffer:
        return False
    kennung = urllib.parse.unquote(treffer[1] or "")
    return kennung not in (".", "..") and "/" not in kennung and "\\" not in kennung


def anfrage(methode, pfad, token=None, params=None, zeit=20):
    """Die einzige Stelle, die etwas an Beeper schickt."""
    if not gelistet(methode, pfad):
        raise PermissionError("Anfrage steht nicht auf der Leseliste")
    url = API + pfad
    if params:
        url += "?" + urllib.parse.urlencode(params, doseq=True)
    kopf = {"accept": "application/json"}
    if token:
        kopf["authorization"] = "Bearer " + token
    req = urllib.request.Request(url, headers=kopf, method=methode)
    try:
        with OEFFNER.open(req, timeout=zeit) as r:
            text = r.read().decode() or "null"
            return r.status, json.loads(text), dict(r.headers)
    except urllib.error.HTTPError as e:
        try:
            inhalt = json.loads(e.read().decode() or "null")
        except ValueError:
            inhalt = None
        return e.code, inhalt, dict(e.headers or {})


def lesen(pfad, token, params=None):
    """Nur GET; liefert JSON oder wirft."""
    status, inhalt, _ = anfrage("GET", pfad, token, params)
    if status != 200:
        fehler = ZugangAbgelehnt if status in (401, 403) else RuntimeError
        raise fehler(f"GET {pfad.split('/')[2]} -> {status}")
    return inhalt


def token():
    with open(ZIEL) as f:
        return json.load(f)["auth"]["accessToken"]


def zustand_laden(name, vorgabe):
    try:
        with open(os.path.join(STAND, name)) as f:
            return json.load(f)
    except (OSError, ValueError):
        return vorgabe


def zustand_sichern(name, wert):
    pfad = os.path.join(STAND, name)
    with open(pfad + ".neu", "w") as f:
        json.dump(wert, f)
    os.chmod(pfad + ".neu", 0o600)
    os.replace(pfad + ".neu", pfad)


def anhaengen(name, wert):
    pfad = os.path.join(STAND, name)
    with open(pfad, "a") as f:
        f.write(json.dumps(wert, ensure_ascii=False) + "\n")
    os.chmod(pfad, 0o600)


def netz(konto):
    roh = (konto.get("network") or konto.get("bridge", {}).get("type") or "?").lower()
    for n in ("whatsapp", "signal"):
        if n in roh:
            return n
    return re.sub(r"[^a-z0-9-]", "", roh)[:20] or "?"


def je_netz(konten):
    """Ein Zustand je Netz: {netz: {"status", "warntext", "kennungen"}}.

    Eine abgeschaltete Kennung zählt nur, wenn es keine andere gibt; unter den übrigen zählt der schlechteste
    Zustand. Ein Warntext zählt an jeder Kennung.
    """
    gruppen = {}
    for k in konten:
        gruppen.setdefault(netz(k), []).append(k)
    stand = {}
    for n, alle in gruppen.items():
        zaehlend = [k for k in alle if k.get("status") != "disabled"] or alle
        stand[n] = {
            "status": max((k.get("status") or "unbekannt" for k in zaehlend), key=lambda s: RANG.get(s, 1)),
            "warntext": any(MUSTER_HALT.search(k.get("statusText") or "") for k in alle),
            "kennungen": [k["accountID"] for k in zaehlend if "accountID" in k],
        }
    return stand


def systemd(*eigenschaften):
    if os.environ.get("BEEPER_PROBE_DIENST"):  # nur für den Selbsttest
        return {"ActiveState": os.environ["BEEPER_PROBE_DIENST"]}
    aus = subprocess.run(["systemctl", "show", "beeper-server", "-p", ",".join(eigenschaften)],
                         capture_output=True, text=True).stdout
    werte = dict(z.split("=", 1) for z in aus.splitlines() if "=" in z)
    return werte


def groesse(pfad):
    gesamt = 0
    for wurzel, _, dateien in os.walk(pfad):
        for d in dateien:
            try:
                gesamt += os.lstat(os.path.join(wurzel, d)).st_size
            except OSError:
                pass
    return gesamt


def alle_chats(tok):
    chats, cursor = [], None
    for _ in range(400):
        params = {"limit": 50}
        if cursor:
            params.update(cursor=cursor, direction="before")
        seite = lesen("/v1/chats", tok, params)
        chats += seite.get("items", [])
        cursor = seite.get("oldestCursor")
        if not seite.get("hasMore") or not cursor:
            break
    return chats


def frueheste(tok, konto_id):
    """Ältester Tag mit Nachricht in diesem Konto (Binärsuche über die Suche)."""
    def gibt_es(vor):
        s = lesen("/v1/messages/search", tok, {"accountIDs": [konto_id], "dateBefore": iso(vor), "limit": 1})
        return any(m.get("accountID") == konto_id for m in s.get("items", []))
    unten, oben = dt.datetime(2009, 1, 1, tzinfo=dt.timezone.utc), jetzt()
    if not gibt_es(oben):
        return None
    while (oben - unten).days > 1:
        mitte = unten + (oben - unten) / 2
        if gibt_es(mitte):
            oben = mitte
        else:
            unten = mitte
    return oben.date().isoformat()


def rueckblick(tok, kennungen):
    """Frühester Tag über alle zählenden Kennungen eines Netzes."""
    try:
        return min(filter(None, (frueheste(tok, k) for k in kennungen)), default=None)
    except Exception as e:  # noqa: BLE001  Messung darf nicht abbrechen
        return "fehler:" + type(e).__name__


def lesetest(tok, chats):
    """Gelesen-Zustand: Nachrichten ungelesener Chats abrufen, danach Zähler vergleichen."""
    zahl = {"chats": 0, "nachrichten": 0, "veraendert": 0, "uebersprungen": 0}
    for n in dict.fromkeys(map(netz, chats)):
        auswahl = sorted([c for c in chats if netz(c) == n and c.get("unreadCount")],
                         key=lambda c: c.get("lastActivity") or "", reverse=True)[:5]
        for c in auswahl:
            pfad = "/v1/chats/" + urllib.parse.quote(c["id"], safe="")
            if not gelistet("GET", pfad):  # etwa eine Kennung mit „/“
                zahl["uebersprungen"] += 1
                continue
            vor = (c.get("unreadCount"), c.get("lastReadMessageSortKey"))
            zahl["nachrichten"] += len(lesen(pfad + "/messages", tok).get("items", []))
            nach = lesen(pfad, tok)
            zahl["chats"] += 1
            if (nach.get("unreadCount"), nach.get("lastReadMessageSortKey")) != vor:
                zahl["veraendert"] += 1
    return zahl


def messen():
    t0 = jetzt()
    wert = {"zeit": iso(t0), "art": "messung"}
    s = systemd("ActiveState", "MemoryCurrent", "MemoryPeak", "NRestarts")
    wert["dienst"] = s.get("ActiveState")
    wert["neustarts"] = s.get("NRestarts")
    for k in ("MemoryCurrent", "MemoryPeak"):
        try:
            wert[k.lower() + "_mb"] = round(int(s.get(k, "")) / 2**20)
        except ValueError:
            wert[k.lower() + "_mb"] = None
    wert["daten_mb"] = [round(groesse(p) / 2**20, 1) for p in DATEN]
    platte = shutil.disk_usage("/")
    wert["platte_frei_gb"] = round(platte.free / 2**30, 1)
    if wert["dienst"] != "active":
        anhaengen("messwerte.jsonl", wert)
        return
    try:
        tok = token()
        stand = je_netz(lesen("/v1/accounts", tok))
        wert["konten"] = {n: s["status"] for n, s in stand.items()}
        chats = alle_chats(tok)
        je = {}
        for c in chats:
            n = netz(c)
            e = je.setdefault(n, {"chats": 0, "ungelesen": 0, "chats_ungelesen": 0, "gruppen": 0})
            e["chats"] += 1
            e["ungelesen"] += int(c.get("unreadCount") or 0)
            e["chats_ungelesen"] += 1 if c.get("unreadCount") else 0
            e["gruppen"] += 1 if c.get("type") == "group" else 0
        wert["chats"] = je
        try:
            wert["lesetest"] = lesetest(tok, chats)
        finally:  # Rückblick einmal am Tag, auch wenn der Lesetest scheitert.
            z = zustand_laden("rueckblick.json", {})
            if not z.get("zuletzt") or (t0 - dt.datetime.fromisoformat(z["zuletzt"])).total_seconds() > 20 * 3600:
                wert["rueckblick"] = {n: rueckblick(tok, s["kennungen"]) for n, s in stand.items()}
                if not any(str(tag).startswith("fehler:") for tag in wert["rueckblick"].values()):
                    zustand_sichern("rueckblick.json", {"zuletzt": t0.isoformat()})
    except Exception as e:  # noqa: BLE001
        wert["fehler"] = type(e).__name__ + ":" + str(e)[:80]
    wert["dauer_s"] = round((jetzt() - t0).total_seconds(), 1)
    anhaengen("messwerte.jsonl", wert)


def protokoll_treffer(minuten):
    """Zählt Warnmuster in Journal und Beeper-Protokollen der letzten Minuten; gibt nur Zahlen."""
    try:
        texte = [subprocess.run(["journalctl", "-u", "beeper-server", "--since", f"-{minuten}min", "-o", "cat",
                                 "--no-pager"], capture_output=True, text=True).stdout]
    except FileNotFoundError:
        texte = []
    grenze = jetzt().timestamp() - minuten * 60
    for basis in DATEN:
        for pfad in glob.glob(os.path.join(basis, "logs", "**", "*"), recursive=True):
            try:
                if os.path.isfile(pfad) and os.path.getmtime(pfad) >= grenze:
                    with open(pfad, "rb") as f:
                        f.seek(max(0, os.path.getsize(pfad) - 512 * 1024))
                        texte.append(f.read().decode("utf-8", "replace"))
            except OSError:
                pass
    gesamt = "\n".join(texte)
    return len(MUSTER_HALT.findall(gesamt)), len(MUSTER_ABMELDUNG.findall(gesamt))


def einstellungen():
    """NAME=wert je Zeile, mit oder ohne Anführungszeichen; dieselbe Datei liest die Einrichtung als Shell."""
    werte = {}
    try:
        with open(KONF) as f:
            for zeile in f:
                for teil in shlex.split(zeile, comments=True):
                    name, _, wert = teil.partition("=")
                    werte[name] = wert
    except (OSError, ValueError):
        pass
    return werte


def melden(text):
    """Fehlt eine der drei Angaben, wird nichts gemeldet."""
    e = einstellungen()
    leitstand, benutzer, programm = (e.get(n) for n in ("LEITSTAND", "MELDE_BENUTZER", "MELDE_PROGRAMM"))
    if leitstand and benutzer and programm:
        subprocess.run(["sudo", "-u", benutzer, "-H", programm, "send", leitstand, text],
                       capture_output=True, timeout=30)


def anhalten(grund):
    if os.environ.get("BEEPER_PROBE_DIENST"):  # Selbsttest: nur vermerken
        anhaengen("halt.log", {"grund": grund})
        return
    subprocess.run(["/usr/local/sbin/beeper-probe", "halt", grund], capture_output=True)
    melden(f"Beeper-Probe (#5) angehalten, Grund: {grund}. Dienst ist aus, nichts wurde neu verbunden. "
           "Nächster Schritt: Messwerte auswerten und Ergebnis ins Issue #5.")


def konten_pruefen(z, wert):
    """Fragt die Konten ab und zählt in z mit; liefert den Grund zum Anhalten oder None.

    „Getrennt“ und „verschwunden“ zählen für erwartete und gesehene Netze, „verbindet sich gerade“ nur für gesehene:
    Nach einer frischen Kopplung kann die Übertragung lange dauern. Es reichen drei Läufe in Folge „getrennt“ oder
    sechs ohne Verbindung.
    """
    grund, getrennt = None, z.setdefault("getrennt", {})
    alle = {n: (s["status"], s["warntext"]) for n, s in je_netz(lesen("/v1/accounts", token())).items()}
    wert["konten"] = {n: s for n, (s, _) in alle.items()}
    stand = {n: v for n, v in alle.items() if n in ("whatsapp", "signal")}
    z["offen"] = any(s != "connected" for s, _ in stand.values())
    erwartet = [*z.get("erwartet", []), *z["gesehen"]]
    for n in erwartet:
        if n not in stand:
            grund = f"{n}:verschwunden"
    for n, (status, warntext) in stand.items():
        if n not in z["gesehen"] and status == "connected":
            z["gesehen"].append(n)
        getrennt[n] = getrennt.get(n, 0) + 1 if status == "disconnected" and n in erwartet else 0
        if warntext:
            grund = f"{n}:warntext"
        elif status in STATUS_HALT:
            grund = f"{n}:{status}"
        elif getrennt[n] or (status == "connecting" and n in z["gesehen"]):
            z["nicht_verbunden"][n] = z["nicht_verbunden"].get(n, 0) + 1
            if getrennt[n] >= 3 or z["nicht_verbunden"][n] >= 6:
                grund = f"{n}:{status}-dauerhaft"
        else:
            z["nicht_verbunden"][n] = 0
    return grund


def protokoll_pruefen(wert, offen):
    """Grund zum Anhalten aus den Protokollen; ein Abmeldemuster zählt nur, wenn ein Netz nicht verbunden ist."""
    hart, abmeldung = protokoll_treffer(6)
    wert["treffer"] = {"warnung": hart, "abmeldung": abmeldung}
    if hart:
        return "protokoll:warnung"
    return "protokoll:abmeldung" if abmeldung and offen else None


def waechter():
    z = zustand_laden("waechter.json", {})
    z.setdefault("gesehen", [])
    z.setdefault("nicht_verbunden", {})
    wert = {"zeit": iso(jetzt()), "art": "waechter"}
    s = systemd("ActiveState")
    wert["dienst"] = s.get("ActiveState")
    if wert["dienst"] != "active":
        wert["hinweis"] = "dienst-aus"
        if not z.get("aus_gemeldet"):
            melden("Beeper-Probe (#5): Der Beeper-Dienst läuft nicht mehr. Wächter hat nichts neu gestartet.")
            z["aus_gemeldet"] = True
        zustand_sichern("waechter.json", z)
        anhaengen("waechter.jsonl", wert)
        return
    z["aus_gemeldet"] = False
    # Bis die Konten gelesen sind, gilt der Stand vom letzten Mal.
    z.setdefault("offen", any(z["nicht_verbunden"].values()))
    grund = None
    try:
        try:
            grund = konten_pruefen(z, wert)
        finally:  # auch wenn die Konten nicht lesbar sind
            aus_protokoll = protokoll_pruefen(wert, z["offen"])
            grund = grund or aus_protokoll
    except Exception as e:  # noqa: BLE001
        wert["fehler"] = type(e).__name__
        z["fehler_folge"] = z.get("fehler_folge", 0) + 1
        if z["fehler_folge"] == 6 and not grund:
            melden("Beeper-Probe (#5): Der Wächter erreicht den Beeper-Dienst seit 30 Minuten nicht. Nichts angehalten.")
    else:
        z["fehler_folge"] = 0
    wert["grund"] = grund
    zustand_sichern("waechter.json", z)
    anhaengen("waechter.jsonl", wert)
    if grund:
        anhalten(grund)


def konten():
    """Kurzer Stand für die Einrichtung: je Netz eine Zeile; 3 = Zugang abgelehnt. Ein Warntext nur als Wort."""
    try:
        stand = je_netz(lesen("/v1/accounts", token()))
    except ZugangAbgelehnt:
        return 3
    for n, s in stand.items():
        print(n, "warntext" if s["warntext"] else s["status"])


if __name__ == "__main__":
    os.umask(0o077)
    befehl = sys.argv[1] if len(sys.argv) > 1 else ""
    aufgabe = {"messen": messen, "waechter": waechter, "konten": konten}.get(befehl)
    if not aufgabe:
        sys.exit("Aufruf: probe.py messen|waechter|konten")
    sys.exit(aufgabe() or 0)
