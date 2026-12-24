"""Probe zur Erkundung (#1, #25): kleine Eingabeseite für die Zugänge zu Postfächern, Kalendern und LinkedIn, nur im privaten Netz.

    INBOX_CODE=<Code> python docs/context/proben/zugaenge_seite.py <Einstellungsdatei> --host <Adresse im privaten Netz>
        [--eigener <IMAP-Server>]

Ein Zugang wird erst gespeichert, wenn die Anmeldung beim Anbieter geklappt hat (sie liest nichts). Passwörter gehen nur
in die Datei (Rechte 600), nie in eine Antwort oder ein Protokoll. Die Seite endet nach `STUNDEN` von selbst.
"""
from __future__ import annotations

import argparse
import asyncio
import base64
import hmac
import html
import ipaddress
import json
import logging
import os
import re
import secrets
import sys
import tempfile
import urllib.request
from pathlib import Path

from aiohttp import web

sys.path.insert(0, str(Path(__file__).resolve().parent))
import linkedin  # noqa: E402
import quellen  # noqa: E402
from inbox import einstellungen, regeln  # noqa: E402
from inbox.regeln import Fehler  # noqa: E402

STUNDEN = 12
VERSUCHE = 10  # falsche Codes, danach nimmt die Seite bis zum Neustart keinen mehr an
ICLOUD_KALENDER = "https://caldav.icloud.com/"
SERVER = {"icloud": "imap.mail.me.com", "google": "imap.gmail.com"}
T = {
    "titel": "Zugänge für die Unified Inbox",
    "vorspann": "Hier trägst du deine Postfächer und Kalender ein. Jeder Zugang wird sofort ausprobiert und nur gespeichert, "
                "wenn die Anmeldung klappt. Es wird nur gelesen: nichts gesendet, verschoben oder als gelesen markiert.",
    "code": "Code", "weiter": "Weiter", "code_falsch": "Dieser Code stimmt nicht.",
    "code_gesperrt": "Zu viele falsche Codes. Die Seite muss neu gestartet werden.",
    "vorhanden": "Schon eingetragen", "nichts": "Noch nichts.", "pruefen": "Prüfen und speichern", "laeuft": "Wird geprüft …",
    "postfach": "Postfach hinzufügen", "anbieter": "Anbieter", "icloud": "iCloud", "google": "Google", "eigener": "Eigener Mailserver",
    "name": "Name", "name_hilfe": "So heißt es später in der App, zum Beispiel „Privat“.",
    "mail": "Mailadresse", "passwort": "App-Passwort",
    "passwort_hilfe": "Bei iCloud und Google ein eigens erzeugtes App-Passwort, nicht dein normales. Beim eigenen Mailserver dein "
                      "normales Mail-Passwort: Damit wird sofort ein App-Kennwort erzeugt, und nur dieses wird gespeichert.",
    "link_apple": "App-Passwort bei Apple erzeugen", "link_google": "App-Passwort bei Google erzeugen",
    "k_icloud": "iCloud-Kalender", "k_konto": "Mailadresse deines Apple-Accounts", "k_titel": "Name des Kalenders",
    "k_passwort_hilfe": "Das App-Passwort vom iCloud-Postfach gilt auch hier.",
    "k_google": "Google-Kalender", "k_adresse": "Privatadresse im iCal-Format",
    "k_adresse_hilfe": "Google Kalender am Rechner: Einstellungen, links den Kalender wählen, ganz unten „Privatadresse im "
                       "iCal-Format“. Fehlt sie, hat der Verwalter sie gesperrt.",
    "linkedin": "LinkedIn", "l_token": "Zugangsschlüssel",
    "l_token_hilfe": "Der lange Text, den LinkedIn nach deiner Zustimmung unter „Access token“ zeigt. Er erlaubt nur, deine "
                     "eigenen Daten zu lesen.",
    "l_link": "Zugangsschlüssel bei LinkedIn erzeugen",
    "gespeichert": "„{name}“ ist gespeichert, die Anmeldung klappt.",
    "f_anmeldung": "Nicht gespeichert: Der Anbieter hat die Anmeldung abgelehnt. Bitte Adresse und Passwort prüfen.",
    "f_verbindung": "Nicht gespeichert: Der Anbieter war nicht erreichbar oder die Adresse passt nicht. Bitte noch einmal versuchen.",
    "f_antwort": "Nicht gespeichert: Der Anbieter hat unerwartet geantwortet. Claude sieht sich das an.",
    "f_kalender": "Nicht gespeichert: Einen Kalender mit diesem Namen gibt es in dem Konto nicht.",
    "f_kennwort": "Nicht gespeichert: Die Anmeldung klappt, aber der Mailserver hat kein App-Kennwort erzeugt. Claude sieht sich das an.",
    "f_pause": "Nicht gespeichert: LinkedIn nimmt gerade keine weiteren Anfragen an. Bitte später noch einmal versuchen.",
    "code_erneut": "Die Anmeldung ist abgelaufen, es wurde nichts gespeichert. Bitte den Code noch einmal eingeben.",
    "f_eingabe": "Nicht gespeichert: Eine Angabe fehlt oder enthält Zeichen, die hier nicht gehen.",
}
STIL = """body{font:17px/1.45 -apple-system,system-ui,sans-serif;background:#f2f2f7;color:#1c1c1e;margin:0;padding:24px 16px}
main{max-width:560px;margin:auto}h1{font-size:26px;margin:0 0 8px}h2{font-size:20px;margin:0 0 12px}
section{background:#fff;border-radius:20px;padding:20px;margin:16px 0;box-shadow:0 1px 4px #0001}
label{display:block;margin:14px 0 4px;font-weight:600}small{color:#636366;display:block;margin-top:4px}
input,select{font:inherit;width:100%;box-sizing:border-box;padding:11px 12px;border:1px solid #c7c7cc;border-radius:12px;background:#fff}
button{font:inherit;font-weight:600;width:100%;margin-top:18px;padding:13px;border:0;border-radius:14px;background:#0a60d0;color:#fff}
button:disabled{opacity:.6}.gut,.schlecht{border-radius:14px;padding:12px 16px;margin:16px 0}.gut{background:#dff5e3}.schlecht{background:#fde4e1}
ul{margin:0;padding-left:20px}a{color:#0a60d0}"""
SKRIPT = ("document.querySelectorAll('form').forEach(f=>f.addEventListener('submit',()=>{const b=f.querySelector('button');"
          f"b.disabled=true;b.textContent='{T['laeuft']}'}}))")


def _feld(name: str, text: str, hilfe: str = "", art: str = "text", wert: str = "") -> str:
    kennung = "f" + secrets.token_hex(4)
    return (f'<label for="{kennung}">{text}</label><input id="{kennung}" name="{name}" type="{art}" value="{html.escape(wert)}" '
            f'required autocomplete="off" autocapitalize="off" spellcheck="false">' + (f"<small>{hilfe}</small>" if hilfe else ""))


def _seite(inhalt: str, status: int = 200) -> web.Response:
    marke = secrets.token_urlsafe(12)
    text = (f'<!doctype html><html lang="de"><meta charset="utf-8"><meta name="viewport" content="width=device-width">'
            f'<title>{T["titel"]}</title><style nonce="{marke}">{STIL}</style><main><h1>{T["titel"]}</h1>{inhalt}</main>'
            f'<script nonce="{marke}">{SKRIPT}</script></html>')
    regel = f"default-src 'none'; style-src 'nonce-{marke}'; script-src 'nonce-{marke}'; form-action 'self'; frame-ancestors 'none'"
    return web.Response(text=text, content_type="text/html", status=status, headers={
        "Content-Security-Policy": regel, "Cache-Control": "no-store", "Referrer-Policy": "same-origin", "X-Content-Type-Options": "nosniff"})


def kurzname(name: str) -> str:
    name = name.lower()
    for a, b in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss")):
        name = name.replace(a, b)
    return regeln.kurzname_lesen(re.sub(r"[^a-z0-9]+", "-", name).strip("-"))


def schreiben(datei: Path, liste: str, kurz: str, vorsatz: str, angaben: dict[str, str]) -> None:
    """Trägt einen Zugang ein oder ersetzt ihn; die Datei wird am Stück ausgetauscht."""
    werte = quellen.datei_lesen(datei)
    werte[liste] = ",".join(dict.fromkeys([*filter(None, werte.get(liste, "").split(",")), kurz]))
    werte |= {vorsatz + kurz.upper().replace("-", "_") + "_" + k: v for k, v in angaben.items()}
    datei.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    nummer, neu = tempfile.mkstemp(dir=datei.parent)  # entsteht mit Rechten 600
    try:
        with os.fdopen(nummer, "w", encoding="utf-8") as f:
            f.write("".join(f"{k}={v}\n" for k, v in werte.items()))
        os.replace(neu, datei)
    except BaseException:
        Path(neu).unlink(missing_ok=True)
        raise


def app_kennwort(jmap: str, benutzer: str, passwort: str) -> str:
    """Lässt den eigenen Mailserver (Stalwart) für das angemeldete Konto ein App-Kennwort erzeugen; leer heißt: ging nicht."""
    ausweis = base64.b64encode(f"{benutzer}:{passwort}".encode()).decode()
    aufruf = {"using": ["urn:ietf:params:jmap:core", "urn:stalwart:jmap"], "methodCalls": [["x:AppPassword/set", {"create": {"neu": {
        "description": "Unified Inbox (nur lesen)", "allowedIps": {}, "permissions": {"@type": "Inherit"}}}}, "0"]]}
    anfrage = urllib.request.Request(jmap, json.dumps(aufruf).encode(), {"Content-Type": "application/json", "Authorization": "Basic " + ausweis})
    try:
        with urllib.request.urlopen(anfrage, timeout=15) as antwort:
            name, ergebnis, _ = json.load(antwort)["methodResponses"][0]
        neu = (ergebnis.get("created") or {}).get("neu") or {}
        if not neu.get("secret"):  # nur Art und Text der Ablehnung, nie Zugangsdaten
            print("App-Kennwort abgelehnt:", name, json.dumps(ergebnis.get("notCreated") or ergebnis.get("type"))[:300], flush=True)
        return neu.get("secret") or ""
    except (OSError, ValueError, LookupError, TypeError, AttributeError) as e:
        print("App-Kennwort gescheitert:", type(e).__name__, getattr(e, "code", ""), flush=True)
        return ""


def _pruefen_eingabe(wert) -> str:
    # Die Datei wird später auch vom Systemdienst gelesen: dort haben „\\“ und Anführungszeichen am Anfang eine Bedeutung.
    if not isinstance(wert, str) or not wert.strip() or len(wert) > 1000 or not wert.isprintable() or "\\" in wert or wert.strip()[0] in "\"'":
        raise Fehler("eingabe")
    return wert.strip()


class Seite:
    def __init__(self, datei: Path, code: str, eigener: str = "", verbinden=None, jmap: str = ""):
        self.datei, self.code, self.eigener, self.verbinden, self.jmap = datei, code, eigener, verbinden, jmap
        self.sitzung, self.falsch, self.sperre = secrets.token_urlsafe(32), 0, asyncio.Lock()

    def app(self) -> web.Application:
        app = web.Application(client_max_size=20_000)
        app.add_routes([web.get("/", self.zeigen), web.post("/code", self.anmelden), web.post("/postfach", self.postfach),
                        web.post("/icloud", self.icloud), web.post("/google", self.google),
                        web.post("/linkedin", self.linkedin)])
        return app

    def _drin(self, anfrage) -> bool:
        return hmac.compare_digest(anfrage.cookies.get("zugang", "").encode(), self.sitzung.encode())

    @staticmethod
    def _eigene_herkunft(anfrage) -> bool:
        return anfrage.headers.get("Origin") == f"http://{anfrage.host}"

    def _codefrage(self, hinweis: str = "", status: int = 200) -> web.Response:
        warnung = f'<p class="schlecht">{hinweis}</p>' if hinweis else ""
        return _seite(f'{warnung}<section><form method="post" action="/code">{_feld("code", T["code"])}'
                      f'<button>{T["weiter"]}</button></form></section>', status)

    async def anmelden(self, anfrage) -> web.Response:
        if not self._eigene_herkunft(anfrage):
            raise web.HTTPForbidden()
        if self.falsch >= VERSUCHE:
            return self._codefrage(T["code_gesperrt"], 403)
        eingabe = str((await anfrage.post()).get("code", "")).strip().upper()
        if not hmac.compare_digest(eingabe.encode(), self.code.upper().encode()):
            self.falsch += 1
            return self._codefrage(T["code_falsch"], 403)
        antwort = web.HTTPSeeOther("/")
        antwort.set_cookie("zugang", self.sitzung, httponly=True, samesite="Strict", max_age=STUNDEN * 3600)
        raise antwort

    async def zeigen(self, anfrage) -> web.Response:
        return self._formulare() if self._drin(anfrage) else self._codefrage()

    def _namen(self) -> list[str]:
        werte = quellen.datei_lesen(self.datei)
        return [werte.get(f"INBOX_{art}_{k.upper().replace('-', '_')}_{feld}", k) for liste, art, feld in
                (("INBOX_POSTFAECHER", "POSTFACH", "BEZEICHNUNG"), ("INBOX_KALENDER", "KALENDER", "TITEL"),
                 ("INBOX_LINKEDIN", "LINKEDIN", "BEZEICHNUNG"))
                for k in werte.get(liste, "").split(",") if k]

    def _formulare(self, meldung: str = "", gut: bool = True) -> web.Response:
        namen = self._namen()
        liste = "<ul>" + "".join(f"<li>{html.escape(n)}</li>" for n in namen) + "</ul>" if namen else T["nichts"]
        anbieter = "".join(f'<option value="{a}">{T[a]}</option>' for a in ("icloud", "google", *(["eigener"] if self.eigener else [])))
        hinweis = f'<p class="{"gut" if gut else "schlecht"}" role="status">{html.escape(meldung)}</p>' if meldung else ""
        knopf = f'<button>{T["pruefen"]}</button></form></section>'
        return _seite(
            f'<p>{T["vorspann"]}</p>{hinweis}<section><h2>{T["vorhanden"]}</h2>{liste}</section>'
            f'<section><h2>{T["postfach"]}</h2><form method="post" action="/postfach"><label for="anbieter">{T["anbieter"]}</label>'
            f'<select id="anbieter" name="anbieter">{anbieter}</select>{_feld("name", T["name"], T["name_hilfe"])}'
            f'{_feld("mail", T["mail"], art="email")}{_feld("passwort", T["passwort"], T["passwort_hilfe"], "password")}'
            f'<small><a href="https://account.apple.com/account/manage" target="_blank" rel="noreferrer">{T["link_apple"]}</a><br>'
            f'<a href="https://myaccount.google.com/apppasswords" target="_blank" rel="noreferrer">{T["link_google"]}</a></small>{knopf}'
            f'<section><h2>{T["k_icloud"]}</h2><form method="post" action="/icloud">{_feld("titel", T["k_titel"], wert="Familie")}'
            f'{_feld("mail", T["k_konto"], art="email")}{_feld("passwort", T["passwort"], T["k_passwort_hilfe"], "password")}{knopf}'
            f'<section><h2>{T["k_google"]}</h2><form method="post" action="/google">{_feld("titel", T["name"])}'
            f'{_feld("adresse", T["k_adresse"], T["k_adresse_hilfe"], "password")}{knopf}'
            f'<section><h2>{T["linkedin"]}</h2><form method="post" action="/linkedin">'
            f'{_feld("token", T["l_token"], T["l_token_hilfe"], "password")}<small><a href="https://www.linkedin.com/developers/tools/oauth" '
            f'target="_blank" rel="noreferrer">{T["l_link"]}</a></small>{knopf}', 200 if gut else 422)

    async def _annehmen(self, anfrage, pruefen) -> web.Response:
        """Gemeinsamer Weg der drei Formulare: `pruefen` probiert den Zugang und liefert, was in die Datei kommt."""
        if not self._eigene_herkunft(anfrage):
            raise web.HTTPForbidden()
        if not self._drin(anfrage):
            return self._codefrage(T["code_erneut"], 403)
        try:
            angaben = {k: _pruefen_eingabe(v) for k, v in (await anfrage.post()).items()}
            grund, titel, eintrag = await pruefen(angaben)
        except (Fehler, KeyError):
            return self._formulare(T["f_eingabe"], False)
        if grund:
            return self._formulare(T["f_" + grund], False)
        async with self.sperre:
            schreiben(self.datei, *eintrag)
        return self._formulare(T["gespeichert"].format(name=titel))

    async def postfach(self, anfrage) -> web.Response:
        async def pruefen(a):
            server = {**SERVER, **({"eigener": self.eigener} if self.eigener else {})}[a["anbieter"]]
            adresse, kurz = regeln.mailadresse_lesen(a["mail"]), kurzname(a["name"])
            passwort = "".join(a["passwort"].split()) if a["anbieter"] == "google" else a["passwort"]  # Google zeigt es in Vierergruppen
            eintrag = {"HOST": server, "PORT": "993", "BENUTZER": adresse.split("@")[0] if a["anbieter"] == "eigener" else adresse,
                       "PASSWORT": passwort, "ADRESSEN": adresse, "BEZEICHNUNG": a["name"]}
            vorsatz = einstellungen.POSTFACH_VORSATZ + kurz.upper().replace("-", "_") + "_"

            async def anmeldung() -> str:
                zugang, = einstellungen.laden({"INBOX_POSTFAECHER": kurz, **{vorsatz + k: v for k, v in eintrag.items()}}).postfaecher
                return await asyncio.to_thread(quellen.anmeldung_pruefen, zugang, self.verbinden)
            grund = await anmeldung()
            if not grund and a["anbieter"] == "eigener" and self.jmap and not passwort.startswith("app_"):
                eintrag["PASSWORT"] = await asyncio.to_thread(app_kennwort, self.jmap, eintrag["BENUTZER"], passwort)
                grund = await anmeldung() if eintrag["PASSWORT"] else "kennwort"
            return grund, a["name"], ("INBOX_POSTFAECHER", kurz, einstellungen.POSTFACH_VORSATZ, eintrag)
        return await self._annehmen(anfrage, pruefen)

    @staticmethod
    async def _kalender(titel: str, art: str, adresse: str, benutzer: str = "", passwort: str = ""):
        kurz = kurzname(titel)
        k = quellen.Kalender(kurz, art, adresse, benutzer, passwort, titel)
        grund = (await asyncio.to_thread(quellen.kalender_messen, k)).get("gestoert", "")
        eintrag = {"ART": art, "ADRESSE": adresse, "BENUTZER": benutzer, "PASSWORT": passwort, "TITEL": titel}
        return grund, titel, ("INBOX_KALENDER", kurz, "INBOX_KALENDER_", eintrag)

    async def icloud(self, anfrage) -> web.Response:
        async def pruefen(a):
            return await self._kalender(a["titel"], "caldav", ICLOUD_KALENDER, regeln.mailadresse_lesen(a["mail"]), a["passwort"])
        return await self._annehmen(anfrage, pruefen)

    async def google(self, anfrage) -> web.Response:
        async def pruefen(a):
            if not a["adresse"].startswith("https://calendar.google.com/calendar/ical/"):
                raise Fehler("eingabe")
            return await self._kalender(a["titel"], "abo", a["adresse"])
        return await self._annehmen(anfrage, pruefen)

    async def linkedin(self, anfrage) -> web.Response:
        async def pruefen(a):
            token = a["token"]
            if not re.fullmatch(r"[A-Za-z0-9._~+/=-]+", token):
                raise Fehler("eingabe")
            grund = await asyncio.to_thread(linkedin.anmeldung_pruefen, token)
            return grund, T["linkedin"], ("INBOX_LINKEDIN", "eigenes", "INBOX_LINKEDIN_", {"TOKEN": token, "BEZEICHNUNG": T["linkedin"]})
        return await self._annehmen(anfrage, pruefen)


async def _laufen(seite: Seite, host: str, port: int) -> None:
    laeufer = web.AppRunner(seite.app(), access_log=None)
    await laeufer.setup()
    await web.TCPSite(laeufer, host, port).start()
    print("Seite bereit", flush=True)
    try:
        await asyncio.sleep(STUNDEN * 3600)
    finally:
        await laeufer.cleanup()


def privat(host: str) -> bool:
    adresse = ipaddress.ip_address(host)
    return adresse.is_loopback or adresse in ipaddress.ip_network("100.64.0.0/10")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("datei", type=Path)
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8790)
    p.add_argument("--eigener", default="")
    p.add_argument("--jmap", default=os.environ.get("INBOX_JMAP", ""), help="Schnittstelle des eigenen Mailservers auf dieser Maschine, für App-Kennwörter")
    a = p.parse_args()
    if not privat(a.host) or len(os.environ.get("INBOX_CODE", "")) < 8:
        raise SystemExit("Nur im privaten Netz und nur mit einem Code von mindestens 8 Zeichen.")
    logging.getLogger("aiohttp.server").disabled = True
    asyncio.run(_laufen(Seite(a.datei, os.environ["INBOX_CODE"], a.eigener, jmap=a.jmap), a.host, a.port))
