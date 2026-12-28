"""Anmeldung der Claude-App am Konnektor nach OAuth 2.1, ohne Bibliothek (docs/specs/fast/konnektor-oauth.md).

Ablauf: Die Claude-App meldet sich als Programm an (RFC 7591), schickt den Besitzer auf die Bestätigungsseite, der
bestätigt mit seinem Passkey (`Anmeldung.bestaetigen`), und erst dann entsteht ein Code (PKCE S256, 60 Sekunden, einmal).
Gegen ihn gibt es einen Zugang der Art `claude_app`: Zugangsschlüssel für 1 Stunde, Erneuerungsschlüssel für 90 Tage,
jeder einmal. Geheimnisse stehen nur als SHA-256 in der Datenbank und nie im Protokoll. Jede Abweisung ist eine
`Abweisung` mit einer Kennung nach dem Verfahren, ohne Grund im Klartext.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import html
import json
import re
import secrets
from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qsl, urlencode, urlsplit

from . import regeln, texte
from .anmeldung import Anmeldung
from .regeln import Fehler
from .speicher import Speicher

RUECKWEG = "https://claude.ai/api/mcp/auth_callback"  # der Rückweg der Claude-App, genau so
LOKALE_HOSTS = ("localhost", "127.0.0.1", "[::1]")  # dazu der Rückweg über den eigenen Rechner (Claude Code, RFC 8252, #513)
SCOPE = "lesen"
CODE_GILT = timedelta(seconds=60)
ZUGANG_GILT = timedelta(hours=1)
ERNEUERUNG_GILT = timedelta(days=90)
WIEDERVORLAGE = timedelta(seconds=30)  # so lange darf der zuletzt ersetzte Erneuerungsschlüssel wiederholt werden (#110)
PROGRAMME_HOECHSTENS = 100
PROGRAMM_RUHE = timedelta(days=1)  # so alt darf ein Programm ohne Zugang werden, bevor es einem neuen weicht
NAME_HOECHSTENS = 80
STATE_HOECHSTENS = 512
WERT_HOECHSTENS = 200  # längere Codes, Schlüssel und Kennungen gibt es hier nicht
FELDER_HOECHSTENS = 20
BEZEICHNUNG = "Claude-App"
_PKCE = re.compile(r"[A-Za-z0-9\-._~]{43,128}")
_LOKAL = re.compile(r"http://(localhost|127\.0\.0\.1|\[::1\])(?::([0-9]{1,5}))?(/[A-Za-z0-9\-._~/]*)")
_ZEIT = "%Y-%m-%dT%H:%M:%SZ"


class Abweisung(Exception):
    """Abweisung nach dem Verfahren; `code` ist eine der Kennungen aus RFC 6749 und 7591."""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def _pruefwert(wert: str) -> str:
    return hashlib.sha256(wert.encode()).hexdigest()


def _zeit(wert: datetime) -> str:
    return wert.strftime(_ZEIT)


def _wert(wert) -> bool:
    """Ein Wert, wie ihn das Verfahren kennt: Text aus ASCII, nicht leer, nicht übermäßig lang."""
    return isinstance(wert, str) and 0 < len(wert) <= WERT_HOECHSTENS and wert.isascii()


def _gleich(wert, erwartet: str) -> bool:
    return _wert(wert) and hmac.compare_digest(wert, erwartet)


def _pkce_passt(verifier, challenge: str) -> bool:
    if not (isinstance(verifier, str) and _PKCE.fullmatch(verifier)):
        return False
    berechnet = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    return hmac.compare_digest(berechnet, challenge)


def _lokal(rueckweg) -> tuple[str, str] | None:
    """(Host, Pfad) eines Rückwegs über den eigenen Rechner, sonst None: nur http, nur die drei Loopback-Hosts, Anschluss
    höchstens 65535, keine Anmeldedaten, keine Abfrage, kein Anker."""
    treffer = _LOKAL.fullmatch(rueckweg) if isinstance(rueckweg, str) and len(rueckweg) <= WERT_HOECHSTENS else None
    if treffer is None or (treffer[2] is not None and int(treffer[2]) > 65535):
        return None
    return treffer[1], treffer[3]


def rueckweg_erlaubt(rueckweg) -> bool:
    return rueckweg == RUECKWEG or _lokal(rueckweg) is not None


def rueckweg_passt(angemeldet: str, angegeben) -> bool:
    """Der Rückweg einer Anfrage zum angemeldeten: genau gleich; über den eigenen Rechner darf nur der Anschluss wechseln
    (RFC 8252, 7.3), weil Claude Code ihn bei jedem Start neu wählt."""
    if not _wert(angegeben):
        return False
    if hmac.compare_digest(angegeben, angemeldet):
        return True
    lokal = _lokal(angemeldet)
    return lokal is not None and _lokal(angegeben) == lokal


def formular_lesen(roh: bytes) -> dict:
    """Inhalt `application/x-www-form-urlencoded`; kaputte, doppelte oder zu viele Felder sind eine Abweisung."""
    try:
        paare = parse_qsl(roh.decode("utf-8"), keep_blank_values=True, strict_parsing=bool(roh),
                          max_num_fields=FELDER_HOECHSTENS, errors="strict")
    except (ValueError, UnicodeError):
        raise Abweisung("invalid_request") from None
    daten = dict(paare)
    if len(daten) != len(paare):
        raise Abweisung("invalid_request")
    return daten


# Gestaltung wie die Web-App (Entwurf A in #31, Handy-Format). Ein eingebetteter Stil-Block, in der Richtlinie nur
# per Hash erlaubt: kein unsafe-inline, keine Stil-Datei, keine style-Attribute.
_STIL = """
body{margin:0;background:#F2F4F0;color:#1A2521;font:16px/1.5 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}
main{max-width:480px;margin:0 auto;padding:48px 20px 24px}
h1{font-size:28px;line-height:1.15;margin:0 0 8px}
p{margin:0 0 8px}
.frage{font-size:18px;font-weight:600;margin-bottom:16px}
.karte{background:#fff;border:1px solid #D3D9D0;border-radius:12px;padding:14px 16px;margin-bottom:16px}
.karte p{margin:0}
.fehler{border-color:#A1260F;color:#A1260F;font-weight:600}
.still{color:#4C5752;font-size:15px}
button{display:block;width:100%;min-height:48px;margin-top:12px;padding:10px 16px;font:inherit;font-weight:600;border-radius:12px;cursor:pointer}
.haupt{color:#fff;background:#1F6F5B;border:1px solid #1F6F5B;margin-top:20px}
.zweit{color:#1F6F5B;background:#fff;border:1px solid #1F6F5B}
[hidden]{display:none}
.warn{border-color:#9A6B00;background:#FFF8E6}
.warn p{font-weight:600;color:#5C4100}
"""
_STIL_HASH = base64.b64encode(hashlib.sha256(_STIL.encode()).digest()).decode()
_STIL_BLOCK = f"<style>{_STIL}</style>"


def seiten_koepfe(einmalwert: str) -> dict:
    """Köpfe der Bestätigungsseite: nur die eigene Schrift mit Einmalwert und der eigene Stil per Hash, nicht einbettbar, keine Formulare."""
    return {"Content-Security-Policy": f"default-src 'none'; script-src 'nonce-{einmalwert}'; style-src 'sha256-{_STIL_HASH}';"
                                       " connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none';"
                                       " require-trusted-types-for 'script'",
            "X-Frame-Options": "DENY"}


def fehlerseite(sprache: str) -> str:
    t = lambda schluessel: html.escape(texte.text(sprache, schluessel))  # noqa: E731
    return (f'<!doctype html><html lang="{sprache}"><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width, initial-scale=1">'
            f'<title>{t("oauth.titel")}</title>{_STIL_BLOCK}'
            f'<main><h1>{t("oauth.titel")}</h1><div class="karte fehler"><p>{t("oauth.ungueltig")}</p></div></main></html>')


_SCHRIFT = """
const d = JSON.parse(document.getElementById("anfrage").textContent);
const b = s => Uint8Array.from(atob(s.replace(/-/g, "+").replace(/_/g, "/")), c => c.charCodeAt(0));
document.getElementById("knopf").onclick = async () => {
  try {
    const a = await (await fetch("/oauth/aufgabe", {method: "POST"})).json();
    const c = await navigator.credentials.get({publicKey: {challenge: b(a.aufgabe), rpId: a.rp_id, userVerification: "required"}});
    const r = await fetch("/oauth/bestaetigen", {method: "POST", headers: {"Content-Type": "application/json"},
                                               body: JSON.stringify({anfrage: d, antwort: c.toJSON()})});
    if (!r.ok) throw new Error();
    location.href = (await r.json()).weiter;
  } catch (e) { document.getElementById("fehler").hidden = false; }
};
document.getElementById("abbrechen").onclick = () => {
  const q = new URLSearchParams({error: "access_denied"});
  if (d.state) q.set("state", d.state);
  location.href = d.redirect_uri + "?" + q;
};
"""


class Oauth:
    """Alles zur Anmeldung der Claude-App. `adresse` ist INBOX_ADRESSE; `uhr` ersetzt in Tests die Zeit."""

    def __init__(self, speicher: Speicher, anmeldung: Anmeldung, adresse: str, uhr=None):
        self.speicher = speicher
        self.anmeldung = anmeldung
        self.adresse = adresse
        self.ressource = adresse + "/mcp"
        self._uhr = uhr or (lambda: datetime.now(timezone.utc))

    def _jetzt(self) -> datetime:
        return self._uhr().replace(microsecond=0)

    def jetzt_text(self) -> str:
        """Die Zeit dieser Anmeldung wie in der Datenbank, für die Frist der Zugangsschlüssel (dieselbe Uhr wie beim Ausstellen)."""
        return _zeit(self._jetzt())

    # ---- Beschreibungen (RFC 9728, RFC 8414) -------------------------------------------------------------------

    def beschreibung_ressource(self) -> dict:
        return {"resource": self.ressource, "authorization_servers": [self.adresse], "scopes_supported": [SCOPE],
                "bearer_methods_supported": ["header"]}

    def beschreibung_server(self) -> dict:
        a = self.adresse
        return {"issuer": a, "authorization_endpoint": a + "/oauth/authorize", "token_endpoint": a + "/oauth/token",
                "registration_endpoint": a + "/oauth/register", "response_types_supported": ["code"],
                "grant_types_supported": ["authorization_code", "refresh_token"], "code_challenge_methods_supported": ["S256"],
                "token_endpoint_auth_methods_supported": ["none"], "scopes_supported": [SCOPE]}

    # ---- Programm-Anmeldung (RFC 7591) -------------------------------------------------------------------------

    def programm_anmelden(self, daten) -> dict:
        """Meldet ein Programm an; nur mit genau dem Rückweg von Claude und höchstens PROGRAMME_HOECHSTENS zugleich."""
        if not isinstance(daten, dict):
            raise Abweisung("invalid_client_metadata")
        rueckwege = daten.get("redirect_uris")
        if not (isinstance(rueckwege, list) and len(rueckwege) == 1 and rueckweg_erlaubt(rueckwege[0])):
            raise Abweisung("invalid_redirect_uri")
        rueckweg = rueckwege[0]
        if daten.get("token_endpoint_auth_method", "none") != "none":
            raise Abweisung("invalid_client_metadata")
        try:
            name = regeln.text_lesen(daten.get("client_name"), NAME_HOECHSTENS, "eingabe")
        except Fehler:
            raise Abweisung("invalid_client_metadata") from None
        client_id, jetzt = secrets.token_urlsafe(24), self._jetzt()
        if not self.speicher.programm_anlegen(client_id, name, rueckweg, _zeit(jetzt), _zeit(jetzt - PROGRAMM_RUHE),
                                              PROGRAMME_HOECHSTENS):
            raise Abweisung("invalid_client_metadata")
        return {"client_id": client_id, "client_id_issued_at": int(jetzt.timestamp()), "client_name": name,
                "redirect_uris": [rueckweg], "token_endpoint_auth_method": "none",
                "grant_types": ["authorization_code", "refresh_token"], "response_types": ["code"]}

    # ---- Bestätigungsseite und Bestätigung ---------------------------------------------------------------------

    def anfrage_pruefen(self, angaben) -> dict:
        """Prüft eine Anfrage an `authorize` vollständig und gibt die bereinigten Angaben zurück."""
        namen = ("response_type", "client_id", "redirect_uri", "code_challenge", "code_challenge_method", "resource")
        if not isinstance(angaben, dict) or not all(_wert(angaben.get(n)) for n in namen):
            raise Abweisung("invalid_request")
        state = angaben.get("state")
        if state is not None and not (isinstance(state, str) and len(state) <= STATE_HOECHSTENS):
            raise Abweisung("invalid_request")
        programm = self.speicher.programm(angaben["client_id"])
        if (programm is None or angaben["response_type"] != "code" or not rueckweg_passt(programm["redirect_uri"], angaben["redirect_uri"])
                or angaben["code_challenge_method"] != "S256" or not _PKCE.fullmatch(angaben["code_challenge"])
                or angaben["resource"] != self.ressource):
            raise Abweisung("invalid_request")
        geprueft = {n: angaben[n] for n in namen}
        if state is not None:
            geprueft["state"] = state
        return geprueft

    def seite(self, angaben, sprache: str, einmalwert: str) -> str:
        """Die Bestätigungsseite zu einer gültigen Anfrage (sonst `Abweisung`)."""
        anfrage = self.anfrage_pruefen(angaben)
        t = lambda schluessel, **a: html.escape(texte.text(sprache, schluessel, **a))  # noqa: E731
        daten = json.dumps(anfrage).replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
        lokal = _lokal(anfrage["redirect_uri"]) is not None
        rueckweg = t("oauth.rueckweg_lokal") if lokal else t("oauth.rueckweg", host=urlsplit(anfrage["redirect_uri"]).hostname or "")
        warnung = t("oauth.warnung_lokal" if lokal else "oauth.warnung")
        return (f'<!doctype html><html lang="{sprache}"><meta charset="utf-8">'
                '<meta name="viewport" content="width=device-width, initial-scale=1">'
                f'<title>{t("oauth.titel")}</title>{_STIL_BLOCK}'
                f'<main><h1>{t("oauth.titel")}</h1><p class="frage">{t("oauth.frage")}</p>'
                f'<div class="karte"><p>{t("oauth.darf")}</p></div><p class="still">{rueckweg}</p>'
                f'<div class="karte warn"><p>{warnung}</p></div>'
                f'<div id="fehler" class="karte fehler" hidden><p>{t("oauth.misslungen")}</p></div>'
                f'<button id="knopf" class="haupt" type="button">{t("oauth.knopf")}</button>'
                f'<button id="abbrechen" class="zweit" type="button">{t("oauth.abbrechen")}</button></main>'
                f'<script type="application/json" id="anfrage">{daten}</script>'
                f'<script nonce="{einmalwert}">{_SCHRIFT}</script></html>')

    def bestaetigen(self, anfrage, antwort, herkunft) -> str:
        """Prüft Anfrage, Herkunft und Passkey-Antwort und gibt den Rückweg mit neuem Code zurück."""
        if herkunft != self.adresse:
            raise Abweisung("invalid_request")
        geprueft = self.anfrage_pruefen(anfrage)
        try:
            passkey_id = self.anmeldung.bestaetigen(antwort, weg="oauth")  # nur Aufgaben der Bestätigungsseite (#109)
        except Fehler:
            raise Abweisung("invalid_request") from None
        code, jetzt = secrets.token_urlsafe(32), self._jetzt()
        self.speicher.oauth_code_anlegen(_pruefwert(code), geprueft["client_id"], geprueft["redirect_uri"],
                                         geprueft["code_challenge"], passkey_id, _zeit(jetzt + CODE_GILT), _zeit(jetzt))
        angaben = {"code": code, **({"state": geprueft["state"]} if "state" in geprueft else {})}
        return geprueft["redirect_uri"] + "?" + urlencode(angaben)

    # ---- Code gegen Zugang, Erneuern ---------------------------------------------------------------------------

    def tauschen(self, daten: dict) -> dict:
        art = daten.get("grant_type")
        if art == "authorization_code":
            return self._code_tauschen(daten)
        if art == "refresh_token":
            return self._erneuern(daten)
        raise Abweisung("invalid_request" if art is None else "unsupported_grant_type")

    def _code_tauschen(self, daten: dict) -> dict:
        """Der Code ist mit dem ersten Versuch verbraucht. Schlägt ein Tausch fehl, gilt auch kein anderer offener Code
        des genannten Programms mehr."""
        code, client_id = daten.get("code"), daten.get("client_id")
        zeile = self.speicher.oauth_code_verbrauchen(_pruefwert(code)) if _wert(code) else None
        jetzt = self._jetzt()
        programm = self.speicher.programm(zeile["client_id"]) if zeile is not None else None
        if (programm is None or zeile["bis"] < _zeit(jetzt) or not _gleich(client_id, zeile["client_id"])
                or not _gleich(daten.get("redirect_uri"), zeile["redirect_uri"]) or daten.get("resource") != self.ressource
                or not _pkce_passt(daten.get("code_verifier"), zeile["code_challenge"])):
            if _wert(client_id):
                self.speicher.oauth_codes_verwerfen(client_id)
            raise Abweisung("invalid_grant")
        schluessel, erneuerung = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
        # Ein Programm auf dem eigenen Rechner (Claude Code) heißt in der Liste der Zugänge, wie es sich nennt (#513).
        vorsatz = "" if _lokal(programm["redirect_uri"]) else BEZEICHNUNG
        bezeichnung = f"{vorsatz} {programm['name']}".strip()[:NAME_HOECHSTENS]
        self.speicher.oauth_zugang_anlegen(programm["client_id"], bezeichnung, _pruefwert(schluessel), _zeit(jetzt + ZUGANG_GILT),
                                           _pruefwert(erneuerung), _zeit(jetzt + ERNEUERUNG_GILT), _zeit(jetzt))
        return self._schluessel_antwort(schluessel, erneuerung)

    def _erneuern(self, daten: dict) -> dict:
        """Ein Erneuerungsschlüssel gilt einmal; er ersetzt beide Schlüssel desselben Zugangs. Eine Wiederholung des
        zuletzt ersetzten Schlüssels behandelt der Speicher (doppelte Vorlage oder Widerruf, #110)."""
        erneuerung, client_id = daten.get("refresh_token"), daten.get("client_id")
        if not (_wert(erneuerung) and _wert(client_id)) or daten.get("resource", self.ressource) != self.ressource:
            raise Abweisung("invalid_grant")
        schluessel, neu, jetzt = secrets.token_urlsafe(32), secrets.token_urlsafe(32), self._jetzt()
        if not self.speicher.oauth_erneuern(_pruefwert(erneuerung), client_id, _pruefwert(schluessel), _zeit(jetzt + ZUGANG_GILT),
                                            _pruefwert(neu), _zeit(jetzt + ERNEUERUNG_GILT), _zeit(jetzt),
                                            _zeit(jetzt - WIEDERVORLAGE)):
            raise Abweisung("invalid_grant")
        return self._schluessel_antwort(schluessel, neu)

    @staticmethod
    def _schluessel_antwort(schluessel: str, erneuerung: str) -> dict:
        return {"access_token": schluessel, "token_type": "Bearer", "expires_in": int(ZUGANG_GILT.total_seconds()),
                "refresh_token": erneuerung, "scope": SCOPE}
