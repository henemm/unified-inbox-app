#!/usr/bin/env python3
"""Beeper-Wächter für den Dauerbetrieb (unified-inbox #355, Teil 2). Löst den Wächter der Probe (#5) ab.

Alle fünf Minuten: Misst je Netz die Aktivität (Alter der jüngsten Chat-Aktivität) statt des Kontostatus, denn der Eintrag
mit den Daten steht bei Beeper auf „disabled“. Jedes Netz hat seine eigene Schwelle (Signal hat wenig Verkehr).
- Stille über der Schwelle: nur melden (einmal je Störung); sie gefährdet das Konto nicht.
- Warnzeichen (Neu-Verbinden verlangt, Sperre im Text oder Protokoll, Netz verschwunden, Abmeldung bei Stille):
  Beeper Server anhalten und melden. Danach tut der Wächter nichts mehr, bis jemand `freigeben` aufruft.
- LinkedIn (#8, nur mit LINKEDIN=an): Ein Warnzeichen, das sicher nur LinkedIn betrifft, trennt allein die LinkedIn-Anmeldung.
  Gelingt das nicht nachweislich, wird Beeper Server angehalten. Verschwindet LinkedIn von selbst, wird nur gemeldet.
Er verbindet nie neu, startet nie etwas und fragt nur von einer festen Leseliste (GET Konten, GET Chatliste) ab; die einzige
andere Anfrage ist das Trennen der LinkedIn-Anmeldung.
Geschrieben werden nur Zahlen, Netzwerknamen und Zustandswörter, nie Inhalte, Namen oder Kennungen von Chats.
Aufruf: waechter.py waechter | stand | freigeben
"""
import datetime as dt, glob, json, os, re, shlex, subprocess, sys, time
import urllib.error, urllib.parse, urllib.request

E = "BEEPER_WAECHTER_"
API = os.environ.get(E + "API", "http://127.0.0.1:23373")
STAND = os.environ.get(E + "STAND", "/var/lib/beeper-waechter")
ZIEL = os.environ.get(E + "ZIEL", "/var/lib/beeper/.beeper/targets/probe.json")
KONF = os.environ.get(E + "KONF", "/etc/beeper-waechter.conf")
DATEN = os.environ.get(E + "DATEN", os.pathsep.join(
    ["/var/lib/beeper/daten", "/var/lib/beeper/.beeper/data-dirs/local-servers/default"])).split(os.pathsep)
DIENST = "beeper-server.service"
NETZE = ("whatsapp", "signal")
NAMEN = {"whatsapp": "WhatsApp", "signal": "Signal"}
# Stunden ohne jede Aktivität, ab denen Stille gemeldet wird. Gemessen 25. bis 27.12.2026: WhatsApp größte Lücke 23 Std.
# (Nacht 14 Std.), Signal Median 7 Std., größte Lücke 48 Std. Änderbar in der Einstellungsdatei (SCHWELLE_<NETZ>_STUNDEN).
SCHWELLE = {"whatsapp": 36.0, "signal": 168.0}
SEITEN_HOECHSTENS = 10

LESELISTE = re.compile(r"/v1/accounts|/v1/chats")
STATUS_HALT = {"connection_required", "reconnect_required", "attention_required"}
MUSTER_HALT = re.compile(r"temporar\w*[ _-]?ban|\bbanned\b|\bban(ned)? (for|until)|unofficial|official whatsapp|account (is )?(suspended|restricted)", re.I)
MUSTER_ABMELDUNG = re.compile(r"logged[ _-]?out|loggedout|\b402\b", re.I)
LINKEDIN = "linkedin"
LINKEDIN_ABMELDUNG = re.compile(r"logged[ _-]?out|loggedout", re.I)  # 402 ist ein Code von WhatsApp
LINKEDIN_BRUECKE = re.compile(r"[a-z0-9._-]*linkedin[a-z0-9._-]*", re.I)
NACHSEHEN = (0, 5, 15)  # Sekunden vor jedem Blick in die Kontoliste nach dem Trennen


def jetzt():
    return dt.datetime.now(dt.timezone.utc)


def iso(t):
    return t.strftime("%Y-%m-%dT%H:%M:%SZ")


class KeinRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


OEFFNER = urllib.request.build_opener(urllib.request.ProxyHandler({}), KeinRedirect)


class ZugangAbgelehnt(RuntimeError):
    """Beeper nimmt den gespeicherten Zugang nicht mehr an (401 oder 403)."""


def anfrage(methode, pfad, token, params=None):
    """Alle Abfragen an Beeper: nur GET auf Konten und Chatliste."""
    if methode != "GET" or not LESELISTE.fullmatch(pfad):
        raise PermissionError("Anfrage steht nicht auf der Leseliste")
    url = API + pfad + ("?" + urllib.parse.urlencode(params) if params else "")
    return _senden(urllib.request.Request(url, headers={"accept": "application/json", "authorization": "Bearer " + token}, method="GET"), pfad)


def _senden(req, pfad):
    try:
        with OEFFNER.open(req, timeout=15) as r:
            return json.loads(r.read(50_000_000).decode() or "null")
    except urllib.error.HTTPError as e:
        raise (ZugangAbgelehnt if e.code in (401, 403) else RuntimeError)(f"{req.method} {pfad} -> {e.code}") from None


def zustand_laden():
    try:
        with open(os.path.join(STAND, "zustand.json")) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def zustand_sichern(z):
    os.makedirs(STAND, mode=0o700, exist_ok=True)
    pfad = os.path.join(STAND, "zustand.json")
    with open(pfad + ".neu", "w") as f:
        json.dump(z, f)
    os.replace(pfad + ".neu", pfad)


def vermerken(wert):
    os.makedirs(STAND, mode=0o700, exist_ok=True)
    pfad = os.path.join(STAND, "waechter.jsonl")
    with open(pfad, "a") as f:
        f.write(json.dumps(wert, ensure_ascii=False) + "\n")
    os.chmod(pfad, 0o600)


def einstellungen():
    """NAME=wert je Zeile, mit oder ohne Anführungszeichen."""
    werte = {}
    try:
        with open(KONF) as f:
            zeilen = f.readlines()
    except OSError:
        return werte
    for zeile in zeilen:  # eine kaputte Zeile verwirft nur sich selbst
        try:
            for teil in shlex.split(zeile, comments=True):
                name, _, wert = teil.partition("=")
                werte[name] = wert
        except ValueError:
            pass
    return werte


def schwellen():
    e, aus = einstellungen(), dict(SCHWELLE)
    for n in NETZE:
        try:
            aus[n] = float(e.get(f"SCHWELLE_{n.upper()}_STUNDEN", aus[n]))
        except ValueError:
            pass
    return aus


def melden(betreff, text, prio="high"):
    """Meldet über Claude MQ (send.sh <Absender> <Empfänger> <Priorität> <Betreff> <Text>). Nur „high“ geht auch an Telegram.
    Fehlt eine der vier Angaben, wird nichts gemeldet."""
    e = einstellungen()
    benutzer, programm, absender, empfaenger = (e.get(n) for n in ("MELDE_BENUTZER", "MELDE_PROGRAMM", "MELDE_ABSENDER", "MELDE_EMPFAENGER"))
    if not (benutzer and programm and absender and empfaenger):
        return False
    try:
        return subprocess.run(["sudo", "-u", benutzer, "-H", programm, absender, empfaenger, prio, "Beeper-Wächter: " + betreff, text],
                              capture_output=True, timeout=30).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def systemctl(*args):
    """is-active: ob der Dienst läuft; sonst ob der Befehl gelang."""
    r = subprocess.run(["systemctl", *args], capture_output=True, text=True)
    return r.stdout.strip() == "active" if args[0] == "is-active" else r.returncode == 0


def token():
    with open(ZIEL) as f:
        return json.load(f)["auth"]["accessToken"]


def netz(eintrag):
    roh = str(eintrag.get("network") or (eintrag.get("bridge") or {}).get("type") or "?").lower()
    return next((n for n in (*NETZE, LINKEDIN) if n in roh), re.sub(r"[^a-z0-9-]", "", roh)[:20] or "?")


def zeit(text):
    try:
        t = dt.datetime.fromisoformat(text.replace("Z", "+00:00"))
    except (AttributeError, ValueError):
        return None
    return t if t.tzinfo else None


def aktivitaet(tok):
    """Jüngste Chat-Aktivität je Netz (egal unter welcher Konto-Kennung); None, wenn es keinen Chat gibt."""
    neueste, cursor = dict.fromkeys(NETZE), None
    for _ in range(SEITEN_HOECHSTENS):
        seite = anfrage("GET", "/v1/chats", tok, {"limit": 200, **({"cursor": cursor, "direction": "before"} if cursor else {})})
        for c in seite["items"]:
            n, t = netz(c), zeit(c.get("lastActivity"))
            if n in neueste and t and t <= jetzt() + dt.timedelta(minutes=10) and (neueste[n] is None or t > neueste[n]):
                neueste[n] = t
        cursor = seite.get("oldestCursor")
        if not (seite.get("hasMore") and isinstance(cursor, str) and cursor):
            break
    return neueste


def konten_pruefen(konten, z):
    """Grund zum Anhalten aus den Konten oder None. Der Status „disabled“ ist hier normal und zählt nicht.
    „Verschwunden“ zählt erst beim zweiten Lauf in Folge: Beim Start des Servers ist die Liste kurz leer."""
    fehlt = z.setdefault("fehlt", {})
    for n in NETZE:
        eigene = [k for k in konten if netz(k) == n]
        fehlt[n] = 0 if eigene else fehlt.get(n, 0) + 1
        if fehlt[n] >= 2:
            return f"{n}:verschwunden"
        if not eigene:
            continue
        if grund := warnzeichen(eigene):
            return f"{n}:{grund}"
    return None


def warnzeichen(eigene):
    for k in eigene:
        if MUSTER_HALT.search(k.get("statusText") or ""):
            return "warntext"
        if k.get("status") in STATUS_HALT:
            return k["status"]
    return None


def nur_linkedin(zeile, kennungen):
    """Ob eine Protokollzeile sicher allein zu LinkedIn gehört. Im Zweifel nein: Dann gilt sie für alle Netze."""
    klein = zeile.lower()
    return (LINKEDIN in klein or any(k in zeile for k in kennungen)) and not any(n in klein for n in NETZE)


def linkedin_trennen(tok, eigene):
    """Meldet nur LinkedIn bei Beeper ab: die einzige Anfrage, die etwas verändert. True erst, wenn die Kontoliste kein LinkedIn
    mehr nennt; was die Antworten sagen, zählt nicht."""
    for bruecke, anmeldung in {((k.get("bridge") or {}).get("id") or "", k.get("loginID") or "") for k in eigene}:
        if not (LINKEDIN_BRUECKE.fullmatch(bruecke) and anmeldung):
            continue
        pfad = f"/v1/bridges/{bruecke}/logins/{urllib.parse.quote(anmeldung, safe='')}/remove"
        try:
            _senden(urllib.request.Request(API + pfad, data=b'{"scope": "current-device"}', method="POST", headers={
                "accept": "application/json", "content-type": "application/json", "authorization": "Bearer " + tok}), pfad)
        except (OSError, ValueError, RuntimeError):
            pass
    for sekunden in NACHSEHEN:
        time.sleep(sekunden)
        try:
            if not any(netz(k) == LINKEDIN for k in anfrage("GET", "/v1/accounts", tok)):
                return True
        except (OSError, ValueError, RuntimeError):
            pass
    return False


def linkedin_pruefen(tok, konten, z, hart, abmeldung):
    """Behandelt Warnzeichen von LinkedIn. Liefert nur dann einen Grund, Beeper Server anzuhalten, wenn es sich nicht trennen lässt.
    `konten` ist None, wenn Beeper nicht antwortete: Ein Warnzeichen wartet dann einen Lauf lang, danach wird angehalten."""
    li = z.setdefault(LINKEDIN, {"da": False, "fehlt": 0})
    grund = li.pop("wartet", None) or ("protokoll:warnung" if hart else "protokoll:abmeldung" if abmeldung else None)
    if konten is None:
        if not (li["da"] and grund):
            return None
        li["wartet"], li["laeufe"] = grund, li.get("laeufe", 0) + 1
        return f"linkedin:{grund}:nicht-getrennt" if li["laeufe"] >= 2 else None
    li["laeufe"] = 0
    eigene = [k for k in konten if netz(k) == LINKEDIN]
    if not eigene:
        li["fehlt"] += 1
        if li["da"] and li["fehlt"] >= 2:
            li.update(da=False, weg=True)
            melden("LinkedIn nicht mehr verbunden", "Beeper-Wächter (#8): LinkedIn ist bei Beeper nicht mehr angemeldet. WhatsApp und Signal laufen "
                   "weiter, nichts wurde neu verbunden. LinkedIn-Nachrichten kommen wie vorher stündlich.")
        return None
    if li.pop("weg", None):
        melden("LinkedIn wieder verbunden", "Beeper-Wächter (#8): LinkedIn ist bei Beeper wieder angemeldet und wird wieder beobachtet.", "low")
    li.update(da=True, fehlt=0)
    grund = warnzeichen(eigene) or grund
    if not grund:
        return None
    if not linkedin_trennen(tok, eigene):
        return f"linkedin:{grund}:nicht-getrennt"
    li.update(da=False, weg=True)
    zustand_sichern(z)  # erst festhalten, dann melden
    melden("LinkedIn getrennt", f"Beeper-Wächter (#8) hat nur LinkedIn bei Beeper abgemeldet, Grund: {grund}. WhatsApp und Signal laufen weiter, "
           "nichts wurde neu verbunden. LinkedIn-Nachrichten kommen wie vorher stündlich. Ob LinkedIn wieder verbunden wird, entscheidet der Betreiber.")
    return None


def protokoll_treffer(z, linkedin=None):
    """Zählt Warnmuster in dem, was seit dem letzten Lauf neu in Journal und Beeper-Protokollen steht; gibt nur Zahlen:
    (Warnung, Abmeldung) für alle Netze, dann dasselbe für LinkedIn. `linkedin` sind dessen Anmelde-Kennungen; None: nicht getrennt zählen.
    Beim ersten Lauf wird nur der aktuelle Stand der Dateien vermerkt, damit Altes nie wieder zählt (auch nach `freigeben`)."""
    seit = z.get("log_bis")
    try:
        texte = [subprocess.run(["journalctl", "-u", "beeper-server", "--since", seit or "-6min", "-o", "cat", "--no-pager"],
                                capture_output=True, text=True).stdout]
    except FileNotFoundError:
        texte = []
    z["log_bis"] = jetzt().strftime("%Y-%m-%d %H:%M:%S UTC")
    lage = z.setdefault("lage", {})
    for basis in DATEN:
        for pfad in glob.glob(os.path.join(basis, "logs", "**", "*"), recursive=True):
            try:
                if not os.path.isfile(pfad):
                    continue
                groesse = os.path.getsize(pfad)
                ab = lage.get(pfad, groesse)  # unbekannte Datei: erst ab jetzt
                ab = 0 if groesse < ab else ab  # kürzer geworden: neu angefangen
                lage[pfad] = groesse
                with open(pfad, "rb") as f:
                    f.seek(max(ab, groesse - 512 * 1024))
                    texte.append(f.read().decode("utf-8", "replace"))
            except OSError:
                pass
    alle, eigene = [], []
    for zeile in "\n".join(texte).split("\n"):
        (eigene if linkedin is not None and nur_linkedin(zeile, linkedin) else alle).append(zeile)
    gesamt, eigen = "\n".join(alle), "\n".join(eigene)
    return (len(MUSTER_HALT.findall(gesamt)), len(MUSTER_ABMELDUNG.findall(gesamt)),
            len(MUSTER_HALT.findall(eigen)), len(LINKEDIN_ABMELDUNG.findall(eigen)))


def anhalten(z, grund):
    aus = systemctl("disable", "--now", DIENST)
    z["angehalten"] = {"zeit": iso(jetzt()), "grund": grund}
    zustand_sichern(z)  # zuerst festhalten, dann melden: Eine Meldung, die scheitert, darf den Vermerk nicht verlieren
    gesendet = melden("angehalten", f"Beeper-Wächter (#355) hat angehalten, Grund: {grund}. "
           + ("Beeper Server ist aus" if aus else "ACHTUNG: Beeper Server ließ sich nicht ausschalten") + ", nichts wurde neu verbunden. "
           "Der Wächter tut nichts mehr, bis jemand freigibt. Nächster Schritt: Lage prüfen, der Betreiber entscheidet.")
    z["angehalten"]["gemeldet"] = bool(gesendet)


def waechter():
    """Ein Lauf. Jede unerwartete Ausnahme steht als Wort im Protokoll; der Herzschlag bleibt dann aus."""
    wert = {"zeit": iso(jetzt()), "art": "waechter"}
    try:
        if lauf(wert):
            herzschlag(wert)
    except Exception as e:  # noqa: BLE001
        wert["fehler"] = "ausnahme:" + type(e).__name__
        vermerken(wert)
        raise SystemExit(1)


def lauf(wert):
    """True, wenn der Lauf ohne Fehler zu Ende ging."""
    z = zustand_laden()
    if z.get("angehalten"):
        return True
    if not systemctl("is-active", DIENST):
        wert["hinweis"] = "dienst-aus"
        if not z.get("aus_gemeldet"):
            melden("Beeper Server läuft nicht", "Beeper-Wächter (#355): Beeper Server läuft nicht. Der Wächter startet nichts neu.")
            z["aus_gemeldet"] = True
        zustand_sichern(z)
        vermerken(wert)
        return False
    if z.get("aus_gemeldet"):
        melden("Beeper Server läuft wieder", "Beeper-Wächter (#355): Beeper Server läuft wieder. Störung vorbei.", "low")
    z["aus_gemeldet"] = False
    grund, still, tok, konten = None, {}, None, None
    mit_linkedin = einstellungen().get("LINKEDIN", "").lower() == "an"
    try:
        tok = token()
        antwort = anfrage("GET", "/v1/accounts", tok)
        if not isinstance(antwort, list) or not all(isinstance(k, dict) for k in antwort):
            raise ValueError("unerwartete Antwort")
        konten = antwort
        grund = konten_pruefen(konten, z)
        schwelle, aktiv = schwellen(), aktivitaet(tok)
        wert["alter_h"] = {n: None if t is None else round((jetzt() - t).total_seconds() / 3600, 1) for n, t in aktiv.items()}
        still = {n: a is None or a > schwelle[n] for n, a in wert["alter_h"].items()}
        if z.get("abgelehnt_gemeldet"):
            melden("Zugang wieder angenommen", "Beeper-Wächter (#355): Beeper nimmt den gespeicherten Zugang wieder an. Störung vorbei.", "low")
        if z.get("fehler_folge", 0) >= 6:
            melden("Beeper Server wieder erreichbar", "Beeper-Wächter (#355): Der Wächter erreicht Beeper Server wieder. Störung vorbei.", "low")
        z["fehler_folge"], z["abgelehnt_gemeldet"] = 0, False
    except ZugangAbgelehnt:
        wert["fehler"] = "zugang-abgelehnt"
        if not z.get("abgelehnt_gemeldet"):
            melden("Zugang abgelehnt", "Beeper-Wächter (#355): Beeper lehnt den gespeicherten Zugang ab. Nichts angehalten, nichts neu verbunden.")
            z["abgelehnt_gemeldet"] = True
    except Exception as e:  # noqa: BLE001
        wert["fehler"] = type(e).__name__
        z["fehler_folge"] = z.get("fehler_folge", 0) + 1
        if z["fehler_folge"] == 6:
            melden("Beeper Server nicht erreichbar", "Beeper-Wächter (#355): Der Wächter erreicht Beeper Server seit 30 Minuten nicht. Nichts angehalten.")
    kennungen = [k["loginID"] for k in konten or [] if netz(k) == LINKEDIN and k.get("loginID")]
    hart, abmeldung, li_hart, li_abmeldung = protokoll_treffer(z, kennungen if mit_linkedin else None)
    wert["treffer"] = {"warnung": hart, "abmeldung": abmeldung}
    if abmeldung:
        z["abmeldung_zeit"] = iso(jetzt())
    zuletzt = zeit(z.get("abmeldung_zeit"))  # eine Abmeldung zählt einen Tag lang, wenn danach oder dabei ein Netz still ist
    jung = zuletzt is not None and jetzt() - zuletzt < dt.timedelta(hours=24)
    grund = grund or ("protokoll:warnung" if hart else "protokoll:abmeldung" if jung and any(still.values()) else None)
    if mit_linkedin:
        wert["linkedin"] = {"warnung": li_hart, "abmeldung": li_abmeldung}
        grund = grund or linkedin_pruefen(tok, konten, z, li_hart, li_abmeldung)
        wert["linkedin"]["verbunden"] = z.get(LINKEDIN, {}).get("da", False)
    wert["grund"] = grund
    if grund:
        anhalten(z, grund)
    else:
        gemeldet = z.setdefault("still", {})
        for n, ist in still.items():
            if gemeldet.get(n) and not ist:
                melden(f"{NAMEN[n]} wieder aktiv", f"Beeper-Wächter (#355): {NAMEN[n]} ist wieder aktiv. Stille vorbei.", "low")
            if ist and not gemeldet.get(n):
                alter = wert["alter_h"][n]
                melden(f"{NAMEN[n]} ist still", f"Beeper-Wächter (#355): {NAMEN[n]} ist still"
                       + (f" seit {alter:g} Stunden" if alter is not None else ": kein Chat gefunden")
                       + f" (Schwelle {schwellen()[n]:g} Stunden). Nichts angehalten, nichts neu verbunden.", "normal")
            gemeldet[n] = ist
    zustand_sichern(z)
    vermerken(wert)
    return "fehler" not in wert


def herzschlag(wert):
    """Meldet nur nach einem Lauf ohne Fehler an BetterStack (HEARTBEAT_URL in den Einstellungen); sonst nichts."""
    url = einstellungen().get("HEARTBEAT_URL")
    if url and url.startswith("https://") and not wert.get("fehler") and wert.get("dienst") != "inactive":
        try:
            OEFFNER.open(url, timeout=10).close()
        except (OSError, ValueError):
            pass


def freigeben():
    """Hebt nur den Vermerk „angehalten“ auf. Beeper Server wird dabei nicht gestartet und nichts verbunden."""
    z = zustand_laden()
    if z.pop("angehalten", None):
        melden("freigegeben", "Beeper-Wächter (#355): Der Wächter wurde freigegeben und wacht wieder. Beeper Server wurde dabei nicht gestartet.", "low")
    zustand_sichern(z)


def stand():
    z = zustand_laden()
    print("zustand:", "angehalten " + json.dumps(z["angehalten"]) if z.get("angehalten") else "wacht")
    try:
        with open(os.path.join(STAND, "waechter.jsonl")) as f:
            print(f.readlines()[-1].strip())
    except (OSError, IndexError):
        pass


if __name__ == "__main__":
    os.umask(0o077)
    aufgabe = {"waechter": waechter, "stand": stand, "freigeben": freigeben}.get(sys.argv[1] if len(sys.argv) > 1 else "")
    if not aufgabe:
        sys.exit("Aufruf: waechter.py waechter|stand|freigeben")
    sys.exit(aufgabe() or 0)
