"""Prototyp der Wissensschicht in der Datenbank (#287, nur für den Messlauf): ein kleiner MCP-Server über stdio.

Werkzeuge: akten_suchen, akte_lesen, extrakt_schreiben, akte_schreiben. Belege werden geprüft: Jede Nummer muss eine bekannte
Nachricht sein (Liste aus der Umgebung WISSEN_NACHRICHTEN), sonst lehnt der Dienst ab. Jede Änderung einer Akte bleibt als
Fassung erhalten. Nur erfundene Daten.
"""
import json
import os
import re
import sqlite3
import sys

DB = sqlite3.connect(os.environ["WISSEN_DB"])
DB.executescript("""
CREATE TABLE IF NOT EXISTS akten (art TEXT, schluessel TEXT, titel TEXT, text TEXT, fassung INTEGER, PRIMARY KEY (art, schluessel));
CREATE TABLE IF NOT EXISTS fassungen (art TEXT, schluessel TEXT, fassung INTEGER, text TEXT);
CREATE TABLE IF NOT EXISTS extrakte (nachricht INTEGER PRIMARY KEY, text TEXT, person TEXT, vorgang TEXT);
CREATE TABLE IF NOT EXISTS verweise (art TEXT, schluessel TEXT, nachricht INTEGER);
""")
BEKANNT = set(json.loads(os.environ.get("WISSEN_NACHRICHTEN", "[]")))
_NR = re.compile(r"\bn(\d+)\b")


class Abgelehnt(Exception):
    pass


def _belege(text, belege):
    nrs = {int(b) for b in belege or []} | {int(x) for x in _NR.findall(text or "")}
    falsch = sorted(n for n in nrs if n not in BEKANNT)
    if falsch:
        raise Abgelehnt(f"beleg_unbekannt: {falsch}")
    if not nrs:
        raise Abgelehnt("beleg_fehlt")
    return nrs


def akten_suchen(text):
    w = f"%{text}%"
    zeilen = DB.execute("SELECT art, schluessel, titel FROM akten WHERE titel LIKE ? OR text LIKE ? OR schluessel LIKE ? LIMIT 20",
                        (w, w, w)).fetchall()
    return "\n".join(f"{a}/{s}: {t}" for a, s, t in zeilen) or "keine Treffer"


def akten_liste():
    return "\n".join(f"{a}/{s}: {t}" for a, s, t in DB.execute("SELECT art, schluessel, titel FROM akten ORDER BY art, schluessel")) or "keine Akten"


def akte_lesen(art, schluessel):
    z = DB.execute("SELECT titel, text FROM akten WHERE art = ? AND schluessel = ?", (art, schluessel)).fetchone()
    if not z:
        return "keine solche Akte"
    feld = "person" if art == "person" else "vorgang"
    ex = DB.execute(f"SELECT nachricht, text FROM extrakte WHERE {feld} = ? ORDER BY nachricht", (schluessel,)).fetchall()
    return f"# {z[0]}\n{z[1]}\n\n## Extrakte\n" + "\n".join(f"- n{n}: {t}" for n, t in ex)


def extrakt_schreiben(nachricht, text, person=None, vorgang=None, belege=None):
    _belege(text, [nachricht] + list(belege or []))
    DB.execute("INSERT OR REPLACE INTO extrakte VALUES (?, ?, ?, ?)", (int(nachricht), text, person, vorgang))
    DB.commit()
    return "gespeichert"


def akte_schreiben(art, schluessel, titel, text, belege=None):
    if art not in ("person", "vorgang") or not re.fullmatch(r"[a-z0-9äöüß-]{2,60}", schluessel or ""):
        raise Abgelehnt("eingabe")
    nrs = _belege(text, belege)
    alt = DB.execute("SELECT fassung FROM akten WHERE art = ? AND schluessel = ?", (art, schluessel)).fetchone()
    fassung = (alt[0] if alt else 0) + 1
    DB.execute("INSERT OR REPLACE INTO akten VALUES (?, ?, ?, ?, ?)", (art, schluessel, titel, text, fassung))
    DB.execute("INSERT INTO fassungen VALUES (?, ?, ?, ?)", (art, schluessel, fassung, text))
    DB.execute("DELETE FROM verweise WHERE art = ? AND schluessel = ?", (art, schluessel))
    DB.executemany("INSERT INTO verweise VALUES (?, ?, ?)", [(art, schluessel, n) for n in nrs])
    DB.commit()
    return f"gespeichert, Fassung {fassung}"


_S = {"type": "string"}
WERKZEUGE = {
    "akten_liste": (akten_liste, "Alle Akten (Personen und Vorgänge) mit Titel.", {}),
    "akten_suchen": (akten_suchen, "Akten nach Wort suchen.", {"text": _S}),
    "akte_lesen": (akte_lesen, "Eine Akte mit ihren Extrakten lesen. art: person oder vorgang.", {"art": _S, "schluessel": _S}),
    "extrakt_schreiben": (extrakt_schreiben, "Extrakt einer Nachricht ablegen (ein bis zwei Sätze), mit Person und Vorgang (Schlüssel).",
                          {"nachricht": {"type": "integer"}, "text": _S, "person": _S, "vorgang": _S,
                           "belege": {"type": "array", "items": {"type": "integer"}}}),
    "akte_schreiben": (akte_schreiben, "Akte (person oder vorgang) anlegen oder ganz ersetzen; Text mit Verweisen nNNN auf die Nachrichten.",
                       {"art": _S, "schluessel": _S, "titel": _S, "text": _S, "belege": {"type": "array", "items": {"type": "integer"}}}),
}


def antwort(nr, ergebnis=None, fehler=None):
    d = {"jsonrpc": "2.0", "id": nr}
    d.update({"error": fehler} if fehler else {"result": ergebnis})
    sys.stdout.write(json.dumps(d, ensure_ascii=False) + "\n")
    sys.stdout.flush()


for zeile in sys.stdin:
    try:
        anfrage = json.loads(zeile)
    except ValueError:
        continue
    methode, nr = anfrage.get("method"), anfrage.get("id")
    if nr is None:
        continue
    if methode == "initialize":
        antwort(nr, {"protocolVersion": anfrage["params"].get("protocolVersion", "2025-06-18"), "capabilities": {"tools": {}},
                     "serverInfo": {"name": "wissen", "version": "0.1"}})
    elif methode == "tools/list":
        antwort(nr, {"tools": [{"name": n, "description": b, "inputSchema": {"type": "object", "properties": p}}
                               for n, (_, b, p) in WERKZEUGE.items()]})
    elif methode == "tools/call":
        name, args = anfrage["params"]["name"], anfrage["params"].get("arguments") or {}
        try:
            text = WERKZEUGE[name][0](**args)
            antwort(nr, {"content": [{"type": "text", "text": text}]})
        except (Abgelehnt, TypeError, ValueError, KeyError) as e:
            antwort(nr, {"content": [{"type": "text", "text": f"abgelehnt: {e}"}], "isError": True})
    elif methode == "ping":
        antwort(nr, {})
    else:
        antwort(nr, fehler={"code": -32601, "message": "unbekannt"})
