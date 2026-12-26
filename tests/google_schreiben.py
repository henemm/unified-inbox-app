"""Ein nachgestellter Google-Kalender zum Schreiben (Parallel-Termine, #76) für die Tests; alle Daten sind erfunden.

Termine liegen im Speicher des Servers; Löschen hinterlässt wie bei Google einen Eintrag mit status=cancelled.
"""
import http.server
import json
import threading
from urllib.parse import parse_qs, unquote, urlsplit

ZEICHEN = "ya29.erfundenes-zugangszeichen"
PFAD = "/calendar/v3/calendars/primary/events"


class GoogleSchreiben:
    def __init__(self):
        self.ereignisse = {}  # Kennung → Ereignis, wie Google es liefert
        self.quelle = []  # die Termine des Betreibers, die der Abruf ohne Suche sieht (neben den Parallel-Terminen)
        self.anfragen = []  # (Methode, Pfad mit Anfrage, Köpfe, Körper als Wörterbuch oder None)
        self.status = {}  # (Methode) → erzwungener Fehlerstatus
        self.zaehler = 0
        q = self

        class H(http.server.BaseHTTPRequestHandler):
            def _alles(self):
                laenge = int(self.headers.get("Content-Length") or 0)
                roh = self.rfile.read(laenge).decode() if laenge else ""
                teile = urlsplit(self.path)
                if teile.path == "/token":
                    return self._senden(200, {"access_token": ZEICHEN, "expires_in": 3599, "token_type": "Bearer"})
                koerper = json.loads(roh) if roh else None
                q.anfragen.append((self.command, self.path, dict(self.headers), koerper))
                if self.headers.get("Authorization") != "Bearer " + ZEICHEN:
                    return self._senden(401, {"error": {"code": 401}})
                if self.command in q.status:
                    return self._senden(q.status[self.command], {"error": {"code": q.status[self.command], "errors": [{"reason": "forbidden"}]}})
                if not teile.path.startswith(PFAD):
                    return self._senden(404, {})
                rest = unquote(teile.path[len(PFAD):]).strip("/")
                abfrage = parse_qs(teile.query)
                if self.command == "POST" and not rest:
                    return self._anlegen(koerper)
                if self.command == "GET" and not rest:
                    return self._liste(abfrage)
                if rest not in q.ereignisse:
                    return self._senden(404, {"error": {"code": 404}})
                ereignis = q.ereignisse[rest]
                if self.command == "GET":
                    return self._senden(200, ereignis)
                wunsch = self.headers.get("If-Match")
                if wunsch and wunsch != ereignis["etag"]:
                    return self._senden(412, {"error": {"code": 412}})
                if self.command == "PATCH":
                    ereignis.update(koerper)
                    q.zaehler += 1
                    ereignis["etag"] = f'"v{q.zaehler}"'
                    return self._senden(200, ereignis)
                if self.command == "DELETE":
                    ereignis["status"] = "cancelled"
                    q.zaehler += 1
                    ereignis["etag"] = f'"v{q.zaehler}"'
                    return self._senden(204, "")
                self._senden(405, {})

            def _anlegen(self, koerper):
                if koerper["id"] in q.ereignisse:
                    return self._senden(409, {"error": {"code": 409}})
                q.zaehler += 1
                q.ereignisse[koerper["id"]] = {"kind": "calendar#event", "status": "confirmed", "etag": f'"v{q.zaehler}"', **koerper}
                self._senden(200, q.ereignisse[koerper["id"]])

            def _liste(self, abfrage):
                suche = abfrage.get("privateExtendedProperty", [""])[0]
                name, _, wert = suche.partition("=")
                gefunden = [e for e in q.ereignisse.values() if e["status"] != "cancelled"
                            and (not suche or e.get("extendedProperties", {}).get("private", {}).get(name) == wert)]
                self._senden(200, {"kind": "calendar#events", "items": gefunden if suche else [*q.quelle, *gefunden]})

            do_GET = do_POST = do_PATCH = do_DELETE = _alles

            def _senden(self, code, koerper):
                roh = (koerper if isinstance(koerper, str) else json.dumps(koerper)).encode()
                self.send_response(code)
                self.send_header("Content-Type", "application/json; charset=UTF-8")
                self.send_header("Content-Length", str(len(roh)))
                self.end_headers()
                self.wfile.write(roh)

            def log_message(self, *a):
                pass

        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.adresse = f"http://127.0.0.1:{self.server.server_port}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def schliessen(self):
        self.server.shutdown()
        self.server.server_close()

    def fremd(self, kennung, titel="Zahnarzt"):
        """Ein Termin, den der Betreiber selbst angelegt hat (ohne Merker der Inbox)."""
        self.zaehler += 1
        self.ereignisse[kennung] = {"kind": "calendar#event", "id": kennung, "status": "confirmed", "etag": f'"v{self.zaehler}"',
                                    "summary": titel, "start": {"dateTime": "2026-06-12T08:00:00Z"}, "end": {"dateTime": "2026-06-12T09:00:00Z"}}

    def schreibende(self):
        return [a for a in self.anfragen if a[0] in ("POST", "PATCH", "DELETE")]
