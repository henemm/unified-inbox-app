"""Die Schnittstelle des Dienstes (HTTP, JSON). Sie reicht nur an `Speicher` und `Anmeldung` weiter.

Zugang: Die Schnittstelle öffnet eine Sitzung nach der Anmeldung mit Passkey (Cookie `__Host-sitzung`) oder der Schlüssel
der Instanz (`INBOX_SCHLUESSEL`, Kopf `Authorization: Bearer …`). Jede Anfrage geht zuerst durch `_zugang`; ohne beides
ist die Antwort auf alles dieselbe, auch auf Pfade, die es nicht gibt. Offen sind allein die Gesundheitsprüfung, die
nicht verrät, was hier läuft, die drei Schritte der Anmeldung selbst und die Hülle der Web-App ohne Daten (`seiten`). Den Konnektor für Claude (`/mcp`) öffnet
allein ein gültiger, nicht widerrufener Konnektor-Zugang; weder der Schlüssel der Instanz noch eine Sitzung öffnen ihn,
und ein Konnektor-Schlüssel nichts anderes. Senden (`POST /api/nachrichten/{id}/antwort`, #124) und die Entwürfe
(`/api/nachrichten/{id}/entwuerfe`, `/api/entwuerfe/{id}/…`, #201) öffnet allein eine Sitzung; der Schlüssel der Instanz
bekommt dort `nur_sitzung`.
"""
from __future__ import annotations

import asyncio
import hashlib
import hmac
import logging
import secrets
from datetime import datetime

from aiohttp import web

from . import abruf_beeper, abruf_kalender, abruf_linkedin, abruf_mail, annahme_imessage, beeper_linkedin, frage, geraeteprotokoll, konnektor, kurz, langsam, lesefaden, nachschlagen, notiz_job, oauth, parallel_job, regeln, seiten, senden, texte, vorrat
from . import eingang as eingangslauf
from .anmeldung import Anmeldung
from .bremse import HAEUFUNG_FEHLER, HAEUFUNG_FENSTER, Bremse, Haeufung, herkunft, kurzwert
from .einstellungen import Einstellungen
from .mitteilungen import Mitteilungen
from .regeln import Fehler
from .speicher import Speicher

SPEICHER = web.AppKey("speicher", Speicher)
VORRAT = web.AppKey("vorrat", vorrat.Rechner)  # rechnet den Vorrat außerhalb der Anfrage-Schleife (#414)
LESEN = web.AppKey("lesen", lesefaden.Lesefaden)  # lange lesende Abrufe außerhalb der Anfrage-Schleife (#490)
EINSTELLUNGEN = web.AppKey("einstellungen", Einstellungen)
ANMELDUNG = web.AppKey("anmeldung", Anmeldung)
MITTEILUNGEN = web.AppKey("mitteilungen", Mitteilungen)  # Web-Push auf dem Gerät (#26)
SUCHE = web.AppKey("suche", object)  # die Suchfunktion für „Wer ist das?“ (`nachschlagen.suche_claude`, in Tests ein Ersatz)
NACHSCHLAGEN_LAEUFT = web.AppKey("nachschlagen_laeuft", set)  # wozu gerade nachgeschlagen wird: ("person", Nummer) oder ("linkedin", Profil)
FRAGE = web.AppKey("frage", object)  # die Frage an Claude zu einem Vorgang (`frage.stellen_claude`, in Tests ein Ersatz)
FRAGEN = web.AppKey("fragen", frage.Zugaenge)  # die einmaligen Zugänge der laufenden Fragen (#425)
ENTWURF_SENDET = web.AppKey("entwurf_sendet", set)  # Entwürfe, die gerade gesendet werden (Sperre je Entwurf, #201)
OAUTH = web.AppKey("oauth", oauth.Oauth)
VERBINDEN = web.AppKey("verbinden", object)  # in Tests: Ersatz der Verbindung zum Postfach (IMAP), sonst None
SMTP_VERBINDEN = web.AppKey("smtp_verbinden", object)  # in Tests: Ersatz der Verbindung zum SMTP-Server, sonst None
SITZUNG_WERT = web.RequestKey("sitzung", str)  # Wert der Sitzung, die die Anfrage geöffnet hat
HERKUNFT = web.RequestKey("herkunft", str)  # Herkunft der Anfrage (inbox/bremse.py), für Bremse und Fehlversuche
BREMSE_ENG = web.AppKey("bremse_eng", Bremse)
BREMSE_WEIT = web.AppKey("bremse_weit", Bremse)
HAEUFUNG = web.AppKey("haeufung", Haeufung)  # Fehlanmeldungen je Herkunft für die Meldung (#177)
_STATUS = {"unbekannt": 404, "anmeldung": 401, "nur_sitzung": 403, "letztes_geraet": 409, "konflikt": 409, "hinweis_geaendert": 409, "hinweis_nicht_fuer_claude": 409, "hinweis_person_weg": 409, "zustand_geaendert": 409, "nur_lesen": 409, "mitteilung_aus": 409, "zu_viele": 429,
           "intern": 500}
RETRY_LAEUFT = 2  # Sekunden bis zum nächsten Versuch, wenn derselbe Aufruf noch läuft
_LOG = logging.getLogger("inbox.dienst")
# Auf jeder Antwort: nichts zwischenspeichern, nichts für Suchmaschinen, und kein Hinweis darauf, womit der Dienst gebaut ist.
_KOEPFE = {"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer",
           "X-Robots-Tag": "noindex, nofollow", "Server": "-"}
ZUGANG = web.RequestKey("zugang", int)  # Nummer des Konnektor-Zugangs einer Anfrage an `/mcp`
TICKET = web.RequestKey("ticket", frage.Ticket)  # der einmalige Zugang einer Anfrage an `/mcp/frage`
GESUNDHEIT = "/api/gesundheit"
MCP = "/mcp"
SITZUNG = "__Host-sitzung"
SITZUNG_COOKIE_TAGE = 90  # so lange hält der Browser das Cookie; ob die Sitzung gilt, entscheidet der Dienst
# Ohne Sitzung erreichbar (nur POST): die Schritte der Anmeldung. Sie prüfen selbst und lehnen alles Übrige ab.
OHNE_SITZUNG = ("/api/anmeldung/aufgabe", "/api/anmeldung/anlegen", "/api/anmeldung/anmelden")
# Ohne Sitzung erreichbar, aber nur mit eingestellter Adresse: die Anmeldung der Claude-App (inbox/oauth.py).
BESCHREIBUNG_RESSOURCE = "/.well-known/oauth-protected-resource"
OAUTH_OFFEN = {("GET", BESCHREIBUNG_RESSOURCE), ("GET", "/.well-known/oauth-authorization-server"), ("POST", "/oauth/register"),
               ("GET", "/oauth/authorize"), ("POST", "/oauth/aufgabe"), ("POST", "/oauth/bestaetigen"), ("POST", "/oauth/token")}
# Bremse je Herkunft (#109): eng für die offenen Anmeldeschritte, großzügig für Konnektor und übrige Claude-App-Pfade.
BREMSE_ENG_PFADE = frozenset(OHNE_SITZUNG + ("/oauth/aufgabe", "/oauth/bestaetigen"))
BREMSE_WEIT_PFADE = frozenset({p for _, p in OAUTH_OFFEN} - BREMSE_ENG_PFADE | {"/mcp", frage.PFAD})


def _sprache(anfrage: web.Request) -> str:
    return texte.sprache_aus_kopf(anfrage.headers.get("Accept-Language"))


def _antwort(daten, status: int = 200) -> web.Response:
    return web.json_response(daten, status=status)


async def _koepfe(anfrage: web.Request, antwort: web.StreamResponse) -> None:
    antwort.headers.update(_KOEPFE)
    if anfrage.path == seiten.WORKER and antwort.status == 200:  # der Browser prüft den Worker selbst nach (#55)
        antwort.headers["Cache-Control"] = "no-cache"


def _fehler_antwort(anfrage: web.Request, f: Fehler) -> web.Response:
    meldung = texte.text(_sprache(anfrage), "fehler." + f.code, **f.angaben)
    return _antwort({"fehler": f.code, "meldung": meldung}, _STATUS.get(f.code, 400))


@web.middleware
async def _fehler(anfrage: web.Request, handler):
    """Fachliche Fehler werden zu einer Antwort mit Kennung und Text in der Sprache der Anfrage."""
    try:
        return await handler(anfrage)
    except Fehler as f:
        if f.code == "anmeldung" and anfrage.path in OHNE_SITZUNG:
            _fehlanmeldung(anfrage)
        return _fehler_antwort(anfrage, f)
    except oauth.Abweisung as a:  # Abweisungen der Anmeldung der Claude-App: nach dem Verfahren, ohne Grund im Klartext
        if a.code in ("invalid_grant", "invalid_request") and anfrage.path in ("/oauth/bestaetigen", "/oauth/token"):
            _fehlanmeldung(anfrage)
        return _antwort({"error": a.code}, 400)
    except (web.HTTPNotFound, web.HTTPMethodNotAllowed):
        return _fehler_antwort(anfrage, Fehler("unbekannt"))
    except web.HTTPException:
        raise
    except Exception as f:  # noqa: BLE001 – hier endet jeder unerwartete Fehler
        # Ins Protokoll kommt nur die Art des Fehlers, nie sein Text: Der könnte Inhalte von Nachrichten enthalten.
        _LOG.error("Unerwarteter Fehler: %s", type(f).__name__)
        return _fehler_antwort(anfrage, Fehler("intern"))


@web.middleware
async def _zugang(anfrage: web.Request, handler):
    """Die eine Stelle, durch die jede Anfrage geht: Schlüssel der Instanz oder gültige Sitzung (Konnektor-Zugang: #6).
    Gesundheitsprüfung und Seiten ohne Anmeldung kommen ungebremst durch, alles andere erst durch die Bremse."""
    if (anfrage.path == GESUNDHEIT or anfrage.path in seiten.OFFEN) and anfrage.method == "GET":
        return await handler(anfrage)
    _bremsen(anfrage)
    if anfrage.path in OHNE_SITZUNG and anfrage.method == "POST":
        return await handler(anfrage)
    adresse = anfrage.app[EINSTELLUNGEN].adresse
    if (anfrage.method, anfrage.path) in OAUTH_OFFEN:
        if not adresse:
            raise Fehler("anmeldung")
        return await handler(anfrage)
    if anfrage.path == MCP:
        kopf = anfrage.headers.get("Authorization", "")
        zugang = (anfrage.app[SPEICHER].zugang_pruefen(kopf[len("Bearer "):], anfrage.app[OAUTH].jetzt_text())
                  if kopf.startswith("Bearer ") else None)
        if zugang is None:
            # Der Hinweis auf die Beschreibung lässt die Claude-App die Anmeldung beginnen (RFC 9728).
            antwort = _fehler_antwort(anfrage, Fehler("anmeldung"))
            if adresse:
                antwort.headers["WWW-Authenticate"] = f'Bearer resource_metadata="{adresse}{BESCHREIBUNG_RESSOURCE}"'
            return antwort
        anfrage[ZUGANG] = zugang
        return await handler(anfrage)
    if anfrage.path == frage.PFAD:  # nur der einmalige Zugang eines laufenden Laufs gilt hier, weder Schlüssel noch Sitzung (#425)
        kopf = anfrage.headers.get("Authorization", "")
        ticket = anfrage.app[FRAGEN].finden(kopf[len("Bearer "):]) if kopf.startswith("Bearer ") else None
        if ticket is None:
            raise Fehler("anmeldung")
        anfrage[TICKET] = ticket
        return await handler(anfrage)
    anmeldung = anfrage.app[ANMELDUNG]
    # Ohne Adresse der Instanz gibt es keine Anmeldung: Dann lehnt jeder Anmelde-Endpunkt ab, auch mit dem Schlüssel.
    if anfrage.path.startswith("/api/anmeldung/") and not anmeldung.rp_id:
        raise Fehler("anmeldung")
    if schluessel_passt(anfrage.app[EINSTELLUNGEN].schluessel, anfrage.headers.get("Authorization", "")):
        return await handler(anfrage)
    wert = anfrage.cookies.get(SITZUNG)
    passkey = anmeldung.sitzung_pruefen(wert)
    if passkey is None:
        raise Fehler("anmeldung")
    # Schreiben mit Sitzung nur von der eigenen Seite: Ein fremder Browser-Tab schickt das Cookie sonst mit.
    if anfrage.method not in ("GET", "HEAD") and anfrage.headers.get("Origin") != anmeldung.adresse:
        raise Fehler("anmeldung")
    anfrage[SITZUNG_WERT] = wert
    return await handler(anfrage)


def _bremsen(anfrage: web.Request) -> None:
    """Merkt die Herkunft der Anfrage und bremst sie auf den gebremsten Pfaden: zu viele ergeben `zu_viele` (429)."""
    quelle = anfrage[HERKUNFT] = herkunft(anfrage.remote, anfrage.headers)
    if anfrage.path in BREMSE_ENG_PFADE:
        bremse = anfrage.app[BREMSE_ENG]
    elif anfrage.path in BREMSE_WEIT_PFADE:
        bremse = anfrage.app[BREMSE_WEIT]
    else:
        return
    if not bremse.erlaubt(quelle):
        raise Fehler("zu_viele")


def _fehlanmeldung(anfrage: web.Request) -> None:
    """Zählt eine abgewiesene Anmeldung je Herkunft; ab der Schwelle im Fenster meldet der Speicher eine Häufung (#177).
    Gemeldet wird nur der Kurzwert der Herkunft, nie die Adresse. Die Bremse (429) kommt hier nie an."""
    quelle, jetzt = anfrage.get(HERKUNFT), anfrage.app[OAUTH].jetzt_text()  # die Uhr des Dienstes, wie bei der Anmeldung
    if quelle is None:
        return
    anzahl = anfrage.app[HAEUFUNG].fehler(quelle, datetime.fromisoformat(jetzt[:-1] + "+00:00").timestamp())
    if anzahl >= HAEUFUNG_FEHLER:
        anfrage.app[SPEICHER].meldung_anlegen("fehlanmeldungen", kurzwert(quelle), anzahl, jetzt)


def schluessel_passt(schluessel: str, kopf: str) -> bool:
    """Trägt der Kopf `Authorization` genau den Schlüssel der Instanz? Ohne eingestellten Schlüssel passt nichts."""
    if not schluessel:
        return False
    # „surrogatepass“: Bytes im Kopf, die kein Text sind, dürfen den Vergleich nicht zum Absturz bringen.
    return hmac.compare_digest(kopf.encode("utf-8", "surrogatepass"), ("Bearer " + schluessel).encode())


async def _erwartung(anfrage: web.Request) -> None:
    """Der Kopf `Expect` wird nicht eigens beantwortet. Sonst antwortete die Bibliothek darauf schon vor der Prüfung des
    Zugangs und mit einer anderen Antwort als auf alles Übrige."""


def _angaben(anfrage: web.Request, erlaubt: set[str]) -> dict:
    """Angaben aus der Adresse (?a=b); unbekannte oder doppelte werden abgelehnt."""
    angaben = anfrage.query
    if set(angaben) - erlaubt or len(angaben) != len(set(angaben)):
        raise Fehler("eingabe")
    return dict(angaben)


def _zahl(wert: str, code: str = "eingabe") -> int:
    if not (wert.isascii() and wert.isdigit() and len(wert) <= 18):
        raise Fehler(code)
    return int(wert)


def _abschnitt(angaben: dict) -> dict:
    """`vor` und `anzahl` so, wie der Speicher sie erwartet."""
    ergebnis = {}
    if "vor" in angaben:
        ergebnis["vor"] = angaben["vor"]
    if "anzahl" in angaben:
        ergebnis["anzahl"] = _zahl(angaben["anzahl"])
    return ergebnis


def _nummer(anfrage: web.Request) -> int:
    return _zahl(anfrage.match_info["id"], "unbekannt")


async def gesundheit(anfrage: web.Request) -> web.Response:
    return _antwort({"ok": anfrage.app[SPEICHER].bereit()})


async def stand(anfrage: web.Request) -> web.Response:
    _angaben(anfrage, set())
    return _antwort({"stand": anfrage.app[SPEICHER].stand()})


async def konten(anfrage: web.Request) -> web.Response:
    _angaben(anfrage, set())
    speicher = anfrage.app[SPEICHER]
    konten = speicher.konten()
    for k in konten:  # Notizen im Kalender, die nicht geschrieben werden konnten (#76); nur wenn es welche gibt
        if k["kanal"] == "kalender" and (n := notiz_job.notiz_fehler(speicher, k["id"])):
            k["notiz_fehler"] = n
    return _antwort({"konten": konten})


def _null_eins(angaben: dict, name: str) -> bool:
    if angaben[name] not in ("0", "1"):
        raise Fehler("eingabe")
    return angaben[name] == "1"


async def unterhaltungen(anfrage: web.Request) -> web.Response:
    angaben = _angaben(anfrage, {"vor", "anzahl", "kanal", "art", "konto", "person", "persoenlich"})
    filter_ = {name: angaben[name] for name in ("kanal", "art") if name in angaben}
    if "persoenlich" in angaben:
        filter_["persoenlich"] = _null_eins(angaben, "persoenlich")
    for name in ("konto", "person"):
        if name in angaben:
            filter_[name] = _zahl(angaben[name])
    return _antwort(anfrage.app[SPEICHER].unterhaltungen(**_abschnitt(angaben), **filter_))


async def eingang(anfrage: web.Request) -> web.Response:
    angaben = _angaben(anfrage, {"vor", "anzahl", "kanal", "art", "wartet", "tage", "persoenlich"})
    filter_ = _eingang_filter(angaben)
    if "persoenlich" in angaben:
        filter_["persoenlich"] = _null_eins(angaben, "persoenlich")
    return _antwort(anfrage.app[SPEICHER].eingang(**_abschnitt(angaben), **filter_))


def _eingang_filter(angaben: dict) -> dict:
    filter_ = {name: angaben[name] for name in ("kanal", "art") if name in angaben}
    if "wartet" in angaben:
        filter_["wartet"] = _null_eins(angaben, "wartet")
    if "tage" in angaben:
        filter_["tage"] = _zahl(angaben["tage"])
    return filter_


async def eingang_bereiche(anfrage: web.Request) -> web.Response:
    """Der Eingang in Bereichen (#191): je Bereich Zahl und ein Abschnitt, dazu die Fehlerzeilen; Filter wie beim Eingang."""
    angaben = _angaben(anfrage, {"anzahl", "kanal", "tage"})
    abschnitt, filter_ = _abschnitt(angaben), _eingang_filter(angaben)
    return _antwort(await anfrage.app[LESEN].lesen(lambda s: s.bereiche(**abschnitt, **filter_)))  # im Nebenfaden (#490)


async def eingang_kurzfassung(anfrage: web.Request) -> web.Response:
    """Messung der Kurzfassung in der Zeile (#175): Zeilen, davon mit Claude, verworfen und die Anteile; nur mit Sitzung."""
    angaben = _angaben(anfrage, {"tage"})
    tage = {"tage": _zahl(angaben["tage"])} if "tage" in angaben else {}
    return _antwort(anfrage.app[SPEICHER].kurzfassung_messung(**tage))


async def eingang_ausgeblendet(anfrage: web.Request) -> web.Response:
    """Wie viele Unterhaltungen „Persönlich“ im Eingang ausblendet (dieselben Filter wie der Eingang)."""
    angaben = _angaben(anfrage, {"kanal", "art", "wartet", "tage"})
    return _antwort(anfrage.app[SPEICHER].ausgeblendet(**_eingang_filter(angaben)))


async def absender_persoenlich_liste(anfrage: web.Request) -> web.Response:
    _angaben(anfrage, set())
    return _antwort({"absender": anfrage.app[SPEICHER].absender_persoenlich_liste()})


async def absender_persoenlich(anfrage: web.Request) -> web.Response:
    daten = await _koerper(anfrage, {"art", "wert", "persoenlich"})
    if "persoenlich" not in daten:
        raise Fehler("eingabe")
    kennung = {name: daten[name] for name in ("art", "wert") if name in daten}
    return _antwort({"absender": anfrage.app[SPEICHER].absender_persoenlich(kennung, daten["persoenlich"])})


async def unterhaltung(anfrage: web.Request) -> web.Response:
    _angaben(anfrage, set())
    speicher = anfrage.app[SPEICHER]
    u = speicher.unterhaltung(_nummer(anfrage))
    return _antwort({"unterhaltung": {**u, "eintraege": speicher.eintraege(unterhaltung=u["id"])}})


async def nachrichten(anfrage: web.Request) -> web.Response:
    angaben = _angaben(anfrage, {"vor", "anzahl"})
    return _antwort(anfrage.app[SPEICHER].nachrichten(_nummer(anfrage), **_abschnitt(angaben)))


async def unterhaltung_verlauf(anfrage: web.Request) -> web.Response:
    """Der Verlauf je Person, zu dem die Unterhaltung gehört (#379)."""
    _angaben(anfrage, set())
    return _antwort({"verlauf": anfrage.app[SPEICHER].personenverlauf(_nummer(anfrage))})


async def unterhaltung_verlauf_nachrichten(anfrage: web.Request) -> web.Response:
    angaben = _angaben(anfrage, {"vor", "anzahl"})
    return _antwort(anfrage.app[SPEICHER].personenverlauf_nachrichten(_nummer(anfrage), **_abschnitt(angaben)))


async def unterhaltung_einordnungen(anfrage: web.Request) -> web.Response:
    _angaben(anfrage, set())
    return _antwort({"einordnungen": anfrage.app[SPEICHER].einordnungen_zur_seite(_nummer(anfrage))})


async def unterhaltung_bewertung(anfrage: web.Request) -> web.Response:
    _angaben(anfrage, set())
    return _antwort({"bewertung": anfrage.app[SPEICHER].bewertung(_nummer(anfrage))})


async def einordnung_verwerfen(anfrage: web.Request) -> web.Response:
    anfrage.app[SPEICHER].einordnung_verwerfen(_nummer(anfrage))
    return _antwort({"ok": True})


async def einordnung_wiederherstellen(anfrage: web.Request) -> web.Response:
    """„Rückgängig“ nach „Stimmt nicht“ an einem Eintrag von Claude (#638)."""
    anfrage.app[SPEICHER].einordnung_wiederherstellen(_nummer(anfrage))
    return _antwort({"ok": True})


async def bewertung_verwerfen(anfrage: web.Request) -> web.Response:
    anfrage.app[SPEICHER].bewertung_verwerfen(_nummer(anfrage))
    return _antwort({"ok": True})


async def suche(anfrage: web.Request) -> web.Response:
    angaben = _angaben(anfrage, {"q", "vor", "anzahl"})
    return _antwort(anfrage.app[SPEICHER].suche(angaben.get("q", ""), **_abschnitt(angaben)))


async def suche_web(anfrage: web.Request) -> web.Response:
    """Suche der Web-App: das Suchwort steht im Inhalt, nie in der Adresse (so landet es in keinem Zugriffslog davor)."""
    daten = await _koerper(anfrage, {"q", "vor", "anzahl"})
    angaben = {k: str(v) for k, v in daten.items() if k != "q"}
    if not isinstance(daten.get("q"), str) or not all(isinstance(v, (str, int)) and not isinstance(v, bool) for k, v in daten.items() if k != "q"):
        raise Fehler("eingabe")
    return _antwort(anfrage.app[SPEICHER].suche(daten["q"], markiert=True, **_abschnitt(angaben)))


async def suche_alles(anfrage: web.Request) -> web.Response:
    """Ein Suchfeld für alles (#92): Nachrichten, Personen und Termine nach Art getrennt."""
    angaben = _angaben(anfrage, {"q", "anzahl"})
    return _antwort(anfrage.app[SPEICHER].suche_alles(angaben.get("q", ""), **_abschnitt(angaben)))


async def suche_alles_web(anfrage: web.Request) -> web.Response:
    """Wie `suche_alles` für die Web-App: das Suchwort steht im Inhalt, nie in der Adresse; Fundstellen markiert."""
    daten = await _koerper(anfrage, {"q", "anzahl"})
    angaben = {k: str(v) for k, v in daten.items() if k != "q"}
    if not isinstance(daten.get("q"), str) or not all(isinstance(v, (str, int)) and not isinstance(v, bool) for k, v in daten.items() if k != "q"):
        raise Fehler("eingabe")
    return _antwort(anfrage.app[SPEICHER].suche_alles(daten["q"], markiert=True, **_abschnitt(angaben)))


async def personen(anfrage: web.Request) -> web.Response:
    angaben = _angaben(anfrage, {"merkmal"})
    return _antwort({"personen": anfrage.app[SPEICHER].personen(**angaben)})


async def personenliste(anfrage: web.Request) -> web.Response:
    angaben = _angaben(anfrage, {"q"})
    return _antwort({"personen": anfrage.app[SPEICHER].personen_liste(angaben.get("q"))})


async def person(anfrage: web.Request) -> web.Response:
    _angaben(anfrage, set())
    return _antwort({"person": anfrage.app[SPEICHER].person(_nummer(anfrage))})


async def vorgaenge_liste(anfrage: web.Request) -> web.Response:
    _angaben(anfrage, set())
    speicher = anfrage.app[SPEICHER]
    return _antwort({"vorgaenge": speicher.vorgaenge_seite(), "vorschlaege": speicher.vorgang_vorschlaege()})


async def vorgang_seite(anfrage: web.Request) -> web.Response:
    _angaben(anfrage, set())
    return _antwort({"vorgang": anfrage.app[SPEICHER].vorgang_seite(_nummer(anfrage))})


async def vorgang_chat(anfrage: web.Request) -> web.Response:
    """Ältere Nachrichten der Zeitleiste (#574): `vor` ist die Nummer der ältesten gezeigten Nachricht."""
    angaben = _angaben(anfrage, {"vor", "anzahl"})
    return _antwort(anfrage.app[SPEICHER].vorgang_chat(_nummer(anfrage), _zahl(angaben["vor"]) if "vor" in angaben else None,
                                                       min(_zahl(angaben["anzahl"]), 100) if "anzahl" in angaben else 30))


async def unterhaltung_geoeffnet(anfrage: web.Request) -> web.Response:
    """Lesemarke der Unterhaltung setzen (#591); nur im Speicher, an den Quellen wird nichts als gelesen markiert."""
    await _koerper(anfrage, set())
    return _antwort({"unterhaltung": anfrage.app[SPEICHER].unterhaltung_geoeffnet(_nummer(anfrage))})


async def vorgang_geoeffnet(anfrage: web.Request) -> web.Response:
    """Lesemarke des Vorgangs setzen (#333); nur im Speicher, an den Quellen wird nichts markiert."""
    await _koerper(anfrage, set())
    return _antwort({"vorgang": anfrage.app[SPEICHER].vorgang_geoeffnet(_nummer(anfrage))})


async def vorgang_umbenennen(anfrage: web.Request) -> web.Response:
    daten = await _koerper(anfrage, {"name"})
    return _antwort({"vorgang": anfrage.app[SPEICHER].vorgang_umbenennen(_nummer(anfrage), daten.get("name"))})


async def vorgang_zusammenlegen(anfrage: web.Request) -> web.Response:
    """Den Vorgang `quelle` in den der Adresse legen (#335); `name` ist der künftige, ohne Angabe bleibt der des Ziels."""
    daten = await _koerper(anfrage, {"quelle", "name"})
    speicher = anfrage.app[SPEICHER]
    ziel = speicher.vorgaenge_zusammenlegen(_nummer(anfrage), daten.get("quelle"), daten.get("name"))
    return _antwort({"vorgang": speicher.vorgang_seite(ziel["id"])})


async def vorgang_zuordnung_zurueck(anfrage: web.Request) -> web.Response:
    """„Gehört nicht dazu“ (#418): die Nachricht verlässt den Vorgang und kommt nie wieder hinein."""
    await _koerper(anfrage, set())
    nachricht = _zahl(anfrage.match_info["nachricht"], "unbekannt")
    return _antwort({"vorgang": anfrage.app[SPEICHER].vorgang_zuordnung_zurueck(_nummer(anfrage), nachricht)})


async def vorgang_ab_hier(anfrage: web.Request) -> web.Response:
    """„Ab hier gehört nichts mehr dazu“ (#616): diese und alle späteren Nachrichten der Unterhaltung verlassen den Vorgang, auch künftige."""
    await _koerper(anfrage, set())
    nachricht = _zahl(anfrage.match_info["nachricht"], "unbekannt")
    return _antwort({"vorgang": anfrage.app[SPEICHER].vorgang_ab_hier(_nummer(anfrage), nachricht)})


async def vorgang_herausnahme_zurueck(anfrage: web.Request) -> web.Response:
    """„Rückgängig“ nach „Gehört nicht dazu“ oder „Ab hier gehört nichts mehr dazu“ (#616)."""
    await _koerper(anfrage, set())
    return _antwort({"vorgang": anfrage.app[SPEICHER].vorgang_herausnahme_zurueck(_nummer(anfrage))})


async def vorgang_zustand(anfrage: web.Request) -> web.Response:
    """Der Betreiber wählt den Zustand des Vorgangs mit einem Tipp (#419): du, andere (mit `bis`: zugesagt bis), ruht (mit `bis`), erledigt oder regel."""
    daten = await _koerper(anfrage, {"zustand", "bis"})
    return _antwort({"vorgang": anfrage.app[SPEICHER].vorgang_zustand_waehlen(_nummer(anfrage), daten.get("zustand"), daten.get("bis"))})


async def vorgang_wahl_zurueck(anfrage: web.Request) -> web.Response:
    """„Rückgängig“ nach einer Wahl des Zustands (#648): alles wie vor dem Tipp, oder `zustand_geaendert`, wenn sich seither etwas geändert hat."""
    await _koerper(anfrage, set())
    return _antwort({"vorgang": anfrage.app[SPEICHER].vorgang_wahl_zurueck(_nummer(anfrage))})


async def vorgang_warten(anfrage: web.Request) -> web.Response:
    """„Noch warten“ beim fälligen Nachfassen (#422): schiebt es um fünf Werktage ab heute."""
    await _koerper(anfrage, set())
    return _antwort({"vorgang": anfrage.app[SPEICHER].vorgang_warten(_nummer(anfrage))})


async def vorgang_erledigt_antwort(anfrage: web.Request) -> web.Response:
    """Antwort auf „Erledigt?“ (#419): `ja` oder `offen`."""
    daten = await _koerper(anfrage, {"antwort"})
    return _antwort({"vorgang": anfrage.app[SPEICHER].vorgang_erledigt_antwort(_nummer(anfrage), daten.get("antwort"))})


async def vorgang_getrennt_lassen(anfrage: web.Request) -> web.Response:
    await _koerper(anfrage, set())
    anfrage.app[SPEICHER].vorgang_getrennt_lassen(_nummer(anfrage))
    return _antwort({"ok": True})


async def person_akte(anfrage: web.Request) -> web.Response:
    _angaben(anfrage, set())
    return _antwort(anfrage.app[SPEICHER].person_akte_seite(_nummer(anfrage)))


async def person_verlauf(anfrage: web.Request) -> web.Response:
    angaben = _angaben(anfrage, {"vor", "anzahl"})
    return _antwort(anfrage.app[SPEICHER].verlauf(_nummer(anfrage), **_abschnitt(angaben)))


async def merkmale(anfrage: web.Request) -> web.Response:
    _angaben(anfrage, set())
    return _antwort({"merkmale": anfrage.app[SPEICHER].merkmale()})


async def vorschlaege(anfrage: web.Request) -> web.Response:
    angaben = _angaben(anfrage, {"stand", "person"})
    if "person" in angaben:
        angaben["person"] = _zahl(angaben["person"])
    return _antwort({"vorschlaege": anfrage.app[SPEICHER].vorschlaege(**angaben, nur_beurteilte=True)})


def _offen(angaben: dict) -> dict:
    ergebnis = _abschnitt(angaben)
    if "person" in angaben:
        ergebnis["person"] = _zahl(angaben["person"])
    return ergebnis


async def wartet_auf_mich(anfrage: web.Request) -> web.Response:
    return _antwort(anfrage.app[SPEICHER].wartet_auf_mich(**_offen(_angaben(anfrage, {"vor", "anzahl", "person"}))))


async def ich_warte(anfrage: web.Request) -> web.Response:
    return _antwort(anfrage.app[SPEICHER].ich_warte(**_offen(_angaben(anfrage, {"vor", "anzahl", "person"}))))


async def gruppen(anfrage: web.Request) -> web.Response:
    _angaben(anfrage, set())
    return _antwort({"gruppen": anfrage.app[SPEICHER].gruppen()})


async def meldungen(anfrage: web.Request) -> web.Response:
    """Offene Sicherheitsmeldungen für die Inbox (früher Teil von „Heute“, #421)."""
    _angaben(anfrage, set())
    speicher = anfrage.app[SPEICHER]
    return _antwort({"meldungen": speicher.meldungen_offen(), "zeitzone": speicher.zeitzone.key})


async def ueberblick(anfrage: web.Request) -> web.Response:
    angaben = _angaben(anfrage, {"tag"})
    speicher = anfrage.app[SPEICHER]
    return _antwort({"ueberblick": speicher.ueberblick(angaben.get("tag"), ausfuehrlich=True), "ausnahmen": speicher.ausnahmen(),
                     "heute": speicher.tag_heute()})


async def heute_dran(anfrage: web.Request) -> web.Response:
    """Die Karte „Heute dran“ oben in der Inbox (#576), bei jedem Abruf neu berechnet."""
    _angaben(anfrage, set())
    return _antwort({"heute_dran": anfrage.app[SPEICHER].heute_dran()})


async def vorrat_abrufen(anfrage: web.Request) -> web.Response:
    """Vorrat der letzten 30 Tage: bei gleichem Stand nur die Kurzantwort, sonst der ganze Schnappschuss (nur lesend)."""
    angaben = _angaben(anfrage, {"stand"})
    speicher = anfrage.app[SPEICHER]
    if "stand" in angaben and _zahl(angaben["stand"]) == speicher.stand():
        return _antwort({"stand": speicher.stand(), "unveraendert": True})
    return _antwort(await anfrage.app[VORRAT].holen())


async def termine(anfrage: web.Request) -> web.Response:
    angaben = _angaben(anfrage, {"von", "bis", "person", "anzahl", "absteigend", "extern"})
    if "person" in angaben:
        angaben["person"] = _zahl(angaben["person"])
    if "anzahl" in angaben:
        angaben["anzahl"] = _zahl(angaben["anzahl"])
    if "absteigend" in angaben:
        angaben["absteigend"] = _null_eins(angaben, "absteigend")
    if "extern" in angaben:
        angaben["extern"] = _null_eins(angaben, "extern")
    return _antwort({"termine": anfrage.app[SPEICHER].termine(**angaben)})


async def termin(anfrage: web.Request) -> web.Response:
    _angaben(anfrage, set())
    return _antwort({"termin": anfrage.app[SPEICHER].termin(_nummer(anfrage))})


async def herkunft_bestaetigen(anfrage: web.Request) -> web.Response:
    return _antwort(anfrage.app[SPEICHER].herkunft_entscheiden(_nummer(anfrage), True))


async def herkunft_verwerfen(anfrage: web.Request) -> web.Response:
    return _antwort(anfrage.app[SPEICHER].herkunft_entscheiden(_nummer(anfrage), False))


async def _koerper(anfrage: web.Request, erlaubt: set[str]) -> dict:
    """Der Inhalt eines schreibenden Aufrufs: ein JSON-Objekt, das nur erlaubte Felder trägt."""
    try:
        daten = await anfrage.json()
    except (ValueError, RecursionError):
        raise Fehler("eingabe") from None
    if not isinstance(daten, dict) or set(daten) - erlaubt:
        raise Fehler("eingabe")
    return daten


def _nur_sitzung(anfrage: web.Request) -> str:
    """Der Wert der Sitzung; der Schlüssel der Instanz bekommt `nur_sitzung`."""
    sitzung = anfrage.get(SITZUNG_WERT)
    if sitzung is None:
        raise Fehler("nur_sitzung")
    return sitzung


def _senden_weg(anfrage: web.Request, sitzung: str, nummer: int) -> tuple:
    """Postfach der beantworteten Mail und Gerät der Sitzung (Name des Passkeys); andere Kanäle senden nicht."""
    bezug = anfrage.app[SPEICHER].antwort_bezug(nummer)
    postfach = next((p for p in anfrage.app[EINSTELLUNGEN].postfaecher if p.kurzname == bezug["konto"]), None)
    if postfach is None or bezug["kanal"] != "mail":
        raise Fehler("unbekannt")
    geraet = next((g["name"] for g in anfrage.app[ANMELDUNG].geraete(sitzung) if g["aktuell"]), None)
    if geraet is None:  # die Sitzung endete gerade
        raise Fehler("anmeldung")
    return postfach, geraet


def _laeuft(anfrage: web.Request) -> web.Response:
    """Derselbe Aufruf sendet noch: später noch einmal fragen, dann kommt das gespeicherte Endergebnis."""
    antwort = _fehler_antwort(anfrage, Fehler("laeuft"))
    antwort.set_status(409)
    antwort.headers["Retry-After"] = str(RETRY_LAEUFT)
    return antwort


async def antwort_senden(anfrage: web.Request) -> web.Response:
    """Sendet eine Antwort auf eine E-Mail, nur mit Sitzung: Der Schlüssel der Instanz sendet nicht, der Konnektor kommt
    hier gar nicht hin. Das Gerät im Protokoll ist der Name des Passkeys der Sitzung."""
    nummer = _nummer(anfrage)
    sitzung = _nur_sitzung(anfrage)
    daten = await _koerper(anfrage, {"text", "einmal_schluessel", "herkunft", "geaendert"})
    postfach, geraet = _senden_weg(anfrage, sitzung, nummer)
    try:
        eintrag = await senden.antwort_senden_async(
            anfrage.app[SPEICHER], postfach, nummer, daten.get("text"), herkunft=daten.get("herkunft"),
            geaendert=daten.get("geaendert"), geraet=geraet, einmal_schluessel=daten.get("einmal_schluessel"),
            verbinden=anfrage.app[SMTP_VERBINDEN], imap_verbinden=anfrage.app[VERBINDEN])
    except Fehler as f:
        if f.code != "laeuft":
            raise
        return _laeuft(anfrage)
    return _antwort({"ausgang": eintrag})


# ---- Ausgang (#181): nur lesen und nur mit Sitzung; für Claude gibt es ihn nicht ---------------------------------

async def ausgang_liste(anfrage: web.Request) -> web.Response:
    _nur_sitzung(anfrage)
    angaben = _angaben(anfrage, {"anzahl"})
    anzahl = _zahl(angaben.get("anzahl", "50"))
    if not 1 <= anzahl <= 200:
        raise Fehler("eingabe")
    return _antwort(anfrage.app[SPEICHER].ausgang_liste(anzahl))


async def ausgang_eintrag(anfrage: web.Request) -> web.Response:
    _nur_sitzung(anfrage)
    return _antwort({"ausgang": anfrage.app[SPEICHER].ausgang_eintrag(_zahl(anfrage.match_info["id"]))})


async def ausgang_nur_lesen(anfrage: web.Request) -> web.Response:
    """Der Ausgang lässt sich nur lesen: jede andere Methode als GET bekommt 405."""
    antwort = _fehler_antwort(anfrage, Fehler("eingabe"))
    antwort.set_status(405)
    antwort.headers["Allow"] = "GET, HEAD"
    return antwort


# ---- Entwürfe (#201): nur mit Sitzung; der Empfänger kommt allein aus antwort_bezug ---------------------------------

async def entwuerfe_liste(anfrage: web.Request) -> web.Response:
    """Die Entwürfe zu einer Mail und der Kopf fürs Sendefenster (#626): die Adresse, mit der wirklich gesendet würde, und
    der Betreff der Antwort; `von` ist leer, wo dieses Konto nicht sendet."""
    _nur_sitzung(anfrage)
    nummer = _nummer(anfrage)
    entwuerfe = anfrage.app[SPEICHER].entwuerfe(nummer)
    bezug = anfrage.app[SPEICHER].antwort_bezug(nummer)
    postfach = next((p for p in anfrage.app[EINSTELLUNGEN].postfaecher if p.kurzname == bezug["konto"]), None)
    try:
        von = senden.absender(postfach) if postfach and postfach.smtp and bezug["kanal"] == "mail" else None
    except Fehler:
        von = None
    return _antwort({"entwuerfe": entwuerfe, "kopf": {"von": von, "betreff": senden.betreff_antwort(bezug["betreff"] or "")}})


async def entwurf_anlegen(anfrage: web.Request) -> web.Response:
    _nur_sitzung(anfrage)
    daten = await _koerper(anfrage, {"text"})
    return _antwort({"entwurf": anfrage.app[SPEICHER].entwurf_anlegen(_nummer(anfrage), daten.get("text"), wer="ich")})


async def entwurf_aendern(anfrage: web.Request) -> web.Response:
    _nur_sitzung(anfrage)
    if _nummer(anfrage) in anfrage.app[ENTWURF_SENDET]:  # wird gerade gesendet: nichts ändern
        return _laeuft(anfrage)
    daten = await _koerper(anfrage, {"text"})
    return _antwort({"entwurf": anfrage.app[SPEICHER].entwurf_aendern(_nummer(anfrage), daten.get("text"), wer="ich")})


async def entwurf_verwerfen(anfrage: web.Request) -> web.Response:
    _nur_sitzung(anfrage)
    if _nummer(anfrage) in anfrage.app[ENTWURF_SENDET]:  # wird gerade gesendet: nichts verwerfen
        return _laeuft(anfrage)
    if await anfrage.read():  # leerer Körper oder `{}`
        await _koerper(anfrage, set())
    return _antwort({"entwurf": anfrage.app[SPEICHER].entwurf_verwerfen(_nummer(anfrage), wer="ich")})


async def entwurf_wiederherstellen(anfrage: web.Request) -> web.Response:
    """„Rückgängig“ nach dem Verwerfen (#629)."""
    _nur_sitzung(anfrage)
    if await anfrage.read():  # leerer Körper oder `{}`
        await _koerper(anfrage, set())
    return _antwort({"entwurf": anfrage.app[SPEICHER].entwurf_wiederherstellen(_nummer(anfrage), wer="ich")})


def _passt_zum_entwurf(speicher: Speicher, eintrag: dict, entwurf: dict) -> bool:
    """Ein Protokoll-Eintrag gehört zu genau diesem offenen Entwurf: dieselbe Mail, derselbe Text (Prüfwert), dieselbe
    Herkunft und `geaendert`, und kein anderer Entwurf trägt ihn schon."""
    herkunft = ({"art": "betreiber"} if entwurf["herkunft"] == "betreiber"
                else {"art": "claude", "zeit": entwurf["zeit"], "belege": entwurf["belege"]})
    return (eintrag["nachricht"] == entwurf["nachricht"] and eintrag["herkunft"] == herkunft
            and eintrag["geaendert"] == entwurf["geaendert"]
            and eintrag["pruefwert"] == hashlib.sha256(entwurf["text"].encode("utf-8")).hexdigest()
            and not any(e["ausgang_id"] == eintrag["nummer"] for e in speicher.entwuerfe(entwurf["nachricht"])))


def _schon_gesendet(speicher: Speicher, entwurf_id: int, schluessel) -> dict | None:
    """Derselbe Einmal-Schlüssel noch einmal: der gespeicherte Eintrag, ohne zweite Mail. Brach der erste Aufruf nach dem
    Senden ab, wird `gesendet` am Entwurf hier nachgesetzt. Ein Schlüssel, der zu einer anderen Sendung gehört, setzt
    nichts: `nicht_offen` für einen nicht offenen Entwurf, sonst `eingabe`."""
    if not isinstance(schluessel, str):
        raise Fehler("eingabe")
    eintrag = speicher.ausgang_holen(einmal_schluessel=schluessel)
    if eintrag is None:
        return None
    entwurf = speicher.entwurf(entwurf_id)
    if entwurf["zustand"] != "offen":
        if entwurf["ausgang_id"] != eintrag["nummer"]:
            raise Fehler("nicht_offen")
        return {"entwurf": entwurf, "ausgang": eintrag}
    if not _passt_zum_entwurf(speicher, eintrag, entwurf):
        raise Fehler("eingabe")
    if eintrag["ergebnis"] == "offen":
        raise Fehler("laeuft")
    if eintrag["ergebnis"] == "gesendet" and entwurf["zustand"] == "offen":
        entwurf = speicher.entwurf_gesendet(entwurf_id, eintrag["nummer"])
    return {"entwurf": entwurf, "ausgang": eintrag}


async def _entwurf_uebergeben(anfrage: web.Request, sitzung: str, entwurf_id: int, schluessel: str) -> dict:
    """Sendet genau diesen Entwurf: Text, Herkunft und `geaendert` kommen aus dem Speicher, nie aus dem Körper."""
    speicher = anfrage.app[SPEICHER]
    schon = _schon_gesendet(speicher, entwurf_id, schluessel)
    if schon is not None:
        return schon
    vor = speicher.entwurf_senden_vorbereiten(entwurf_id)
    postfach, geraet = _senden_weg(anfrage, sitzung, vor["nachricht"])
    eintrag = await senden.antwort_senden_async(
        speicher, postfach, vor["nachricht"], vor["text"], herkunft=vor["herkunft"], geaendert=vor["geaendert"],
        geraet=geraet, einmal_schluessel=schluessel, verbinden=anfrage.app[SMTP_VERBINDEN],
        imap_verbinden=anfrage.app[VERBINDEN])
    if eintrag["ergebnis"] == "gesendet":
        return {"entwurf": speicher.entwurf_gesendet(entwurf_id, eintrag["nummer"]), "ausgang": eintrag}
    return {"entwurf": speicher.entwurf(entwurf_id), "ausgang": eintrag}


async def entwurf_senden(anfrage: web.Request) -> web.Response:
    """Sendet einen offenen, aktuellen Entwurf. Während derselbe Entwurf gerade gesendet wird, bekommt jeder weitere
    Aufruf `laeuft` (409), auch mit anderem Einmal-Schlüssel."""
    entwurf_id = _nummer(anfrage)
    sitzung = _nur_sitzung(anfrage)
    daten = await _koerper(anfrage, {"einmal_schluessel"})
    sendet = anfrage.app[ENTWURF_SENDET]
    if entwurf_id in sendet:
        return _laeuft(anfrage)
    sendet.add(entwurf_id)
    try:
        return _antwort(await _entwurf_uebergeben(anfrage, sitzung, entwurf_id, daten.get("einmal_schluessel")))
    except Fehler as f:
        if f.code != "laeuft":
            raise
        return _laeuft(anfrage)
    finally:
        sendet.discard(entwurf_id)


async def vorschlag_annehmen(anfrage: web.Request) -> web.Response:
    """Zustimmen; `ohne` nennt Adressen, die dabei herausbleiben (#415). Ohne Inhalt wie bisher alle."""
    daten = await _koerper(anfrage, {"ohne"}) if anfrage.can_read_body else {}
    return _antwort(anfrage.app[SPEICHER].vorschlag_entscheiden(_nummer(anfrage), True, ohne=daten.get("ohne", ())))


async def vorschlag_verwerfen(anfrage: web.Request) -> web.Response:
    return _antwort(anfrage.app[SPEICHER].vorschlag_entscheiden(_nummer(anfrage), False))


async def person_aendern(anfrage: web.Request) -> web.Response:
    """Von der Seite aus nur die Schalter „Nicht für Claude“ und „Sofort melden“; Name, Notiz und Merkmale gibt die Seite nicht frei."""
    daten = await _koerper(anfrage, {"nicht_fuer_claude", "sofort_melden"})
    return _antwort({"person": anfrage.app[SPEICHER].person_aendern(_nummer(anfrage), daten)})


def _stil_person(anfrage: web.Request) -> int | None:
    """Stilprofil einer Person (`/api/personen/{id}/stil…`) oder das allgemeine (`/api/stil…`)."""
    return _nummer(anfrage) if "id" in anfrage.match_info else None


async def stil(anfrage: web.Request) -> web.Response:
    """Stilprofil lesen (Issue #118); dieselbe Methode wie das Werkzeug `stil_lesen` des Konnektors."""
    _angaben(anfrage, set())
    return _antwort({"stil": anfrage.app[SPEICHER].stil(_stil_person(anfrage))})


async def stil_aendern(anfrage: web.Request) -> web.Response:
    """Ein Merkmal des Stilprofils festlegen; nur der Betreiber, der Konnektor hat dafür kein Werkzeug."""
    daten = await _koerper(anfrage, {"merkmal", "wert"})
    if set(daten) != {"merkmal", "wert"}:
        raise Fehler("eingabe")
    return _antwort({"stil": anfrage.app[SPEICHER].stil_aendern(_stil_person(anfrage), daten["merkmal"], daten["wert"])})


async def stil_zuruecksetzen(anfrage: web.Request) -> web.Response:
    """„Wie ermittelt“: ein Merkmal (ohne Angabe: alle) wieder aus den Mails ermitteln."""
    daten = await _koerper(anfrage, {"merkmal"})
    return _antwort({"stil": anfrage.app[SPEICHER].stil_zuruecksetzen(_stil_person(anfrage), daten.get("merkmal"))})


async def antworten(anfrage: web.Request) -> web.Response:
    """Setup „Antworten“ (#182): der Schalter und je Mail-Konto, ob Senden eingerichtet ist (nur ja/nein, nie Zugangsdaten)."""
    _angaben(anfrage, set())
    smtp = {p.kurzname for p in anfrage.app[EINSTELLUNGEN].postfaecher if p.smtp is not None}
    konten = [{"kurzname": k["kurzname"], "name": k["bezeichnung"], "senden": k["kurzname"] in smtp}
              for k in anfrage.app[SPEICHER].konten() if k["kanal"] == "mail"]
    return _antwort({**anfrage.app[SPEICHER].antworten_lesen(), "konten": konten})


async def antworten_aendern(anfrage: web.Request) -> web.Response:
    """Schaltet „Claude bereitet Antworten vor“; der Körper ist genau {"vorbereiten": true|false}."""
    daten = await _koerper(anfrage, {"vorbereiten"})
    if not isinstance(daten.get("vorbereiten"), bool):
        raise Fehler("eingabe")
    return _antwort(anfrage.app[SPEICHER].antworten_aendern(daten["vorbereiten"]))


async def person_notiz(anfrage: web.Request) -> web.Response:
    """Die eigene Notiz zu einer Person schreiben oder ändern (leer löscht sie); sie gehört dem Betreiber, Claude ändert sie nie."""
    daten = await _koerper(anfrage, {"notiz"})
    if "notiz" not in daten:
        raise Fehler("eingabe")
    return _antwort({"person": anfrage.app[SPEICHER].person_aendern(_nummer(anfrage), {"notiz": daten["notiz"]})})


async def person_woher(anfrage: web.Request) -> web.Response:
    """„Woher du sie kennst“ selbst schreiben (ersetzt den geltenden Text) oder leer speichern (gibt das Feld für Claude frei)."""
    daten = await _koerper(anfrage, {"text"})
    if "text" not in daten:
        raise Fehler("eingabe")
    return _antwort({"woher": anfrage.app[SPEICHER].woher_setzen(_nummer(anfrage), daten["text"])})


async def person_veranstaltung_nein(anfrage: web.Request) -> web.Response:
    """„Nein“ zu „Vom … am …?“ an der Person (#700), mit `/zurueck` am Ende Rückgängig. Antwort: die Person."""
    daten = await _koerper(anfrage, {"termin"})
    s = anfrage.app[SPEICHER]
    merken = s.veranstaltung_ablehnen_zuruecknehmen if anfrage.path.endswith("/zurueck") else s.veranstaltung_ablehnen
    return _antwort({"person": merken(_nummer(anfrage), daten.get("termin"))})


def _akte_art(anfrage: web.Request) -> tuple[str, object]:
    """Gehört der Aufruf zur Akte einer Person oder eines Vorgangs (#397), und die Seite, die danach zurückkommt."""
    if anfrage.path.startswith("/api/vorgaenge/"):
        return "vorgang", anfrage.app[SPEICHER].vorgang_seite
    return "person", anfrage.app[SPEICHER].person_akte_seite


async def person_akte_aendern(anfrage: web.Request) -> web.Response:
    """Der Betreiber ändert die Akte der Person oder des Vorgangs: eine neue Fassung von ihm (#336, #397)."""
    daten = await _koerper(anfrage, {"text", "fassung"})
    art, seite = _akte_art(anfrage)
    anfrage.app[SPEICHER].akte_aendern(art, _nummer(anfrage), daten.get("text"), daten.get("fassung"))
    return _antwort({"vorgang": seite(_nummer(anfrage))} if art == "vorgang" else seite(_nummer(anfrage)))


async def person_akte_zurueck(anfrage: web.Request) -> web.Response:
    """„Stimmt nicht“: die Akte geht auf die vorige Fassung zurück (#336, #397)."""
    daten = await _koerper(anfrage, {"fassung"})
    art, seite = _akte_art(anfrage)
    anfrage.app[SPEICHER].akte_zurueck(art, _nummer(anfrage), daten.get("fassung"))
    return _antwort({"vorgang": seite(_nummer(anfrage))} if art == "vorgang" else seite(_nummer(anfrage)))


async def person_akte_zurueck_aufheben(anfrage: web.Request) -> web.Response:
    """„Rückgängig“ nach „Stimmt nicht“ an der Akte: der abgelehnte Text gilt wieder (#638)."""
    daten = await _koerper(anfrage, {"fassung"})
    art, seite = _akte_art(anfrage)
    anfrage.app[SPEICHER].akte_zurueck_aufheben(art, _nummer(anfrage), daten.get("fassung"))
    return _antwort({"vorgang": seite(_nummer(anfrage))} if art == "vorgang" else seite(_nummer(anfrage)))


async def akte_vorschlag_entscheiden(anfrage: web.Request) -> web.Response:
    """Der Betreiber übernimmt oder verwirft den Vorschlag von Claude zur Akte der Person oder des Vorgangs (#336, #397)."""
    await _koerper(anfrage, set())
    speicher = anfrage.app[SPEICHER]
    art, seite = _akte_art(anfrage)
    vorschlag = int(anfrage.match_info["vorschlag"]) if anfrage.match_info["vorschlag"].isdigit() else 0
    if anfrage.path.endswith("/uebernehmen"):
        speicher.vorschlag_uebernehmen(vorschlag)
    else:
        speicher.vorschlag_verwerfen(vorschlag)
    return _antwort({"vorgang": seite(_nummer(anfrage))} if art == "vorgang" else seite(_nummer(anfrage)))


async def vorgang_punkt_aendern(anfrage: web.Request) -> web.Response:
    """Der Betreiber ändert einen Punkt unter „Vereinbart“ oder „Offen“: eine neue Fassung von ihm (#423)."""
    daten = await _koerper(anfrage, {"text", "fassung"})
    speicher = anfrage.app[SPEICHER]
    speicher.punkt_aendern(_nummer(anfrage), _punkt_nummer(anfrage), daten.get("text"), daten.get("fassung"))
    return _antwort({"vorgang": speicher.vorgang_seite(_nummer(anfrage))})


async def vorgang_punkt_zurueck(anfrage: web.Request) -> web.Response:
    """„Stimmt nicht“ an einem Punkt von Claude: die vorige Fassung gilt wieder, sonst entfällt er (#423)."""
    daten = await _koerper(anfrage, {"fassung"})
    speicher = anfrage.app[SPEICHER]
    speicher.punkt_zurueck(_nummer(anfrage), _punkt_nummer(anfrage), daten.get("fassung"))
    return _antwort({"vorgang": speicher.vorgang_seite(_nummer(anfrage))})


async def vorgang_punkt_oeffnen(anfrage: web.Request) -> web.Response:
    """„Wieder öffnen“ an einem von Claude beendeten Punkt und, mit `/aufheben`, das „Rückgängig“ dazu (#462)."""
    daten = await _koerper(anfrage, {"fassung"})
    speicher = anfrage.app[SPEICHER]
    tun = speicher.punkt_oeffnen_aufheben if anfrage.path.endswith("/aufheben") else speicher.punkt_oeffnen
    tun(_nummer(anfrage), _punkt_nummer(anfrage), daten.get("fassung"))
    return _antwort({"vorgang": speicher.vorgang_seite(_nummer(anfrage))})


def _punkt_nummer(anfrage: web.Request) -> int:
    wert = anfrage.match_info["punkt"]
    return int(wert) if wert.isdigit() else 0


async def person_hinweis(anfrage: web.Request) -> web.Response:
    """Ein Hinweis des Betreibers an Claude zu einer Person (#353), einer Firma (#680) oder einer Unterhaltung (#682); nur hier, nie über den Konnektor."""
    daten = await _koerper(anfrage, {"text"})
    if "text" not in daten:
        raise Fehler("eingabe")
    s = anfrage.app[SPEICHER]
    geben = {"firmen": s.firma_hinweis_geben, "unterhaltungen": s.unterhaltung_hinweis_geben}.get(anfrage.path.split("/")[2], s.hinweis_geben)
    hinweis = geben(_nummer(anfrage), daten["text"])
    try:
        eingangslauf.anstossen(anfrage.app[EINSTELLUNGEN])  # Claude legt gleich los, nicht erst im nächsten Durchgang (#678)
    except OSError:
        pass  # nur eine Beschleunigung: der nächste Durchgang nimmt den Hinweis ohnehin mit
    return _antwort({"hinweis": hinweis})


async def hinweis_zurueck(anfrage: web.Request) -> web.Response:
    await _koerper(anfrage, set())
    return _antwort(anfrage.app[SPEICHER].hinweis_zuruecknehmen(_nummer(anfrage)))


async def hinweis_entscheiden(anfrage: web.Request) -> web.Response:
    """Claudes Vorschlag zu einem Hinweis übernehmen, verwerfen oder das rückgängig machen (#678); nur hier, nie über den Konnektor."""
    await _koerper(anfrage, set())
    s = anfrage.app[SPEICHER]
    tun = {"uebernehmen": s.hinweis_uebernehmen, "verwerfen": s.hinweis_verwerfen, "rueckgaengig": s.hinweis_rueckgaengig}
    return _antwort({"hinweis": tun[anfrage.path.rsplit("/", 1)[1]](_nummer(anfrage))})


async def zusage_abhaken(anfrage: web.Request) -> web.Response:
    """Eine Zusage von Claude abhaken oder wieder öffnen."""
    erledigt = await _schalter(anfrage, "erledigt")
    return _antwort(anfrage.app[SPEICHER].zusage_abhaken(_nummer(anfrage), erledigt))


async def _schalter(anfrage: web.Request, feld: str) -> bool:
    daten = await _koerper(anfrage, {feld})
    if feld not in daten:
        raise Fehler("eingabe")
    return daten[feld]


async def unterhaltung_wartend(anfrage: web.Request) -> web.Response:
    """„Du wartest“ von Hand setzen oder aufheben (dieselbe Methode wie überall; nur der Betreiber, Claude schreibt hier nicht)."""
    wartend = await _schalter(anfrage, "wartend")
    return _antwort({"unterhaltung": anfrage.app[SPEICHER].unterhaltung_wartend(_nummer(anfrage), wartend)})


async def unterhaltung_erledigt(anfrage: web.Request) -> web.Response:
    """„Wartet auf dich“ von Hand abhaken oder zurücknehmen; gilt bis zur nächsten eingehenden Nachricht."""
    erledigt = await _schalter(anfrage, "erledigt")
    return _antwort({"unterhaltung": anfrage.app[SPEICHER].unterhaltung_erledigt(_nummer(anfrage), erledigt)})


async def handgriff(anfrage: web.Request) -> web.Response:
    """Ein Handgriff im Eingang ins Protokoll (#192); dieselbe Methode wie überall, nur der Betreiber. Später trägt `bis`
    und wahlweise `ohne_antwort` (#206)."""
    daten = await _koerper(anfrage, {"art", "bis", "ohne_antwort"})
    if "art" not in daten:
        raise Fehler("eingabe")
    return _antwort({"handgriff": anfrage.app[SPEICHER].handgriff(daten["art"], _nummer(anfrage), bis=daten.get("bis"),
                                                                  ohne_antwort=daten.get("ohne_antwort", False))})


async def handgriff_zurueck(anfrage: web.Request) -> web.Response:
    """Nimmt einen Handgriff zurück: Wirkung aufgehoben, Eintrag bleibt als zurückgenommen."""
    await _koerper(anfrage, set())
    return _antwort({"handgriff": anfrage.app[SPEICHER].handgriff_zuruecknehmen(_nummer(anfrage))})


async def handgriffe(anfrage: web.Request) -> web.Response:
    """Das Protokoll der Handgriffe, neueste zuerst, mit Seitenmarke."""
    angaben = _angaben(anfrage, {"vor", "anzahl", "art", "unterhaltung", "zurueckgenommene"})
    filter_ = {"art": angaben["art"]} if "art" in angaben else {}
    if "unterhaltung" in angaben:
        filter_["unterhaltung"] = _zahl(angaben["unterhaltung"])
    if "zurueckgenommene" in angaben:
        filter_["zurueckgenommene"] = _null_eins(angaben, "zurueckgenommene")
    return _antwort(anfrage.app[SPEICHER].handgriffe(**_abschnitt(angaben), **filter_))


async def regel_anlegen(anfrage: web.Request) -> web.Response:
    """Absender-Regel auf ausdrückliche Wahl (#245): {handgriff, absender}; dieselbe Methode wie überall, nur der Betreiber."""
    daten = await _koerper(anfrage, {"handgriff", "absender", "muster"})
    if set(daten) == {"muster"}:  # Domain oder Betreff-Muster (#269)
        return _antwort({"regel": anfrage.app[SPEICHER].regel_muster_anlegen(daten["muster"])})
    if set(daten) != {"handgriff", "absender"}:
        raise Fehler("eingabe")
    return _antwort({"regel": anfrage.app[SPEICHER].regel_anlegen(daten["handgriff"], daten["absender"])})


async def regel_vorschlaege_liste(anfrage: web.Request) -> web.Response:
    """Die Vorschläge für Regeln (#270), je Zustand (wartend, uebernommen, abgelehnt) oder alle."""
    angaben = _angaben(anfrage, {"zustand"})
    return _antwort({"vorschlaege": anfrage.app[SPEICHER].regel_vorschlaege(angaben.get("zustand"))})


async def regel_vorschlaege_ermitteln(anfrage: web.Request) -> web.Response:
    """Lässt den regelbasierten Vorschlaggeber laufen; antwortet mit allen Vorschlägen."""
    await _koerper(anfrage, set())
    anfrage.app[SPEICHER].regel_vorschlaege_ermitteln()
    return _antwort({"vorschlaege": anfrage.app[SPEICHER].regel_vorschlaege()})


async def regel_vorschlag_uebernehmen(anfrage: web.Request) -> web.Response:
    await _koerper(anfrage, set())
    return _antwort({"vorschlag": anfrage.app[SPEICHER].regel_vorschlag_uebernehmen(_nummer(anfrage))})


async def regel_vorschlag_nein(anfrage: web.Request) -> web.Response:
    await _koerper(anfrage, set())
    return _antwort({"vorschlag": anfrage.app[SPEICHER].regel_vorschlag_ablehnen(_nummer(anfrage))})


async def regel_zurueck(anfrage: web.Request) -> web.Response:
    """Hebt eine Absender-Regel auf; sie bleibt als aufgehoben stehen."""
    await _koerper(anfrage, set())
    return _antwort({"regel": anfrage.app[SPEICHER].regel_zuruecknehmen(_nummer(anfrage))})


async def regeln_liste(anfrage: web.Request) -> web.Response:
    """Die geltenden Absender-Regeln, neueste zuerst."""
    _angaben(anfrage, set())
    return _antwort({"regeln": anfrage.app[SPEICHER].regeln()})


async def lernen_messung(anfrage: web.Request) -> web.Response:
    """Wie oft die Einordnung stimmt (#245), Vorgabe die letzten 30 Tage."""
    angaben = _angaben(anfrage, {"tage"})
    return _antwort(anfrage.app[SPEICHER].lernen_messung(**({"tage": _zahl(angaben["tage"])} if "tage" in angaben else {})))


async def gruppe_waehlen(anfrage: web.Request) -> web.Response:
    daten = await _koerper(anfrage, {"ausgewaehlt"})
    if "ausgewaehlt" not in daten:
        raise Fehler("eingabe")
    return _antwort({"gruppe": anfrage.app[SPEICHER].gruppe_waehlen(_nummer(anfrage), daten["ausgewaehlt"])})


async def konto_aendern(anfrage: web.Request) -> web.Response:
    """Von der Seite aus nur der Schalter „Nicht für Claude“."""
    daten = await _koerper(anfrage, {"nicht_fuer_claude"})
    if "nicht_fuer_claude" not in daten:
        raise Fehler("eingabe")
    return _antwort({"konto": anfrage.app[SPEICHER].konto_nicht_fuer_claude(_nummer(anfrage), daten["nicht_fuer_claude"])})


async def meldung_quittieren(anfrage: web.Request) -> web.Response:
    """„Gesehen“ auf einer Meldung: nur mit Sitzung (der Schlüssel der Instanz und der Konnektor bekommen `anmeldung`)."""
    if SITZUNG_WERT not in anfrage:
        raise Fehler("anmeldung")
    anfrage.app[SPEICHER].meldung_quittieren(_nummer(anfrage), anfrage.app[OAUTH].jetzt_text())
    return _antwort({"ok": True})


async def zugaenge(anfrage: web.Request) -> web.Response:
    """Die Zugänge von Claude für die Einstellungen: ohne Schlüssel, ohne die schon widerrufenen. Dazu die Adresse der
    Instanz (INBOX_ADRESSE, leer wenn nicht eingestellt) für die Anleitung „Claude verbinden“."""
    _angaben(anfrage, set())
    return _antwort({"zugaenge": [z for z in anfrage.app[SPEICHER].zugaenge() if z["widerrufen"] is None],
                     "adresse": anfrage.app[EINSTELLUNGEN].adresse})


async def zugang_protokoll(anfrage: web.Request) -> web.Response:
    """Das Leseprotokoll eines Zugangs für die Einstellungen (#518): 20 Einträge je Seite, neueste zuerst, Namen statt Nummern.
    `schrieb` heißt: das Werkzeug legt etwas an (nicht nur lesen). Nur der Besitzer sieht es."""
    angaben = _angaben(anfrage, {"vor"})
    vor = _zahl(angaben["vor"]) if "vor" in angaben else None
    if vor == 0:
        raise Fehler("eingabe")
    seite = anfrage.app[SPEICHER].leseprotokoll_zeigen(_nummer(anfrage), vor)
    for e in seite["eintraege"]:
        werkzeug = konnektor.WERKZEUGE.get(e["werkzeug"])
        e["schrieb"] = werkzeug is None or not werkzeug.nur_lesen  # ein unbekanntes Werkzeug gilt vorsichtshalber als schreibend
    return _antwort(seite)


async def zugang_widerrufen(anfrage: web.Request) -> web.Response:
    anfrage.app[SPEICHER].zugang_widerrufen(_nummer(anfrage))
    return _antwort({"ok": True})


async def person_trennen(anfrage: web.Request) -> web.Response:
    daten = await _koerper(anfrage, {"art", "wert"})
    return _antwort(anfrage.app[SPEICHER].kennung_loesen(_nummer(anfrage), daten))


async def person_trennen_zurueck(anfrage: web.Request) -> web.Response:
    """„Rückgängig“ nach dem Abtrennen einer Adresse (#415)."""
    daten = await _koerper(anfrage, {"art", "wert"})
    return _antwort({"person": anfrage.app[SPEICHER].kennung_loesen_zuruecknehmen(_nummer(anfrage), daten)})


async def zusammenfuehrungen(anfrage: web.Request) -> web.Response:
    """Was der Dienst oder Claude in den letzten 14 Tagen selbst zusammengeführt hat (Seite Personen, #361)."""
    _angaben(anfrage, set())
    return _antwort({"zusammenfuehrungen": anfrage.app[SPEICHER].zusammenfuehrungen()})


async def zusammenfuehrung_zuruecknehmen(anfrage: web.Request) -> web.Response:
    """„Trennen“ an einer Kennung, die mit einer Zusammenführung kam (#361): beide Personen wie vorher, das Paar kommt nie wieder."""
    await _koerper(anfrage, set())
    return _antwort(anfrage.app[SPEICHER].zusammenfuehrung_zuruecknehmen(_nummer(anfrage)))


async def firmen_liste(anfrage: web.Request) -> web.Response:
    """Alle Firmen nach Namen (#653)."""
    _angaben(anfrage, set())
    return _antwort({"firmen": anfrage.app[SPEICHER].firmen()})


async def firmen_ansicht_liste(anfrage: web.Request) -> web.Response:
    """Die Firmen für die Ansicht „Firmen“ mit Ansprechpartnern, letztem Kontakt und „wartet“; `q` sucht (#654)."""
    angaben = _angaben(anfrage, {"q"})
    return _antwort({"firmen": anfrage.app[SPEICHER].firmen_liste(angaben.get("q"))})


async def firma_ansicht(anfrage: web.Request) -> web.Response:
    _angaben(anfrage, set())
    return _antwort(anfrage.app[SPEICHER].firma_ansicht(_nummer(anfrage)))


async def firma_seite(anfrage: web.Request) -> web.Response:
    _angaben(anfrage, set())
    return _antwort({"firma": anfrage.app[SPEICHER].firma(_nummer(anfrage))})


async def person_firmen(anfrage: web.Request) -> web.Response:
    """Die Firmen einer Person mit ihrer Rolle (#653)."""
    _angaben(anfrage, set())
    return _antwort({"firmen": anfrage.app[SPEICHER].person_firmen(_nummer(anfrage))})


async def firma_anlegen(anfrage: web.Request) -> web.Response:
    daten = await _koerper(anfrage, {"name", "bezug", "adressen", "personen"})
    return _antwort(anfrage.app[SPEICHER].firma_anlegen(daten))


def _firma_handlung(feld: str, aufruf: str, *weitere: str):
    """Eine schreibende Handlung an einer Firma: die Felder des Körpers gehen der Reihe nach an die Methode des Speichers (#653)."""
    async def handler(anfrage: web.Request) -> web.Response:
        daten = await _koerper(anfrage, {feld, *weitere})
        if feld not in daten:
            raise Fehler("eingabe")
        speicher = anfrage.app[SPEICHER]
        return _antwort(getattr(speicher, aufruf)(_nummer(anfrage), *(daten[f] for f in (feld, *weitere) if f in daten)))
    return handler


async def firma_person_loesen(anfrage: web.Request) -> web.Response:
    daten = await _koerper(anfrage, {"person"})
    if "person" not in daten:
        raise Fehler("eingabe")
    return _antwort(anfrage.app[SPEICHER].firma_person_loesen(_nummer(anfrage), daten["person"]))


async def firma_rolle(anfrage: web.Request) -> web.Response:
    daten = await _koerper(anfrage, {"person", "rolle"})
    if "person" not in daten or "rolle" not in daten:
        raise Fehler("eingabe")
    return _antwort(anfrage.app[SPEICHER].firma_rolle_setzen(_nummer(anfrage), daten["person"], daten["rolle"]))


async def firma_zuruecknehmen(anfrage: web.Request) -> web.Response:
    """„Rückgängig“ für jede Handlung an einer Firma (#653); `id` ist die Nummer der Änderung aus der Antwort der Handlung."""
    await _koerper(anfrage, set())
    return _antwort(anfrage.app[SPEICHER].firma_zuruecknehmen(_nummer(anfrage)))


async def firma_fragen(anfrage: web.Request) -> web.Response:
    """„Eine Firma?“ und die von Claude angelegten Firmen der letzten Tage (#655)."""
    _angaben(anfrage, set())
    speicher = anfrage.app[SPEICHER]
    return _antwort({"fragen": speicher.firma_fragen(), "angelegt": speicher.firmen_angelegt()})


async def firma_frage_ja(anfrage: web.Request) -> web.Response:
    """„Firma anlegen“ an einer Frage, auf Wunsch mit anderem Namen und Bezug."""
    daten = await _koerper(anfrage, {"name", "bezug"})
    return _antwort(anfrage.app[SPEICHER].firma_frage_entscheiden(_nummer(anfrage), True, daten.get("name"), daten.get("bezug")))


async def firma_frage_nein(anfrage: web.Request) -> web.Response:
    await _koerper(anfrage, set())
    return _antwort(anfrage.app[SPEICHER].firma_frage_entscheiden(_nummer(anfrage), False))


async def firma_frage_zuruecknehmen(anfrage: web.Request) -> web.Response:
    """„Rückgängig“ an einer angelegten Firma: sie ist ganz weg, und die Frage kommt nicht wieder."""
    await _koerper(anfrage, set())
    return _antwort(anfrage.app[SPEICHER].firma_frage_zuruecknehmen(_nummer(anfrage)))


async def person_vergessen(anfrage: web.Request) -> web.Response:
    """Unumkehrbar; die Rückfrage stellt die Seite. Schreibend, also gilt der Schutz gegen fremde Seiten (Origin) wie überall."""
    await _koerper(anfrage, set())
    return _antwort(anfrage.app[SPEICHER].person_vergessen(_nummer(anfrage)))


def _profil(daten: dict) -> str:
    if not isinstance(daten.get("profil"), str):
        raise Fehler("eingabe")
    return daten["profil"]


async def linkedin_kontakt(anfrage: web.Request) -> web.Response:
    """Ein LinkedIn-Kontakt ohne Person (#770). Nur lesen; das Profil nennt meist den Namen und steht darum im Inhalt, nie in der Adresse."""
    return _antwort({"kontakt": anfrage.app[SPEICHER].linkedin_kontakt(_profil(await _koerper(anfrage, {"profil"})))})


async def linkedin_aufnehmen(anfrage: web.Request) -> web.Response:
    """„In Contacts aufnehmen“ (#770): Aus dem Kontakt wird eine Person. Nur ein Tipp des Betreibers."""
    return _antwort(anfrage.app[SPEICHER].linkedin_person_anlegen(_profil(await _koerper(anfrage, {"profil"}))))


async def linkedin_aufnehmen_zurueck(anfrage: web.Request) -> web.Response:
    """„Rückgängig“ danach, solange an der Person noch nichts geschah."""
    await _koerper(anfrage, set())
    return _antwort(anfrage.app[SPEICHER].linkedin_person_zuruecknehmen(_nummer(anfrage)))


async def linkedin_passt(anfrage: web.Request) -> web.Response:
    """„Passt“: bestätigt einen vermuteten LinkedIn-Treffer (Regel 6a). Nur ein Tipp des Betreibers ändert etwas."""
    daten = await _koerper(anfrage, {"profil"})
    return _antwort({"person": anfrage.app[SPEICHER].linkedin_entscheiden(_nummer(anfrage), _profil(daten), True)})


async def linkedin_falsch(anfrage: web.Request) -> web.Response:
    """„Falsche Person“: gilt dauerhaft, auch nach neuem Abruf."""
    daten = await _koerper(anfrage, {"profil"})
    return _antwort({"person": anfrage.app[SPEICHER].linkedin_entscheiden(_nummer(anfrage), _profil(daten), False)})


async def nachschlagen_vorschlag(anfrage: web.Request) -> web.Response:
    """Die Suchwörter, die beim Nachschlagen hinausgingen (Regel 6b: vorher sichtbar). Schreibt und sucht nichts."""
    _angaben(anfrage, set())
    return _antwort(anfrage.app[SPEICHER].nachschlagen_vorschlag(_nummer(anfrage)))


async def nachschlagen_anstossen(anfrage: web.Request) -> web.Response:
    """Schlägt auf Tipp des Betreibers nach (Regel 6b). Name und Firma kommen vom Betreiber und gehen allein hinaus. Die Suche
    läuft in einem eigenen Faden, damit der Dienst (Abrufe, Seiten) währenddessen weiterläuft; das Speichern und die
    Prüfungen übernimmt unverändert `Speicher.nachschlagen`."""
    speicher, nummer, daten = anfrage.app[SPEICHER], _nummer(anfrage), await _koerper(anfrage, {"name", "firma"})
    return _antwort({"person": await _nachschlagen(
        anfrage, daten, {("person", nummer)} | {("linkedin", k["wert"]) for k in speicher.person(nummer)["kennungen"] if k["art"] == "linkedin"},
        lambda: speicher.nachschlagen_vorschlag(nummer)["gesperrt"],
        lambda name, firma, suche: speicher.nachschlagen(nummer, name, firma, suche))})


async def linkedin_nachschlagen(anfrage: web.Request) -> web.Response:
    """Dasselbe zu einem LinkedIn-Kontakt ohne Person (#770); das Profil geht nicht hinaus."""
    speicher, daten = anfrage.app[SPEICHER], await _koerper(anfrage, {"profil", "name", "firma"})
    profil = speicher.linkedin_kontakt(_profil(daten))["profil"]  # unbekannte abweisen, bevor etwas hinausgeht
    return _antwort({"kontakt": await _nachschlagen(
        anfrage, daten, {("linkedin", profil)}, lambda: speicher.linkedin_kontakt(profil)["nachschlagen"]["gesperrt"],
        lambda name, firma, suche: speicher.linkedin_nachschlagen(profil, name, firma, suche))})


async def _nachschlagen(anfrage: web.Request, daten: dict, wozu: set, gesperrt, ablegen) -> dict:
    """`wozu` nennt die Person und ihre Profile: Zum selben Menschen läuft nur eine Suche, auch wenn er währenddessen aufgenommen wird."""
    if not all(isinstance(daten.get(k), str) for k in ("name", "firma")):
        raise Fehler("eingabe")
    laeuft = anfrage.app[NACHSCHLAGEN_LAEUFT]
    if wozu & laeuft:
        raise Fehler("laeuft")
    name, firma = regeln.suchwoerter_lesen(daten["name"], daten["firma"])  # Fehler vor dem Suchen
    if gesperrt():
        raise Fehler("gesperrt")
    laeuft |= wozu
    try:
        suche = anfrage.app[SUCHE]
        try:
            ergebnis = await asyncio.to_thread(suche, name, firma)
            fehler = None
        except Exception as f:  # noqa: BLE001 – weitergegeben, nachdem der Speicher die Zeile verworfen hat
            ergebnis, fehler = None, f

        def gefunden(_name, _firma):
            if fehler is not None:
                raise fehler
            return ergebnis
        return ablegen(name, firma, gefunden)
    finally:
        laeuft -= wozu


async def nachschlagen_passt(anfrage: web.Request) -> web.Response:
    await _koerper(anfrage, set())
    return _antwort({"person": anfrage.app[SPEICHER].nachschlagen_entscheiden(_nummer(anfrage), True)})


async def nachschlagen_falsch(anfrage: web.Request) -> web.Response:
    await _koerper(anfrage, set())
    return _antwort({"person": anfrage.app[SPEICHER].nachschlagen_entscheiden(_nummer(anfrage), False)})


async def linkedin_nachschlagen_passt(anfrage: web.Request) -> web.Response:
    profil = _profil(await _koerper(anfrage, {"profil"}))
    return _antwort({"kontakt": anfrage.app[SPEICHER].linkedin_nachschlagen_entscheiden(profil, True)})


async def linkedin_nachschlagen_falsch(anfrage: web.Request) -> web.Response:
    profil = _profil(await _koerper(anfrage, {"profil"}))
    return _antwort({"kontakt": anfrage.app[SPEICHER].linkedin_nachschlagen_entscheiden(profil, False)})


async def mcp(anfrage: web.Request) -> web.Response:
    """Eine JSON-RPC-Nachricht des Konnektors; eine Benachrichtigung bekommt 202 ohne Inhalt."""
    sprache = _sprache(anfrage)
    try:
        nachricht = await anfrage.json()
    except (ValueError, RecursionError):  # auch tief verschachteltes JSON ist unlesbar, kein interner Fehler
        return _antwort(konnektor.fehler_antwort(None, konnektor.UNLESBAR, sprache))
    antwort = konnektor.bearbeiten(anfrage.app[SPEICHER], anfrage[ZUGANG], nachricht, sprache)
    return web.Response(status=202) if antwort is None else _antwort(antwort)


async def mcp_frage(anfrage: web.Request) -> web.Response:
    """Der Konnektor einer einzelnen Frage (#425): nur die vier Werkzeuge des Tickets, kein Leseprotokoll des Zugangs."""
    sprache = _sprache(anfrage)
    try:
        nachricht = await anfrage.json()
    except (ValueError, RecursionError):
        return _antwort(konnektor.fehler_antwort(None, konnektor.UNLESBAR, sprache))
    antwort = konnektor.bearbeiten(anfrage.app[SPEICHER], None, nachricht, sprache, frage.werkzeuge(anfrage[TICKET]))
    return web.Response(status=202) if antwort is None else _antwort(antwort)


async def vorgang_frage(anfrage: web.Request) -> web.Response:
    """Frag Claude zu diesem Vorgang (#425): auf Tipp ein kurzer Lauf, nur dieser Vorgang. Die Antwort kommt nur mit Belegen; sonst lehnt der
    Dienst ab (`frage_ohne_beleg`). Was „Nicht für Claude“ ist, bleibt draußen (`frage_gesperrt`, ohne dass Claude startet)."""
    daten = await _koerper(anfrage, {"frage"})
    return _antwort(await _vorgang_frage_beantworten(anfrage, daten.get("frage")))


async def _vorgang_frage_beantworten(anfrage: web.Request, eingabe) -> dict:
    """Der Lauf einer Frage zum Vorgang (#425), für „Frag Claude“ und das eine Feld an Claude (#681): {antwort, belege, verweise}."""
    if not isinstance(eingabe, str) or not (text := " ".join(eingabe.split())) or len(text) > frage.FRAGE_ZEICHEN:
        raise Fehler("frage_leer")
    speicher, nummer = anfrage.app[SPEICHER], _nummer(anfrage)
    speicher.vorgang(nummer)  # unbekannt für den Betreiber: 404
    try:
        speicher.vorgang(nummer, fuer_claude=True)
    except Fehler:
        raise Fehler("frage_gesperrt") from None
    if anfrage.app[FRAGEN].laeuft(nummer):
        raise Fehler("laeuft")
    host = anfrage.app[EINSTELLUNGEN].host
    host = f"[{host}]" if ":" in host and host not in ('::',) else host
    adresse = f"http://{host if host not in ('', '0.0.0.0', '::') else '127.0.0.1'}:{anfrage.transport.get_extra_info('sockname')[1]}{frage.PFAD}"
    ergebnis = await asyncio.to_thread(anfrage.app[FRAGE], nummer, text, adresse)
    return {**ergebnis, "verweise": speicher.beleg_verweise(ergebnis["belege"])}  # je Beleg die Unterhaltung, damit die Seite ihn verlinkt


async def vorgang_hinweis(anfrage: web.Request) -> web.Response:
    """Das eine Feld an Claude auf der Vorgangsseite (#681): eine Frage (feste Regel `regeln.ist_frage`) beantwortet der Frage-Lauf mit
    Belegen ({"frage": …}), alles andere wird ein Hinweis an Claude ({"hinweis": …}). Nur hier, nie über den Konnektor."""
    daten = await _koerper(anfrage, {"text"})
    if not isinstance(daten.get("text"), str):
        raise Fehler("eingabe")
    if regeln.ist_frage(daten["text"]):
        return _antwort({"frage": await _vorgang_frage_beantworten(anfrage, daten["text"])})
    hinweis = anfrage.app[SPEICHER].vorgang_hinweis_geben(_nummer(anfrage), daten["text"])
    try:
        eingangslauf.anstossen(anfrage.app[EINSTELLUNGEN])  # Claude legt gleich los (#678)
    except OSError:
        pass  # nur eine Beschleunigung: der nächste Durchgang nimmt den Hinweis ohnehin mit
    return _antwort({"hinweis": hinweis})


async def _nichts(anfrage: web.Request) -> web.Response:
    raise Fehler("unbekannt")


async def _eingabe(anfrage: web.Request) -> dict:
    """Der Inhalt einer Anfrage zur Anmeldung; was kein JSON-Objekt ist, ist eine Abweisung."""
    try:
        daten = await anfrage.json()
    except (ValueError, RecursionError):  # auch zu tief verschachteltes JSON ist nur eine Abweisung
        raise Fehler("anmeldung") from None
    if not isinstance(daten, dict):
        raise Fehler("anmeldung")
    return daten


def _mit_sitzung(wert: str) -> web.Response:
    antwort = _antwort({"ok": True})
    antwort.set_cookie(SITZUNG, wert, max_age=SITZUNG_COOKIE_TAGE * 86400, path="/", secure=True, httponly=True, samesite="Strict")
    return antwort


async def anmeldung_aufgabe(anfrage: web.Request) -> web.Response:
    daten, anmeldung = await _eingabe(anfrage), anfrage.app[ANMELDUNG]
    if daten.get("zweck") == "anmelden":
        return _antwort(anmeldung.aufgabe_anmelden(weg="web"))
    if daten.get("zweck") == "anlegen":
        return _antwort(anmeldung.aufgabe_anlegen(daten.get("code"), daten.get("name"), herkunft=anfrage[HERKUNFT]))
    raise Fehler("anmeldung")


async def anmeldung_anlegen(anfrage: web.Request) -> web.Response:
    return _mit_sitzung(anfrage.app[ANMELDUNG].anlegen(await _eingabe(anfrage)))


async def anmeldung_anmelden(anfrage: web.Request) -> web.Response:
    return _mit_sitzung(anfrage.app[ANMELDUNG].anmelden(await _eingabe(anfrage)))


async def anmeldung_abmelden(anfrage: web.Request) -> web.Response:
    anfrage.app[ANMELDUNG].abmelden(anfrage.get(SITZUNG_WERT))
    antwort = _antwort({"ok": True})
    antwort.del_cookie(SITZUNG, path="/", secure=True, httponly=True, samesite="Strict")
    return antwort


async def anmeldung_geraete(anfrage: web.Request) -> web.Response:
    _angaben(anfrage, set())
    return _antwort({"geraete": anfrage.app[ANMELDUNG].geraete(anfrage.get(SITZUNG_WERT))})


async def anmeldung_code(anfrage: web.Request) -> web.Response:
    return _antwort(anfrage.app[ANMELDUNG].code_ausstellen())


async def anmeldung_entziehen(anfrage: web.Request) -> web.Response:
    anfrage.app[ANMELDUNG].entziehen(_nummer(anfrage))
    return _antwort({"ok": True})


def _anmeldung_einhaengen(app: web.Application) -> None:
    for pfad, handler in zip(OHNE_SITZUNG, (anmeldung_aufgabe, anmeldung_anlegen, anmeldung_anmelden)):
        app.router.add_post(pfad, handler, expect_handler=_erwartung)
    for pfad, handler in (("/api/anmeldung/abmelden", anmeldung_abmelden), ("/api/anmeldung/code", anmeldung_code),
                          ("/api/anmeldung/geraete/{id}/entziehen", anmeldung_entziehen)):
        app.router.add_post(pfad, handler, expect_handler=_erwartung)
    app.router.add_get("/api/anmeldung/geraete", anmeldung_geraete, expect_handler=_erwartung)


async def _geraet(anfrage: web.Request) -> int:
    """Nummer des Passkeys der Sitzung; der Schlüssel der Instanz hat kein Gerät und bekommt `nur_sitzung`."""
    passkey = anfrage.app[ANMELDUNG].sitzung_pruefen(_nur_sitzung(anfrage))
    if passkey is None:  # die Sitzung endete gerade
        raise Fehler("anmeldung")
    return passkey


async def geraeteprotokoll_ablegen(anfrage: web.Request) -> web.Response:
    """Fahrtenschreiber der Web-App (#444): nimmt die Zeilen eines Geräts an. Was nicht in der Zulassung steht, fällt weg
    (inbox/geraeteprotokoll.py); eine ungültige Sendung als Ganzes ist `eingabe`. Antwort: wie viele Zeilen neu waren."""
    daten = await _koerper(anfrage, {"geraet", "zeilen"})
    geprueft = geraeteprotokoll.bereinigen(daten.get("geraet"), daten.get("zeilen"))
    if geprueft is None:
        raise Fehler("eingabe")
    jetzt = anfrage.app[OAUTH].jetzt_text()
    neu = anfrage.app[SPEICHER].geraeteprotokoll_ablegen(*geprueft, jetzt, geraeteprotokoll.TAGE, geraeteprotokoll.HOECHSTENS)
    return _antwort({"neu": neu})


async def mitteilungen_stand(anfrage: web.Request) -> web.Response:
    """Ob Mitteilungen verfügbar sind, der öffentliche Schlüssel dazu, ob dieses Gerät angemeldet ist und die Schalter je Anlass."""
    _angaben(anfrage, set())
    passkey, mt = await _geraet(anfrage), anfrage.app[MITTEILUNGEN]
    anlaesse = anfrage.app[SPEICHER].mitteilung_anlaesse()
    if not mt.verfuegbar():
        return _antwort({"verfuegbar": False, "schluessel": None, "angemeldet": False, "anlaesse": anlaesse})
    return _antwort({"verfuegbar": True, "schluessel": mt.oeffentlicher_schluessel(), "angemeldet": mt.angemeldet(passkey),
                     "anlaesse": anlaesse})


async def mitteilungen_anmelden(anfrage: web.Request) -> web.Response:
    passkey, mt = await _geraet(anfrage), anfrage.app[MITTEILUNGEN]
    daten = await _koerper(anfrage, {"endpoint", "p256dh", "auth"})
    try:
        mt.anmelden(passkey, daten.get("endpoint"), daten.get("p256dh"), daten.get("auth"))
    except ValueError as f:
        raise Fehler("mitteilung_aus" if str(f) == "nicht_verfuegbar" else "eingabe") from None
    return _antwort({"ok": True})


async def mitteilungen_abmelden(anfrage: web.Request) -> web.Response:
    passkey = await _geraet(anfrage)
    await _koerper(anfrage, set())
    anfrage.app[MITTEILUNGEN].abmelden(passkey)
    return _antwort({"ok": True})


async def mitteilungen_probe(anfrage: web.Request) -> web.Response:
    """Sendet die Probe nur an das Abo dieses Geräts."""
    passkey = await _geraet(anfrage)
    await _koerper(anfrage, set())
    return _antwort(await anfrage.app[MITTEILUNGEN].senden("probe", nur_passkey_id=passkey))


async def mitteilungen_anlaesse(anfrage: web.Request) -> web.Response:
    """Schaltet einen Anlass (#27); der Körper ist genau {"anlass": "ueberblick"|"person"|"quelle", "an": true|false}."""
    await _geraet(anfrage)
    daten = await _koerper(anfrage, {"anlass", "an"})
    return _antwort({"anlaesse": anfrage.app[SPEICHER].mitteilung_anlass_setzen(daten.get("anlass"), daten.get("an"))})


def _mitteilungen_einhaengen(app: web.Application) -> None:
    app.router.add_get("/api/mitteilungen", mitteilungen_stand, expect_handler=_erwartung)
    for pfad, handler in (("anmelden", mitteilungen_anmelden), ("abmelden", mitteilungen_abmelden), ("probe", mitteilungen_probe),
                          ("anlaesse", mitteilungen_anlaesse)):
        app.router.add_post("/api/mitteilungen/" + pfad, handler, expect_handler=_erwartung)


async def _oauth_eingabe(anfrage: web.Request):
    """JSON-Inhalt einer Anfrage an die Anmeldung der Claude-App; Unlesbares ist eine Abweisung nach dem Verfahren."""
    try:
        return await anfrage.json()
    except (ValueError, RecursionError):
        raise oauth.Abweisung("invalid_request") from None


async def oauth_ressource(anfrage: web.Request) -> web.Response:
    return _antwort(anfrage.app[OAUTH].beschreibung_ressource())


async def oauth_server(anfrage: web.Request) -> web.Response:
    return _antwort(anfrage.app[OAUTH].beschreibung_server())


async def oauth_register(anfrage: web.Request) -> web.Response:
    return _antwort(anfrage.app[OAUTH].programm_anmelden(await _oauth_eingabe(anfrage)), 201)


async def oauth_authorize(anfrage: web.Request) -> web.Response:
    """Die Bestätigungsseite; eine ungültige Anfrage bekommt eine Fehlerseite, nie eine Umleitung."""
    sprache, einmalwert = _sprache(anfrage), secrets.token_urlsafe(16)
    try:
        if len(anfrage.query) != len(set(anfrage.query)):
            raise oauth.Abweisung("invalid_request")
        seite, status = anfrage.app[OAUTH].seite(dict(anfrage.query), sprache, einmalwert), 200
    except oauth.Abweisung:
        seite, status = oauth.fehlerseite(sprache), 400
    antwort = web.Response(text=seite, status=status, content_type="text/html")
    antwort.headers.update(oauth.seiten_koepfe(einmalwert))
    return antwort


async def oauth_aufgabe(anfrage: web.Request) -> web.Response:
    return _antwort(anfrage.app[ANMELDUNG].aufgabe_anmelden(weg="oauth"))


async def oauth_bestaetigen(anfrage: web.Request) -> web.Response:
    daten = await _oauth_eingabe(anfrage)
    if not isinstance(daten, dict):
        raise oauth.Abweisung("invalid_request")
    weiter = anfrage.app[OAUTH].bestaetigen(daten.get("anfrage"), daten.get("antwort"), anfrage.headers.get("Origin"))
    return _antwort({"weiter": weiter})


async def oauth_token(anfrage: web.Request) -> web.Response:
    if anfrage.content_type != "application/x-www-form-urlencoded":
        raise oauth.Abweisung("invalid_request")
    return _antwort(anfrage.app[OAUTH].tauschen(oauth.formular_lesen(await anfrage.read())))


def _oauth_einhaengen(app: web.Application) -> None:
    app.router.add_get(BESCHREIBUNG_RESSOURCE, oauth_ressource, expect_handler=_erwartung)
    app.router.add_get("/.well-known/oauth-authorization-server", oauth_server, expect_handler=_erwartung)
    app.router.add_get("/oauth/authorize", oauth_authorize, expect_handler=_erwartung)
    for pfad, handler in (("/oauth/register", oauth_register), ("/oauth/aufgabe", oauth_aufgabe),
                          ("/oauth/bestaetigen", oauth_bestaetigen), ("/oauth/token", oauth_token)):
        app.router.add_post(pfad, handler, expect_handler=_erwartung)


GRUPPEN_TAKT = 6 * 3600  # Sekunden zwischen zwei Läufen, die abgewählte Gruppen nach 30 Tagen leeren


async def _gruppen_aufraeumen(speicher: Speicher) -> None:
    """Leert beim Start und dann regelmäßig die Gruppen, deren Abwahl 30 Tage alt ist (Hinweis der Seite Einstellungen)."""
    while True:
        try:
            speicher.abgewaehlte_gruppen_loeschen()
        except Exception:  # ein Fehler darf den Dienst nicht beenden; beim nächsten Lauf wird es erneut versucht
            logging.getLogger(__name__).exception("abgewählte Gruppen leeren")
        await asyncio.sleep(GRUPPEN_TAKT)


def app_bauen(einstellungen: Einstellungen, speicher: Speicher | None = None, verbinden=None, uhr=None, internetsuche=None,
              smtp_verbinden=None, mitteilung_sender=None, frage_antwort=None) -> web.Application:
    """Baut den Dienst. Für jedes Postfach aus den Einstellungen gibt es danach ein Konto, und mit dem Dienst läuft sein
    Abruf im Hintergrund. `verbinden` ersetzt in Tests die Verbindung zum Mail-Server (IMAP), `smtp_verbinden` die zum Versand, `mitteilung_sender` den Versand der Mitteilungen, `uhr` die Zeit der Anmeldung, `internetsuche` die Suche im Internet. Kein Zugriffsprotokoll (es nennte
    Adressen und Suchwörter); daneben, wenn eingestellt, der Empfangsweg der iMessage-Annahme."""
    app = web.Application(middlewares=[langsam.dauer, _fehler, _zugang], client_max_size=256 * 1024, handler_args={"access_log": None})
    app[EINSTELLUNGEN] = einstellungen
    app[SPEICHER] = speicher = speicher or Speicher(einstellungen.daten, einstellungen.landesvorwahl,
                                                    einstellungen.antwortfrist_stunden, einstellungen.offen_tage,
                                                    zeitzone=einstellungen.zeitzone, warte_stunden=einstellungen.warte_stunden,
                                                    eigene_domaenen=einstellungen.eigene_domaenen,
                                                    buchungstitel=einstellungen.buchungstitel,
                                                    veranstaltung_woerter=einstellungen.veranstaltung_woerter,
                                                    veranstaltung_ausschluss=einstellungen.veranstaltung_ausschluss,
                                                    veranstaltung_kalender=einstellungen.veranstaltung_kalender)
    app[VORRAT] = vorrat.Rechner(speicher)
    app[LESEN] = lesefaden.Lesefaden(speicher)
    app[SUCHE] = internetsuche or nachschlagen.suche_claude(einstellungen)
    app[NACHSCHLAGEN_LAEUFT] = set()
    app[FRAGEN] = frage.Zugaenge()
    app[FRAGE] = frage_antwort or frage.stellen_claude(einstellungen, app[FRAGEN])
    app[ENTWURF_SENDET] = set()
    app[ANMELDUNG] = Anmeldung(speicher, einstellungen.adresse, uhr=uhr)
    app[MITTEILUNGEN] = Mitteilungen(speicher, einstellungen.adresse, sender=mitteilung_sender, uhr=uhr)
    if einstellungen.daten != ":memory:":
        app[MITTEILUNGEN].anstossen = lambda: kurz.anstossen(einstellungen)
    app[BREMSE_ENG] = Bremse(je_minute=10, vorrat=5, uhr=uhr)
    app[BREMSE_WEIT] = Bremse(je_minute=600, vorrat=100, uhr=uhr)
    app[OAUTH] = oauth.Oauth(speicher, app[ANMELDUNG], einstellungen.adresse, uhr=uhr)
    app[HAEUFUNG] = Haeufung(HAEUFUNG_FEHLER, HAEUFUNG_FENSTER)
    app[VERBINDEN], app[SMTP_VERBINDEN] = verbinden, smtp_verbinden
    try:
        postfaecher = [(abruf_mail.konto_einrichten(speicher, zugang), zugang) for zugang in einstellungen.postfaecher]
        kalender = [(abruf_kalender.konto_einrichten(speicher, zugang), zugang) for zugang in einstellungen.kalender]
        linkedin = abruf_linkedin.konto_einrichten(speicher) if einstellungen.linkedin_token else None
        beeper = [(abruf_beeper.konto_einrichten(speicher, netz), abruf_beeper.Zugang(einstellungen.beeper_token, netz))
                  for netz in einstellungen.beeper_netze if netz != beeper_linkedin.NETZ] if einstellungen.beeper_token else []
        annahme_imessage.anhaengen(app, einstellungen, speicher)
    except Fehler:
        speicher.schliessen()
        raise
    abrufe: list[asyncio.Task] = []

    async def starten(app):
        speicher.geraeteprotokoll_aufraeumen(app[OAUTH].jetzt_text(), geraeteprotokoll.TAGE)  # 7 Tage, auch wenn kein Gerät mehr sendet (#444)
        for konto_id, zugang in postfaecher:
            abrufe.append(asyncio.create_task(abruf_mail.schleife(
                speicher, konto_id, zugang, takt=einstellungen.mail_takt, rueckblick=einstellungen.mail_rueckblick, verbinden=verbinden)))
        for konto_id, zugang in kalender:
            abrufe.append(asyncio.create_task(abruf_mail.schleife(
                speicher, konto_id, zugang, takt=einstellungen.kalender_takt, abruf={"caldav": notiz_job.abrufen, "google": parallel_job.abrufen}.get(zugang.art, abruf_kalender.abrufen),
                rueckblick=einstellungen.kalender_rueckblick, vorschau=einstellungen.kalender_vorschau)))
        abrufe.append(asyncio.create_task(_gruppen_aufraeumen(speicher)))
        abrufe.append(asyncio.create_task(langsam.waechter()))  # Blockaden der Anfrage-Schleife ins Protokoll (#461)
        if app[MITTEILUNGEN].verfuegbar():  # der Wächter der Mitteilungen (#27), nur mit INBOX_ADRESSE
            abrufe.append(asyncio.create_task(app[MITTEILUNGEN].waechter()))
        for konto_id, zugang in beeper:
            abrufe.append(asyncio.create_task(abruf_mail.schleife(
                speicher, konto_id, zugang, takt=einstellungen.beeper_takt, abruf=abruf_beeper.abrufen,
                rueckblick=einstellungen.beeper_rueckblick)))
        if linkedin is not None:
            abrufe.append(asyncio.create_task(abruf_mail.schleife(
                speicher, linkedin, abruf_linkedin.Zugang(einstellungen.linkedin_token), takt=einstellungen.linkedin_takt,
                abruf=abruf_linkedin.abrufen, rueckblick=einstellungen.linkedin_rueckblick)))
            if einstellungen.beeper_token and beeper_linkedin.NETZ in einstellungen.beeper_netze:  # dasselbe Konto, nur früher (#8)
                abrufe.append(asyncio.create_task(beeper_linkedin.schleife(speicher, linkedin, einstellungen.beeper_token, takt=einstellungen.beeper_takt)))

    async def schliessen(app):
        # Erst die Abrufe beenden, dann die Datenbank schließen.
        for abruf in abrufe:
            abruf.cancel()
        await asyncio.gather(*abrufe, return_exceptions=True)
        await app[VORRAT].schliessen()
        await app[LESEN].schliessen()
        app[SPEICHER].schliessen()

    app.on_startup.append(starten)
    app.on_cleanup.append(schliessen)
    app.on_response_prepare.append(_koepfe)
    for pfad, handler in ((GESUNDHEIT, gesundheit), ("/api/stand", stand), ("/api/konten", konten), ("/api/zugaenge", zugaenge), ("/api/zugaenge/{id}/protokoll", zugang_protokoll),
                          ("/api/eingang", eingang), ("/api/eingang/ausgeblendet", eingang_ausgeblendet),
                          ("/api/eingang/bereiche", eingang_bereiche), ("/api/eingang/kurzfassung", eingang_kurzfassung),
                          ("/api/absender/persoenlich", absender_persoenlich_liste), ("/api/unterhaltungen", unterhaltungen), ("/api/unterhaltungen/{id}", unterhaltung),
                          ("/api/unterhaltungen/{id}/nachrichten", nachrichten),
                          ("/api/unterhaltungen/{id}/verlauf", unterhaltung_verlauf), ("/api/unterhaltungen/{id}/verlauf/nachrichten", unterhaltung_verlauf_nachrichten), ("/api/suche", suche), ("/api/suche/alles", suche_alles),
                          ("/api/unterhaltungen/{id}/einordnungen", unterhaltung_einordnungen), ("/api/unterhaltungen/{id}/bewertung", unterhaltung_bewertung),
                          ("/api/personen", personen), ("/api/personenliste", personenliste), ("/api/gruppen", gruppen), ("/api/termine", termine), ("/api/termine/{id}", termin),
                          ("/api/personen/{id}", person), ("/api/personen/{id}/verlauf", person_verlauf), ("/api/vorgaenge", vorgaenge_liste), ("/api/vorgaenge/{id}", vorgang_seite), ("/api/vorgaenge/{id}/nachrichten", vorgang_chat), ("/api/personen/{id}/akte", person_akte), ("/api/personen/{id}/nachschlagen", nachschlagen_vorschlag), ("/api/merkmale", merkmale),
                          ("/api/vorschlaege", vorschlaege), ("/api/zusammenfuehrungen", zusammenfuehrungen), ("/api/offen/wartet-auf-mich", wartet_auf_mich), ("/api/meldungen", meldungen), ("/api/ueberblick", ueberblick), ("/api/heute-dran", heute_dran), ("/api/vorrat", vorrat_abrufen),
                          ("/api/offen/ich-warte", ich_warte), ("/api/stil", stil), ("/api/personen/{id}/stil", stil), ("/api/handgriffe", handgriffe),
                          ("/api/regeln", regeln_liste), ("/api/lernen/messung", lernen_messung), ("/api/regel-vorschlaege", regel_vorschlaege_liste),
                          ("/api/antworten", antworten), ("/api/ausgang", ausgang_liste), ("/api/ausgang/{id}", ausgang_eintrag)):
        app.router.add_get(pfad, handler, expect_handler=_erwartung)
    for pfad in ("/api/ausgang", "/api/ausgang/{id}"):
        app.router.add_route("*", pfad, ausgang_nur_lesen, expect_handler=_erwartung)
    app.router.add_get("/api/firmen/fragen", firma_fragen, expect_handler=_erwartung)  # vor /api/firmen/{id}
    for pfad, handler in (("/api/firmen", firmen_liste), ("/api/firmen/{id}", firma_seite),
                          ("/api/firmenliste", firmen_ansicht_liste), ("/api/firmen/{id}/ansicht", firma_ansicht), ("/api/personen/{id}/firmen", person_firmen)):
        app.router.add_get(pfad, handler, expect_handler=_erwartung)
    for pfad, handler in (("/api/firmen", firma_anlegen), ("/api/firmen/{id}/umbenennen", _firma_handlung("name", "firma_umbenennen")),
                          ("/api/firmen/{id}/bezug", _firma_handlung("bezug", "firma_bezug_aendern")),
                          ("/api/firmen/{id}/adressen", _firma_handlung("adressen", "firma_adressen_setzen")),
                          ("/api/firmen/{id}/personen", _firma_handlung("person", "firma_person_zuordnen", "rolle")),
                          ("/api/firmen/{id}/hinweis", person_hinweis), ("/api/unterhaltungen/{id}/hinweis", person_hinweis),
                          ("/api/firmen/{id}/personen/loesen", firma_person_loesen), ("/api/firmen/{id}/personen/rolle", firma_rolle),
                          ("/api/firmen/aenderungen/{id}/zuruecknehmen", firma_zuruecknehmen),
                          ("/api/firmen/fragen/{id}/ja", firma_frage_ja), ("/api/firmen/fragen/{id}/nein", firma_frage_nein),
                          ("/api/firmen/fragen/{id}/zuruecknehmen", firma_frage_zuruecknehmen)):
        app.router.add_post(pfad, handler, expect_handler=_erwartung)
    app.router.add_post("/api/suche", suche_web, expect_handler=_erwartung)
    app.router.add_post("/api/suche/alles", suche_alles_web, expect_handler=_erwartung)
    app.router.add_post("/api/linkedin/kontakt", linkedin_kontakt, expect_handler=_erwartung)
    app.router.add_post("/api/linkedin/aufnehmen", linkedin_aufnehmen, expect_handler=_erwartung)
    app.router.add_post("/api/linkedin/nachschlagen", linkedin_nachschlagen, expect_handler=_erwartung)
    app.router.add_post("/api/linkedin/nachschlagen/passt", linkedin_nachschlagen_passt, expect_handler=_erwartung)
    app.router.add_post("/api/linkedin/nachschlagen/falsch", linkedin_nachschlagen_falsch, expect_handler=_erwartung)
    app.router.add_post("/api/personen/{id}/aufnehmen/zurueck", linkedin_aufnehmen_zurueck, expect_handler=_erwartung)
    app.router.add_post("/api/geraeteprotokoll", geraeteprotokoll_ablegen, expect_handler=_erwartung)
    app.router.add_post(MCP, mcp, expect_handler=_erwartung)
    app.router.add_post(frage.PFAD, mcp_frage, expect_handler=_erwartung)
    app.router.add_post("/api/herkunft/{id}/bestaetigen", herkunft_bestaetigen, expect_handler=_erwartung)
    app.router.add_post("/api/herkunft/{id}/verwerfen", herkunft_verwerfen, expect_handler=_erwartung)
    app.router.add_post("/api/einordnungen/{id}/verwerfen", einordnung_verwerfen, expect_handler=_erwartung)
    app.router.add_post("/api/einordnungen/{id}/wiederherstellen", einordnung_wiederherstellen, expect_handler=_erwartung)
    app.router.add_post("/api/bewertungen/{id}/verwerfen", bewertung_verwerfen, expect_handler=_erwartung)
    app.router.add_post("/api/nachrichten/{id}/antwort", antwort_senden, expect_handler=_erwartung)
    app.router.add_get("/api/nachrichten/{id}/entwuerfe", entwuerfe_liste, expect_handler=_erwartung)
    for pfad, handler in (("/api/nachrichten/{id}/entwuerfe", entwurf_anlegen), ("/api/entwuerfe/{id}/aendern", entwurf_aendern),
                          ("/api/entwuerfe/{id}/verwerfen", entwurf_verwerfen), ("/api/entwuerfe/{id}/wiederherstellen", entwurf_wiederherstellen),
                          ("/api/entwuerfe/{id}/senden", entwurf_senden)):
        app.router.add_post(pfad, handler, expect_handler=_erwartung)
    for pfad, handler in (("/api/vorschlaege/{id}/annehmen", vorschlag_annehmen), ("/api/vorschlaege/{id}/verwerfen", vorschlag_verwerfen),
                          ("/api/personen/{id}/aendern", person_aendern), ("/api/personen/{id}/notiz", person_notiz), ("/api/personen/{id}/woher", person_woher), ("/api/personen/{id}/veranstaltung/nein", person_veranstaltung_nein), ("/api/personen/{id}/veranstaltung/nein/zurueck", person_veranstaltung_nein), ("/api/personen/{id}/hinweis", person_hinweis), ("/api/personen/{id}/akte/aendern", person_akte_aendern), ("/api/personen/{id}/akte/zurueck", person_akte_zurueck), ("/api/personen/{id}/akte/zurueck/aufheben", person_akte_zurueck_aufheben), ("/api/personen/{id}/akte/vorschlaege/{vorschlag}/uebernehmen", akte_vorschlag_entscheiden), ("/api/personen/{id}/akte/vorschlaege/{vorschlag}/verwerfen", akte_vorschlag_entscheiden), ("/api/hinweise/{id}/zurueck", hinweis_zurueck), ("/api/hinweise/{id}/uebernehmen", hinweis_entscheiden), ("/api/hinweise/{id}/verwerfen", hinweis_entscheiden), ("/api/hinweise/{id}/rueckgaengig", hinweis_entscheiden), ("/api/zusagen/{id}/erledigt", zusage_abhaken), ("/api/personen/{id}/trennen", person_trennen), ("/api/personen/{id}/trennen/zurueck", person_trennen_zurueck), ("/api/zusammenfuehrungen/{id}/zuruecknehmen", zusammenfuehrung_zuruecknehmen), ("/api/personen/{id}/vergessen", person_vergessen),
                          ("/api/personen/{id}/linkedin/passt", linkedin_passt), ("/api/personen/{id}/linkedin/falsch", linkedin_falsch),
                          ("/api/personen/{id}/nachschlagen", nachschlagen_anstossen), ("/api/personen/{id}/nachschlagen/passt", nachschlagen_passt),
                          ("/api/personen/{id}/nachschlagen/falsch", nachschlagen_falsch),
                          ("/api/stil/aendern", stil_aendern), ("/api/stil/zuruecksetzen", stil_zuruecksetzen),
                          ("/api/personen/{id}/stil/aendern", stil_aendern), ("/api/personen/{id}/stil/zuruecksetzen", stil_zuruecksetzen),
                          ("/api/unterhaltungen/{id}/wartend", unterhaltung_wartend), ("/api/vorgaenge/{id}/geoeffnet", vorgang_geoeffnet), ("/api/unterhaltungen/{id}/geoeffnet", unterhaltung_geoeffnet), ("/api/vorgaenge/{id}/akte/aendern", person_akte_aendern), ("/api/vorgaenge/{id}/akte/zurueck", person_akte_zurueck), ("/api/vorgaenge/{id}/akte/zurueck/aufheben", person_akte_zurueck_aufheben), ("/api/vorgaenge/{id}/akte/vorschlaege/{vorschlag}/uebernehmen", akte_vorschlag_entscheiden), ("/api/vorgaenge/{id}/akte/vorschlaege/{vorschlag}/verwerfen", akte_vorschlag_entscheiden), ("/api/vorgaenge/{id}/punkte/{punkt}/aendern", vorgang_punkt_aendern), ("/api/vorgaenge/{id}/punkte/{punkt}/zurueck", vorgang_punkt_zurueck), ("/api/vorgaenge/{id}/punkte/{punkt}/oeffnen", vorgang_punkt_oeffnen), ("/api/vorgaenge/{id}/punkte/{punkt}/oeffnen/aufheben", vorgang_punkt_oeffnen), ("/api/vorgaenge/{id}/umbenennen", vorgang_umbenennen),
                          ("/api/vorgaenge/{id}/zusammenlegen", vorgang_zusammenlegen), ("/api/vorgaenge/{id}/zustand", vorgang_zustand), ("/api/vorgaenge/{id}/warten", vorgang_warten), ("/api/vorgaenge/{id}/frage", vorgang_frage), ("/api/vorgaenge/{id}/hinweis", vorgang_hinweis), ("/api/vorgaenge/{id}/erledigt", vorgang_erledigt_antwort), ("/api/vorgaenge/{id}/nachrichten/{nachricht}/zurueck", vorgang_zuordnung_zurueck), ("/api/vorgaenge/{id}/nachrichten/{nachricht}/ab-hier", vorgang_ab_hier), ("/api/vorgaenge/herausnahmen/{id}/zurueck", vorgang_herausnahme_zurueck), ("/api/vorgaenge/wahlen/{id}/zurueck", vorgang_wahl_zurueck), ("/api/vorgaenge/vorschlaege/{id}/getrennt", vorgang_getrennt_lassen),
                          ("/api/unterhaltungen/{id}/erledigt", unterhaltung_erledigt),
                          ("/api/absender/persoenlich", absender_persoenlich), ("/api/gruppen/{id}/waehlen", gruppe_waehlen), ("/api/konten/{id}/aendern", konto_aendern), ("/api/zugaenge/{id}/widerrufen", zugang_widerrufen),
                          ("/api/meldungen/{id}/quittieren", meldung_quittieren), ("/api/unterhaltungen/{id}/handgriff", handgriff),
                          ("/api/handgriffe/{id}/zurueck", handgriff_zurueck), ("/api/antworten/aendern", antworten_aendern),
                          ("/api/regeln", regel_anlegen), ("/api/regeln/{id}/zurueck", regel_zurueck),
                          ("/api/regel-vorschlaege/ermitteln", regel_vorschlaege_ermitteln),
                          ("/api/regel-vorschlaege/{id}/uebernehmen", regel_vorschlag_uebernehmen),
                          ("/api/regel-vorschlaege/{id}/nein", regel_vorschlag_nein)):
        app.router.add_post(pfad, handler, expect_handler=_erwartung)
    _mitteilungen_einhaengen(app)
    _anmeldung_einhaengen(app)
    _oauth_einhaengen(app)
    seiten.einhaengen(app, _erwartung)
    # Alles Übrige (unbekannter Pfad, andere Methode) landet hier statt bei der Bibliothek, damit auch dafür gilt: erst
    # der Zugang, dann die Antwort.
    app.router.add_route("*", "/{rest:.*}", _nichts, expect_handler=_erwartung)
    return app
