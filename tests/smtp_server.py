"""Ein kleiner SMTP-Server für Tests (nur Standardbibliothek, ohne TLS, nur 127.0.0.1).

Er spricht EHLO/HELO, MAIL FROM, RCPT TO, DATA, RSET, NOOP und QUIT, hält jede angenommene Mail zur Prüfung vor und
lässt sich so einstellen, dass er einzelne Empfänger ablehnt oder eine Mail nach DATA mit einem Fehlercode zurückweist.
Alle Adressen in den Tests sind erfunden.
"""
from __future__ import annotations

import re
import smtplib
import socketserver
import threading

_ADRESSE = re.compile(r"<([^>]*)>")


class _Bearbeiter(socketserver.StreamRequestHandler):
    def _senden(self, zeile: str) -> None:
        self.wfile.write((zeile + "\r\n").encode("ascii"))
        self.wfile.flush()

    def handle(self) -> None:
        server: SmtpServer = self.server.besitzer
        self._senden("220 smtp.test.example ESMTP Testserver")
        von, an = None, []
        while True:
            zeile = self.rfile.readline()
            if not zeile:
                return
            text = zeile.decode("utf-8", "replace").rstrip("\r\n")
            befehl = text.split(" ", 1)[0].upper()
            server.befehle.append(text)
            if befehl in ("EHLO", "HELO"):
                self._senden("250-smtp.test.example" if befehl == "EHLO" else "250 smtp.test.example")
                if befehl == "EHLO":
                    self._senden("250-8BITMIME")
                    self._senden("250 SMTPUTF8")
            elif befehl == "MAIL":
                treffer = _ADRESSE.search(text)
                von, an = (treffer.group(1) if treffer else ""), []
                self._senden("250 OK")
            elif befehl == "RCPT":
                treffer = _ADRESSE.search(text)
                adresse = treffer.group(1) if treffer else ""
                if adresse in server.abgelehnt:
                    self._senden("550 5.1.1 Empfänger unbekannt".encode("ascii", "replace").decode())
                else:
                    an.append(adresse)
                    self._senden("250 OK")
            elif befehl == "DATA":
                if not an:
                    self._senden("554 Keine Empfänger".encode("ascii", "replace").decode())
                    continue
                self._senden("354 Ende mit <CRLF>.<CRLF>")
                teile = []
                while True:
                    z = self.rfile.readline()
                    if not z or z in (b".\r\n", b".\n"):
                        break
                    teile.append(z[1:] if z.startswith(b"..") else z)
                if server.fehlercode:
                    self._senden(f"{server.fehlercode} Abgewiesen")
                else:
                    server.mails.append({"von": von, "an": list(an), "daten": b"".join(teile)})
                    self._senden("250 OK angenommen")
                von, an = None, []
            elif befehl == "RSET":
                von, an = None, []
                self._senden("250 OK")
            elif befehl == "NOOP":
                self._senden("250 OK")
            elif befehl == "QUIT":
                self._senden("221 Tschüss".encode("ascii", "replace").decode())
                return
            else:
                self._senden("502 Unbekannter Befehl")


class _Server(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True


class SmtpServer:
    """Startet auf einem freien Port; `verbinden` liefert eine fertige Verbindung (ohne TLS und Anmeldung)."""

    def __init__(self):
        self.mails: list[dict] = []
        self.befehle: list[str] = []
        self.abgelehnt: set[str] = set()  # diese Empfänger lehnt RCPT TO mit 550 ab
        self.fehlercode: int | None = None  # gesetzt: nach DATA antwortet der Server mit diesem Code
        self._server = _Server(("127.0.0.1", 0), _Bearbeiter)
        self._server.besitzer = self
        self.port = self._server.server_address[1]
        self._faden = threading.Thread(target=self._server.serve_forever, daemon=True)

    def starten(self) -> "SmtpServer":
        self._faden.start()
        return self

    def stoppen(self) -> None:
        self._server.shutdown()
        self._server.server_close()

    def verbinden(self, zugang=None) -> smtplib.SMTP:
        return smtplib.SMTP("127.0.0.1", self.port, timeout=5)
