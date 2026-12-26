"""Der dienstliche Google-Kalender über Googles Kalender-Schnittstelle (Calendar API v3); der Abruf liest nur (#106).

Abruf: Je Durchgang geht genau ein POST an die Token-Adresse (Erneuerungsschlüssel gegen ein Zugangszeichen, das nur im
Arbeitsspeicher dieses Durchgangs lebt), an den Kalender nur GET. Geschrieben wird allein in `schreiben_google` (Parallel-Termine, #76). Jedes Ereignis wird in denselben iCalendar-Text umgesetzt,
den der Abo-Weg liefert, und läuft durch `kalender.termine_lesen`. Feldinhalte sind Daten fremder Herkunft: maskiert nach
RFC 5545, ohne Steuerzeichen, nie eine eigene Zeile.

Einmalige Anmeldung: `python3 -m inbox.google_kalender --client <Datei von Google> --ziel <Datei> --kurzname <name>`
lauscht nur auf 127.0.0.1, leitet zu Google (PKCE S256, `state`) und schreibt nach der Rückkehr die drei
Einstellungszeilen in die Zieldatei (Rechte 0600). Geheimnisse gibt es nie aus.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import hmac
import html
import http.client
import http.server
import json
import os
import secrets
import sys
import unicodedata
import urllib.error
import urllib.request
from datetime import date, datetime, timezone
from urllib.parse import parse_qs, urlencode, urlsplit

from . import abruf_mail, einstellungen, regeln, texte
from .abruf_kalender import MAX_ANTWORT, _erlaubt, _NurHeimat
from .abruf_mail import Gestoert
from .regeln import Fehler

TOKEN_ADRESSE = "https://oauth2.googleapis.com/token"
ANMELDE_ADRESSE = "https://accounts.google.com/o/oauth2/v2/auth"
BEREICH = "https://www.googleapis.com/auth/calendar.events.owned"  # lesen und eigene Parallel-Termine schreiben (#76)
ANMELDE_PORT = 8749  # fester Port der Anmeldehilfe auf 127.0.0.1
RUECKKEHR_PFAD = "/rueckkehr"
SEITEN_HOECHSTENS = 50
ARTEN = ("default", "fromGmail", "outOfOffice", "focusTime")  # ohne Arbeitsort und Geburtstage
_ANMELDUNG = {"invalid_grant", "invalid_client", "unauthorized_client", "access_denied", "admin_policy_enforced"}
_KONTINGENT = {"rateLimitExceeded", "userRateLimitExceeded", "quotaExceeded"}
_ZUSAGE = {"accepted": "ACCEPTED", "declined": "DECLINED", "tentative": "TENTATIVE", "needsAction": "NEEDS-ACTION"}


class _NieWeiter(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *angaben):
        return None


def _wert_ok(wert) -> bool:
    """Ein Schlüssel oder Zeichen, wie Google es liefert: druckbares ASCII ohne Leerraum."""
    return isinstance(wert, str) and 0 < len(wert) <= 4096 and wert.isascii() and wert.isprintable() and " " not in wert


def _json(roh: bytes) -> dict | None:
    try:
        daten = json.loads(roh)
    except (ValueError, RecursionError):
        return None
    return daten if isinstance(daten, dict) else None


def _senden(anfrage: urllib.request.Request, weiter: urllib.request.BaseHandler) -> tuple[int, bytes]:
    """(Status, Körper); auch eine Fehlerantwort kommt so zurück. Ein Fehler im Netz ist eine Störung `verbindung`."""
    try:
        with urllib.request.build_opener(weiter).open(anfrage, timeout=abruf_mail.WARTEN_NETZ) as antwort:
            return antwort.status, antwort.read(MAX_ANTWORT)
    except urllib.error.HTTPError as f:
        try:
            return f.code, f.read(100_000)
        except (OSError, http.client.HTTPException):
            return f.code, b""
    except (OSError, ValueError, http.client.HTTPException):
        raise Gestoert("verbindung") from None


def _token(form: dict) -> tuple[int, dict]:
    anfrage = urllib.request.Request(TOKEN_ADRESSE, data=urlencode(form).encode(), method="POST", headers={
        "Content-Type": "application/x-www-form-urlencoded", "Accept": "application/json", "User-Agent": "unified-inbox"})
    status, roh = _senden(anfrage, _NieWeiter())
    return status, _json(roh) or {}


def _zeichen(zugang: einstellungen.Kalender) -> str:
    """Das Zugangszeichen für diesen Durchgang (das einzige POST)."""
    status, daten = _token({"grant_type": "refresh_token", "refresh_token": zugang.erneuerung, "client_id": zugang.client_id,
                            "client_secret": zugang.client_geheimnis})
    if status == 200 and _wert_ok(daten.get("access_token")):
        return daten["access_token"]
    if status in (400, 401) and isinstance(daten.get("error"), str) and daten["error"] in _ANMELDUNG:
        raise Gestoert("anmeldung")
    raise Gestoert("pause" if status == 429 else "antwort")


def _seite(zugang: einstellungen.Kalender, zeichen: str, abfrage: dict) -> dict:
    adresse = zugang.adresse + "?" + urlencode(abfrage, doseq=True)
    if not _erlaubt(adresse, zugang.adresse):
        raise Gestoert("verbindung")
    anfrage = urllib.request.Request(adresse, method="GET", headers={
        "Authorization": "Bearer " + zeichen, "Accept": "application/json", "User-Agent": "unified-inbox"})
    status, roh = _senden(anfrage, _NurHeimat(zugang.adresse))
    daten = _json(roh)
    if status == 200 and daten is not None and isinstance(daten.get("items"), list):  # ohne Liste: nie „alles weg“
        return daten
    if status == 403:
        fehler = (daten or {}).get("error")
        liste = fehler.get("errors") if isinstance(fehler, dict) else None
        gruende = {e["reason"] for e in liste if isinstance(e, dict) and isinstance(e.get("reason"), str)} \
            if isinstance(liste, list) else set()
        raise Gestoert("pause" if gruende & _KONTINGENT else "anmeldung")
    raise Gestoert({401: "anmeldung", 404: "kalender", 429: "pause"}.get(status, "antwort"))


def _utc(z: datetime) -> str:
    return z.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def ical_texte(zugang: einstellungen.Kalender, von: datetime, bis: datetime) -> list[str]:
    """Die Termine des Hauptkalenders zwischen `von` und `bis` als ein iCalendar-Text (nur lesend)."""
    zeichen = _zeichen(zugang)
    abfrage = {"singleEvents": "true", "eventTypes": list(ARTEN), "timeMin": _utc(von), "timeMax": _utc(bis), "maxResults": "2500"}
    ereignisse = []
    for _ in range(SEITEN_HOECHSTENS):
        daten = _seite(zugang, zeichen, abfrage)
        ereignisse += daten["items"]
        marke = daten.get("nextPageToken")
        if not marke:
            return [ical_text(ereignisse)]
        if not isinstance(marke, str):
            raise Gestoert("antwort")
        abfrage["pageToken"] = marke
    raise Gestoert("antwort")


# ---- Umsetzung in iCalendar ------------------------------------------------------------------------------------------

def _rein(wert) -> str:
    """Text ohne Steuerzeichen und Zeilentrenner: Nichts davon kann eine eigene Zeile erzeugen."""
    if not isinstance(wert, str):
        return ""
    return "".join(" " if unicodedata.category(z) in ("Cc", "Zl", "Zp") else z for z in wert[:20_000]).strip()


def _maskiert(wert: str) -> str:
    """Freitext nach RFC 5545 (Rückstrich, Semikolon, Komma, Zeilenumbruch als \\n)."""
    text = wert[:20_000].replace("\r\n", "\n").replace("\r", "\n")
    text = text.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")
    return _rein(text)


def _zeitangabe(feld) -> str:
    """Zusätze und Wert einer Zeit: Zeitpunkt in UTC oder Tag (VALUE=DATE); leer, wenn sie fehlt oder kaputt ist."""
    if not isinstance(feld, dict):
        return ""
    try:
        if isinstance(feld.get("dateTime"), str):
            zeit = datetime.fromisoformat(feld["dateTime"])
            if zeit.tzinfo is None:
                return ":" + zeit.strftime("%Y%m%dT%H%M%S")  # ohne Zone: gilt die Zeitzone des Kalenders
            return ":" + zeit.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        if isinstance(feld.get("date"), str):
            return ";VALUE=DATE:" + date.fromisoformat(feld["date"]).strftime("%Y%m%d")
    except (ValueError, OverflowError):
        pass
    return ""


def _person(name: str, angaben: dict) -> str:
    adresse = _rein(angaben.get("email")).replace('"', "")
    if not adresse:
        return ""
    zusaetze = ";CUTYPE=RESOURCE" if angaben.get("resource") is True else ""
    if name == "ATTENDEE" and angaben.get("responseStatus") in _ZUSAGE:
        zusaetze += ";PARTSTAT=" + _ZUSAGE[angaben["responseStatus"]]
    if anzeige := _rein(angaben.get("displayName")).replace('"', ""):
        zusaetze += f';CN="{anzeige}"'
    return f"{name}{zusaetze}:mailto:{adresse}"


def _vevent(e: dict) -> list[str]:
    zeilen = [f"UID:{uid}"] if (uid := _rein(e.get("iCalUID"))) else []
    for name, feld in (("DTSTART", e.get("start")), ("DTEND", e.get("end"))):
        if wert := _zeitangabe(feld):
            zeilen.append(name + wert)
    if e.get("recurringEventId") and (wert := _zeitangabe(e.get("originalStartTime"))):
        zeilen.append("RECURRENCE-ID" + wert)
    if isinstance(e.get("sequence"), int) and not isinstance(e["sequence"], bool):
        zeilen.append(f"SEQUENCE:{e['sequence']}")
    for name, feld in (("SUMMARY", "summary"), ("LOCATION", "location")):
        if isinstance(e.get(feld), str):
            zeilen.append(f"{name}:{_maskiert(e[feld])}")
    personen = [("ORGANIZER", e.get("organizer"))] + [("ATTENDEE", p) for p in e.get("attendees") or [] if isinstance(e["attendees"], list)]
    zeilen += [z for name, p in personen if isinstance(p, dict) and (z := _person(name, p))]
    return zeilen


def _eigener_parallel_termin(e) -> bool:
    privat = (e.get("extendedProperties") or {}).get("private") if isinstance(e, dict) else None
    return isinstance(privat, dict) and privat.get("inbox_parallel") == "1"


def ical_text(ereignisse: list[dict]) -> str:
    """Ein VCALENDAR mit einem VEVENT je Ereignis; ohne Kennung oder Beginn übergeht `kalender.termine_lesen` es."""
    zeilen = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//unified-inbox//google-kalender//DE"]
    for e in ereignisse:
        if _eigener_parallel_termin(e):
            continue  # ein Termin der Inbox selbst (#76) ist nie ein Termin des Betreibers
        zeilen += ["BEGIN:VEVENT", *_vevent(e if isinstance(e, dict) else {}), "END:VEVENT"]
    return "\r\n".join(zeilen + ["END:VCALENDAR"]) + "\r\n"


# ---- Einmalige Anmeldung ---------------------------------------------------------------------------------------------

def _schreiben(server, erneuerung: str) -> None:
    vorsatz = einstellungen.KALENDER_VORSATZ + server.kurzname.upper().replace("-", "_") + "_"
    werte = (("CLIENT_ID", server.client_id), ("CLIENT_GEHEIMNIS", server.geheimnis), ("ERNEUERUNG", erneuerung))
    nummer = os.open(server.ziel, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_NOFOLLOW", 0), 0o600)
    with os.fdopen(nummer, "w", encoding="utf-8") as datei:
        os.fchmod(datei.fileno(), 0o600)
        datei.write("".join(f"{vorsatz}{name}={wert}\n" for name, wert in werte))


class _Anmeldung(http.server.BaseHTTPRequestHandler):
    timeout = 10  # Sekunden je Verbindung: Eine stille Verbindung hält den Server nicht auf
    def do_GET(self):  # noqa: N802
        teile = urlsplit(self.path)
        if teile.path == "/":
            return self._weiter()
        if teile.path == RUECKKEHR_PFAD:
            return self._rueckkehr(parse_qs(teile.query, keep_blank_values=True))
        self._seite(404, "google.anmeldung_fehler")

    def _weiter(self):
        s = self.server
        s.state, s.pruefwert = secrets.token_urlsafe(32), secrets.token_urlsafe(64)
        pruefung = base64.urlsafe_b64encode(hashlib.sha256(s.pruefwert.encode()).digest()).rstrip(b"=").decode()
        ziel = ANMELDE_ADRESSE + "?" + urlencode({
            "client_id": s.client_id, "redirect_uri": s.rueckkehr, "response_type": "code", "scope": BEREICH,
            "access_type": "offline", "prompt": "consent", "state": s.state, "code_challenge": pruefung,
            "code_challenge_method": "S256"})
        self.send_response(302)
        for name, wert in (("Location", ziel), ("Cache-Control", "no-store"), ("Content-Length", "0")):
            self.send_header(name, wert)
        self.end_headers()

    def _rueckkehr(self, q: dict):
        s = self.server
        state = (q.get("state") or [""])[0]
        if not s.state or not hmac.compare_digest(state.encode(), s.state.encode()) or "error" in q or not q.get("code"):
            return self._seite(400, "google.anmeldung_fehler")
        pruefwert, s.state = s.pruefwert, ""  # ein Rückweg je Startseite
        try:
            status, daten = _token({"grant_type": "authorization_code", "code": q["code"][0], "redirect_uri": s.rueckkehr,
                                    "client_id": s.client_id, "client_secret": s.geheimnis, "code_verifier": pruefwert})
        except Gestoert:
            status, daten = 0, {}
        if status != 200 or not _wert_ok(daten.get("refresh_token")):
            return self._seite(400, "google.anmeldung_fehler")
        try:
            _schreiben(s, daten["refresh_token"])
        except OSError:  # Verweis statt Datei, fehlender Ordner, Rechte: nichts ausgeben, was einen Wert nennt
            return self._seite(500, "google.anmeldung_fehler")
        s.fertig = True
        self._seite(200, "google.anmeldung_fertig")

    def _seite(self, code: int, schluessel: str):
        sprache = texte.sprache_aus_kopf(self.headers.get("Accept-Language"))
        text = html.escape(texte.text(sprache, schluessel))
        roh = f'<!doctype html><html lang="{sprache}"><meta charset="utf-8"><title>{text}</title><p>{text}</p></html>'.encode()
        self.send_response(code)
        for name, wert in (("Content-Type", "text/html; charset=utf-8"), ("Content-Length", str(len(roh))),
                           ("Cache-Control", "no-store"), ("Referrer-Policy", "no-referrer"),
                           ("Content-Security-Policy", "default-src 'none'")):
            self.send_header(name, wert)
        self.end_headers()
        self.wfile.write(roh)

    def log_message(self, *angaben):
        pass  # Die Rückkehr trägt den Code in der Adresse: nichts davon in die Ausgabe


def anmeldehilfe(client: str, ziel: str, kurzname: str, *, port: int = ANMELDE_PORT) -> http.server.HTTPServer:
    """Ein noch nicht laufender Server auf 127.0.0.1 für die einmalige Anmeldung; `client`: die Datei von Google."""
    regeln.kurzname_lesen(kurzname)
    with open(client, encoding="utf-8") as datei:
        angaben = json.load(datei)["installed"]
    if not (_wert_ok(angaben["client_id"]) and _wert_ok(angaben["client_secret"])):
        raise ValueError("Client-Datei")
    server = http.server.HTTPServer(("127.0.0.1", port), _Anmeldung)
    server.client_id, server.geheimnis, server.ziel, server.kurzname = angaben["client_id"], angaben["client_secret"], ziel, kurzname
    server.rueckkehr = f"http://127.0.0.1:{server.server_port}{RUECKKEHR_PFAD}"
    server.state, server.pruefwert, server.fertig = "", "", False
    return server


def main(argv: list[str]) -> int:
    leser = argparse.ArgumentParser(prog="python3 -m inbox.google_kalender")
    for name in ("--client", "--ziel", "--kurzname"):
        leser.add_argument(name, required=True)
    a = leser.parse_args(argv)
    try:
        server = anmeldehilfe(a.client, a.ziel, a.kurzname, port=ANMELDE_PORT)
    except (OSError, ValueError, KeyError, TypeError, Fehler):
        print(texte.text("de", "google.anmeldung_fehler"), file=sys.stderr)
        return 1
    print(f"http://127.0.0.1:{server.server_port}/", flush=True)
    try:
        while not server.fertig:
            server.handle_request()
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
